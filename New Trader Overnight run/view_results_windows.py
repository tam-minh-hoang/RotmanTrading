#!/usr/bin/env python3
"""
Results Viewer - Windows Compatible

Usage:
    python view_results_windows.py                    # Show latest summary
    python view_results_windows.py --detailed         # Show run-by-run details
    python view_results_windows.py --best 5           # Show top 5 runs
    python view_results_windows.py --worst 5          # Show bottom 5 runs
    python view_results_windows.py --violations       # Show only runs with violations
"""

import json
import sys
from pathlib import Path
from datetime import datetime


SCRIPT_DIR = Path(__file__).parent.absolute()
SUMMARY_FILE = SCRIPT_DIR / "overnight_runs" / "summary_statistics.json"


def load_results():
    """Load the summary statistics file."""
    if not SUMMARY_FILE.exists():
        print(f"❌ No results found at {SUMMARY_FILE}")
        print("   Run overnight_runner_windows.py first to generate results")
        sys.exit(1)
    
    with open(SUMMARY_FILE, 'r') as f:
        return json.load(f)


def print_summary(data):
    """Print the summary statistics."""
    summary = data['summary']
    last_updated = data['last_updated']
    
    print(f"\n{'='*70}")
    print(f"OVERNIGHT RESULTS SUMMARY")
    print(f"{'='*70}")
    print(f"Last Updated: {last_updated}")
    print(f"\nTotal Runs: {summary['total_runs']}")
    print(f"  ✓ Successful: {summary['successful_runs']}")
    print(f"  ✗ Failed: {summary['failed_runs']}")
    
    if summary['successful_runs'] > 0:
        print(f"\n{'─'*70}")
        print("P&L STATISTICS")
        print(f"{'─'*70}")
        print(f"Mean P&L:        ${summary['pnl']['mean']:>12,.2f}")
        print(f"Total P&L:       ${summary['pnl']['total']:>12,.2f}")
        print(f"Best Run:        ${summary['pnl']['max']:>12,.2f}")
        print(f"Worst Run:       ${summary['pnl']['min']:>12,.2f}")
        
        pos_runs = summary['pnl']['positive_runs']
        total_runs = summary['successful_runs']
        win_rate = pos_runs / total_runs * 100
        print(f"Win Rate:        {pos_runs:>3}/{total_runs:<3} ({win_rate:>5.1f}%)")
        
        print(f"\n{'─'*70}")
        print("TENDER ACCEPTANCE")
        print(f"{'─'*70}")
        print(f"Mean Tenders:    {summary['tenders']['mean']:.1f}/5")
        print(f"\nDistribution:")
        for count in sorted(summary['tenders']['distribution'].keys()):
            count_str = str(count)
            num_runs = summary['tenders']['distribution'][count_str]
            pct = num_runs / total_runs * 100
            bar_length = int(pct / 2)  # Max 50 chars
            bar = '█' * bar_length if bar_length > 0 else ''
            print(f"  {count} tenders: {num_runs:3d} runs ({pct:5.1f}%) {bar}")
        
        print(f"\n{'─'*70}")
        print("INVENTORY MANAGEMENT")
        print(f"{'─'*70}")
        print(f"Mean Remaining:  {summary['inventory']['mean']:>12,.0f} shares")
        print(f"Best (min):      {summary['inventory']['min']:>12,.0f} shares")
        print(f"Worst (max):     {summary['inventory']['max']:>12,.0f} shares")
        
        clean = summary['inventory']['clean_exits']
        clean_pct = clean / total_runs * 100
        print(f"Clean Exits:     {clean:>3}/{total_runs:<3} ({clean_pct:>5.1f}%)")
        
        print(f"\n{'─'*70}")
        print("LIMIT VIOLATIONS")
        print(f"{'─'*70}")
        net_viol = summary['violations']['net_violations']
        gross_viol = summary['violations']['gross_violations']
        clean_runs = summary['violations']['clean_runs']
        clean_pct = clean_runs / total_runs * 100
        
        print(f"NET violations:  {net_viol:>3}/{total_runs:<3}")
        print(f"GROSS violations:{gross_viol:>3}/{total_runs:<3}")
        print(f"Clean runs:      {clean_runs:>3}/{total_runs:<3} ({clean_pct:>5.1f}%)")
    
    print(f"\n{'='*70}\n")


