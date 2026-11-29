// What's new without the DOM (tests/test_novedades_js.py runs it in node): the URL value, which items a visitor has
// not opened, the stored seen list and what a click on an item or one of its lines does. The items are those of
// novedades.json (docs/DATA_CONTRACTS.md).

/** The hash value of the key `novedades`: null (closed), or {id} with the item a link asks for (null for "1"). An
 *  id the feed does not have is dropped later, by `pick`. */
export function parseHash(v) {
  if (v == null) return null;
  const s = String(v);
  return { id: s === "" || s === "1" ? null : s };
}

/** The item of `id` in the feed, or null. */
export const pick = (items, id) => (id == null ? null : items.find((it) => it.id === id) ?? null);

/** The seen list stored under `key`: {ok, first, seen}. ok is false when the storage cannot be read (blocked,
 *  absent), so there is no dot that could never be cleared. first is true when there is no list to read (a first
 *  visit, or a value that is not one): nothing is new to that visitor, so the feed records what it has and shows no
 *  dot and no badges (`firstVisit`). */
export function readSeen(storage, key) {
  let raw;
  try {
    if (!storage) return { ok: false, first: false, seen: [] };
    raw = storage.getItem(key);
  } catch {
    return { ok: false, first: false, seen: [] };
  }
  try {
    const v = JSON.parse(raw || "null");
    if (!Array.isArray(v?.seen)) return { ok: true, first: true, seen: [] };
    return { ok: true, first: false, seen: v.seen.filter((x) => typeof x === "string") };
  } catch {
    return { ok: true, first: true, seen: [] };
  }
}

/** Store `seen` under `key`; false when the storage refuses. */
export function writeSeen(storage, key, seen) {
  try {
    storage.setItem(key, JSON.stringify({ seen }));
    return true;
  } catch {
    return false;
  }
}

/** The ids of `items` that are not in `seen`, in feed order. */
export const newIds = (items, seen) => {
  const s = new Set(seen);
  return items.map((it) => it.id).filter((id) => !s.has(id));
};

/** Whether the button shows its dot: the storage works, the visitor has a seen list and some item is not in it. */
export const showDot = (items, { ok, first, seen }) => ok && !first && newIds(items, seen).length > 0;

/** The ids to badge as new when the feed opens: none on a first visit or without storage, else those not seen. */
export const freshIds = (items, { ok, first, seen }) => (ok && !first ? newIds(items, seen) : []);

/** On a first visit, store every id the feed has as seen, so only ids a later build adds count as new. Returns the
 *  seen state to use from then on. */
export function firstVisit(storage, key, items, read) {
  if (!read.ok || !read.first) return read;
  const seen = seenAfterOpening(items);
  return writeSeen(storage, key, seen) ? { ok: true, first: false, seen } : read;
}

/** The list to store once the feed has been opened: every item it has now, so ids of items gone drop out and the
 *  list never grows. */
export const seenAfterOpening = (items) => [...new Set(items.map((it) => it.id))];

/** What a click on an item's headline (no `line`) or on one of its lines does: {highlight, lens, open}. highlight is
 *  {cells, states} as Sets (render/overlays.js) or null without a place; lens the item's plain lens id or null; open
 *  the hash params of a lens with its own panel (only the item's, for its own button). */
export function action(item, line = null) {
  const at = line ?? item;
  const cells = at.cells ?? [], states = at.states ?? [];
  return {
    highlight: cells.length || states.length ? { cells: new Set(cells), states: new Set(states) } : null,
    lens: item.lens ?? null,
    open: line ? null : item.open ?? null,
  };
}

/** The lens step of a click: `want` the item's plain lens (null without one), `current` the lens on the map, `putOn`
 *  the lens the feed last put on. Returns {set, putOn}: set is the lens id to put on, null to take the lens off, or
 *  undefined to leave it. An item without a lens takes off only the feed's own lens, so the colours of the item before
 *  it do not stay under it, and a lens the visitor chose stays. */
export function lensStep(want, current, putOn) {
  if (want) return { set: want === current ? undefined : want, putOn: want };
  if (putOn && current === putOn) return { set: null, putOn: null };
  return { set: undefined, putOn };
}

/** The hash that opens an item's `open` params from the current hash: the params set, the feed's own key left out,
 *  the rest (the camera) kept. */
export function openHash(hash, open) {
  const p = new URLSearchParams(String(hash || "").replace(/^#/, ""));
  p.delete("novedades");
  for (const [k, v] of Object.entries(open || {})) p.set(k, String(v));
  const s = p.toString();
  return s ? `#${s}` : "";
}
