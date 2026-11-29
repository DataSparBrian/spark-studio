"""Unit-check SparkMaskGate against core LoadImage (run INSIDE the container, from /opt/ComfyUI):
    docker exec -i -w /opt/ComfyUI studio-test python3 - [painted.png] < tests/check_mask_gate.py
Expected: placeholder, opaque still, animated GIFs (even transparent ones) -> has_mask False; Mask Editor PNG -> True."""
import sys, importlib.util
sys.argv = [sys.argv[0]] + sys.argv[1:]
import folder_paths
folder_paths.set_input_directory("/scratch/input")
import nodes
spec = importlib.util.spec_from_file_location("spark_gif", "/opt/ComfyUI/custom_nodes/spark_gif/__init__.py")
sg = importlib.util.module_from_spec(spec); spec.loader.exec_module(sg)
gate = sg.SparkMaskGate()
cases = ["no-mask.png", "test_eggs.png", "test_anim.gif", "test_alpha.gif", "test_anim_mask.png"] + sys.argv[1:]
ok = True
for f in cases:
    img, m = nodes.LoadImage().load_image(f)
    keep, has = gate.run(img, m)
    want = f.startswith("clipspace") or f.endswith("_mask.png")
    ok &= (has == want)
    print(f"{f:50s} frames={img.shape[0]} has_mask={has} keep_mean={float(keep.mean()):.3f} {'OK' if has == want else 'FAIL'}")
print("ALL OK" if ok else "FAILURES")
