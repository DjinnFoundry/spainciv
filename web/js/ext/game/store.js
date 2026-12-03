// The game's entries in localStorage, `${product}.<name>`: "game" (index.js: today's games, the stats, the album and the
// advisors' favor; favor.js reads it, so the advisors' panels read the favor without loading the game, DECISIONS A144)
// and "partida" (partidaPanel.js). Without storage every read gives {} and every write is lost.
import { country } from "../../app/country.js";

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
