#!/usr/bin/env python3
"""
Comprehensive analysis of trading bot performance to identify improvement opportunities
"""

import json
import numpy as np
from collections import defaultdict

# Load data
with open('/mnt/user-data/uploads/summary_statistics.json', 'r') as f:
    data = json.load(f)

all_results = data['all_results']
summary = data['summary']

print("=" * 80)
print("COMPREHENSIVE PERFORMANCE ANALYSIS - 70 RUNS")
print("=" * 80)

# ============================================================================
# 1. OVERALL PERFORMANCE METRICS
# ============================================================================
print("\n" + "="*80)
print("1. OVERALL PERFORMANCE")
print("="*80)

pnls = [r['total_pnl'] for r in all_results]
mean_pnl = np.mean(pnls)
median_pnl = np.median(pnls)
std_pnl = np.std(pnls)
min_pnl = np.min(pnls)
max_pnl = np.max(pnls)

print(f"Total P&L:        ${sum(pnls):,.2f}")
print(f"Mean P&L:         ${mean_pnl:,.2f}")
print(f"Median P&L:       ${median_pnl:,.2f}")
print(f"Std Dev:          ${std_pnl:,.2f}")
print(f"Min P&L:          ${min_pnl:,.2f}")
print(f"Max P&L:          ${max_pnl:,.2f}")
print(f"Win Rate:         {summary['pnl']['positive_runs']}/{summary['total_runs']} ({summary['pnl']['positive_runs']/summary['total_runs']*100:.1f}%)")
print(f"Clean Exits:      {summary['inventory']['clean_exits']}/{summary['total_runs']} ({summary['inventory']['clean_exits']/summary['total_runs']*100:.1f}%)")
print(f"No Violations:    {summary['violations']['clean_runs']}/{summary['total_runs']} ({summary['violations']['clean_runs']/summary['total_runs']*100:.1f}%)")

# ============================================================================
# 2. TENDER ACCEPTANCE ANALYSIS
# ============================================================================
print("\n" + "="*80)
print("2. TENDER ACCEPTANCE PATTERNS")
print("="*80)

tenders_4 = [r for r in all_results if r['tenders_accepted'] == 4]
tenders_5 = [r for r in all_results if r['tenders_accepted'] == 5]

pnl_4_tenders = [r['total_pnl'] for r in tenders_4]
pnl_5_tenders = [r['total_pnl'] for r in tenders_5]

print(f"4 Tenders Accepted: {len(tenders_4)} runs")
print(f"  Mean P&L:  ${np.mean(pnl_4_tenders):,.2f}")
print(f"  Median:    ${np.median(pnl_4_tenders):,.2f}")
print(f"  Std Dev:   ${np.std(pnl_4_tenders):,.2f}")
print(f"  Win Rate:  {sum(1 for p in pnl_4_tenders if p > 0)}/{len(pnl_4_tenders)} ({sum(1 for p in pnl_4_tenders if p > 0)/len(pnl_4_tenders)*100:.1f}%)")

print(f"\n5 Tenders Accepted: {len(tenders_5)} runs")
print(f"  Mean P&L:  ${np.mean(pnl_5_tenders):,.2f}")
print(f"  Median:    ${np.median(pnl_5_tenders):,.2f}")
print(f"  Std Dev:   ${np.std(pnl_5_tenders):,.2f}")
print(f"  Win Rate:  {sum(1 for p in pnl_5_tenders if p > 0)}/{len(pnl_5_tenders)} ({sum(1 for p in pnl_5_tenders if p > 0)/len(pnl_5_tenders)*100:.1f}%)")

print(f"\n⚠️  INSIGHT: 5-tender runs have {'HIGHER' if np.mean(pnl_5_tenders) > np.mean(pnl_4_tenders) else 'LOWER'} mean P&L")
print(f"   Difference: ${np.mean(pnl_5_tenders) - np.mean(pnl_4_tenders):,.2f}")

# ============================================================================
# 3. PER-TICKER PERFORMANCE
# ============================================================================
print("\n" + "="*80)
print("3. PER-TICKER PERFORMANCE")
print("="*80)

