"""Build "Pose by Skeleton vN" from ComfyUI's bundled Qwen-Image-Edit-2511 template.
usage: make_pose_skeleton_app.py <image_qwen_image_edit_2511.json> <out_dir> <version> [lab]
  lab: "LAB Pose by Skeleton <TAG> vN" - same app + the node's LAB LoRA, LAB-NC_ outputs; skipped when unset

  photo -> DWPose (reads the person's skeleton) -> OpenPose Studio editor (drag joints) -> skeleton image
  photo + skeleton -> Qwen-Image-Edit-2511 (image 1 = person, image 2 = OpenPose skeleton) -> posed photo

Run 1 on a photo reads its pose into the editor and stops (no generation). Click the skeleton, drag joints, Apply,
Run again to generate. A different photo is read again automatically. Needs the patched third-party nodes in the
image (build/third-party-nodes.sh). Tested 2026-10-15: 2511 follows OpenPose skeletons in Fast mode."""
import sys
from applib import Graph, LAB_IMAGE_LORA, LAB_IMAGE_LORA_TAG, LAB_IMAGE_LORA_LABEL, LAB_IMAGE_LORA_STRENGTH

tpl, out_dir, ver = sys.argv[1], sys.argv[2], sys.argv[3]
lab = sys.argv[4:] == ["lab"]
if lab and not LAB_IMAGE_LORA:
    print(f"{sys.argv[0]}: no STUDIO_LAB_IMAGE_LORA set - LAB LoRA variant not generated"); sys.exit(0)
g = Graph(tpl).flatten(170, drop_inputs={"image3"})
SUBJ, REF, SAVE, POS, TURBO, SAMPLER = 41, 83, 9, 151, 168, 169

# output back at the subject photo's size (same as Pose Change)
src = [l for l in g.links if l[3] == SAVE and l[4] == 0][0]
edit_o, edit_os = src[1], src[2]
g.unlink_target(SAVE, 0)
x, y = g.nodes[SAVE]["pos"]
full = g.add("SolidMask", outputs=[("MASK", "MASK")], widgets=[1.0, 512, 512], pos=(x - 700, y + 300))
comp = g.add("ImageCompositeMasked", inputs=[("destination", "IMAGE", None, None), ("source", "IMAGE", None, None),
                                             ("mask", "MASK", None, None)],
             outputs=[("IMAGE", "IMAGE")], widgets=[0, 0, True], pos=(x - 350, y))
g.link(SUBJ, 0, comp, 0, "IMAGE")
g.link(edit_o, edit_os, comp, 1, "IMAGE")
g.link(full, 0, comp, 2, "MASK")
g.link(comp, 0, SAVE, 0, "IMAGE")

# image 2: the reference-photo loader becomes DWPose -> OpenPose Studio editor
rx, ry = g.nodes[REF]["pos"]
dw = g.add("DWPreprocessor", inputs=[("image", "IMAGE", None, None)],
           outputs=[("IMAGE", "IMAGE"), ("POSE_KEYPOINT", "POSE_KEYPOINT")],
           # hands on (editable in the editor); face off (face points can't be edited, so after moving the head
           # they would contradict it); TorchScript models = GPU, no onnxruntime
           widgets=["enable", "enable", "disable", 512, "yolox_l.torchscript.pt",
                    "dw-ll_ucoco_384_bs5.torchscript.pt", "disable"],
           pos=(rx - 400, ry), title="Read the pose (DWPose)")
g.nodes[dw]["properties"] = {"Node name for S&R": "DWPreprocessor", "cnr_id": "comfyui_controlnet_aux"}
ops = g.add("OpenPoseStudio", inputs=[("pose_keypoint", "POSE_KEYPOINT", None, None),
                                      ("areas", "CONDITIONING_AREAS", None, None),
                                      ("source_image", "IMAGE", None, None)],
            outputs=[("IMAGE", "IMAGE"), ("JSON", "STRING"), ("KPS", "POSE_KEYPOINT")],
            widgets=["", True, True, False], pos=(rx, ry), title="Pose editor (click the skeleton)")
g.nodes[ops]["properties"] = {"Node name for S&R": "OpenPoseStudio", "cnr_id": "comfyui-openpose-studio"}
g.link(SUBJ, 0, dw, 0, "IMAGE")
g.link(dw, 1, ops, 0, "POSE_KEYPOINT")
g.link(SUBJ, 0, ops, 2, "IMAGE")   # patched input: re-read the pose only when the photo itself changes
for l in [l for l in g.links if l[1] == REF and l[2] == 0]:
    g.unlink_target(l[3], l[4])
    g.link(ops, 0, l[3], l[4], "IMAGE")
g.links = [l for l in g.links if REF not in (l[1], l[3])]
del g.nodes[REF]

