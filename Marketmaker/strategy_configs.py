"""
Strategy Configuration Presets

Copy one of these configs to the main file to test different strategies
"""

class ConservativeConfig:
    """Conservative strategy - wider spreads, safer"""
    
    TICKER = "ALGO"
    POLL_INTERVAL = 0.15
    
    HARD_POSITION_LIMIT = 25000
    SOFT_POSITION_LIMIT = 18000  # More conservative
    
    PHASE_1_END = 90
    PHASE_2_END = 210
    PHASE_3_END = 300
    
    NUM_LEVELS = 3  # Fewer levels
    
    # Wider spreads, smaller sizes
    PHASE_1_BASE_SPREAD = 0.05
    PHASE_1_LEVEL_SPACING = 0.03
    PHASE_1_BASE_SIZE = 3000
    PHASE_1_SIZE_DECAY = 0.75
    
    PHASE_2_BASE_SPREAD = 0.07
    PHASE_2_LEVEL_SPACING = 0.04
    PHASE_2_BASE_SIZE = 2500
    PHASE_2_SIZE_DECAY = 0.7
    
    PHASE_3_BASE_SPREAD = 0.10
    PHASE_3_LEVEL_SPACING = 0.05
    PHASE_3_BASE_SIZE = 2000
    PHASE_3_SIZE_DECAY = 0.65
    
    INVENTORY_SKEW_FACTOR = 0.00015  # More aggressive skewing
    INVENTORY_SIZE_REDUCTION = 0.6
    
    VOLATILITY_WINDOW = 20
    VOLATILITY_MULTIPLIER = 2.5
    HIGH_VOLATILITY_THRESHOLD = 0.015
    
    IMBALANCE_THRESHOLD = 0.3
    IMBALANCE_SPREAD_ADJUSTMENT = 0.02


class AggressiveConfig:
    """Aggressive strategy - tight spreads, capture volume"""
    
    TICKER = "ALGO"
    POLL_INTERVAL = 0.15
    
    HARD_POSITION_LIMIT = 25000
    SOFT_POSITION_LIMIT = 22000  # More tolerant of inventory
    
    PHASE_1_END = 120  # Longer aggressive phase
    PHASE_2_END = 240
    PHASE_3_END = 300
    
    NUM_LEVELS = 5  # More levels
    
    # Tighter spreads, larger sizes
    PHASE_1_BASE_SPREAD = 0.02
    PHASE_1_LEVEL_SPACING = 0.015
    PHASE_1_BASE_SIZE = 5000
    PHASE_1_SIZE_DECAY = 0.85
    
    PHASE_2_BASE_SPREAD = 0.04
    PHASE_2_LEVEL_SPACING = 0.025
    PHASE_2_BASE_SIZE = 4000
    PHASE_2_SIZE_DECAY = 0.8
    
    PHASE_3_BASE_SPREAD = 0.06
    PHASE_3_LEVEL_SPACING = 0.035
    PHASE_3_BASE_SIZE = 3000
    PHASE_3_SIZE_DECAY = 0.75
    
    INVENTORY_SKEW_FACTOR = 0.00008  # Less aggressive skewing
    INVENTORY_SIZE_REDUCTION = 0.4
    
    VOLATILITY_WINDOW = 15  # React faster
    VOLATILITY_MULTIPLIER = 1.8
    HIGH_VOLATILITY_THRESHOLD = 0.02
    
    IMBALANCE_THRESHOLD = 0.25  # React to smaller imbalances
    IMBALANCE_SPREAD_ADJUSTMENT = 0.015


