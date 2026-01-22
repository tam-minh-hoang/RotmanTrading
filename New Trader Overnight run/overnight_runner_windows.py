#!/usr/bin/env python3
"""
Overnight Runner - Windows Compatible Version

This script will:
1. Wait for cases to become active
2. Run your trader for each case
3. Capture all output and statistics
4. Save results to timestamped files
5. Generate summary statistics across all runs
"""

import subprocess
import time
import json
import re
from datetime import datetime
from pathlib import Path
import sys
import os

# Configuration - Windows compatible paths
SCRIPT_DIR = Path(__file__).parent.absolute()
TRADER_SCRIPT = SCRIPT_DIR / "trader_improved_v2.py"
RESULTS_DIR = SCRIPT_DIR / "overnight_runs"
SUMMARY_FILE = RESULTS_DIR / "summary_statistics.json"
LOG_DIR = RESULTS_DIR / "logs"

# How many cases to run (set to None for unlimited)
MAX_RUNS = None  # Or set to a number like 10

# Delay between cases (seconds)
INTER_CASE_DELAY = 30


def setup_directories():
    """Create necessary directories."""
    RESULTS_DIR.mkdir(exist_ok=True)
    LOG_DIR.mkdir(exist_ok=True)
    print(f"✓ Results directory: {RESULTS_DIR}")
    print(f"✓ Logs directory: {LOG_DIR}")


def parse_trader_output(output):
    """
    Extract key statistics from trader output.
    
    Returns dict with:
    - tickers: {ticker: {cash, inventory, status}}
    - portfolio: {net, gross, net_violation, gross_violation}
    - tenders_accepted: int
    - total_pnl: float
    - total_remaining_inv: float
    """
    results = {
        'tickers': {},
        'portfolio': {},
        'tenders_accepted': 0,
        'total_pnl': 0.0,
        'total_remaining_inv': 0.0,
        'success': False,
        'error': None
    }
    
    try:
        # Extract ticker-specific data
        ticker_pattern = r'(CRZY|TAME):\s+(.+?)\s+cash=\s*([\+\-]?[\d,]+\.\d{2})'
        
        for match in re.finditer(ticker_pattern, output):
            ticker = match.group(1)
            status = match.group(2).strip()
            cash = float(match.group(3).replace(',', ''))
            
            # Extract inventory from status
            inv = 0.0
            if 'FLAT' in status:
                inv = 0.0
            else:
                inv_match = re.search(r'([\+\-]?[\d,]+)\s+shares', status)
                if inv_match:
                    inv = float(inv_match.group(1).replace(',', ''))
            
            results['tickers'][ticker] = {
                'cash': cash,
                'inventory': inv,
                'status': status
            }
        
        # Extract portfolio limits
        net_match = re.search(r'NET Position:\s*([\+\-]?[\d,]+)\s*/\s*([\d,]+)', output)
        if net_match:
            results['portfolio']['net'] = float(net_match.group(1).replace(',', ''))
            results['portfolio']['net_limit'] = float(net_match.group(2).replace(',', ''))
        
        gross_match = re.search(r'GROSS Position:\s*([\d,]+)\s*/\s*([\d,]+)', output)
        if gross_match:
            results['portfolio']['gross'] = float(gross_match.group(1).replace(',', ''))
            results['portfolio']['gross_limit'] = float(gross_match.group(2).replace(',', ''))
        
        # Check for violations
        results['portfolio']['net_violation'] = 'NET LIMIT VIOLATION' in output
        results['portfolio']['gross_violation'] = 'GROSS LIMIT VIOLATION' in output
        
        # Extract tenders accepted
        tenders_match = re.search(r'Tenders Accepted:\s*(\d+)/5', output)
        if tenders_match:
            results['tenders_accepted'] = int(tenders_match.group(1))
        
        # Extract total PnL
        pnl_match = re.search(r'Total Cash P&L:\s*\$([\+\-]?[\d,]+\.\d{2})', output)
        if pnl_match:
            results['total_pnl'] = float(pnl_match.group(1).replace(',', ''))
        
        # Extract remaining inventory
        inv_match = re.search(r'Total Remaining Inventory:\s*([\d,]+)\s+shares', output)
        if inv_match:
            results['total_remaining_inv'] = float(inv_match.group(1).replace(',', ''))
        
        results['success'] = True
        
    except Exception as e:
        results['error'] = str(e)
        results['success'] = False
    
    return results


