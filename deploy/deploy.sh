#!/usr/bin/env bash
# Deploy what is on GitHub main to the VPS: pull the repo, (re)start proxy and worker.
#   deploy/deploy.sh [ssh-host]
# The worker rebuilds the site on its next cycle (within 15 min).
set -euo pipefail
HOST=${1:-rotationcity}
ssh "$HOST" 'set -e; cd ~/rotationcity
  [ -d app/.git ] || git clone -q https://github.com/dedgeX/rotationcity.git app
  before=$(md5sum app/research/spike/pipeline.sh 2>/dev/null)
  git -C app pull -q --ff-only
  mkdir -p data www
  docker compose --project-directory ~/rotationcity -f app/deploy/compose.yml up -d --remove-orphans
  # the worker reads the page and the Python scripts fresh every cycle; restart it only when its loop changed
  # (a restart kills a collection in progress and wastes its API calls)
  [ "$before" = "$(md5sum app/research/spike/pipeline.sh)" ] || docker compose --project-directory ~/rotationcity -f app/deploy/compose.yml restart worker >/dev/null
  docker compose --project-directory ~/rotationcity -f app/deploy/compose.yml ps --format "{{.Service}} {{.Status}}"
  git -C app log --oneline -1'
