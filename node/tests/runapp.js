// Paste into the browser console of the TEST studio (http://127.0.0.1:18189 via `ssh -L 18189:127.0.0.1:8189 <node>`).
// Drives an app through the same frontend graph->prompt conversion the Run button uses.
//   const a = await runApp('Edit Photo v2.json', [[41, 'image', 'test_eggs.png'], [151, 'prompt', 'make it red']]);
//   await waitJob(a.prompt_id, 300)
// Node ids per app: open the workflow JSON (GET /api/userdata/workflows%2F<file>) or see the generator in node/apps/.
window.runApp = async (file, sets) => {
  const wf = await (await fetch('/api/userdata/' + encodeURIComponent('workflows/' + file))).json();
  await app.loadGraphData(wf);
  const missing = [];
  for (const [id, name, val] of sets) {
    const n = app.graph.getNodeById(id);
    const w = n && n.widgets && n.widgets.find(w => w.name === name);
    if (!w) { missing.push([id, name]); continue; }
    w.value = val;
  }
  if (missing.length) return {missing};
  const p = await app.graphToPrompt();
  const r = await fetch('/prompt', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                    body: JSON.stringify({prompt: p.output})});
  return await r.json();
};
window.waitJob = async (id, maxSec) => {
  const t0 = Date.now();
  while ((Date.now() - t0) / 1000 < maxSec) {
    const h = await (await fetch('/api/history/' + id)).json();
    if (h[id]) {
      const x = h[id], m = x.status.messages || [];
      const ts = Object.fromEntries(m.map(e => [e[0], e[1].timestamp]));
      return {status: x.status.status_str, outputs: x.outputs,
              secs: ts.execution_success ? (ts.execution_success - ts.execution_start) / 1000 : null,
              err: m.filter(e => e[0] === 'execution_error').map(e => [e[1].node_type, String(e[1].exception_message).slice(0, 400)])};
    }
    await new Promise(r => setTimeout(r, 2000));
  }
  return {status: 'still running'};
};
