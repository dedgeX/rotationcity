"""Spike: remember which memecoins are live right now, so a later day-mode run can rank that day's coins.

Day mode ranks candidates by a probe on the day itself, but the candidate list comes from
today's pools. Saving the list every few hours keeps coins that were active then and died since.

usage: python3 -I candidates.py <rolling.json>   (appends; mint -> first-seen unix time)
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bubble_day as bd  # reuses get(), BASE, MEME_DEXES and the IPv4 fix


def main():
    path = sys.argv[1]
    seen = json.load(open(path)) if os.path.exists(path) else {}
    srcs = [f"/onchain/networks/solana/pools?sort={k}&page={p}"
            for k in ("h24_volume_usd_desc", "h24_tx_count_desc") for p in range(1, 11)]
    srcs += [f"/onchain/networks/solana/trending_pools?duration={d}&page={p}" for d in ("24h", "6h", "1h") for p in range(1, 6)]
    now, new = int(time.time()), 0
    for src in srcs:
        for p in bd.get(src).get("data", []):
            base = p["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
            dex = p["relationships"]["dex"]["data"]["id"]
            if base in bd.BASE or not (dex in bd.MEME_DEXES or base.endswith(("pump", "bonk"))): continue
            if base not in seen: seen[base] = now; new += 1
    json.dump(seen, open(path + ".tmp", "w")); os.replace(path + ".tmp", path)
    print(f"{time.strftime('%F %H:%M', time.gmtime(now))} candidates: +{new}, {len(seen)} total, {bd.calls} calls")


if __name__ == "__main__":
    main()
