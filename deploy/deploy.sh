#!/usr/bin/env bash
# Deploy what is on GitHub main to the VPS: pull the repo, (re)start proxy and worker.
#   deploy/deploy.sh [ssh-host]
# The worker rebuilds the site on its next cycle (within 15 min); restart it to rebuild now.
set -euo pipefail
HOST=${1:-rotationcity}
ssh "$HOST" 'set -e; cd ~/rotationcity
  [ -d app/.git ] || git clone -q https://github.com/dedgeX/rotationcity.git app
  git -C app pull -q --ff-only
  mkdir -p data www
  docker compose --project-directory ~/rotationcity -f app/deploy/compose.yml up -d --remove-orphans
  docker compose --project-directory ~/rotationcity -f app/deploy/compose.yml restart worker >/dev/null
  docker compose --project-directory ~/rotationcity -f app/deploy/compose.yml ps --format "{{.Service}} {{.Status}}"
  git -C app log --oneline -1'
