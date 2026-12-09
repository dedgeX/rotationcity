"""Spike (throwaway): what happened to the coins after the crowd rotated into them?

For every backfilled day D, sellers sold on D and we watched their buys until D+1.
A daily job would publish the map at the end of D+1, so the honest "would it have helped"
number is the move over the next day:  r_next = close(D+2) / close(D+1) - 1.
r_during = close(D+1) / close(D) - 1 is the move while the crowd was buying.

usage: python3 -I outcomes.py <out.json> <day_file.json>...
  Days already in <out.json> and not given here are kept, so a daily run only needs the recent days.
Reads CG_PRO_API_KEY from the environment; never prints it.
"""
import concurrent.futures as cf, json, os, sys, time, urllib.request, urllib.error, calendar

# IPv6 to the API is broken on this network and Python tries it first (80 s per call); use IPv4 only.
import socket as _socket
_gai = _socket.getaddrinfo
_socket.getaddrinfo = lambda host, port, family=0, *a, **k: _gai(host, port, _socket.AF_INET, *a, **k)


B = "https://pro-api.coingecko.com/api/v3"
H = {"x-cg-pro-api-key": os.environ["CG_PRO_API_KEY"], "user-agent": "bagmig-spike/0.1"}


def get(path):
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(B + path, headers=H), timeout=40) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(4 * (i + 1)); continue
            return {"_error": e.code}
        except Exception:
            time.sleep(2)
    return {"_error": "retries"}


def main():
    out, files = sys.argv[1], sys.argv[2:]
    days = [json.load(open(f)) for f in files]
    days = [d for d in days if d.get("day") not in (None, "live")]
    want = {}  # mint -> pool
    for d in days:
        for m, n in d["nodes"].items():
            if n["in_w"] >= 3 or n.get("src"):
                if n.get("pool"): want.setdefault(m, n["pool"])
                else: want.setdefault(m, "")

    def pool_of(m):
        d = get(f"/onchain/networks/solana/tokens/{m}/pools?page=1")
        ps = d.get("data") or []
        return m, ps[0]["attributes"]["address"] if ps else ""
    missing = [m for m, p in want.items() if not p]
    with cf.ThreadPoolExecutor(5) as ex:
        for m, p in ex.map(pool_of, missing): want[m] = p

    def closes(item):
        m, p = item
        if not p: return m, {}
        d = get(f"/onchain/networks/solana/pools/{p}/ohlcv/day?limit=30&currency=usd")
        rows = (d.get("data") or {}).get("attributes", {}).get("ohlcv_list", []) if "data" in d else []
        return m, {int(r[0]): float(r[4]) for r in rows}
    with cf.ThreadPoolExecutor(5) as ex:
        close = dict(ex.map(closes, list(want.items())))

    old = json.load(open(out)) if os.path.exists(out) else {}
    res = dict(old.get("returns", {}))
    for d in days:
        D = calendar.timegm(time.strptime(d["day"], "%Y-%m-%d"))
        row = {}
        for m, n in d["nodes"].items():
            c = close.get(m) or {}
            c0, c1, c2 = c.get(D), c.get(D + 86400), c.get(D + 2 * 86400)
            if not c1: continue
            # coins born after day D have no close on D: "during" is unknown, "next" still counts.
            # The D+2 candle must be complete (closed before now), or "next" is a partial day.
            done = D + 3 * 86400 <= time.time()
            row[m] = {"during": (c1 / c0 - 1) if c0 else None, "next": (c2 / c1 - 1) if c2 and done else None}
        res[d["day"]] = row
        print(d["day"], "coins with prices:", len(row), "with next-day:", sum(1 for r in row.values() if r["next"] is not None))
    json.dump({"pools": {**old.get("pools", {}), **want}, "returns": res}, open(out + ".tmp", "w")); os.replace(out + ".tmp", out)


if __name__ == "__main__":
    main()
