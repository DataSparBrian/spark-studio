# spark-studio image: first-party sources only (NGC PyTorch + upstream ComfyUI), no custom nodes.
# Pinned: base image by digest, ComfyUI by commit, Python deps by constraints.txt (pip freeze of the tested image).
FROM nvcr.io/nvidia/pytorch:26.09-py3@sha256:6e8ccc607fc2a51e3741667b86316a0889418ba8b78ed0ba96e8d282b648a7a6
# ComfyUI v0.39.0
ARG COMFY_SHA=b0b743566f65daafc423b4fea8a2fbda94b3384a
COPY constraints.txt /tmp/constraints.txt
RUN git clone https://github.com/Comfy-Org/ComfyUI /opt/ComfyUI \
 && cd /opt/ComfyUI && git checkout --detach ${COMFY_SHA} \
 && grep -vE "^(torch|torchvision|torchaudio)([<>=~ ;]|$)" requirements.txt > /tmp/req.txt \
 && pip install --no-cache-dir -c /tmp/constraints.txt -r /tmp/req.txt \
 && rm -rf /opt/ComfyUI/.git /root/.cache /tmp/req.txt /tmp/constraints.txt
# third-party nodes for the pose app: pinned, pruned, ZDR-patched, self-checked - see the script
COPY constraints.txt third-party-nodes.sh patch-openpose-studio.py /tmp/
RUN bash /tmp/third-party-nodes.sh && rm -f /tmp/third-party-nodes.sh /tmp/patch-openpose-studio.py /tmp/constraints.txt
COPY entrypoint.sh no-mask.sh /usr/local/bin/
RUN chmod 755 /usr/local/bin/entrypoint.sh /usr/local/bin/no-mask.sh
WORKDIR /opt/ComfyUI
# label lets deploy/flatline find superseded (untagged) builds
LABEL spark-studio=1
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
