// The tables of i18n/all.js, for the package (pipeline/bundle.mjs puts this module in all.js's place, DECISIONS A488):
// empty until loadTables(lang, variant) has brought the first half of the page's language (<lang>.first.js, what the
// code outside the extensions uses) and its country's variant, and loadRest(lang) the second (<lang>.rest.js, the
// extensions'), merged into the same table. Spain in Spanish needs es alone: the keys it lacks end in .us, the United
// States' (tests/test_i18n.py). The page preloads the first half of its data language; boot.js asks for another.
import { fresh } from "../app/stale.js";

export const TABLES = {};
export const VARIANTS = {};

const FIRST = { en: () => fresh(import("./en.first.js")), es: () => fresh(import("./es.first.js")) };
const REST = { en: () => fresh(import("./en.rest.js")), es: () => fresh(import("./es.rest.js")) };
const VARIANT = { "en-ES": () => fresh(import("./en-ES.js")) };
const loads = new Map(); // loader → Promise, kept once resolved: boot.js and main.js share one fetch

function once(loader, done) {
  if (!loader) return Promise.resolve();
  if (!loads.has(loader)) {
    const p = loader().then((m) => done(m.default));
    p.catch(() => loads.delete(loader)); // a failed load is tried again by the next caller
    loads.set(loader, p);
  }
  return loads.get(loader);
}
const into = (table, name) => (strings) => { table[name] = Object.assign(table[name] ?? {}, strings); };

/** Bring the first half of `lang` and, if there is one, the table of `variant` (`<lang>-<COUNTRY ID>`). */
export const loadTables = (lang, variant) =>
  Promise.all([once(FIRST[lang], into(TABLES, lang)), once(VARIANT[variant], into(VARIANTS, variant))]);

/** Bring the second half of `lang`. */
export const loadRest = (lang) => once(REST[lang], into(TABLES, lang));
