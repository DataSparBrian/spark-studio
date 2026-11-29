#!/bin/bash
# All writable state lives under /scratch (a RAM tmpfs). Nothing job-related touches disk.
# App workflows are read-only in /app/workflows (from the repo) and copied into the RAM user dir at start.
set -euo pipefail
mkdir -p /scratch/{input,output,temp,home} /scratch/user/default/workflows
# commercial apps always; LAB apps too when the LAB profile mounts /app/workflows-lab (LAB = superset)
for d in /app/workflows /app/workflows-lab; do
  if compgen -G "$d/*.json" > /dev/null; then cp "$d"/*.json /scratch/user/default/workflows/; fi
done
export HOME=/scratch/home PYTHONDONTWRITEBYTECODE=1
# neutral placeholder = "no mask" default for the optional-mask inputs (App Mode needs an existing file)
/usr/local/bin/no-mask.sh
exec python3 main.py --listen 0.0.0.0 --port 8188 \
  --models-directory /models \
  --input-directory /scratch/input --output-directory /scratch/output \
  --temp-directory /scratch/temp --user-directory /scratch/user \
  --database-url sqlite:///:memory: --disable-metadata --preview-method none \
  --offline --disable-auto-launch "$@"