class BalancedConfig:
    """Balanced strategy - default, recommended for competition"""
    
    TICKER = "ALGO"
    POLL_INTERVAL = 0.15
    
    HARD_POSITION_LIMIT = 25000
    SOFT_POSITION_LIMIT = 20000
    
    PHASE_1_END = 90
    PHASE_2_END = 210
    PHASE_3_END = 300
    
    NUM_LEVELS = 4
    
    # This is the default from the main file
    PHASE_1_BASE_SPREAD = 0.03
    PHASE_1_LEVEL_SPACING = 0.02
    PHASE_1_BASE_SIZE = 4000
    PHASE_1_SIZE_DECAY = 0.8
    
    PHASE_2_BASE_SPREAD = 0.05
    PHASE_2_LEVEL_SPACING = 0.03
    PHASE_2_BASE_SIZE = 3000
    PHASE_2_SIZE_DECAY = 0.75
    
    PHASE_3_BASE_SPREAD = 0.07
    PHASE_3_LEVEL_SPACING = 0.04
    PHASE_3_BASE_SIZE = 2000
    PHASE_3_SIZE_DECAY = 0.7
    
    INVENTORY_SKEW_FACTOR = 0.0001
    INVENTORY_SIZE_REDUCTION = 0.5
    
    VOLATILITY_WINDOW = 20
    VOLATILITY_MULTIPLIER = 2.0
    HIGH_VOLATILITY_THRESHOLD = 0.015
    
    IMBALANCE_THRESHOLD = 0.3
    IMBALANCE_SPREAD_ADJUSTMENT = 0.02


class ScalperConfig:
    """Ultra-aggressive scalping - many small trades"""
    
    TICKER = "ALGO"
    POLL_INTERVAL = 0.15
    
    HARD_POSITION_LIMIT = 25000
    SOFT_POSITION_LIMIT = 23000
    
    PHASE_1_END = 150  # Very long aggressive phase
    PHASE_2_END = 270
    PHASE_3_END = 300
    
    NUM_LEVELS = 6  # Many levels
    
    # Very tight spreads
    PHASE_1_BASE_SPREAD = 0.01
    PHASE_1_LEVEL_SPACING = 0.01
    PHASE_1_BASE_SIZE = 4000
    PHASE_1_SIZE_DECAY = 0.9  # Similar sizes across levels
    
    PHASE_2_BASE_SPREAD = 0.02
    PHASE_2_LEVEL_SPACING = 0.015
    PHASE_2_BASE_SIZE = 3500
    PHASE_2_SIZE_DECAY = 0.85
    
    PHASE_3_BASE_SPREAD = 0.04
    PHASE_3_LEVEL_SPACING = 0.025
    PHASE_3_BASE_SIZE = 2500
    PHASE_3_SIZE_DECAY = 0.8
    
    INVENTORY_SKEW_FACTOR = 0.00005  # Very light skewing
    INVENTORY_SIZE_REDUCTION = 0.3
    
    VOLATILITY_WINDOW = 10  # React very fast
    VOLATILITY_MULTIPLIER = 1.5
    HIGH_VOLATILITY_THRESHOLD = 0.025
    
    IMBALANCE_THRESHOLD = 0.2  # React to small imbalances
    IMBALANCE_SPREAD_ADJUSTMENT = 0.01


"""
TUNING GUIDE:

1. SPREAD TUNING:
   - Tighter spreads = more fills but more risk
   - Wider spreads = fewer fills but safer
   - Start balanced, then adjust based on competition

2. SIZE TUNING:
   - Larger sizes = more P&L per trade but more inventory risk
   - Smaller sizes = safer but less profit
   - Watch your position limits!

3. LEVEL SPACING:
   - Tighter spacing = more concentrated liquidity
   - Wider spacing = cover more price range
   - Depends on how volatile the market is

4. INVENTORY SKEW:
   - Higher factor = faster unwinding but worse prices
   - Lower factor = slower unwinding but better prices
   - Balance based on market conditions

5. PHASE TIMING:
   - Longer Phase 1 = more profit potential but more risk
   - Longer Phase 3 = safer unwinding
   - Adjust based on observed market behavior

6. NUMBER OF LEVELS:
   - More levels = more orders = more fills
   - Fewer levels = simpler, easier to manage
   - Consider API rate limits

RECOMMENDED TESTING APPROACH:
1. Start with BalancedConfig
2. Run one simulation
3. Analyze: Did you get filled? Was position too skewed? P&L?
4. Adjust ONE parameter at a time
5. Re-test
6. Repeat until optimized
"""
