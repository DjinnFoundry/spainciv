// The first script of the page, a few hundred bytes with what it imports: it asks for the interface strings of the
// page's language while main.js and its graph still load (i18n/lazy.js in the package, DECISIONS A488). main.js waits
// for the same load; from web/js, where every table is already in, this does nothing.
import { loadStrings } from "./i18n.js";

loadStrings();
