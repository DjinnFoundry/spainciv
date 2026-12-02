// «Paraguas sí o no» (DECISIONS A110, E323-E326): the tooltip lines of the static lens "paraguas" in lenses.json, on a
// map that has it (Spain). The lens paints itself like any other; this only sets lens.tip(i): one wet day in how many,
// the verdict, and the WMO station of the hex with its own figure, plus the verdict that figure would give when it is
// not the hex's. No layer, no repaint, no file to fetch, so A18 and A26 are untouched. The rules live in model.js.
import { t } from "../../i18n.js";
import { fixed } from "../../format.js";
import * as M from "./model.js";

export function install(app) {
  const lens = app.lensById.get("paraguas");
  if (!lens) return;
  const at = M.stationIndex(lens.stations);
  const station = (s, answer) => {
    const own = M.verdict(s.days, lens.verdicts);
    const line = t("paraguas.tip.station", { name: s.name, days: fixed(s.days, 1) });
    return own && own !== answer ? `${line} · ${t("paraguas.tip.stationVerdict", { answer: own })}` : line;
  };
  lens.tip = (i) => {
    const days = lens.values[i];
    if (days == null) return null;
    const n = M.every(days, lens.year_days);
    const answer = M.verdict(days, lens.verdicts);
    return [
      n == null ? null : t("paraguas.tip.every", { n: fixed(n, M.everyDigits(n)) }),
      answer == null ? null : t("paraguas.tip.verdict", { answer }),
      ...(at.get(i) ?? []).map((s) => station(s, answer)),
    ].filter(Boolean);
  };
}
