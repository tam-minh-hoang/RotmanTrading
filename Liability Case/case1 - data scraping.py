
import signal
import requests
import csv
import os
from zoneinfo import ZoneInfo
from datetime import datetime
from time import sleep

# this class definition allows us to print error messages and stop the program when needed
class ApiException(Exception):
    pass

# this signal handler allows for a graceful shutdown when CTRL+C is pressed
def signal_handler(signum, frame):
    global shutdown
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    shutdown = True

# set API key
BASE = "http://localhost:9999/v1"
API_KEY = "ZKSJR610"  # change your personal API here, then run the code
HEADERS = {"X-API-Key": API_KEY} 
OUT = "tenders_log.csv"
# send request in every 0.5 second
POLL = 0.5

sess = requests.Session()
sess.headers.update(HEADERS)

# get the list of active tinders
def get_json(path, params = None):
    r = sess.get(f"{BASE}{path}", headers = HEADERS,
                     params = params, timeout = 2)
    if r.status_code == 401:  # 401 means unauthorized
        raise ApiException("Invalid or missing X-API-Key.") 
    if r.status_code == 429: # 429 means traffic limiting, waiting for 1 second
        wait = int(r.headers.get("Retry-After", 1))
        sleep(wait)
        return get_json(path, params)
    r.raise_for_status()
    return r.json()

# set up the head of csv file
header = ["ts", "tick", "tender_id", "ticker", "action", "price", "qty",
          "best_bid","best_ask"]

# calculate best bid & ask price when tinder shows up
def book(ticker):
    b = get_json("/securities/book", {"ticker": ticker})
    bids, asks = b.get("bids", []), b.get("asks", [])
    if not bids or not asks:
        return None, None
    bb = bids[0]["price"]
    ba = asks[0]["price"]
    return bb, ba

# generate a new file if there was no file
if not os.path.exists(OUT) or os.path.getsize(OUT) == 0:
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(header)

# set ctrl+c to shutdown the proccess
signal.signal(signal.SIGINT, signal_handler)
shutdown = False

# define current id to prevent generate more datas(cause bb and ba is always change, so that they will be recorded into csv file)
CURRENT_ID = None  
DEADLINE_TICK = -1        
EXPIRE_BUFFER = 2  

while not shutdown:
    # ts as the newyork time while receive the tinder offer
    ts   = datetime.now(ZoneInfo("America/New_York")).isoformat(timespec="seconds")
    tick = get_json("/case")["tick"]
    tenders = get_json("/tenders") or []
    
    # if there is no tender offer, define current tinder id as none
    if not tenders:
        CURRENT_ID = None
    else:
        t = tenders[0]
        if CURRENT_ID != t["tender_id"]:
         bb, ba = book(t["ticker"])
         rows = [[
             ts,
             t["tick"],
             t["tender_id"],
             t["ticker"],
             t["action"],
             t["price"],
             t["quantity"],
             bb,
             ba
         ]]
         with open(OUT, "a", newline="", encoding="utf-8") as f:
             csv.writer(f).writerows(rows)
             
         CURRENT_ID    = t["tender_id"]
         DEADLINE_TICK = t["tick"] + t["expires"]
         # prevent to write more than one rows in one tiner offer
         if CURRENT_ID is not None and tick > DEADLINE_TICK + EXPIRE_BUFFER:
            CURRENT_ID = None

    sleep(POLL)
