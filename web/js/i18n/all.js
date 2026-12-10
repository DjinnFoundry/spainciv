// Every language's table, imported statically: web/js as a local server and the tests load it module by module. The
// package swaps this module for lazy.js, which brings only the page's language (pipeline/bundle.mjs, DECISIONS A488).
import en from "./en.js";
import es from "./es.js";
import enES from "./en-ES.js";

export const TABLES = { en, es };
/** A language's strings for one country's map, by `<lang>-<COUNTRY ID>`, over that language's table. */
export const VARIANTS = { "en-ES": enES };

/** Nothing to wait for: every table is in. */
export const loadTables = () => Promise.resolve();
export const loadRest = () => Promise.resolve();
