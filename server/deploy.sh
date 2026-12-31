#!/usr/bin/env bash
# Ship the Frapelago server and (re)start its container. Where to is read from deploy.env, which stays off GitHub.
set -euo pipefail
cd "$(dirname "$0")"
[ -f deploy.env ] || { echo "Copy deploy.env.example to deploy.env and fill it in first."; exit 1; }
source ./deploy.env
ssh -i "$KEY" "$HOST" "mkdir -p '$DEST/data'"
rsync -az --delete --exclude .env --exclude deploy.env --exclude data/ --exclude tests/ --exclude __pycache__/ \
  -e "ssh -i $KEY" ./ "$HOST:$DEST/"
ssh -i "$KEY" "$HOST" "cd '$DEST' && { test -f .env || { echo 'No .env on the server yet: copy .env.example to .env there and fill it in.'; exit 1; }; } && docker compose build && docker compose run --rm --no-deps --user 0 frapelago chown -R 1000:1000 /data && docker compose up -d && docker compose ps"
