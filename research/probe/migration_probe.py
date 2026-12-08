"""Throwaway probe: where did a token's recent sellers go next?

usage: python3 -I migration_probe.py <token_trades.json> <token_mint> <out_dir>
Reads CG_PRO_API_KEY from the environment. Never prints the key.
"""
import collections
import concurrent.futures as cf
import json
import os
import sys
import time
import urllib.request
import urllib.error

B = "https://pro-api.coingecko.com/api/v3"
KEY = os.environ["CG_PRO_API_KEY"]
NOT_A_DESTINATION = {
    "So11111111111111111111111111111111111111112",  # wSOL
    "So11111111111111111111111111111111111111111",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
}


def get(path):
    req = urllib.request.Request(B + path, headers={
        "x-cg-pro-api-key": KEY, "accept": "application/json",
        "user-agent": "longtail-probe/0.1"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            return {"_error": e.code}
        except Exception as e:  # network blip
            time.sleep(2)
            err = str(e)
    return {"_error": err if 'err' in dir() else "retries"}


def main():
    trades_path, mint, out_dir = sys.argv[1:4]
    trades = [t["attributes"] for t in json.load(open(trades_path))["data"]]
    last_sell = {}
    for t in trades:
        if t["kind"] == "sell" and t["from_token_address"] == mint:
            w = t["tx_from_address"]
            last_sell[w] = max(last_sell.get(w, ""), t["block_timestamp"])
    print(f"sellers: {len(last_sell)}")

    def next_buy(wallet):
        d = get(f"/onchain/networks/solana/wallets/{wallet}/trades?per_page=300")
        if "_error" in d:
            return wallet, {"error": d["_error"]}
        rows = [x["attributes"] for x in d.get("data", [])]
        after = sorted((r for r in rows if r["block_timestamp"] > last_sell[wallet]),
                       key=lambda r: r["block_timestamp"])
        nxt = next((r for r in after if r["kind"] == "buy"
                    and r["to_token_address"] not in NOT_A_DESTINATION
                    and r["to_token_address"] != mint), None)
        mints_7d = {r["to_token_address"] for r in rows} | {r["from_token_address"] for r in rows}
        return wallet, {
            "trades_7d": len(rows), "page_full": len(rows) >= 300,
            "distinct_tokens_7d": len(mints_7d),
            "next": nxt and {"mint": nxt["to_token_address"], "at": nxt["block_timestamp"],
                             "usd": float(nxt["volume_in_usd"] or 0), "dex": nxt.get("pool_dex")},
        }

    results = {}
    t0 = time.time()
    with cf.ThreadPoolExecutor(6) as ex:
        for w, r in ex.map(next_buy, list(last_sell)):
            results[w] = r
    print(f"fetched {len(results)} wallets in {time.time() - t0:.0f}s")
    json.dump({"mint": mint, "last_sell": last_sell, "results": results},
              open(os.path.join(out_dir, "migration.json"), "w"), indent=1)

    errors = sum(1 for r in results.values() if "error" in r)
    ok = {w: r for w, r in results.items() if "error" not in r}
    heavy = {w for w, r in ok.items() if r["page_full"]}
    for label, pool in (("all", ok), ("excluding 300+ trades/7d", {w: r for w, r in ok.items() if w not in heavy})):
        dest = collections.Counter(r["next"]["mint"] for r in pool.values() if r["next"])
        none = sum(1 for r in pool.values() if not r["next"])
        n = len(pool)
        print(f"\n== {label}: {n} wallets, {none} bought nothing new ({none / max(n, 1):.0%}) ==")
        for m, c in dest.most_common(8):
            print(f"  {c:4d}  {c / n:5.1%}  {m}")
    print(f"\nerrors: {errors}; wallets with 300+ trades in 7d (bot-like): {len(heavy)}")


if __name__ == "__main__":
    main()
