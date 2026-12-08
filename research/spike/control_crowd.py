"""Spike (throwaway): build the day-D control crowd and compute lift for one report crowd.

usage: python3 -I control_crowd.py <day YYYY-MM-DD> <report_v3.json> <out_dir>
Reads CG_PRO_API_KEY from the environment; never prints it.
"""
import calendar, collections, concurrent.futures as cf, json, os, random, sys, time
import urllib.parse, urllib.request, urllib.error

B = "https://pro-api.coingecko.com/api/v3"
H = {"x-cg-pro-api-key": os.environ["CG_PRO_API_KEY"], "user-agent": "bagmig-spike/0.1"}
BASE = {
    "So11111111111111111111111111111111111111112", "So11111111111111111111111111111111111111111",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
    "3NZ9JMVBmGAqocybic2c7LQCJScmgsAZ6vQqTDzcqmJh", "USD1ttGY1N17NEEHLmELoaybftRBUSErhqYiQzvEmuB",
    "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij",
    "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn", "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So",
    "jupSoLaHXQiZZTSfEWMTRRgpnyFm8f6sZdosWBjx93v", "bSo13r4TkiE4KumL71LsHTPpL2euBYLFx6h9HP3piy1",
    "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo",  # PYUSD
}
MEME_DEXES = {"pumpswap", "pump-fun", "raydium-launchlab", "meteora-dbc", "letsbonk-fun"}
FOLLOW_S, HEAVY, DUST, MIN_SELL = 72 * 3600, 300, 10, 50


def unix(s): return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))


def get(path):
    err = None
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(B + path, headers=H), timeout=40) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(4 * (i + 1)); continue
            return {"_error": e.code, "_body": e.read()[:200].decode(errors="replace")}
        except Exception as e:
            err = str(e); time.sleep(2)
    return {"_error": err or "retries"}


