// Paste into the TEST studio's browser console. Loads every app workflow and checks that each App Mode input
// resolves to a live widget and shows the label the generator wrote (the frontend can silently drop labels, e.g.
// on DynamicCombo sub-widgets). Also flags custom-node media inputs, which App Mode shows without preview/Mask Editor.
//   await labelAudit(['workflows', 'workflows-lab'])
window.labelAudit = async (dirs) => {
  const CORE_MEDIA = ['LoadImage', 'LoadImageMask', 'LoadImageOutput', 'LoadVideo', 'LoadAudio'];
  const out = [];
  for (const dir of dirs) {
    const files = await (await fetch(`/api/userdata?dir=${dir}`)).json();
    for (const f of files.filter(f => f.endsWith('.json'))) {
      const wf = await (await fetch('/api/userdata/' + encodeURIComponent(`${dir}/${f}`))).json();
      await app.loadGraphData(wf, true, false, f);
      for (const [id, name] of wf.extra.linearData.inputs) {
        const jn = wf.nodes.find(n => String(n.id) === String(id));
        const want = (jn.inputs || []).find(e => e.widget && e.widget.name === name)?.label || null;
        const n = app.graph.getNodeById(Number(id));
        const w = n && (n.widgets || []).find(w => w.name === name);
        const got = w ? (w.label || w.name) : null;
        const media = name === 'image' && !CORE_MEDIA.includes(n?.type) ? 'no preview (custom loader)' : '';
        out.push({app: f, id, name, want, got, ok: !!w && (!want || want === got), media});
      }
    }
  }
  return out;
};
