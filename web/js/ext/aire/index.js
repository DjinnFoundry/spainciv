// Air pollution at MITECO's measuring stations, on a map whose data has aire.json (Spain; DECISIONS E181-E186, A56).
//
//   lenses aire_no2, aire_pm25, aire_o3 in the hazards group, after the reservoirs: each hex with stations takes the
//     highest of theirs (2025 annual mean of NO2 or PM2.5, or the days of 2025 with ozone over 120 µg/m³); every other
//     hex stays without a value, as nothing is measured there. A hex's tooltip lists its stations, or names the
//     nearest one within aire.json's nearest_km in the same frame (the Canaries are in an inset)
//   static layer "air_stations" (z 69, only with these lenses; ext/marks.js): every station at its own position in the
//     lens's colour, its shape its type (circle background, square traffic, triangle industrial), with its own
//     tooltip, which a tap on a touch screen shows too; above the site icons and, from the region view in, over the
//     city banners (over_banners), where the overlay "air_stations_over" draws again the marks a banner covers
//   mode "aire" (app/lensPanel.js, over the three lenses): the pollutant tabs, the station-type chips, the colour key
//     on phones, the counts against the WHO and EU values, the change since the baseline year, the ten highest
//     stations (a click flies to one and shows its figures under the list) and the rules
//   URL hash: #lens=aire_no2&tipo=fondo (tipo: todas, fondo, trafico, industrial; todas is left out)
// aire.json loads the first time a lens opens. The lens values and the marks are rebuilt only when the pollutant or
// the type changes; the rules live in stations.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, fixed, int, plain, trimmed } from "../../format.js";
import { formatLensValue } from "../../ui/lenses.js";
import { pointMarks, rampFill } from "../marks.js";
import * as S from "./stations.js";

