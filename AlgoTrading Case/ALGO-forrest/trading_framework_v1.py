#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Rotman ALGO market-making framework
 - Rolling data pipeline (book + tas)
 - State machine (Normal / Momentum / Defensive)
 - Inventory-sensitive quoting (1–3 levels)
 - Execution coordinator vs RIT2 REST
 - Adaptive frequency (0.3s–1.5s)
 - CSV logging for replay / analysis
"""
from __future__ import annotations

import argparse
import collections
import csv
import enum
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Deque, Dict, List, Optional, Tuple

from api_wrapper import API

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
)


# ---------------------------------------------------------------------------
# Configuration dataclasses
# ---------------------------------------------------------------------------


@dataclass
class InventoryLimits:
    soft: int = 15500
    hard: int = 24500
    clip_size: int = 4000


@dataclass
class SamplingConfig:
    interval: float = 0.75
    history_window: int = 60
    ticker: str = "ALGO"
    min_interval: float = 0.4
    max_interval: float = 1.2


@dataclass
class Thresholds:
    tight_spread: float = 0.02
    wide_spread: float = 0.05
    momentum_ret: float = 0.0005
    imbalance_threshold: float = 0.2


@dataclass
class StrategyConfig:
    sampling: SamplingConfig = field(default_factory=SamplingConfig)
    inventory: InventoryLimits = field(default_factory=InventoryLimits)
    thresholds: Thresholds = field(default_factory=Thresholds)
    base_offset: float = 0.012
    max_quotes: int = 3
    level_weights: List[float] = field(default_factory=lambda: [0.4, 0.6, 0.3])
    log_path: str = "session_log.csv"
    summary_path: str = "session_summary.csv"


# ---------------------------------------------------------------------------
# Market data buffer / indicators
# ---------------------------------------------------------------------------


@dataclass
class BookSnapshot:
    timestamp: float
    bid: float
    ask: float
    bid_qty: float
    ask_qty: float


@dataclass
class TradePrint:
    timestamp: float
    price: float
    quantity: float
    side: str


class MarketDataBuffer:
    def __init__(self, seconds: int):
        self.seconds = seconds
        self.books: Deque[BookSnapshot] = collections.deque()
        self.trades: Deque[TradePrint] = collections.deque()

    def add_book(self, snap: BookSnapshot) -> None:
        self.books.append(snap)
        self._trim(self.books)

    def add_trades(self, prints: List[TradePrint]) -> None:
        for trd in prints:
            self.trades.append(trd)
        self._trim(self.trades)

    def _trim(self, dq: Deque) -> None:
        if not dq:
            return
        cutoff = dq[-1].timestamp - self.seconds
        while dq and dq[0].timestamp < cutoff:
            dq.popleft()

    def latest_mid(self) -> Optional[float]:
        if not self.books:
            return None
        snap = self.books[-1]
        if snap.bid > 0 and snap.ask > 0:
            return (snap.bid + snap.ask) / 2.0
        return None

    def spread(self) -> Optional[float]:
        if not self.books:
            return None
        snap = self.books[-1]
        if snap.bid > 0 and snap.ask > 0:
            return snap.ask - snap.bid
        return None

    def trade_series(self) -> List[TradePrint]:
        return list(self.trades)


@dataclass
class IndicatorSnapshot:
    price_return_5s: float = 0.0
    price_return_10s: float = 0.0
    imbalance_15s: float = 0.0
    spread: float = 0.0


class IndicatorEngine:
    def __init__(self, buffer: MarketDataBuffer):
        self.buffer = buffer

    def compute(self) -> IndicatorSnapshot:
        trades = self.buffer.trade_series()
        spread = self.buffer.spread() or 0.0
        ret_5s = self._price_return(trades, 5.0)
        ret_10s = self._price_return(trades, 10.0)
        imbalance = self._order_flow_imbalance(trades, 15.0)
        return IndicatorSnapshot(
            price_return_5s=ret_5s,
            price_return_10s=ret_10s,
            imbalance_15s=imbalance,
            spread=spread,
        )

    def _price_return(self, trades: List[TradePrint], horizon: float) -> float:
        if not trades:
            return 0.0
        latest_ts = trades[-1].timestamp
        cutoff = latest_ts - horizon
        window = [t.price for t in trades if t.timestamp >= cutoff]
        if len(window) < 2:
            return 0.0
        return window[-1] / window[0] - 1.0

    def _order_flow_imbalance(self, trades: List[TradePrint], horizon: float) -> float:
        if not trades:
            return 0.0
        latest_ts = trades[-1].timestamp
        cutoff = latest_ts - horizon
        window = [t for t in trades if t.timestamp >= cutoff]
        if not window:
            return 0.0
        signed = 0.0
        total = 0.0
        for trd in window:
            qty = trd.quantity
            sign = 1.0 if trd.side.upper() == "BUY" else -1.0
            signed += sign * qty
            total += qty
        return signed / total if total else 0.0


# ---------------------------------------------------------------------------
# Strategy state machine
# ---------------------------------------------------------------------------


class StrategyState(enum.Enum):
    NORMAL = "normal"
    MOMENTUM = "momentum"
    DEFENSIVE = "defensive"


@dataclass
class StrategyDecision:
    state: StrategyState
    bid_levels: List[Tuple[float, int]]
    ask_levels: List[Tuple[float, int]]
    notes: Dict[str, float] = field(default_factory=dict)


class MarketMakerStrategy:
    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg

    def decide(
        self,
        indicators: IndicatorSnapshot,
        inventory: float,
        mid_price: Optional[float],
    ) -> StrategyDecision:
        state = self._classify(indicators, inventory)
        if mid_price is None:
            return StrategyDecision(state=state, bid_levels=[], ask_levels=[], notes={})

        level_count = self._determine_level_count(state, inventory, indicators)
        bids, asks = self._build_quotes(state, inventory, mid_price, level_count)
        notes = {
            "spread": indicators.spread,
            "ret5": indicators.price_return_5s,
            "imbalance": indicators.imbalance_15s,
            "inventory": inventory,
            "levels": level_count,
        }
        return StrategyDecision(state=state, bid_levels=bids, ask_levels=asks, notes=notes)

    def _classify(self, indicators: IndicatorSnapshot, inventory: float) -> StrategyState:
        thr = self.cfg.thresholds
        inv = self.cfg.inventory
        if abs(inventory) >= inv.hard:
            return StrategyState.DEFENSIVE
        if (
            abs(indicators.price_return_5s) >= thr.momentum_ret
            or abs(indicators.imbalance_15s) >= thr.imbalance_threshold
        ):
            return StrategyState.MOMENTUM
        if indicators.spread >= thr.wide_spread:
            return StrategyState.DEFENSIVE
        return StrategyState.NORMAL

    def _determine_level_count(
        self,
        state: StrategyState,
        inventory: float,
        indicators: IndicatorSnapshot,
    ) -> int:
        max_levels = min(self.cfg.max_quotes, len([w for w in self.cfg.level_weights if w > 0]))
        max_levels = max(1, max_levels)
        inv_ratio = abs(inventory) / self.cfg.inventory.soft if self.cfg.inventory.soft else 1.0
        if state in (StrategyState.DEFENSIVE, StrategyState.MOMENTUM):
            return 1
        if inv_ratio < 0.5 and indicators.spread >= self.cfg.thresholds.tight_spread * 1.1:
            return min(3, max_levels)
        return min(2, max_levels)

    def _build_quotes(
        self,
        state: StrategyState,
        inventory: float,
        mid_price: float,
        level_count: int,
    ) -> Tuple[List[Tuple[float, int]], List[Tuple[float, int]]]:
        inv_cfg = self.cfg.inventory
        offset = self.cfg.base_offset

        inv_bias = min(max(inventory / inv_cfg.soft, -1.0), 1.0) if inv_cfg.soft else 0.0
        bid_offset = offset * (1.0 + inv_bias)
        ask_offset = offset * (1.0 - inv_bias)

        if state == StrategyState.MOMENTUM:
            if inv_bias >= 0:
                ask_offset *= 0.7
                bid_offset *= 1.3
            else:
                bid_offset *= 0.7
                ask_offset *= 1.3
        elif state == StrategyState.DEFENSIVE:
            bid_offset *= 1.5
            ask_offset *= 1.5

        bid_levels: List[Tuple[float, int]] = []
        ask_levels: List[Tuple[float, int]] = []
        weights = self._get_level_weights(level_count)
        for idx, weight in enumerate(weights):
            qty = max(1, int(inv_cfg.clip_size * weight))
            px_bid = mid_price - bid_offset - idx * 0.002
            px_ask = mid_price + ask_offset + idx * 0.002
            bid_levels.append((px_bid, qty))
            ask_levels.append((px_ask, qty))

        if inventory >= inv_cfg.soft:
            bid_levels = []
        elif inventory <= -inv_cfg.soft:
            ask_levels = []

        return bid_levels, ask_levels

    def _get_level_weights(self, count: int) -> List[float]:
        weights = [w for w in self.cfg.level_weights if w > 0]
        if not weights:
            weights = [1.0]
        if len(weights) < count:
            weights.extend([weights[-1]] * (count - len(weights)))
        return weights[:count]


# ---------------------------------------------------------------------------
# Logging helpers
# ---------------------------------------------------------------------------


class SummaryLogger:
    detail_header = [
        "timestamp",
        "state",
        "inventory",
        "mid",
        "spread",
        "ret5",
        "imbalance15",
        "levels",
        "interval",
        "notes_json",
        "bid_levels",
        "ask_levels",
    ]
    summary_header = [
        "timestamp",
        "iterations",
        "max_inventory",
        "soft_hits",
        "hard_hits",
        "orders_placed",
        "orders_cancelled",
        "defensive_iters",
        "momentum_iters",
        "min_interval",
        "max_interval",
        "avg_interval",
        "final_inventory",
    ]

    def __init__(self, detail_path: str, summary_path: str):
        self.detail_path = Path(detail_path)
        self.summary_path = Path(summary_path)
        if not self.detail_path.exists():
            self.detail_path.parent.mkdir(parents=True, exist_ok=True)
            with self.detail_path.open("w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerow(self.detail_header)
        if not self.summary_path.exists():
            self.summary_path.parent.mkdir(parents=True, exist_ok=True)
            with self.summary_path.open("w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerow(self.summary_header)

    def log_iteration(
        self,
        state: StrategyState,
        inventory: float,
        mid: Optional[float],
        indicators: IndicatorSnapshot,
        decision: StrategyDecision,
        interval: float,
        metrics: Dict[str, float],
    ) -> None:
        row = [
            time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
            state.value,
            f"{inventory:.0f}",
            f"{mid:.4f}" if mid else "",
            f"{indicators.spread:.4f}",
            f"{indicators.price_return_5s:.6f}",
            f"{indicators.imbalance_15s:.4f}",
            decision.notes.get("levels", ""),
            f"{interval:.3f}",
            json.dumps(decision.notes),
            json.dumps(decision.bid_levels),
            json.dumps(decision.ask_levels),
        ]
        with self.detail_path.open("a", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow(row)

    def log_summary(self, metrics: Dict[str, float], final_inventory: float) -> None:
        row = [
            time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
            metrics.get("iterations", 0),
            metrics.get("max_inventory", 0.0),
            metrics.get("soft_hits", 0),
            metrics.get("hard_hits", 0),
            metrics.get("orders_placed", 0),
            metrics.get("orders_cancelled", 0),
            metrics["state_counts"].get(StrategyState.DEFENSIVE, 0),
            metrics["state_counts"].get(StrategyState.MOMENTUM, 0),
            f"{metrics.get('min_interval', 0.0):.3f}",
            f"{metrics.get('max_interval', 0.0):.3f}",
            f"{(metrics.get('interval_sum', 0.0)/max(1,metrics.get('iterations',0))):.3f}",
            f"{final_inventory:.0f}",
        ]
        with self.summary_path.open("a", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow(row)


# ---------------------------------------------------------------------------
# Execution Coordinator
# ---------------------------------------------------------------------------


class ExecutionCoordinator:
    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg
        self.ticker = cfg.sampling.ticker

    def sync_orders(self, decision: StrategyDecision, inventory: float) -> Tuple[List[Dict], int]:
        desired = self._build_desired(decision, inventory)
        open_orders = self._get_open_orders()
        cancelled = self._cancel_unwanted(open_orders, desired)
        new_orders, extra_cancelled = self._place_missing(open_orders, desired)
        cancelled += extra_cancelled
        logging.info(
            "state=%s inv=%s bids=%d asks=%d spread=%.4f ret5=%.5f",
            decision.state.value,
            inventory,
            len([d for d in desired if d["side"] == "BUY"]),
            len([d for d in desired if d["side"] == "SELL"]),
            decision.notes.get("spread", float("nan")),
            decision.notes.get("ret5", float("nan")),
        )
        return new_orders, cancelled

    def _build_desired(
        self, decision: StrategyDecision, inventory: float
    ) -> List[Dict[str, float]]:
        inv_cfg = self.cfg.inventory
        desired: List[Dict[str, float]] = []
        remaining_buy = max(0, inv_cfg.hard - inventory)
        remaining_sell = max(0, inv_cfg.hard + inventory)

        def add(levels, side, remaining):
            entries = []
            for price, qty in levels:
                price = round(float(price), 4)
                qty = int(min(qty, inv_cfg.clip_size, remaining))
                if price <= 0 or qty <= 0:
                    continue
                entries.append({"side": side, "price": price, "quantity": qty})
                remaining -= qty
                if remaining <= 0:
                    break
            return entries

        desired.extend(add(decision.bid_levels, "BUY", remaining_buy))
        desired.extend(add(decision.ask_levels, "SELL", remaining_sell))
        return desired

    def _get_open_orders(self) -> Dict[Tuple[str, float], List[Dict]]:
        try:
            orders = API.orders(self.ticker)
        except Exception as exc:
            logging.error("Failed to fetch orders: %s", exc)
            return {}
        open_map: Dict[Tuple[str, float], List[Dict]] = {}
        for order in orders:
            status = order.get("status", "").upper()
            qty = float(order.get("quantity", 0.0))
            filled = float(order.get("quantity_filled", 0.0))
            if status in {"CANCELLED", "FILLED", "REJECTED"} or filled >= qty:
                continue
            side = order.get("action", "").upper()
            price = round(float(order.get("price", 0.0)), 4)
            key = (side, price)
            open_map.setdefault(key, []).append(order)
        return open_map

    def _cancel_unwanted(
        self, open_orders: Dict[Tuple[str, float], List[Dict]], desired: List[Dict[str, float]]
    ) -> int:
        cancelled = 0
        desired_keys = {(d["side"], d["price"]) for d in desired}
        for key, orders in list(open_orders.items()):
            if key not in desired_keys:
                for order in orders:
                    oid = order.get("order_id")
                    if oid is None:
                        continue
                    success = API.cancel_order(oid)
                    logging.info("Cancel order %s result=%s", oid, success)
                    cancelled += 1
                open_orders.pop(key, None)
        return cancelled

    def _place_missing(
        self, open_orders: Dict[Tuple[str, float], List[Dict]], desired: List[Dict[str, float]]
    ) -> Tuple[List[Dict], int]:
        created: List[Dict] = []
        extra_cancelled = 0
        for entry in desired:
            key = (entry["side"], entry["price"])
            existing = open_orders.get(key, [])
            if existing:
                existing.pop()
                while existing:
                    extra = existing.pop()
                    oid = extra.get("order_id")
                    if oid:
                        API.cancel_order(oid)
                        logging.info("Cancel extra order %s @ %.4f", oid, entry["price"])
                        extra_cancelled += 1
                continue
            resp = API.place_order(
                ticker=self.ticker,
                side=entry["side"],
                qty=entry["quantity"],
                px=entry["price"],
            )
            logging.info(
                "Place %s %s @ %.4f result=%s",
                entry["side"],
                entry["quantity"],
                entry["price"],
                resp.get("success") if isinstance(resp, dict) else resp,
            )
            if isinstance(resp, dict) and resp.get("success"):
                created.append(
                    {
                        "order_id": resp.get("order_id"),
                        "side": entry["side"],
                        "price": entry["price"],
                        "quantity": entry["quantity"],
                        "type": "LIMIT",
                    }
                )
        return created, extra_cancelled


# ---------------------------------------------------------------------------
# Strategy runner and helpers
# ---------------------------------------------------------------------------


class StrategyRunner:
    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg
        self.buffer = MarketDataBuffer(seconds=cfg.sampling.history_window)
        self.indicators = IndicatorEngine(self.buffer)
        self.strategy = MarketMakerStrategy(cfg)
        self.executor = ExecutionCoordinator(cfg)
        self.logger = SummaryLogger(cfg.log_path, cfg.summary_path)
        self.metrics = self._init_metrics()
        self.last_tas_ts: Optional[float] = None
        self.current_interval = cfg.sampling.interval
        self.prev_state: Optional[StrategyState] = None
        self.last_inventory: float = 0.0
        self.last_mid: Optional[float] = None

    def run(self) -> None:
        ticker = self.cfg.sampling.ticker
        logging.info("Starting strategy on %s interval=%.2fs", ticker, self.cfg.sampling.interval)
        try:
            while True:
                start_ts = time.time()
                self._update_market_data(ticker)
                mid = self.buffer.latest_mid()
                if mid is not None:
                    self.last_mid = mid
                try:
                    inventory = API.position(ticker)
                except Exception as exc:
                    logging.error("Failed to fetch position: %s", exc)
                    inventory = 0.0
                indicators = self.indicators.compute()
                decision = self.strategy.decide(indicators, inventory, mid)
                new_orders, cancelled = self.executor.sync_orders(decision, inventory)
                self.metrics["orders_placed"] += len(new_orders)
                self.metrics["orders_cancelled"] += cancelled
                self._handle_state_transition(decision.state)
                self._apply_inventory_controls(inventory)
                self._update_metrics(decision, inventory)
                self.logger.log_iteration(
                    decision.state,
                    inventory,
                    mid,
                    indicators,
                    decision,
                    self.current_interval,
                    self.metrics,
                )
                elapsed = time.time() - start_ts
                self.current_interval = self._compute_interval(decision, indicators, inventory)
                time.sleep(max(0.0, self.current_interval - elapsed))
        except KeyboardInterrupt:
            logging.info("Strategy interrupted by user.")
        finally:
            self.logger.log_summary(self.metrics, self.last_inventory)

    def _init_metrics(self) -> Dict[str, float]:
        return {
            "iterations": 0,
            "max_inventory": 0.0,
            "soft_hits": 0,
            "hard_hits": 0,
            "orders_placed": 0,
            "orders_cancelled": 0,
            "state_counts": {state: 0 for state in StrategyState},
            "min_interval": self.cfg.sampling.max_interval,
            "max_interval": self.cfg.sampling.min_interval,
            "interval_sum": 0.0,
        }

    def _update_metrics(self, decision: StrategyDecision, inventory: float) -> None:
        self.metrics["iterations"] += 1
        self.metrics["state_counts"][decision.state] += 1
        self.metrics["max_inventory"] = max(self.metrics["max_inventory"], abs(inventory))
        if abs(inventory) >= self.cfg.inventory.soft:
            self.metrics["soft_hits"] += 1
        if abs(inventory) >= self.cfg.inventory.hard:
            self.metrics["hard_hits"] += 1
        self.metrics["min_interval"] = min(self.metrics["min_interval"], self.current_interval)
        self.metrics["max_interval"] = max(self.metrics["max_interval"], self.current_interval)
        self.metrics["interval_sum"] += self.current_interval
        self.last_inventory = inventory

    def _handle_state_transition(self, new_state: StrategyState) -> None:
        if self.prev_state is None:
            self.prev_state = new_state
            return
        if new_state != self.prev_state and new_state != StrategyState.NORMAL:
            logging.info("State transition %s -> %s, clearing quotes", self.prev_state, new_state)
            API.cancel_all()
        self.prev_state = new_state

    def _apply_inventory_controls(self, inventory: float) -> None:
        if abs(inventory) >= self.cfg.inventory.hard * 0.95:
            logging.warning("Inventory near hard limit (%s). Attempting emergency flatten.", inventory)
            self._emergency_flatten(inventory)

    def _emergency_flatten(self, inventory: float) -> None:
        if self.last_mid is None:
            return
        side = "SELL" if inventory > 0 else "BUY"
        qty = min(self.cfg.inventory.clip_size, abs(inventory))
        if qty <= 0:
            return
        price = self.last_mid + (0.05 if side == "SELL" else -0.05)
        API.place_order(self.cfg.sampling.ticker, side, qty, px=price)

    def _update_market_data(self, ticker: str) -> None:
        try:
            book = API.sec_book(ticker)
        except Exception as exc:
            logging.error("Failed to fetch book: %s", exc)
            return
        bids = book.get("bids") or []
        asks = book.get("asks") or []
        bid_quote = bids[0] if bids else {}
        ask_quote = asks[0] if asks else {}
        snap = BookSnapshot(
            timestamp=time.time(),
            bid=float(bid_quote.get("price") or 0.0),
            ask=float(ask_quote.get("price") or 0.0),
            bid_qty=float(bid_quote.get("quantity") or 0.0),
            ask_qty=float(ask_quote.get("quantity") or 0.0),
        )
        self.buffer.add_book(snap)

        try:
            tas = API.sec_tas(ticker, after=self.last_tas_ts, limit=500)
        except Exception as exc:
            logging.error("Failed to fetch trades: %s", exc)
            tas = []
        prints: List[TradePrint] = []
        if tas:
            ts_values = []
            raw_ts_values = []
            for trd in tas:
                raw_ts = trd.get("timestamp")
                ts_val = _to_epoch(raw_ts)
                ts_values.append(ts_val)
                if raw_ts is not None:
                    raw_ts_values.append(raw_ts)
                prints.append(
                    TradePrint(
                        timestamp=ts_val,
                        price=float(trd["price"]),
                        quantity=float(trd["quantity"]),
                        side=trd.get("side", "BUY"),
                    )
                )
            if raw_ts_values:
                self.last_tas_ts = max(raw_ts_values)
            elif ts_values:
                self.last_tas_ts = max(ts_values)
        if prints:
            self.buffer.add_trades(prints)

    def _compute_interval(
        self,
        decision: StrategyDecision,
        indicators: IndicatorSnapshot,
        inventory: float,
    ) -> float:
        cfg = self.cfg.sampling
        base = cfg.interval
        min_i = cfg.min_interval
        max_i = cfg.max_interval
        thr = self.cfg.thresholds
        inv_ratio = abs(inventory) / self.cfg.inventory.soft if self.cfg.inventory.soft else 1.0
        momentum_signal = (
            abs(indicators.price_return_5s) >= thr.momentum_ret
            or abs(indicators.imbalance_15s) >= thr.imbalance_threshold
        )
        if decision.state in {StrategyState.MOMENTUM, StrategyState.DEFENSIVE} or momentum_signal:
            return max(min_i, base * 0.55)
        if indicators.spread <= thr.tight_spread and inv_ratio < 0.3:
            return min(max_i, base * 1.5)
        return min(max_i, max(min_i, base))


def parse_args() -> StrategyConfig:
    parser = argparse.ArgumentParser(description="Rotman MM strategy framework")
    parser.add_argument("--ticker", default="ALGO")
    parser.add_argument("--interval", type=float, default=0.8)
    parser.add_argument("--history", type=int, default=60)
    parser.add_argument("--base-offset", type=float, default=0.015)
    parser.add_argument("--max-quotes", type=int, default=3)
    parser.add_argument("--min-interval", type=float, default=0.3)
    parser.add_argument("--max-interval", type=float, default=1.5)
    parser.add_argument("--soft-limit", type=int, default=12500)
    parser.add_argument("--hard-limit", type=int, default=24500)
    parser.add_argument("--clip-size", type=int, default=5000)
    parser.add_argument("--momentum-ret", type=float, default=0.0005)
    parser.add_argument("--imbalance-threshold", type=float, default=0.2)
    parser.add_argument("--log-path", default="session_log.csv")
    parser.add_argument("--summary-path", default="session_summary.csv")
    parser.add_argument(
        "--level-weights",
        type=str,
        default="0.4,0.6,0.3",
        help="Comma separated weights per level",
    )
    args = parser.parse_args()

    cfg = StrategyConfig()
    cfg.sampling.ticker = args.ticker
    cfg.sampling.interval = args.interval
    cfg.sampling.history_window = args.history
    cfg.sampling.min_interval = args.min_interval
    cfg.sampling.max_interval = args.max_interval
    cfg.base_offset = args.base_offset
    cfg.max_quotes = args.max_quotes
    cfg.inventory.soft = args.soft_limit
    cfg.inventory.hard = args.hard_limit
    cfg.inventory.clip_size = args.clip_size
    cfg.thresholds.momentum_ret = args.momentum_ret
    cfg.thresholds.imbalance_threshold = args.imbalance_threshold
    cfg.log_path = args.log_path
    cfg.summary_path = args.summary_path
    weights = [float(w) for w in args.level_weights.split(",") if w.strip()]
    if weights:
        cfg.level_weights = weights
    return cfg


def _to_epoch(value) -> float:
    if value is None:
        return time.time()
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            from datetime import datetime

            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
            except ValueError:
                return time.time()
    return time.time()


def main():
    cfg = parse_args()
    StrategyRunner(cfg).run()


if __name__ == "__main__":
    main()
