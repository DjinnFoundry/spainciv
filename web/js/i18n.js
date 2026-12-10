// Interface strings in the country's language (world.json country.lang, or the page's <script id="country-page">, or the
// language picked on a country published in several, app/country.js).
//
// Each language is one table in i18n/<lang>.js: {key: string | {one, other}}. English is the original usaciv text and
// the fallback for any key a table lacks. The Spanish table is written for Spain, the only Spanish map. English on
// another country's map takes that country's own strings first, where the usaciv English speaks of the United States
// (counties, the ACS, dollars): i18n/en-ES.js for Spain in English. A string may hold HTML (the tables are ours) and {name} placeholders; the
// values passed in are inserted as they are, so callers escape data with format.js esc() first. A {one, other} entry
// is picked by vars.n with the language's plural rules. Call t() when rendering, never at module load: the country
// (and so the language) is only known once main.js has read world.json.
import { country } from "./app/country.js";
import { TABLES, VARIANTS, loadRest, loadTables } from "./i18n/all.js";

// The languages this build can show: all.js has every table; the package's lazy.js loads them on demand.
const LANGS = ["en", "es"];
export const lang = () => (LANGS.includes(country().lang) ? country().lang : "en");
const variantKey = () => `${lang()}-${String(country().id).toUpperCase()}`;
const variant = () => VARIANTS[variantKey()];

/** The strings the page's language needs outside the extensions: at once from web/js, fetched in the package
 *  (i18n/lazy.js). Await it before the first t(). */
export const loadStrings = () => loadTables(lang(), variantKey());
/** The extensions' strings too: await it before an extension's first t(). */
export const loadAllStrings = () => loadStrings().then(() => loadRest(lang()));

const plurals = new Map();
function pluralForm(n) {
  const l = lang();
  if (!plurals.has(l)) plurals.set(l, new Intl.PluralRules(l));
  return plurals.get(l).select(n);
}

/** The string for `key`, with {placeholders} filled from `vars`. An unknown key comes back as the key itself. */
export function t(key, vars) {
  let s = variant()?.[key] ?? TABLES[lang()]?.[key] ?? TABLES.en?.[key];
  if (s == null) {
    console.warn(`i18n: no string for "${key}"`);
    return key;
  }
  if (typeof s === "object") s = s[pluralForm(vars?.n ?? 0)] ?? s.other;
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] == null ? m : String(vars[k]))) : s;
}

/** Whether `key` has a string on this map (the strings some things have and others not: a lens's short label). */
export const hasString = (key) => (variant()?.[key] ?? TABLES[lang()]?.[key] ?? TABLES.en?.[key]) != null;

/** The United States text of `key` (`key.us`) on the US map, the general text elsewhere. tests/test_i18n.py checks that
 * both strings exist for every usOr() key. */
export const usOr = (key, vars) => t(country().id === "us" ? `${key}.us` : key, vars);

// The static text of web/index.html, which is written in English for the United States: [selector, attribute or
// null for the text, key]. Another language replaces it when the page starts (tests/test_i18n.py checks that every
// English entry still matches index.html).
export const PAGE_STRINGS = [
  ["#yields", "aria-label", "page.yields"],
  ["#search-input", "placeholder", "page.search.placeholder"],
  ["#search-input", "aria-label", "page.search.label"],
  ["#btn-share", "aria-label", "page.share.label"],
  ["#btn-share", "title", "page.share.title"],
  ["#btn-help", "aria-label", "page.help.label"],
  ["#btn-help", "title", "page.help.title"],
  ["#btn-pedia", "aria-label", "page.pedia.label"],
  ["#btn-pedia", "title", "page.pedia.title"],
  ["#city-panel", "aria-label", "page.panel"],
  ["#lens-picker", "aria-label", "page.lensPicker"],
  ["#legend", "aria-label", "page.legend"],
  ["#lens-dock", "aria-label", "page.lensDock"],
  ["#btn-res", "aria-label", "page.res.label"],
  ["#btn-res", "title", "page.res.title"],
  ["#minimap", "aria-label", "page.minimap"],
  ["#btn-minimap", "aria-label", "page.minimap.show"],
  ["#search-results", "aria-label", "page.searchResults"],
  ["#share-pop", "aria-label", "page.sharePop"],
  ["#yield-report", "aria-label", "page.report"],
  ["#pedia .modal-card", "aria-label", "page.pedia"],
  ["#pedia [data-close]", "aria-label", "page.pedia.close"],
  ["#pedia-nav", "aria-label", "page.pedia.nav"],
  ["#loading", null, "page.loading"],
];

/** Put index.html's static text in the country's language (nothing to do for the US English). */
export function translatePage(doc = globalThis.document) {
  if ((lang() === "en" && !variant()) || !doc) return;
  for (const [sel, attr, key] of PAGE_STRINGS) {
    const el = doc.querySelector(sel);
    if (!el) continue;
    if (attr) el.setAttribute(attr, t(key));
    else el.textContent = t(key);
  }
}
