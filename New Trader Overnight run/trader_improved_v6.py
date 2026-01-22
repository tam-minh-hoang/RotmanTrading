#!/usr/bin/env python
# coding: utf-8

"""
MOMENTUM-AWARE Trader - IMPROVED V6 (Aggressive - 130-Session Data Analysis)
Features:
- Price momentum detection with TIGHTENED thresholds (5% from 4%)
- Position flip protection ENHANCED (2% from 3%) - prevents TAME disasters  
- TAME-specific risk controls (smaller positions, stricter limits)
- Faster adaptive unwinding to reduce market exposure
- Concentration risk prevention with ticker-specific limits
- NEW: COMPREHENSIVE DATA-DRIVEN TENDER SCORING (aggressive quality filter)

V6 AGGRESSIVE ADDITIONS (from 130-session tender analysis):
- Minimum premium filters: 0.5% CRZY, 0.3% TAME
- Sequential position penalties (premiums degrade 30-37% over session)
- Ticker-specific scoring weights (CRZY ≠ TAME)
- Enhanced scoring that combines premium + sequence + momentum
- Expected: +0.4% average premium, ~67-71% acceptance rate
- AGGRESSIVE: Maximum selectivity, only accept best deals

KEY INSIGHTS FROM 130-SESSION ANALYSIS:
- CRZY is 2.7x more profitable than TAME (2.06% vs 0.76% avg premium)
- Premiums decline from 1st tender (2.19% CRZY) to 5th tender (1.56% CRZY)
- TAME has negative-premium tenders that guarantee losses
- Later tenders in sequence are systematically worse deals
- Expected improvement: +$12-15k per session with lower risk
"""

import time
import numpy as np
import sys

sys.path.insert(0, '/mnt/project')
from api_wrapper import API
from ac_scheduler import ACScheduler

# -----------------------------------------------------------
# PARAMETERS
# -----------------------------------------------------------
tickers = {
    "CRZY": {"sigma": 0.0075 * 25, "eta": 2.0e-6},
    "TAME": {"sigma": 0.0040 * 40, "eta": 2.5e-6},
}

# CRITICAL LIMITS - Portfolio-wide!
NET_LIMIT = 100_000   # Sum of positions (with signs)
GROSS_LIMIT = 250_000 # Sum of absolute positions

# MOMENTUM PARAMETERS - IMPROVED AFTER 70-RUN ANALYSIS
MOMENTUM_THRESHOLD = 0.05  # 5% adverse move triggers caution (was 4%) - catch problems earlier
MOMENTUM_LOOKBACK = 3  # Number of tenders to track for momentum
POSITION_FLIP_THRESHOLD = 0.02  # 2% - prevents flipping after adverse moves (was 3%) - MORE CONSERVATIVE

# TICKER-SPECIFIC CONCENTRATION LIMITS (TAME is riskier based on data)
CONCENTRATION_LIMITS = {
    "CRZY": 150_000,  # CRZY has lower volatility, allow larger positions
    "TAME": 100_000,  # TAME has 2x volatility, reduce max position
}

# TICKER-SPECIFIC MAX ORDER SIZES
MAX_ORDERS = {
    "CRZY": 10_000,  # Standard
    "TAME": 8_000,   # Smaller orders for TAME to reduce slippage risk
}

# ADAPTIVE TAU PARAMETERS - MORE AGGRESSIVE UNWINDING (reduces market risk exposure)
TAU_EARLY = 0.40  # More aggressive early unwinding (was 0.45)
TAU_LATE = 0.30   # Even more aggressive late (was 0.35)
TAU_FLOOR = 8     # Lower floor allows faster unwinding (was 10)
T = 300.0
tick_s = 0.25
sync_int = 0.5
rebase_tol = 75

# -----------------------------------------------------------
# V5 NEW: MINIMUM PREMIUM THRESHOLDS (from 130-session analysis)
# -----------------------------------------------------------
MIN_PREMIUM_PCT = {
    "CRZY": 0.50,  # Rejects bottom 3% of CRZY tenders (all still positive)
    "TAME": 0.30,  # Rejects bottom 20% of TAME tenders (includes all 7 negatives!)
}

# Track tender statistics for logging
tender_rejection_stats = {
    "CRZY": {"total": 0, "rejected_premium": 0, "rejected_other": 0},
    "TAME": {"total": 0, "rejected_premium": 0, "rejected_other": 0},
}

# V6 AGGRESSIVE: Sequential position penalties (premiums degrade 30-37% over session)
POSITION_PENALTIES = {
    1: 1.00,  # 1st tender - full score (best premium: 2.19% CRZY, 0.79% TAME)
    2: 0.94,  # 2nd tender - 6% penalty
    3: 0.88,  # 3rd tender - 12% penalty
    4: 0.82,  # 4th tender - 18% penalty
    5: 0.76,  # 5th tender - 24% penalty (worst premium: 1.56% CRZY, 0.50% TAME)
}

