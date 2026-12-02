// «Por dónde empezar» without the DOM (web/js/ext/welcome/index.js): which doors the map has, whether the card shows,
// and the visitor's "seen" mark in localStorage.
import { t } from "../../i18n.js";

// Raise it when the card changes enough to show it again to those who closed the old one.
export const STORE_VERSION = 1;
export const storeKey = (product) => `${product}.welcome`;

/** Whether the visitor closed this version of the card; storage that throws or is missing counts as not seen. */
export function seen(storage, product) {
  try {
    return storage?.getItem(storeKey(product)) === String(STORE_VERSION);
  } catch {
    return false;
  }
}

/** Mark the card as seen; without storage it shows again on the next plain visit, and nothing else changes. */
export function remember(storage, product) {
  try {
    storage?.setItem(storeKey(product), String(STORE_VERSION));
  } catch {
    /* private mode or blocked storage */
  }
}

/** A link that opens a view (a lens, a place, the game, a camera): any hash key but the interface language. */
export function linkHasState(hash) {
  try {
    return [...new URLSearchParams(String(hash || "").replace(/^#/, "")).keys()].some((k) => k && k !== "lang");
  } catch {
    return false;
  }
}

/** The doors of the card, in order, each only if the map has what it opens: the daily game, «¿Dónde te mudarías?»,
 *  the advisors. {id, title, body, go()} */
export function doors(app) {
  return [
    { id: "game", ok: () => app.hasMode?.("game"), title: () => t("game.title"), body: () => t("welcome.game.body"),
      go: () => app.setMode("game") },
    { id: "mudarte", ok: () => app.lensById?.has("mudarte"), title: () => t("mudarte.lens"), body: () => t("welcome.mudarte.body"),
      go: () => app.setLens(app.lensById.get("mudarte")) },
    { id: "advisors", ok: () => app.hasMode?.("advisor"), title: () => t("adv.button"), body: () => t("welcome.advisors.body"),
      go: () => app.setMode("advisor", {}) },
  ].filter((d) => d.ok()).map(({ id, title, body, go }) => ({ id, title: title(), body: body(), go }));
}

/** The card shows by itself on a plain visit (no view in the link) to a page that enables it, with a door to open,
 *  until the visitor closes it once. */
export function shouldShow({ flag, hash, storage, product, doors: list }) {
  return !!flag && list.length > 0 && !linkHasState(hash) && !seen(storage, product);
}
