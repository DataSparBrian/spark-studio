"""Helpers to turn a bundled ComfyUI template (one subgraph) into a flat App Mode workflow.

Graph model (LiteGraph UI format): node["inputs"][i] / node["outputs"][j] are sockets; a link is
[id, origin_id, origin_slot, target_id, target_slot, type]. Slots index those lists. After any edit we rebuild
every socket's link fields from the link table (relink), so callers only manage the link table.
"""
import copy, json, uuid

NOTE_TYPES = {"MarkdownNote", "Note"}


def to_scale_by(node, links):
    """Swap a ResizeImageMaskNode for core ImageScaleBy, in place. ResizeImageMaskNode's factor is a DynamicCombo
    sub-widget ("resize_type.multiplier") that the frontend rebuilds on load, discarding our App Mode label;
    ImageScaleBy's widgets are static, so labels stick. Same slot 0 in/out, so links keep their slots.
    Works on raw workflow JSON and on Graph (links = [id, from, from_slot, to, to_slot, type])."""
    assert node["type"] == "ResizeImageMaskNode", node["type"]
    mode, factor, method = node["widgets_values"][:3]
    assert mode == "scale by multiplier", mode
    in_link = next((e.get("link") for e in node.get("inputs", []) if e["name"] == "input"), None)
    node.update(type="ImageScaleBy", widgets_values=[method, factor],
                inputs=[{"name": "image", "type": "IMAGE", "link": in_link}],
                properties={"Node name for S&R": "ImageScaleBy", "cnr_id": "comfy-core"})
    node["outputs"] = [{"name": "IMAGE", "type": "IMAGE", "links": node["outputs"][0].get("links") or []}]
    for l in links:
        if l[3] == node["id"] or l[1] == node["id"]:
            l[5] = "IMAGE"


# Optional LAB LoRAs come from the node's settings (node.env, exported by deploy.sh), never from the code. A LoRA lives
# in models-lab, so only `studio-up.sh --lab` can load it. Unset = the LoRA variants/inputs are not generated.
#   STUDIO_LAB_IMAGE_LORA          file for the LAB Edit Photo / Pose by Skeleton variants (e.g. lora-0001.safetensors)
#   STUDIO_LAB_IMAGE_LORA_TAG      word in those apps' names: "LAB Edit Photo <TAG> vN" (default "LoRA")
#   STUDIO_LAB_IMAGE_LORA_LABEL    its strength input's label;  STUDIO_LAB_IMAGE_LORA_STRENGTH  default strength (0.7)
#   STUDIO_LAB_VIDEO_LORAS         "high-noise.safetensors low-noise.safetensors" pair for the Wan 2.2 LAB video apps
#   STUDIO_LAB_VIDEO_LORA_LABEL    its strength input's label (default 0 = off)
import os as _os
LAB_IMAGE_LORA = _os.environ.get("STUDIO_LAB_IMAGE_LORA", "")
LAB_IMAGE_LORA_TAG = _os.environ.get("STUDIO_LAB_IMAGE_LORA_TAG", "") or "LoRA"
LAB_IMAGE_LORA_LABEL = _os.environ.get("STUDIO_LAB_IMAGE_LORA_LABEL", "") or "LAB LoRA strength (0 = off, 0.7 default)"
LAB_IMAGE_LORA_STRENGTH = float(_os.environ.get("STUDIO_LAB_IMAGE_LORA_STRENGTH", "") or 0.7)
LAB_VIDEO_LORAS = tuple(_os.environ.get("STUDIO_LAB_VIDEO_LORAS", "").split())
LAB_VIDEO_LORA_LABEL = _os.environ.get("STUDIO_LAB_VIDEO_LORA_LABEL", "") or "LAB LoRA strength (0 = off)"
assert len(LAB_VIDEO_LORAS) in (0, 2), "STUDIO_LAB_VIDEO_LORAS needs exactly two files: high-noise low-noise"