crzy_pnls = [r['tickers']['CRZY']['cash'] for r in all_results]
tame_pnls = [r['tickers']['TAME']['cash'] for r in all_results]

print("CRZY Performance:")
print(f"  Mean P&L:      ${np.mean(crzy_pnls):,.2f}")
print(f"  Median P&L:    ${np.median(crzy_pnls):,.2f}")
print(f"  Std Dev:       ${np.std(crzy_pnls):,.2f}")
print(f"  Min:           ${np.min(crzy_pnls):,.2f}")
print(f"  Max:           ${np.max(crzy_pnls):,.2f}")
print(f"  Win Rate:      {sum(1 for p in crzy_pnls if p > 0)}/{len(crzy_pnls)} ({sum(1 for p in crzy_pnls if p > 0)/len(crzy_pnls)*100:.1f}%)")
print(f"  Negative runs: {sum(1 for p in crzy_pnls if p < -20000)}")

print("\nTAME Performance:")
print(f"  Mean P&L:      ${np.mean(tame_pnls):,.2f}")
print(f"  Median P&L:    ${np.median(tame_pnls):,.2f}")
print(f"  Std Dev:       ${np.std(tame_pnls):,.2f}")
print(f"  Min:           ${np.min(tame_pnls):,.2f}")
print(f"  Max:           ${np.max(tame_pnls):,.2f}")
print(f"  Win Rate:      {sum(1 for p in tame_pnls if p > 0)}/{len(tame_pnls)} ({sum(1 for p in tame_pnls if p > 0)/len(tame_pnls)*100:.1f}%)")
print(f"  Negative runs: {sum(1 for p in tame_pnls if p < -20000)}")

print(f"\n⚠️  INSIGHT: {'CRZY' if np.std(crzy_pnls) > np.std(tame_pnls) else 'TAME'} has HIGHER volatility (riskier)")
print(f"   CRZY Std Dev: ${np.std(crzy_pnls):,.2f}")
print(f"   TAME Std Dev: ${np.std(tame_pnls):,.2f}")

# ============================================================================
# 4. LOSS ANALYSIS - IDENTIFY PROBLEM PATTERNS
# ============================================================================
print("\n" + "="*80)
print("4. LOSS ANALYSIS - IDENTIFYING PROBLEM RUNS")
print("="*80)

negative_runs = [r for r in all_results if r['total_pnl'] < 0]
large_losses = [r for r in all_results if r['total_pnl'] < -20000]

print(f"Total Negative Runs: {len(negative_runs)}/70 ({len(negative_runs)/70*100:.1f}%)")
print(f"Large Losses (< -$20k): {len(large_losses)}/70")

print("\nWorst 10 Runs:")
sorted_runs = sorted(all_results, key=lambda x: x['total_pnl'])
for i, run in enumerate(sorted_runs[:10], 1):
    crzy_pnl = run['tickers']['CRZY']['cash']
    tame_pnl = run['tickers']['TAME']['cash']
    print(f"  {i}. Run #{run['run_number']:3d}: Total=${run['total_pnl']:>10,.2f} | "
          f"CRZY=${crzy_pnl:>10,.2f} | TAME=${tame_pnl:>10,.2f} | "
          f"Tenders={run['tenders_accepted']}")

# Analyze patterns in losses
print("\nPattern Analysis in Negative Runs:")
crzy_neg_in_losses = sum(1 for r in negative_runs if r['tickers']['CRZY']['cash'] < -10000)
tame_neg_in_losses = sum(1 for r in negative_runs if r['tickers']['TAME']['cash'] < -10000)
both_neg_in_losses = sum(1 for r in negative_runs if r['tickers']['CRZY']['cash'] < 0 and r['tickers']['TAME']['cash'] < 0)

print(f"  CRZY big loss (< -$10k): {crzy_neg_in_losses}/{len(negative_runs)} negative runs")
print(f"  TAME big loss (< -$10k): {tame_neg_in_losses}/{len(negative_runs)} negative runs")
print(f"  Both negative:           {both_neg_in_losses}/{len(negative_runs)} negative runs")

