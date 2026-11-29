"""Make the shipped Restore Photo apps from the generated base workflow.
The model is fixed per app (App Mode cannot filter the model dropdown, which lists every model on the box,
including non-SeedVR2 ones that fail). App names carry a version so updated apps never collide with stale browser
copies. Controls get plain-language labels (App Mode shows an input entry's `label`)."""
import json, sys, uuid
from applib import to_scale_by
base, outdir, ver = sys.argv[1], sys.argv[2], sys.argv[3]
variants = {
    f"Restore Photo v{ver}": "seedvr2_7b_fp16.safetensors",
    f"Restore Photo Sharp v{ver}": "seedvr2_7b_sharp_fp16.safetensors",
}
LABELS = {("1", "image", "COMBO"): "Photo",
          ("57", "scale_by", "FLOAT"): "Upscale factor (1 = clean up only)",
          ("59", "color_correction_method", "COMBO"): "Colour match (lab = most faithful)",
          ("54", "seed", "INT"): "Seed"}


def label(nodes, nid, widget, ty, text):
    n = nodes[nid]
    for e in n.setdefault("inputs", []):
        if e.get("widget", {}).get("name") == widget:
            e["label"] = text
            return
    n["inputs"].append({"name": widget, "label": text, "type": ty, "widget": {"name": widget}, "link": None})


for name, unet in variants.items():
    d = json.load(open(base))
    d["id"] = str(uuid.uuid4())
    nodes = {str(n["id"]): n for n in d["nodes"]}
    for n in d["nodes"]:
        if n["type"] == "UNETLoader":
            n["widgets_values"][0] = unet
    to_scale_by(nodes["57"], d["links"])        # static widget -> the App Mode label sticks
    for (nid, w, ty), text in LABELS.items():
        label(nodes, nid, w, ty, text)
    ld = d["extra"]["linearData"]
    ld["inputs"] = [["57", "scale_by"] if i == ["57", "resize_type.multiplier"] else i
                    for i in ld["inputs"] if i != ["52", "unet_name"]]
    assert ["57", "scale_by"] in ld["inputs"]
    assert all(i[1] != "unet_name" for i in ld["inputs"])
    json.dump(d, open(f"{outdir}/{name}.json", "w"), indent=1)
    print("ok", name, unet, [i[1] for i in ld["inputs"]])