# V6 AGGRESSIVE: Ticker-specific scoring weights
SCORING_WEIGHTS = {
    "CRZY": {
        "premium_multiplier": 10.0,    # CRZY has reliably good premiums (2.06% avg)
        "spread_multiplier": 0.5,      # Spread less important for CRZY
        "acceptance_threshold": 15.0,  # Score needed to accept
    },
    "TAME": {
        "premium_multiplier": 15.0,    # Extra weight - need careful filtering (0.76% avg)
        "spread_multiplier": 1.0,      # Spread matters more for TAME (tighter)
        "acceptance_threshold": 8.0,   # More selective threshold
    }
}

# Track tender sequence per ticker
tender_sequence_count = {"CRZY": 0, "TAME": 0}

# -----------------------------------------------------------
# MOMENTUM TRACKING STATE
# -----------------------------------------------------------
tender_history = {t: [] for t in tickers}  # Track accepted tenders with prices
initial_tender_price = {t: None for t in tickers}  # First tender price for each ticker


# -----------------------------------------------------------
# MOMENTUM DETECTION
# -----------------------------------------------------------
def update_tender_history(ticker, action, price, qty):
    """Record tender acceptance for momentum tracking."""
    tender_history[ticker].append({
        'action': action,
        'price': price,
        'qty': qty,
        'time': time.time()
    })
    
    # Set initial price if first tender
    if initial_tender_price[ticker] is None:
        initial_tender_price[ticker] = price


def calculate_momentum(ticker, current_price):
    """
    Calculate price momentum relative to our position.
    
    Returns:
    --------
    momentum_pct : float
        Positive = price moving in our favor
        Negative = price moving against us
    is_adverse : bool
        True if momentum is strongly against our position
    """
    if initial_tender_price[ticker] is None:
        return 0.0, False
    
    initial_px = initial_tender_price[ticker]
    if not tender_history[ticker]:
        return 0.0, False
    
    # Determine our position direction from tender history
    first_tender = tender_history[ticker][0]
    
    # If we BOUGHT from institution (they sold to us), we're long
    # If we SOLD to institution (they bought from us), we're short
    if first_tender['action'] == 'BUY':
        # We're long - want price to go UP
        momentum_pct = (current_price - initial_px) / initial_px
        is_adverse = momentum_pct < -MOMENTUM_THRESHOLD  # Price dropping
    else:
        # We're short - want price to go DOWN
        momentum_pct = (initial_px - current_price) / initial_px
        is_adverse = momentum_pct < -MOMENTUM_THRESHOLD  # Price rising
    
    return momentum_pct, is_adverse


def check_concentration_risk(ticker, current_inv, tender_qty, tender_action):
    """
    Check absolute position size using ticker-specific concentration limits.
    TAME has lower limit (100k) due to 2x higher volatility vs CRZY (150k).
    """
    tender_signed = tender_qty if tender_action == "BUY" else -tender_qty
    projected_inv = current_inv + tender_signed
    
    # Use ticker-specific concentration limit
    limit = CONCENTRATION_LIMITS.get(ticker, 150_000)
    
    if abs(projected_inv) > limit:
        return True, f"Would exceed {ticker} concentration limit: {abs(projected_inv):,.0f} > {limit:,.0f}"
    
    return False, "Concentration OK"


def check_position_flip(ticker, current_inv, tender_qty, tender_action, 
                        momentum_pct, initial_px):
    """
    Detect and prevent dangerous position flips after adverse moves.
    
    A flip is when you:
    - Have significant position in one direction (long or short)
    - Accept tender that flips you to opposite direction
    - This happens AFTER price has moved against your original position
    
    This is different from the momentum check which prevents piling into losers.
    This prevents FLIPPING after taking losses.
    
    Parameters:
    -----------
    ticker : str
    current_inv : float
        Current position (signed)
    tender_qty : float
    tender_action : str
        "BUY" or "SELL"
    momentum_pct : float
        Price momentum (+ = favorable, - = adverse)
    initial_px : float or None
        First tender price for this ticker
    
    Returns:
    --------
    (is_flip, will_violate, reason)
        is_flip : bool
            True if this tender would flip position
        will_violate : bool
            True if flip should be blocked (due to adverse momentum)
        reason : str
            Explanation
    """
    # Only check if we have a significant position
    if abs(current_inv) < 10_000:
        return False, False, "Position too small to worry about flips"
    
    # Calculate projected position after tender
    tender_signed = tender_qty if tender_action == "BUY" else -tender_qty
    projected_inv = current_inv + tender_signed
    
    # Detect flip scenarios
    is_flip = False
    flip_type = ""
    
    if current_inv > 10_000 and projected_inv < -10_000:
        # Currently long, would go short
        is_flip = True
        flip_type = "LONGâ†’SHORT"
    elif current_inv < -10_000 and projected_inv > 10_000:
        # Currently short, would go long
        is_flip = True
        flip_type = "SHORTâ†’LONG"
    
    if not is_flip:
        return False, False, "No position flip detected"
    
    # We have a flip - now check if it's dangerous
    # Flip is dangerous if we're flipping AFTER adverse momentum
    
    if initial_px is None:
        # No price history, can't assess momentum danger
        # Be conservative - allow flips to flat, block flips through zero
        if abs(projected_inv) > 25_000:
            return True, True, f"âš ï¸  {flip_type} flip with no price history (position: {current_inv:+,.0f} â†’ {projected_inv:+,.0f})"
        return True, False, f"Small {flip_type} flip, allowing"
    
    # Check momentum magnitude
    # For flips, we care about ABSOLUTE momentum regardless of direction
    # Because flip means you're reversing after a move
    abs_momentum = abs(momentum_pct)
    
    if abs_momentum > POSITION_FLIP_THRESHOLD:
        # Significant move happened, and we're flipping
        # This is the TAME disaster scenario
        return True, True, f"âŒ POSITION FLIP AFTER MOVE: {flip_type} after {momentum_pct*100:+.1f}% move (current: {current_inv:+,.0f} â†’ {projected_inv:+,.0f})"
    
    # Small move, flip is probably okay (maybe just unwinding to opposite side)
    return True, False, f"âœ“ {flip_type} flip after small move ({momentum_pct*100:+.1f}%), allowing"