def run_single_case(run_number):
    """
    Run a single case and return results.
    
    Returns:
    - results: dict with statistics
    - output: full text output
    - returncode: process return code
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOG_DIR / f"run_{run_number:03d}_{timestamp}.log"
    
    print(f"\n{'='*60}")
    print(f"RUN #{run_number} - {timestamp}")
    print(f"{'='*60}")
    print(f"Log file: {log_file}")
    print(f"Starting trader...")
    
    try:
        # Run the trader script
        result = subprocess.run(
            [sys.executable, str(TRADER_SCRIPT)],
            capture_output=True,
            text=True,
            timeout=600,  # 10 minute timeout
            cwd=str(SCRIPT_DIR)
        )
        
        # Save full output to log file
        with open(log_file, 'w', encoding='utf-8') as f:
            f.write(f"RUN #{run_number}\n")
            f.write(f"Timestamp: {timestamp}\n")
            f.write(f"Return Code: {result.returncode}\n")
            f.write(f"\n{'='*60}\n")
            f.write("STDOUT:\n")
            f.write(f"{'='*60}\n")
            f.write(result.stdout)
            f.write(f"\n{'='*60}\n")
            f.write("STDERR:\n")
            f.write(f"{'='*60}\n")
            f.write(result.stderr)
        
        # Parse results
        results = parse_trader_output(result.stdout)
        results['run_number'] = run_number
        results['timestamp'] = timestamp
        results['returncode'] = result.returncode
        results['log_file'] = str(log_file)
        
        # Print summary
        print(f"\n--- RUN #{run_number} SUMMARY ---")
        if results['success']:
            print(f"✓ Completed successfully")
            print(f"  Tenders: {results['tenders_accepted']}/5")
            print(f"  Total P&L: ${results['total_pnl']:+,.2f}")
            print(f"  Remaining Inventory: {results['total_remaining_inv']:,.0f} shares")
            
            if results['portfolio'].get('net_violation') or results['portfolio'].get('gross_violation'):
                print(f"  ⚠️  LIMIT VIOLATIONS DETECTED")
            else:
                print(f"  ✓ No limit violations")
            
            for ticker, data in results['tickers'].items():
                print(f"  {ticker}: cash=${data['cash']:+,.2f}, inv={data['inventory']:+,.0f}")
        else:
            print(f"✗ Error: {results.get('error', 'Unknown error')}")
        
        return results, result.stdout, result.returncode
        
    except subprocess.TimeoutExpired:
        print(f"✗ TIMEOUT - Case took longer than 10 minutes")
        return {
            'run_number': run_number,
            'timestamp': timestamp,
            'success': False,
            'error': 'Timeout (>10 minutes)',
            'returncode': -1,
            'log_file': str(log_file)
        }, "", -1
    
    except Exception as e:
        print(f"✗ ERROR: {e}")
        return {
            'run_number': run_number,
            'timestamp': timestamp,
            'success': False,
            'error': str(e),
            'returncode': -1,
            'log_file': str(log_file)
        }, "", -1


def calculate_summary_statistics(all_results):
    """Calculate aggregate statistics across all runs."""
    successful_runs = [r for r in all_results if r.get('success', False)]
    
    if not successful_runs:
        return {
            'total_runs': len(all_results),
            'successful_runs': 0,
            'failed_runs': len(all_results),
            'error': 'No successful runs'
        }
    
    summary = {
        'total_runs': len(all_results),
        'successful_runs': len(successful_runs),
        'failed_runs': len(all_results) - len(successful_runs),
        
        # PnL statistics
        'pnl': {
            'mean': sum(r['total_pnl'] for r in successful_runs) / len(successful_runs),
            'min': min(r['total_pnl'] for r in successful_runs),
            'max': max(r['total_pnl'] for r in successful_runs),
            'total': sum(r['total_pnl'] for r in successful_runs),
            'positive_runs': sum(1 for r in successful_runs if r['total_pnl'] > 0),
            'negative_runs': sum(1 for r in successful_runs if r['total_pnl'] < 0),
        },
        
        # Tender statistics
        'tenders': {
            'mean': sum(r['tenders_accepted'] for r in successful_runs) / len(successful_runs),
            'min': min(r['tenders_accepted'] for r in successful_runs),
            'max': max(r['tenders_accepted'] for r in successful_runs),
            'distribution': {}
        },
        
        # Inventory statistics
        'inventory': {
            'mean': sum(r['total_remaining_inv'] for r in successful_runs) / len(successful_runs),
            'min': min(r['total_remaining_inv'] for r in successful_runs),
            'max': max(r['total_remaining_inv'] for r in successful_runs),
            'clean_exits': sum(1 for r in successful_runs if r['total_remaining_inv'] < 100)
        },
        
        # Violations
        'violations': {
            'net_violations': sum(1 for r in successful_runs if r['portfolio'].get('net_violation', False)),
            'gross_violations': sum(1 for r in successful_runs if r['portfolio'].get('gross_violation', False)),
            'clean_runs': sum(1 for r in successful_runs 
                            if not r['portfolio'].get('net_violation', False) 
                            and not r['portfolio'].get('gross_violation', False))
        }
    }
    
    # Tender distribution
    for r in successful_runs:
        count = r['tenders_accepted']
        summary['tenders']['distribution'][count] = summary['tenders']['distribution'].get(count, 0) + 1
    
    return summary


def print_summary_report(summary, all_results):
    """Print a nice summary report."""
    print(f"\n{'='*60}")
    print("OVERNIGHT RUN SUMMARY")
    print(f"{'='*60}")
    print(f"Total Runs: {summary['total_runs']}")
    print(f"  ✓ Successful: {summary['successful_runs']}")
    print(f"  ✗ Failed: {summary['failed_runs']}")
    
    if summary['successful_runs'] > 0:
        print(f"\n--- P&L Statistics ---")
        print(f"Mean P&L:  ${summary['pnl']['mean']:+,.2f}")
        print(f"Total P&L: ${summary['pnl']['total']:+,.2f}")
        print(f"Best Run:  ${summary['pnl']['max']:+,.2f}")
        print(f"Worst Run: ${summary['pnl']['min']:+,.2f}")
        print(f"Win Rate:  {summary['pnl']['positive_runs']}/{summary['successful_runs']} " +
              f"({summary['pnl']['positive_runs']/summary['successful_runs']*100:.1f}%)")
        
        print(f"\n--- Tender Statistics ---")
        print(f"Mean Tenders: {summary['tenders']['mean']:.1f}/5")
        print(f"Distribution:")
        for count in sorted(summary['tenders']['distribution'].keys()):
            num_runs = summary['tenders']['distribution'][count]
            pct = num_runs / summary['successful_runs'] * 100
            print(f"  {count} tenders: {num_runs:2d} runs ({pct:5.1f}%)")
        
        print(f"\n--- Inventory Statistics ---")
        print(f"Mean Remaining: {summary['inventory']['mean']:,.0f} shares")
        print(f"Clean Exits (<100 shares): {summary['inventory']['clean_exits']}/{summary['successful_runs']} " +
              f"({summary['inventory']['clean_exits']/summary['successful_runs']*100:.1f}%)")
        
        print(f"\n--- Violations ---")
        print(f"NET violations:   {summary['violations']['net_violations']}/{summary['successful_runs']}")
        print(f"GROSS violations: {summary['violations']['gross_violations']}/{summary['successful_runs']}")
        print(f"Clean runs:       {summary['violations']['clean_runs']}/{summary['successful_runs']} " +
              f"({summary['violations']['clean_runs']/summary['successful_runs']*100:.1f}%)")
    
    print(f"\n{'='*60}")


def save_results(all_results, summary):
    """Save results and summary to JSON files."""
    # Save individual results
    results_file = RESULTS_DIR / f"all_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(results_file, 'w') as f:
        json.dump(all_results, f, indent=2)
    print(f"\n✓ Saved detailed results to: {results_file}")
    
    # Update summary file
    with open(SUMMARY_FILE, 'w') as f:
        json.dump({
            'last_updated': datetime.now().isoformat(),
            'summary': summary,
            'all_results': all_results
        }, f, indent=2)
    print(f"✓ Updated summary file: {SUMMARY_FILE}")


def main():
    """Main overnight runner loop."""
    print("="*60)
    print("OVERNIGHT RUNNER - Starting (Windows Compatible)")
    print("="*60)
    print(f"Trader script: {TRADER_SCRIPT}")
    print(f"Max runs: {MAX_RUNS if MAX_RUNS else 'Unlimited'}")
    print(f"Inter-case delay: {INTER_CASE_DELAY}s")
    print(f"\nPress Ctrl+C to stop after current case completes")
    print("="*60)
    
    setup_directories()
    
    all_results = []
    run_number = 1
    
    try:
        while True:
            # Check if we've hit max runs
            if MAX_RUNS and run_number > MAX_RUNS:
                print(f"\n✓ Completed {MAX_RUNS} runs")
                break
            
            # Run case
            results, output, returncode = run_single_case(run_number)
            all_results.append(results)
            
            # Save intermediate results
            if run_number % 5 == 0:  # Save every 5 runs
                summary = calculate_summary_statistics(all_results)
                save_results(all_results, summary)
                print(f"\n✓ Saved intermediate results (after {run_number} runs)")
            
            # Wait before next case
            if MAX_RUNS is None or run_number < MAX_RUNS:
                print(f"\nWaiting {INTER_CASE_DELAY}s before next case...")
                time.sleep(INTER_CASE_DELAY)
            
            run_number += 1
    
    except KeyboardInterrupt:
        print(f"\n\n✋ Interrupted by user after {run_number-1} runs")
    
    finally:
        # Calculate and display final summary
        if all_results:
            print(f"\n{'='*60}")
            print(f"FINALIZING RESULTS")
            print(f"{'='*60}")
            
            summary = calculate_summary_statistics(all_results)
            save_results(all_results, summary)
            print_summary_report(summary, all_results)
            
            print(f"\n✓ All files saved to: {RESULTS_DIR}")
            print(f"✓ Logs saved to: {LOG_DIR}")
        else:
            print("\nNo results to save")


if __name__ == "__main__":
    main()
