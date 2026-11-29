// The commerce advisor's block "Vehículos pesados en la red del Estado" / "Heavy vehicles on the state network", on a map whose
// data has traffic.json (Spain): the network's km and vehicle-km of 2024 with their heavy share, and the roads whose
// busiest stretch carries the most heavy vehicles. A row lights its stretch's hexes on hover and flies there on click,
// close enough to see the road.
// The arithmetic is in ext/traffic/model.js (topHeavy, totalsOf), shared with the lenses.
import { int, pct, count3 } from "../core/fmt.js";
import { country } from "../../../app/country.js";
import { barList } from "../core/charts.js";
import { section, tiles } from "../core/view.js";
import { frameBox } from "../core/frame.js";
import { t } from "../../../i18n.js";
import { topHeavy, totalsOf, cellsOf } from "../../traffic/model.js";

const TRUCK_COLOR = "#a8662a"; // the heavy vehicles lens's ramp
const TOP = 8;
const FRAME = { pad: 48, maxScale: 6 }; // a stretch is a hex or two: frame it at road scale, not province scale

/** Mount the block in ctx.el; returns the sources it cites (none without traffic.json). */
export async function mountTraffic(ctx) {
  const { app, el, link } = ctx;
  if (!country().data?.includes("traffic")) return [];
  const doc = await app.loadData("traffic").catch(() => null);
  if (!doc?.totals) return [];
  const tot = totalsOf(doc);
  const body = section(el, { title: t("adv.com.traffic.title"), kicker: doc.vintage || "", // section() escapes it
                             note: t("adv.com.traffic.note", { year: doc.year }) });
  body.insertAdjacentHTML("beforeend", tiles([
    { label: t("adv.com.traffic.km"), value: t("adv.com.traffic.kmValue", { km: int(tot.network_km) }), sub: t("adv.com.traffic.kmSub", { n: int(tot.segments) }) },
    { label: t("adv.com.traffic.vehKm", { year: doc.year }), value: count3(tot.veh_km), sub: t("adv.com.traffic.vehKmSub") },
    { label: t("adv.com.traffic.heavy"), value: pct(tot.heavyShare, 1), sub: t("adv.com.traffic.heavySub") },
  ]));
  const rows = topHeavy(doc, TOP).map((r) => ({ ...r, cells: cellsOf(doc, r.seg) }));
  const byKey = new Map(rows.map((r) => [String(r.seg), r]));
  const mark = (r) => ({ cells: new Set(r.cells), label: `${r.road} (${r.prov})` });
  body.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${t("adv.com.traffic.top")}</h4>`);
  barList(body, {
    rank: true, wrap: true, ariaLabel: t("adv.com.traffic.aria"),
    rows: rows.map((r) => ({
      key: String(r.seg), label: r.road, value: r.heavy, color: TRUCK_COLOR,
      text: t("adv.com.traffic.row", { heavy: int(r.heavy) }),
      sub: t("adv.com.traffic.rowSub", { prov: r.prov, share: pct(r.share, 0) }), // barList escapes it
    })),
    onHover: (row) => link.hover(row ? mark(byKey.get(row.key)) : null),
    onClick: (row) => {
      const b = app.highlightBounds?.(mark(byKey.get(row.key)));
      const k = app.w.grid.R;
      if (b) frameBox(app, { x0: b.x0 - k, y0: b.y0 - k, x1: b.x1 + k, y1: b.y1 + k }, FRAME);
    },
  });
  return doc.sources || [];
}
