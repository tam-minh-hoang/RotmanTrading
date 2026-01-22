#!/usr/bin/env python
# coding: utf-8

# # api requests - Enhanced version with all endpoints

import requests

BASE = "http://localhost:9999/v1"
HEADERS = {"X-API-Key": "ZKSJR610"}

def _get(path, **params):
    r = requests.get(f"{BASE}{path}", headers=HEADERS, params=params or None)
    r.raise_for_status()
    return r.json()

def _post(path, payload=None):
    r = requests.post(f"{BASE}{path}", headers=HEADERS, json=payload or None)
    return r.status_code in (200, 201, 204)

def _delete(path):
    r = requests.delete(f"{BASE}{path}", headers=HEADERS)
    return r.status_code in (200, 204)

class API:
    @staticmethod
    def case():
        """Get case information and status."""
        return _get("/case")
    
    @staticmethod
    def limits():
        """Get current gross/net position limits and fines."""
        return _get("/limits")
    
    @staticmethod
    def sec_book(ticker):
        """Get order book for a security."""
        return _get("/securities/book", ticker=ticker)
    
    @staticmethod
    def sec_history(ticker, period=None, limit=None):
        """Get OHLC history for a security."""
        params = {"ticker": ticker}
        if period is not None:
            params["period"] = period
        if limit is not None:
            params["limit"] = limit
        return _get("/securities/history", **params)
    
    @staticmethod
    def sec_tas(ticker, after=None, period=None, limit=None):
        """
        Get time and sales history for a security.
        Use 'after' parameter to get only incremental data.
        """
        params = {"ticker": ticker}
        if after is not None:
            params["after"] = after
        if period is not None:
            params["period"] = period
        if limit is not None:
            params["limit"] = limit
        return _get("/securities/tas", **params)
    
    @staticmethod
    def tenders():
        """Get all active tenders."""
        return _get("/tenders")
    
    @staticmethod
    def accept_tender(tid):
        """Accept a tender offer by its tender_id."""
        path = f"/tenders/{tid}"
        r = requests.post(f"{BASE}{path}", headers=HEADERS)
        if r.status_code == 200:
            print(f"[API] Accepted tender {tid}")
            return True
        else:
            print(f"[API] Tender {tid} not accepted (status={r.status_code}, msg={r.text})")
            return False
    
    @staticmethod
    def decline_tender(tid):
        """Decline a tender offer."""
        return _delete(f"/tenders/{tid}")
    
    @staticmethod
    def orders(ticker=None):
        """Get orders, optionally filtered by ticker."""
        if ticker:
            return _get("/orders", ticker=ticker)
        return _get("/orders")
    
    @staticmethod
    def get_order(order_id):
        """Get details of a specific order."""
        return _get(f"/orders/{order_id}")
    
    @staticmethod
    def place_order(ticker, side, qty, px=None, order_type="LIMIT"):
        """Place an order (LIMIT by default, MARKET optional)."""
        params = {
            "ticker": ticker,
            "type": order_type,
            "quantity": int(qty),
            "action": side,
        }
        if order_type.upper() == "LIMIT":
            params["price"] = float(px)
        r = requests.post(f"{BASE}/orders", headers=HEADERS, params=params)
        if r.status_code == 200:
            data = {}
            try:
                data = r.json()
            except ValueError:
                pass
            print(
                f"[API] Placed {order_type} {side} {qty:.0f} {ticker}"
                + (f" @ {px:.2f}" if order_type.upper() == "LIMIT" and px is not None else "")
            )
            return {"success": True, "order_id": data.get("order_id"), "data": data}
        else:
            print(f"[API] Failed to place order ({r.status_code}): {r.text}")
            return {"success": False, "error": r.text}

    @staticmethod
    def position(ticker):
        """Return the current position for a given ticker."""
        try:
            data = _get("/securities", ticker=ticker)
            if isinstance(data, list) and len(data) > 0:
                pos = data[0].get("position", 0.0)
                return float(pos)
            elif isinstance(data, dict) and "position" in data:
                return float(data["position"])
            else:
                return 0.0
        except Exception as e:
            print(f"[API] position() error for {ticker}: {e}")
            return 0.0
    
    @staticmethod
    def securities():
        """Return the full list of securities with positions."""
        return _get("/securities")

    @staticmethod
    def cancel_order(order_id):
        """Cancel a specific order by ID."""
        return _delete(f"/orders/{order_id}")

    @staticmethod
    def cancel_all():
        """Cancel all open orders."""
        return _post("/commands/cancel")