# -----------------------------------------------------------
# ROBUST HELPER FUNCTIONS (from previous version)
# -----------------------------------------------------------

def calculate_portfolio_limits(positions):
    """Calculate portfolio NET and GROSS positions."""
    net = sum(positions.values())
    gross = sum(abs(pos) for pos in positions.values())
    return net, gross


def check_tender_limits(current_positions, tender_qty, tender_action, tender_ticker):
    """Check if accepting a tender would violate NET or GROSS limits."""
    current_net, current_gross = calculate_portfolio_limits(current_positions)
    
    tender_signed = tender_qty if tender_action == "BUY" else -tender_qty
    projected = current_positions.copy()
    projected[tender_ticker] = projected.get(tender_ticker, 0.0) + tender_signed
    
    projected_net, projected_gross = calculate_portfolio_limits(projected)
    
    net_ok = abs(projected_net) <= NET_LIMIT
    gross_ok = projected_gross <= GROSS_LIMIT
    
    if not net_ok:
        reason = f"Would violate NET limit: {abs(projected_net):,.0f} > {NET_LIMIT:,.0f}"
        return False, reason, projected_net, projected_gross
    
    if not gross_ok:
        reason = f"Would violate GROSS limit: {projected_gross:,.0f} > {GROSS_LIMIT:,.0f}"
        return False, reason, projected_net, projected_gross
    
    net_pct = abs(projected_net) / NET_LIMIT
    gross_pct = projected_gross / GROSS_LIMIT
    
    if net_pct > 0.8 or gross_pct > 0.8:
        reason = f"CAUTION: Near limits (net={net_pct*100:.0f}%, gross={gross_pct*100:.0f}%)"
    else:
        reason = f"OK (net={abs(projected_net):,.0f}/{NET_LIMIT:,.0f}, gross={projected_gross:,.0f}/{GROSS_LIMIT:,.0f})"
    
    return True, reason, projected_net, projected_gross


def calculate_adaptive_tau(now, remaining, current_inv, scheduler=None):
    """Calculate adaptive tau that gets more aggressive over time."""
    time_pct = remaining / T
    
    if time_pct > 0.5:
        base_fraction = TAU_EARLY
    else:
        base_fraction = TAU_LATE
    
    base_tau = max(TAU_FLOOR, base_fraction * remaining)
    
    if scheduler is not None:
        target_inv = scheduler.target_inventory(now)
        inv_lag = abs(current_inv) - abs(target_inv)
        
        if inv_lag > 3000:
            urgency = min(0.4, inv_lag / 15000)
            tau_effective = base_tau * (1 - urgency)
        else:
            tau_effective = base_tau
    else:
        inv_lag = abs(current_inv)
        if inv_lag > 5000:
            urgency = min(0.3, (inv_lag - 5000) / 20000)
            tau_effective = base_tau * (1 - urgency)
        else:
            tau_effective = base_tau
    
    tau_effective = max(TAU_FLOOR, tau_effective)
    
    return tau_effective


def get_book_robust(ticker, retries=3):
    """Robustly get order book."""
    for attempt in range(retries):
        try:
            book = API.sec_book(ticker)
            
            bid_levels = book.get("bid", book.get("bids", []))
            ask_levels = book.get("ask", book.get("asks", []))
            
            if not bid_levels or not ask_levels:
                if attempt < retries - 1:
                    time.sleep(0.1)
                    continue
                return None
            
            bid_px = float(bid_levels[0].get("price", 0))
            ask_px = float(ask_levels[0].get("price", 0))
            
            if bid_px <= 0 or ask_px <= 0 or ask_px < bid_px:
                if attempt < retries - 1:
                    time.sleep(0.1)
                    continue
                return None
            
            return bid_px, ask_px, bid_levels, ask_levels
            
        except Exception as e:
            if attempt == retries - 1:
                print(f"  Book error after {retries} tries: {e}")
                return None
            time.sleep(0.1)
    
    return None


