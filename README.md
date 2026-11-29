# spark-studio

**A private, zero-data-retention photo, GIF and video studio for the NVIDIA DGX Spark.** It runs upstream
[ComfyUI](https://github.com/Comfy-Org/ComfyUI) in *App Mode*, so each tool opens as a simple form (pick a photo,
type what to change, press Run) instead of a node graph. Every job's uploads, outputs, previews and history live
only in RAM. Stop the studio and they're gone.

Built for client work sold as work for hire, where no image, thumbnail, prompt or job record may be left behind.

- **Ready-made apps:** restore old photos, edit photos by instruction (with an optional painted mask), re-pose a
  person by dragging a stick figure, sharpen and edit animated GIFs frame by frame, and (in the LAB lane) photo-to-
  and text-to-video.
- **Nothing on disk:** read-only container, job data in RAM `tmpfs`, an in-memory database, no image metadata, no
  previews, no container logs, no outbound requests from the page.
- **Two lanes:** the *commercial* studio uses only models whose licenses allow client work; the *LAB* studio adds
  non-commercial and experimental models for personal use, clearly labelled (`LAB …` apps, `LAB-NC_*` outputs).
- **Reproducible:** base image pinned by digest, ComfyUI by commit, Python packages by a frozen constraints file,
  every model by repo + revision + SHA-256. One script deploys, one script removes everything.
- **One-tap control:** double-click launchers for macOS and a Stream Deck plugin (start, stop, purge, status per node).

## How it works

```mermaid
flowchart LR
  subgraph Mac["Your computer"]
    B["Incognito browser<br/>http://127.0.0.1:18188"]
  end
  subgraph Node["DGX Spark node"]
    subgraph C["studio container (read-only root)"]
      UI["ComfyUI + App Mode<br/>listens only on 127.0.0.1:8188"]
      RAM["RAM tmpfs /scratch<br/>uploads, outputs, temp, history"]
    end
    M["~/studio/models (read-only)<br/>models-lab for LAB sessions"]
  end
  B -- "SSH tunnel" --> UI
  UI --- RAM
  M -- "read-only mount" --> UI
```

