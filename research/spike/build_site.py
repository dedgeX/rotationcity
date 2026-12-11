"""Spike (throwaway): assemble the bubble prototype + data into one folder for publishing.

usage: python3 -I build_site.py <data_dir> <out_dir> [max_days]
  data_dir holds bubbles.json (live) and day_YYYY-MM-DD.json files, optional outcomes.json and img/.
Only aggregate numbers go out: the day files never contain wallet addresses.
"""
import datetime as dt, json, os, shutil, sys, time

KEEP = ("sym", "name", "img", "fdv", "in_w", "in_usd", "out_w", "src", "rush", "created", "liq", "pool",
        "in_wc", "in_usd_c", "out_wc", "launch_w", "fleet")


def slim(d):
    # drop coins nobody will see (1-2 wallets and not a source) and edges that point at them
    nodes = {m: {k: n[k] for k in KEEP if k in n} for m, n in d["nodes"].items() if n["in_w"] >= 2 or n.get("src")}
    edges = [e for e in d["edges"] if e["s"] in nodes and e["d"] in nodes]
    return {**{k: v for k, v in d.items() if k not in ("nodes", "edges")}, "nodes": nodes, "edges": edges}


def main():
    src, out = sys.argv[1], sys.argv[2]; cap = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    here = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(os.path.join(out, "days"), exist_ok=True)
    shutil.copy(os.path.join(here, "bubbles", "index.html"), os.path.join(out, "index.html"))
    metas = []
    files = sorted(f for f in os.listdir(src) if f.startswith("day_") and f.endswith(".json"))
    for f in files[-cap:] if cap else files:
        day = f[4:14]
        json.dump(slim(json.load(open(os.path.join(src, f)))), open(os.path.join(out, "days", f), "w"), separators=(",", ":"))
        metas.append({"id": day, "label": time.strftime("%b %-d", time.strptime(day, "%Y-%m-%d")), "file": "days/" + f})
    if os.path.exists(os.path.join(src, "bubbles.json")):
        live = json.load(open(os.path.join(src, "bubbles.json")))
        json.dump(slim(live), open(os.path.join(out, "days", "live.json"), "w"), separators=(",", ":"))
        # The live view is labelled as the next day still to be collected (newest full day + 1):
        # most of its sells fall on that day, and it can never repeat a date already on the strip.
        # That day is collected as a full day after 01:00 UTC two days later.
        nxt = (dt.date.fromisoformat(metas[-1]["id"]) + dt.timedelta(days=1) if metas
               else dt.datetime.fromtimestamp(live["window"][1] - 12 * 3600, dt.timezone.utc).date())
        fmt = lambda d: f"{d:%b} {d.day}"
        label, ready = fmt(nxt), fmt(nxt + dt.timedelta(days=2))
        metas.append({"id": "live", "label": label, "pending": True, "ready": ready, "file": "days/live.json"})
    json.dump(metas, open(os.path.join(out, "days.json"), "w"), indent=1)
    for extra in ("outcomes.json",):
        if os.path.exists(os.path.join(src, extra)):
            o = json.load(open(os.path.join(src, extra)))
            json.dump({"returns": o["returns"]}, open(os.path.join(out, extra), "w"), separators=(",", ":"))
    # pictures: only coins that made it into the slim files, re-chunked at 120 per file (data: URI review limit)
    shown = set()
    for m in metas: shown |= set(json.load(open(os.path.join(out, m["file"])))["nodes"])
    if os.path.isdir(os.path.join(src, "img")):
        pics = {}
        for f in json.load(open(os.path.join(src, "img", "img_index.json"))):
            pics.update({k: v for k, v in json.load(open(os.path.join(src, "img", f))).items() if k in shown})
        os.makedirs(os.path.join(out, "img"), exist_ok=True)
        keys, index = sorted(pics), {}
        for i in range(0, len(keys), 120):
            name = f"img_{i // 120}.json"
            json.dump({k: pics[k] for k in keys[i:i + 120]}, open(os.path.join(out, "img", name), "w"), separators=(",", ":"))
            index[name] = len(keys[i:i + 120])
        json.dump(index, open(os.path.join(out, "img", "img_index.json"), "w"))
    else:  # no bundled pictures: the page loads them from CoinGecko; an empty index saves it a 404
        os.makedirs(os.path.join(out, "img"), exist_ok=True)
        json.dump({}, open(os.path.join(out, "img", "img_index.json"), "w"))
    size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(out) for f in fs)
    print(f"built {out}: {len(metas)} days, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
