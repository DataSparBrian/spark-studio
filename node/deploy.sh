#!/bin/bash
# Deploy (or re-deploy) spark-studio on this node. Safe to re-run: every step skips work already done.
# Code lives in ~/spark-studio (synced from the repo's node/ dir); state lives in ~/studio.
#   ./deploy.sh            build image if missing, fetch missing models + LoRAs, generate apps, scripts, nightly purge
#   ./deploy.sh --lab      also fetch the LAB (non-commercial) models and generate LAB apps
#   ./deploy.sh --verify   also check every model against models.sha256
#   ./deploy.sh --hash     (re)write models.sha256 from the files on disk (after a deliberate model change)
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
. "$SRC/node-config.sh"   # node settings: LAB LoRAs for the generators, the LoRA lock location (node.env.example)
S="$HOME/studio"
IMAGE=spark-studio:current
LAB=0; VERIFY=0; HASH=0
for a in "$@"; do case "$a" in --lab) LAB=1;; --verify) VERIFY=1;; --hash) HASH=1;; *) echo "unknown arg $a"; exit 2;; esac; done
say() { printf '\n== %s\n' "$*"; }
SUBDIRS="diffusion_models text_encoders vae loras upscale_models checkpoints latent_upscale_models"

say "host checks"
[ "$(uname -m)" = aarch64 ] || { echo "expected aarch64 (DGX Spark)"; exit 1; }
command -v docker >/dev/null && docker info >/dev/null
nvidia-smi --query-gpu=name,driver_version --format=csv,noheader
mkdir -p "$S"/{logs,workflows,workflows-lab,templates}
for d in $SUBDIRS; do mkdir -p "$S/models/$d" "$S/models-lab/$d"; done

say "image $IMAGE"
# always build: layer cache makes this a ~1 s no-op when build/ is unchanged, and picks up entrypoint/Dockerfile edits
docker build -t "$IMAGE" "$SRC/build" 2>&1 | tail -3
docker image prune -f --filter "label=spark-studio" >/dev/null 2>&1 || true

# Gated repos (e.g. Lightricks/LTX-2.5) need a Hugging Face read token: the standard file `hf auth login` writes,
# ~/.cache/huggingface/token (chmod 600). Sent only to huggingface.co via a curl config on stdin, so it never shows in
# `ps` or logs. Public repos work without it.
HF_TOKEN_FILE="$HOME/.cache/huggingface/token"
hf_curl() {  # <out> <url>
  if [ -s "$HF_TOKEN_FILE" ]; then
    printf 'header = "Authorization: Bearer %s"\n' "$(tr -d '[:space:]' < "$HF_TOKEN_FILE")" \
      | curl -sSfL -C - -K - -o "$1" "$2"
  else
    curl -sSfL -C - -o "$1" "$2"
  fi
}
fetch_lock() {  # <lockfile> <dest root>
  grep -vE '^\s*(#|$)' "$1" | while read -r dir file repo rev path lic; do
    dst="$2/$dir/$file"
    if [ -s "$dst" ] && [ ! -e "$dst.part" ]; then echo "have  $dir/$file"; continue; fi
    echo "fetch $dir/$file  ($repo@${rev:0:8}, $lic)"
    mkdir -p "$(dirname "$dst")"
    hf_curl "$dst.part" "https://huggingface.co/$repo/resolve/$rev/$path" && mv "$dst.part" "$dst" \
      || { echo "FAILED $dir/$file - gated repo? accept its terms on huggingface.co and put a read token in $HF_TOKEN_FILE"; exit 1; }
  done
}
say "models (models.lock)"
fetch_lock "$SRC/models.lock" "$S/models"
if [ $LAB = 1 ]; then say "LAB models (models-lab.lock) - non-commercial"; fetch_lock "$SRC/models-lab.lock" "$S/models-lab"; fi
if [ -f "$SPARK_LORA_LOCK" ]; then say "LoRAs ($SPARK_LORA_LOCK, sanitized on intake)"; python3 "$SRC/lora_intake.py" sync; fi
# Hash exactly the files a lock lists (not everything in the store), so stray or retired files never enter *.sha256.
hashes() {  # <dest root> <lockfile>
  (cd "$1" && grep -vE '^\s*(#|$)' "$2" | awk '{print "./" $1 "/" $2}' | sort | xargs -r sha256sum); }
if [ $HASH = 1 ]; then
  hashes "$S/models" "$SRC/models.lock" > "$SRC/models.sha256"
  [ $LAB = 1 ] && hashes "$S/models-lab" "$SRC/models-lab.lock" > "$SRC/models-lab.sha256"
  echo "wrote models.sha256$([ $LAB = 1 ] && echo ' + models-lab.sha256') - copy back into the repo"
