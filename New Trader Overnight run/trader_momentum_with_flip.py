#!/usr/bin/env python
# coding: utf-8

"""
MOMENTUM-AWARE Trader - Phase 1 Implementation with Position Flip Protection
Features:
- Price momentum detection
- Smart tender decline when momentum goes against position
- Concentration risk prevention
- Position flip protection (prevents TAME disaster scenario)
- Adaptive unwinding based on momentum
"""

import time
import numpy as np
import sys

sys.path.insert(0, '/mnt/project')
from api_wrapper import API
from ac_scheduler import ACScheduler

MAX_ORDER = 10_000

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

# MOMENTUM PARAMETERS
MOMENTUM_THRESHOLD = 0.04  # 4% adverse move triggers caution
CONCENTRATION_LIMIT = 150_000  # Max position in one ticker before declining more
MOMENTUM_LOOKBACK = 3  # Number of tenders to track for momentum
POSITION_FLIP_THRESHOLD = 0.03  # 3% - prevents flipping after adverse moves (TAME disaster prevention)

# ADAPTIVE TAU PARAMETERS
TAU_EARLY = 0.4
TAU_LATE = 0.35
TAU_FLOOR = 10
T = 300.0
tick_s = 0.25
sync_int = 0.5
rebase_tol = 75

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
    ONLY check absolute position size, NOT same-direction count.
    """
    tender_signed = tender_qty if tender_action == "BUY" else -tender_qty
    projected_inv = current_inv + tender_signed
    
    # Only check absolute concentration limit
    if abs(projected_inv) > CONCENTRATION_LIMIT:  # 150k
        return True, f"Would exceed concentration limit: {abs(projected_inv):,.0f} > {CONCENTRATION_LIMIT:,.0f}"
    
    # NO CHECK for same-direction count
    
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
        flip_type = "LONG→SHORT"
    elif current_inv < -10_000 and projected_inv > 10_000:
        # Currently short, would go long
        is_flip = True
        flip_type = "SHORT→LONG"
    
    if not is_flip:
        return False, False, "No position flip detected"
    
    # We have a flip - now check if it's dangerous
    # Flip is dangerous if we're flipping AFTER adverse momentum
    
    if initial_px is None:
        # No price history, can't assess momentum danger
        # Be conservative - allow flips to flat, block flips through zero
        if abs(projected_inv) > 25_000:
            return True, True, f"⚠️  {flip_type} flip with no price history (position: {current_inv:+,.0f} → {projected_inv:+,.0f})"
        return True, False, f"Small {flip_type} flip, allowing"
    
    # Check momentum magnitude
    # For flips, we care about ABSOLUTE momentum regardless of direction
    # Because flip means you're reversing after a move
    abs_momentum = abs(momentum_pct)
    
    if abs_momentum > POSITION_FLIP_THRESHOLD:
        # Significant move happened, and we're flipping
        # This is the TAME disaster scenario
        return True, True, f"❌ POSITION FLIP AFTER MOVE: {flip_type} after {momentum_pct*100:+.1f}% move (current: {current_inv:+,.0f} → {projected_inv:+,.0f})"
    
    # Small move, flip is probably okay (maybe just unwinding to opposite side)
    return True, False, f"✓ {flip_type} flip after small move ({momentum_pct*100:+.1f}%), allowing"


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
        return False, f"❌ LIMIT VIOLATION: {limit_reason}"
    
    # 2. Check concentration risk
    current_inv = current_positions.get(ticker, 0.0)
    too_concentrated, conc_reason = check_concentration_risk(
        ticker, current_inv, qty, action
    )
    
    if too_concentrated:
        return False, f"❌ CONCENTRATION RISK: {conc_reason}"
    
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
            return False, f"🚫 POSITION FLIP BLOCKED: {flip_reason}"
        
        # 4. MOMENTUM CHECK - This is the key new logic
        if is_adverse and abs(current_inv) > 25_000:
            # We have significant position and momentum is against us
            return False, f"❌ ADVERSE MOMENTUM: {momentum_pct*100:+.1f}% against position of {current_inv:+,.0f}"
        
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
                return True, f"✓ 4th tender + good momentum ({momentum_pct*100:+.1f}%) | {limit_reason}"
            elif edge_pct >= min_edge * 0.5:  # Lower edge requirement if no adverse momentum
                return True, f"⚠️  4th tender - acceptable edge despite {momentum_pct*100:+.1f}% momentum | {limit_reason}"
            else:
                return False, f"❌ 4th tender - poor edge ({edge_pct*100:.2f}%) + adverse momentum ({momentum_pct*100:+.1f}%)"
        
        # For 5th tender: Only if momentum is OK AND edge is good
        if accepted_count == 4:
            if is_adverse:
                return False, f"❌ 5th tender - adverse momentum ({momentum_pct*100:+.1f}%)"
            
            if edge_pct < min_edge:
                return False, f"❌ 5th tender - edge too small ({edge_pct*100:.2f}%)"
            
            return True, f"✓ 5th tender - good conditions (edge={edge_pct*100:.2f}%, momentum={momentum_pct*100:+.1f}%) | {limit_reason}"
        
        # Tenders 1-3: Standard evaluation with momentum awareness
        if edge_pct < min_edge:
            return False, f"Edge too small ({edge_pct*100:.2f}% < {min_edge*100:.2f}%)"
        
        momentum_str = f"momentum={momentum_pct*100:+.1f}%" if initial_tender_price[ticker] else "first tender"
        return True, f"✓ Good edge ({edge_pct*100:.2f}%), {momentum_str} | {limit_reason}"
    
    else:
        # No market data - use fallback with momentum caution
        if accepted_count < 2:  # Only first 2 tenders without book data
            return True, f"✓ Accepted without book data (tender {accepted_count+1}/2) | {limit_reason}"
        
        return False, "❌ No market data available for tender evaluation"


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
    Place orders with momentum-based urgency adjustment.
    
    momentum_urgency > 1.0 = more aggressive (worse prices, but faster)
    momentum_urgency < 1.0 = less aggressive (better prices, but slower)
    """
    desired = int(min(abs(desired), MAX_ORDER))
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
print("MOMENTUM-AWARE TRADER - Phase 1 + Position Flip Protection")
print("="*60)
print("Features:")
print("  ✓ Price momentum detection")
print("  ✓ Decline tenders when momentum adverse + large position")
print("  ✓ Concentration risk prevention")
print("  ✓ Position flip protection (TAME disaster prevention)")
print("  ✓ Adaptive unwinding with momentum urgency")
print(f"  ✓ Momentum threshold: {MOMENTUM_THRESHOLD*100:.1f}%")
print(f"  ✓ Position flip threshold: {POSITION_FLIP_THRESHOLD*100:.1f}%")
print(f"  ✓ Concentration limit: {CONCENTRATION_LIMIT:,.0f} shares")
print("="*60 + "\n")

