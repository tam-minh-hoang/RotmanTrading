#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Quick profiler to measure market price update frequency using the RIT2 REST API.

The script polls top-of-book quotes and/or last trade prices for a configurable
duration, then reports statistics such as average update interval and percentiles.
"""
from __future__ import annotations

import argparse
import statistics
import time
from typing import List, Optional

from api_wrapper import API


def poll_quotes(ticker: str, duration: float, interval: float) -> List[float]:
    """Poll sec_book and capture timestamps whenever the mid price changes."""
    start = time.time()
    last_mid: Optional[float] = None
    updates: List[float] = []

    while time.time() - start < duration:
        loop_start = time.time()
        try:
            book = API.sec_book(ticker)
        except Exception as exc:
            print(f"[profiler] Error fetching book: {exc}")
            time.sleep(interval)
            continue

        bids = book.get("bids") or []
        asks = book.get("asks") or []
        if bids and asks:
            mid = (bids[0].get("price", 0.0) + asks[0].get("price", 0.0)) / 2.0
            if last_mid is None or abs(mid - last_mid) > 1e-9:
                updates.append(time.time())
                last_mid = mid

        sleep_for = max(0.0, interval - (time.time() - loop_start))
        time.sleep(sleep_for)

    return updates


def summarize_updates(update_ts: List[float]) -> None:
    if len(update_ts) < 2:
        print("Insufficient updates captured; consider increasing duration.")
        return
    deltas = [j - i for i, j in zip(update_ts[:-1], update_ts[1:])]
    mean_delta = statistics.mean(deltas)
    median_delta = statistics.median(deltas)
    try:
        p90 = statistics.quantiles(deltas, n=10)[8]
        p10 = statistics.quantiles(deltas, n=10)[0]
    except Exception:
        p90 = max(deltas)
        p10 = min(deltas)

    print(f"Total updates observed: {len(update_ts)}")
    print(f"Average interval: {mean_delta:.3f}s")
    print(f"Median interval: {median_delta:.3f}s")
    print(f"P10 interval: {p10:.3f}s | P90 interval: {p90:.3f}s")


def parse_args():
    parser = argparse.ArgumentParser(description="Profile market price update frequency.")
    parser.add_argument("--ticker", default="ALGO", help="Security ticker to monitor")
    parser.add_argument(
        "--duration",
        type=float,
        default=60.0,
        help="Duration to run profiler (seconds)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.2,
        help="Polling interval (seconds)",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    print(
        f"[profiler] Monitoring {args.ticker} for {args.duration}s "
        f"with polling interval {args.interval}s"
    )
    updates = poll_quotes(args.ticker, args.duration, args.interval)
    summarize_updates(updates)
    print("[profiler] Done.")


if __name__ == "__main__":
    main()
