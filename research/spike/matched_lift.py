"""Spike: activity-matched lift of a report crowd against a day's control crowd.

usage: python3 -I matched_lift.py <control_DAY.json> <report_v3.json>
Exclusions: control wallets in the crowd or whose source is the report coin; for destination X,
control wallets whose source is X. Control wallets are reweighted so their distribution of
"distinct coins bought in 72h" matches the crowd's.
"""
import collections, json, statistics as st, sys

c = json.load(open(sys.argv[1])); rep = json.load(open(sys.argv[2]))
src_mint = rep["mint"]; names = c["names"]
crowd = {w: r for w, r in rep["results"].items() if "error" not in r and not r["heavy"]}
ctrl = [r for w, r in c["control"].items()
        if "error" not in r and not r["heavy"] and w not in crowd and r["source"] != src_mint]
for r in ctrl: r["mints"] = {x["mint"] for x in r["buys"] if x["h"] <= 72}


def bucket(n): return 0 if n == 0 else 1 if n <= 2 else 2 if n <= 5 else 3 if n <= 10 else 4


cb = collections.Counter(bucket(len(r["buy_mints"])) for r in crowd.values())
kb = collections.Counter(bucket(len(r["mints"])) for r in ctrl)
wt = {k: (cb[k] / len(crowd)) / (kb[k] / len(ctrl)) if kb[k] else 0 for k in range(5)}
unmatched = sum(cb[k] for k in cb if not kb[k])
a = [len(r["buy_mints"]) for r in crowd.values()]; b = [len(r["mints"]) for r in ctrl]
print(f"crowd {len(crowd)} (median coins bought {st.median(a)}) | control {len(ctrl)} "
      f"(median {st.median(b)}) | crowd wallets in buckets with no control match: {unmatched}")

counts = collections.Counter(m for r in crowd.values() for m in r["buy_mints"])
rows = []
for m, n in counts.items():
    if n < 10: continue
    el = [r for r in ctrl if r["source"] != m]
    den = sum(wt[bucket(len(r["mints"]))] for r in el)
    num = sum(wt[bucket(len(r["mints"]))] for r in el if m in r["mints"])
    base = num / den if den else 0
    share = n / len(crowd)
    raw_el = len(el); raw_b = sum(1 for r in el if m in r["mints"])
    rows.append((share / base if base else float("inf"), m, n, share, base, raw_b / raw_el if raw_el else 0))
rows.sort(reverse=True)
print("destinations with >= 10 buyers, by activity-matched lift (raw baseline in brackets):")
for lift, m, n, share, base, raw in rows[:12]:
    ok = "HEADLINE-OK" if n >= 20 and share >= .10 and lift >= 2 else ""
    print(f"  {n:4d}  share {share:6.1%}  matched base {base:6.1%} [{raw:5.1%}]  lift {lift:5.1f}x  {ok:11} {m}")
print("headline-eligible:", sum(1 for l, m, n, s, b, r in rows if n >= 20 and s >= .10 and l >= 2))
