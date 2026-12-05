// «Llevar mi progreso» / "Take my progress" (the diary's fold): everything this browser keeps for the site, the
// localStorage entries named `${product}.<name>` (the game, the diary, «Tres ciudades», the advisors' visits, the
// Camino, the explored land, the expeditions…), saved as a JSON file and read back on another browser or device.
// Only the file's shape is checked here. Every module already reads its entry through its own normalize(), because
// localStorage is the visitor's to edit: an entry a tampered file brings is cleaned up when it is read, as a tampered
// entry would be, and a name no module reads is never read. No DOM; diaryPanel.js draws the fold.

export const FORMAT = 1;
/** Larger files are refused: what the site keeps is a few hundred kB at most. */
export const MAX_CHARS = 4_000_000;
const PROBE = /\.probe$/; // gameStore.canStore()'s probe, removed as soon as it is written
const NAME = /^[\w.-]{1,64}$/;

const prefixOf = (product) => `${product}.`;

/** The file's content: {product, format, items: {name: the stored string}}. */
export function collect(storage, product) {
  const prefix = prefixOf(product), items = {};
  for (let k = 0; k < (storage?.length ?? 0); k++) {
    const key = storage.key(k);
    const name = key?.startsWith(prefix) ? key.slice(prefix.length) : null;
    if (name && NAME.test(name) && !PROBE.test(name)) items[name] = storage.getItem(key);
  }
  return { product, format: FORMAT, items };
}

/** The items of a file's text for `product`, or null when it is not such a file (another site's, a later format, too
 *  large, not JSON). Names that are not a plain name and values that are not strings are left out. */
export function parse(text, product) {
  if (typeof text !== "string" || text.length > MAX_CHARS) return null;
  let doc;
  try {
    doc = JSON.parse(text);
  } catch {
    return null;
  }
  if (!doc || doc.product !== product || doc.format !== FORMAT || !doc.items || typeof doc.items !== "object") return null;
  const items = Object.fromEntries(Object.entries(doc.items)
    .filter(([name, v]) => NAME.test(name) && !PROBE.test(name) && typeof v === "string"));
  return Object.keys(items).length ? items : null;
}

/** Writes `items` over what this browser keeps (an entry the file does not have is left as it is); how many were
 *  written. A write the browser refuses stops there. */
export function restore(storage, product, items) {
  let n = 0;
  try {
    for (const [name, v] of Object.entries(items)) {
      storage.setItem(prefixOf(product) + name, v);
      n++;
    }
  } catch {
    /* storage full or refused: what was written stays */
  }
  return n;
}
