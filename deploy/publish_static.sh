#!/usr/bin/env bash
# Publish the static map and lab notes to the VPS.
#   deploy/publish_static.sh <built-site-dir> [ssh-host]
# <built-site-dir> is the output of research/spike/build_site.py (index.html, days.json, days/, img/, outcomes.json).
# The current page and notes from the repo are copied over it, so a page fix needs no data rebuild.
set -euo pipefail
SITE=${1:?built site dir}; HOST=${2:-rotationcity}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
STAGE=$(mktemp -d); trap 'rm -rf "$STAGE"' EXIT
cp -r "$SITE"/. "$STAGE"/
cp "$ROOT/research/spike/bubbles/index.html" "$STAGE/index.html"
mkdir -p "$STAGE/notes" && cp "$ROOT/research/notes/lab-notebook.html" "$STAGE/notes/index.html"
ssh "$HOST" 'mkdir -p ~/rotationcity/site'
rsync -az --delete "$ROOT/deploy/compose.yml" "$ROOT/deploy/Caddyfile" "$HOST":rotationcity/
rsync -az --delete "$STAGE"/ "$HOST":rotationcity/site/
ssh "$HOST" 'cd ~/rotationcity && test -f .env && docker compose up -d --remove-orphans && docker compose exec -T proxy caddy reload --config /etc/caddy/Caddyfile >/dev/null 2>&1 || true; docker compose ps --format "{{.Service}} {{.Status}}"'
