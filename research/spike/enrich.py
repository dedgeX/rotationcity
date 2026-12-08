"""Spike (throwaway): fix coin age and liquidity in day files.

A coin's top pool is often its post-graduation pool, so "top pool created" makes old coins look
new. Use the earliest pool among the coin's top pools instead, and sum their liquidity.

usage: python3 -I enrich.py <day_file.json>...   (rewrites each file in place)
Reads CG_PRO_API_KEY from the environment; never prints it.
"""
import json, os, sys, time, urllib.request, urllib.error

# IPv6 to the API is broken on this network and Python tries it first (80 s per call); use IPv4 only.
import socket as _socket
_gai = _socket.getaddrinfo
_socket.getaddrinfo = lambda host, port, family=0, *a, **k: _gai(host, port, _socket.AF_INET, *a, **k)


B = "https://pro-api.coingecko.com/api/v3"
H = {"x-cg-pro-api-key": os.environ["CG_PRO_API_KEY"], "user-agent": "bagmig-spike/0.1"}
cache = {}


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
    for f in sys.argv[1:]:
        d = json.load(open(f))
        ids = [m for m, n in d["nodes"].items() if (n["in_w"] >= 2 or n.get("src")) and m not in cache]
        for i in range(0, len(ids), 30):
            r = get("/onchain/networks/solana/tokens/multi/" + ",".join(ids[i:i + 30]) + "?include=top_pools")
            pools = {p["id"]: p["attributes"] for p in r.get("included", []) if p.get("type") == "pool"}
            for t in r.get("data", []):
                tp = [pools[x["id"]] for x in ((t.get("relationships") or {}).get("top_pools") or {}).get("data", []) if x["id"] in pools]
                made = [p["pool_created_at"] for p in tp if p.get("pool_created_at")]
                cache[t["attributes"]["address"]] = {"created": min(made) if made else "",
                                                     "liq": sum(float(p.get("reserve_in_usd") or 0) for p in tp)}
        fixed = 0
        for m, n in d["nodes"].items():
            if m in cache:
                n["created"], n["liq"] = cache[m]["created"], cache[m]["liq"]; fixed += 1
        json.dump(d, open(f, "w"))
        print(f"{f}: updated {fixed} coins")


if __name__ == "__main__":
    main()
