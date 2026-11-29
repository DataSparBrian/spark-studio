// Pure key-state logic (no I/O) so every case is testable without a deck.
// A key = {kind, host, variant?} (see KEYS / applyConfig). status = that host's studio/status.sh JSON {studio, hermes, variant, free_gb}, or
// {error} when the host can't be reached ("hermes" in that JSON means "a vLLM container holds the memory", whatever it
// serves; "variant" says which hermes-up.sh model it is, "" when unknown).
// local  = this key's own transient state {busy: "STARTING"|"STOPPING"|null, confirmUntil, flash: {text, until}}.

// Hosts, LLM models and which key means what come from ~/.config/spark-studio/streamdeck.json (src/config.js ->
// applyConfig); nothing here names a real node. See streamdeck.example.json.
export const HOSTS = {}; // ssh name -> {label, ssh, port (local tunnel port), llm (what its LLM server is called on keys)}
export const VARIANTS = {}; // hermes-up.sh variant -> {label, sub, color}

export const KINDS = {
	studio: { label: "STUDIO", sub: "client work", color: "#2ecc71" },
	lab: { label: "LAB", sub: "+ non-commercial", color: "#e040fb" },
	hermes: { label: "LLM", sub: "model", color: "#29b6f6" },
};
// Label/sub/colour a key is drawn with (variant overrides kind).
export const look = (key) => ({ ...KINDS[key.kind], ...(key.variant ? VARIANTS[key.variant] : {}) });

// The keys the plugin offers: fixed slots. id = manifest action suffix (kept from v1 so existing profiles keep working);
// slot = the name used in streamdeck.json. node = which configured host the slot defaults to; llm keys default to
// the first host and to the 1st/2nd configured model.
export const KEYS = [
	{ id: "studio", slot: "studio-1", kind: "studio", node: 0 },
	{ id: "lab", slot: "lab-1", kind: "lab", node: 0 },
	{ id: "hermes", slot: "llm-1", kind: "hermes", node: 0, model: 0 },
	{ id: "studio-sparkle", slot: "studio-2", kind: "studio", node: 1 },
	{ id: "lab-sparkle", slot: "lab-2", kind: "lab", node: 1 },
	{ id: "hermes-lightning", slot: "llm-2", kind: "hermes", node: 0, model: 1 },
];

// Fill HOSTS, VARIANTS and each key's host/variant from a parsed streamdeck.json. A key whose host isn't configured
// gets host null and shows SET UP. Safe to call again (replaces everything).
export function applyConfig(cfg = {}) {
	for (const o of [HOSTS, VARIANTS]) for (const k of Object.keys(o)) delete o[k];
	Object.entries(cfg.hosts ?? {}).forEach(([name, h], i) => {
		HOSTS[name] = { label: h.label ?? name.toUpperCase(), ssh: h.ssh ?? name, port: h.port ?? 18188 + i, llm: h.llm ?? "LLM" };
	});
	for (const [name, v] of Object.entries(cfg.llm ?? {}))
		VARIANTS[name] = { label: v.label ?? name.toUpperCase(), sub: v.sub ?? "model", color: v.color ?? KINDS.hermes.color };
	const hosts = Object.keys(HOSTS), models = Object.keys(VARIANTS);
	for (const key of KEYS) {
		const c = (cfg.keys ?? {})[key.slot] ?? {};
		const host = c.host ?? hosts[key.node];
		key.host = host && HOSTS[host] ? host : null;
		key.variant = key.kind === "hermes" ? (c.variant ?? models[key.model] ?? null) : undefined;
	}
}

// The variant running on the host, if it is known and isn't this key's (an unknown one counts as this key's, so a
// model started some other way still shows - and can be stopped - on every Hermes key).
function otherVariant(key, st) {
	if (st.hermes === "off" || !st.variant || !key.variant || st.variant === key.variant) return null;
	return st.variant;
}

// Why a key can't start right now (the other side holds that host's memory), or null.
export function blocker(key, st) {
	if (key.kind === "hermes") {
		if (st.studio !== "off") return st.studio === "lab" ? "LAB ON" : "STUDIO ON";
		const o = otherVariant(key, st);
		return o ? `${VARIANTS[o]?.label ?? "OTHER"} ON` : null;
	}
	const other = key.kind === "studio" ? "lab" : "commercial";
	if (st.studio === other) return other === "lab" ? "LAB ON" : "STUDIO ON";
	if (st.studio === "off" && st.port === "busy") return "PORT BUSY"; // something outside the studio holds :8188
	if (st.hermes !== "off") return `${HOSTS[key.host].llm} ON`;
	return null;
}

// mode: on | off | busy | confirm | blocked | error | unknown
export function view(key, st, local = {}, now = Date.now()) {
	const k = look(key), h = HOSTS[key.host];
	if (!h) return { key, label: k.label, host: "", color: "#5f6670", mode: "error", state: "SET UP", sub: "streamdeck.json" };
	const base = { key, label: k.label, host: h.label, color: k.color };
	if (local.flash && now < local.flash.until) return { ...base, mode: "blocked", state: local.flash.text, sub: "" };
	if (local.busy) return { ...base, mode: "busy", state: local.busy, sub: "please wait" };
	if (local.confirmUntil && now < local.confirmUntil)
		return { ...base, mode: "confirm", state: "TAP AGAIN", sub: key.kind === "hermes" ? "to stop" : "stop + erase" };
	if (!st) return { ...base, mode: "unknown", state: "…", sub: "checking" };
	if (st.error) return { ...base, mode: "error", state: "OFFLINE", sub: "unreachable" };
	if (key.kind === "hermes" && !otherVariant(key, st)) {
		if (st.hermes === "ready") return { ...base, mode: "on", state: "READY", sub: k.sub };
		if (st.hermes === "loading") return { ...base, mode: "busy", state: "LOADING", sub: "few minutes" };
		if (st.hermes === "failed") return { ...base, mode: "error", state: "FAILED", sub: "tap to stop" };
	} else if (st.studio === (key.kind === "lab" ? "lab" : "commercial")) {
		return { ...base, mode: "on", state: "ON", sub: k.sub };
	}
	const why = blocker(key, st);
	if (why) return { ...base, mode: "blocked", state: why, sub: "stop it first" };
	return { ...base, mode: "off", state: "OFF", sub: `${st.free_gb ?? "?"} GB free` };
}

// What a tap does, given the current view: start | stop | confirm | refuse | refresh | ignore
export function tapAction(v) {
	switch (v.mode) {
		case "off": return "start";
		case "confirm": return "stop";
		case "on": return "confirm";
		case "error": return v.state === "FAILED" ? "confirm" : v.state === "SET UP" ? "ignore" : "refresh";
		case "busy": return v.key.kind === "hermes" && v.state === "LOADING" ? "confirm" : "ignore";
		case "blocked": return "refuse";
		default: return "refresh";
	}
}

// Short key text for a refused/failed remote call (stdout+stderr of studio-up.sh / hermes-up.sh).
export function refusal(s, host) {
	const other = /already running as '(\w+)'/.exec(s);
	if (other) return `${VARIANTS[other[1]]?.label ?? "OTHER"} ON`;
	if (/Hermes' model/.test(s) && /REFUSED/.test(s)) return `${HOSTS[host]?.llm ?? "LLM"} ON`;
	if (/studio is running/.test(s)) return "STUDIO ON";
	if (/profile/.test(s) && /REFUSED/.test(s)) return /'lab'/.test(s.split("you asked")[0]) ? "LAB ON" : "STUDIO ON";
	return "FAILED";
}
