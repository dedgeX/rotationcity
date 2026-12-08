"""Throwaway probe v2: sellers of a token in a past window -> what they bought in the 72h after.

usage: python3 -I migration_v2.py <pool> <mint> <from_iso> <to_iso> <out_dir> [min_sell_usd=50]
"""
import collections, concurrent.futures as cf, json, os, sys, time, calendar
import urllib.request, urllib.error

B = "https://pro-api.coingecko.com/api/v3"
H = {"x-cg-pro-api-key": os.environ["CG_PRO_API_KEY"], "user-agent": "longtail-probe/0.2"}
BASE_ASSETS = {
    "So11111111111111111111111111111111111111112", "So11111111111111111111111111111111111111111",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
    "3NZ9JMVBmGAqocybic2c7LQCJScmgsAZ6vQqTDzcqmJh",  # WBTC (wormhole)
    "USD1ttGY1N17NEEHLmELoaybftRBUSErhqYiQzvEmuB",   # USD1
    "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij",   # cbBTC
}
FOLLOW_S = 72 * 3600
HEAVY = 300          # trades in the follow window -> bot-like
DUST_USD = 10        # a "next buy" below this is not counted as a move


def iso(ts): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))
def unix(s): return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))


def get(path):
    err = None
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(B + path, headers=H), timeout=40) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(4 * (i + 1)); continue
            body = e.read()[:300].decode(errors="replace")
            return {"_error": e.code, "_body": body}
        except Exception as e:
            err = str(e); time.sleep(2)
    return {"_error": err or "retries"}


def pool_trades(token, t0, t1, min_usd):
    """All pools of the token, 1h slices, full cursor paging (per_page=300)."""
    import urllib.parse
    rows, seen, pages = [], set(), 0
    for s in range(t0, t1, 3600):
        e = min(s + 3600, t1); cursor = None
        while True:
            q = (f"/onchain/networks/solana/tokens/{token}/trades/range?from={s}&to={e}"
                 f"&trade_volume_in_usd_greater_than={min_usd}&per_page=300")
            if cursor: q += "&cursor=" + urllib.parse.quote(cursor)
            d = get(q); pages += 1
            if "_error" in d:
                print("range error", d); break
            for b in (x["attributes"] for x in d.get("data", [])):
                k = (b["tx_hash"], b["tx_from_address"], b["kind"])
                if k not in seen:
                    seen.add(k); rows.append(b)
            cursor = (d.get("meta") or {}).get("next_cursor")
            if not cursor or not d.get("data"): break
    return rows, pages