elif [ $VERIFY = 1 ]; then
  (cd "$S/models" && sha256sum -c --quiet "$SRC/models.sha256") && echo "all models verified"
  if [ $LAB = 1 ]; then (cd "$S/models-lab" && sha256sum -c --quiet "$SRC/models-lab.sha256") && echo "all LAB models verified"; fi
fi
# Hard rule: no image previews in either model store (embedded thumbnails or sidecar images).
if find "$S/models" "$S/models-lab" -type f \( -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.webp' -o -iname '*.gif' \) | grep -q .; then
  echo "image sidecar files found in a model store - remove them"; exit 1; fi
python3 - "$S/models" "$S/models-lab" <<'PY2'
import json, pathlib, struct, sys
bad = []
for root in sys.argv[1:]:
    for f in pathlib.Path(root).rglob("*.safetensors"):
        with open(f, "rb") as fh:
            n = struct.unpack("<Q", fh.read(8))[0]
            meta = json.loads(fh.read(n)).get("__metadata__") or {}
        if any("thumbnail" in k.lower() or "preview" in k.lower() for k in meta):
            bad.append(str(f))
if bad:
    sys.exit("embedded thumbnail/preview metadata in: " + ", ".join(bad))
PY2
echo "no previews in the model stores"

say "apps"
T=/usr/local/lib/python3.12/dist-packages/comfyui_workflow_templates_json/templates
docker run --rm --user "$(id -u):$(id -g)" -v "$S/templates:/out" --entrypoint cp "$IMAGE" \
  "$T/utility_seedvr2_7b_int8_upscale_image.json" "$T/image_qwen_image_edit_2511.json" \
  "$T/video_wan_vace_inpainting.json" "$T/image_qwen_image_2_1_image_edit.json" "$T/video_wan2_2_14B_i2v.json" "$T/video_wan2_2_14B_t2v.json" \
  "$T/video_ltx2_5_i2v.json" "$T/video_ltx2_5_t2v.json" /out/
find "$S/workflows" "$S/workflows-lab" -name '*.json' -delete
cd "$SRC/apps"
python3 make_restore_app.py "$S/templates/utility_seedvr2_7b_int8_upscale_image.json" /tmp/restore_base.json
python3 make_restore_variants.py /tmp/restore_base.json "$S/workflows" 4
rm -f /tmp/restore_base.json
python3 make_edit_app.py "$S/templates/image_qwen_image_edit_2511.json" "$S/workflows" 3
python3 make_pose_app.py "$S/templates/image_qwen_image_edit_2511.json" "$S/workflows" 3
python3 make_pose_skeleton_app.py "$S/templates/image_qwen_image_edit_2511.json" "$S/workflows" 5
python3 make_gif_app.py "$S/templates/utility_seedvr2_7b_int8_upscale_image.json" "$S/workflows" 3
python3 make_gif_edit_app.py "$S/templates/video_wan_vace_inpainting.json" "$S/workflows" 2
python3 make_edit_app.py "$S/templates/image_qwen_image_edit_2511.json" "$S/workflows-lab" 1 lab
python3 make_pose_skeleton_app.py "$S/templates/image_qwen_image_edit_2511.json" "$S/workflows-lab" 2 lab
python3 make_lab_edit_app.py "$S/templates/image_qwen_image_2_1_image_edit.json" "$S/workflows-lab" 1
python3 make_wan_i2v_app.py "$S/templates/video_wan2_2_14B_i2v.json" \
  "$S/templates/utility_seedvr2_7b_int8_upscale_image.json" "$S/workflows-lab" 1
python3 make_wan_t2v_app.py "$S/templates/video_wan2_2_14B_t2v.json" \
  "$S/templates/utility_seedvr2_7b_int8_upscale_image.json" "$S/workflows-lab" 1
python3 make_ltx_i2v_app.py "$S/templates/video_ltx2_5_i2v.json" "$S/workflows-lab" 1
python3 make_ltx_t2v_app.py "$S/templates/video_ltx2_5_t2v.json" "$S/workflows-lab" 1
cd "$SRC"

say "scripts + nightly purge (03:00 local)"
install -m 755 "$SRC"/studio-up.sh "$SRC"/studio-down.sh "$SRC"/studio-purge.sh \
  "$SRC"/hermes-up.sh "$SRC"/hermes-down.sh "$SRC"/status.sh "$S"/
install -m 644 "$SRC"/hermes-solo.env "$S"/
TAG="# spark-studio nightly purge"
# grep -v exits 1 when it filters every line; under set -e/pipefail that used to abort the block and
# install an EMPTY crontab. "|| true" keeps the other entries and always appends ours.
{ crontab -l 2>/dev/null | grep -v "$TAG" || true; echo "0 3 * * * \$HOME/studio/studio-down.sh >> \$HOME/studio/logs/nightly.log 2>&1 $TAG"; } | crontab -
crontab -l | grep "$TAG"

say "done - start with ~/studio/studio-up.sh  (LAB: ~/studio/studio-up.sh --lab; stop Hermes/vLLM first)"
