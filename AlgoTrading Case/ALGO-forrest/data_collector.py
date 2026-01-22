#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Streaming data collector for Rotman RIT2 REST API.

This script:
1. Continuously pulls Time & Sales (TAS) data with incremental updates.
2. Captures top-of-book snapshots from the order book.
3. Persists both feeds into CSV files for later analysis.

Example:
    python data_collector.py --ticker ALGO --interval 0.2 --iterations -1
"""
import argparse
import csv
import json
import os
import time
from datetime import datetime, timezone

from api_wrapper import API


def _utc_now_str():
    """Return current UTC time in ISO format."""
    return datetime.now(timezone.utc).isoformat()


def _ensure_csv(path, header):
    """Create file with header if missing/empty."""
    need_header = not os.path.exists(path) or os.path.getsize(path) == 0
    if need_header:
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(header)


def _append_rows(path, rows):
    """Append rows to CSV."""
    with open(path, "a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerows(rows)


def _extract_timestamp(entry):
    """Best-effort extraction of timestamp field from API payload."""
    for key in ("timestamp", "time", "created_at", "updated_at"):
        if key in entry:
            return entry[key]
    return None


def _is_market_halted(book_payload):
    """Return True if book payload indicates the market is halted/paused."""
    if not isinstance(book_payload, dict):
        return False
    status_candidates = [
        book_payload.get("status"),
        book_payload.get("trading_status"),
        book_payload.get("state"),
    ]
    for status in status_candidates:
        if isinstance(status, str) and status.upper() in {"HALTED", "PAUSED", "CLOSED"}:
            return True
    bids = book_payload.get("bids") or []
    asks = book_payload.get("asks") or []
    if not bids and not asks:
        return True
    return False


def collect_data(
    ticker,
    tas_path,
    book_path,
    interval,
    iterations,
    tas_limit,
    inactive_threshold,
):
    """
    Main collection loop.

    Args:
        ticker (str): Security symbol (e.g., "ALGO").
        tas_path (str): CSV output path for time & sales data.
        book_path (str): CSV output path for book snapshots.
        interval (float): Sleep seconds between pulls.
        iterations (int): Number of loops to run. Use -1 for infinite.
        tas_limit (int): Max rows per TAS request (per API capability).
        inactive_threshold (int): Consecutive empty TAS pulls before pausing book writes.
    """
    _ensure_csv(tas_path, ["capture_ts", "last_tas_ts", "payload_json"])
    _ensure_csv(book_path, ["capture_ts", "payload_json"])

    last_tas_ts = None
    inactive_threshold = max(1, inactive_threshold)
    empty_loops = 0
    paused_for_no_data = False
    market_halted = False
    loop = 0
    while iterations == -1 or loop < iterations:
        loop += 1
        capture_ts = _utc_now_str()
        book_payload = None

        try:
            book_payload = API.sec_book(ticker)
            halted = _is_market_halted(book_payload)
            if halted and not market_halted:
                print("[collector] Market halted; pausing capture until trading resumes.")
            if market_halted and not halted:
                print("[collector] Market reopened; resuming capture.")
                paused_for_no_data = False
                empty_loops = 0
            market_halted = halted
        except Exception as exc:
            print(f"[collector] Book request failed: {exc}")

        if market_halted:
            time.sleep(interval)
            continue

        try:
            tas_payload = API.sec_tas(
                ticker,
                after=last_tas_ts,
                limit=tas_limit,
            )
        except Exception as exc:
            print(f"[collector] TAS request failed: {exc}")
            tas_payload = []

        if tas_payload:
            # Track the newest timestamp to request only incremental rows next loop.
            new_ts_values = [_extract_timestamp(item) for item in tas_payload]
            new_ts_values = [ts for ts in new_ts_values if ts is not None]
            if new_ts_values:
                last_tas_ts = max(new_ts_values)
            tas_rows = [
                [capture_ts, last_tas_ts or "", json.dumps(item, ensure_ascii=True)]
                for item in tas_payload
            ]
            _append_rows(tas_path, tas_rows)
            print(f"[collector] Stored {len(tas_rows)} TAS rows @ loop {loop}")
            empty_loops = 0
            if paused_for_no_data:
                paused_for_no_data = False
                print("[collector] Activity resumed; writing re-enabled.")
        else:
            empty_loops += 1
            if not paused_for_no_data and empty_loops >= inactive_threshold:
                paused_for_no_data = True
                print(
                    "[collector] No new data observed; book snapshots paused "
                    "until activity resumes."
                )

        if not paused_for_no_data and book_payload is not None:
            book_rows = [[capture_ts, json.dumps(book_payload, ensure_ascii=True)]]
            _append_rows(book_path, book_rows)

        time.sleep(interval)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Collect incremental TAS and book data via RIT2 REST API."
    )
    parser.add_argument("--ticker", default="ALGO", help="Security ticker (default: ALGO)")
    parser.add_argument("--tas-path", default="tas_history.csv", help="Output CSV for TAS data")
    parser.add_argument("--book-path", default="book_history.csv", help="Output CSV for book data")
    parser.add_argument(
        "--interval",
        type=float,
        default=1,
        help="Seconds between pulls (default: 0.2 for high-frequency capture)",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=-1,
        help="Number of loops (-1 for continuous capture)",
    )
    parser.add_argument(
        "--tas-limit",
        type=int,
        default=500,
        help="Maximum rows per TAS request (API dependent)",
    )
    parser.add_argument(
        "--inactive-threshold",
        type=int,
        default=10,
        help="Consecutive empty TAS pulls before pausing book writes",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    print(
        f"[collector] Starting: ticker={args.ticker}, interval={args.interval}s, "
        f"iterations={args.iterations}, tas_limit={args.tas_limit}"
    )
    collect_data(
        ticker=args.ticker,
        tas_path=args.tas_path,
        book_path=args.book_path,
        interval=args.interval,
        iterations=args.iterations,
        tas_limit=args.tas_limit,
        inactive_threshold=args.inactive_threshold,
    )
    print("[collector] Done.")


if __name__ == "__main__":
    main()
