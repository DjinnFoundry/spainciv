// The game's entries in localStorage, `${product}.<name>`: "game" (ext/game/index.js: today's games, the stats, the
// album and the advisors' favor), "partida" (ext/game/partidaPanel.js) and "consejeros" (ext/game/visits.js: the days
// each advisor's panel was opened, DECISIONS A345). Without storage every read gives {} and every
// write is lost. It lives outside ext/game, like day.js, because favor.js reads it for the advisors' panels, and an
// extension that needs the favor does not load another extension to get it (DECISIONS A144).
import { country } from "./app/country.js";
import { safeStorage } from "./app/storage.js";

export const storeKey = (name = "game") => `${country().product}.${name}`;
export function loadSaved(name = "game") {
  try {
    const s = JSON.parse(safeStorage()?.getItem(storeKey(name)) || "null");
    return s && typeof s === "object" ? s : {};
  } catch {
    return {}; // storage blocked or unreadable: a fresh game
  }
}
export function save(s, name = "game") {
  try {
    safeStorage()?.setItem(storeKey(name), JSON.stringify(s));
  } catch {
    /* not remembered */
  }
}
export function canStore() {
  try {
    const k = `${storeKey()}.probe`, s = safeStorage();
    s.setItem(k, "1");
    s.removeItem(k);
    return true;
  } catch {
    return false;
  }
}

// Asks the browser to keep this site's storage when it clears space (navigator.storage.persist): once a page, after a
// win is stored, when the player has something to lose. A browser that says no, asks the player or has no such call
// changes nothing; the answer is not read.
let kept = false;
export function keepStorage() {
  if (kept) return;
  kept = true;
  try {
    const s = globalThis.navigator?.storage;
    s?.persisted?.().then((on) => on || s.persist?.()).catch(() => {});
  } catch {
    /* no StorageManager */
  }
}