def main():
    day, report_path, out = sys.argv[1:4]
    d0 = unix(day + "T00:00:00"); d1 = d0 + 86400
    os.makedirs(out, exist_ok=True)

    # 1. candidate pools: today's top/trending + recently created, memecoin bases only
    cands = {}
    srcs = [f"/onchain/networks/solana/pools?sort=h24_volume_usd_desc&page={p}" for p in range(1, 11)]
    srcs += [f"/onchain/networks/solana/trending_pools?duration={d}&page={p}" for d in ("24h", "6h") for p in range(1, 6)]
    for src in srcs:
        for p in get(src).get("data", []):
            a = p["attributes"]; base = p["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
            quote = p["relationships"]["quote_token"]["data"]["id"].split("_", 1)[1]
            dex = p["relationships"]["dex"]["data"]["id"]
            meme = dex in MEME_DEXES or base.endswith(("pump", "bonk"))
            if base in BASE or not meme:
                continue
            cands[a["address"]] = {"name": a["name"], "base": base, "created": a["pool_created_at"]}
    print(f"candidate memecoin pools: {len(cands)}")

    # 2. their volume on day D (daily OHLCV)
    def vol(addr):
        d = get(f"/onchain/networks/solana/pools/{addr}/ohlcv/day?limit=14")
        rows = d.get("data", {}).get("attributes", {}).get("ohlcv_list", []) if "data" in d else []
        return addr, next((r[5] for r in rows if r[0] == d0), 0)
    with cf.ThreadPoolExecutor(6) as ex:
        vols = dict(ex.map(vol, list(cands)))
    by_token = collections.defaultdict(float)
    for addr, v in vols.items():
        by_token[cands[addr]["base"]] += v
    top = sorted(by_token.items(), key=lambda kv: -kv[1])[:10]
    names = {cands[a]["base"]: cands[a]["name"] for a in cands}
    print(f"top 10 memecoins by volume on {day}:")
    for m, v in top:
        print(f"  ${v:>12,.0f}  {names[m][:30]:30} {m}")

    # 3. sellers of each on day D (token-level range, cursor paging, cap 40 pages per token)
    def sellers_of(mint):
        last, pages = {}, 0
        for s in range(d0, d1, 3600):
            cur = None
            while pages < 40:
                q = (f"/onchain/networks/solana/tokens/{mint}/trades/range?from={s}&to={s + 3600}"
                     f"&trade_volume_in_usd_greater_than={MIN_SELL}&per_page=300")
                if cur: q += "&cursor=" + urllib.parse.quote(cur)
                d = get(q); pages += 1
                if "_error" in d: break
                for t in (x["attributes"] for x in d.get("data", [])):
                    if t["kind"] == "sell" and t["from_token_address"] == mint:
                        w = t["tx_from_address"]; last[w] = max(last.get(w, ""), t["block_timestamp"])
                cur = (d.get("meta") or {}).get("next_cursor")
                if not cur or not d.get("data"): break
        return mint, last, pages
    pool = {}
    with cf.ThreadPoolExecutor(4) as ex:
        for mint, last, pages in ex.map(sellers_of, [m for m, _ in top]):
            print(f"  {names[mint][:20]:20} sellers {len(last):5d}  pages {pages}")
            for w, ts in last.items():
                if w not in pool or ts > pool[w][1]:
                    pool[w] = (mint, ts)
    rnd = random.Random(f"control:{day}")
    sample = rnd.sample(sorted(pool), min(300, len(pool)))
    print(f"control pool {len(pool)} sellers -> sampled {len(sample)}")

    # 4. follow 72h, record every buy with hours after the sell
    def follow(w):
        src, ts = pool[w]; s = unix(ts); e = min(s + FOLLOW_S, int(time.time()) - 120)
        d = get(f"/onchain/networks/solana/wallets/{w}/trades?from={s}&to={e}&per_page=300")
        if "_error" in d: return w, {"error": d["_error"]}
        tr = [x["attributes"] for x in d.get("data", [])]
        buys = [{"mint": r["to_token_address"], "usd": float(r["volume_in_usd"] or 0),
                 "h": round((unix(r["block_timestamp"]) - s) / 3600, 3)}
                for r in tr if r["kind"] == "buy" and r["block_timestamp"] > ts
                and r["to_token_address"] not in BASE and float(r["volume_in_usd"] or 0) >= DUST]
        return w, {"source": src, "heavy": len(tr) >= HEAVY, "follow_h": round((e - s) / 3600, 1), "buys": buys}
    with cf.ThreadPoolExecutor(6) as ex:
        control = dict(ex.map(follow, sample))
    json.dump({"day": day, "top": top, "names": names, "control": control},
              open(os.path.join(out, f"control_{day}.json"), "w"), indent=1)

    # 5. lift for the report crowd
    rep = json.load(open(report_path))
    crowd = {w: r for w, r in rep["results"].items() if "error" not in r and not r["heavy"]}
    ctrl = {w: r for w, r in control.items() if "error" not in r and not r["heavy"] and w not in crowd}
    print(f"\nreport crowd (non-bot): {len(crowd)} | control (non-bot, not in crowd): {len(ctrl)} "
          f"| control bots: {sum(1 for r in control.values() if r.get('heavy'))}")
    counts = collections.Counter(m for r in crowd.values() for m in r["buy_mints"])
    rows = []
    for m, c in counts.items():
        eligible = [r for r in ctrl.values() if r["source"] != m]
        b = sum(1 for r in eligible if any(x["mint"] == m and x["h"] <= 72 for x in r["buys"]))
        share = c / len(crowd); base_share = b / len(eligible) if eligible else 0
        floor = base_share == 0
        lift = share / (base_share if base_share else 1 / max(len(eligible), 1))
        rows.append({"mint": m, "buyers": c, "share": share, "baseline": base_share,
                     "lift": lift, "lift_floor": floor})
    rows.sort(key=lambda r: (-(r["buyers"] >= 20 and r["share"] >= .10), -r["lift"]))
    json.dump({"report": rep["mint"], "crowd": len(crowd), "control": len(ctrl), "rows": rows},
              open(os.path.join(out, "lift.json"), "w"), indent=1)
    print("destinations with >= 10 buyers, by lift:")
    for r in sorted((r for r in rows if r["buyers"] >= 10), key=lambda r: -r["lift"])[:15]:
        tag = "HEADLINE-OK" if r["buyers"] >= 20 and r["share"] >= .10 and r["lift"] >= 2 else ""
        print(f"  {r['buyers']:4d}  share {r['share']:6.1%}  base {r['baseline']:6.1%}  "
              f"lift {'>' if r['lift_floor'] else ' '}{r['lift']:5.1f}x  {tag:11}  {r['mint']}")


if __name__ == "__main__":
    main()