The commercial studio is reachable only through an SSH tunnel. A LAB session can optionally also be published on
addresses you choose (for example the node's Tailscale address) - see [Node settings](#node-settings).

## Requirements

| Need | Details |
|---|---|
| **NVIDIA DGX Spark** (GB10, aarch64) | `deploy.sh` checks for it. 128 GB unified memory: run one memory-hungry service at a time |
| Docker + NVIDIA Container Toolkit | As shipped on DGX OS |
| Disk | ~102 GB for the commercial models, ~112 GB more for the LAB models |
| NVIDIA NGC base image | `nvcr.io/nvidia/pytorch:26.09-py3`, pulled at build; you accept NVIDIA's container terms |
| Hugging Face read token | Only for gated LAB models (LTX-2.5): `~/.cache/huggingface/token` on the node, mode 600 |
| A computer with SSH | Any OS. The launchers and Stream Deck plugin are macOS-only conveniences |

## Quick start

Replace `<node>` with your Spark's SSH name.

```bash
git clone https://github.com/DataSparBrian/spark-studio.git && cd spark-studio

# 1. Copy the node code and deploy: builds the image, downloads + verifies the models, generates the apps
rsync -a --delete --exclude '*.bak*' node/ <node>:spark-studio/
ssh <node> spark-studio/deploy.sh --verify          # add --lab for the LAB models and apps

# 2. Start the studio, open a tunnel, open the page
ssh <node> studio/studio-up.sh                      # or: studio/studio-up.sh --lab
ssh -f -N -o ExitOnForwardFailure=yes -L 18188:127.0.0.1:8188 <node>
open -na "Google Chrome" --args --incognito http://127.0.0.1:18188   # any private window works
```

Pick an app in the **Workflows** panel. The first deploy downloads every model; re-running `deploy.sh` only fetches
what is missing, so it doubles as "repair". It is safe to run again at any time.

## Everyday use

| Do | Command on the node | What happens |
|---|---|---|
| Start | `studio/studio-up.sh` (`--lab` for LAB) | Refuses if the other profile is running, or if an LLM server holds the memory |
| Purge | `studio/studio-purge.sh` | Erases uploads, outputs, history and caches; the studio stays up |
| Stop | `studio/studio-down.sh` | Removes the container, and every byte of job data with it |
| Status | `studio/status.sh` | One line of JSON: profile, LLM server state, free memory |

The studio also stops itself at 03:00 every night (cron). **After a job, close all private windows:** the browser
keeps workflow drafts and viewed images, and no server-side purge can reach them.

### macOS launchers and Stream Deck

- `mac/*.command`: double-click to start (opens the tunnel and a fresh incognito window), purge (type `PURGE`) or
  stop (type `STOP`). Tell them your node's SSH name once:
  `mkdir -p ~/.config/spark-studio && echo 'SPARK_STUDIO_NODE=<node>' > ~/.config/spark-studio/mac.env`.
- `mac/streamdeck/`: the **Spark Deck** plugin. Studio and LAB keys for up to two nodes, plus two LLM-model keys.
  Each key polls its node every 5 s: filled = on, dashed amber = starting, grey = blocked by the other side (it says
  why), red = failed or unreachable, *SET UP* = not configured yet. Tap to start; tap twice to stop. Tell it your
  nodes by copying [`streamdeck.example.json`](mac/streamdeck/streamdeck.example.json) to
  `~/.config/spark-studio/streamdeck.json` (node SSH names; LLM variants from your `VLLM_VARIANTS`), then build and
  install it, and restart the plugin after any config change:

  ```bash
  cd mac/streamdeck && npm install --include=dev && npm run build && npm test
  npx streamdeck pack com.brianeiler.sparkdeck.sdPlugin -o dist -f && open dist/*.streamDeckPlugin
  ```

## The apps

Each app carries a version (`Restore Photo v4`). Always open the newest: browsers keep stale copies of workflows
you opened before, and the version bump is how a changed app gets past that.

**Commercial studio** (models licensed Apache-2.0, plus SAM 3.1 under its own license):

| App | What it does | Model | Typical time* |
|---|---|---|---|
| Restore Photo / Sharp | Old, grainy or fuzzy photo to clean, optionally enlarged; keeps the subject | SeedVR2 7B | 3-10 s |
| Edit Photo | Change a photo by instruction; an optional painted mask keeps everything else original | Qwen-Image-Edit-2511 | 15-25 s fast mode |
| Pose by Skeleton | Re-pose a person by dragging a stick figure and saying what changes | Qwen-Image-Edit-2511 + DWPose | ~25 s fast mode |
| Pose Change | Re-pose from a reference photo (less precise; prefer Pose by Skeleton) | Qwen-Image-Edit-2511 | ~20 s fast mode |
| GIF Clarity | Restore/upscale every frame; optional painted area; keeps timing, loop, transparency | SeedVR2 7B | ~30 s |
| GIF Edit by text | Repaint "what to change" on every frame, following the motion | SAM 3.1 + Wan 2.1 VACE 14B | ~30 s fast mode |
| GIF Edit by painted area | Repaint a painted area on every frame | Wan 2.1 VACE 14B | 10-30 s fast mode |

**LAB studio** (everything above, plus personal-use apps; never for client work):

| App | What it does | Model |
|---|---|---|
| LAB Edit Photo NON-COMMERCIAL | Higher-quality instruction edit | Qwen-Image 2.1 (research license) |
| LAB Photo to Video / Text to Video FP8 | Photo as first frame (or a description) to a silent mp4, optional upscale | Wan 2.2 14B |
| LAB Photo to Video / Text to Video LTX | The same with LTX-2.5, sized in megapixels (2.1 ≈ 1080p) | LTX-2.5 (community license) |
| LAB variants of Edit Photo and Pose by Skeleton | The commercial apps plus your LAB LoRA with a strength slider; generated only if you set one ([Node settings](#node-settings)) | as above |

\*Measured on a DGX Spark with small test files (350-1440 px photos, 12-frame 240 px GIFs); larger inputs take
proportionally longer, and the first run after a start includes loading the model.

### Posing a person

1. In **Pose by Skeleton**, pick the photo and press **Run**. It reads the pose and stops; there's no image yet.
2. Click the skeleton, drag joints, and press **Apply**. *Background → Load* the same photo to trace over it; it is
   kept in the page only.
3. Fill **Describe the movement** in plain words ("Raise both arms above the head"). The model follows the
   skeleton only when the instruction names the change. Press **Run**. Hands follow moved wrists automatically.

**Limb outside the frame?** Before the first Run, set *Extend canvas* (px) on that side (say top 400 for raised arms)
and, if something must be invented, describe it in *Extended area: what to show there*. A joint the reader could not
see is listed as missing in the editor's *COCO Keypoints* panel: drag it onto the canvas. If a face drifts, Run again
for a new seed.

### Painting a mask

Hover the image preview, click the brush (*Open in Mask Editor*), paint, then **Save** (top right of the editor).
In Edit Photo, paint on the photo itself. In the GIF apps, pick the same GIF in the mask input and paint on its first
frame; the area applies to every frame. Leaving the mask on `no-mask.png` processes whole frames.

## What is kept, and what is not

| Thing | Where it lives | Gone when |
|---|---|---|
| Uploads, outputs, temp files, job history, app drafts | RAM `tmpfs` at `/scratch` (24 GB) | Purge or stop |
| Job queue and history database | SQLite **in memory** (`--database-url sqlite:///:memory:`) | Stop |
| Prompts and workflows inside images | Never written (`--disable-metadata`) | — |
| Live previews | Never generated (`--preview-method none`) | — |
| Container logs | None (`--log-driver none`) | — |
| Compile caches (torch, Triton) | RAM `tmpfs` | Stop |
| Models, LoRAs, app definitions | Disk, mounted **read-only**; no client data | `flatline.sh` |
| Anything the page fetches from the internet | Blocked (`--offline`) | — |

Two honest limits. The **browser** is outside the studio: use a private window and close all of them after a job.
And deleting a file on an SSD is not secure erasure (wear levelling). That is why job data is designed never to
reach the disk in the first place.

Model hygiene: every LoRA passes `lora_intake.py`, which strips embedded metadata (thumbnails, training tags,
titles) without touching the weights, and `deploy.sh` refuses any model store that contains preview images.

## Node settings

Everything that differs between nodes lives in `~/.config/spark-studio/node.env` on that node, outside the code, so
one source tree deploys everywhere. With no file you get the safe default: a loopback-only studio with the stock
models. Copy [`node/node.env.example`](node/node.env.example) and set what you need:

| Setting | Use |
|---|---|
| `STUDIO_LAB_PUBLISH` | Also publish LAB sessions on these addresses (e.g. a Tailscale IP). ComfyUI has no login, so restrict who can reach them with your tailnet policy or firewall. Addresses the node lacks at start are skipped with a warning |
| `STUDIO_LAB_MOUNTS`, `STUDIO_LAB_GROUP` | Extra read-only model stores for LAB sessions; map them in `~/.config/spark-studio/lab-paths.local.yaml` |
| `STUDIO_KEEP` | Extra `~/studio` folders that `flatline.sh --keep-models` keeps |
| `STUDIO_EXCLUSIVE_WITH` | Refuse to start while a matching container runs (default `vllm`) |
| `STUDIO_LAB_IMAGE_LORA`, `STUDIO_LAB_VIDEO_LORAS` (+ `_TAG`, `_LABEL`) | Optional LAB LoRAs: adds LoRA variants of Edit Photo and Pose by Skeleton, and a LoRA input on the Wan video apps. Unset = not generated |
| `VLLM_VARIANTS`, `VLLM_VARIANT_MATCH` | Recipes for the optional LLM-server add-on below |

Studio settings take effect at the next studio start; LoRA settings at the next `deploy.sh`, which builds the apps. The commercial profile is never
published, whatever the settings say.

### Optional: sharing the Spark with an LLM server

The studio and a large language model can't share 128 GB comfortably, so they take turns. `hermes-up.sh [variant]`
starts a [spark-vllm-docker](https://github.com/eugr/spark-vllm-docker) recipe from `VLLM_VARIANTS` in a tmux session
and serves it as `default` on port 8000; `hermes-down.sh` stops it. Each side refuses to start while the other runs,
and neither ever stops the other.

## Adding a LoRA

```bash
ssh <node> spark-studio/lora_intake.py add hf:OWNER/REPO@REV:path/file.safetensors --license apache-2.0
```

The file is downloaded into RAM, stripped of embedded metadata, given a neutral name (`lora-NNNN`) and recorded in
the node's own `~/.config/spark-studio/loras.lock` when that file exists (otherwise the repo's `node/loras.lock`,
which ships empty). Keep a copy of it with your node settings. Non-commercial licenses are refused for the commercial lane;
add `--lane lab` to keep one for the LAB. `deploy.sh` re-fetches and verifies every locked LoRA.

## Updating and removing

- **Update:** change the code or a lock file in the repo, `rsync` `node/` to the node, run `deploy.sh` again. Edit
  in the repo, never on the node: the launchers run the copies that `deploy.sh` installs into `~/studio/`, and the
  next `rsync` replaces anything changed on the node.
- **Remove everything** (images, containers, cron, code, models):

  ```bash
  ssh <node> spark-studio/flatline.sh                  # dry run: prints what it would remove
  ssh <node> spark-studio/flatline.sh --yes            # everything, models included
  ssh <node> spark-studio/flatline.sh --yes --keep-models   # keep the model stores for a fast redeploy
  ```

  Node settings in `~/.config/spark-studio/` are left in place, and so is any LLM server.

## Testing

`node/tests/testenv.sh up [--lab]` starts a throwaway studio on port 8189 with exactly the production flags, and
`testenv.sh down` removes it. `tests/fixtures.py` uploads only ComfyUI's bundled template media, never real
images. `tests/runapp.js` (pasted into the browser console) drives an app the same way its Run button does, and
`tests/label_audit.js` checks every app input's label after a generator change.

## Repository layout

| Path | Contents |
|---|---|
| `node/` | Everything deployed to a node: start/stop/purge/status scripts, `deploy.sh`, `flatline.sh`, `node-config.sh` |
| `node/build/` | Image build: Dockerfile, pinned `constraints.txt`, third-party node setup and its build-time patches |
| `node/apps/` | One generator per app, built from ComfyUI's bundled workflow templates |
| `node/nodes/spark_gif/` | First-party ComfyUI nodes for GIF loading, saving, masking and frame prep |
| `node/*.lock`, `*.sha256` | Every model and LoRA by repo, revision, license and checksum |
| `node/lab/` | LAB model paths |
| `mac/` | macOS launchers and the Stream Deck plugin |

## License and credits

spark-studio is free software under the [GNU General Public License v3.0](LICENSE). It builds on, and downloads
at build time (it does not redistribute):

- [ComfyUI](https://github.com/Comfy-Org/ComfyUI) (GPL-3.0) and its [workflow templates](https://github.com/Comfy-Org/workflow_templates) (MIT)
- [ComfyUI-OpenPose-Studio](https://github.com/andreszs/ComfyUI-OpenPose-Studio) (MIT), patched at build time
- [comfyui_controlnet_aux](https://github.com/Fannovel16/comfyui_controlnet_aux) (Apache-2.0)
- NVIDIA's NGC PyTorch container (NVIDIA's license terms)

Models are downloaded from their publishers, and **each model's own license applies**; the license is recorded per
model in the lock files. LAB models include non-commercial licenses (Qwen Research, LTX-2 Community): check a
model's terms before any commercial use. See [NOTICE](NOTICE) for details.