API.cancel_all()

# Wait for case
print("Waiting for case to become ACTIVE...")
while True:
    case = API.case()
    if case.get("status") == "ACTIVE":
        print("✓ Case is ACTIVE – starting!\n")
        start = time.monotonic()
        break
    time.sleep(1)

# -----------------------------------------------------------
# MAIN LOOP
# -----------------------------------------------------------
accepted_global = 0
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
                        status = "⚠️  ADVERSE" if is_adverse else "✓ OK"
                        print(f"  {ticker} position: {inventory[ticker]:+,.0f}, momentum: {momentum_pct*100:+.1f}% {status}")
                
                # MOMENTUM-AWARE EVALUATION
                accept, reason = evaluate_tender_momentum(td, ticker, accepted_global, inventory)
                
                print(f"  Decision: {'ACCEPT ✓' if accept else 'DECLINE ✗'}")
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
                    
                    print(f"  ✓ SUCCESS! New inv: {inventory[ticker]:+,.0f}, tau={tau_effective:.1f}s")
                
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
            print(f"\n⚠️  LIMIT VIOLATION! NET={current_net:+,.0f}, GROSS={current_gross:,.0f}")
        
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
                qty = int(min(abs(inventory[tkr]), 3 * MAX_ORDER))
                
                for _ in range((qty + MAX_ORDER - 1) // MAX_ORDER):
                    q = min(MAX_ORDER, qty)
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
                        mom_str = f"momentum={momentum_pct*100:+.1f}% {'⚠️ ' if is_adverse else ''}"
                    else:
                        mom_str = ""
                    
                    status = f"inv={inv:+,.0f} {mom_str}"
                    print(f"  {tkr}: {status}")
            
            net_status = "⚠️  OVER" if abs(current_net) > NET_LIMIT else ("⚠️  NEAR" if net_pct > 90 else "✓")
            gross_status = "⚠️  OVER" if current_gross > GROSS_LIMIT else ("⚠️  NEAR" if gross_pct > 90 else "✓")
            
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
        status = "✓ FLAT" if abs(inv) < 50 else f"⚠️  {inv:+,.0f} shares"
        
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
        print(f"\n⚠️  ⚠️  ⚠️   NET LIMIT VIOLATION! ⚠️  ⚠️  ⚠️ ")
        print(f"Exceeded by: {excess:,.0f} shares")
    
    if gross_violation:
        excess = final_gross - GROSS_LIMIT
        print(f"\n⚠️  ⚠️  ⚠️   GROSS LIMIT VIOLATION! ⚠️  ⚠️  ⚠️ ")
        print(f"Exceeded by: {excess:,.0f} shares")
    
    if not net_violation and not gross_violation:
        print(f"✓ No limit violations")
    
    print(f"\n--- Tender History ---")
    for tkr in tickers:
        if tender_history[tkr]:
            print(f"{tkr}: Accepted {len(tender_history[tkr])} tenders")
            for i, t in enumerate(tender_history[tkr], 1):
                print(f"  {i}. {t['action']} {t['qty']:.0f} @ ${t['price']:.2f}")
    
    print(f"\n--- Summary ---")
    print(f"Total Remaining Inventory: {total_remaining_inv:,.0f} shares")
    print(f"Total Cash P&L: ${total_pnl:+,.2f}")
    print(f"Tenders Accepted: {accepted_global}/5")
    
    if total_remaining_inv > 500:
        print(f"\n⚠️  WARNING: {total_remaining_inv:,.0f} shares remaining")
    elif total_remaining_inv < 100:
        print(f"\n✓ Excellent! Final inventory < 100 shares")
    
    print(f"{'='*60}")
