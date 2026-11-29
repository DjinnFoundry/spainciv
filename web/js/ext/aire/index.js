// Air pollution at MITECO's measuring stations, on a map whose data has aire.json (Spain; DECISIONS E181-E186, A56).
//
//   lenses aire_no2, aire_pm25, aire_o3 in the hazards group, after the reservoirs: each hex with stations takes the
//     highest of theirs (2025 annual mean of NO2 or PM2.5, or the days of 2025 with ozone over 120 µg/m³); every other
//     hex stays without a value, as nothing is measured there. A hex's tooltip lists its stations, or names the
//     nearest one within aire.json's nearest_km in the same frame (the Canaries are in an inset)
//   static layer "air_stations" (z 65, only with these lenses): every station at its own position in the lens's
//     colour, its shape its type (circle background, square traffic, triangle industrial), with its own tooltip
//   mode "aire" (app/lensPanel.js, over the three lenses): the pollutant tabs, the station-type chips, the colour key
//     on phones, the counts against the WHO and EU values, the change since the baseline year, the ten highest
//     stations (a click flies to one) and the rules
//   URL hash: #lens=aire_no2&tipo=fondo (tipo: todas, fondo, trafico, industrial; todas is left out)
// aire.json loads the first time a lens opens. The lens values and the marks are rebuilt only when the pollutant or
// the type changes; the rules live in stations.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { css, parseHex, rampColor } from "../../color.js";
import { esc, fixed, int, plain } from "../../format.js";
import { formatLensValue } from "../../ui/lenses.js";
import { lensScale } from "../../world.js";
import * as S from "./stations.js";

