#!/usr/bin/env python
"""
Parameter Calibration for Liability Trading

Use this to estimate proper sigma and eta values from your historical data.
"""

import numpy as np
import pandas as pd

def calibrate_sigma(price_series, tick_interval_seconds=0.25):
    """
    Calculate realized volatility (sigma) per sqrt(second)
    
    Parameters:
    - price_series: array of mid prices
    - tick_interval_seconds: time between prices
    
    Returns:
    - sigma: volatility per sqrt(second)
    """
    # Calculate log returns
    returns = np.diff(np.log(price_series))
    
    # Realized volatility per period
    vol_per_tick = np.std(returns)
    
    # Convert to per sqrt(second)
    sigma = vol_per_tick / np.sqrt(tick_interval_seconds)
    
    return sigma


def calibrate_eta(spreads, depths, quantities=None):
    """
    Estimate temporary impact parameter (eta)
    
    From Kyle's lambda: price impact = lambda * quantity
    We use: impact = eta * rate, where rate = qty / time
    
    Parameters:
    - spreads: array of bid-ask spreads
    - depths: array of total depth (bid_size + ask_size) at best level
    - quantities: optional array of trade sizes
    
    Returns:
    - eta: temporary impact coefficient
    """
    # Simple model: eta ≈ average_spread / average_depth
    # This captures the idea that impact depends on spread and available liquidity
    
    avg_spread = np.mean(spreads)
    avg_depth = np.mean(depths)
    
    # Base estimate
    eta_estimate = avg_spread / avg_depth
    
    # Adjust if we have quantity data
    if quantities is not None:
        avg_qty = np.mean(quantities)
        # Scale by typical quantity relative to depth
        qty_ratio = avg_qty / avg_depth
        eta_estimate *= (1 + qty_ratio * 0.5)  # adjustment factor
    
    return eta_estimate


def estimate_from_case_description():
    """
    Rough estimates based on case description:
    - 5-minute period simulates 1 week
    - Stocks expected to move 10-15% 
    - CRZY around $10, TAME around $25
    """
    
    # Time scaling: 5 minutes = 1 week = 5*24 trading days = 120 hours
    # So each second ~ 24 minutes of real time
    
    # If stock moves 10-15% in a week with daily vol of ~2%, 
    # weekly vol = sqrt(5) * daily vol ≈ sqrt(5) * 0.02 ≈ 0.045 = 4.5%
    
    # In simulation, this happens in 300 seconds
    # So vol per sqrt(300s) = 0.045
    # Vol per sqrt(1s) = 0.045 / sqrt(300) ≈ 0.0026
    
    print("=== VOLATILITY ESTIMATES ===")
    print("\nBased on case description (10-15% move in 5 minutes):")
    
    for name, weekly_vol in [("Conservative (10%)", 0.10), ("Aggressive (15%)", 0.15)]:
        sigma = weekly_vol / np.sqrt(300)
        print(f"  {name}: sigma = {sigma:.6f} per sqrt(second)")
    
    print("\n=== IMPACT ESTIMATES ===")
    print("\nTypical spreads observed:")
    print("  CRZY (mid ~$10): $0.02-0.05 spread, ~10k depth")
    print("  TAME (mid ~$25): $0.03-0.08 spread, ~8k depth")
    
    print("\nEstimated eta values:")
    
    # CRZY
    eta_crzy_low = 0.02 / 10000
    eta_crzy_high = 0.05 / 10000
    print(f"  CRZY: {eta_crzy_low:.2e} to {eta_crzy_high:.2e}")
    
    # TAME
    eta_tame_low = 0.03 / 8000
    eta_tame_high = 0.08 / 8000
    print(f"  TAME: {eta_tame_low:.2e} to {eta_tame_high:.2e}")
    
    print("\n=== RECOMMENDED STARTING VALUES ===")
    print("\nTICKERS = {")
    print(f"    'CRZY': {{")
    print(f"        'sigma': {0.125 / np.sqrt(300):.6f},  # ~12.5% weekly move")
    print(f"        'eta': {0.035 / 9000:.2e},     # mid-range estimate")
    print(f"        'max_order': 25_000")
    print(f"    }},")
    print(f"    'TAME': {{")
    print(f"        'sigma': {0.125 / np.sqrt(300):.6f},  # ~12.5% weekly move")
    print(f"        'eta': {0.055 / 7500:.2e},     # mid-range estimate")
    print(f"        'max_order': 10_000")
    print(f"    }},")
    print("}")


def example_calibration_from_data():
    """
    Example showing how to calibrate from your recorded data
    """
    print("\n=== EXAMPLE: HOW TO USE YOUR DATA ===\n")
    
    print("If you have logged data from a case, use it like this:\n")
    
    print("""
# Load your data (example)
df = pd.read_csv('case_data.csv')

# Calculate sigma from price movements
crzy_prices = df[df['ticker'] == 'CRZY']['mid_price'].values
sigma_crzy = calibrate_sigma(crzy_prices, tick_interval_seconds=0.25)
print(f"CRZY sigma: {sigma_crzy:.6f}")

# Calculate eta from spread and depth
crzy_data = df[df['ticker'] == 'CRZY']
spreads = crzy_data['ask'] - crzy_data['bid']
depths = crzy_data['bid_size'] + crzy_data['ask_size']
eta_crzy = calibrate_eta(spreads, depths)
print(f"CRZY eta: {eta_crzy:.2e}")

# Repeat for TAME
tame_prices = df[df['ticker'] == 'TAME']['mid_price'].values
sigma_tame = calibrate_sigma(tame_prices)

tame_data = df[df['ticker'] == 'TAME']
spreads = tame_data['ask'] - tame_data['bid']
depths = tame_data['bid_size'] + tame_data['ask_size']
eta_tame = calibrate_eta(spreads, depths)
    """)


if __name__ == "__main__":
    estimate_from_case_description()
    example_calibration_from_data()
    
    print("\n" + "="*70)
    print("NEXT STEPS:")
    print("="*70)
    print("1. Run one case and record mid prices, spreads, and depths")
    print("2. Use calibrate_sigma() and calibrate_eta() functions")
    print("3. Update TICKERS dict in improved_liability_trader.py")
    print("4. Test with new parameters and iterate")
    print("="*70)
