// The game's entries in localStorage, `${product}.<name>`: "game" (ext/game/index.js: today's games, the stats, the
// album and the advisors' favor) and "partida" (ext/game/partidaPanel.js). Without storage every read gives {} and every
// write is lost. It lives outside ext/game, like day.js, because favor.js reads it for the advisors' panels, and an
// extension that needs the favor does not load another extension to get it (DECISIONS A144).
import { country } from "./app/country.js";

export const storeKey = (name = "game") => `${country().product}.${name}`;
export function loadSaved(name = "game") {
  try {
    const s = JSON.parse(globalThis.localStorage?.getItem(storeKey(name)) || "null");
    return s && typeof s === "object" ? s : {};
  } catch {
    return {}; // storage blocked or unreadable: a fresh game
  }
}
export function save(s, name = "game") {
  try {
    globalThis.localStorage?.setItem(storeKey(name), JSON.stringify(s));
  } catch {
    /* not remembered */
  }
}
export function canStore() {
  try {
    const k = `${storeKey()}.probe`;
    globalThis.localStorage.setItem(k, "1");
    globalThis.localStorage.removeItem(k);
    return true;
  } catch {
    return false;
  }
}
