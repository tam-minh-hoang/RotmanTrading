#!/usr/bin/env python3
"""
Market Maker Testing Utility

Simulates market conditions to test strategy logic without live trading
"""

import random
import time
from market_maker import MarketMakerConfig


class MockMarket:
    """Simulates a simple market with order book"""
    
    def __init__(self, initial_price=10.00):
        self.price = initial_price
        self.volatility = 0.01
        self.trend = 0
        
    def update(self):
        """Update market price with random walk"""
        # Random walk with slight trend
        change = random.gauss(self.trend, self.volatility)
        self.price += change
        self.price = max(1.0, self.price)  # Don't go negative
        
        # Occasionally change trend
        if random.random() < 0.05:
            self.trend = random.gauss(0, 0.001)
    
    def get_book(self):
        """Generate a simulated order book"""
        spread = 0.10
        
        # Generate 5 levels of bids and asks
        bids = []
        asks = []
        
        for i in range(5):
            bid_price = round(self.price - spread/2 - i*0.02, 2)
            ask_price = round(self.price + spread/2 + i*0.02, 2)
            
            # Random volumes
            bid_qty = random.randint(1000, 5000)
            ask_qty = random.randint(1000, 5000)
            
            bids.append({'price': bid_price, 'quantity': bid_qty})
            asks.append({'price': ask_price, 'quantity': ask_qty})
        
        return {'bids': bids, 'asks': asks}


def test_strategy_logic():
    """Test strategy calculations without live trading"""
    
    print("="*60)
    print("STRATEGY LOGIC TEST")
    print("="*60)
    
    config = MarketMakerConfig()
    market = MockMarket()
    
    # Simulate different scenarios
    scenarios = [
        {"position": 0, "phase": 1, "name": "Phase 1 - Neutral"},
        {"position": 15000, "phase": 2, "name": "Phase 2 - Long Position"},
        {"position": -12000, "phase": 2, "name": "Phase 2 - Short Position"},
        {"position": 18000, "phase": 3, "name": "Phase 3 - Unwinding Long"},
        {"position": -18000, "phase": 3, "name": "Phase 3 - Unwinding Short"},
    ]
    
    for scenario in scenarios:
        print(f"\n{scenario['name']}")
        print("-"*60)
        
        # Simulate market data
        book = market.get_book()
        mid = (book['bids'][0]['price'] + book['asks'][0]['price']) / 2
        
        print(f"Market Mid: ${mid:.2f}")
        print(f"Position: {scenario['position']:+,} shares")
        
        # Calculate spreads based on phase
        if scenario['phase'] == 1:
            base_spread = config.PHASE_1_BASE_SPREAD
            level_spacing = config.PHASE_1_LEVEL_SPACING
            base_size = config.PHASE_1_BASE_SIZE
        elif scenario['phase'] == 2:
            base_spread = config.PHASE_2_BASE_SPREAD
            level_spacing = config.PHASE_2_LEVEL_SPACING
            base_size = config.PHASE_2_BASE_SIZE
        else:
            base_spread = config.PHASE_3_BASE_SPREAD
            level_spacing = config.PHASE_3_LEVEL_SPACING
            base_size = config.PHASE_3_BASE_SIZE
        
        # Calculate inventory skew
        inventory_skew = -scenario['position'] * config.INVENTORY_SKEW_FACTOR
        
        print(f"Base Spread: ${base_spread:.2f}")
        print(f"Inventory Skew: ${inventory_skew:.4f}")
        
        # Generate order levels
        print(f"\nOrder Ladder ({config.NUM_LEVELS} levels):")
        
        # Check if one-sided
        if scenario['phase'] == 3 and abs(scenario['position']) > 5000:
            if scenario['position'] > 0:
                print("  [ONE-SIDED: Asks only to unwind long position]")
                for i in range(config.NUM_LEVELS):
                    price = mid + base_spread + (i * level_spacing) + inventory_skew
                    print(f"  ASK Level {i+1}: ${price:.2f}")
            else:
                print("  [ONE-SIDED: Bids only to unwind short position]")
                for i in range(config.NUM_LEVELS):
                    price = mid - base_spread - (i * level_spacing) + inventory_skew
                    print(f"  BID Level {i+1}: ${price:.2f}")
        else:
            # Two-sided
            for i in range(config.NUM_LEVELS):
                bid_price = mid - base_spread - (i * level_spacing) + inventory_skew
                ask_price = mid + base_spread + (i * level_spacing) + inventory_skew
                print(f"  Level {i+1}: BID ${bid_price:.2f} | ASK ${ask_price:.2f}")
        
        time.sleep(1)
    
    print("\n" + "="*60)
    print("TEST COMPLETE")
    print("="*60)