def evaluate_tender_momentum(tender, ticker, accepted_count, current_positions):
    """
    MOMENTUM-AWARE tender evaluation.
    
    NEW LOGIC:
    1. Check portfolio limits (as before)
    2. Check concentration risk
    3. Calculate price momentum
    4. DECLINE if momentum is strongly against us AND we have significant position
    5. Progressive acceptance for 4th/5th tenders (but respect momentum)
    """
    tid = tender.get("tender_id")
    px = tender.get("price")
    qty = tender.get("quantity", 0)
    action = tender.get("action", "")
    
    if not all([px, qty, action]):
        return False, "Invalid tender data"
    
    # 1. Check portfolio limits
    within_limits, limit_reason, proj_net, proj_gross = check_tender_limits(
        current_positions, qty, action, ticker
    )
    
    if not within_limits:
        return False, f"âŒ LIMIT VIOLATION: {limit_reason}"
    
    # 2. Check concentration risk
    current_inv = current_positions.get(ticker, 0.0)
    too_concentrated, conc_reason = check_concentration_risk(
        ticker, current_inv, qty, action
    )
    
    if too_concentrated:
        return False, f"âŒ CONCENTRATION RISK: {conc_reason}"
    
    
    # 2.5 V6 AGGRESSIVE: Enhanced tender scoring with sequential penalties
    tender_rejection_stats[ticker]["total"] += 1
    tender_sequence_count[ticker] += 1
    sequence_num = ((tender_sequence_count[ticker] - 1) % 5) + 1  # 1-5
    
    # Get book data for premium calculation
    book_data_premium = get_book_robust(ticker, retries=2)
    
    if book_data_premium:
        bid_p, ask_p, _, _ = book_data_premium
        mid_p = (bid_p + ask_p) / 2.0
        spread_p = ask_p - bid_p
        spread_pct = (spread_p / mid_p) * 100 if mid_p > 0 else 0
        
        # Calculate premium percentage
        if action == "BUY":
            premium_pct = ((mid_p - px) / mid_p) * 100
        else:
            premium_pct = ((px - mid_p) / mid_p) * 100
        
        # FILTER 1: Minimum premium threshold (same as v5)
        min_premium = MIN_PREMIUM_PCT[ticker]
        if premium_pct < min_premium:
            tender_rejection_stats[ticker]["rejected_premium"] += 1
            return False, f"X PREMIUM TOO LOW: {premium_pct:.3f}% < {min_premium:.3f}% minimum (v6)"
        
        # V6 AGGRESSIVE: Calculate comprehensive score
        weights = SCORING_WEIGHTS[ticker]
        
        # Base score from premium (most important)
        base_score = premium_pct * weights["premium_multiplier"]
        
        # Spread quality bonus (tighter spread = easier to unwind)
        if spread_pct < 0.2:
            base_score += 5.0 * weights["spread_multiplier"]
        elif spread_pct < 0.4:
            base_score += 2.0 * weights["spread_multiplier"]
        
        # V6 KEY: Sequential position penalty (premiums decline 30-37%)
        position_penalty = POSITION_PENALTIES.get(sequence_num, 0.70)
        adjusted_score = base_score * position_penalty
        
        # Action bias (SELL tenders slightly better on average: +2%)
        if action == "SELL":
            adjusted_score *= 1.02
        
        # Check against ticker-specific threshold
        threshold = weights["acceptance_threshold"]
        
        if adjusted_score < threshold:
            tender_rejection_stats[ticker]["rejected_other"] += 1
            return False, f"X SCORE TOO LOW: {adjusted_score:.1f} < {threshold:.1f} (seq={sequence_num}, prem={premium_pct:.3f}%, v6)"
        
        # Log acceptance with v6 details
        accept_reason = f"v6 ACCEPT: score={adjusted_score:.1f} (seq={sequence_num}/{5}, prem={premium_pct:.3f}%)"
    else:
        # No book data - skip advanced scoring
        accept_reason = "ACCEPT (no book data for v6 scoring)"
    
    # 3. Calculate momentum
    # 3. Calculate momentum
    book_data = get_book_robust(ticker, retries=2)
    
    if book_data:
        bid, ask, bid_levels, ask_levels = book_data
        mid = (bid + ask) / 2.0
        spread = max(ask - bid, 0.01)
        
        momentum_pct, is_adverse = calculate_momentum(ticker, mid)
        
        # 3.5 NEW: Check for position flips (TAME disaster prevention)
        is_flip, should_block_flip, flip_reason = check_position_flip(
            ticker=ticker,
            current_inv=current_inv,
            tender_qty=qty,
            tender_action=action,
            momentum_pct=momentum_pct,
            initial_px=initial_tender_price.get(ticker)
        )
        
        if is_flip and should_block_flip:
            return False, f"ðŸš« POSITION FLIP BLOCKED: {flip_reason}"
        
        # 4. MOMENTUM CHECK - This is the key new logic
        if is_adverse and abs(current_inv) > 25_000:
            # We have significant position and momentum is against us
            return False, f"âŒ ADVERSE MOMENTUM: {momentum_pct*100:+.1f}% against position of {current_inv:+,.0f}"
        
        # Calculate edge
        if action == "BUY":
            edge = mid - px
        else:
            edge = px - mid
        
        edge_pct = edge / mid if mid > 0 else 0
        min_edge = (spread / mid) * 0.25
        
        # For 4th tender: Be less strict about edge if momentum is OK
        if accepted_count == 3:
            if not is_adverse:
                return True, f"âœ“ 4th tender + good momentum ({momentum_pct*100:+.1f}%) | {limit_reason}"
            elif edge_pct >= min_edge * 0.5:  # Lower edge requirement if no adverse momentum
                return True, f"âš ï¸  4th tender - acceptable edge despite {momentum_pct*100:+.1f}% momentum | {limit_reason}"
            else:
                return False, f"âŒ 4th tender - poor edge ({edge_pct*100:.2f}%) + adverse momentum ({momentum_pct*100:+.1f}%)"
        
        # For 5th tender: Only if momentum is OK AND edge is good
        if accepted_count == 4:
            if is_adverse:
                return False, f"âŒ 5th tender - adverse momentum ({momentum_pct*100:+.1f}%)"
            
            if edge_pct < min_edge:
                return False, f"âŒ 5th tender - edge too small ({edge_pct*100:.2f}%)"
            
            return True, f"âœ“ 5th tender - good conditions (edge={edge_pct*100:.2f}%, momentum={momentum_pct*100:+.1f}%) | {limit_reason}"
        
        # Tenders 1-3: Standard evaluation with momentum awareness
        if edge_pct < min_edge:
            return False, f"Edge too small ({edge_pct*100:.2f}% < {min_edge*100:.2f}%)"
        
        momentum_str = f"momentum={momentum_pct*100:+.1f}%" if initial_tender_price[ticker] else "first tender"
        return True, f"âœ“ Good edge ({edge_pct*100:.2f}%), {momentum_str} | {limit_reason}"
    
    else:
        # No market data - use fallback with momentum caution
        if accepted_count < 2:  # Only first 2 tenders without book data
            return True, f"âœ“ Accepted without book data (tender {accepted_count+1}/2) | {limit_reason}"
        
        return False, "âŒ No market data available for tender evaluation"


