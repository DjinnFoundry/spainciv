// «Eclipses de Sol» / "Solar eclipses", on a map whose data has eclipses.json (Spain; DECISIONS A170, A171, E453-E456).
//
//   lens "eclipses" in the lens picker (Territorio / Land), after «¿A cuánto la playa?»: each land hex coloured by the
//     share of the Sun covered at its visible maximum, the length of totality or of the ring, or the time of the
//     maximum on the peninsula's clock for every hex, so the colours follow the shadow and not the time zones (`view`);
//     the tooltip gives the hex's local circumstances on its own clock, and says when the path's limit runs between it
//     and a neighbour; on a phone the first tap shows it (touch_details), and the shared image says which eclipse,
//     view and moment it shows (shareNote) and carries the shadow (a snapshot overlay)
//   mode "eclipses" (opens and closes with the lens): the left dock with the choice of eclipse and its countdown, the
//     headline and its exact figures, the switch of what the map shows, «La sombra» (a slider over the eclipse in
//     Spain, ▶ to watch it pass, «Volver al máximo») and the safety line for that kind of eclipse; on phones the dock
//     repeats the colour key
//   overlay "eclipse-shadow" (z −12, while the panel is open): the hexes in partial eclipse, in the central phase or
//     with the Sun already set at the slider's moment, and the central path's limit along the hex edges (shadow.js)
//   URL hash: #lens=eclipses&eclipse=2027-08-02&eclipse_ver=duracion&eclipse_hora=10:47:30 (the moment on the
//     peninsula's clock)
// eclipses.json (pipeline/build/spain_eclipses.py, docs/DATA_CONTRACTS.md) loads the first time the panel opens; if it
// fails, the dock says so and offers to try again. A new eclipse or view sets the lens's values and calls refreshLens()
// once, as the sun lens (A31, A60); a new moment only repaints the shadow's canvas, at most once a frame and
// PAINT_GAP_MS apart (A171), so A18 and A26 stay intact.
import { country } from "../../app/country.js";
import { loadData } from "../../app/data.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { esc } from "../../format.js";
import { mapProjection } from "../../geo.js";
import { t } from "../../i18n.js";
import { bindPlayControl, player, playControl, syncPlayControl } from "../playback.js";
import { spainToday } from "../sun/solar.js";
import { weekPainter } from "../week.js";
import * as M from "./model.js";
import { COLORS, codeOf, createShadow } from "./shadow.js";

const FILE = "eclipses";
const LENS = "eclipses";
const MODE = "eclipses";
const AFTER = "atardecer";
const KEYS = { eclipse: "eclipse", view: "eclipse_ver", moment: "eclipse_hora" };
const PLAY_MS = 250; // «La sombra» plays a step every quarter of a second at ×1
const Z = -12; // over the map, under the explore fog (−10), the selection and the highlights
const RAMPS = {
  tapado: ["#f4e4ae", "#e3a85a", "#a65a68", "#4a2f66", "#120f2a"], // a little covered (pale sun) to nearly all (night)
  duracion: ["#3a2a5e", "#6e3f86", "#b45e86", "#e9915c", "#ffd56e"], // shortest to longest central phase
  hora: ["#22285a", "#553a8a", "#a8467e", "#e5704f", "#ffcf6e"], // earliest to latest maximum
};

