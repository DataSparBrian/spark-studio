// node test/run.mjs [outdir]  - checks the key logic for every host state; with outdir, writes each key look as SVG.
import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { keySvg } from "../src/render.js";
import { applyConfig, HOSTS, KEYS, refusal, tapAction, view } from "../src/state.js";

// Example setup (same shape as streamdeck.example.json): two nodes, two LLM variants on the first node.
const FIXTURE = {
	hosts: { "spark-a": { label: "SPARK A", port: 18188, llm: "LLM" }, "spark-b": { label: "SPARK B", port: 18189, llm: "VLLM" } },
	llm: { fast: { label: "FAST" }, big: { label: "BIG", color: "#c6ff00" } },
	keys: { "llm-1": { host: "spark-a", variant: "fast" }, "llm-2": { host: "spark-a", variant: "big" } },
};
applyConfig(FIXTURE);

const S = (studio, hermes) => ({ studio, hermes, free_gb: 117 });
const K = (kind, host = "spark-a") => KEYS.find((k) => k.kind === kind && k.host === host);
const cases = [
	// [status, {kind: [mode, state, tap]}] - "LLM" is replaced with the host's llm name
	[S("off", "off"), { studio: ["off", "OFF", "start"], lab: ["off", "OFF", "start"], hermes: ["off", "OFF", "start"] }],
	[S("commercial", "off"), { studio: ["on", "ON", "confirm"], lab: ["blocked", "STUDIO ON", "refuse"], hermes: ["blocked", "STUDIO ON", "refuse"] }],
	[S("lab", "off"), { studio: ["blocked", "LAB ON", "refuse"], lab: ["on", "ON", "confirm"], hermes: ["blocked", "LAB ON", "refuse"] }],
	[S("off", "loading"), { studio: ["blocked", "LLM ON", "refuse"], lab: ["blocked", "LLM ON", "refuse"], hermes: ["busy", "LOADING", "confirm"] }],
	[S("off", "ready"), { studio: ["blocked", "LLM ON", "refuse"], lab: ["blocked", "LLM ON", "refuse"], hermes: ["on", "READY", "confirm"] }],
	[S("off", "failed"), { studio: ["blocked", "LLM ON", "refuse"], lab: ["blocked", "LLM ON", "refuse"], hermes: ["error", "FAILED", "confirm"] }],
	[{ error: "timeout" }, { studio: ["error", "OFFLINE", "refresh"], lab: ["error", "OFFLINE", "refresh"], hermes: ["error", "OFFLINE", "refresh"] }],
	[null, { studio: ["unknown", "…", "refresh"], lab: ["unknown", "…", "refresh"], hermes: ["unknown", "…", "refresh"] }],
];
let n = 0;
for (const key of KEYS)
	for (const [st, want] of cases) {
		const v = view(key, st);
		const [m, s, t] = want[key.kind];
		assert.deepEqual([v.mode, v.state, tapAction(v)], [m, s.replace("LLM", HOSTS[key.host].llm), t], `${key.id} @ ${JSON.stringify(st)}`);
		assert.equal(v.host, HOSTS[key.host].label);
		n += 2;
	}