def main():
    pool, mint, f, t, out = sys.argv[1:6]
    min_usd = float(sys.argv[6]) if len(sys.argv) > 6 else 50
    t0, t1 = unix(f), unix(t)
    rows, capped = pool_trades(mint, t0, t1, min_usd)
    sells = [r for r in rows if r["kind"] == "sell" and r["from_token_address"] == mint]
    last_sell, sold_usd = {}, collections.Counter()
    for r in sells:
        w = r["tx_from_address"]
        last_sell[w] = max(last_sell.get(w, ""), r["block_timestamp"])
        sold_usd[w] += float(r["volume_in_usd"] or 0)
    print(f"window trades >= ${min_usd:.0f}: {len(rows)} (range pages fetched: {capped}); "
          f"sells {len(sells)}; sellers {len(last_sell)}; sold ${sum(sold_usd.values()):,.0f}")

    def follow(w):
        s = unix(last_sell[w]); e = min(s + FOLLOW_S, int(time.time()) - 120)
        d = get(f"/onchain/networks/solana/wallets/{w}/trades?from={s}&to={e}&per_page=300")
        if "_error" in d:
            return w, {"error": d["_error"], "body": d.get("_body")}
        tr = sorted((x["attributes"] for x in d.get("data", [])), key=lambda r: r["block_timestamp"])
        after = [r for r in tr if r["block_timestamp"] > last_sell[w]]
        buys = [r for r in after if r["kind"] == "buy" and r["to_token_address"] not in BASE_ASSETS
                and r["to_token_address"] != mint]
        nxt = next((r for r in buys if float(r["volume_in_usd"] or 0) >= DUST_USD), None)
        rebought = any(r["to_token_address"] == mint for r in after if r["kind"] == "buy")
        return w, {"trades_window": len(tr), "heavy": len(tr) >= HEAVY,
                   "dust_only": bool(buys) and nxt is None, "rebought_same": rebought, "follow_hours": round((e - s) / 3600, 1),
                   "buy_mints": sorted({r["to_token_address"] for r in buys if float(r["volume_in_usd"] or 0) >= DUST_USD}),
                   "sold_usd": round(sold_usd[w], 2),
                   "next": nxt and {"mint": nxt["to_token_address"], "at": nxt["block_timestamp"],
                                    "usd": round(float(nxt["volume_in_usd"] or 0), 2),
                                    "hours_after": round((unix(nxt["block_timestamp"]) - s) / 3600, 2)}}

    import random
    rnd = random.Random(f"{mint}:{f}:{t}")
    all_sellers = sorted(last_sell)
    sample = rnd.sample(all_sellers, min(300, len(all_sellers)))
    last_sell = {w: last_sell[w] for w in sample}
    print(f"sampled {len(last_sell)} of {len(all_sellers)} sellers")
    res = {}
    t_start = time.time()
    with cf.ThreadPoolExecutor(6) as ex:
        for w, r in ex.map(follow, list(last_sell)):
            res[w] = r
    print(f"followed {len(res)} sellers in {time.time() - t_start:.0f}s")
    errs = [r for r in res.values() if "error" in r]
    if errs: print("errors:", len(errs), errs[:2])
    ok = {w: r for w, r in res.items() if "error" not in r}
    heavy = [w for w, r in ok.items() if r["heavy"]]
    human = {w: r for w, r in ok.items() if not r["heavy"]}
    moved = {w: r for w, r in human.items() if r["next"]}
    dest = collections.Counter(r["next"]["mint"] for r in moved.values())
    dest_usd = collections.Counter()
    for r in moved.values(): dest_usd[r["next"]["mint"]] += sold_usd_for(r)
    # names
    names = {}
    top = [m for m, _ in dest.most_common(25)]
    if top:
        d = get(f"/onchain/networks/solana/tokens/multi/{','.join(top)}")
        for x in d.get("data", []):
            a = x["attributes"]; names[a["address"]] = a.get("symbol") or a.get("name")
    n = len(human)
    print(f"\nsellers {len(ok)} | bot-like (>= {HEAVY} trades/72h): {len(heavy)} | others: {n}")
    print(f"of others: moved to a new coin (>= ${DUST_USD}) within 72h: {len(moved)} ({len(moved)/max(n,1):.0%}); "
          f"dust-only: {sum(r['dust_only'] for r in human.values())}; rebought same coin: {sum(r['rebought_same'] for r in human.values())}; "
          f"no new coin: {n - len(moved)}")
    hrs = sorted(r["next"]["hours_after"] for r in moved.values())
    if hrs: print(f"hours to next buy: p25 {hrs[len(hrs)//4]}  median {hrs[len(hrs)//2]}  p75 {hrs[3*len(hrs)//4]}")
    print(f"distinct destinations: {len(dest)}")
    anyb = collections.Counter(m for r in human.values() for m in r["buy_mints"])
    print("ANY buy within the follow window (share of non-bot sellers):")
    for m, c in anyb.most_common(8):
        print(f"  {c:4d}  {c/max(n,1):5.1%}  {m}")
    for m, c in dest.most_common(12):
        print(f"  {c:4d}  {c/max(len(moved),1):5.1%} of movers  ${dest_usd[m]:>10,.0f} sold-side  {names.get(m, '?'):>12}  {m}")
    json.dump({"pool": pool, "mint": mint, "window": [f, t], "results": res, "names": names},
              open(os.path.join(out, "migration_v3.json"), "w"), indent=1)


def sold_usd_for(r): return r.get("sold_usd", 0)


if __name__ == "__main__":
    main()
