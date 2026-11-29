// 144x144 key art from a view(): host tag on top, name, state in the middle, hint below.
// ON keys are filled with the service colour so the active one reads at a glance across the room.
// The host tag is always drawn so two keys of the same kind on different hosts can't be confused.
const FONT = "'Helvetica Neue', Helvetica, Arial, sans-serif";
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
export const url = (svg) => "data:image/svg+xml;base64," + Buffer.from(svg).toString("base64");

const MODE = {
	on: (c) => ({ bg: c, border: c, host: "#0b0f14", name: "#0b0f14", state: "#0b0f14", sub: "#0b0f14" }),
	off: () => ({ bg: "#14181e", border: "#3a414b", host: "#ffffff", name: "#c9ced6", state: "#8a929e", sub: "#6b7380" }),
	busy: () => ({ bg: "#2a2110", border: "#ffb300", host: "#ffd27a", name: "#ffd27a", state: "#ffb300", sub: "#b08a3e" }),
	confirm: () => ({ bg: "#3a1414", border: "#ff5252", host: "#ffb0b0", name: "#ffb0b0", state: "#ff5252", sub: "#ff9a9a" }),
	blocked: () => ({ bg: "#101318", border: "#262b33", host: "#7d8591", name: "#59606b", state: "#7d8591", sub: "#4c535d" }),
	error: () => ({ bg: "#14181e", border: "#ff5252", host: "#ffffff", name: "#c9ced6", state: "#ff5252", sub: "#a05858" }),
	unknown: () => ({ bg: "#14181e", border: "#3a414b", host: "#ffffff", name: "#c9ced6", state: "#8a929e", sub: "#6b7380" }),
};

// 0.72 em per glyph: bold caps in Helvetica run wide (0.62 let READY and HERMES clip the border)
function fit(text, width, max) {
	return Math.max(13, Math.min(max, Math.floor(width / (Math.max(1, String(text).length) * 0.72))));
}

export function keySvg(v) {
	const p = (MODE[v.mode] || MODE.unknown)(v.color);
	const dash = v.mode === "busy" ? ' stroke-dasharray="10 6"' : "";
	// service colour bar under the name, so keys stay identifiable when not ON (ON keys are filled with it)
	const bar = v.mode === "on" ? "" : `<rect x="50" y="59" width="44" height="5" rx="2.5" fill="${v.color}" opacity="${v.mode === "off" ? 0.95 : 0.4}"/>`;
	return url(`<svg xmlns="http://www.w3.org/2000/svg" width="144" height="144" viewBox="0 0 144 144">
<rect x="3" y="3" width="138" height="138" rx="14" fill="${p.bg}" stroke="${p.border}" stroke-width="6"${dash}/>
<text x="72" y="27" text-anchor="middle" font-family="${FONT}" font-weight="800" font-size="16" letter-spacing="2" fill="${p.host}">${esc(v.host)}</text>
${bar}
<text x="72" y="52" text-anchor="middle" font-family="${FONT}" font-weight="700" font-size="${fit(v.label, 110, 24)}" fill="${p.name}">${esc(v.label)}</text>
<text x="72" y="98" text-anchor="middle" font-family="${FONT}" font-weight="800" font-size="${fit(v.state, 124, 32)}" fill="${p.state}">${esc(v.state)}</text>
<text x="72" y="126" text-anchor="middle" font-family="${FONT}" font-weight="500" font-size="${fit(v.sub, 124, 15)}" fill="${p.sub}">${esc(v.sub)}</text>
</svg>`);
}
