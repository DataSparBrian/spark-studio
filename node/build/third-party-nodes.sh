#!/bin/bash
# Third-party custom nodes, used by the pose apps (added 2026-10-15). Pinned commits, pruned to
# what the app uses, patched for ZDR, then self-checked: the build fails if any patch or prune did not take.
#   OpenPose Studio (andreszs, MIT)        - drag-joint pose editor -> skeleton IMAGE / JSON / KPS
#   comfyui_controlnet_aux (Fannovel16, Apache-2.0) - ONLY the DWPose estimator (reads a photo's pose)
set -euxo pipefail
OPS_SHA=2075fbe59b88c31fc16d602ca1ff66f81abd9e43   # OpenPose Studio 2.3.2 (2026-09-29)
AUX_SHA=a587a4c1594524c1d2de5cd1a86cd868ff448e1c   # comfyui_controlnet_aux main (2026-10-11)
CN=/opt/ComfyUI/custom_nodes

git clone -q https://github.com/andreszs/ComfyUI-OpenPose-Studio "$CN/comfyui-openpose-studio"
git -C "$CN/comfyui-openpose-studio" checkout -q --detach "$OPS_SHA"
git clone -q https://github.com/Fannovel16/comfyui_controlnet_aux "$CN/comfyui_controlnet_aux"
git -C "$CN/comfyui_controlnet_aux" checkout -q --detach "$AUX_SHA"

# --- OpenPose Studio: ZDR patch. The editor caches the user's background photo (a data URL of the client image)
# in browser localStorage (editor.js updateSessionBackground/getSessionBackground). Keep it in page memory only.
E="$CN/comfyui-openpose-studio/js/modules/editor.js"
sed -i 's|^const POSE_BG_DATA_URL_KEY = .*|&\nlet sparkSessionBg = null; // spark-studio ZDR patch: background photo lives in page memory only\ntry { localStorage.removeItem("openpose_editor.poseEditor.bg.dataUrl"); } catch (e) {}|' "$E"
sed -i 's|setPersistedSetting(POSE_BG_DATA_URL_KEY, next.dataUrl)|((sparkSessionBg = next.dataUrl), true)|' "$E"
sed -i 's|getPersistedSetting(POSE_BG_DATA_URL_KEY, null)|sparkSessionBg|' "$E"
sed -i 's|removePersistedSetting(POSE_BG_DATA_URL_KEY)|(sparkSessionBg = null)|g' "$E"
# editor opens on frontend 1.53 + DWPose seeds once per photo instead of overriding edits (see the script)
python3 /tmp/patch-openpose-studio.py "$CN/comfyui-openpose-studio"
# no update checks / donation fetches against github (CSP blocks them anyway; this keeps the console clean)
A="$CN/comfyui-openpose-studio/js/modules/about.js"
sed -i 's|fetch(UPDATE_TOML_URL, {|((..._) => Promise.reject(new Error("offline")))(UPDATE_TOML_URL, {|' "$A"

# --- controlnet_aux: keep only DWPose. Other wrappers pull heavy deps and two of them run `pip install` at import.
X="$CN/comfyui_controlnet_aux"
find "$X/node_wrappers" -maxdepth 1 -type f -name '*.py' ! -name dwpose.py ! -name pose_keypoint_postprocess.py \
  ! -name __init__.py -delete
cat > "$X/config.yaml" <<'YAML'
annotator_ckpts_path: "/models/annotators"
custom_temp_path: "/tmp"
USE_SYMLINKS: False
EP_list: ["CPUExecutionProvider"]
YAML
rm -rf "$CN"/comfyui-openpose-studio/{.git,tests} "$X"/{.git,tests,examples}

# --- deps (only what the DWPose path imports and the image lacks); constraints keep numpy/torch as tested
pip install --no-cache-dir -c /tmp/constraints.txt opencv-python-headless==4.14.0.94 scikit-image==0.26.0

# --- self-checks
grep -q 'sparkSessionBg = next.dataUrl' "$E"
! grep -q 'Setting(POSE_BG_DATA_URL_KEY' "$E"
grep -q 'Promise.reject(new Error("offline")))(UPDATE_TOML_URL' "$A"
! grep -q '[^.]fetch(UPDATE_TOML_URL' "$A"
[ "$(ls "$X/node_wrappers" | grep -c '\.py$')" -le 3 ]
! grep -rqE 'run_script\(\[sys.executable' "$X/node_wrappers"
python3 -c "import cv2, skimage, numpy; print('cv2', cv2.__version__, 'skimage', skimage.__version__, 'numpy', numpy.__version__)"
