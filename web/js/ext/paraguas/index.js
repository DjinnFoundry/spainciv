// «Paraguas sí o no» (DECISIONS A110, E323-E326): the tooltip lines of the static lens "paraguas" in lenses.json, on a
// map that has it (Spain). The lens paints itself like any other categorical lens, and the tooltip names the hex's
// verdict with its cut; this only sets lens.tip(i): the hex's days and one wet day in how many, and the WMO station of
// the hex with its own figure, plus the verdict that figure would give when it is not the hex's. No layer, no repaint,
// no file to fetch, so A18 and A26 are untouched. The rules live in model.js.
import { t } from "../../i18n.js";
import { fixed, int } from "../../format.js";
import * as M from "./model.js";

export function install(app) {
  const lens = app.lensById.get("paraguas");
  if (!lens) return;
  const at = M.stationIndex(lens.stations);
  const station = (s, own) => {
    const its = M.verdict(s.days, lens.categories);
    const line = t("paraguas.tip.station", { name: s.name, days: fixed(s.days, 1) });
    return its && its !== own ? `${line} · ${t("paraguas.tip.stationVerdict", { answer: its.answer })}` : line;
  };
  lens.tip = (i) => {
    const days = lens.days?.[i];
    if (days == null) return null;
    const n = M.every(days, lens.year_days);
    const own = M.verdict(days, lens.categories);
    return [
      t("paraguas.tip.days", { days: int(days) }) + (n == null ? "" : ` · ${t("paraguas.tip.every", { n: fixed(n, M.everyDigits(n)) })}`),
      ...(at.get(i) ?? []).map((s) => station(s, own)),
    ];
  };
}
