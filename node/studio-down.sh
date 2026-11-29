#!/bin/bash
# Stop the studio, whichever profile is running (commercial or LAB: same container name).
# Removing the container discards every RAM tmpfs (uploads, outputs, history, settings).
# Env (tests): STUDIO_NAME (studio)
set -euo pipefail
NAME="${STUDIO_NAME:-studio}"
P=$(docker inspect -f '{{index .Config.Labels "spark-studio.profile"}}' "$NAME" 2>/dev/null || true)
docker rm -f "$NAME" >/dev/null 2>&1 && echo "$NAME (${P:-unknown} profile) removed; job data discarded" \
  || echo "$NAME was not running"
