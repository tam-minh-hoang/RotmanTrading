#!/usr/bin/env python
# coding: utf-8

"""
Improved Tender Scoring System
Addresses:
- Less aggressive tender rejection
- Better time-to-unwind assessment
- Diversification benefits
- 4th tender should almost always be accepted
- 5th tender selectively accepted based on actual risk
"""

import numpy as np

# ------------------------------------------------------------
# Risk Assessment
# ------------------------------------------------------------
def assess_unwind_capacity(ticker, inv, mid, spread, book, time_remaining):
    """
    Estimate how much inventory can be unwound in the given time.
    
    Returns:
    --------
    capacity : float
        Estimated shares that can be unwound before time expires
    """
    # Calculate available liquidity in the book
    bid = book.get("bid", [])
    ask = book.get("ask", [])
    
    side_to_check = bid if inv > 0 else ask
    
    # Sum up top 5 levels of liquidity
    available_liquidity = sum(
        level.get("quantity", 0) 
        for level in side_to_check[:5]
    )
    
    # Estimate unwinding rate: assume we can trade 20-30% of available liquidity per second
    # This is conservative but realistic for limit order execution
    unwind_rate = available_liquidity * 0.25  # shares per second
    
    # Total capacity over time remaining
    capacity = unwind_rate * time_remaining
    
    return capacity


def check_position_limits(current_positions, tender_qty, tender_action, ticker):
    """
    Check if accepting tender would violate position limits.
    
    Limits:
    - Net: 100,000 shares
    - Gross: 250,000 shares
    
    Returns:
    --------
    (within_net, within_gross, projected_net, projected_gross)
    """
    NET_LIMIT = 100_000
    GROSS_LIMIT = 250_000
    
    # Calculate current net and gross
    current_net = sum(current_positions.values())
    current_gross = sum(abs(p) for p in current_positions.values())
    
    # Project after tender
    tender_signed = tender_qty if tender_action == "BUY" else -tender_qty
    projected_positions = current_positions.copy()
    projected_positions[ticker] = projected_positions.get(ticker, 0.0) + tender_signed
    
    projected_net = sum(projected_positions.values())
    projected_gross = sum(abs(p) for p in projected_positions.values())
    
    within_net = abs(projected_net) <= NET_LIMIT
    within_gross = projected_gross <= GROSS_LIMIT
    
    return within_net, within_gross, projected_net, projected_gross


