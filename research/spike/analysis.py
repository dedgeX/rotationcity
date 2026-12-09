"""Spike (throwaway): the numbers behind the lab notes, from the 3k day files (+ outcomes.json).

usage: python3 -I analysis.py <data_dir> <out.json>
"""
import calendar, collections, json, os, statistics as st, sys, time


def ts(s): return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))


def med(v):
    v = [x for x in v if x is not None]
    return {"n": len(v), "median": st.median(v) if v else None, "up": sum(1 for x in v if x > 0),
            "mean": st.mean(v) if v else None} if v else {"n": 0}


def main():
    src, out = sys.argv[1], sys.argv[2]
    files = sorted(f for f in os.listdir(src) if f.startswith("day_") and f.endswith(".json"))
    days = [json.load(open(os.path.join(src, f))) for f in files]
    if os.path.exists(os.path.join(src, "bubbles.json")): days.append(json.load(open(os.path.join(src, "bubbles.json"))))
    outc = json.load(open(os.path.join(src, "outcomes.json")))["returns"] if os.path.exists(os.path.join(src, "outcomes.json")) else {}
    R = {"days": [], "age": {}, "age_org": {}, "steady": [], "overlap": [], "outcomes": {}}
    ages = collections.Counter(); ages_o = collections.Counter()
    top20 = []
    pools = collections.defaultdict(list)  # bucket -> next-day returns
    for d in days:
        N = d["nodes"]; end = d["window"][1] + 86400
        tagged = "buyers_c" in d
        row = {k: d.get(k) for k in ("day", "tokens", "pool", "followed", "bots", "humans", "buyers", "distinct_dests",
                                      "fleet_wallets", "buyers_c", "fleet_coins", "calls")}
        tot = sum(n["in_w"] for n in N.values())
        row["fleet_buy_share"] = (sum(n["in_w"] - n.get("in_wc", n["in_w"]) for n in N.values()) / tot) if tagged else None
        fam = collections.defaultdict(list)
        for m, n in N.items():
            if n["in_w"] >= 2: fam[(n.get("sym") or "").lower()].append(n)
        fams = {k: v for k, v in fam.items() if k and len(v) >= 2}
        main_ = {id(max(v, key=lambda n: (n.get("liq") or 0, n["in_w"]))) for v in fams.values()}
        row["families"] = len(fams)
        row["copy_buy_share"] = sum(n["in_w"] for v in fams.values() for n in v if id(n) not in main_) / tot
        R["days"].append(row)
        for m, n in N.items():
            if not n.get("created"): continue
            a = (end - ts(n["created"])) / 3600
            k = "<24h" if a < 24 else "1-3d" if a < 72 else "3-7d" if a < 168 else "7-30d" if a < 720 else ">30d"
            ages[k] += n["in_w"]; ages_o[k] += n.get("in_wc", n["in_w"])
        rank = sorted(N, key=lambda m: -N[m]["in_w"])
        top20.append((d["day"], set(rank[:20])))
        rank_o = sorted(N, key=lambda m: -N[m].get("in_wc", N[m]["in_w"]))
        # outcomes: next-day move after the map would be published
        o = outc.get(d["day"], {})
        if o:
            for i, m in enumerate(rank):
                r = o.get(m, {}).get("next")
                if r is None: continue
                pools["top10" if i < 10 else "top11-50" if i < 50 else "rest"].append(r)
                n = N[m]
                if n.get("fleet"): pools["fleet coins"].append(r)
                a = (end - ts(n["created"])) / 3600 if n.get("created") else None
                if a is not None and a < 24: pools["launched <24h"].append(r)
                if a is not None and a > 720: pools["older than 30d"].append(r)
                if n.get("src"): pools["coins being sold"].append(r)
            for m in rank_o[:10]:
                r = o.get(m, {}).get("next")
                if r is not None: pools["organic top10"].append(r)
    R["age"] = {k: ages[k] / sum(ages.values()) for k in ("<24h", "1-3d", "3-7d", "7-30d", ">30d")}
    R["age_org"] = {k: ages_o[k] / sum(ages_o.values()) for k in ("<24h", "1-3d", "3-7d", "7-30d", ">30d")}
    cnt = collections.Counter(m for _, s in top20 for m in s)
    names = {}
    for d in days:
        for m, n in d["nodes"].items(): names.setdefault(m, n.get("sym") or m[:6])
    R["steady"] = [{"mint": m, "sym": names[m], "days": c} for m, c in cnt.most_common(15) if c >= 2]
    for (a, sa), (b, sb) in zip(top20, top20[1:]):
        R["overlap"].append({"from": a, "to": b, "shared_top20": len(sa & sb)})
    R["outcomes"] = {k: med(v) for k, v in pools.items()}
    json.dump(R, open(out, "w"), indent=1)
    print(json.dumps(R, indent=1)[:6000])


if __name__ == "__main__":
    main()
