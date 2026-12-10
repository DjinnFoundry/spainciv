// The Spanish table: one file per part of the interface (see web/js/i18n.js), in two halves for the package, which
// loads the second after the first paint (i18n/lazy.js, DECISIONS A488).
import first from "./es.first.js";
import rest from "./es.rest.js";

export default { ...first, ...rest };
