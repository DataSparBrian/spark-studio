// Writes the static SVG icons (action list, default key art, category, plugin). Run by `npm run build`.
// Default key art = the OFF/"checking" look; the plugin repaints live state as soon as it connects.
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { KEYS, look } from "../src/state.js";

const D = "com.brianeiler.sparkdeck.sdPlugin/imgs";
mkdirSync(`${D}/actions`, { recursive: true });
mkdirSync(`${D}/plugin`, { recursive: true });
const FONT = "'Helvetica Neue', Helvetica, Arial, sans-serif";

for (const key of KEYS) {
	// Generic art for the action list: slot names, not your node names (live keys show those from streamdeck.json).
	const { id } = key, m = { ...look(key), ...(key.kind === "hermes" ? { label: `MODEL ${key.model + 1}` } : {}) };
	const top = key.kind === "hermes" ? "LLM" : `NODE ${key.node + 1}`;
	writeFileSync(`${D}/actions/${id}.svg`, `<svg xmlns="http://www.w3.org/2000/svg" width="144" height="144" viewBox="0 0 144 144">
<rect x="3" y="3" width="138" height="138" rx="14" fill="#14181e" stroke="${m.color}" stroke-width="6"/>
<text x="72" y="27" text-anchor="middle" font-family="${FONT}" font-weight="800" font-size="16" letter-spacing="2" fill="#ffffff">${top}</text>
<circle cx="72" cy="72" r="22" fill="none" stroke="${m.color}" stroke-width="7"/><rect x="68.5" y="42" width="7" height="30" rx="3.5" fill="${m.color}"/>
<text x="72" y="126" text-anchor="middle" font-family="${FONT}" font-weight="700" font-size="${Math.min(26, Math.floor(128 / (m.label.length * 0.72)))}" fill="#c9ced6">${m.label}</text>
</svg>`);
}
const mark = (size) => `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 144 144">
<circle cx="72" cy="78" r="44" fill="none" stroke="#ffffff" stroke-width="12"/><rect x="65" y="16" width="14" height="62" rx="7" fill="#ffffff"/>
</svg>`;
writeFileSync(`${D}/plugin/category-icon.svg`, mark(28));
// The marketplace icon must be PNG (streamdeck validate). Rendered from SVG with macOS Quick Look (no Pillow on the Mac);
// dark rounded tile so the white mark shows. 144 px + 288 px @2x, like the Cyberpunk plugin.
const tile = `<svg xmlns="http://www.w3.org/2000/svg" width="288" height="288" viewBox="0 0 144 144">
<rect width="144" height="144" rx="24" fill="#14181e"/><g transform="translate(22 18) scale(0.7)">${mark(144).replace(/<\/?svg[^>]*>/g, "")}</g></svg>`;
const tmp = mkdtempSync(join(tmpdir(), "sparkdeck-"));
writeFileSync(join(tmp, "marketplace.svg"), tile);
for (const [size, name] of [[144, "marketplace.png"], [288, "marketplace@2x.png"]]) {
	execFileSync("/usr/bin/qlmanage", ["-t", "-s", String(size), "-o", tmp, join(tmp, "marketplace.svg")], { stdio: "ignore" });
	execFileSync("/usr/bin/sips", ["-z", String(size), String(size), join(tmp, "marketplace.svg.png"), "--out", `${D}/plugin/${name}`], { stdio: "ignore" });
}
rmSync(tmp, { recursive: true, force: true });
console.log("icons written");
