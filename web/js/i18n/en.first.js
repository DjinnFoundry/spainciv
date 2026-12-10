// The English table's parts that the code outside the extensions uses, what the first paint needs
// (tests/test_i18n.py checks which; web/js/i18n.js, i18n/lazy.js).
import core from "./en/core.js";
import app from "./en/app.js";
import lines from "./en/lines.js";
import lensLabels from "./en/lensLabels.js";

export default { ...core, ...app, ...lines, ...lensLabels };
