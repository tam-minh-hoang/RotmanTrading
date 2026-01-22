# Advanced Market Making Algorithm - ALGO2

A sophisticated multi-level market making bot with adaptive strategies for the RIT ALGO2 case.

## 🎯 Key Features

### ✅ Multi-Level Order Scaling
- Places 3-6 orders on each side of the book
- Pyramiding sizes (smaller as you go out)
- Captures passive fills across multiple price levels

### ✅ Time-Phased Strategy
- **Phase 1 (0-90s)**: Aggressive - tight spreads, capture volume
- **Phase 2 (90-210s)**: Balanced - manage inventory, steady profits
- **Phase 3 (210-300s)**: Unwind - flatten position, lock in gains

### ✅ Inventory Management
- Dynamic price skewing based on position
- Automatic size reduction when inventory grows
- One-sided quoting in Phase 3 for rapid unwinding

### ✅ Market Microstructure
- **Mid-price based**: Better than using LAST price
- **Volatility adjustment**: Widens spreads in volatile markets
- **Order book imbalance**: Adjusts for buying/selling pressure

### ✅ Risk Management
- Soft position limits (20k) to start unwinding early
- Hard position limits (25k) enforced
- Order size validation

## 🚀 Quick Start

### 1. Prerequisites
```bash
# Ensure you have the api_wrapper.py file in the correct location
# The bot expects it at: /mnt/user-data/uploads/api_wrapper.py
```

### 2. Run the Bot
```bash
python market_maker.py
```

### 3. Monitor Output
The bot prints status every ~1.5 seconds:
```
[45.2s] Phase 1 | Tick 301
Position: +12,500 | Fills: 234 | Volume: 125,000
Mid: $10.05 | Volatility: 1.23%
```

## ⚙️ Configuration

### Using Pre-built Configs
```python
# In market_maker.py, modify the main() function:

from strategy_configs import AggressiveConfig, ConservativeConfig

def main():
    config = AggressiveConfig()  # or ConservativeConfig, BalancedConfig, etc.
    mm = MarketMaker(config)
    mm.run()
```

### Available Strategies

| Strategy | Spreads | Sizes | Risk | Best For |
|----------|---------|-------|------|----------|
| **Conservative** | Wide | Small | Low | Risk-averse, volatile markets |
| **Balanced** | Medium | Medium | Medium | **Recommended for competition** |
| **Aggressive** | Tight | Large | High | Capturing volume, stable markets |
| **Scalper** | Very Tight | Large | Very High | High-frequency, many small trades |

### Custom Configuration
```python
# In market_maker.py:
def main():
    config = MarketMakerConfig()
    
    # Customize parameters
    config.NUM_LEVELS = 5
    config.PHASE_1_BASE_SPREAD = 0.04
    config.PHASE_1_BASE_SIZE = 3500
    config.SOFT_POSITION_LIMIT = 18000
    
    mm = MarketMaker(config)
    mm.run()
```

## 📊 Strategy Deep Dive

### How It Works

#### 1. Order Placement Logic
```
Every 150ms:
1. Cancel all existing orders (reset)
2. Get market data (order book, mid price)
3. Calculate adjustments:
   - Volatility multiplier
   - Order book imbalance
   - Inventory skew
4. Generate order ladder (3-6 levels per side)
5. Place orders
```

#### 2. Price Calculation
```python
# For each level i:
bid_price = mid - base_spread - (i * level_spacing) + inventory_skew + imbalance_adj
ask_price = mid + base_spread + (i * level_spacing) + inventory_skew + imbalance_adj

# Example with mid=$10.00, base_spread=0.03, spacing=0.02:
Level 1: Bid=$9.97, Ask=$10.03
Level 2: Bid=$9.95, Ask=$10.05
Level 3: Bid=$9.93, Ask=$10.07
Level 4: Bid=$9.91, Ask=$10.09
```

#### 3. Inventory Skewing
```python
# If position = +15,000 (long):
skew = -15000 * 0.0001 = -1.5 cents

# All prices shift down by 1.5 cents
# Makes selling more attractive, buying less attractive
# Helps unwind the position
```

#### 4. Size Adjustments
```python
# Base size decays by level
Level 1: 4000 shares (most competitive)
Level 2: 3200 shares (4000 * 0.8)
Level 3: 2560 shares (3200 * 0.8)
Level 4: 2048 shares (2560 * 0.8)

# Further reduced if inventory is skewed
if position > 10000:
    bid_sizes *= 0.5  # Don't accumulate more
    ask_sizes *= 1.0  # Normal sizes to sell
```

### Volatility Response
```python
# Calculate price range over last 20 ticks
volatility = (max_price - min_price) / avg_price

if volatility > 1.5%:
    spread *= 2.0  # Double the spread (protection)
elif volatility > 0.75%:
    spread *= 1.5  # Widen spread moderately
```

### Order Book Imbalance
```python
# Calculate imbalance from top 5 levels
imbalance = (bid_volume - ask_volume) / total_volume

if imbalance > 0.3:  # Heavy buying pressure
    # Price likely to rise
    ask_spread -= 0.02  # Tighten ask (get ahead of move)
    bid_spread += 0.02  # Widen bid (don't get run over)
```

## 🎓 Tuning Guide

### Common Issues & Solutions

#### Issue: Not getting filled
**Symptoms**: Zero or very few fills
**Solution**: 
- Decrease `BASE_SPREAD` (be more competitive)
- Increase `NUM_LEVELS` (more presence in book)
- Check if your spreads are too wide

