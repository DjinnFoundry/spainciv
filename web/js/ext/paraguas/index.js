// «Paraguas sí o no» (DECISIONS A110, E323-E326): the tooltip lines of the static lens "paraguas" in lenses.json, on a
// map that has it (Spain). The lens paints itself like any other; this only sets lens.tip(i): one wet day in how many,
// the verdict, and the WMO station of the hex with its own figure. No layer, no repaint, no file to fetch, so A18 and
// A26 are untouched. The rules live in model.js.
import { t } from "../../i18n.js";
import { fixed } from "../../format.js";
import * as M from "./model.js";

export function install(app) {
  const lens = app.lensById.get("paraguas");
  if (!lens) return;
  const at = M.stationIndex(lens.stations);
  lens.tip = (i) => {
    const days = lens.values[i];
    if (days == null) return null;
    const n = M.every(days);
    return [
      n == null ? null : t("paraguas.tip.every", { n: fixed(n, n < 10 ? 1 : 0) }),
      M.verdict(days, lens.verdicts),
      ...(at.get(i) ?? []).map((s) => t("paraguas.tip.station", { name: s.name, days: fixed(s.days, 1) })),
    ].filter(Boolean);
  };
}
