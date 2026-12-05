// The data files in the chosen language. A country published in several languages writes each file's texts in its
// first language and, next to it, an overlay per other language with only the texts that differ, at the same path
// (pipeline/core/lang.py): data/lenses.json + data/lenses.en.json = the lenses in English. The numbers are shared.
// A packaged site (pipeline/assets.py) serves each file under a name with its content's hash too, which a browser keeps
// a year: the page settings' `data_hashes` ({path: hash}) say it, and the file is asked for there. A hashed name that
// is gone (HTTP 404: the site was deployed again since the page loaded) reloads the page (app/stale.js, A480).
import { country } from "./country.js";
import { recover } from "./stale.js";

/** Lay `patch` over `data` in place: a string replaces the text at its path; an object key indexes a list or an
 *  object. Returns `data`. */
export function overlay(data, patch) {
  for (const [k, v] of Object.entries(patch || {})) {
    if (v && typeof v === "object" && data[k] && typeof data[k] === "object") overlay(data[k], v);
    else data[k] = v;
  }
  return data;
}

/** data/<path>.json, from its hashed copy when the page names one. */
async function fetchJSON(path) {
  const hash = country().data_hashes?.[path];
  const r = await fetch(hash ? `a/data/${path}.${hash}.json` : `data/${path}.json`);
  if (!r.ok) {
    if (hash && r.status === 404) await recover();
    throw new Error(`data/${path}.json: HTTP ${r.status}`);
  }
  return r.json();
}

const MISSING = /HTTP 404|not in this map/; // a file the map does not have, as fetchJSON and loadData say it

/** `load(name)` → Promise, one request per name and remembered. A failed request (offline, blocked, a server error)
 *  is forgotten, so the next call asks again; a file the map does not have (HTTP 404, or not in its list) stays null.
 *  Either failure resolves to null. */
export function loadOnce(load) {
  const loads = new Map();
  return (name) => {
    if (!loads.has(name)) {
      loads.set(name, load(name).catch((err) => {
        if (!MISSING.test(String(err?.message))) loads.delete(name);
        return null;
      }));
    }
    return loads.get(name);
  };
}

/** `load()` once while it holds: the call → its promise, handed out again while it is on its way or once it has given
 *  something. A load that rejects or gives null (or undefined) is forgotten, so the next call loads again: an
 *  extension's file after a failed request, which app.loadData forgets too (loadOnce). An extension's load returns
 *  what it loaded, or null when it failed. */
export function retrying(load) {
  let pending = null;
  return () => {
    if (!pending) {
      const mine = (pending = new Promise((resolve) => resolve(load())));
      const forget = () => { if (pending === mine) pending = null; };
      mine.then((v) => { if (v == null) forget(); }, forget);
    }
    return pending;
  };
}

/** data/<path>.json as it is, with no language overlay: numbers in a folder of data/ (vida/, elecciones_cuotas/). */
export const loadNumbers = fetchJSON;

/** data/<name>.json, with the overlay of the chosen language when it is not the data's own. `name` may be in a folder
 *  of data/ whose files all have overlays (a lens file, "lenses/<id>"; DECISIONS A466). */
export async function loadData(name) {
  const c = country();
  // A site that lists its data files (page settings `data`) has no other: an optional US-only file is not asked for.
  // The list names the files at the top of data/; a lens file is there when lenses.json names it.
  if (c.data && !name.includes("/") && !c.data.includes(name)) throw new Error(`data/${name}.json: not in this map`);
  const lang = c.data_lang && c.lang !== c.data_lang ? c.lang : null;
  if (!lang) return fetchJSON(name);
  const over = `${name}.${lang}`;
  // A listed file is there, and so is its overlay: both at once, a round trip less (DECISIONS A307). Without a list,
  // the file first: a file a country lacks (404) has no overlay either.
  if (c.data) {
    const [data, patch] = await Promise.all([fetchJSON(name), fetchJSON(over)]);
    return overlay(data, patch);
  }
  return overlay(await fetchJSON(name), await fetchJSON(over));
}