#### Issue: Inventory too skewed
**Symptoms**: Position consistently hitting 20k+
**Solution**:
- Increase `INVENTORY_SKEW_FACTOR` (more aggressive unwinding)
- Decrease `SOFT_POSITION_LIMIT` (start unwinding earlier)
- Reduce `BASE_SIZE` (smaller positions)

#### Issue: Getting picked off in trends
**Symptoms**: Lots of fills on one side, losses accumulating
**Solution**:
- Increase `VOLATILITY_MULTIPLIER` (widen faster in volatility)
- Decrease `HIGH_VOLATILITY_THRESHOLD` (detect trends earlier)
- Consider more aggressive inventory skewing

#### Issue: Position doesn't flatten by end
**Symptoms**: Ending with large position
**Solution**:
- Move `PHASE_3_END` earlier (start unwinding sooner)
- Increase inventory skewing in Phase 3
- Check one-sided quoting logic

### Parameter Sensitivity

**Most Important** (tune these first):
1. `BASE_SPREAD` - Core profitability vs. fill rate trade-off
2. `INVENTORY_SKEW_FACTOR` - Critical for unwinding
3. `SOFT_POSITION_LIMIT` - When to start risk management
4. `BASE_SIZE` - Volume vs. inventory risk

**Moderate Impact**:
5. `NUM_LEVELS` - Order book presence
6. `LEVEL_SPACING` - Price coverage
7. `VOLATILITY_MULTIPLIER` - Risk adjustment

**Fine Tuning**:
8. Phase timing (when to switch strategies)
9. Size decay rates
10. Imbalance thresholds

## 🔬 Testing & Optimization

### Step-by-Step Testing

1. **Baseline Test**: Run with BalancedConfig
   - Record: Total fills, final position, P&L estimate
   
2. **Spread Test**: Try different spread widths
   - Too tight: Lots of fills, inventory risk
   - Too wide: Few fills, missed opportunities
   
3. **Inventory Test**: Monitor position management
   - Does it unwind fast enough?
   - Getting stuck long or short?
   
4. **Phase Test**: Adjust timing
   - Are you too aggressive early?
   - Unwinding fast enough late?

5. **Competition Test**: Run against simulated competitors
   - Are you getting undercut?
   - Are you capturing enough spread?

### Metrics to Track

- **Fill Rate**: Fills per minute (target: 50-100)
- **Position Range**: Min/max position (stay under 20k ideally)
- **Final Position**: Should be < 5000 shares
- **Avg Spread Captured**: Aim for 3-5 cents per round trip
- **Adverse Selection**: Getting picked off on only one side?

## 🏆 Competitive Advantages

This bot beats basic strategies because it:

1. **Adapts to market conditions** (not static)
2. **Manages inventory actively** (doesn't get stuck)
3. **Uses market microstructure signals** (imbalance, volatility)
4. **Scales orders efficiently** (more fills = more profit)
5. **Time-aware strategy** (aggressive early, safe late)

Most student bots will:
- Use fixed spreads (you adapt)
- Quote single levels (you scale)
- Wait for both sides to fill (you reset)
- Ignore inventory (you manage it)
- No unwinding plan (you have Phase 3)

## 🛠️ Advanced Modifications

### Adding More Sophistication

#### 1. Momentum Detection
```python
def detect_momentum(self):
    """Detect if market is trending"""
    if len(self.price_history) < 10:
        return 0
    
    recent_prices = list(self.price_history)[-10:]
    slope = (recent_prices[-1] - recent_prices[0]) / len(recent_prices)
    
    return slope  # Positive = uptrend, Negative = downtrend
```

#### 2. Time-of-Day Effects
```python
def get_urgency_factor(self):
    """Increase urgency to flatten as time runs out"""
    time_remaining = self.config.PHASE_3_END - self.get_elapsed_time()
    
    if time_remaining < 30:
        return 3.0  # Very urgent
    elif time_remaining < 60:
        return 2.0  # Somewhat urgent
    return 1.0
```

#### 3. Fill Rate Tracking
```python
def adjust_competitiveness(self):
    """Make spreads tighter if not getting filled"""
    fill_rate = self.total_fills / (self.tick_count / 10)  # Fills per second
    
    if fill_rate < 1.0:  # Too slow
        self.base_spread *= 0.9  # Tighten by 10%
    elif fill_rate > 3.0:  # Too fast (might be getting picked off)
        self.base_spread *= 1.1  # Widen by 10%
```

## 📝 Tips for Competition Day

1. **Test beforehand**: Run at least 5 simulations
2. **Watch the first 30s**: See how competitors behave
3. **Start conservative**: Can always adjust to more aggressive
4. **Monitor position**: Most important metric
5. **Don't panic**: Algorithm should handle volatility
6. **Have a backup**: Simplified version if something breaks

## 🐛 Troubleshooting

### Bot won't start
- Check API connection
- Verify api_wrapper.py path
- Ensure RIT server is running

### Orders not placing
- Check position limits
- Verify order sizes (100-5000 shares)
- Check prices (must be positive, reasonable)

### Crashes mid-run
- Check error messages
- Verify data types (int for qty, float for price)
- Test with smaller sizes first

## 📚 Additional Resources

- RIT API Documentation
- Case brief (included)
- Market microstructure theory
- Competition rules

---

**Good luck! 🚀**

Remember: The goal is consistent profitability with controlled risk, not maximum volume. Focus on finishing with a flat position and positive P&L.
