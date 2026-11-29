// Everything that touches the outside world. Absolute paths: the Stream Deck app gives plugins a minimal PATH.
// All control goes through the same node scripts the Mac launchers use (~/studio/*.sh), so behaviour matches.
// Each host gets its own local tunnel port (HOSTS[host].port -> host's 127.0.0.1:8188), so both can be open at once.
import { execFile } from "node:child_process";
import { HOSTS, refusal } from "./state.js";

const sshArgs = (host) => ["-o", "BatchMode=yes", "-o", "ConnectTimeout=5", HOSTS[host].ssh];
const fwd = (host) => `${HOSTS[host].port}:127.0.0.1:8188`;
export const studioUrl = (host) => `http://127.0.0.1:${HOSTS[host].port}/`;

export function run(file, args, timeoutMs = 30000) {
	return new Promise((resolve) => {
		execFile(file, args, { timeout: timeoutMs }, (err, stdout, stderr) =>
			resolve({ ok: !err, code: err?.code ?? 0, out: String(stdout).trim(), err: String(stderr).trim() }));
	});
}

export const remote = (host, cmd, timeoutMs) => run("/usr/bin/ssh", [...sshArgs(host), cmd], timeoutMs);

export async function status(host) {
	const r = await remote(host, "studio/status.sh", 10000);
	if (!r.ok) return { error: r.err || `ssh exit ${r.code}` };
	try {
		return JSON.parse(r.out.split("\n").pop());
	} catch {
		return { error: `bad status: ${r.out.slice(0, 80)}` };
	}
}

async function tunnelUp(host) {
	const l = await run("/usr/sbin/lsof", ["-nP", `-iTCP:${HOSTS[host].port}`, "-sTCP:LISTEN"], 5000);
	if (l.ok && l.out) return { ok: true };
	return run("/usr/bin/ssh", ["-f", "-N", "-o", "ExitOnForwardFailure=yes", "-L", fwd(host), HOSTS[host].ssh], 20000);
}

const fail = (r, host) => ({ ok: false, msg: refusal(`${r.out}\n${r.err}`, host), detail: r.err || r.out });

// One function per tap result. Each returns {ok, msg}: msg is the short text shown on refusal/failure.
export const ops = {
	async startStudio(host, lab) {
		const r = await remote(host, lab ? "studio/studio-up.sh --lab" : "studio/studio-up.sh", 240000);
		if (!r.ok) return fail(r, host);
		const t = await tunnelUp(host);
		if (!t.ok) return { ok: false, msg: "NO TUNNEL", detail: t.err };
		await run("/usr/bin/open", ["-na", "Google Chrome", "--args", "--incognito", studioUrl(host)], 15000);
		return { ok: true };
	},
	async stopStudio(host) {
		const r = await remote(host, "studio/studio-down.sh", 60000);
		await run("/usr/bin/pkill", ["-f", fwd(host)], 5000); // tunnel; exit 1 = none running
		return r.ok ? { ok: true } : { ok: false, msg: "STOP FAILED", detail: r.err || r.out };
	},
	async startHermes(host, variant) {
		// variant comes from the owner's streamdeck.json, never from the network; still restrict it to a bare word
		if (variant && !/^[a-z0-9-]+$/i.test(variant)) return { ok: false, msg: "FAILED", detail: `bad variant ${variant}` };
		const r = await remote(host, variant ? `studio/hermes-up.sh ${variant}` : "studio/hermes-up.sh", 30000);
		return r.ok ? { ok: true } : fail(r, host);
	},
	async stopHermes(host) {
		const r = await remote(host, "studio/hermes-down.sh", 90000);
		return r.ok ? { ok: true } : { ok: false, msg: "STOP FAILED", detail: r.err || r.out };
	},
};
