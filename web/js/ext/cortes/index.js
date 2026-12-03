// Power cuts: each province's yearly TIEPI in minutes, by zone and year, on a map whose data has cortes.json (Spain;
// pipeline/build/spain_cortes.py, DECISIONS A284, E584, E585).
//
//   lens "cortes" in the energy group, after the installed renewables (or at the end of its group): each land hex
//     takes its province's TIEPI × 60 in the chosen zone and period (by default the mean of the series' last five
//     years), on a scale that ends at the zone's legal reference (540 minutes for rural dispersa) or, for all zones,
//     at a stated convention (cortes.json zones' scale_max_min, E584); its tooltip adds the
//     province's minutes in each zone and the share of each cause (the core gives the province and the figure)
//   mode "cortes" (app/lensPanel.js): the zone chips and the period picker, the colour key on phones and what its top
//     is, Spain's sentence
//     (one rounded figure), Spain's rural dispersa against urban, for a zone its legal reference with the caveat that
//     the figure pools every distributor and how many provinces pass it, the five highest and lowest provinces (a click
//     flies to one) and a fold with the exact figures, the definitions and the sources. No play: the years are a
//     picker, not a series to watch.
//   URL hash: #lens=cortes&cortes=RD.2021 (zone, then period); the default (all zones, the mean) is left out
// cortes.json loads the first time the lens opens (the Energy advisor's section shares the request through
// app.loadData). A zone or period swaps the lens's `values` and repaints with refreshLens() only: A18 and A26 stay
// intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { flyToCells } from "../../app/flyToCells.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { approx } from "../../approx.js";
import { esc, fixed, int, pct } from "../../format.js";
import * as M from "./model.js";