# ------------------------------------------------------------
# Core Scoring Logic - Improved
# ------------------------------------------------------------
def score_tender_improved(tender, now, current_positions, book, mid, spread, 
                         eta, time_remaining, tenders_accepted, tender_number=None):
    """
    Improved tender scoring that's less conservative and accounts for:
    - Time available to unwind
    - Diversification across tickers
    - Progressive acceptance (4th almost always, 5th selective)
    - Actual unwinding capacity
    
    Parameters
    ----------
    tender : dict
        Tender details from API
    now : float
        Current elapsed time (seconds)
    current_positions : dict
        {ticker: position} for all tickers
    book : dict
        Current order book for the tender's ticker
    mid, spread, eta : float
        Market parameters
    time_remaining : float
        Seconds left in the case
    tenders_accepted : int
        Number of tenders already accepted
    tender_number : int or None
        Which tender this is (1-5) if known
    
    Returns
    -------
    (accept, score, reason)
        accept : bool
            Whether to accept the tender
        score : float
            Numerical score
        reason : str
            Human-readable explanation
    """
    
    # Extract tender details
    ticker = tender.get("ticker", "")
    px = tender.get("price")
    qty = tender.get("quantity", 0)
    action = tender.get("action", "")
    tid = tender.get("tender_id", "?")
    
    # Validation
    if not all([px, qty, action, ticker]):
        return False, -np.inf, "Invalid tender data"
    
    if not np.isfinite(mid) or not np.isfinite(spread):
        return False, -np.inf, "Invalid market data"
    
    # Check position limits
    tender_signed = qty if action == "BUY" else -qty
    within_net, within_gross, proj_net, proj_gross = check_position_limits(
        current_positions, qty, action, ticker
    )
    
    if not within_net:
        return False, -np.inf, f"Would violate net limit (projected: {proj_net:.0f}/100k)"
    
    if not within_gross:
        return False, -np.inf, f"Would violate gross limit (projected: {proj_gross:.0f}/250k)"
    
    # Calculate edge versus mid
    if action == "BUY":  # We're buying from institution
        # We want to buy below mid
        edge = mid - px
    else:  # We're selling to institution
        # We want to sell above mid
        edge = px - mid
    
    # Edge should be positive and meaningful
    edge_pct = edge / mid if mid > 0 else 0
    
    # Basic profitability check - edge should cover spread + some alpha
    min_edge_pct = (spread / mid) * 0.5  # At least half the spread
    
    if edge_pct < min_edge_pct:
        return False, -100, f"Edge too small ({edge_pct*100:.2f}% < {min_edge_pct*100:.2f}%)"
    
    # Assess unwinding capacity
    current_pos = current_positions.get(ticker, 0.0)
    projected_pos = current_pos + tender_signed
    
    unwind_capacity = assess_unwind_capacity(
        ticker, projected_pos, mid, spread, book, time_remaining
    )
    
    # Calculate risk score
    # Lower is better - represents how hard it will be to unwind
    required_unwind = abs(projected_pos)
    capacity_ratio = unwind_capacity / required_unwind if required_unwind > 0 else 10.0
    
    # Risk factors
    time_pressure = 1.0 / max(time_remaining, 1.0)  # Higher when less time
    size_pressure = required_unwind / 100_000  # Higher for larger positions
    
    # Progressive tender acceptance logic
    # Tenders 1-3: Accept if edge is good and capacity exists
    # Tender 4: Accept almost always (be aggressive)
    # Tender 5: Accept if edge is good OR we have capacity
    
    if tender_number == 4 or tenders_accepted == 3:
        # 4th tender: Very liberal acceptance
        if edge_pct > min_edge_pct * 0.7 and capacity_ratio > 0.5:
            score = edge_pct * qty - size_pressure * 10
            return True, score, f"4th tender - liberal acceptance (edge={edge_pct*100:.2f}%, cap_ratio={capacity_ratio:.1f})"
    
    if tender_number == 5 or tenders_accepted == 4:
        # 5th tender: Selective but still reasonable
        if edge_pct > min_edge_pct * 0.8 and capacity_ratio > 0.6:
            score = edge_pct * qty - size_pressure * 15
            return True, score, f"5th tender - selective acceptance (edge={edge_pct*100:.2f}%, cap_ratio={capacity_ratio:.1f})"
        else:
            return False, -50, f"5th tender - insufficient edge or capacity"
    
    # Tenders 1-3: Standard acceptance criteria
    if capacity_ratio < 0.7:
        return False, -75, f"Insufficient unwinding capacity (ratio={capacity_ratio:.2f})"
    
    # Calculate final score
    # Higher edge and better capacity = higher score
    score = (edge_pct * 1000 * qty) - (size_pressure * 50) - (time_pressure * 20)
    
    # Diversification bonus: if this ticker is different from our current largest position
    position_values = [(t, abs(p)) for t, p in current_positions.items()]
    if position_values:
        largest_ticker = max(position_values, key=lambda x: x[1])[0]
        if ticker != largest_ticker:
            score += 50  # Diversification bonus
    
    accept = score > 0
    reason = f"edge={edge_pct*100:.2f}%, cap_ratio={capacity_ratio:.1f}, score={score:.1f}"
    
    return accept, score, reason


# ------------------------------------------------------------
# Helper for logging
# ------------------------------------------------------------
def log_tender_decision(tender, accept, score, reason):
    """Log the tender decision."""
    tid = tender.get("tender_id", "?")
    ticker = tender.get("ticker", "?")
    action = tender.get("action", "?")
    qty = tender.get("quantity", 0)
    px = tender.get("price", 0)
    
    decision = "ACCEPT" if accept else "DECLINE"
    
    print(f"\n[TENDER {tid}] {decision}")
    print(f"  {ticker} {action} {qty:.0f} @ {px:.2f}")
    print(f"  Score: {score:.2f}")
    print(f"  Reason: {reason}")
