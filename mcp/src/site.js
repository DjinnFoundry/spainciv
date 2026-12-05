// The published site's data, as the web app loads it: data/<name>.json with the overlay of the chosen language
// (web/js/app/data.js overlay), lens values and names from data/lenses/<id>.json and its overlay
// (web/js/app/lensValues.js), and the country
// and language every web module reads through app/country.js. The fetch is injected: a disk-cached fetch of
// spainciv.djinnfoundry.com in node (node/fetch.js), the Cache API in the Worker (worker/index.js), a folder in tests.
import { setCountry } from "../../web/js/app/country.js";
import { overlay } from "../../web/js/app/data.js";
import { createLensValues, spreadByState } from "../../web/js/app/lensValues.js";

export const LANGS = Object.freeze(["es", "en"]);
export const DATA_LANG = "es"; // the language of the data files; English comes as an overlay beside each
const LOCALE = { es: "es-ES", en: "en-IE" }; // the site's own number locales (pipeline/countries/spain.py)

/**
 * The data of one language. fetchJSON(path) → a fresh parse of data/<path>.json (a fresh object every call: an
 * overlay changes what it gets). Every file is asked for once per site; a failure is forgotten, so the next call
 * asks again.
 */
export function createSite({ fetchJSON, lang = DATA_LANG, base = "https://spainciv.djinnfoundry.com" }) {
  if (!LANGS.includes(lang)) throw new Error(`lang must be one of ${LANGS.join(", ")}`);
  const memo = new Map();
  const once = (key, load) => {
    if (!memo.has(key)) memo.set(key, load().catch((err) => { memo.delete(key); throw err; }));
    return memo.get(key);
  };
  /** data/<name>.json in this site's language. */
  const data = (name) => once(name, async () => {
    if (lang === DATA_LANG) return fetchJSON(name);
    const [doc, patch] = await Promise.all([fetchJSON(name), fetchJSON(`${name}.${lang}`)]);
    return overlay(doc, patch);
  });
  /** data/<path>.json as it is: numbers with no language (a folder of data/: vida/, elecciones_cuotas/). */
  const numbers = (path) => once(`#${path}`, () => fetchJSON(path));

  const lensMap = () => once("#lensMap", async () => {
    const [doc, world] = await Promise.all([data("lenses"), data("world")]);
    const byId = new Map(doc.lenses.map((l) => [l.id, l]));
    // A province lens that lenses.json carries whole: spread over the hexes as main.js does when it loads.
    for (const l of doc.lenses) if (l.values_by === "state" && Array.isArray(l.values)) l.values = spreadByState(l.values, world.owner);
    return { doc, byId, values: createLensValues({ fetchJSON: data, owner: world.owner, byId: (id) => byId.get(id), warn: () => {} }) };
  });

  return {
    lang, base, data, numbers,
    /** Map id → lens, as lenses.json lists them (values not loaded yet for a lens with `values_from`). */
    async lenses() { return (await lensMap()).byId; },
    /** lenses.json's groups, in the picker's order. */
    async groups() { return (await lensMap()).doc.groups; },
    /** The values of lenses `ids` (one per hex; a province lens spread over its hexes), loaded once. Throws on a lens
     *  whose file failed, so no tool answers with a lens it could not read. */
    async lensValues(ids) {
      const { values, byId } = await lensMap();
      const got = await values(ids);
      ids.forEach((id, k) => { if (byId.has(id) && !got[k]) throw new Error(`the values of lens ${id} did not load`); });
      return got;
    },
    /** Make the web modules speak this site's language: call right before synchronous code that formats or reads
     *  t() (the country is one module-level value of app/country.js, so it is set again before each use). */
    async speak() {
      const world = await data("world");
      return () => setCountry({ country: { ...world.country, lang, locale: LOCALE[lang] } }, null);
    },
  };
}

/** One site per language over the same fetch. */
export function createSites(opts) {
  const sites = new Map();
  return (lang = DATA_LANG) => {
    if (!sites.has(lang)) sites.set(lang, createSite({ ...opts, lang }));
    return sites.get(lang);
  };
}
