#!/usr/bin/env bash
set -Eeuo pipefail

: "${IMAGE:?IMAGE is required}"
: "${TAG:?TAG is required}"
: "${GHCR_USER:?GHCR_USER is required}"
: "${GHCR_TOKEN:?GHCR_TOKEN is required}"

# Docker Desktop must be running for the same macOS user as the Actions runner.
export PATH="/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"
command -v docker >/dev/null 2>&1 || {
  echo "Docker CLI not found. Start Docker Desktop and ensure this runner user can access it." >&2
  exit 1
}
docker info >/dev/null
docker compose version >/dev/null

DEPLOY_DIR="${DEPLOY_DIR:-$HOME/rag-cicd}"
mkdir -p "$DEPLOY_DIR/data/docs" "$DEPLOY_DIR/prometheus"
chmod 700 "$DEPLOY_DIR"

# Copy the deployment manifest and monitoring configuration into a persistent directory.
cp deploy/docker-compose.prod.yml "$DEPLOY_DIR/docker-compose.yml"
cp deploy/prometheus.yml "$DEPLOY_DIR/prometheus.yml"
cp prometheus/alerts.yml "$DEPLOY_DIR/alerts.yml"
mkdir -p "$DEPLOY_DIR/data/docs"
# Keep the deployment's document directory in sync with the repository version.
find "$DEPLOY_DIR/data/docs" -mindepth 1 -maxdepth 1 -exec rm -rf {} +
cp -R data/docs/. "$DEPLOY_DIR/data/docs/"

# Save the previous release tag so a failed health check can roll back.
OLD_TAG=""
if [ -f "$DEPLOY_DIR/.env" ]; then
  OLD_TAG="$(sed -n 's/^TAG=//p' "$DEPLOY_DIR/.env" | head -n 1)"
fi

printf '%s' "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin

ENV_TMP="$DEPLOY_DIR/.env.tmp"
umask 077
{
  printf 'IMAGE=%s\n' "$IMAGE"
  printf 'TAG=%s\n' "$TAG"
  printf 'RAG_BIND_ADDRESS=%s\n' "${RAG_BIND_ADDRESS:-0.0.0.0}"
  printf 'PROMETHEUS_BIND_ADDRESS=%s\n' "${PROMETHEUS_BIND_ADDRESS:-127.0.0.1}"
  printf 'ANTHROPIC_API_KEY=%s\n' "${ANTHROPIC_API_KEY:-}"
  printf 'ADMIN_TOKEN=%s\n' "${ADMIN_TOKEN:-}"
} > "$ENV_TMP"
chmod 600 "$ENV_TMP"
mv "$ENV_TMP" "$DEPLOY_DIR/.env"

cd "$DEPLOY_DIR"
docker compose -f docker-compose.yml pull
docker compose -f docker-compose.yml up -d --remove-orphans

healthy=0
for attempt in $(seq 1 36); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null; then
    healthy=1
    break
  fi
  sleep 5
done

if [ "$healthy" -ne 1 ]; then
  echo "New deployment failed its health check." >&2
  if [ -n "$OLD_TAG" ]; then
    # macOS sed uses -i ''.
    sed -i '' "s/^TAG=.*/TAG=$OLD_TAG/" .env
    docker compose -f docker-compose.yml pull
    docker compose -f docker-compose.yml up -d
    echo "Rolled back to tag $OLD_TAG." >&2
  else
    docker compose -f docker-compose.yml down
    echo "No previous release was recorded; stopped the failed first deployment." >&2
  fi
  exit 1
fi

echo "Deployment healthy: $IMAGE:$TAG"
curl -fsS http://127.0.0.1:8000/health
