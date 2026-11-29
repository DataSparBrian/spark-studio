"""Build the Restore Photo App Mode workflow from ComfyUI's bundled SeedVR2 7B template.
Flattens the template subgraph so every app input is a plain top-level widget; sets fidelity-first defaults."""
import json, sys, uuid
src, dst = sys.argv[1], sys.argv[2]
d = json.load(open(src))
sg = d["definitions"]["subgraphs"][0]
SG = 66
top = {n["id"]: n for n in d["nodes"] if n["id"] not in (SG, 72, 65)}  # drop subgraph, note, compare node (App Mode lists its halves as extra outputs)
inner = {n["id"]: n for n in sg["nodes"]}
OFF = 1000
links = [l for l in d["links"] if SG not in (l[1], l[3]) and 65 not in (l[1], l[3])]
for l in sg["links"]:
    lid = l["id"] + OFF
    o, os_, t, ts, ty = l["origin_id"], l["origin_slot"], l["target_id"], l["target_slot"], l["type"]
    if o == -10 and os_ >= 2:  # widget-driven input: drop link, widget value stays on the node
        for i in inner[t]["inputs"]:
            if i.get("link") == l["id"]:
                i["link"] = None
        continue
    if o == -10:  # slot 0 IMAGE / slot 1 MASK come from LoadImage(1)
        o = 1
    if t == -20:
        t, ts = 9, 0
    links.append([lid, o, os_, t, ts, ty])
    if t in inner:
        for i in inner[t]["inputs"]:
            if i.get("link") == l["id"]:
                i["link"] = lid
    if t == 9:
        top[9]["inputs"][0]["link"] = lid
for n in inner.values():  # inner output link ids were renumbered by OFF
    for out in n.get("outputs", []):
        if out.get("links"):
            out["links"] = [x + OFF for x in out["links"]]
lo = top[1]["outputs"]  # LoadImage: drop old links into the subgraph, add the flattened ones
lo[0]["links"] = [x for x in lo[0]["links"] if x != 46] + [l[0] for l in links if l[1] == 1 and l[2] == 0 and l[3] in inner]
lo[1]["links"] = [l[0] for l in links if l[1] == 1 and l[2] == 1]
for n in inner.values():
    n["pos"] = [n["pos"][0], n["pos"][1] + 900]
# fidelity-first defaults
inner[52]["widgets_values"][0] = "seedvr2_7b_fp16.safetensors"
inner[57]["widgets_values"][1] = 2       # upscale x2
inner[59]["widgets_values"][0] = "lab"   # most faithful colour match
inner[54]["widgets_values"][1] = "randomize"  # template ships seed "fixed": Rerun would return the cached result
top[9]["widgets_values"][0] = "restored/photo"
top[9]["outputs"][0]["links"] = []
top[1]["outputs"][0]["links"] = [x for x in top[1]["outputs"][0]["links"] if x != 59]
top[1]["widgets_values"][0] = ""  # no default image; the user picks one
nodes = list(top.values()) + list(inner.values())
d.update(id=str(uuid.uuid4()), nodes=nodes, links=links, definitions={"subgraphs": []},
         last_node_id=max(n["id"] for n in nodes), last_link_id=max(l[0] for l in links))
d["extra"]["linearMode"] = True
d["extra"]["linearData"] = {
    "inputs": [["1", "image"], ["57", "resize_type.multiplier"], ["52", "unet_name"], ["59", "color_correction_method"], ["54", "seed"]],
    "outputs": ["9"]}
json.dump(d, open(dst, "w"), indent=1)
# self-check: links reference real nodes, every input link id exists, every output link id exists
ids = {n["id"] for n in nodes}
lids = {l[0] for l in links}
assert all(l[1] in ids and l[3] in ids for l in links), "dangling link"
for n in nodes:
    for i in n.get("inputs", []):
        assert i.get("link") is None or i["link"] in lids, ("input", n["id"], i)
    for o in n.get("outputs", []):
        assert all(x in lids for x in (o.get("links") or [])), ("output", n["id"], o)
print("ok", len(nodes), "nodes", len(links), "links ->", dst)
