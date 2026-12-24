#!/usr/bin/env bash
set -Eeuo pipefail

: "${DEPLOY_HOST:?Set DEPLOY_HOST to the Mac Docker VM hostname or IP}"
: "${DEPLOY_USER:?Set DEPLOY_USER to the macOS SSH user}"
: "${IMAGE:?Set IMAGE to the fully-qualified GHCR image name}"
: "${TAG:?Set TAG to the immutable image tag}"
: "${GHCR_USER:?Set GHCR_USER}"
: "${GHCR_TOKEN:?Set GHCR_TOKEN (a GitHub token with read:packages)}"

REMOTE="${DEPLOY_USER}@${DEPLOY_HOST}"
REMOTE_DIR="${DEPLOY_DIR:-/Users/${DEPLOY_USER}/rag-cicd}"
SSH=(ssh -o BatchMode=yes -o StrictHostKeyChecking=yes)
SCP=(scp -o BatchMode=yes -o StrictHostKeyChecking=yes)

remote() { "${SSH[@]}" "$REMOTE" "$@"; }

remote "mkdir -p '$REMOTE_DIR/prometheus' '$REMOTE_DIR/deploy' '$REMOTE_DIR/data/docs'"
"${SCP[@]}" deploy/docker-compose.prod.yml "$REMOTE:$REMOTE_DIR/docker-compose.yml"
"${SCP[@]}" -r data/docs/. "$REMOTE:$REMOTE_DIR/data/docs/"
"${SCP[@]}" deploy/prometheus.yml "$REMOTE:$REMOTE_DIR/prometheus.yml"
"${SCP[@]}" prometheus/alerts.yml "$REMOTE:$REMOTE_DIR/alerts.yml"

# Use the Docker CLI installed by Docker Desktop; Homebrew paths cover Apple Silicon and Intel Macs.
remote "export PATH=\"/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:\$PATH\"; docker version >/dev/null && docker compose version >/dev/null"
printf '%s' "$GHCR_TOKEN" | "${SSH[@]}" "$REMOTE" "export PATH=\"/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:\$PATH\"; docker login ghcr.io -u '$GHCR_USER' --password-stdin"

# Preserve the previous release tag for rollback.
OLD_TAG="$(remote "cd '$REMOTE_DIR' && if [ -f .env ]; then sed -n 's/^TAG=//p' .env | head -n 1; fi" | tr -d '\r')"
OLD_TAG="${OLD_TAG:-}"

# Write deployment configuration with restrictive permissions. Values are supplied as CI secrets.
ENV_CONTENT=$(printf 'IMAGE=%s\nTAG=%s\nRAG_BIND_ADDRESS=%s\nPROMETHEUS_BIND_ADDRESS=%s\nANTHROPIC_API_KEY=%s\nADMIN_TOKEN=%s\n' \
  "$IMAGE" "$TAG" "${RAG_BIND_ADDRESS:-0.0.0.0}" "${PROMETHEUS_BIND_ADDRESS:-127.0.0.1}" \
  "${ANTHROPIC_API_KEY:-}" "${ADMIN_TOKEN:-}")
printf '%s' "$ENV_CONTENT" | "${SSH[@]}" "$REMOTE" "umask 077; cat > '$REMOTE_DIR/.env'"

remote "export PATH=\"/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:\$PATH\"; cd '$REMOTE_DIR' && docker compose -f docker-compose.yml pull && docker compose -f docker-compose.yml up -d --remove-orphans"

HEALTHY=0
for _ in $(seq 1 36); do
  if remote "curl -fsS http://127.0.0.1:8000/health >/dev/null"; then HEALTHY=1; break; fi
  sleep 5
done

if [ "$HEALTHY" -ne 1 ]; then
  echo "New deployment did not become healthy; attempting rollback." >&2
  if [ -n "$OLD_TAG" ]; then
    remote "sed -i '' 's/^TAG=.*/TAG=$OLD_TAG/' '$REMOTE_DIR/.env' && export PATH=\"/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:\$PATH\" && cd '$REMOTE_DIR' && docker compose -f docker-compose.yml up -d"
  else
    remote "export PATH=\"/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:\$PATH\"; cd '$REMOTE_DIR' && docker compose -f docker-compose.yml down"
  fi
  exit 1
fi

echo "Deployed $IMAGE:$TAG successfully to $REMOTE"
