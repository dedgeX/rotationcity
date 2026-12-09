#!/usr/bin/env bash
# Spike: keep collecting 3,000-wallet days while the product is built.
#  - every 3 hours: remember the memecoins that are live now (candidates.py)
#  - once: backfill the days listed in BACKFILL
#  - every day: collect UTC day D once its sells have had 24h to be followed (after D+2 01:00 UTC)
# Stops on 2026-12-30 (the key's free period ends Dec 31) or when the key has < 40k calls left.
# Reads CG_PRO_API_KEY from ~/.longtail.env; never prints it.
set -u
cd "$(dirname "$0")/.."
set -a; . "$HOME/.longtail.env"; set +a
export BUBBLE_SLICES=12
OUT=data/bubbles/d3k; ROLL=data/bubbles/candidates_rolling.json; LOG=data/bubbles/collect.log
BACKFILL="2026-12-01 2026-11-30 2026-11-29 2026-11-28 2026-11-27 2026-11-26 2026-11-25"
log() { echo "$(date -u '+%F %H:%M') $*" >> "$LOG"; }

left() {  # remaining monthly calls on the key
  python3 -I -c '
import json, os, urllib.request, socket
g = socket.getaddrinfo; socket.getaddrinfo = lambda h, p, f=0, *a, **k: g(h, p, socket.AF_INET, *a, **k)
r = urllib.request.Request("https://pro-api.coingecko.com/api/v3/key", headers={"x-cg-pro-api-key": os.environ["CG_PRO_API_KEY"]})
print(json.load(urllib.request.urlopen(r, timeout=30))["current_remaining_monthly_calls"])' 2>/dev/null || echo 0
}

day_run() {  # collect one UTC day with the rolling + seed candidates, then refresh the sniper tags
  local d=$1
  [ -f "$OUT/day_$d.json" ] && return 0
  local n; n=$(left); if [ "$n" -lt 40000 ]; then log "stop: only $n calls left"; exit 0; fi
  python3 -I -c "import json; a=json.load(open('$ROLL')) if __import__('os').path.exists('$ROLL') else {}; b=json.load(open('data/bubbles/extra.json')); json.dump(sorted(set(a)|set(b)), open('data/bubbles/cands_merged.json','w'))"
  log "start $d ($n calls left)"
  if python3 -u -I spike/bubble_day.py "$OUT" 80 3000 "$d" data/bubbles/cands_merged.json > "$OUT/log_$d.txt" 2>&1; then
    python3 -I spike/retag.py "$OUT" 10 >> "$LOG" 2>&1; log "done $d"
  else log "FAILED $d (see $OUT/log_$d.txt)"; fi
}

log "loop started (pid $$)"
last_cand=0
while :; do
  [ "$(date -u +%F)" \> "2026-12-29" ] && { log "free key period over, stopping"; exit 0; }
  now=$(date -u +%s)
  if [ $((now - last_cand)) -ge 10800 ]; then python3 -I spike/candidates.py "$ROLL" >> "$LOG" 2>&1; last_cand=$now; fi
  for d in $BACKFILL; do day_run "$d"; done
  # newest complete day: D where now >= D+2 days 01:00 UTC
  d=$(date -u -d "@$((now - 2 * 86400 - 3600))" +%F)
  for back in 2 1 0; do day_run "$(date -u -d "$d -$back day" +%F)"; done
  sleep 900
done
