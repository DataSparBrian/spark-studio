"""Build-time patches for OpenPose Studio 2.3.2 (run by third-party-nodes.sh). Each patch must apply exactly once,
or the build fails - so an upstream bump that changes this code is caught, not silently half-patched.

1. js/main.js: the editor opens only via LGraphCanvas.active_canvas, which ComfyUI frontend 1.53 never sets, so
   clicking the pose preview did nothing (graph view and App Mode). Fall back to app.canvas.
2. nodes.py: a linked pose_keypoint input (DWPose) always overrode the edited pose_json, so edits were ignored.
   New behaviour: the first run on a photo (or a different photo) *seeds* the editor with DWPose's pose and stops
   the graph there (ExecutionBlocker, no generation); later runs on the same photo use the edited pose_json.
   Only a sha256 of the keypoints is kept, in process memory (gone at studio stop).
3. nodes.py IS_CHANGED: with an empty pose_json the node always re-runs. Otherwise a seed run whose inputs match an
   earlier one (same photo, empty pose data - e.g. the app reopened) was a cache hit, sent no pose to the editor,
   and the editor stayed empty (found 2026-10-16).
"""
import sys
from pathlib import Path

root = Path(sys.argv[1])


def patch(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8-sig")
    n = s.count(old)
    assert n == 1, f"{path}: expected 1 match, found {n}: {old[:60]!r}"
    p.write_text(s.replace(old, new), encoding="utf-8")
    print("patched", path)


patch("js/main.js",
      "const graphCanvas = LiteGraph.LGraphCanvas.active_canvas",
      "const graphCanvas = LiteGraph.LGraphCanvas.active_canvas || app.canvas // spark-studio: frontend 1.53")

patch("nodes.py",
      '''            "optional": {
                "pose_keypoint": ("POSE_KEYPOINT", {}),
                "areas": ("CONDITIONING_AREAS", {}),
            }
        }''',
      '''            "optional": {
                "pose_keypoint": ("POSE_KEYPOINT", {}),
                "areas": ("CONDITIONING_AREAS", {}),
                "source_image": ("IMAGE", {}),  # spark-studio: the photo DWPose read; keys the seed exactly
            },
            "hidden": {"unique_id": "UNIQUE_ID"},  # spark-studio: per-node seed tracking
        }''')

patch("nodes.py",
      '''        pose_keypoint_input = kwargs.get("pose_keypoint")
        if pose_keypoint_input is not None:
            try:
                pose_json = json.dumps(pose_keypoint_input)
            except Exception:
                pass
''',
      '''        pose_keypoint_input = kwargs.get("pose_keypoint")
        if pose_keypoint_input is not None:
            # spark-studio: seed the editor once per photo, then keep the user's edits (see patch-openpose-studio.py)
            try:
                seed_json = json.dumps(pose_keypoint_input)
            except Exception:
                seed_json = None
            if seed_json is not None:
                import hashlib
                from comfy_execution.graph_utils import ExecutionBlocker
                # key = the photo's pixels, NOT the keypoints: DWPose re-runs (after a cache eviction) differ in
                # the 4th decimal, which made a keypoint hash re-seed and silently discard the user's edits
                src = kwargs.get("source_image")
                if src is not None:
                    seed = hashlib.sha256(src.detach().cpu().contiguous().numpy().tobytes()).hexdigest()
                else:
                    _r = lambda o: ([_r(x) for x in o] if isinstance(o, list) else {k: _r(v) for k, v in o.items()}
                                    if isinstance(o, dict) else round(o) if isinstance(o, float) else o)
                    seed = hashlib.sha256(json.dumps(_r(pose_keypoint_input)).encode()).hexdigest()
                uid = str(kwargs.get("unique_id"))
                if not (pose_json and pose_json.strip()) or _SPARK_SEEDS.get(uid) != seed:
                    _SPARK_SEEDS[uid] = seed
                    stop = ExecutionBlocker(None)
                    return {"ui": {"pose_json": [seed_json]}, "result": (stop, stop, stop)}
''')

patch("nodes.py", "class OpenPoseStudio:\n", '''_SPARK_SEEDS = {}  # spark-studio: node id -> sha256 of the photo the editor was seeded from


def _spark_attach_hands(pose_json):
    """spark-studio: dragging a wrist in the editor leaves that hand's 21 points where they were, so the model got
    a floating hand skeleton (tested 2026-10-15: arms ignored / stray strokes). Move each hand so its root point
    (OpenPose hand index 0 = wrist) sits on the body's wrist (COCO-18: right 4, left 7). Same coordinate space."""
    try:
        data = json.loads(pose_json)
    except Exception:
        return pose_json
    frames = data if isinstance(data, list) else [data]
    for frame in frames:
        for person in (frame.get("people") or []) if isinstance(frame, dict) else []:
            body = person.get("pose_keypoints_2d") or []
            for wrist, key in ((4, "hand_right_keypoints_2d"), (7, "hand_left_keypoints_2d")):
                hand = person.get(key) or []
                if len(body) < wrist * 3 + 3 or len(hand) < 3 or body[wrist * 3 + 2] <= 0 or hand[2] <= 0:
                    continue
                dx, dy = body[wrist * 3] - hand[0], body[wrist * 3 + 1] - hand[1]
                if dx * dx + dy * dy < 4:
                    continue
                for i in range(0, len(hand) - 2, 3):
                    if hand[i + 2] > 0:
                        hand[i] += dx
                        hand[i + 1] += dy
    return json.dumps(data)


class OpenPoseStudio:
''')

patch("nodes.py",
      '''        filtered_pose_json = _apply_export_filter(
            pose_json,''',
      '''        pose_json = _spark_attach_hands(pose_json)  # spark-studio: hands follow moved wrists
        filtered_pose_json = _apply_export_filter(
            pose_json,''')

patch("nodes.py",
      """    def IS_CHANGED(s, pose_json, render_body, render_hand, render_face, **kwargs):
        return get_runtime_render_style_fingerprint()""",
      """    def IS_CHANGED(s, pose_json, render_body, render_hand, render_face, **kwargs):
        if not (pose_json and str(pose_json).strip()):
            return float("nan")  # spark-studio: a seed run must execute so the editor receives the pose
        return get_runtime_render_style_fingerprint()""")
