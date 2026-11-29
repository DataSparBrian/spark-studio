"""Build "LAB Edit Photo NON-COMMERCIAL vN" from ComfyUI's bundled Qwen-Image 2.1 image-edit template.
usage: make_lab_edit_app.py <image_qwen_image_2_1_image_edit.json> <out_dir> <version>

LAB lane only (Qwen Research License = non-commercial): written to workflows-lab/, visible only in
`studio-up.sh --lab`, outputs prefixed LAB-NC_. One photo + instruction + seed; the 9B prompt-enhancer path and the
second reference image are removed (smaller download, simpler app)."""
import sys
from applib import Graph

tpl, out_dir, ver = sys.argv[1], sys.argv[2], sys.argv[3]
g = Graph(tpl).flatten(459, drop_inputs={"images.image_2"})
LOAD, SECOND, COMPARE, SAVE, ENC, SAMPLER = 470, 475, 472, 461, 474, 458
PE = [484, 480, 500, 477, 479, 485]                     # prompt-enhancer LLM path
for n in PE + [SECOND, COMPARE]:
    g.links = [l for l in g.links if n not in (l[1], l[3])]
    g.nodes.pop(n, None)
g.widget(LOAD, 0, "")
g.widget(ENC, 0, "")
g.widget(SAVE, 0, "edited/LAB-NC_photo")
g.label_widget(LOAD, "image", "Photo (LAB - non-commercial model, not for client work)", "COMBO")
g.label_widget(ENC, "prompt", "Instruction", "STRING")
g.label_widget(SAMPLER, "seed", "Seed", "INT")
assert g.nodes[SAMPLER]["widgets_values"][1] == "randomize"
g.save(f"{out_dir}/LAB Edit Photo NON-COMMERCIAL v{ver}.json",
       app_inputs=[(LOAD, "image"), (ENC, "prompt"), (SAMPLER, "seed")], app_outputs=[SAVE])