const FILE = "aire";
const MODE = "aire";
const LAYER = "air_stations";
const HASH_KEY = "tipo";
const LENS_ID = { no2: "aire_no2", pm25: "aire_pm25", o3: "aire_o3" };
const EMOJI = { no2: "💨", pm25: "🌫️", o3: "☀️" };
// Fixed domains whose five legend ticks fall on the reference values (E183): NO2 10 WHO, 20 EU 2030, 40 EU today;
// PM2.5 5 WHO, 10 EU 2030; ozone 25 days, the EU target.
const DOMAIN = { no2: [0, 40], pm25: [0, 20], o3: [0, 100] };
// Rising lightness, green up to the first tick (the WHO guideline, or the EU's 25 ozone days), then yellow to orange.
const RAMP = ["#183a30", "#3d7a4c", "#b5ab3c", "#f5c27a", "#ffe4c2"]; // CIELAB L* 22, 46, 69, 82, 92
const MARK_PX = 9; // a station's mark, css px across, at any zoom
const HEX_LISTED = 3; // a hex's tooltip lists this many of its stations
const FLY_SCALE = 3; // css px per km when a station of the top ten flies into view

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const anchor = app.lensById.get("embalses") ?? app.lensById.get("wildfires");
  const provinceOf = (i) => (i >= 0 && w.raw.owner[i] >= 0 ? w.raw.states[w.raw.owner[i]].fips : null);

  const lenses = new Map(S.POLLUTANTS.map((p) => [p, {
    id: LENS_ID[p], group: anchor?.group ?? "hazards", name: t(`aire.lens.${p}`), emoji: EMOJI[p],
    format: p === "o3" ? "int" : "float", decimals: p === "o3" ? undefined : 1, scale: "linear", domain: DOMAIN[p],
    higher_is: "bad", unit: p === "o3" ? t("aire.unit.days") : "µg/m³", source: "miteco_calidad_aire",
    description: t(`aire.desc.${p}`), ramp: RAMP, values: new Array(n).fill(null), null_label: t("aire.none"),
  }]));
  let after = anchor?.id;
  for (const lens of lenses.values()) {
    app.addLens(lens, { after });
    after = lens.id;
  }
  const pollutantOf = (l) => S.POLLUTANTS.find((p) => lenses.get(p) === l) ?? null;

  let doc = null; // aire.json once loaded
  let pollutant = "no2", filter = "todas", wanted = null; // wanted: a type the URL named before the data arrived
  let visible = []; // the stations of the type that measure the pollutant
  let picked = null, mark = null, token = 0;

  const value = (s, p = pollutant) => formatLensValue(lenses.get(p), S.valueOf(s, p));
  const kindText = (s) => t("aire.tip.kind", {
    kind: t(`aire.kind.${s.kind}`), area: t(s.rural ? `aire.area.rural.${s.rural}` : `aire.area.${s.area}`) });

  // --- the lenses ------------------------------------------------------------------------------------------------
  // All three take the type at once (586 stations), so moving between them paints the map once.
  function paint() {
    for (const [p, lens] of lenses) {
      const mine = S.shown(doc.stations, filter, p), byCell = S.byCell(mine, p);
      Object.assign(lens, { values: S.hexValues(mine, p, n), note: doc.lenses[lens.id]?.note,
                            tip: (i) => hexTip(i, p, mine, byCell) });
      if (p === pollutant) visible = mine;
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
  // In the cached static map: they change only with the lens, the type and the picked station (sig).
  const lensOn = () => pollutantOf(app.state.lens) != null;
  function shape(ctx, kind, x, y, r) {
    ctx.beginPath();
    if (kind === "trafico") ctx.rect(x - r * 0.88, y - r * 0.88, r * 1.76, r * 1.76);
    else if (kind === "industrial") {
      ctx.moveTo(x, y - r * 1.1);
      ctx.lineTo(x + r * 1.05, y + r * 0.75);
      ctx.lineTo(x - r * 1.05, y + r * 0.75);
      ctx.closePath();
    } else ctx.arc(x, y, r, 0, 2 * Math.PI);
  }
  app.registerStaticLayer({
    id: LAYER, z: 65,
    visible: () => !!doc && lensOn(),
    sig: () => `${pollutant}:${filter}:${picked?.eoi ?? ""}`,
    draw(ctx, vp, _w, o) {
      const s = vp.s, R = w.grid.R, r = MARK_PX / 2 / s, pad = 2 * r;
      const { r0, r1, c0, c1 } = o.range;
      const x0 = (c0 - 1) * Math.sqrt(3) * R - pad, x1 = (c1 + 2) * Math.sqrt(3) * R + pad;
      const y0 = (r0 - 1) * 1.5 * R - pad, y1 = (r1 + 1) * 1.5 * R + pad;
      const lens = lenses.get(pollutant), scale = lensScale(lens), stops = lens.ramp.map(parseHex);
      // Lowest first, so the highest of a crowded city stays on top.
      for (const st of [...visible].sort((a, b) => S.valueOf(a, pollutant) - S.valueOf(b, pollutant))) {
        if (st.x < x0 || st.x > x1 || st.y < y0 || st.y > y1) continue;
        shape(ctx, st.kind, st.x, st.y, r);
        ctx.fillStyle = css(rampColor(stops, scale(S.valueOf(st, pollutant))));
        ctx.fill();
        ctx.lineWidth = 1.4 / s;
        ctx.strokeStyle = "rgba(10,12,14,.85)";
        ctx.stroke();
        if (st === picked) {
          shape(ctx, st.kind, st.x, st.y, r + 3 / s);
          ctx.lineWidth = 1.6 / s;
          ctx.strokeStyle = "#ecd08e";
          ctx.stroke();
        }
      }
    },
    hit(x, y, Rpx) {
      const r = (MARK_PX / 2 + 2) * (w.grid.R / Rpx);
      let best = null, bd = r;
      for (const st of visible) {
        const d = Math.hypot(st.x - x, st.y - y);
        if (d <= bd) [best, bd] = [st, d];
      }
      return best;
    },
    tooltip: (st) => stationTip(st),
  });

  function stationTip(st) {
    const p = pollutant, lens = lenses.get(p), e = st[p];
    const lines = [`<b>${esc(st.name)}</b> <span class="muted">· ${esc(st.municipality)}</span>`,
      `<span class="muted">${esc(kindText(st))}</span>`, `${esc(lens.name)}: <b>${esc(value(st))}</b>`];
    const who = S.whoMultiple(S.valueOf(st, p), p, doc.reference);
    if (who != null) lines.push(esc(t("aire.tip.who", { x: fixed(who, 1) })));
    if (p === "o3") {
      lines.push(esc(e.legal == null ? t("aire.tip.legalNone")
        : t("aire.tip.legal", { legal: int(e.legal), years: e.legal_years.join(", ") })));
    } else if (e.v2019 != null) {
      const d = e.v - e.v2019;
      lines.push(esc(t("aire.tip.since", { baseline: doc.baseline, before: formatLensValue(lens, e.v2019),
        change: `${d >= 0 ? "+" : "−"}${fixed(Math.abs(d), 1)}` })));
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
      visible = S.shown(doc.stations, filter, p);
      update();
    }
  });

  function unpick() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = picked = null;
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

  // A type in a link opens the lenses, unless the link names another lens.
  app.hash.register(HASH_KEY, {
    get() {
      const f = !panel.dock ? null : doc ? filter : wanted ?? filter; // the link's, while loading
      return f === "todas" ? null : f;
    },
    set(v) {
      const f = S.parseFilter(v);
      if (!f) return;
      const l = app.hash.value("lens");
      if (l != null && !Object.values(LENS_ID).includes(l)) return;
      if (!doc) wanted = f;
      if (app.mode !== MODE) app.setMode(MODE);
      if (doc) setFilter(f);
    },
  });

  function show(st) {
    picked = st;
    mark = { cells: new Set([st.cell]) };
    app.setHighlight(mark);
    const R = w.grid.R * 3;
    app.fitBounds(st.x - R, st.y - R, st.x + R, st.y + R, { maxScale: Math.max(app.cam?.scale ?? 1, FLY_SCALE) });
    app.requestDraw?.();
  }

  function build(dock) {
    const tabs = S.POLLUTANTS.map((p) => `<button type="button" class="cl-tab" role="tab" data-p="${p}">${esc(t(`aire.tab.${p}`))}</button>`).join("");
    const chips = S.FILTERS.map((f) => `<button type="button" class="em-btn" data-f="${f}" aria-pressed="false">${esc(t(`aire.filter.${f}`))}</button>`).join("");
    dock.innerHTML = `
      ${panelHead(t("aire.title", { year: doc.year }), t("aire.close"))}
      <div class="cl-tabs ai-tabs" role="tablist" aria-label="${esc(t("aire.pollutants"))}">${tabs}</div>
      <div class="em-jumps ai-types" role="group" aria-label="${esc(t("aire.types"))}">${chips}</div>
      <p class="muted ai-hint">${esc(t("aire.filterHint"))}</p>
      ${panelKey()}
      <p class="ai-sum" data-sum></p>
      <p class="ai-change" data-change></p>
      <h3 class="em-h3">${esc(t("aire.top"))}</h3>
      <ol class="em-basins" data-top></ol>
      <h3 class="em-h3">${esc(t("aire.rules"))}</h3>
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
                           before: fixed(ch.before, 1), after: fixed(ch.after, 1) });
    dock.querySelector("[data-top]").innerHTML = S.top(visible, p).map((s) => `<li><button type="button" class="em-basin" data-eoi="${esc(s.eoi)}" title="${esc(t("aire.topShow"))}">
        <span class="em-bname">${esc(s.name)}</span><span class="em-bpct">${esc(value(s))}</span>
        <span class="em-bamt muted">${esc(s.municipality)} · ${esc(kindText(s))}</span></button></li>`).join("");
    const rules = ["hex", "nearest", ...(p === "o3" ? ["o3"] : ["who", "eu"]), "method"];
    dock.querySelector("[data-rules]").textContent = rules.map((k) => doc.rules[k]).join(" ");
  }
}
