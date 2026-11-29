// Spark Deck: toggle keys (Studio, LAB, LLM model per host - see KEYS / streamdeck.json) that show live state and
// start/stop on tap.
// Tap OFF -> start. Tap ON -> "TAP AGAIN" for 3 s, a second tap stops (studio stops erase that session's data).
// A key that can't start because the other side holds its host's memory shows why and refuses; nothing is auto-killed.
// Hosts are independent: each has its own status poll, interlock and tunnel port.
import streamDeck, { SingletonAction } from "@elgato/streamdeck";
import { keySvg } from "./render.js";
import { ops, status } from "./remote.js";
import { loadConfig } from "./config.js";
import { applyConfig, KEYS, tapAction, view } from "./state.js";

applyConfig(loadConfig(undefined, (m) => streamDeck.logger.warn(m)));

const POLL_MS = 5000, CONFIRM_MS = 3000, FLASH_MS = 2500;
const st = {}; // host -> last status
const keys = []; // registered actions

class ToggleAction extends SingletonAction {
	constructor(key) {
		super();
		this.key = key;
		this.local = {};
		this.manifestId = `com.brianeiler.sparkdeck.${key.id}`;
	}
	get shown() {
		return [...this.actions].length > 0;
	}
	async paint() {
		const img = keySvg(view(this.key, st[this.key.host], this.local));
		for (const a of this.actions) await a.setImage(img).catch((e) => streamDeck.logger.warn(`paint: ${e}`));
	}
	async onWillAppear() {
		await this.paint();
		if (this.key.host) poll(this.key.host);
	}
	async onKeyDown(ev) {
		const L = this.local;
		const v = view(this.key, st[this.key.host], L);
		const what = tapAction(v);
		streamDeck.logger.info(`${this.key.id}: tap in mode ${v.mode}/${v.state} -> ${what}`);
		if (what === "confirm") {
			L.confirmUntil = Date.now() + CONFIRM_MS;
			setTimeout(paintAll, CONFIRM_MS + 50);
		} else if (what === "start" || what === "stop") {
			L.confirmUntil = 0;
			await this.operate(what, ev.action);
		} else if (what === "refresh") {
			await poll(this.key.host);
		} else {
			await ev.action.showAlert(); // refuse / ignore
		}
		await paintAll();
	}
	async operate(what, action) {
		const L = this.local, { kind, host } = this.key;
		L.busy = what === "start" ? "STARTING" : "STOPPING";
		await paintAll();
		const fn = {
			studio: { start: () => ops.startStudio(host, false), stop: () => ops.stopStudio(host) },
			lab: { start: () => ops.startStudio(host, true), stop: () => ops.stopStudio(host) },
			hermes: { start: () => ops.startHermes(host, this.key.variant), stop: () => ops.stopHermes(host) },
		}[kind][what];
		const r = await fn();
		L.busy = null;
		if (r.ok) await action.showOk();
		else {
			streamDeck.logger.warn(`${this.key.id} ${what} failed: ${r.msg} ${r.detail ?? ""}`);
			L.flash = { text: r.msg, until: Date.now() + FLASH_MS };
			setTimeout(paintAll, FLASH_MS + 50);
			await action.showAlert();
		}
		await poll(host);
	}
}

async function paintAll() {
	for (const k of keys) await k.paint();
}

const polling = new Set();
async function poll(host) {
	if (polling.has(host)) return;
	polling.add(host);
	try {
		const next = await status(host);
		if (next.error) streamDeck.logger.warn(`status ${host}: ${next.error}`);
		st[host] = next;
	} finally {
		polling.delete(host);
	}
	await paintAll();
}

for (const k of KEYS) {
	const a = new ToggleAction(k);
	keys.push(a);
	streamDeck.actions.registerAction(a);
}
setInterval(() => {
	for (const h of new Set(keys.filter((k) => k.shown && k.key.host).map((k) => k.key.host))) poll(h);
}, POLL_MS);
streamDeck.connect();
