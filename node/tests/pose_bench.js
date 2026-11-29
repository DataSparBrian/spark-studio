// Pose by Skeleton benchmark. Paste into the TEST studio's browser console (http://127.0.0.1:18189).
// Subjects (generated with Edit Photo v3 Fast from a blank 832x1248 grey canvas, no outside images):
//   subj_man.png   seed 11: "...full-body studio photograph of a man in his thirties standing upright facing the
//                  camera, arms relaxed at his sides... white t-shirt, blue jeans and white sneakers..."
//   subj_woman.png seed 22: "...woman in her twenties with shoulder-length dark hair... black long-sleeve top, grey
//                  trousers and black flat shoes..." (both: plain light grey studio background, photorealistic)
// Edits mimic the editor: joints moved, hands left behind (the node snaps them). Then run tests/pose_sheet.py.
//   await runSubject('subj_man.png', 7); await runSubject('subj_woman.png', 7)   (each waits for its own runs)
window.poseEdits = {
  arms_up: ["Raise both arms straight up above the head", (k, g, s, L) => {
    for (const [sh, el, wr, dir] of [[2, 3, 4, -1], [5, 6, 7, 1]]) {
      const [sx, sy] = g(sh); s(el, sx + dir * 0.15 * L.ua, sy - 0.95 * L.ua);
      const [ex, ey] = g(el); s(wr, ex + dir * 0.1 * L.fa, ey - L.fa); } }],
  hand_on_hip: ["Put the right hand on the right hip with the elbow bent out to the side", (k, g, s, L) => {
    const [sx, sy] = g(2); s(3, sx - 0.75 * L.ua, sy + 0.65 * L.ua); const [hx, hy] = g(8); s(4, hx - 0.25 * L.sw, hy - 0.08 * L.ua); }],
  wave: ["Raise the left arm in a friendly wave, elbow bent, hand at head height", (k, g, s, L) => {
    const [sx, sy] = g(5); s(6, sx + 0.9 * L.ua, sy - 0.15 * L.ua); const [ex, ey] = g(6); s(7, ex + 0.05 * L.fa, ey - 0.95 * L.fa); }],
  arms_crossed: ["Fold both arms across the chest", (k, g, s, L) => {
    const [rx, ry] = g(2), [lx, ly] = g(5); s(3, rx - 0.1 * L.sw, ry + 0.8 * L.ua); s(6, lx + 0.1 * L.sw, ly + 0.8 * L.ua);
    const [rex, rey] = g(3), [lex, ley] = g(6); s(4, lex - 0.15 * L.sw, ley - 0.15 * L.ua); s(7, rex + 0.15 * L.sw, rey - 0.05 * L.ua); }],
};
window.waitIdle = async () => {
  for (let i = 0; i < 300; i++) {
    const q = await (await fetch('/queue')).json();
    if (!q.queue_running.length && !q.queue_pending.length) break;
    await new Promise(r => setTimeout(r, 2000));
  }
  await new Promise(r => setTimeout(r, 1500));
};
window.runSubject = async (img, seedNum, app_ = 'Pose by Skeleton v5.json') => {
  const wf = await (await fetch('/api/userdata/' + encodeURIComponent('workflows/' + app_))).json();
  await app.loadGraphData(wf, true, false, app_.replace('.json', ''));
  app.graph.getNodeById(41).widgets.find(w => w.name == 'image').value = img;
  await app.queuePrompt(0, 1);   // run 1: DWPose reads the photo into the editor and stops
  const O = app.graph._nodes.find(n => n.type == 'OpenPoseStudio');
  for (let i = 0; i < 40 && String(O.widgets.find(w => w.name == 'pose_json').value).length < 500; i++)
    await new Promise(r => setTimeout(r, 1000));
  const seed = String(O.widgets.find(w => w.name == 'pose_json').value);
  const C = app.graph._nodes.find(n => n.type == 'StringConcatenate' && n.title == 'Instruction'), S = app.graph.getNodeById(169), out = [];
  for (const [name, [text, fn]] of Object.entries(window.poseEdits)) {
    const d = JSON.parse(seed), P = Array.isArray(d) ? d[0] : d, k = P.people[0].pose_keypoints_2d;
    const g = i => [k[i * 3], k[i * 3 + 1]], s = (i, x, y) => { k[i * 3] = x; k[i * 3 + 1] = y; k[i * 3 + 2] = 1; };
    const dist = (a, b) => Math.hypot(g(a)[0] - g(b)[0], g(a)[1] - g(b)[1]);
    fn(k, g, s, { ua: (dist(2, 3) + dist(5, 6)) / 2, fa: (dist(3, 4) + dist(6, 7)) / 2, sw: dist(2, 5) });
    O.widgets.find(w => w.name == 'pose_json').value = JSON.stringify([P]);
    C.widgets.find(w => w.name == 'string_a').value = text;
    S.widgets.find(w => w.name == 'seed').value = seedNum;
    await app.queuePrompt(0, 1); out.push(name);
    // Wait for this run (and its pose_json write-back to the editor) before setting the next edit: queueing
    // back-to-back let run N's write-back overwrite edit N+1 (2026-10-16: hand_on_hip ran with the arms_up pose).
    await waitIdle();
  }
  return { seedLen: seed.length, queued: out };
};
