#!/usr/bin/env python
# coding: utf-8

# # Tender Scoring

# In[2]:


import numpy as np

# ------------------------------------------------------------
# Logging helper
# ------------------------------------------------------------
def log_fill(source, price, qty_signed, now):
    """Simple console fill logger."""
    print(f"[{source}] {now:6.1f}s | qty={qty_signed:+.0f} @ {price:.2f}")


# ------------------------------------------------------------
# Core scoring logic
# ------------------------------------------------------------
def score_tender(tender, now, inv, scheduler, mid, spread, eta):
    """
    Compute a 'score' for a tender based on its expected advantage vs
    Almgren–Chriss reference price and current inventory situation.

    Parameters
    ----------
    tender : dict
        Tender JSON from API (includes price, quantity, action, ticker).
    now : float
        Seconds elapsed since case start.
    inv : float
        Current signed inventory (+ long, – short).
    scheduler : ACScheduler
        Active A–C schedule object (may be temp when flat).
    mid, spread, eta : float
        Current market mid, bid–ask spread, and impact parameter.

    Returns
    -------
    (score, trade_qty)
        score : float
            Higher is better; accept tender if score > 0.
        trade_qty : float
            Signed quantity to trade if accepted.
    """

    # --- basic validation ---
    px = tender.get("price")
    q = tender.get("quantity")
    action = tender.get("action", "UNK")

    if px is None or q is None or not isinstance(px, (float, int)) or not isinstance(q, (float, int)):
        print("[score_tender] bad tender fields:", tender)
        return -np.inf, 0.0
    if not np.isfinite(mid):
        print("[score_tender] bad mid:", mid)
        return -np.inf, 0.0
    if eta is None or not np.isfinite(eta) or eta <= 0:
        print("[score_tender] bad eta:", eta)
        return -np.inf, 0.0
    if spread is None or not np.isfinite(spread) or spread <= 0:
        spread = 0.01

    # --- establish trading side ---
    # Positive scheduler.Q0 means we need to SELL to unwind (side=+1)
    # Negative means we need to BUY to cover (side=-1)
    # Flat means we can take either side.
    if abs(scheduler.Q0) < 1e-6:
        side = 0  # neutral
    elif scheduler.Q0 > 0:
        side = +1
    else:
        side = -1

    # --- target trading rate (v*) ---
    v_star = abs(scheduler.target_rate(now))
    if not np.isfinite(v_star):
        v_star = 0.0

    # --- compute reference execution price ---
    # Mid ± half-spread ± eta * v* depending on side
    if side == +1:   # we are selling
        ref_price = mid - (spread / 2.0) - eta * v_star
    elif side == -1: # we are buying
        ref_price = mid + (spread / 2.0) + eta * v_star
    else:            # flat: neutral reference is just mid
        ref_price = mid

    # --- directional compatibility ---
    # We only take tenders that move us toward flat or open a position if flat.
    compat = (
        (side == 0) or
        (side == +1 and action == "BUY") or
        (side == -1 and action == "SELL")
    )
    if not compat:
        return -np.inf, 0.0

    # --- compute edge ---
    # Positive edge means the tender improves our execution vs reference.
    edge = (px - ref_price)
    if action == "SELL":
        edge *= -1  # for sells, higher px is better

    # --- penalty terms ---
    target_inv = scheduler.target_inventory(now)
    lag = abs(inv) - abs(target_inv)
    overshoot = max(q - abs(inv), 0.0)

    # --- final score ---
    score = edge * q - 0.5 * overshoot * 0.01 - 0.001 * lag

    # --- determine signed trade qty ---
    if action == "BUY":
        trade_qty = +abs(q)
    else:
        trade_qty = -abs(q)

    # --- debug output (comment out if noisy) ---
    print(
        f"[{tender['ticker']}] inv={inv:+.0f}, side={side:+.0f}, "
        f"mid={mid:.2f}, ref={ref_price:.2f}, px={px:.2f}, edge={edge:.5f}, "
        f"score={score:.2f}"
    )

    return score, trade_qty