# ============================================================================
# 5. EXTREME OUTLIERS
# ============================================================================
print("\n" + "="*80)
print("5. EXTREME OUTLIERS (Potential Position Flip / Momentum Issues)")
print("="*80)

# Find runs with extreme TAME losses
extreme_tame_losses = [r for r in all_results if r['tickers']['TAME']['cash'] < -30000]
extreme_crzy_losses = [r for r in all_results if r['tickers']['CRZY']['cash'] < -30000]

print(f"Extreme TAME Losses (< -$30k): {len(extreme_tame_losses)} runs")
for run in extreme_tame_losses:
    print(f"  Run #{run['run_number']:3d}: TAME=${run['tickers']['TAME']['cash']:>10,.2f} | "
          f"Total=${run['total_pnl']:>10,.2f} | Tenders={run['tenders_accepted']}")

print(f"\nExtreme CRZY Losses (< -$30k): {len(extreme_crzy_losses)} runs")
for run in extreme_crzy_losses:
    print(f"  Run #{run['run_number']:3d}: CRZY=${run['tickers']['CRZY']['cash']:>10,.2f} | "
          f"Total=${run['total_pnl']:>10,.2f} | Tenders={run['tenders_accepted']}")

# ============================================================================
# 6. CORRELATION ANALYSIS
# ============================================================================
print("\n" + "="*80)
print("6. CORRELATION ANALYSIS")
print("="*80)

# Correlation between CRZY and TAME performance
correlation = np.corrcoef(crzy_pnls, tame_pnls)[0, 1]
print(f"CRZY vs TAME P&L Correlation: {correlation:.3f}")
if abs(correlation) < 0.3:
    print("  → LOW correlation: Tickers perform independently (good diversification)")
elif abs(correlation) < 0.6:
    print("  → MODERATE correlation: Some relationship between ticker performances")
else:
    print("  → HIGH correlation: Ticker performances are linked")

# ============================================================================
# 7. RISK METRICS
# ============================================================================
print("\n" + "="*80)
print("7. RISK METRICS")
print("="*80)

# Sharpe ratio (assuming risk-free rate of 0 for simplicity)
sharpe_ratio = mean_pnl / std_pnl if std_pnl > 0 else 0
print(f"Sharpe Ratio (simplified): {sharpe_ratio:.3f}")

# Max drawdown
cumulative_pnl = np.cumsum(pnls)
running_max = np.maximum.accumulate(cumulative_pnl)
drawdown = running_max - cumulative_pnl
max_drawdown = np.max(drawdown)
print(f"Max Drawdown: ${max_drawdown:,.2f}")

# Value at Risk (VaR) - 5th percentile
var_5 = np.percentile(pnls, 5)
print(f"VaR (5th percentile): ${var_5:,.2f}")
print(f"  → 5% of runs make less than ${var_5:,.2f}")

# ============================================================================
# 8. IMPROVEMENT RECOMMENDATIONS
# ============================================================================
print("\n" + "="*80)
print("8. KEY IMPROVEMENT RECOMMENDATIONS")
print("="*80)

recommendations = []

# Recommendation 1: 5th tender acceptance
if np.mean(pnl_5_tenders) < np.mean(pnl_4_tenders):
    recommendations.append({
        'priority': 'HIGH',
        'issue': '5th tender reduces average P&L',
        'data': f"5-tender mean: ${np.mean(pnl_5_tenders):,.2f} vs 4-tender mean: ${np.mean(pnl_4_tenders):,.2f}",
        'solution': "Make 5th tender criteria MORE STRICT - only accept with excellent edge + favorable momentum"
    })

# Recommendation 2: TAME volatility
if np.std(tame_pnls) > np.std(crzy_pnls) * 1.5:
    recommendations.append({
        'priority': 'HIGH',
        'issue': 'TAME has excessive volatility',
        'data': f"TAME std: ${np.std(tame_pnls):,.2f} vs CRZY std: ${np.std(crzy_pnls):,.2f}",
        'solution': "Reduce TAME position sizes or tighten TAME acceptance criteria"
    })

