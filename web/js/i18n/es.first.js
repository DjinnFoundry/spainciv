// The Spanish table's parts that the code outside the extensions uses, what the first paint needs
// (tests/test_i18n.py checks which; web/js/i18n.js, i18n/lazy.js).
import core from "./es/core.js";
import app from "./es/app.js";
import lines from "./es/lines.js";
import lensLabels from "./es/lensLabels.js";

export default { ...core, ...app, ...lines, ...lensLabels };
