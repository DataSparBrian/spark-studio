// Reads ~/.config/spark-studio/streamdeck.json (see streamdeck.example.json). Read once at plugin start: after editing
// it, restart the plugin (or the Stream Deck app). A missing or broken file leaves every key showing SET UP.
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

export const CONFIG_PATH = join(homedir(), ".config", "spark-studio", "streamdeck.json");

export function loadConfig(path = CONFIG_PATH, log = () => {}) {
	try {
		return JSON.parse(readFileSync(path, "utf8"));
	} catch (e) {
		log(`no usable ${path}: ${e.message}`);
		return {};
	}
}