# Recommendation 3: Large losses
if len(large_losses) > 5:
    recommendations.append({
        'priority': 'CRITICAL',
        'issue': f'{len(large_losses)} runs with losses > $20k',
        'data': f"Largest loss: ${np.min(pnls):,.2f}",
        'solution': "Strengthen position flip protection and momentum checks"
    })

# Recommendation 4: Win rate
win_rate = summary['pnl']['positive_runs'] / summary['total_runs']
if win_rate < 0.85:
    recommendations.append({
        'priority': 'MEDIUM',
        'issue': f'Win rate at {win_rate*100:.1f}% (target: >85%)',
        'data': f"{summary['pnl']['negative_runs']} losing runs out of {summary['total_runs']}",
        'solution': "Be more selective with tenders 4-5, especially when momentum is unclear"
    })

# Recommendation 5: Extreme losses
if len(extreme_tame_losses) > 0 or len(extreme_crzy_losses) > 0:
    recommendations.append({
        'priority': 'CRITICAL',
        'issue': f'Extreme single-ticker losses detected',
        'data': f"TAME: {len(extreme_tame_losses)} runs < -$30k, CRZY: {len(extreme_crzy_losses)} runs < -$30k",
        'solution': "Lower POSITION_FLIP_THRESHOLD to 2% and increase MOMENTUM_THRESHOLD to 5%"
    })

# Print recommendations
for i, rec in enumerate(recommendations, 1):
    print(f"\n[{rec['priority']}] Recommendation #{i}:")
    print(f"  Issue:    {rec['issue']}")
    print(f"  Data:     {rec['data']}")
    print(f"  Solution: {rec['solution']}")

# ============================================================================
# 9. PROPOSED PARAMETER CHANGES
# ============================================================================
print("\n" + "="*80)
print("9. PROPOSED PARAMETER CHANGES")
print("="*80)

print("Current Parameters:")
print("  MOMENTUM_THRESHOLD = 0.04       # 4%")
print("  POSITION_FLIP_THRESHOLD = 0.03  # 3%")
print("  CONCENTRATION_LIMIT = 150_000")
print("  TAU_EARLY = 0.45")
print("  TAU_LATE = 0.35")

print("\n🎯 RECOMMENDED CHANGES:")

# If 5th tender is problematic
if len([r for r in recommendations if '5th tender' in r['issue']]) > 0:
    print("\n1. TIGHTEN 5TH TENDER CRITERIA:")
    print("   - Increase minimum edge requirement from 0.8x to 1.0x spread")
    print("   - Require momentum > +1% (currently accepts at 0%)")
    print("   - Increase capacity ratio requirement from 0.6 to 0.8")

# If extreme losses exist
if len(extreme_tame_losses) + len(extreme_crzy_losses) > 3:
    print("\n2. STRENGTHEN MOMENTUM PROTECTION:")
    print("   MOMENTUM_THRESHOLD = 0.05      # 5% (was 4%)")
    print("   POSITION_FLIP_THRESHOLD = 0.02 # 2% (was 3%)")
    print("   - More conservative flip detection")
    print("   - Earlier momentum warnings")

# If TAME is volatile
if np.std(tame_pnls) > np.std(crzy_pnls) * 1.3:
    print("\n3. REDUCE TAME RISK:")
    print("   TAME_CONCENTRATION_LIMIT = 100_000  # Down from 150k")
    print("   TAME_MAX_ORDER = 8_000              # Down from 10k")
    print("   - Smaller position sizes for TAME")
    print("   - Lower concentration tolerance")

# Unwinding speed
if std_pnl > 35000:  # High variance suggests unwinding issues
    print("\n4. ADJUST UNWINDING SPEED:")
    print("   TAU_EARLY = 0.40  # More aggressive early (was 0.45)")
    print("   TAU_LATE = 0.30   # More aggressive late (was 0.35)")
    print("   TAU_FLOOR = 8     # Lower floor (was 10)")
    print("   - Faster unwinding reduces market risk exposure")

print("\n" + "="*80)
print("END OF ANALYSIS")
print("="*80)
