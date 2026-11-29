"""Contact sheet for Pose by Skeleton runs (run INSIDE the container, from /opt/ComfyUI):
    docker exec -i -w /opt/ComfyUI studio-test python3 - [N] < tests/pose_sheet.py > sheet.png
For the last N finished runs that produced an image: subject photo | the skeleton the model actually got
(re-rendered from the run's stored pose_json, hands snapped exactly as the node does) | result | instruction.
Test fixtures only."""
import importlib.util, io, json, sys, textwrap
import numpy as np, requests
from PIL import Image, ImageDraw
sys.path.insert(0, "/opt/ComfyUI")
spec = importlib.util.spec_from_file_location("ops", "/opt/ComfyUI/custom_nodes/comfyui-openpose-studio/nodes.py")
ops = importlib.util.module_from_spec(spec); spec.loader.exec_module(ops)

N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
hist = requests.get("http://127.0.0.1:8188/api/history?max_items=60").json()
runs = []
for pid, v in hist.items():
    imgs = [i for o in v["outputs"].values() for i in o.get("images", [])]
    prompt = v["prompt"][2]
    ops_node = next((n for n in prompt.values() if n["class_type"] == "OpenPoseStudio"), None)
    cat = next((n for n in prompt.values() if n["class_type"] == "StringConcatenate"), None)
    load = prompt.get("41")
    if not imgs or not ops_node or not load:
        continue
    runs.append((v["prompt"][0], load["inputs"]["image"], ops_node["inputs"], cat["inputs"]["string_a"] if cat else "", imgs[0]))
runs.sort()
runs = runs[-N:]
H = 300
rows = []
for _, subj, oin, text, img in runs:
    a = Image.open(f"/scratch/input/{subj}").convert("RGB")
    pj = ops._spark_attach_hands(oin["pose_json"])
    sk = ops.render_pose_image(pj, show_body=True, show_face=False, show_hands=bool(oin.get("render_hand", True)))
    sk = Image.fromarray((np.clip(sk, 0, 1) * 255).astype(np.uint8))
    c = Image.open(f"/scratch/output/{img['subfolder']}/{img['filename']}").convert("RGB")
    cells = [x.resize((int(x.width * H / x.height), H)) for x in (a, sk, c)]
    w = sum(x.width for x in cells) + 20 + 260
    row = Image.new("RGB", (w, H), (25, 25, 25)); x = 0
    for cell in cells:
        row.paste(cell, (x, 0)); x += cell.width + 10
    d = ImageDraw.Draw(row)
    for i, line in enumerate(textwrap.wrap(text, 34)[:8]):
        d.text((x + 4, 10 + 14 * i), line, fill=(255, 255, 0))
    rows.append(row)
W = max(r.width for r in rows)
sheet = Image.new("RGB", (W, sum(r.height + 6 for r in rows)), (0, 0, 0)); y = 0
for r in rows:
    sheet.paste(r, (0, y)); y += r.height + 6
buf = io.BytesIO(); sheet.save(buf, "PNG"); sys.stdout.buffer.write(buf.getvalue())
