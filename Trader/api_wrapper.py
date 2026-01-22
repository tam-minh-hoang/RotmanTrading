#!/usr/bin/env python
# coding: utf-8

# # api requests

# In[1]:


import requests

BASE = "http://localhost:9999/v1"
HEADERS = {"X-API-Key": "dshinbot"}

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
    def case():                return _get("/case")
    @staticmethod
    def sec_book(ticker):      return _get("/securities/book", ticker=ticker)
    @staticmethod
    def tenders():             return _get("/tenders") # gets all active tenders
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
    def decline_tender(tid):   return _delete(f"/tenders/{tid}")
    @staticmethod
    def orders():              return _get("/orders")
    @staticmethod
    def place_order(ticker, side, qty, px):
        params = {
            "ticker": ticker,
            "type": "LIMIT",
            "quantity": int(qty),
            "action": side,
            "price": float(px)
        }
        r = requests.post(f"{BASE}/orders", headers=HEADERS, params=params)
        if r.status_code == 200:
            print(f"[API] Placed {side} {qty:.0f} {ticker} @ {px:.2f}")
            return True
        else:
            print(f"[API] Failed to place order ({r.status_code}): {r.text}")
            return False

    @staticmethod
    def position(ticker):
        """Return the current position for a given ticker using /securities."""
        try:
            data = _get("/securities", ticker=ticker)
            # The endpoint returns a list of one or more dicts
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
    def cancel_all():          return _post("/commands/cancel")


# In[ ]:





# In[ ]:





# In[ ]:




