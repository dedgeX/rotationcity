"""Find Solana pools that peaked (daily volume >= $1M) on given days and crashed since.
usage: python3 -I find_collapsed.py <out.json>"""
import json, os, sys, time, urllib.request, urllib.error

B = "https://pro-api.coingecko.com/api/v3"
H = {"x-cg-pro-api-key": os.environ["CG_PRO_API_KEY"], "user-agent": "longtail-probe/0.1"}


def get(path):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(B + path, headers=H), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(5 * (i + 1)); continue
            return {"_error": e.code, "_path": path}
    return {"_error": "retries"}


cands = {}
for src in ["/onchain/networks/solana/pools?sort=h24_volume_usd_desc&page=%d",
            "/onchain/networks/solana/trending_pools?duration=24h&page=%d",
            "/onchain/networks/solana/trending_pools?duration=6h&page=%d"]:
    for page in range(1, 6):
        d = get(src % page)
        for p in d.get("data", []):
            a = p["attributes"]
            cands[a["address"]] = {"name": a["name"], "created": a["pool_created_at"],
                                   "base": p["relationships"]["base_token"]["data"]["id"].split("_", 1)[1],
                                   "dex": p["relationships"]["dex"]["data"]["id"]}
print("candidate pools:", len(cands))
young = {k: v for k, v in cands.items() if "2026-11-28" <= (v["created"] or "") <= "2026-12-07"}
print("created Nov 28 - Dec 7:", len(young))
out = []
for addr, v in young.items():
    d = get(f"/onchain/networks/solana/pools/{addr}/ohlcv/day?limit=14")
    rows = d.get("data", {}).get("attributes", {}).get("ohlcv_list", []) if "data" in d else []
    if not rows:
        continue
    rows = sorted(rows)  # [ts, o, h, l, c, vol]
    peak = max(rows, key=lambda r: r[5])
    peak_day = time.strftime("%Y-%m-%d", time.gmtime(peak[0]))
    last_close = rows[-1][4]
    drop = (last_close / peak[2] - 1) if peak[2] else 0
    out.append({"pool": addr, **v, "peak_day": peak_day, "peak_vol": round(peak[5]),
                "drop_from_peak_high": round(drop, 3), "last_day_vol": round(rows[-1][5])})
out.sort(key=lambda r: -r["peak_vol"])
for r in out[:40]:
    print(f"{r['peak_day']}  vol {r['peak_vol']:>11,}  drop {r['drop_from_peak_high']:+.0%}  now vol {r['last_day_vol']:>10,}  {r['name'][:24]:24} {r['dex']:10} {r['pool']}")
json.dump(out, open(sys.argv[1], "w"), indent=1)