class Graph:
    def __init__(self, template_path):
        self.d = json.load(open(template_path))
        self.nodes = {n["id"]: n for n in self.d["nodes"] if n["type"] not in NOTE_TYPES}
        self.links = [list(l[:6]) for l in self.d["links"] if l[1] in self.nodes and l[3] in self.nodes]
        self._next_link = max([l[0] for l in self.links] + [0]) + 1

    # ---------- flatten ----------
    def flatten(self, sg_node_id, drop_inputs=(), output_to=None):
        """Inline subgraph instance `sg_node_id` (works for nested subgraphs: flatten the outer instance first, then
        the inner one). `drop_inputs`: subgraph input names whose external link is dropped (e.g. an unused reference
        image). `output_to`: (node_id, slot) to receive subgraph output 0 instead of the original target(s)."""
        inst = self.nodes.pop(sg_node_id)
        sg = next(s for s in self.d["definitions"]["subgraphs"] if s["id"] == inst["type"])
        sg_in = [i["name"] for i in sg["inputs"]]
        sg_out = [o["name"] for o in sg["outputs"]]
        inst_in = [i["name"] for i in inst.get("inputs", [])]       # instance slot order may differ from the
        inst_out = [o["name"] for o in inst.get("outputs", [])]     # definition's: map by name
        inner = {n["id"]: n for n in sg["nodes"] if n["type"] not in NOTE_TYPES}
        assert not set(self.nodes) & set(inner), ("node id clash", set(self.nodes) & set(inner))
        ext_src, ext_dst, keep = {}, {}, []
        for l in self.links:
            lid, o, os_, t, ts, ty = l
            if t == sg_node_id:
                ext_src[sg_in.index(inst_in[ts])] = (o, os_)
            elif o == sg_node_id:
                ext_dst.setdefault(sg_out.index(inst_out[os_]), []).append((t, ts))
            else:
                keep.append(l)
        self.links = keep
        if output_to:
            ext_dst = {0: [output_to]}
        self.nodes.update(inner)
        for l in sg["links"]:
            o, os_, t, ts, ty = l["origin_id"], l["origin_slot"], l["target_id"], l["target_slot"], l["type"]
            if (o != -10 and o not in inner) or (t != -20 and t not in inner):
                continue  # link to/from a dropped note
            if o == -10:
                if os_ not in ext_src or sg_in[os_] in drop_inputs:
                    continue  # widget-driven or dropped input: inner widget value stays in force
                o, os_ = ext_src[os_]
            if t == -20:
                for tt, tts in ext_dst.get(ts, []):
                    self.link(o, os_, tt, tts, ty)
                continue
            self.link(o, os_, t, ts, ty)
        for n in inner.values():
            n["pos"] = [n["pos"][0], n["pos"][1] + 900]
        return self

    def merge(self, other):
        """Copy every node and link of `other` (an already-flattened Graph) into this graph under new ids.
        Returns {old id: new id} so callers can wire the two halves together. `other` is left unchanged."""
        base = max(self.nodes) + 100
        ids = {old: base + i for i, old in enumerate(sorted(other.nodes))}
        for old, n in other.nodes.items():
            n = copy.deepcopy(n)
            n["id"] = ids[old]
            n["pos"] = [n["pos"][0], n["pos"][1] + 2000]
            self.nodes[ids[old]] = n
        for lid, o, os_, t, ts, ty in other.links:
            self.link(ids[o], os_, ids[t], ts, ty)
        return ids

    def drop(self, *nids):
        """Remove nodes and every link touching them."""
        for n in nids:
            self.links = [l for l in self.links if n not in (l[1], l[3])]
            self.nodes.pop(n)

    # ---------- editing ----------
    def link(self, o, os_, t, ts, ty):
        self.links.append([self._next_link, o, os_, t, ts, ty])
        self._next_link += 1

    def unlink_target(self, t, ts):
        self.links = [l for l in self.links if not (l[3] == t and l[4] == ts)]

    def add(self, type_, inputs=(), outputs=(), widgets=(), pos=(0, 0), title=None):
        """inputs: (name, type, widget_name_or_None, label_or_None); outputs: (name, type)."""
        nid = max(self.nodes) + 1
        n = {"id": nid, "type": type_, "pos": list(pos), "size": [300, 120], "flags": {}, "order": 0, "mode": 0,
             "inputs": [], "outputs": [{"name": a, "type": b, "links": []} for a, b in outputs],
             "properties": {"Node name for S&R": type_, "cnr_id": "comfy-core"}, "widgets_values": list(widgets)}
        for name, ty, widget, label in inputs:
            e = {"name": name, "type": ty, "link": None}
            if widget:
                e["widget"] = {"name": widget}
            if label:
                e["label"] = label
            n["inputs"].append(e)
        if title:
            n["title"] = title
        self.nodes[nid] = n
        return nid

    def clone(self, nid, dy=0):
        """Copy node `nid` (widgets, inputs, outputs, title) under a new id with no links; returns the new id."""
        n = copy.deepcopy(self.nodes[nid])
        new = max(self.nodes) + 1
        n["id"] = new
        n["pos"] = [n["pos"][0], n["pos"][1] + dy]
        for e in n.get("inputs", []):
            e["link"] = None
        for o in n.get("outputs", []):
            o["links"] = []
        self.nodes[new] = n
        return new

    def add_model_lora(self, lora, strength, label):
        """Insert LoraLoaderModelOnly right after the (single) UNETLoader, ahead of every consumer, so the LoRA applies
        in both Fast and Quality paths. Returns the new node id (its strength widget is labelled for App Mode)."""
        unets = [i for i, n in self.nodes.items() if n["type"] == "UNETLoader"]
        assert len(unets) == 1, ("expected one UNETLoader", unets)
        u = unets[0]
        x, y = self.nodes[u]["pos"]
        lo = self.add("LoraLoaderModelOnly", inputs=[("model", "MODEL", None, None),
                                                     ("strength_model", "FLOAT", "strength_model", label)],
                      outputs=[("MODEL", "MODEL")], widgets=[lora, strength], pos=(x, y + 160), title=label)
        for l in self.links:
            if l[1] == u and l[2] == 0:
                l[1], l[2] = lo, 0
        self.link(u, 0, lo, 0, "MODEL")
        return lo

    def label_widget(self, nid, widget, label, ty):
        """Give a widget a display label (App Mode shows it) by adding/patching its input entry."""
        n = self.nodes[nid]
        for e in n["inputs"]:
            if e.get("widget", {}).get("name") == widget:
                e["label"] = label
                return
        n["inputs"].append({"name": widget, "label": label, "type": ty, "widget": {"name": widget}, "link": None})

    def widget(self, nid, index, value):
        self.nodes[nid]["widgets_values"][index] = value

    # ---------- output ----------
    def relink(self):
        for n in self.nodes.values():
            for e in n.get("inputs", []):
                e["link"] = None
            for o in n.get("outputs", []):
                o["links"] = []
        for lid, o, os_, t, ts, ty in self.links:
            self.nodes[t]["inputs"][ts]["link"] = lid
            self.nodes[o]["outputs"][os_]["links"].append(lid)

    def check(self):
        ids = set(self.nodes)
        seen = set()
        for lid, o, os_, t, ts, ty in self.links:
            assert o in ids and t in ids, ("dangling", lid, o, t)
            assert (t, ts) not in seen, ("two links into one input", t, ts)
            seen.add((t, ts))
            assert ts < len(self.nodes[t]["inputs"]), ("bad target slot", t, ts)
            assert os_ < len(self.nodes[o]["outputs"]), ("bad origin slot", o, os_)

    def save(self, path, app_inputs, app_outputs):
        self.relink()
        self.check()
        for nid, w in app_inputs:
            assert nid in self.nodes, ("app input on missing node", nid)
        d = self.d
        d.update(id=str(uuid.uuid4()), nodes=list(self.nodes.values()), links=self.links,
                 definitions={"subgraphs": []}, groups=[],
                 last_node_id=max(self.nodes), last_link_id=max(l[0] for l in self.links))
        d.setdefault("extra", {})
        d["extra"]["linearMode"] = True
        d["extra"]["linearData"] = {"inputs": [[str(n), w] for n, w in app_inputs],
                                    "outputs": [str(n) for n in app_outputs]}
        json.dump(d, open(path, "w"), indent=1)
        print("ok", path, len(self.nodes), "nodes", len(self.links), "links")