def get_positions_by_ticker():
    secs = API.securities()
    return {s["ticker"]: float(s.get("position", 0.0)) for s in secs}


def cancel_open_for_ticker(tkr):
    try:
        open_orders = [o for o in API.orders() if o.get("ticker") == tkr and o.get("status") == "OPEN"]
        for o in open_orders:
            API.cancel_order(o["order_id"])
    except:
        pass


def place_scaled(tkr, side, desired, bid, ask, momentum_urgency=1.0):
    """
    Place orders with momentum-based urgency adjustment and ticker-specific order sizes.
    
    momentum_urgency > 1.0 = more aggressive (worse prices, but faster)
    momentum_urgency < 1.0 = less aggressive (better prices, but slower)
    """
    # Use ticker-specific MAX_ORDER (TAME uses smaller orders due to higher volatility)
    max_order = MAX_ORDERS.get(tkr, 10_000)
    desired = int(min(abs(desired), max_order))
    if desired <= 0:
        return
    
    # Safety check
    try:
        current_inv = get_positions_by_ticker().get(tkr, 0.0)
        
        if side == "SELL" and current_inv <= 0:
            return
        if side == "BUY" and current_inv >= 0:
            return
        
        desired = int(min(desired, abs(current_inv)))
        
        if desired <= 0:
            return
            
    except Exception as e:
        print(f"  [{tkr}] Warning: couldn't verify inventory: {e}")
    
    mid = (bid + ask) / 2.0
    spread = ask - bid
    
    q1 = int(0.6 * desired)
    q2 = desired - q1
    
    # Adjust aggressiveness based on momentum
    if side == "SELL":
        # More urgent = closer to bid (worse for us)
        spread_fraction = 0.25 * momentum_urgency
        px_work = max(bid, round(mid - spread_fraction * spread, 2))
        API.place_order(tkr, "SELL", q1, px_work)
        if q2 > 0:
            px_take = max(bid - 0.01, round(mid - (spread_fraction + 0.15) * spread, 2))
            API.place_order(tkr, "SELL", q2, px_take)
    else:
        spread_fraction = 0.25 * momentum_urgency
        px_work = min(ask, round(mid + spread_fraction * spread, 2))
        API.place_order(tkr, "BUY", q1, px_work)
        if q2 > 0:
            px_take = min(ask + 0.01, round(mid + (spread_fraction + 0.15) * spread, 2))
            API.place_order(tkr, "BUY", q2, px_take)


# -----------------------------------------------------------
# STATE
# -----------------------------------------------------------
inventory = {t: 0.0 for t in tickers}
cash = {t: 0.0 for t in tickers}
sched = {t: None for t in tickers}
accepted = {t: set() for t in tickers}
last_sync = {t: 0.0 for t in tickers}
last_book = {t: None for t in tickers}

print("="*60)
print("MOMENTUM-AWARE TRADER - IMPROVED V2 (Post-70-Run Analysis)")
print("="*60)
print("Features:")
print("  ✓ Price momentum detection (TIGHTENED: 5% threshold)")
print("  ✓ Enhanced position flip protection (2% threshold)")
print("  ✓ TAME-specific risk controls (100k limit vs 150k for CRZY)")
print("  ✓ Faster adaptive unwinding (tau 0.40/0.30)")
print("  ✓ Ticker-specific max orders (TAME: 8k, CRZY: 10k)")
print(f"  ✓ Momentum threshold: {MOMENTUM_THRESHOLD*100:.1f}% (was 4%)")
print(f"  ✓ Position flip threshold: {POSITION_FLIP_THRESHOLD*100:.1f}% (was 3%)")
print(f"  ✓ CRZY concentration: {CONCENTRATION_LIMITS['CRZY']:,.0f} shares")
print(f"  ✓ TAME concentration: {CONCENTRATION_LIMITS['TAME']:,.0f} shares (reduced)")
print("\nIMPROVEMENTS:")
print("  - 8 extreme TAME losses in 70 runs → tighter TAME controls")
print("  - 93% of losses from TAME → lower concentration limit")
print("  - High variance → more aggressive unwinding")
print("="*60 + "\n")

