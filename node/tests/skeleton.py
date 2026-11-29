"""Draw an OpenPose (COCO-18) skeleton PNG in the standard ControlNet colours and upload it to a running studio.
Run INSIDE the container:  docker exec -i studio-test python3 - NAME W H POSE < tests/skeleton.py
POSE: arms_up | t_pose | sit. Test fixture only (no client data)."""
import io, math, sys
import requests
from PIL import Image, ImageDraw

name, W, H, pose = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
# 0 nose,1 neck,2 Rsho,3 Relb,4 Rwri,5 Lsho,6 Lelb,7 Lwri,8 Rhip,9 Rknee,10 Rank,11 Lhip,12 Lknee,13 Lank,14 Reye,15 Leye,16 Rear,17 Lear
# coordinates as fractions of W/H, person facing the viewer (their right = image left)
P = {
    "arms_up": [(.50, .16), (.50, .25), (.42, .25), (.36, .15), (.33, .04), (.58, .25), (.64, .15), (.67, .04),
                (.45, .52), (.45, .70), (.45, .88), (.55, .52), (.55, .70), (.55, .88), (.48, .14), (.52, .14), (.46, .15), (.54, .15)],
    "t_pose": [(.50, .16), (.50, .25), (.42, .25), (.30, .25), (.18, .25), (.58, .25), (.70, .25), (.82, .25),
               (.45, .52), (.45, .70), (.45, .88), (.55, .52), (.55, .70), (.55, .88), (.48, .14), (.52, .14), (.46, .15), (.54, .15)],
    "sit": [(.50, .20), (.50, .29), (.42, .29), (.40, .42), (.44, .53), (.58, .29), (.60, .42), (.56, .53),
            (.46, .56), (.32, .58), (.32, .82), (.54, .56), (.40, .60), (.40, .84), (.48, .18), (.52, .18), (.46, .19), (.54, .19)],
}[pose]
pts = [(x * W, y * H) for x, y in P]
LIMBS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13),
         (1, 0), (0, 14), (14, 16), (0, 15), (15, 17)]
COL = [(255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85),
       (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255),
       (255, 0, 255), (255, 0, 170), (255, 0, 85)]
im = Image.new("RGB", (W, H), (0, 0, 0))
d = ImageDraw.Draw(im)
sw = max(4, W // 90)
for i, (a, b) in enumerate(LIMBS):
    c = tuple(int(v * 0.6) for v in COL[i])
    d.line([pts[a], pts[b]], fill=c, width=sw * 2)
for i, (x, y) in enumerate(pts):
    d.ellipse([x - sw, y - sw, x + sw, y + sw], fill=COL[i])
buf = io.BytesIO(); im.save(buf, "PNG"); buf.seek(0)
r = requests.post("http://127.0.0.1:8188/upload/image", files={"image": (name, buf, "image/png")}, data={"overwrite": "true"})
print("uploaded", name, r.status_code)