// A key swatch: the shadow's colour over a sunlit hex, as it shows on the map.
const swatch = (color) => `background:linear-gradient(${color},${color}),${RAMPS.tapado[1]}`;

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const { w } = app;
  const proj = mapProjection(app.data.world.country?.projection);
  const after = app.lensById.get(AFTER);
  const lens = {
    id: LENS, group: after?.group ?? "land", name: t("ecl.lens.name"), emoji: "🌘", format: "pct", decimals: 0,
    scale: "linear", domain: null, higher_is: "neutral", unit: "", source: "nasa_eclipses", also_sources: ["ign_eclipses"],
    touch_details: true, description: t("ecl.loading"), null_label: t("ecl.loading"), ramp: RAMPS.tapado,
    values: new Array(w.grid?.size ?? w.raw.owner.length).fill(null),
  };
  app.addLens(lens, { after: after?.id });

  let doc = null, loading = null, tries = 0;
  let cells = [], index = new Map(), lons = [];
  let ecl = null, dec = null, band = null, list = [], step = 0;
  let view = "tapado";
  const pending = {}; // a link's values, applied once the file has loaded
  const decoded = new Map(); // eclipse id → {dec, band}
  let shadow = null, offOverlay = null;
  const today = () => spainToday();
  const dateLabel = (e) => new Intl.DateTimeFormat(country().locale, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })
    .format(new Date(e.date + "T12:00:00Z")).replace(".", "");

  // app.loadData keeps a failed load as null for the page's life, so «Reintentar» asks data.js for the file itself.
  const load = () => (loading ??= (tries++ ? loadData(FILE) : app.loadData(FILE)).catch(() => null).then((d) => {
    if (!d?.eclipses) {
      Object.assign(lens, { description: t("ecl.loadError"), null_label: t("ecl.loadError") });
      return false;
    }
    doc = d;
    cells = doc.cells;
    index = new Map(cells.map((c, k) => [c, k]));
    lons = proj ? cells.map((c) => proj.inverse(w.grid.cx(c), w.grid.cy(c))[0]) : cells.map(() => 0);
    lens.description = doc.description;
    const first = doc.eclipses.find((e) => e.id === pending.eclipse) ?? M.defaultEclipse(doc.eclipses, today());
    choose(first, { moment: pending.moment, view: pending.view });
    app.hash.update();
    return true;
  }));

  // --- the eclipse, the view and the moment --------------------------------------------------------------------------
  function decodedOf(e) {
    if (!decoded.has(e.id)) {
      const d = M.decode(e);
      decoded.set(e.id, { dec: d, band: M.bandEdges(w.grid, cells, d.c2.map((_, k) => M.inPath(d, k))) });
    }
    return decoded.get(e.id);
  }

  // The moment of the maximum where the central phase lasts longest: where «Volver al máximo» goes.
  const maxMoment = () => dec.max[index.get(ecl.spain.longest.cell)];

  function choose(e, { moment = null, view: v = null } = {}) {
    ecl = e;
    ({ dec, band } = decodedOf(e));
    list = M.steps(e.spain);
    const off = M.peninsulaOffset(e.date);
    const s = moment == null ? null : M.parseMoment(moment, off);
    step = M.nearestStep(list, s ?? maxMoment());
    if (v && M.VIEWS.includes(v)) view = v;
    shadow?.setLimit(band.edges);
    paintLens();
    paintShadow(true);
    render();
  }

  function setView(v) {
    if (v === view || !M.VIEWS.includes(v)) return;
    view = v;
    paintLens();
    paintShadow(true);
    renderView();
    app.hash.update();
  }

  function setStep(k, final = false) {
    const next = Math.max(0, Math.min(list.length - 1, k));
    if (next === step && !final) return;
    step = next;
    paintShadow(final);
    renderNow();
    app.hash.update();
  }

  // --- the lens ------------------------------------------------------------------------------------------------------
  const heading = () => (view === "duracion" ? t(`ecl.view.duracion.${ecl.kind}`)
    : view === "hora" ? t("ecl.heading.hora") : t(`ecl.view.${view}`));
  const tip = (cell) => {
    const k = index.get(cell);
    if (k == null || !dec) return "";
    return M.tipLines(ecl, dec, k, lons[k], band.near.has(k), Math.round(w.grid.W)).join(" · ");
  };

  function paintLens() {
    const values = new Array(lens.values.length).fill(null);
    const peninsula = M.peninsulaOffset(ecl.date);
    let lo = Infinity, hi = -Infinity;
    for (let k = 0; k < cells.length; k++) {
      let v;
      if (view === "tapado") v = M.coveredPct(dec, k) / 100;
      else if (view === "duracion") v = dec.dur[k] > 0 ? dec.dur[k] : null;
      else v = M.minuteOf(dec.vmax[k], peninsula);
      values[cells[k]] = v;
      if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
    }
    const format = { tapado: "pct", duracion: "int", hora: "clock" }[view];
    // The domain is the eclipse's own range, so nothing lies beyond it (`bounded`: no ≤ / ≥ on the key's ends).
    Object.assign(lens, {
      values, tip, heading: heading(), format, ramp: RAMPS[view], bounded: true,
      note: `${t(view === "duracion" ? `ecl.shows.duracion.${ecl.kind}` : `ecl.shows.${view}`)} ${ecl.note}`,
      null_label: t(`ecl.noCentral.${ecl.kind}`),
      domain: [lo, Math.max(hi, lo + (view === "tapado" ? 0.01 : 1))],
      format_value: view === "duracion" ? M.durationText : undefined,
    });
    if (app.state.lens === lens) app.refreshLens();
    panel.updateKey(lens, lens.heading);
  }

  // The shared image says which eclipse, what the colours measure and the shadow's moment.
  lens.shareNote = () => (ecl ? t("ecl.share", { date: dateLabel(ecl), kind: t(`ecl.kind.${ecl.kind}`), view: heading(),
    time: M.formatMoment(list[step], M.peninsulaOffset(ecl.date), true) }) : null);

  // --- «La sombra» ---------------------------------------------------------------------------------------------------
  const painter = weekPainter(() => {
    if (!shadow || !dec) return;
    const s = list[step];
    const codes = new Uint8Array(cells.length);
    for (let k = 0; k < cells.length; k++) codes[k] = codeOf(M.phaseAt(dec, k, s));
    shadow.paint(codes, ecl.kind, view === "duracion");
    app.requestDraw?.();
  });
  const paintShadow = (final = false) => painter.schedule(final);

  function startShadow() {
    shadow ??= createShadow(w.grid, cells);
    if (band) shadow.setLimit(band.edges);
    offOverlay ??= app.registerOverlay({ id: "eclipse-shadow", z: Z, snapshot: true, draw: (ctx, cam) => shadow.draw(ctx, cam) });
    paintShadow(true);
  }
  function stopShadow() {
    play.stop();
    painter.cancel();
    offOverlay?.();
    offOverlay = null;
  }

  const play = player({
    ms: PLAY_MS,
    step: (k) => setStep(k),
    sync: (on) => syncPlayControl(panel.dock?.querySelector(".ecl-play"), on, t("ecl.play")),
  });
  const togglePlay = () => {
    if (play.on) return play.stop();
    if (step >= list.length - 1) setStep(0, true);
    play.start({ next: () => (step + 1 < list.length ? step + 1 : null) });
  };

  // --- the dock ------------------------------------------------------------------------------------------------------
  const panel = lensPanel(app, lens, {
    mode: MODE, width: 340, open: build,
    close: () => {
      stopShadow();
      document.body?.classList.remove("ecl-open");
    },
  });

  function build(dock) {
    document.body?.classList.add("ecl-open");
    dock.innerHTML = `
      ${panelHead(lens.name, t("ecl.close"))}
      <div class="ecl-body"><p class="muted">${esc(t("ecl.loading"))}</p></div>`;
    load().then((ok) => {
      if (panel.dock !== dock) return;
      if (!ok) return failed(dock);
      dock.innerHTML = `
        ${panelHead(lens.name, t("ecl.close"))}
        <div class="chips ecl-picks" role="radiogroup" aria-label="${esc(t("ecl.eclipses"))}"></div>
        <p class="ecl-when"></p>
        <p class="ecl-headline"></p>
        <details class="ecl-fold"><summary>${esc(t("ecl.fold"))}</summary><div class="ecl-lines"></div></details>
        <div class="chips ecl-views" role="radiogroup" aria-label="${esc(t("ecl.views"))}"></div>
        ${panelKey()}
        <h3 class="ecl-sub">${esc(t("ecl.shadow"))}</h3>
        <input type="range" class="wk-slider ecl-slider" min="0" step="1" aria-label="${esc(t("ecl.slider"))}">
        <p class="ecl-moment"></p>
        <p class="ecl-now"></p>
        <div class="ecl-steps"><span class="ecl-play">${playControl({ cls: "wk-btn" })}</span>
          <button type="button" class="wk-btn ecl-tomax">${esc(t("ecl.toMax"))}</button></div>
        <div class="ecl-key" aria-hidden="true">
          <span><i style="${swatch(COLORS.partial)}"></i>${esc(t("ecl.key.partial"))}</span>
          <span class="ecl-key-central"><i></i></span>
          <span><i style="${swatch(COLORS.set)}"></i>${esc(t("ecl.key.set"))}</span></div>
        <p class="ecl-safety"></p>`;
      dock.querySelector(".ecl-picks").onclick = (ev) => {
        const b = ev.target.closest?.("[data-eclipse]");
        const e = b && doc.eclipses.find((x) => x.id === b.dataset.eclipse);
        if (e && e !== ecl) {
          play.stop();
          choose(e);
          app.hash.update();
        }
      };
      dock.querySelector(".ecl-views").onclick = (ev) => {
        const b = ev.target.closest?.("[data-view]");
        if (b) setView(b.dataset.view);
      };
      const slider = dock.querySelector(".ecl-slider");
      slider.oninput = () => setStep(+slider.value);
      slider.onchange = () => setStep(+slider.value, true);
      dock.querySelector(".ecl-tomax").onclick = () => {
        play.stop();
        setStep(M.nearestStep(list, maxMoment()), true);
      };
      bindPlayControl(dock.querySelector(".ecl-play"), { toggle: togglePlay });
      syncPlayControl(dock.querySelector(".ecl-play"), false, t("ecl.play"));
      startShadow();
      render();
    });
  }

  // The file did not load: say so, and offer to ask for it again.
  function failed(dock) {
    dock.querySelector(".ecl-body").innerHTML = `<p class="muted">${esc(t("ecl.loadError"))}</p>
      <button type="button" class="wk-btn ecl-retry">${esc(t("ecl.retry"))}</button>`;
    dock.querySelector(".ecl-retry").onclick = () => {
      loading = null;
      Object.assign(lens, { description: t("ecl.loading"), null_label: t("ecl.loading") });
      build(dock);
    };
  }

  function render() {
    const dock = panel.dock;
    if (!dock || !doc || !dock.querySelector(".ecl-picks")) return;
    const now = today(), past = M.lastPast(doc.eclipses, now);
    dock.querySelector(".ecl-picks").innerHTML = doc.eclipses.map((e) => {
      const on = e === ecl;
      const date = dateLabel(e);
      const what = e === past ? t("ecl.previous") : t(`ecl.kind.${e.kind}`);
      return `<button type="button" class="chip" role="radio" aria-checked="${on}" data-eclipse="${e.id}">${esc(date)} · ${esc(what)}</button>`;
    }).join("");
    dock.querySelectorAll(".ecl-picks [data-eclipse]").forEach((b) => b.classList.toggle("on", b.dataset.eclipse === ecl.id));
    const c = M.countdown(now, ecl.date);
    dock.querySelector(".ecl-when").textContent = t(`ecl.when.${c.when}`, { n: c.days });
    dock.querySelector(".ecl-headline").textContent = ecl.headline;
    dock.querySelector(".ecl-lines").innerHTML = [...ecl.fold, t("ecl.credit", { credit: doc.acknowledgement }),
      t("ecl.checkCredit", { citation: doc.ign_citation }), doc.vintage]
      .map((l) => `<p>${esc(l)}</p>`).join("");
    const slider = dock.querySelector(".ecl-slider");
    slider.max = String(list.length - 1);
    renderView();
    renderNow();
  }

  function renderView() {
    const dock = panel.dock;
    const host = dock?.querySelector(".ecl-views");
    if (!host || !ecl) return;
    host.innerHTML = M.VIEWS.map((v) => {
      const name = v === "duracion" ? t(`ecl.view.duracion.${ecl.kind}`) : t(`ecl.view.${v}`);
      return `<button type="button" class="chip${v === view ? " on" : ""}" role="radio" aria-checked="${v === view}" data-view="${v}">${esc(name)}</button>`;
    }).join("");
    // The central phase's swatch, drawn as the shadow draws it in this view.
    const annular = ecl.kind === "annular", ringOnly = view === "duracion";
    const fill = ringOnly ? "transparent" : annular ? COLORS.annular : COLORS.total;
    const ring = annular || ringOnly ? `;box-shadow:inset 0 0 0 2px ${annular ? COLORS.ring : COLORS.total}` : "";
    dock.querySelector(".ecl-key-central").innerHTML =
      `<i style="${swatch(fill)}${ring}"></i>${esc(t(`ecl.Phase.${ecl.kind}`))}`;
    // A total eclipse can be watched without a filter during totality alone; an annular one, never (DECISIONS E454).
    dock.querySelector(".ecl-safety").textContent = t(`ecl.safety.${ecl.kind}`);
    panel.updateKey(lens, lens.heading);
  }

  function renderNow() {
    const dock = panel.dock;
    if (!dock?.querySelector(".ecl-now") || !ecl) return;
    const s = list[step], off = M.peninsulaOffset(ecl.date);
    const time = M.formatMoment(s, off, true);
    dock.querySelector(".ecl-slider").value = String(step);
    dock.querySelector(".ecl-moment").textContent = t("ecl.moment", { time });
    const n = M.phaseCounts(dec, s);
    dock.querySelector(".ecl-now").textContent = n.central
      ? t("ecl.now.central", { phase: t(`ecl.Phase.${ecl.kind}`), n: n.central })
      : n.partial ? t("ecl.now.partial", { n: n.partial }) : t("ecl.now.none");
  }

  // --- the URL -------------------------------------------------------------------------------------------------------
  const open = () => app.mode === MODE && ecl;
  const fromLink = (key, value) => {
    if (value == null) return;
    if (!doc) {
      pending[key] = value;
      if (app.mode !== MODE) app.setMode(MODE);
      return;
    }
    if (key === "eclipse") {
      const e = doc.eclipses.find((x) => x.id === value);
      if (e && e !== ecl) choose(e);
    } else if (key === "view") setView(value);
    else {
      const s = M.parseMoment(value, M.peninsulaOffset(ecl.date));
      if (s != null) setStep(M.nearestStep(list, s), true);
    }
    if (app.mode !== MODE) app.setMode(MODE);
  };
  app.hash.register(KEYS.eclipse, { get: () => (open() ? ecl.id : null), set: (v) => fromLink("eclipse", v) });
  app.hash.register(KEYS.view, { get: () => (open() ? view : null), set: (v) => fromLink("view", v) });
  app.hash.register(KEYS.moment, {
    get: () => (open() ? M.formatMoment(list[step], M.peninsulaOffset(ecl.date)) : null),
    set: (v) => fromLink("moment", v),
  });
}