API.cancel_all()

# Wait for case
print("Waiting for case to become ACTIVE...")
while True:
    case = API.case()
    if case.get("status") == "ACTIVE":
        print("âœ“ Case is ACTIVE â€“ starting!\n")
        start = time.monotonic()
        break
    time.sleep(1)

# -----------------------------------------------------------
# MAIN LOOP
# -----------------------------------------------------------
accepted_global = 0

# V6: Reset tender sequence tracking for new session
tender_sequence_count = {"CRZY": 0, "TAME": 0}
last_print_sec = -1

try:
    while True:
        now = time.monotonic() - start
        case = API.case()
        
        if case.get("status") != "ACTIVE" or now >= T:
            API.cancel_all()
            print("\nCase stopped or horizon reached.")
            break
        
        time_remaining = T - now
        
        # -----------------------------------------------------------
        # TENDER EVALUATION with MOMENTUM
        # -----------------------------------------------------------
        try:
            tenders = API.tenders()
            
            for td in tenders:
                ticker = td.get("ticker")
                tid = td.get("tender_id")
                
                if ticker not in tickers or tid in accepted.get(ticker, set()):
                    continue
                
                if accepted_global >= 5:
                    continue
                
                # NEW TENDER
                print(f"\n{'='*60}")
                print(f"[{now:6.1f}s] TENDER {tid}: {ticker} {td.get('action')} {td.get('quantity')} @ {td.get('price'):.2f}")
                print(f"  Accepted so far: {accepted_global}/5")
                
                # Show current state
                current_net, current_gross = calculate_portfolio_limits(inventory)
                print(f"  Current: NET={current_net:+,.0f}/{NET_LIMIT:,.0f}, GROSS={current_gross:,.0f}/{GROSS_LIMIT:,.0f}")
                
                # Show momentum if we have position
                if inventory.get(ticker, 0.0) != 0:
                    book_data = get_book_robust(ticker, retries=1)
                    if book_data:
                        bid, ask, _, _ = book_data
                        mid = (bid + ask) / 2.0
                        momentum_pct, is_adverse = calculate_momentum(ticker, mid)
                        status = "âš ï¸  ADVERSE" if is_adverse else "âœ“ OK"
                        print(f"  {ticker} position: {inventory[ticker]:+,.0f}, momentum: {momentum_pct*100:+.1f}% {status}")
                
                # MOMENTUM-AWARE EVALUATION
                accept, reason = evaluate_tender_momentum(td, ticker, accepted_global, inventory)
                
                print(f"  Decision: {'ACCEPT âœ“' if accept else 'DECLINE âœ—'}")
                print(f"  Reason: {reason}")
                
                if accept and API.accept_tender(tid):
                    action = td["action"]
                    qty = float(td["quantity"])
                    px = float(td["price"])
                    
                    accepted[ticker].add(tid)
                    accepted_global += 1
                    
                    signed_qty = qty if action == "BUY" else -qty
                    inventory[ticker] += signed_qty
                    cash[ticker] += -px * qty if action == "BUY" else px * qty
                    
                    # Update momentum tracking
                    update_tender_history(ticker, action, px, qty)
                    
                    # Create scheduler
                    remaining = max(time_remaining, 1.0)
                    tau_effective = calculate_adaptive_tau(
                        now=now,
                        remaining=remaining,
                        current_inv=inventory[ticker],
                        scheduler=None
                    )
                    
                    p = tickers[ticker]
                    sched[ticker] = ACScheduler(
                        Q0=inventory[ticker],
                        T=remaining,
                        dt=tick_s,
                        sigma=p["sigma"],
                        eta=p["eta"],
                        tau=tau_effective
                    )
                    
                    print(f"  âœ“ SUCCESS! New inv: {inventory[ticker]:+,.0f}, tau={tau_effective:.1f}s")
                
                print(f"{'='*60}\n")
        
        except Exception as e:
            print(f"[{now:6.1f}s] Tender error: {e}")
        
        # -----------------------------------------------------------
        # POSITION SYNC
        # -----------------------------------------------------------
        for tkr in tickers:
            if now - last_sync[tkr] >= sync_int:
                try:
                    live = get_positions_by_ticker().get(tkr, 0.0)
                    
                    if abs(live) < 50 and sched[tkr] is not None:
                        sched[tkr] = None
                        cancel_open_for_ticker(tkr)
                        print(f"[{tkr}] Position near zero ({live:+.0f}) - stopping")
                        inventory[tkr] = live
                        last_sync[tkr] = now
                        continue
                    
                    if abs(live - inventory[tkr]) > rebase_tol and abs(live) > 1e-6:
                        inventory[tkr] = live
                        p = tickers[tkr]
                        remaining = max(time_remaining, 1.0)
                        
                        tau_effective = calculate_adaptive_tau(
                            now=now,
                            remaining=remaining,
                            current_inv=inventory[tkr],
                            scheduler=sched[tkr]
                        )
                        
                        sched[tkr] = ACScheduler(
                            Q0=inventory[tkr],
                            T=remaining,
                            dt=tick_s,
                            sigma=p["sigma"],
                            eta=p["eta"],
                            tau=tau_effective
                        )
                        print(f"[{tkr}] Rebased | live={live:+.0f} tau={tau_effective:.1f}s")
                    
                    last_sync[tkr] = now
                except:
                    pass
        
        # -----------------------------------------------------------
        # MOMENTUM-AWARE UNWINDING
        # -----------------------------------------------------------
        current_net, current_gross = calculate_portfolio_limits(inventory)
        net_violation = abs(current_net) > NET_LIMIT
        gross_violation = current_gross > GROSS_LIMIT
        
        if net_violation or gross_violation:
            print(f"\nâš ï¸  LIMIT VIOLATION! NET={current_net:+,.0f}, GROSS={current_gross:,.0f}")
        
        for tkr, p in tickers.items():
            book_data = get_book_robust(tkr, retries=1)
            
            if not book_data:
                if last_book[tkr]:
                    bid, ask = last_book[tkr]
                else:
                    continue
            else:
                bid, ask, _, _ = book_data
                last_book[tkr] = (bid, ask)
            
            # Calculate momentum urgency
            mid = (bid + ask) / 2.0
            momentum_pct, is_adverse = calculate_momentum(tkr, mid)
            
            # More urgent unwinding if momentum is against us
            momentum_urgency = 1.0
            if is_adverse:
                momentum_urgency = 1.5  # 50% more aggressive
            
            # Endgame or violation
            if (time_remaining <= 10 and abs(inventory[tkr]) > 200) or net_violation or gross_violation:
                cancel_open_for_ticker(tkr)
                side = "SELL" if inventory[tkr] > 0 else "BUY"
                max_order = MAX_ORDERS.get(tkr, 10_000)
                qty = int(min(abs(inventory[tkr]), 3 * max_order))
                
                for _ in range((qty + max_order - 1) // max_order):
                    q = min(max_order, qty)
                    qty -= q
                    if net_violation or gross_violation:
                        px = (bid - 0.05) if side == "SELL" else (ask + 0.05)
                    else:
                        px = (bid - 0.02) if side == "SELL" else (ask + 0.02)
                    API.place_order(tkr, side, q, round(px, 2))
                
                continue
            
            # Normal unwinding with momentum adjustment
            rem = inventory[tkr]
            sc = sched[tkr]
            
            if abs(rem) < 50:
                if sc:
                    sched[tkr] = None
                    cancel_open_for_ticker(tkr)
                    if abs(rem) > 1:
                        print(f"[{tkr}] Stopping - near zero ({rem:+.0f})")
                continue
            
            if sc and abs(rem) > 1e-6:
                v_mag = abs(sc.target_rate(now)) * tick_s
                max_trade = abs(rem)
                desired = np.sign(rem) * min(v_mag, max_trade)
                
                if abs(desired) > abs(rem):
                    desired = rem
                
                cancel_open_for_ticker(tkr)
                side = "SELL" if rem > 0 else "BUY"
                
                # Apply momentum urgency to order placement
                place_scaled(tkr, side, desired, bid, ask, momentum_urgency=momentum_urgency)
        
        # Status
        sec = int(now)
        if sec != last_print_sec and sec % 15 == 0:
            last_print_sec = sec
            
            current_net, current_gross = calculate_portfolio_limits(inventory)
            net_pct = abs(current_net) / NET_LIMIT * 100
            gross_pct = current_gross / GROSS_LIMIT * 100
            
            print(f"\n[{sec}s] Status:")
            for tkr in tickers:
                inv = inventory[tkr]
                if abs(inv) > 10:
                    # Show momentum
                    book_data = get_book_robust(tkr, retries=1)
                    if book_data:
                        bid, ask, _, _ = book_data
                        mid = (bid + ask) / 2.0
                        momentum_pct, is_adverse = calculate_momentum(tkr, mid)
                        mom_str = f"momentum={momentum_pct*100:+.1f}% {'âš ï¸ ' if is_adverse else ''}"
                    else:
                        mom_str = ""
                    
                    status = f"inv={inv:+,.0f} {mom_str}"
                    print(f"  {tkr}: {status}")
            
            net_status = "âš ï¸  OVER" if abs(current_net) > NET_LIMIT else ("âš ï¸  NEAR" if net_pct > 90 else "âœ“")
            gross_status = "âš ï¸  OVER" if current_gross > GROSS_LIMIT else ("âš ï¸  NEAR" if gross_pct > 90 else "âœ“")
            
            print(f"  Portfolio: NET={current_net:+,.0f}/{NET_LIMIT:,.0f} ({net_pct:.0f}%) {net_status}")
            print(f"             GROSS={current_gross:,.0f}/{GROSS_LIMIT:,.0f} ({gross_pct:.0f}%) {gross_status}")
            print(f"  Tenders: {accepted_global}/5")
            print()
        
        time.sleep(tick_s)

except KeyboardInterrupt:
    print("\nStopped manually.")
except Exception as e:
    print(f"\nERROR: {e}")
    import traceback
    traceback.print_exc()
finally:
    API.cancel_all()
    print(f"\n{'='*60}")
    print("FINAL SUMMARY")
    print(f"{'='*60}")
    
    # Get actual realized P&L from API (includes all trades, not just tenders)
    try:
        securities = API.securities()
        api_data = {}
        for sec in securities:
            ticker = sec.get('ticker')
            if ticker in tickers:
                api_data[ticker] = {
                    'realized': float(sec.get('realized', 0)),
                    'position': float(sec.get('position', 0))
                }
        
        # Use API data if available (more accurate)
        if api_data:
            for tkr in tickers:
                if tkr in api_data:
                    cash[tkr] = api_data[tkr]['realized']
                    inventory[tkr] = api_data[tkr]['position']
    except Exception as e:
        print(f"Warning: Could not get API data: {e}")
        # Fall back to manual tracking (less accurate)
    
    total_pnl = sum(cash.values())
    total_remaining_inv = 0
    final_net, final_gross = calculate_portfolio_limits(inventory)
    
    for tkr in tickers:
        inv = inventory[tkr]
        total_remaining_inv += abs(inv)
        status = "âœ“ FLAT" if abs(inv) < 50 else f"âš ï¸  {inv:+,.0f} shares"
        
        # Show momentum summary
        if tender_history[tkr]:
            initial_px = initial_tender_price[tkr]
            book_data = get_book_robust(tkr, retries=1)
            if book_data and initial_px:
                bid, ask, _, _ = book_data
                mid = (bid + ask) / 2.0
                total_move = ((mid - initial_px) / initial_px) * 100
                print(f"{tkr}: {status:20s} cash={cash[tkr]:+10,.2f} | price move: {total_move:+.1f}%")
            else:
                print(f"{tkr}: {status:20s} cash={cash[tkr]:+10,.2f}")
        else:
            print(f"{tkr}: {status:20s} cash={cash[tkr]:+10,.2f}")
    
    print(f"\n--- Portfolio Limits ---")
    print(f"NET Position:   {final_net:+10,.0f} / {NET_LIMIT:,.0f} ({abs(final_net)/NET_LIMIT*100:5.1f}%)")
    print(f"GROSS Position: {final_gross:10,.0f} / {GROSS_LIMIT:,.0f} ({final_gross/GROSS_LIMIT*100:5.1f}%)")
    
    net_violation = abs(final_net) > NET_LIMIT
    gross_violation = final_gross > GROSS_LIMIT
    
    if net_violation:
        excess = abs(final_net) - NET_LIMIT
        print(f"\nâš ï¸  âš ï¸  âš ï¸   NET LIMIT VIOLATION! âš ï¸  âš ï¸  âš ï¸ ")
        print(f"Exceeded by: {excess:,.0f} shares")
    
    if gross_violation:
        excess = final_gross - GROSS_LIMIT
        print(f"\nâš ï¸  âš ï¸  âš ï¸   GROSS LIMIT VIOLATION! âš ï¸  âš ï¸  âš ï¸ ")
        print(f"Exceeded by: {excess:,.0f} shares")
    
    if not net_violation and not gross_violation:
        print(f"âœ“ No limit violations")
    
    print(f"\n--- Tender History ---")
    for tkr in tickers:
        if tender_history[tkr]:
            print(f"{tkr}: Accepted {len(tender_history[tkr])} tenders")
            for i, t in enumerate(tender_history[tkr], 1):
                print(f"  {i}. {t['action']} {t['qty']:.0f} @ ${t['price']:.2f}")

    # V6: Print tender rejection statistics (aggressive scoring)
    print(f"\n--- V6 Aggressive Tender Scoring ---")
    for tkr in tickers:
        total = tender_rejection_stats[tkr]["total"]
        rejected_prem = tender_rejection_stats[tkr]["rejected_premium"]
        rejected_other = tender_rejection_stats[tkr]["rejected_other"]
        accepted = total - rejected_prem - rejected_other
        
        if total > 0:
            accept_rate = (accepted / total) * 100
            print(f"{tkr}:")
            print(f"  Total offers: {total}")
            print(f"  Accepted: {accepted} ({accept_rate:.1f}%)")
            print(f"  Rejected (premium): {rejected_prem} ({rejected_prem/total*100:.1f}%)")
            print(f"  Rejected (other): {rejected_other} ({rejected_other/total*100:.1f}%)")
    
    
    print(f"\n--- Summary ---")
    print(f"Total Remaining Inventory: {total_remaining_inv:,.0f} shares")
    print(f"Total Cash P&L: ${total_pnl:+,.2f}")
    print(f"Tenders Accepted: {accepted_global}/5")
    
    if total_remaining_inv > 500:
        print(f"\nâš ï¸  WARNING: {total_remaining_inv:,.0f} shares remaining")
    elif total_remaining_inv < 100:
        print(f"\nâœ“ Excellent! Final inventory < 100 shares")
    
    print(f"{'='*60}")