def test_volatility_response():
    """Test how strategy responds to different volatility levels"""
    
    print("\n" + "="*60)
    print("VOLATILITY RESPONSE TEST")
    print("="*60)
    
    config = MarketMakerConfig()
    
    volatility_scenarios = [
        {"vol": 0.005, "name": "Low Volatility"},
        {"vol": 0.010, "name": "Normal Volatility"},
        {"vol": 0.020, "name": "High Volatility"},
        {"vol": 0.040, "name": "Extreme Volatility"},
    ]
    
    for scenario in volatility_scenarios:
        print(f"\n{scenario['name']} ({scenario['vol']*100:.1f}%)")
        print("-"*60)
        
        vol = scenario['vol']
        base_spread = config.PHASE_2_BASE_SPREAD
        
        # Apply volatility multiplier
        if vol > config.HIGH_VOLATILITY_THRESHOLD:
            adjusted_spread = base_spread * config.VOLATILITY_MULTIPLIER
        elif vol > config.HIGH_VOLATILITY_THRESHOLD / 2:
            adjusted_spread = base_spread * 1.5
        else:
            adjusted_spread = base_spread
        
        print(f"Base Spread: ${base_spread:.2f}")
        print(f"Adjusted Spread: ${adjusted_spread:.2f}")
        print(f"Multiplier: {adjusted_spread/base_spread:.1f}x")
        
        time.sleep(0.5)
    
    print("\n" + "="*60)


def test_imbalance_response():
    """Test order book imbalance detection"""
    
    print("\n" + "="*60)
    print("ORDER BOOK IMBALANCE TEST")
    print("="*60)
    
    config = MarketMakerConfig()
    
    imbalance_scenarios = [
        {"bid_vol": 25000, "ask_vol": 25000, "name": "Balanced Book"},
        {"bid_vol": 40000, "ask_vol": 20000, "name": "Heavy Bid Side"},
        {"bid_vol": 15000, "ask_vol": 35000, "name": "Heavy Ask Side"},
        {"bid_vol": 50000, "ask_vol": 10000, "name": "Extreme Bid Imbalance"},
    ]
    
    for scenario in imbalance_scenarios:
        print(f"\n{scenario['name']}")
        print("-"*60)
        
        bid_vol = scenario['bid_vol']
        ask_vol = scenario['ask_vol']
        total_vol = bid_vol + ask_vol
        
        imbalance = (bid_vol - ask_vol) / total_vol
        
        print(f"Bid Volume: {bid_vol:,}")
        print(f"Ask Volume: {ask_vol:,}")
        print(f"Imbalance: {imbalance:+.2f}")
        
        # Determine adjustment
        if abs(imbalance) > config.IMBALANCE_THRESHOLD:
            adjustment = config.IMBALANCE_SPREAD_ADJUSTMENT
            if imbalance > 0:
                print(f"Action: Tighten ask by ${adjustment:.2f}, widen bid by ${adjustment:.2f}")
                print("Reason: Heavy buying pressure, price likely to rise")
            else:
                print(f"Action: Tighten bid by ${adjustment:.2f}, widen ask by ${adjustment:.2f}")
                print("Reason: Heavy selling pressure, price likely to fall")
        else:
            print("Action: No adjustment needed")
        
        time.sleep(0.5)
    
    print("\n" + "="*60)