// hosts are independent: spark-a busy with its LLM does not block spark-b's keys
const both = { "spark-a": S("off", "ready"), "spark-b": S("off", "off") };
assert.equal(view(K("lab", "spark-a"), both["spark-a"]).state, "LLM ON");
assert.equal(view(K("lab", "spark-b"), both["spark-b"]).mode, "off");
assert.equal(view(K("studio", "spark-b"), S("off", "ready")).state, "VLLM ON");
// LLM variants: one model per host; each key is ON only for its own model, the other key names it and refuses
const H = (studio, hermes, variant) => ({ studio, hermes, variant, free_gb: 117 });
const HU = KEYS.find((k) => k.slot === "llm-1"), HL = KEYS.find((k) => k.slot === "llm-2");
const pick = (v) => [v.mode, v.state, tapAction(v)];
assert.deepEqual(pick(view(HU, H("off", "ready", "fast"))), ["on", "READY", "confirm"]);
assert.deepEqual(pick(view(HL, H("off", "ready", "fast"))), ["blocked", "FAST ON", "refuse"]);
assert.deepEqual(pick(view(HL, H("off", "loading", "big"))), ["busy", "LOADING", "confirm"]);
assert.deepEqual(pick(view(HU, H("off", "loading", "big"))), ["blocked", "BIG ON", "refuse"]);
assert.deepEqual(pick(view(HL, H("off", "failed", "big"))), ["error", "FAILED", "confirm"]);
assert.deepEqual(pick(view(HU, H("off", "failed", "big"))), ["blocked", "BIG ON", "refuse"]);
assert.deepEqual(pick(view(HL, H("off", "ready", "other"))), ["blocked", "OTHER ON", "refuse"]);
assert.deepEqual(pick(view(HU, H("off", "ready", ""))), ["on", "READY", "confirm"]); // unknown: shown on every key
assert.deepEqual(pick(view(HL, H("off", "ready", ""))), ["on", "READY", "confirm"]);
assert.deepEqual(pick(view(HL, H("off", "off", "fast"))), ["off", "OFF", "start"]); // stale variant ignored when off
assert.deepEqual(pick(view(HL, H("lab", "off", ""))), ["blocked", "LAB ON", "refuse"]);
assert.equal(view(K("studio"), H("off", "ready", "big")).state, "LLM ON");
assert.equal(view(HL, H("off", "off", "")).label, "BIG");
assert.equal(refusal("REFUSED: Hermes' model is already running as 'big', you asked for 'fast'. Stop it first.", "spark-a"), "BIG ON");
assert.equal(refusal("REFUSED: Hermes' model is already running as 'weird', you asked for 'big'. Stop it first.", "spark-a"), "OTHER ON");
n += 15;
// a foreign process on :8188 (studio off): studio/LAB keys refuse with PORT BUSY; LLM keys unaffected; ignored when studio is up
const P = (studio, hermes) => ({ studio, hermes, port: "busy", free_gb: 117 });
for (const h of ["spark-a", "spark-b"]) {
	assert.deepEqual(pick(view(K("lab", h), P("off", "off"))), ["blocked", "PORT BUSY", "refuse"]);
	assert.deepEqual(pick(view(K("studio", h), P("off", "off"))), ["blocked", "PORT BUSY", "refuse"]);
	assert.deepEqual(pick(view(K("lab", h), P("lab", "off"))), ["on", "ON", "confirm"]);
}
assert.deepEqual(pick(view(HU, { ...P("off", "ready"), variant: "fast" })), ["on", "READY", "confirm"]);
n += 7;
// transient states override the host's view; confirm then expires
const now = 1e12, lab2 = K("lab", "spark-b");
assert.equal(view(K("studio"), S("commercial", "off"), { confirmUntil: now + 1000 }, now).mode, "confirm");
assert.equal(tapAction(view(K("studio"), S("commercial", "off"), { confirmUntil: now + 1000 }, now)), "stop");
assert.equal(view(K("studio"), S("commercial", "off"), { confirmUntil: now - 1 }, now).mode, "on");
assert.equal(view(lab2, S("off", "off"), { busy: "STARTING" }, now).mode, "busy");
assert.equal(tapAction(view(lab2, S("off", "off"), { busy: "STARTING" }, now)), "ignore");
assert.equal(view(K("hermes"), S("off", "off"), { flash: { text: "STUDIO ON", until: now + 1 } }, now).state, "STUDIO ON");
// refusal text from the real script messages
assert.equal(refusal("REFUSED: Hermes' model (vLLM) is running and needs the memory.", "spark-b"), "VLLM ON");
assert.equal(refusal("REFUSED: Hermes' model (vLLM) is running and needs the memory.", "spark-a"), "LLM ON");
assert.equal(refusal("REFUSED: the running studio is the 'lab' profile, you asked for 'commercial'.", "spark-a"), "LAB ON");
assert.equal(refusal("REFUSED: the studio is running and needs the memory.", "spark-a"), "STUDIO ON");
// manifest and KEYS agree; ports are unique
const man = JSON.parse(readFileSync(new URL("../com.brianeiler.sparkdeck.sdPlugin/manifest.json", import.meta.url)));
assert.deepEqual(man.Actions.map((a) => a.UUID), KEYS.map((k) => `com.brianeiler.sparkdeck.${k.id}`));
assert.equal(new Set(Object.values(HOSTS).map((h) => h.port)).size, Object.keys(HOSTS).length);
n += 15;
console.log(`ok - ${n} checks`);

const out = process.argv[2];
if (out) {
	mkdirSync(out, { recursive: true });
	const looks = [
		...cases.flatMap(([st], i) => KEYS.map((k) => [`${i}-${k.id}`, view(k, st)])),
		["x-lab-spark-b-confirm", view(lab2, S("lab", "off"), { confirmUntil: now + 1 }, now)],
		["x-lab-spark-b-starting", view(lab2, S("off", "off"), { busy: "STARTING" }, now)],
		["x-hermes-fast-ready", view(HU, H("off", "ready", "fast"))],
		["x-hermes-big-blocked", view(HL, H("off", "ready", "fast"))],
		["x-hermes-big-ready", view(HL, H("off", "ready", "big"))],
		["x-hermes-big-off", view(HL, H("off", "off", ""))],
	];
	for (const [name, v] of looks)
		writeFileSync(`${out}/${name}.svg`, Buffer.from(keySvg(v).split(",")[1], "base64"));
	console.log(`wrote ${looks.length} key images to ${out}`);
}

// Configuration: an empty file leaves every key on SET UP (tap does nothing); hosts alone fill the default slots.
applyConfig({});
for (const key of KEYS) {
	const v = view(key, null);
	assert.deepEqual([v.mode, v.state, tapAction(v)], ["error", "SET UP", "ignore"], `${key.slot} unconfigured`);
}
applyConfig({ hosts: { one: {}, two: {} }, llm: { m1: {}, m2: {} } });
const slot = (s) => KEYS.find((k) => k.slot === s);
assert.deepEqual([slot("studio-1").host, slot("lab-2").host, slot("llm-1").host], ["one", "two", "one"]);
assert.deepEqual([slot("llm-1").variant, slot("llm-2").variant, slot("studio-1").variant], ["m1", "m2", undefined]);
assert.deepEqual([HOSTS.one.port, HOSTS.two.port, HOSTS.one.label, HOSTS.one.llm], [18188, 18189, "ONE", "LLM"]);
applyConfig({ hosts: { one: {} } }); // a second node not configured: its keys say SET UP, node 1's work
assert.equal(view(slot("studio-2"), null).state, "SET UP");
assert.equal(view(slot("studio-1"), { studio: "off", hermes: "off", free_gb: 1 }).mode, "off");
assert.equal(slot("llm-1").variant, null); // no models listed: hermes-up.sh's own default
console.log("ok - configuration checks");
