#!/bin/bash
# Purge job data from the running studio without restarting it.
# Clears queue + history, drops ComfyUI's in-memory node cache (cached image tensors; models reload on next run),
# then deletes every upload, output and temp file from the RAM-only /scratch.
set -euo pipefail
NAME="${STUDIO_NAME:-studio}"; B="http://127.0.0.1:${STUDIO_PORT:-8188}"
if ! docker inspect "$NAME" >/dev/null 2>&1; then echo "$NAME is not running; nothing to purge"; exit 0; fi
post() { curl -sf -X POST -H 'Content-Type: application/json' -d "$2" "$B$1" >/dev/null; }
post /queue '{"clear": true}'
post /interrupt '{}'
post /history '{"clear": true}'
post /free '{"free_memory": true}'
docker exec "$NAME" sh -c 'find /scratch/input /scratch/output /scratch/temp -mindepth 1 -delete'
sleep 2
docker exec "$NAME" /usr/local/bin/no-mask.sh   # the neutral placeholder (no job data) goes back
left=$(docker exec "$NAME" sh -c 'find /scratch/input /scratch/output /scratch/temp -type f ! -path /scratch/input/no-mask.png | wc -l')
hist=$(curl -sf "$B/api/history?max_items=1" | python3 -c 'import sys,json; print(len(json.load(sys.stdin)))')
echo "purged: files left=$left, history entries=$hist"
[ "$left" = 0 ] && [ "$hist" = 0 ]
