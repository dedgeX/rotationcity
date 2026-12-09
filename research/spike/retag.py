"""Spike (throwaway): recompute the "launch sniper" split offline from raw_*.json (no API calls).

A launch-sniper coin: 8+ sampled wallets made their first buy within WINDOW minutes of the coin's
first pool. Those wallets are the snipers; the *_c fields hold the flows without them.

usage: python3 -I retag.py <data_dir> [window_minutes=10]   (rewrites day files in place)
"""
import calendar, collections, json, os, sys, time

MIN_PACK = 8


def ts(s): return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))


def main():
    src = sys.argv[1]; win = float(sys.argv[2]) if len(sys.argv) > 2 else 10
    for f in sorted(os.listdir(src)):
        if not (f.startswith("day_") or f == "bubbles.json"): continue
        day = "live" if f == "bubbles.json" else f[4:14]
        rp = os.path.join(src, f"raw_{day}.json")
        if not os.path.exists(rp): print(f, "no raw file, skipped"); continue
        d = json.load(open(os.path.join(src, f))); raw = json.load(open(rp))
        buyers = [r for r in raw if not r["heavy"] and r["first"]]
        humans = [r for r in raw if not r["heavy"]]
        cr = {m: ts(n["created"]) for m, n in d["nodes"].items() if n.get("created")}
        launch = collections.defaultdict(list)
        for i, r in enumerate(buyers):
            for m, (t, _) in r["first"].items():
                if m in cr and -120 <= t - cr[m] <= win * 60: launch[m].append(i)
        coins = {m for m, v in launch.items() if len(v) >= MIN_PACK}
        snip = {i for m in coins for i in launch[m]}
        in_wc, in_usd_c, ewc = collections.Counter(), collections.defaultdict(float), collections.Counter()
        for i, r in enumerate(buyers):
            if i in snip: continue
            for m, (t, usd) in r["first"].items():
                in_wc[m] += 1; in_usd_c[m] += usd; ewc[(r["source"], m)] += 1
        out_wc = collections.Counter(r["source"] for i, r in enumerate(buyers) if i not in snip)
        for m, n in d["nodes"].items():
            n["in_wc"], n["in_usd_c"], n["out_wc"] = in_wc[m], round(in_usd_c[m]), out_wc[m]
            n["launch_w"], n["fleet"] = len(launch.get(m, [])), m in coins
        for e in d["edges"]: e["wc"] = ewc[(e["s"], e["d"])]
        d.update({"fleet_wallets": len(snip), "buyers_c": len(buyers) - len(snip), "fleet_coins": len(coins),
                  "sniper_window_min": win})
        json.dump(d, open(os.path.join(src, f), "w"))
        print(f"{f}: sniper coins {len(coins)}, sniper wallets {len(snip)} of {len(buyers)} ({len(snip) / len(buyers):.0%})")


if __name__ == "__main__":
    main()