def print_detailed(data):
    """Print run-by-run details."""
    results = data['all_results']
    
    print(f"\n{'='*70}")
    print(f"DETAILED RUN-BY-RUN RESULTS ({len(results)} runs)")
    print(f"{'='*70}")
    print(f"{'Run':<5} {'P&L':>12} {'Tend':>5} {'Inv':>8} {'Viol':>5} {'Status':<10}")
    print(f"{'─'*70}")
    
    for r in results:
        run_num = f"#{r['run_number']}"
        
        if r.get('success', False):
            pnl = f"${r['total_pnl']:+,.2f}"
            tenders = f"{r['tenders_accepted']}/5"
            inv = f"{r['total_remaining_inv']:,.0f}"
            
            viol = ""
            if r['portfolio'].get('net_violation', False):
                viol = "NET"
            if r['portfolio'].get('gross_violation', False):
                viol = "GRS" if not viol else "BOTH"
            viol = viol if viol else "✓"
            
            status = "✓ OK"
        else:
            pnl = "N/A"
            tenders = "N/A"
            inv = "N/A"
            viol = "N/A"
            status = "✗ FAIL"
        
        print(f"{run_num:<5} {pnl:>12} {tenders:>5} {inv:>8} {viol:>5} {status:<10}")
    
    print(f"{'='*70}\n")


def print_top_runs(data, n=5, best=True):
    """Print top N best or worst runs."""
    results = [r for r in data['all_results'] if r.get('success', False)]
    
    if not results:
        print("No successful runs to display")
        return
    
    # Sort by P&L
    sorted_results = sorted(results, key=lambda x: x['total_pnl'], reverse=best)
    top_n = sorted_results[:min(n, len(sorted_results))]
    
    label = "BEST" if best else "WORST"
    print(f"\n{'='*70}")
    print(f"{label} {len(top_n)} RUNS (by P&L)")
    print(f"{'='*70}")
    print(f"{'Rank':<6} {'Run':<6} {'P&L':>12} {'Tend':>5} {'Inv':>8} {'CRZY':>12} {'TAME':>12}")
    print(f"{'─'*70}")
    
    for i, r in enumerate(top_n, 1):
        rank = f"#{i}"
        run_num = f"#{r['run_number']}"
        pnl = f"${r['total_pnl']:+,.2f}"
        tenders = f"{r['tenders_accepted']}/5"
        inv = f"{r['total_remaining_inv']:,.0f}"
        
        crzy_cash = r['tickers'].get('CRZY', {}).get('cash', 0)
        tame_cash = r['tickers'].get('TAME', {}).get('cash', 0)
        crzy = f"${crzy_cash:+,.2f}"
        tame = f"${tame_cash:+,.2f}"
        
        print(f"{rank:<6} {run_num:<6} {pnl:>12} {tenders:>5} {inv:>8} {crzy:>12} {tame:>12}")
    
    print(f"{'='*70}\n")


def print_violations(data):
    """Print runs with violations."""
    results = [r for r in data['all_results'] 
               if r.get('success', False) and 
               (r['portfolio'].get('net_violation', False) or 
                r['portfolio'].get('gross_violation', False))]
    
    if not results:
        print("\n✓ No violations found in any run!\n")
        return
    
    print(f"\n{'='*70}")
    print(f"RUNS WITH VIOLATIONS ({len(results)} runs)")
    print(f"{'='*70}")
    print(f"{'Run':<6} {'P&L':>12} {'NET':>10} {'GROSS':>10} {'Type':<10}")
    print(f"{'─'*70}")
    
    for r in results:
        run_num = f"#{r['run_number']}"
        pnl = f"${r['total_pnl']:+,.2f}"
        net = r['portfolio'].get('net', 0)
        gross = r['portfolio'].get('gross', 0)
        
        viol_type = ""
        if r['portfolio'].get('net_violation', False):
            viol_type = "NET"
        if r['portfolio'].get('gross_violation', False):
            viol_type = "GROSS" if not viol_type else "BOTH"
        
        print(f"{run_num:<6} {pnl:>12} {net:>+10,.0f} {gross:>10,.0f} {viol_type:<10}")
    
    print(f"{'='*70}\n")


def main():
    """Main entry point."""
    # Load data
    data = load_results()
    
    # Parse arguments
    if len(sys.argv) == 1:
        # Default: show summary
        print_summary(data)
    
    elif '--detailed' in sys.argv:
        print_detailed(data)
    
    elif '--best' in sys.argv:
        try:
            idx = sys.argv.index('--best')
            n = int(sys.argv[idx + 1]) if len(sys.argv) > idx + 1 else 5
        except (ValueError, IndexError):
            n = 5
        print_top_runs(data, n=n, best=True)
    
    elif '--worst' in sys.argv:
        try:
            idx = sys.argv.index('--worst')
            n = int(sys.argv[idx + 1]) if len(sys.argv) > idx + 1 else 5
        except (ValueError, IndexError):
            n = 5
        print_top_runs(data, n=n, best=False)
    
    elif '--violations' in sys.argv:
        print_violations(data)
    
    elif '--help' in sys.argv or '-h' in sys.argv:
        print(__doc__)
    
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
