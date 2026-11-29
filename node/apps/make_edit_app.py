"""Build "Edit Photo vN" from ComfyUI's bundled Qwen-Image-Edit-2511 template.
usage: make_edit_app.py <image_qwen_image_edit_2511.json> <out_dir> <version> [lab]
  lab: "LAB Edit Photo <TAG> vN" - same app + the node's LAB LoRA (strength input), LAB-NC_ outputs; skipped when unset

Changes vs the template: one input image (reference images 2/3 removed), labelled controls, and an optional
mask: the edit is composited back onto the ORIGINAL photo at its original size, either everywhere or only
where the user painted in the Mask Editor ("Only change masked area"), so untouched pixels stay original."""
import sys
from applib import Graph, LAB_IMAGE_LORA, LAB_IMAGE_LORA_TAG, LAB_IMAGE_LORA_LABEL, LAB_IMAGE_LORA_STRENGTH

tpl, out_dir, ver = sys.argv[1], sys.argv[2], sys.argv[3]
lab = sys.argv[4:] == ["lab"]
if lab and not LAB_IMAGE_LORA:
    print(f"{sys.argv[0]}: no STUDIO_LAB_IMAGE_LORA set - LAB LoRA variant not generated"); sys.exit(0)
g = Graph(tpl).flatten(170, drop_inputs={"image2", "image3"})
LOAD, REF2, SAVE, POS, NEG, TURBO, SAMPLER = 41, 83, 9, 151, 149, 168, 169
g.links = [l for l in g.links if REF2 not in (l[1], l[3])]
del g.nodes[REF2]

# where the decoded edit currently enters SaveImage
src = [l for l in g.links if l[3] == SAVE and l[4] == 0][0]
edit_o, edit_os = src[1], src[2]
g.unlink_target(SAVE, 0)

x, y = g.nodes[SAVE]["pos"]
only = g.add("PrimitiveBoolean", inputs=[("value", "BOOLEAN", "value", "Only change masked area")],
             outputs=[("BOOLEAN", "BOOLEAN")], widgets=[False], pos=(x - 700, y + 300), title="Only change masked area")
full = g.add("SolidMask", outputs=[("MASK", "MASK")], widgets=[1.0, 512, 512], pos=(x - 700, y + 450))
sw = g.add("ComfySwitchNode", inputs=[("on_false", "MASK", None, None), ("on_true", "MASK", None, None),
                                      ("switch", "BOOLEAN", "switch", None)],
           outputs=[("output", "MASK")], widgets=[False], pos=(x - 350, y + 300))
comp = g.add("ImageCompositeMasked", inputs=[("destination", "IMAGE", None, None), ("source", "IMAGE", None, None),
                                             ("mask", "MASK", None, None)],
             outputs=[("IMAGE", "IMAGE")], widgets=[0, 0, True], pos=(x - 350, y))
g.link(full, 0, sw, 0, "MASK")
# Feather the painted mask so the composite has no visible seam: grow 8 px, then blur (core nodes only).
grow = g.add("GrowMask", inputs=[("mask", "MASK", None, None)], outputs=[("MASK", "MASK")],
             widgets=[8, True], pos=(x - 1050, y + 600))
m2i = g.add("MaskToImage", inputs=[("mask", "MASK", None, None)], outputs=[("IMAGE", "IMAGE")], pos=(x - 1050, y + 700))
blur = g.add("ImageBlur", inputs=[("image", "IMAGE", None, None)], outputs=[("IMAGE", "IMAGE")],
             widgets=[15, 5.0], pos=(x - 1050, y + 800))
i2m = g.add("ImageToMask", inputs=[("image", "IMAGE", None, None)], outputs=[("MASK", "MASK")],
            widgets=["red"], pos=(x - 1050, y + 900))
g.link(LOAD, 1, grow, 0, "MASK")
g.link(grow, 0, m2i, 0, "MASK")
g.link(m2i, 0, blur, 0, "IMAGE")
g.link(blur, 0, i2m, 0, "IMAGE")
g.link(i2m, 0, sw, 1, "MASK")
g.link(only, 0, sw, 2, "BOOLEAN")
g.link(LOAD, 0, comp, 0, "IMAGE")
g.link(edit_o, edit_os, comp, 1, "IMAGE")
g.link(sw, 0, comp, 2, "MASK")
g.link(comp, 0, SAVE, 0, "IMAGE")

# defaults + labels
g.widget(LOAD, 0, "")
g.widget(POS, 0, "")
g.widget(SAVE, 0, "edited/photo")
g.label_widget(LOAD, "image", "Photo (Mask Editor: paint the area to change)", "COMBO")
g.label_widget(POS, "prompt", "Instruction", "STRING")
g.label_widget(TURBO, "value", "Fast mode (4 steps)", "BOOLEAN")
g.label_widget(SAMPLER, "seed", "Seed", "INT")
assert g.nodes[SAMPLER]["widgets_values"][1] == "randomize"
inputs = [(LOAD, "image"), (POS, "prompt"), (only, "value"), (TURBO, "value"), (SAMPLER, "seed")]
name = f"Edit Photo v{ver}.json"
if lab:
    lo = g.add_model_lora(LAB_IMAGE_LORA, LAB_IMAGE_LORA_STRENGTH, LAB_IMAGE_LORA_LABEL)
    g.widget(SAVE, 0, "edited/LAB-NC_photo")
    inputs.insert(4, (lo, "strength_model"))
    name = f"LAB Edit Photo {LAB_IMAGE_LORA_TAG} v{ver}.json"
g.save(f"{out_dir}/{name}", app_inputs=inputs, app_outputs=[SAVE])