const FILE = "aire";
const MODE = "aire";
const LAYER = "air_stations";
const HASH_KEY = "tipo";
const LENS_ID = { no2: "aire_no2", pm25: "aire_pm25", o3: "aire_o3" };
const EMOJI = { no2: "💨", pm25: "🌫️", o3: "☀️" };
// Fixed domains with the reference values on the legend ticks that stay when a panel is open (the first, middle and
// last of five, as the phone's colour key; E183): the middle one is the WHO guideline (NO2 10, PM2.5 5) or the EU's
// 25 ozone days, the last the EU limit from 2030 (NO2 20, PM2.5 10) or twice the 25 days.
const DOMAIN = { no2: [0, 20], pm25: [0, 10], o3: [0, 50] };
// Rising lightness: greens below the middle stop, which sits on the reference value, yellow there, orange above.
const RAMP = ["#2c5a45", "#4f8a55", "#c9b544", "#f5c27a", "#ffe4c2"]; // CIELAB L* 35, 52, 73, 82, 92
const MARK_PX = 10; // a station's mark, css px across, at any zoom
const HEX_LISTED = 3; // a hex's tooltip lists this many of its stations
const OVER_BANNERS_Z = 110; // the overlay that draws the marks a city banner covers, over the banners (z 100+)
// From this hex radius (css px, the region view in) the marks win over the city banners; further out a banner covers
// a whole city's stations and its name and figures matter more than the marks under it.
const OVER_BANNERS_RPX = 14;

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const anchor = app.lensById.get("embalses") ?? app.lensById.get("wildfires");
  const provinceOf = (i) => (i >= 0 && w.raw.owner[i] >= 0 ? w.raw.states[w.raw.owner[i]].fips : null);

  // NO2 and PM2.5 as MITECO writes them ("32", "9,4", "0,29"); ozone days with "1 día", the ticks bare.
  const lenses = new Map(S.POLLUTANTS.map((p) => [p, {
    id: LENS_ID[p], group: anchor?.group ?? "hazards", name: t(`aire.lens.${p}`), emoji: EMOJI[p],
    ...(p === "o3" ? { format: "int", unit: t("aire.unit.days"), unit_one: t("aire.unit.day"), unit_in_value: true }
      : { format: "float", max_decimals: 2, unit: "µg/m³" }),
    scale: "linear", domain: DOMAIN[p], higher_is: "bad", source: "miteco_calidad_aire", touch_details: true,
    description: t(`aire.desc.${p}`), ramp: RAMP, values: new Array(n).fill(null), null_label: t("aire.loading"),
  }]));
  let after = anchor?.id;
  for (const lens of lenses.values()) {
    app.addLens(lens, { after });
    after = lens.id;
  }
  const pollutantOf = (l) => S.POLLUTANTS.find((p) => lenses.get(p) === l) ?? null;

  let doc = null; // aire.json once loaded
  let pollutant = "no2", filter = "todas", wanted = null; // wanted: a type the URL named before the data arrived
  let visible = []; // the stations of the type that measure the pollutant, lowest first (drawn so, highest on top)
  let picked = null, mark = null, token = 0;

  const value = (s, p = pollutant) => formatLensValue(lenses.get(p), S.valueOf(s, p));
  const kindText = (s) => t("aire.tip.kind", {
    kind: t(`aire.kind.${s.kind}`), area: t(s.rural ? `aire.area.rural.${s.rural}` : `aire.area.${s.area}`) });

  // --- the lenses ------------------------------------------------------------------------------------------------
  // All three take the type at once (586 stations), so moving between them paints the map once.
  function paint() {
    for (const [p, lens] of lenses) {
      const mine = S.shown(doc.stations, filter, p), byCell = S.byCell(mine, p);
      Object.assign(lens, { values: S.hexValues(mine, p, n), note: doc.lenses[lens.id]?.note, null_label: t("aire.none"),
                            tip: (i) => hexTip(i, p, mine, byCell) });
      if (p === pollutant) visible = S.ascending(mine, p);
      if (app.state.lens === lens) app.refreshLens();
    }
    app.requestDraw?.();
  }

  function hexTip(i, p, mine, byCell) {
    const here = byCell.get(i);
    if (here) {
      const lines = here.slice(0, HEX_LISTED).map((s) => t("aire.tip.hexStation", { name: s.name, kind: kindText(s), value: value(s, p) }));
      if (here.length > HEX_LISTED) lines.push(t("aire.tip.more", { n: here.length - HEX_LISTED }));
      return lines;
    }
    const frame = provinceOf(i);
    if (frame == null) return [];
    const near = S.nearest(mine, p, w.grid.cx(i), w.grid.cy(i), S.frameOf(frame), doc.nearest_km);
    return near
      ? t("aire.tip.nearest", { name: near.s.name, kind: kindText(near.s), km: int(near.km), value: value(near.s, p) })
      : t("aire.tip.far", { km: doc.nearest_km });
  }

  // --- the station marks -----------------------------------------------------------------------------------------
  // In the cached static map (ext/marks.js): they change only with the lens, the type and the picked station (sig).
  const lensOn = () => pollutantOf(app.state.lens) != null;
  const fill = rampFill();
  const SHAPE = { trafico: "square", industrial: "triangle" }; // the rest, background stations, circles
  pointMarks(app, {
    id: LAYER, z: 69, // above the site icons (65-68), as the train stations (A34)
    list: () => visible, visible: () => !!doc && lensOn(), sig: () => `${pollutant}:${filter}:${picked?.eoi ?? ""}`,
    shape: (st) => SHAPE[st.kind] ?? "circle",
    fill: (st) => fill(lenses.get(pollutant), S.valueOf(st, pollutant)),
    picked: () => picked, tooltip: (st) => stationTip(st), markPx: MARK_PX, strokePx: 1.4,
    overBannersRpx: OVER_BANNERS_RPX, overBannersZ: OVER_BANNERS_Z,
  });

  function stationTip(st) {
    const p = pollutant, lens = lenses.get(p), e = st[p];
    const lines = [`<b>${esc(st.name)}</b> <span class="muted">· ${esc(st.municipality)}</span>`,
      `<span class="muted">${esc(kindText(st))}</span>`, `${esc(lens.name)}: <b>${esc(value(st))}</b>`];
    const who = S.whoMultiple(S.valueOf(st, p), p, doc.reference);
    if (who != null) lines.push(esc(t("aire.tip.who", { x: fixed(who, 1) })));
    if (p === "o3") {
      lines.push(esc(e.legal == null ? t("aire.tip.legalNone")
        : t("aire.tip.legal", { n: e.legal, legal: int(e.legal), years: e.legal_years.join(", ") })));
    } else if (e.v2019 != null) {
      const d = e.v - e.v2019;
      lines.push(esc(t("aire.tip.since", { baseline: doc.baseline, before: formatLensValue(lens, e.v2019),
        change: `${d >= 0 ? "+" : "−"}${trimmed(Math.abs(d), 2)}` })));
    }
    const how = [t(`aire.method.${e.method}`), e.capture != null ? t("aire.tip.capture", { pct: plain(Math.round(e.capture)) }) : ""];
    lines.push(`<span class="muted">${esc(how.filter(Boolean).join(" · "))}</span>`);
    return lines.join("<br>");
  }

  // --- the panel -------------------------------------------------------------------------------------------------
  const panel = lensPanel(app, [...lenses.values()], {
    mode: MODE, label: t("aire.mode"), pick: () => lenses.get(pollutant),
    open(dock) {
      dock.innerHTML = `<p class="muted">${esc(t("aire.loading"))}</p>`;
      load(++token);
    },
    close() {
      token++;
      unpick();
      wanted = null;
    },
  });

  async function load(my) {
    const data = await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    const { dock } = panel;
    if (!data?.stations?.length) {
      dock.innerHTML = `<p class="muted">${esc(t("aire.loadError"))}</p>`;
      return;
    }
    doc ??= data;
    pollutant = pollutantOf(app.state.lens) ?? pollutant;
    if (wanted) filter = wanted;
    wanted = null;
    build(dock);
    paint();
    update();
    app.hash.update();
  }

  app.on("lens", (l) => {
    const p = pollutantOf(l);
    if (!p || p === pollutant) return;
    pollutant = p;
    unpick();
    if (doc) {
      visible = S.ascending(S.shown(doc.stations, filter, p), p);
      update();
    }
  });

  function unpick() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = picked = null;
    const card = panel.dock?.querySelector("[data-pick]");
    if (card) card.innerHTML = "";
  }

  function setFilter(f) {
    if (f === filter) return;
    filter = f;
    unpick();
    if (doc && panel.dock) {
      paint();
      update();
    }
    app.hash.update();
  }

  // A type in a link opens the lenses, unless the link names another lens. No type is all of them: Back to an entry
  // without one shows every station again.
  app.hash.register(HASH_KEY, {
    get() {
      const f = !panel.dock ? null : doc ? filter : wanted ?? filter; // the link's, while loading
      return f === "todas" ? null : f;
    },
    set(v) {
      if (v == null) {
        wanted = null;
        if (doc) setFilter("todas");
        return;
      }
      const f = S.parseFilter(v);
      if (!f) return;
      const l = app.hash.value("lens");
      if (l != null && !Object.values(LENS_ID).includes(l)) return;
      if (!doc) wanted = f;
      if (app.mode !== MODE) app.setMode(MODE);
      if (doc) setFilter(f);
    },
  });

  // A station of the top ten: ringed, flown to as close as the map goes, and its figures under the list.
  function show(st) {
    unpick();
    picked = st;
    mark = { cells: new Set([st.cell]) };
    app.setHighlight(mark);
    const R = w.grid.R * 3;
    app.fitBounds(st.x - R, st.y - R, st.x + R, st.y + R);
    const card = panel.dock?.querySelector("[data-pick]");
    if (card) card.innerHTML = stationTip(st);
    app.requestDraw?.();
  }

  function build(dock) {
    const tabs = S.POLLUTANTS.map((p) => `<button type="button" class="cl-tab" role="tab" data-p="${p}">${esc(t(`aire.tab.${p}`))}</button>`).join("");
    const chips = S.FILTERS.map((f) => `<button type="button" class="wk-btn" data-f="${f}" aria-pressed="false">${esc(t(`aire.filter.${f}`))}</button>`).join("");
    dock.innerHTML = `
      ${panelHead(t("aire.title", { year: doc.year }), t("aire.close"))}
      <div class="cl-tabs ai-tabs" role="tablist" aria-label="${esc(t("aire.pollutants"))}">${tabs}</div>
      <div class="wk-jumps ai-types" role="group" aria-label="${esc(t("aire.types"))}">${chips}</div>
      <p class="muted ai-hint">${esc(t("aire.filterHint"))}</p>
      ${panelKey()}
      <p class="ai-sum" data-sum></p>
      <p class="ai-change" data-change></p>
      <h3 class="wk-h3">${esc(t("aire.top"))}</h3>
      <ol class="wk-list" data-top></ol>
      <p class="ai-pick" data-pick aria-live="polite"></p>
      <h3 class="wk-h3">${esc(t("aire.rules"))}</h3>
      <p class="muted ai-rules" data-rules></p>
      <p class="muted ai-credit">${esc(t("aire.credit", { vintage: doc.vintage }))}</p>`;
    dock.querySelector(".cl-tabs").onclick = (e) => {
      const b = e.target.closest("[data-p]");
      if (b) app.setLens(lenses.get(b.dataset.p));
    };
    dock.querySelector(".ai-types").onclick = (e) => {
      const b = e.target.closest("[data-f]");
      if (b) setFilter(b.dataset.f);
    };
    dock.querySelector("[data-top]").onclick = (e) => {
      const b = e.target.closest("[data-eoi]");
      const st = b && visible.find((s) => s.eoi === b.dataset.eoi);
      if (st) show(st);
    };
  }

  function update() {
    const dock = panel.dock;
    if (!dock || !doc || !dock.querySelector("[data-top]")) return;
    const p = pollutant, lens = lenses.get(p), ref = doc.reference;
    dock.querySelectorAll("[data-p]").forEach((b) => {
      const on = b.dataset.p === p;
      b.classList.toggle("on", on);
      b.setAttribute("aria-selected", String(on));
    });
    dock.querySelectorAll("[data-f]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.f === filter)));
    panel.updateKey(lens, lens.name);
    const sum = S.summary(visible, p, ref);
    dock.querySelector("[data-sum]").textContent = !sum.n ? t("aire.summary.empty") : p === "o3"
      ? t("aire.summary.o3", { n: sum.n, over: sum.over, none: sum.none, days: ref.eu.o3_days, year: doc.year })
      : t("aire.summary", { n: sum.n, who: sum.who, eu2030: sum.eu2030, eu: sum.eu, whoRef: plain(ref.who[p]),
                            eu2030Ref: plain(ref.eu2030[p]), euRef: plain(ref.eu[p]) });
    const ch = S.change2019(visible, p, doc.baseline_capture);
    dock.querySelector("[data-change]").textContent = p === "o3" ? t("aire.change.o3")
      : !ch ? t("aire.change.none", { baseline: doc.baseline })
      : t("aire.change", { n: ch.n, baseline: doc.baseline, year: doc.year, capture: plain(doc.baseline_capture),
                           before: trimmed(ch.before, 2), after: trimmed(ch.after, 2) });
    dock.querySelector("[data-top]").innerHTML = S.top(visible, p).map((s) => `<li><button type="button" class="wk-row" data-eoi="${esc(s.eoi)}" title="${esc(t("aire.topShow"))}">
        <span class="wk-name">${esc(s.name)}</span><span class="wk-val">${esc(value(s))}</span>
        <span class="wk-amt muted">${esc(s.municipality)} · ${esc(kindText(s))}</span></button></li>`).join("");
    const rules = ["hex", "nearest", ...(p === "o3" ? ["o3"] : ["who", "eu"]), "method"];
    dock.querySelector("[data-rules]").textContent = rules.map((k) => doc.rules[k]).join(" ");
  }
}
