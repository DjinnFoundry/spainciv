// "Tráfico" / "Road traffic" and "Camiones" / "Heavy vehicles", on a map whose data has traffic.json (Spain).
//
//   lenses "road_traffic" and "road_trucks" in the lens picker, after "rail_madrid" (or "commuters" without it): the
//     average daily traffic of 2024, all vehicles or heavy ones, of the busiest counted stretch in each land hex; the
//     hex tooltip lists its stretches, busiest first, with the type of their counting station
//   while either lens is open: the counted network on hex links in four widths, stretches without a count dashed grey;
//     the roads layer of the map hides (hides_layers) and this one takes its z slot
//   URL hash: #lens=road_traffic, #lens=road_trucks
//   a tap (touch or pen) on a road shows its tooltip, which a mouse gets on hover
// traffic.json loads the first time either lens opens; the rules that need no canvas are in model.js.
import { country } from "../../app/country.js";
import { retryable } from "../../app/data.js";
import { t } from "../../i18n.js";
import { buildPieces, visibleTiles, strokeAll } from "../../render/art/improvements.js";
import { tapShows } from "../../ui/tooltip.js";
import * as M from "./model.js";

const AFTER = ["rail_madrid", "commuters"];
const LENSES = [
  { id: "road_traffic", name: "traffic.lens.name", emoji: "🚗" },
  { id: "road_trucks", name: "traffic.trucks.name", emoji: "🚚" },
];
const CLASSES = [...M.BANDS, M.NONE];
// The same rule as the train lens's track: no casings below this hex radius (css px). The whole of Spain takes 0.1 ms of
// script a repaint, as the track does (A34's measure); with its rasterising, 16 ms against the track's 10 (E166).
const DETAIL_RPX = 14;
// The z of the roads layer this one replaces while a traffic lens is open (ext/layers/layers.js).
export const LINES_Z = 55;

export function install(app) {
  const after = AFTER.map((id) => app.lensById.get(id)).find(Boolean);
  if (!country().data?.includes("traffic") || !after) return;
  const n = app.w.grid.size;

  const lenses = new Map();
  let prev = after.id;
  for (const L of LENSES) {
    const lens = {
      id: L.id, group: after.group, name: t(L.name), emoji: L.emoji, format: "int", scale: "log", domain: [1, 10],
      higher_is: "neutral", unit: "", source: "mapa_trafico", also_sources: ["aforos_navarra"],
      description: t("traffic.loading"), ramp: ["#8a8a8a", "#8a8a8a"], values: new Array(n).fill(null),
      hides_layers: ["roads"],
    };
    app.addLens(lens, { after: prev });
    lenses.set(L.id, lens);
    prev = L.id;
  }

  let doc = null, links = null;
  const pieces = new Map(); // metric → line pieces (Path2D tiles), built the first time that lens draws

  // A failed load is forgotten (retryable), so the next choice of a traffic lens asks again.
  const load = retryable(() => app.loadData("traffic").catch(() => null).then((d) => {
    if (!d?.lenses) {
      for (const lens of lenses.values()) lens.description = t("traffic.loadError");
      if (open()) app.refreshLens();
      return false;
    }
    for (const [id, lens] of lenses) {
      const l = d.lenses[id];
      Object.assign(lens, { domain: l.domain, ramp: l.ramp, scale: l.scale, higher_is: l.higher_is, unit: l.unit,
                            description: l.description, note: l.note, null_label: l.null_label, ...M.lensLayer(d, id) });
    }
    doc = d;
    links = M.linkIndex(d);
    if (open()) app.refreshLens();
    app.invalidate();
    return true;
  }));

  const ours = (l) => !!l && lenses.get(l.id) === l;
  const open = () => (ours(app.state.lens) ? app.state.lens.id : null);
  app.on("lens", (l) => { if (ours(l)) load(); });
  const wanted = app.hash.value("lens");
  if (lenses.has(wanted)) app.setLens(lenses.get(wanted));

  const metric = () => (doc ? open() : null);
  const piecesOf = (m) => {
    if (!pieces.has(m)) pieces.set(m, buildPieces(app.w, M.lineClasses(doc, m), CLASSES));
    return pieces.get(m);
  };
  const tip = (it) => M.linkTip(doc, it, metric());

  app.registerStaticLayer({
    id: "traffic-lines", z: LINES_Z, visible: () => !!metric(), sig: () => metric() || "0",
    draw(ctx, vp, w, o) {
      const m = metric(), s = vp.s;
      const tiles = visibleTiles(piecesOf(m), vp, 4 / s);
      if (!tiles.length) return;
      const detail = o.Rpx >= DETAIL_RPX;
      ctx.lineJoin = "round";
      ctx.lineCap = "butt";
      ctx.strokeStyle = "#8f8a82";
      ctx.lineWidth = M.lineWidth(M.NONE, o.Rpx) / s;
      ctx.setLineDash([3 / s, 2.5 / s]);
      strokeAll(ctx, tiles, M.NONE);
      ctx.setLineDash([]);
      ctx.lineCap = "round";
      ctx.strokeStyle = "rgba(255,250,238,.8)";
      for (const b of detail ? M.BANDS : []) {
        ctx.lineWidth = (M.lineWidth(b, o.Rpx) + 1.6) / s;
        strokeAll(ctx, tiles, b);
      }
      ctx.strokeStyle = "#1d1a18";
      for (const b of M.BANDS) {
        ctx.lineWidth = M.lineWidth(b, o.Rpx) / s;
        strokeAll(ctx, tiles, b);
      }
    },
    hit: (x, y, Rpx) => M.hitLink(doc, links, app.w.grid, x, y, Rpx, metric()),
    tooltip: tip,
    click: tapShows(tip),
  });
}