g.widget(SUBJ, 0, "")
g.widget(SAVE, 0, "posed/photo")
# The instruction must SAY what changes. Tested 2026-10-15 (runner, both arms raised in the skeleton, seed 1234):
# generic "match the skeleton" -> arms ignored; "Raise both arms ... as the skeleton shows" -> arms raised.
# So: "What to change" (user) + ", " + fixed rules, joined by core StringConcatenate into the encoder's prompt.
# No "clothing" in the rules (2026-10-16): naming it nudged the model to dress nude figures in art pieces.
RULES = ("exactly as the OpenPose skeleton in image 2 (the coloured stick figure) shows. Keep everything else - "
         "face, identity, hair, body, skin, whatever the person is or is not wearing, lighting and background - "
         "exactly as in image 1. Do not add or remove anything. Do not draw the skeleton.")
cat = g.add("StringConcatenate", inputs=[("string_a", "STRING", "string_a", None), ("string_b", "STRING", "string_b", None),
                                         ("delimiter", "STRING", "delimiter", None)],
            outputs=[("STRING", "STRING")], widgets=["", RULES, ", "],
            pos=(g.nodes[POS]["pos"][0] - 450, g.nodes[POS]["pos"][1]), title="Instruction")
g.label_widget(POS, "prompt", "prompt", "STRING")                     # make sure the widget has an input socket
slot = next(i for i, e in enumerate(g.nodes[POS]["inputs"]) if e.get("widget", {}).get("name") == "prompt")
g.link(cat, 0, POS, slot, "STRING")
g.label_widget(SUBJ, "image", "Photo (Run once to read the pose)", "COMBO")
g.label_widget(ops, "preview", "Pose: click to drag joints, Apply, then Run", "IMAGE")
g.label_widget(ops, "pose_json", "Pose data (clear it to re-read the photo)", "STRING")
g.label_widget(cat, "string_a", "1. Describe the movement (required), e.g. 'Raise both arms above the head'", "STRING")
g.label_widget(cat, "string_b", "2. Rules (leave as is)", "STRING")
g.label_widget(TURBO, "value", "Fast mode (4 steps)", "BOOLEAN")
g.label_widget(SAMPLER, "seed", "Seed", "INT")
g.widget(TURBO, 0, True)   # Fast followed all three test skeletons (arms up, seated, T-pose) in ~25 s
assert g.nodes[SAMPLER]["widgets_values"][1] == "randomize"
# Extend canvas (2026-10-16): room for limbs that were cropped out of the photo.
#   photo -> SparkPadEdges (first-party: edge pixels repeated + blurred, + outpaint mask) -> FILL pass = a clone of
#   the edit chain (fixed seed, latent noise mask = new area only, prompt = fill rules + the user's optional
#   'what to show there') -> BASE. BASE feeds DWPose, the pose edit and the final composite, so the editor shows the
#   outpainted body (DWPose finds the new limbs) on the bigger canvas. No padding -> a lazy If/Else skips the fill.
#   Tested on a waist-up crop: flat grey stayed a grey band above the head (and once grew a second head); one pass
#   with a 'fill the grey bands' rule kept the bands and added bands to UNpadded photos; an unmasked fill pass
#   zoomed out instead of filling; sharp repeated pixels turned forearms into sleeves. Hence this design.
#   The editor's 'same photo?' key hashes the PADDED photo (deterministic), not the fill result, so a re-run fill
#   (cache evicted) never discards pose edits.
for nid, ty in {160: "FluxKontextImageScale", 149: "TextEncodeQwenImageEditPlus", 151: "TextEncodeQwenImageEditPlus",
                147: "FluxKontextMultiReferenceLatentMethod", 148: "FluxKontextMultiReferenceLatentMethod",
                156: "VAEEncode", 158: "VAEDecode", 162: "CLIPLoader", 146: "VAELoader", 163: "ComfySwitchNode",
                164: "ComfySwitchNode", 167: "ComfySwitchNode"}.items():
    assert g.nodes[nid]["type"] == ty, (nid, g.nodes[nid]["type"], ty)
sx, sy = g.nodes[SUBJ]["pos"]
EXT = [("left", "Extend canvas left (px)"), ("top", "Extend canvas top (px)"), ("right", "Extend canvas right (px)"),
       ("bottom", "Extend canvas bottom (px) - set these before the first Run; 0 everywhere = off")]
pad = g.add("SparkPadEdges", inputs=[("image", "IMAGE", None, None)] + [(w, "INT", w, None) for w, _ in EXT],
            outputs=[("IMAGE", "IMAGE"), ("MASK", "MASK")], widgets=[0, 0, 0, 0, 24], pos=(sx + 350, sy),
            title="Extend canvas")
g.nodes[pad]["properties"] = {"Node name for S&R": "SparkPadEdges"}
anyp = g.add("ComfyMathExpression", inputs=[(f"values.{c}", "FLOAT,INT,BOOLEAN", None, None) for c in "abcd"] +
             [("expression", "STRING", "expression", None)],
             outputs=[("FLOAT", "FLOAT"), ("INT", "INT"), ("BOOL", "BOOLEAN")], widgets=["a + b + c + d > 0"],
             pos=(sx + 350, sy + 250), title="Canvas extended?")
