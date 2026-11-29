# Sourced by the node scripts. Loads this node's local settings, which never live in the repo:
#   ~/.config/spark-studio/node.env               (see node.env.example; every setting is optional)
#   ~/.config/spark-studio/lab-paths.local.yaml   (extra LAB model paths; added after lab/extra_model_paths.yaml)
# Kept outside ~/spark-studio (replaced on every deploy) and ~/studio (wiped by flatline).
SS_CONF_DIR="${STUDIO_CONF_DIR:-$HOME/.config/spark-studio}"
# shellcheck disable=SC1091
[ -f "$SS_CONF_DIR/node.env" ] && . "$SS_CONF_DIR/node.env"
STUDIO_LAB_PUBLISH="${STUDIO_LAB_PUBLISH:-${STUDIO_LAN_IP:-}}"  # also publish LAB on these addresses ("" = loopback only;
                                                   # STUDIO_LAN_IP = older single-address name)
STUDIO_LAB_MOUNTS="${STUDIO_LAB_MOUNTS:-}"         # "host:container ..." extra read-only LAB mounts
STUDIO_LAB_GROUP="${STUDIO_LAB_GROUP:-}"           # host group added to the LAB container (read group-only files)
STUDIO_LAB_PATHS_LOCAL="${STUDIO_LAB_PATHS_LOCAL:-$SS_CONF_DIR/lab-paths.local.yaml}"
STUDIO_KEEP="${STUDIO_KEEP:-}"                     # extra ~/studio dirs flatline --keep-models keeps
STUDIO_EXCLUSIVE_WITH="${STUDIO_EXCLUSIVE_WITH:-vllm}"  # refuse to start while a container matching this runs
VLLM_VARIANTS="${VLLM_VARIANTS:-}"                 # "name=recipe.yaml ..." for hermes-up.sh; first = default
VLLM_VARIANT_MATCH="${VLLM_VARIANT_MATCH:-}"       # "name=substring ..." status.sh matches against /v1/models
# Optional LAB LoRAs used by the app generators (deploy.sh exports them; see apps/applib.py). Unset = not generated.
STUDIO_LAB_IMAGE_LORA="${STUDIO_LAB_IMAGE_LORA:-}"; STUDIO_LAB_IMAGE_LORA_TAG="${STUDIO_LAB_IMAGE_LORA_TAG:-}"
STUDIO_LAB_IMAGE_LORA_LABEL="${STUDIO_LAB_IMAGE_LORA_LABEL:-}"; STUDIO_LAB_IMAGE_LORA_STRENGTH="${STUDIO_LAB_IMAGE_LORA_STRENGTH:-}"
STUDIO_LAB_VIDEO_LORAS="${STUDIO_LAB_VIDEO_LORAS:-}"; STUDIO_LAB_VIDEO_LORA_LABEL="${STUDIO_LAB_VIDEO_LORA_LABEL:-}"
# LoRA lock: the node's own list if it has one, else the repo's (empty template). lora_intake.py reads SPARK_LORA_LOCK.
if [ -z "${SPARK_LORA_LOCK:-}" ]; then
  if [ -f "$SS_CONF_DIR/loras.lock" ]; then SPARK_LORA_LOCK="$SS_CONF_DIR/loras.lock"; else SPARK_LORA_LOCK="$HOME/spark-studio/loras.lock"; fi
fi
export STUDIO_LAB_IMAGE_LORA STUDIO_LAB_IMAGE_LORA_TAG STUDIO_LAB_IMAGE_LORA_LABEL STUDIO_LAB_IMAGE_LORA_STRENGTH \
       STUDIO_LAB_VIDEO_LORAS STUDIO_LAB_VIDEO_LORA_LABEL SPARK_LORA_LOCK