const FILE = "cortes";
const MODE = "cortes";
const LENS_ID = "cortes";
const KEY = "cortes";
const AFTER = "renewables_mw";
const SOURCE = "miteco_calidad_zonal";
const FLY_SCALE = 1.2; // css px per km at most when a province flies into view
const SCALE_MIN = 270; // the lens's top until the file loads (cortes.json's scale_max_min of all zones)
// Sequential, from a muted slate to a bright amber: more minutes without power is brighter (E584).
export const RAMP = ["#4f4a5e", "#6b5a5a", "#8a6a50", "#a97b44", "#c88d36", "#e3a028", "#ffb81a"];

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const n = w.grid.size;
  const provinceOf = (i) => (w.raw.owner[i] >= 0 ? w.raw.states[w.raw.owner[i]].fips : null);
  const names = new Map(w.raw.states.map((s) => [s.fips, s.name]));
  const group = app.lensById.get(AFTER)?.group ?? "energy";
  const after = app.lensById.get(AFTER)?.id ?? [...app.lensById.values()].filter((l) => l.group === group).at(-1)?.id;
  const lens = {
    id: LENS_ID, group, name: t("cortes.lens"), emoji: "💡", format: "int", unit: t("cortes.unit"),
    scale: "linear", domain: [0, SCALE_MIN], higher_is: "bad", source: SOURCE, touch_details: true,
    description: t("cortes.loading"), ramp: RAMP, values: new Array(n).fill(null), null_label: t("cortes.loading"),
  };
  app.addLens(lens, { after });
  const ours = () => app.state.lens === lens;

  let doc = null, cells = null, zone = M.ALL, period = M.MEAN, wanted = null, token = 0, el = {}, mark = null;
  const zoneName = (z) => doc.zones.find((x) => x.id === z)?.name ?? z;
  const periodLabel = (p) => (p === M.MEAN ? t("cortes.mean", { from: doc.mean.from, to: doc.mean.to }) : p);
  const periodIn = (p) => (p === M.MEAN ? t("cortes.inMean", { from: doc.mean.from, to: doc.mean.to }) : t("cortes.inYear", { year: p }));

  // --- the lens ----------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    const code = provinceOf(i);
    if (!doc || !code || !doc.data[code]) return null;
    const zones = doc.zones.filter((z) => z.id !== M.ALL).map((z) => {
      const r = M.rowOf(doc, code, z.id, period);
      return r ? t("cortes.tip.zone", { name: z.name, n: int(M.minutes(r[0])) }) : t("cortes.tip.noZone", { name: z.name });
    }).join(" · ");
    const shares = M.causes(doc, M.rowOf(doc, code, zone, period))
      .map((c) => `${c.name} ${pct(c.share, 0)}`).join(" · ");
    return [zones, shares && t("cortes.tip.causes", { list: shares })];
  };

  function paint() {
    Object.assign(lens, {
      values: M.hexValues(doc, cells, zone, period), null_label: t("cortes.noRow"), domain: [0, M.scaleOf(doc, zone) ?? SCALE_MIN],
      heading: t("cortes.heading", { name: lens.name, zone: zoneName(zone), period: periodLabel(period) }),
    });
    if (ours()) app.refreshLens();
  }

  function choose({ z = zone, p = period, hash = true } = {}) {
    if (!doc || (z === zone && p === period)) return;
    zone = z;
    period = p;
    paint();
    render();
    if (hash) app.hash.update();
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("cortes.panel"), t("cortes.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("cortes.panel"),
    open(dock) {
      message(dock, "cortes.loading");
      load(++token);
    },
    close() {
      token++;
      unmark();
      el = {};
      wanted = null;
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.years?.length || !data.data) {
      // The lens says so too: its grey hexes, tooltip and legend would otherwise keep saying it is loading.
      Object.assign(lens, { description: t("cortes.loadError"), null_label: t("cortes.loadError") });
      if (ours()) app.refreshLens();
      return message(panel.dock, "cortes.loadError");
    }
    if (!doc) {
      doc = data;
      cells = M.cellIndex(n, provinceOf);
      Object.assign(lens, { description: doc.description, note: doc.note });
    }
    [zone, period] = parse(wanted);
    wanted = null;
    paint();
    build();
    render();
    app.hash.update();
  }

  // A link's "zone.period" opens the panel unless the link names another lens; without the key, all zones and the mean.
  const parse = (v) => {
    const [z, p] = String(v ?? "").split(".");
    return [M.parseZone(doc, z || M.ALL) ?? M.ALL, M.parsePeriod(doc, p || M.MEAN) ?? M.MEAN];
  };
  app.hash.register(KEY, {
    get() {
      if (!panel.dock) return null;
      if (!doc) return wanted;
      if (zone === M.ALL && period === M.MEAN) return null;
      return period === M.MEAN ? zone : `${zone}.${period}`;
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l !== LENS_ID && (l != null || v == null)) return;
      if (!doc) wanted = v;
      if (app.mode !== MODE) app.setMode(MODE);
      if (doc) {
        const [z, p] = parse(v);
        choose({ z, p, hash: false });
      }
    },
  });

  // --- a province --------------------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function fly(code) {
    const list = M.cellsOf(cells, code);
    if (!list.length) return;
    unmark();
    mark = flyToCells(app, list, FLY_SCALE);
  }

  // --- the dock ----------------------------------------------------------------------------------------------------
  function build() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const chips = [...doc.zones.filter((z) => z.id === M.ALL), ...doc.zones.filter((z) => z.id !== M.ALL)]
      .map((z) => `<button type="button" class="wk-btn" data-zone="${esc(z.id)}" aria-pressed="false">${esc(z.name)}</button>`).join("");
    const options = M.periods(doc).map((p) => `<option value="${esc(p)}">${esc(periodLabel(p))}</option>`).join("");
    dock.innerHTML = `
      ${panelHead("", t("cortes.close"))}
      <div class="wk-jumps av-ctl" role="group" aria-label="${esc(t("cortes.zones"))}" data-zones>${chips}</div>
      <div class="wk-steps av-ctl">
        <label class="wk-year"><span class="sr-only">${esc(t("cortes.pick"))}</span><select data-pick aria-label="${esc(t("cortes.pick"))}">${options}</select></label>
      </div>
      <p class="muted wk-note">${esc(doc.note)}</p>
      ${panelKey()}
      <p class="muted wk-note" data-scale></p>
      <p class="wk-big" data-spain></p>
      <p data-ratio></p>
      <p class="muted" data-legal></p>
      <h3 class="wk-h3">${esc(t("cortes.top"))}</h3>
      <ol class="wk-list" data-top></ol>
      <h3 class="wk-h3">${esc(t("cortes.bottom"))}</h3>
      <ol class="wk-list" data-bottom></ol>
      <details class="mu-details">
        <summary>${esc(t("cortes.fold"))}</summary>
        <p class="muted wk-note">${esc(t("cortes.fold.columns"))}</p>
        <ol class="wk-list" data-exact></ol>
        <p class="muted wk-note">${esc(doc.description)}</p>
        <p class="muted wk-note">${esc(t("cortes.fold.limits"))}</p>
      </details>
      <p class="muted wk-note">${esc(t("cortes.source", { vintage: doc.vintage }))}</p>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), zones: q("[data-zones]"), pick: q("[data-pick]"), spain: q("[data-spain]"), scale: q("[data-scale]"),
      ratio: q("[data-ratio]"), legal: q("[data-legal]"), top: q("[data-top]"), bottom: q("[data-bottom]"), exact: q("[data-exact]") };
    el.zones.onclick = (e) => {
      const b = e.target.closest("[data-zone]");
      if (b) choose({ z: b.dataset.zone });
    };
    el.pick.onchange = () => choose({ p: el.pick.value });
    const onRow = (e) => {
      const b = e.target.closest("[data-code]");
      if (b) fly(b.dataset.code);
    };
    el.top.onclick = onRow;
    el.bottom.onclick = onRow;
  }

  const list = (rows) => rows.map((r) => `<li><button type="button" class="wk-row" data-code="${esc(r.code)}" title="${esc(t("cortes.flyTo"))}">
    <span class="wk-name">${esc(names.get(r.code) ?? r.code)}</span><span class="wk-val">${esc(t("cortes.min", { n: int(M.minutes(r.h)) }))}</span></button></li>`).join("")
    || `<li class="muted">${esc(t("cortes.noRow"))}</li>`;

  function render() {
    if (!doc || !el.pick) return;
    const l = lang();
    el.title.textContent = t("cortes.title", { zone: zoneName(zone), period: periodLabel(period) });
    el.pick.value = period;
    el.zones.querySelectorAll("[data-zone]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.zone === zone)));
    const spain = M.rowOf(doc, "ES", zone, period);
    el.spain.textContent = spain ? t(zone === M.ALL ? "cortes.spain" : "cortes.spainZone", {
      n: approx(M.minutes(spain[0]), l), zone: zoneName(zone).toLowerCase(), when: periodIn(period) }) : "";
    const limit = M.limitOf(doc, zone), over = M.overLimit(doc, zone, period), when = periodIn(period);
    el.scale.textContent = limit == null ? t("cortes.scaleAll", { n: int(M.scaleOf(doc, zone)) })
      : t("cortes.scaleZone", { n: int(M.scaleOf(doc, zone)), h: fixed(limit, limit % 1 ? 1 : 0) });
    const r = M.ratio(doc, period);
    el.ratio.textContent = r ? t("cortes.ratio", { n: approx(r, l), when: periodIn(period) }) : "";
    el.legal.hidden = limit == null;
    el.legal.textContent = limit == null ? "" : [t("cortes.limit", { h: fixed(limit, limit % 1 ? 1 : 0) }), t("cortes.pooled"),
      over ? t("cortes.over", { n: over, count: int(over), when }) : t("cortes.overNone", { when })].join(" ");
    const rk = M.ranks(doc, zone, period);
    el.top.innerHTML = list(rk.top);
    el.bottom.innerHTML = list(rk.bottom);
    const exact = (code, title) => {
      const row = M.rowOf(doc, code, zone, period);
      return `<li class="wk-row wk-fixed"><span class="wk-name">${esc(title)}</span><span class="wk-amt muted">${esc(row
        ? t("cortes.fold.row", { h: fixed(row[0], 2), u: fixed(M.unplanned(row), 2), niepi: fixed(row[6], 2), mva: int(row[7]),
          supplies: row[8] == null ? "–" : int(row[8]) }) : t("cortes.noRow"))}</span></li>`;
    };
    const order = Object.keys(doc.data).sort((a, b) => (names.get(a) ?? a).localeCompare(names.get(b) ?? b, country().locale));
    el.exact.innerHTML = [exact("ES", t("cortes.spainName")), ...order.map((c) => exact(c, names.get(c) ?? c))].join("");
    if (ours()) panel.updateKey(lens, lens.heading);
  }
}
