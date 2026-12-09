#!/usr/bin/env bash
# The continuous fetch: keeps the map up to date on its own. Runs in the worker container.
# Every cycle (15 min):
#  - every 3 hours: remember the memecoins that are live now (candidates.py)
#  - collect each UTC day D once its sells have had 24 h to be followed (after D+2 01:00 UTC),
#    then refresh the launch-sniper tags
#  - every LIVE_EVERY seconds: refresh the "last 24 hours" view
#  - once a day: next-day prices for the days still waiting for them (older days are final)
#  - when anything changed: rebuild the site and swap it in at once (WWW/current is a symlink)
# Collection stops when the key has fewer than MIN_CALLS left or after COLLECT_UNTIL; the site stays up.
# Reads CG_PRO_API_KEY from the environment; never prints it.
set -u
CODE=${CODE:-/app/research/spike}; DATA=${DATA:-/data}; WWW=${WWW:-/www}
OUT=$DATA/days; ROLL=$DATA/candidates_rolling.json; SEED=$DATA/extra.json; LOG=$DATA/pipeline.log
LIVE_EVERY=${LIVE_EVERY:-43200}; MIN_CALLS=${MIN_CALLS:-40000}; MIN_CALLS_LIVE=${MIN_CALLS_LIVE:-60000}
COLLECT_UNTIL=${COLLECT_UNTIL:-2026-12-30}; SITE_DAYS=${SITE_DAYS:-21}
export BUBBLE_SLICES=${BUBBLE_SLICES:-12}
mkdir -p "$OUT" "$WWW"
log() { echo "$(date -u '+%F %H:%M') $*" | tee -a "$LOG"; }
stamp() { cat "$DATA/.$1" 2>/dev/null || echo 0; }
mark() { date -u +%s > "$DATA/.$1"; }
left() {  # remaining monthly calls on the key
  python3 -I -c '
import json, os, urllib.request, socket
g = socket.getaddrinfo; socket.getaddrinfo = lambda h, p, f=0, *a, **k: g(h, p, socket.AF_INET, *a, **k)
r = urllib.request.Request("https://pro-api.coingecko.com/api/v3/key", headers={"x-cg-pro-api-key": os.environ["CG_PRO_API_KEY"]})
print(json.load(urllib.request.urlopen(r, timeout=30))["current_remaining_monthly_calls"])' 2>/dev/null || echo 0
}
collecting() { [ ! "$(date -u +%F)" \> "$COLLECT_UNTIL" ]; }
merge_cands() {
  python3 -I -c "
import json, os, sys
a = json.load(open(sys.argv[1])) if os.path.exists(sys.argv[1]) else {}
b = json.load(open(sys.argv[2])) if os.path.exists(sys.argv[2]) else []
json.dump(sorted(set(a) | set(b)), open(sys.argv[3], 'w'))" "$ROLL" "$SEED" "$DATA/cands_merged.json"
}
day_run() {  # one UTC day
  local d=$1 n
  [ -f "$OUT/day_$d.json" ] && return 1
  n=$(left); [ "$n" -lt "$MIN_CALLS" ] && { log "skip $d: only $n calls left"; return 1; }
  merge_cands; log "start $d ($n calls left)"
  if python3 -u -I "$CODE/bubble_day.py" "$OUT" 80 3000 "$d" "$DATA/cands_merged.json" > "$OUT/log_$d.txt" 2>&1; then
    python3 -I "$CODE/retag.py" "$OUT" 10 >> "$LOG" 2>&1; log "done $d"; return 0
  fi
  log "FAILED $d (see days/log_$d.txt)"; return 1
}
live_run() {
  local n; n=$(left); [ "$n" -lt "$MIN_CALLS_LIVE" ] && { log "skip live: only $n calls left"; mark live; return 1; }
  log "start live ($n calls left)"
  if python3 -u -I "$CODE/bubble_day.py" "$OUT" 80 3000 > "$OUT/log_live.txt" 2>&1; then
    python3 -I "$CODE/retag.py" "$OUT" 10 >> "$LOG" 2>&1; log "done live"; mark live; return 0
  fi
  log "FAILED live (see days/log_live.txt)"; mark live; return 1
}
outcomes_run() {  # the last 4 days are the ones whose next-day close can still be missing
  local files; files=$(ls "$OUT"/day_*.json 2>/dev/null | tail -n 4)
  [ -z "$files" ] && return 1
  log "outcomes for $(echo "$files" | wc -l) recent days"
  python3 -u -I "$CODE/outcomes.py" "$OUT/outcomes.json" $files >> "$LOG" 2>&1 && mark outcomes
}
build() {  # rebuild only when the data or the page changed
  local sig; sig=$( (ls -l --time-style=+%s "$OUT"/*.json; md5sum "$CODE/bubbles/index.html") 2>/dev/null | md5sum | cut -c1-12)
  [ -L "$WWW/current" ] && [ "$(cat "$DATA/.site" 2>/dev/null)" = "$sig" ] && return 0
  local b="build-$(date -u +%Y%m%d%H%M%S)"
  if python3 -I "$CODE/build_site.py" "$OUT" "$WWW/$b" "$SITE_DAYS" >> "$LOG" 2>&1; then
    ln -sfn "$b" "$WWW/current.new" && mv -T "$WWW/current.new" "$WWW/current"
    echo "$sig" > "$DATA/.site"; log "site: $b"
    ls -1d "$WWW"/build-* | head -n -2 | xargs -r rm -rf  # keep the live build and the one before
  else log "FAILED build"; rm -rf "${WWW:?}/$b"; fi
}

log "pipeline started"
build  # serve what we have before the first (slow) collection
while :; do
  now=$(date -u +%s)
  if collecting; then
    [ $((now - $(stamp cands))) -ge 10800 ] && { python3 -I "$CODE/candidates.py" "$ROLL" >> "$LOG" 2>&1; mark cands; }
    # newest complete day: D where now >= D+2 days 01:00 UTC; also retry the two before it
    d=$(date -u -d "@$((now - 2 * 86400 - 3600))" +%F)
    for back in 2 1 0; do day_run "$(date -u -d "$d -$back day" +%F)"; done
    [ $((now - $(stamp live))) -ge "$LIVE_EVERY" ] && live_run
    # next-day closes complete at 00:00 UTC; refresh once a day after that
    [ $((now - $(stamp outcomes))) -ge 72000 ] && [ "$(date -u +%H)" -ge 1 ] && outcomes_run
  fi
  build
  sleep 900
done
