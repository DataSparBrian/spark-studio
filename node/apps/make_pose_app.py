"""Build "Pose Change vN" from ComfyUI's bundled Qwen-Image-Edit-2511 template.
usage: make_pose_app.py <image_qwen_image_edit_2511.json> <out_dir> <version>

Image 1 = the subject photo (identity, clothing, background kept), image 2 = a pose reference (any photo of
someone in the wanted pose). The instruction is prefilled and editable. Output is resized back to the subject
photo's original size. No third-party pose detectors: Qwen-Image-Edit reads the pose from image 2 directly."""
import sys
from applib import Graph

tpl, out_dir, ver = sys.argv[1], sys.argv[2], sys.argv[3]
g = Graph(tpl).flatten(170, drop_inputs={"image3"})
SUBJ, REF, SAVE, POS, TURBO, SAMPLER = 41, 83, 9, 151, 168, 169

src = [l for l in g.links if l[3] == SAVE and l[4] == 0][0]
edit_o, edit_os = src[1], src[2]
g.unlink_target(SAVE, 0)
x, y = g.nodes[SAVE]["pos"]
full = g.add("SolidMask", outputs=[("MASK", "MASK")], widgets=[1.0, 512, 512], pos=(x - 700, y + 300))
comp = g.add("ImageCompositeMasked", inputs=[("destination", "IMAGE", None, None), ("source", "IMAGE", None, None),
                                             ("mask", "MASK", None, None)],
             outputs=[("IMAGE", "IMAGE")], widgets=[0, 0, True], pos=(x - 350, y))
g.link(SUBJ, 0, comp, 0, "IMAGE")      # destination only sets the output size; full mask replaces every pixel
g.link(edit_o, edit_os, comp, 1, "IMAGE")
g.link(full, 0, comp, 2, "MASK")
g.link(comp, 0, SAVE, 0, "IMAGE")

g.widget(SUBJ, 0, "")
g.widget(REF, 0, "")
g.widget(SAVE, 0, "posed/photo")
g.widget(POS, 0, "Change the pose of the person in image 1 to exactly match the pose of the person in image 2. "
                 "Keep the face, identity, hair, body, skin, whatever the person is or is not wearing, lighting and "
                 "background of image 1 unchanged. Do not add or remove anything. Ignore everything else in image 2.")
g.label_widget(SUBJ, "image", "Subject photo (person to re-pose)", "COMBO")
g.label_widget(REF, "image", "Pose reference (photo of the wanted pose)", "COMBO")
g.label_widget(POS, "prompt", "Instruction (edit if needed)", "STRING")
g.label_widget(TURBO, "value", "Fast mode (4 steps)", "BOOLEAN")
g.label_widget(SAMPLER, "seed", "Seed", "INT")
# Fast mode on by default: in the first test (2026-10-14) the 40-step run pulled colour/motion-blur from the
# pose reference into the scene and dropped a backpack; the 4-step run kept the subject scene clean (22 s vs 402 s).
g.widget(TURBO, 0, True)
assert g.nodes[SAMPLER]["widgets_values"][1] == "randomize"
g.save(f"{out_dir}/Pose Change v{ver}.json",
       app_inputs=[(SUBJ, "image"), (REF, "image"), (POS, "prompt"), (TURBO, "value"), (SAMPLER, "seed")],
       app_outputs=[SAVE])
