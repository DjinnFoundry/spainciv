// The game's entry in localStorage, `${product}.game`: today's games, the stats, the album and the advisors' favor.
// index.js writes it (merging with what another tab saved) and favor.js reads it, so the advisors' panels can read the
// favor without loading the game (DECISIONS A144). Without storage every read gives {} and every write is lost.
import { country } from "../../app/country.js";

export const storeKey = () => `${country().product}.game`;
export function loadSaved() {
  try {
    const s = JSON.parse(globalThis.localStorage?.getItem(storeKey()) || "null");
    return s && typeof s === "object" ? s : {};
  } catch {
    return {}; // storage blocked or unreadable: a fresh game
  }
}
export function save(s) {
  try {
    globalThis.localStorage?.setItem(storeKey(), JSON.stringify(s));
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
