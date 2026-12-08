"""Spike (throwaway): market-wide "bubble of bubbles" data for one window.

Sample ~1,000 sellers across today's top memecoins, follow each up to 24h, and
write aggregate flows (no wallet addresses) for the bubble-navigation prototype.

usage: python3 -I bubble_day.py <out_dir> [n_tokens=50] [n_sample=1000]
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
FOLLOW_S, HEAVY, DUST, MIN_SELL = 24 * 3600, 300, 10, 50
PILE_MIN, PILE_FRAC = 8, 0.5
calls = 0


def unix(s): return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))


def get(path):
    global calls
    err = None
    for i in range(5):
        calls += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(B + path, headers=H), timeout=40) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(4 * (i + 1)); continue
            return {"_error": e.code}
        except Exception as e:
            err = str(e); time.sleep(2)
    return {"_error": err or "retries"}


def rush(times, span=3600):
    """Largest number of timestamps inside any `span`-second window, and its start."""
    times = sorted(times); best, start, j = 0, None, 0
    for i, t in enumerate(times):
        while t - times[j] > span: j += 1
        if i - j + 1 > best: best, start = i - j + 1, times[j]
    return best, start


def main():
    out = sys.argv[1]; n_tok = int(sys.argv[2]) if len(sys.argv) > 2 else 50
    n_samp = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
    os.makedirs(out, exist_ok=True)
    now = int(time.time()); w0, w1 = now - 30 * 3600, now - 6 * 3600  # sells here, >= 6h to follow

    # 1. top memecoin tokens by 24h unique sellers (sum over pools). Ranking by volume
    #    picks up wash farms (Dec 8: dozens of new pools, ~2,000 buyers, ~20 sellers, $15M+).
    sel, meta = collections.defaultdict(int), {}
    srcs = [f"/onchain/networks/solana/pools?sort={k}&page={p}"
            for k in ("h24_volume_usd_desc", "h24_tx_count_desc") for p in range(1, 11)]
    srcs += [f"/onchain/networks/solana/trending_pools?duration={d}&page={p}" for d in ("24h", "6h") for p in range(1, 6)]
    seen = set()
    for src in srcs:
        for p in get(src).get("data", []):
            a = p["attributes"]
            if a["address"] in seen: continue
            seen.add(a["address"])
            base = p["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
            dex = p["relationships"]["dex"]["data"]["id"]
            if base in BASE or not (dex in MEME_DEXES or base.endswith(("pump", "bonk"))): continue
            tx = a["transactions"]["h24"]; buyers, sellers = tx.get("buyers") or 0, tx.get("sellers") or 0
            v = float((a.get("volume_usd") or {}).get("h24") or 0)
            if sellers < 100 or sellers < 0.25 * buyers or v / (buyers + sellers) < 20: continue  # farm / spam
            sel[base] += sellers
            meta.setdefault(base, a["name"].split(" / ")[0])
    top = sorted(sel.items(), key=lambda kv: -kv[1])[:n_tok]
    print(f"top {len(top)} memecoins by 24h sellers: " + ", ".join(meta[m] for m, _ in top[:20]) + f"; calls {calls}")

    # 2. sellers: six 1h slices spread over the window, <= 2 pages each
    slices = [w0 + k * 4 * 3600 for k in range(6)]
    def sellers_of(mint):
        last = {}
        for s in slices:
            cur = None
            for _ in range(2):
                q = (f"/onchain/networks/solana/tokens/{mint}/trades/range?from={s}&to={s + 3600}"
                     f"&trade_volume_in_usd_greater_than={MIN_SELL}&per_page=300")
                if cur: q += "&cursor=" + urllib.parse.quote(cur)
                d = get(q)
                if "_error" in d: break
                for t in (x["attributes"] for x in d.get("data", [])):
                    if t["from_token_address"] == mint:  # a sell of mint, whichever side of the pool it is
                        w = t["tx_from_address"]; last[w] = max(last.get(w, ""), t["block_timestamp"])
                cur = (d.get("meta") or {}).get("next_cursor")
                if not cur or not d.get("data"): break
        return mint, last
    pool, per_src = {}, {}
    with cf.ThreadPoolExecutor(5) as ex:
        for mint, last in ex.map(sellers_of, [m for m, _ in top]):
            per_src[mint] = len(last)
            for w, ts in last.items():
                if w not in pool or ts > pool[w][1]: pool[w] = (mint, ts)
    sample = random.Random(f"bubbles:{w0 // 3600}").sample(sorted(pool), min(n_samp, len(pool)))
    print(f"seller pool {len(pool)} -> sampled {len(sample)}; calls so far {calls}")

    # 3. follow each sampled seller up to 24h after their last sell
    def follow(w):
        src, ts = pool[w]; s = unix(ts); e = min(s + FOLLOW_S, int(time.time()) - 120)
        d = get(f"/onchain/networks/solana/wallets/{w}/trades?from={s}&to={e}&per_page=300")
        if "_error" in d: return {"error": d["_error"]}
        tr = [x["attributes"] for x in d.get("data", [])]
        first = {}
        for r in tr:
            m, usd = r["to_token_address"], float(r["volume_in_usd"] or 0)
            if r["block_timestamp"] <= ts or m in BASE or m == src or usd < DUST: continue
            t = unix(r["block_timestamp"])
            f = first.setdefault(m, [t, 0.0]); f[0] = min(f[0], t); f[1] += usd
        return {"source": src, "heavy": len(tr) >= HEAVY, "follow_h": (e - s) / 3600, "first": first}
    with cf.ThreadPoolExecutor(5) as ex:
        res = list(ex.map(follow, sample))
    ok = [r for r in res if "error" not in r]
    humans = [r for r in ok if not r["heavy"]]
    buyers = [r for r in humans if r["first"]]
    print(f"followed {len(ok)} (errors {len(res) - len(ok)}), bot-like {len(ok) - len(humans)}, "
          f"bought something {len(buyers)}; calls so far {calls}")

    # 4. aggregate: nodes and edges (wallet counts, USD, first-buy times)
    in_w, in_usd, in_t = collections.Counter(), collections.defaultdict(float), collections.defaultdict(list)
    edge = collections.defaultdict(lambda: {"w": 0, "usd": 0.0, "t": []})
    out_w = collections.Counter(r["source"] for r in humans)
    for r in buyers:
        for m, (t, usd) in r["first"].items():
            in_w[m] += 1; in_usd[m] += usd; in_t[m].append(t)
            e = edge[(r["source"], m)]; e["w"] += 1; e["usd"] += usd; e["t"].append(t)
    keep = {m for m, c in in_w.items() if c >= 3} | {m for m, _ in top}
    edges = []
    for (s, d), e in edge.items():
        if d not in keep or e["w"] < 2: continue
        n, start = rush(e["t"])
        row = {"s": s, "d": d, "w": e["w"], "usd": round(e["usd"])}
        if n >= PILE_MIN and n >= PILE_FRAC * e["w"]: row["pile"] = {"w": n, "t": start}
        edges.append(row)

    # 5. names / images for every kept coin (tokens/multi, 30 per call)
    info, ids = {}, sorted(keep)
    for i in range(0, len(ids), 30):
        d = get("/onchain/networks/solana/tokens/multi/" + ",".join(ids[i:i + 30]))
        for t in d.get("data", []):
            a = t["attributes"]; img = a.get("image_url") or ""
            info[a["address"]] = {"sym": a.get("symbol") or "", "name": a.get("name") or "",
                                  "img": img if img.startswith("https://") else "",
                                  "fdv": float(a.get("fdv_usd") or 0),
                                  "vol24": float((a.get("volume_usd") or {}).get("h24") or 0)}
    nodes = {}
    for m in keep:
        n, start = rush(in_t[m]) if in_t[m] else (0, None)
        nodes[m] = {**info.get(m, {"sym": meta.get(m, m[:6]), "name": "", "img": "", "fdv": 0, "vol24": 0}),
                    "in_w": in_w[m], "in_usd": round(in_usd[m]), "out_w": out_w[m],
                    "src": m in dict(top), "rush": {"w": n, "t": start} if n >= PILE_MIN else None}
    data = {"generated": now, "window": [w0, w1], "follow_h": 24, "tokens": len(top),
            "pool": len(pool), "sampled": len(sample), "followed": len(ok),
            "bots": len(ok) - len(humans), "humans": len(humans), "buyers": len(buyers),
            "distinct_dests": len(in_w), "calls": calls, "nodes": nodes, "edges": edges}
    json.dump(data, open(os.path.join(out, "bubbles.json"), "w"))
    print(f"wrote {len(nodes)} nodes, {len(edges)} edges; total calls {calls}")
    for m, c in in_w.most_common(15):
        nm = nodes.get(m, {}).get("sym", m[:6]); rz = nodes.get(m, {}).get("rush")
        print(f"  {c:4d} wallets ({c / len(buyers):5.1%})  ${in_usd[m]:>10,.0f}  {nm[:14]:14} "
              f"{'⚡' + str(rz['w']) if rz else ''}")
    print("pile-in edges:", [(nodes[e['s']]['sym'], nodes[e['d']]['sym'], e['w'], e['pile']['w'])
                             for e in edges if 'pile' in e])


if __name__ == "__main__":
    main()
