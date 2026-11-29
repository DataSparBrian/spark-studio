"""Render the same COCO-18 pose two ways and upload both (run INSIDE the container, from /opt/ComfyUI):
    docker exec -i -w /opt/ComfyUI studio-test python3 - < tests/render_compare.py
  skel_ops.png  - OpenPose Studio's own renderer (what the Pose by Skeleton app feeds the model)
  skel_ref.png  - classic ControlNet OpenPose look (thick limbs, as in tests/skeleton.py, which the model followed)
Also prints the OPS line width so the difference is measurable. Test fixture only."""
import io, importlib.util, json, sys
import numpy as np, requests
from PIL import Image, ImageDraw
sys.path.insert(0, "/opt/ComfyUI")
spec = importlib.util.spec_from_file_location("ops", "/opt/ComfyUI/custom_nodes/comfyui-openpose-studio/nodes.py")
ops = importlib.util.module_from_spec(spec); spec.loader.exec_module(ops)

W = H = 400
F = [(.50, .16), (.50, .25), (.42, .25), (.36, .15), (.33, .04), (.58, .25), (.64, .15), (.67, .04),
     (.45, .52), (.45, .70), (.45, .88), (.55, .52), (.55, .70), (.55, .88), (.48, .14), (.52, .14), (.46, .15), (.54, .15)]
pts = [(x * W, y * H) for x, y in F]
pose = {"canvas_width": W, "canvas_height": H,
        "people": [{"pose_keypoints_2d": [v for x, y in pts for v in (x, y, 1.0)]}]}
img = ops.render_pose_image(json.dumps(pose), show_body=True, show_face=False, show_hands=False)
a = (np.clip(img, 0, 1) * 255).astype(np.uint8)
lit = (a.max(-1) > 40)
print("OPS render: lit pixels", int(lit.sum()), "of", W * H, f"({100 * lit.mean():.1f}%)")

LIMBS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13),
         (1, 0), (0, 14), (14, 16), (0, 15), (15, 17)]
COL = [(255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85),
       (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255),
       (255, 0, 255), (255, 0, 170), (255, 0, 85)]
ref = Image.new("RGB", (W, H)); d = ImageDraw.Draw(ref); sw = max(4, W // 90)
for i, (p, q) in enumerate(LIMBS):
    d.line([pts[p], pts[q]], fill=tuple(int(v * .6) for v in COL[i]), width=sw * 2)
for i, (x, y) in enumerate(pts):
    d.ellipse([x - sw, y - sw, x + sw, y + sw], fill=COL[i])
r = np.asarray(ref); print("classic render: lit pixels", int((r.max(-1) > 40).sum()), f"({100 * (r.max(-1) > 40).mean():.1f}%)")

for name, im in (("skel_ops.png", Image.fromarray(a)), ("skel_ref.png", ref)):
    buf = io.BytesIO(); im.save(buf, "PNG"); buf.seek(0)
    requests.post("http://127.0.0.1:8188/upload/image", files={"image": (name, buf, "image/png")}, data={"overwrite": "true"})
    print("uploaded", name)