def test_position_limits():
    """Test position limit checks"""
    
    print("\n" + "="*60)
    print("POSITION LIMIT TEST")
    print("="*60)
    
    config = MarketMakerConfig()
    
    positions = [0, 5000, 10000, 15000, 20000, 23000, 25000]
    
    for position in positions:
        print(f"\nPosition: {position:+,} shares")
        print("-"*40)
        
        if position >= config.HARD_POSITION_LIMIT:
            print("⛔ HARD LIMIT REACHED - No new buy orders!")
        elif position >= config.SOFT_POSITION_LIMIT:
            print("⚠️  SOFT LIMIT REACHED - Begin unwinding")
            urgency = (position - config.SOFT_POSITION_LIMIT) / config.SOFT_POSITION_LIMIT
            print(f"   Urgency: {urgency:.1%}")
        elif position >= config.SOFT_POSITION_LIMIT * 0.5:
            print("⚡ CAUTION - Approaching soft limit")
        else:
            print("✅ Normal trading range")
    
    print("\n" + "="*60)


def compare_configs():
    """Compare different configuration strategies"""
    
    print("\n" + "="*60)
    print("CONFIGURATION COMPARISON")
    print("="*60)
    
    from strategy_configs import ConservativeConfig, BalancedConfig, AggressiveConfig
    
    configs = [
        ("Conservative", ConservativeConfig()),
        ("Balanced", BalancedConfig()),
        ("Aggressive", AggressiveConfig()),
    ]
    
    print(f"\n{'Parameter':<30} {'Conservative':>15} {'Balanced':>15} {'Aggressive':>15}")
    print("-"*80)
    
    params = [
        ('Phase 1 Spread', 'PHASE_1_BASE_SPREAD'),
        ('Phase 1 Size', 'PHASE_1_BASE_SIZE'),
        ('Number of Levels', 'NUM_LEVELS'),
        ('Soft Position Limit', 'SOFT_POSITION_LIMIT'),
        ('Inventory Skew Factor', 'INVENTORY_SKEW_FACTOR'),
        ('Volatility Multiplier', 'VOLATILITY_MULTIPLIER'),
    ]
    
    for param_name, param_attr in params:
        values = [f"${getattr(cfg, param_attr):.4f}" if 'SPREAD' in param_attr or 'FACTOR' in param_attr 
                 else f"{getattr(cfg, param_attr):,}" 
                 for name, cfg in configs]
        print(f"{param_name:<30} {values[0]:>15} {values[1]:>15} {values[2]:>15}")
    
    print("\n" + "="*60)


def main():
    """Run all tests"""
    
    print("\n" + "🧪 MARKET MAKER TESTING SUITE 🧪\n")
    
    tests = [
        ("Strategy Logic", test_strategy_logic),
        ("Volatility Response", test_volatility_response),
        ("Order Book Imbalance", test_imbalance_response),
        ("Position Limits", test_position_limits),
        ("Config Comparison", compare_configs),
    ]
    
    print("Available tests:")
    for i, (name, func) in enumerate(tests, 1):
        print(f"  {i}. {name}")
    print(f"  {len(tests)+1}. Run all tests")
    print("  0. Exit")
    
    try:
        choice = input("\nSelect test (0-{}): ".format(len(tests)+1))
        choice = int(choice)
        
        if choice == 0:
            return
        elif choice == len(tests) + 1:
            for name, func in tests:
                func()
                time.sleep(1)
        elif 1 <= choice <= len(tests):
            tests[choice-1][1]()
        else:
            print("Invalid choice")
    
    except (ValueError, KeyboardInterrupt):
        print("\nExiting...")


if __name__ == "__main__":
    main()