prims = []
for k, (w, label) in enumerate(EXT):
    p = g.add("PrimitiveInt", inputs=[("value", "INT", "value", label)], outputs=[("INT", "INT")], widgets=[0, "fixed"],
              pos=(sx, sy + 300 + 110 * k), title=label)
    g.link(p, 0, pad, 1 + k, "INT")
    g.link(p, 0, anyp, k, "INT")
    prims.append(p)
g.link(SUBJ, 0, pad, 0, "IMAGE")
# the fill pass: clone the edit chain, keep the shared loaders / model / steps / cfg switches
FILL = ("The stretched, smeared bands along the edges are placeholders for missing parts of the photo. Repaint them "
        "completely by extending the photo naturally: continue the person's body and whatever they are or are not "
        "wearing, and the background, lighting and floor.")
cl = {}
for nid in (160, 149, 151, 147, 148, 156, 169, 158):
    cl[nid] = g.clone(nid, dy=-1400)
inner = [l for l in g.links if l[1] in cl and l[3] in cl]
for l in g.links[:]:
    o, os_, t, ts, ty = l[1:]
    if t in cl and (o in cl or o in (162, 146, 163, 164, 167)):
        g.link(cl.get(o, o), os_, cl[t], ts, ty)
g.link(pad, 0, cl[160], 0, "IMAGE")
# Outpaint, not re-edit: only the padded area is denoised (the pad node's feathered MASK as a latent noise mask).
# Tested 2026-10-16: an unmasked fill pass "zoomed out" (shrank the person, added legs) instead of filling the top.
lat = [l for l in g.links if l[3] == cl[169] and g.nodes[cl[169]]["inputs"][l[4]]["name"] == "latent_image"][0]
nm = g.add("SetLatentNoiseMask", inputs=[("samples", "LATENT", None, None), ("mask", "MASK", None, None)],
           outputs=[("LATENT", "LATENT")], pos=(sx + 350, sy - 1100), title="Only fill the extension")
g.link(lat[1], lat[2], nm, 0, "LATENT"); g.link(pad, 1, nm, 1, "MASK")
lat[1], lat[2] = nm, 0
# What fills the new area is the user's call (a cropped body could continue in anything): optional sentence appended.
fcat = g.add("StringConcatenate", inputs=[("string_a", "STRING", "string_a", None), ("string_b", "STRING", "string_b", None),
                                          ("delimiter", "STRING", "delimiter", None)],
             outputs=[("STRING", "STRING")], widgets=[FILL, "", " "], pos=(sx + 350, sy - 1600),
             title="Fill instruction")
g.label_widget(fcat, "string_b", "Extended area: what to show there (optional), e.g. 'his legs in blue jeans and white sneakers'", "STRING")
g.label_widget(cl[151], "prompt", "prompt", "STRING")
fslot = next(i for i, e in enumerate(g.nodes[cl[151]]["inputs"]) if e.get("widget", {}).get("name") == "prompt")
g.link(fcat, 0, cl[151], fslot, "STRING")
g.nodes[cl[151]]["title"] = "Fill the extended canvas"
g.widget(cl[169], 0, 20261016); g.widget(cl[169], 1, "fixed")
fit = g.add("ImageCompositeMasked", inputs=[("destination", "IMAGE", None, None), ("source", "IMAGE", None, None)],
            outputs=[("IMAGE", "IMAGE")], widgets=[0, 0, True], pos=(sx + 700, sy - 1400), title="Filled (photo size)")
g.link(pad, 0, fit, 0, "IMAGE"); g.link(cl[158], 0, fit, 1, "IMAGE")
base = g.add("ComfySwitchNode", inputs=[("on_false", "IMAGE", None, None), ("on_true", "IMAGE", None, None),
                                        ("switch", "BOOLEAN", "switch", None)],
             outputs=[("output", "IMAGE")], widgets=[False], pos=(sx + 700, sy + 250), title="Photo or filled canvas")
g.link(SUBJ, 0, base, 0, "IMAGE"); g.link(fit, 0, base, 1, "IMAGE"); g.link(anyp, 2, base, 2, "BOOLEAN")
for l in g.links:   # every original consumer of the photo now reads BASE - except the editor's seed key (PADDED)
    if l[1] == SUBJ and l[2] == 0 and l[3] not in (pad, base):
        l[1] = pad if (l[3] == ops and l[4] == 2) else base
inputs = [(SUBJ, "image")] + [(p, "value") for p in prims] + [(fcat, "string_b"), (ops, "preview"), (cat, "string_a"), (TURBO, "value"),
                                                              (SAMPLER, "seed"), (cat, "string_b"), (ops, "pose_json")]
name = f"Pose by Skeleton v{ver}.json"
if lab:
    lo = g.add_model_lora(LAB_IMAGE_LORA, LAB_IMAGE_LORA_STRENGTH, LAB_IMAGE_LORA_LABEL)
    g.widget(SAVE, 0, "posed/LAB-NC_photo")
    inputs.insert(inputs.index((SAMPLER, "seed")), (lo, "strength_model"))
    name = f"LAB Pose by Skeleton {LAB_IMAGE_LORA_TAG} v{ver}.json"
g.save(f"{out_dir}/{name}", app_inputs=inputs, app_outputs=[SAVE])
