// The State's wheat silos and granaries year by year, «Silos del trigo» / «Wheat silos», on a map whose data has
// silos.json (Spain; DECISIONS A176, E465-E468).
//
//   lens "silos" in the heritage group, after the battles: each hex takes the units of the Red Nacional de Silos y
//     Graneros put in service in it up to the chosen year (log ramp over a fixed domain, [1, the most of any hex with
//     every unit], so a colour is the same count in every year; a hex with none is grey); its tooltip lists the hex's
//     units: name, kind, SENPA type, year, floor area, demolished, and what FEGA says of it
//   mode "silos" (app/lensPanel.js): the kind chips (todos, silos, graneros), a year slider with previous, next and
//     play (one year a step, ../playback.js), the strip of units put in service per year (silos and granaries
//     stacked), the colour key on phones, the units of the year (a click flies to the hex), what the State still
//     owns (FEGA's table, and its sales by year), and a fold with the exact figures, the rules and the sources
//   URL hash: #lens=silos&silos_anio=1960&silos_tipo=silos|graneros, defaults left out (the last year with a unit, «todos»)
//   overlay "silos-dots" (timeline/dots.js): a dot on each hex with a unit while the hexes are too small to read
// silos.json loads the first time the lens opens. A change of year or kind recounts the hexes over typed arrays and
// repaints with refreshLens() only (A18 and A26 stay intact); play adds no history entries. The rules live in model.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, int, longDate } from "../../format.js";
import { approx } from "../../approx.js";
import { flyToCells } from "../../app/flyToCells.js";
import { dotsOverlay } from "../timeline/dots.js";
import { bindPlayControl, player as makePlayer, playControl, syncPlayControl } from "../playback.js";
import * as M from "./model.js";

const FILE = "silos";
const MODE = "silos";
const LENS_ID = "silos";
const KEYS = { year: "silos_anio", kind: "silos_tipo" };
const TICK_MS = 250; // play: one year a step at ×1 (playback.js divides it by the speed)
const FLY_SCALE = 2.4; // css px per km at most when a unit's hex flies into view
// Straw to deep ochre, apart from the battles' magenta and the crops' greens; the dots get a dark rim.
const RAMP = ["#f3e2a6", "#e9c46a", "#d9a441", "#c07f2a", "#9a5b1f", "#6e3b16"];
const GRANARY_FILL = "rgba(243,226,166,.85)"; // the strip's granaries, over the silos' gold
const DOTS = { min: 4, per: 1.4, max: 9 };
const REASONS = ["no_coordinates", "no_year", "other_class", "outside"];
const day = (iso) => longDate(...iso.split("-").map(Number)); // "2026-12-03" → «3 de diciembre de 2026»

/** The tooltip and list text of unit k of the file: «Silo de Daroca: silo tipo D, 1956, 1.204 m² de planta; del
 *  FEGA, a la venta: 3.700 t». Exported for the tests. */
export function unitText(doc, k) {
  const u = doc.units, kind = doc.kinds.find((x) => x.id === u.kind[k])?.name ?? "";
  const bits = [u.type[k] ? t("silos.kindType", { kind: kind.toLowerCase(), type: u.type[k] }) : kind.toLowerCase(), String(u.year[k])];
  if (u.area[k]) bits.push(t("silos.area", { m2: int(u.area[k]) }));
  if (u.demolished[k]) bits.push(t("silos.demolished"));
  const f = M.fegaOf(u.fega[k]);
  if (f?.owned) bits.push(t(f.silos > 1 ? "silos.fega.ownedGroup" : "silos.fega.owned", { t: int(f.tonnes), n: f.silos }));
  else if (f?.sold) bits.push(t(f.group ? "silos.fega.soldGroup" : "silos.fega.sold", { years: f.years.join(t("silos.or")), n: f.group }));
  return `${u.name[k]}: ${bits.join(", ")}`;
}

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const n = app.w.raw.owner.length;
  const anchor = app.lensById.get("batallas") || app.lensById.get("castles");
  // A127: the note names the lens of today's crops by its own title, so it follows a change of title.
  const crops = app.lensById.get("crops")?.name;
  const note = crops ? t("silos.note", { crops }) : t("silos.noteAlone");
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "heritage", name: t("silos.lens"), icon: "l-silo", emoji: "🍞", format: "int",
    unit: t("silos.unit.todos"), unit_one: t("silos.unitOne.todos"), scale: "log", domain: [1, 2], higher_is: "neutral",
    source: "wikidata_silos", description: t("silos.desc"), note, ramp: RAMP,
    values: new Array(n).fill(null), null_label: t("silos.loading"),
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;

  let doc = null, P = null, names = null, bars = null;
  let state = null; // {year, kind} on screen
  let linked = null; // what the URL holds: changed by a manual change or a link, never by play
  let wanted = {}; // what a link named before the data arrived
  let token = 0, el = {}, mark = null, cells = [];

  const range = () => doc.years;
  const last = () => doc.years[1];

  // --- the lens ----------------------------------------------------------------------------------------------------
  function paint() {
    const layer = M.layer(P, n, state.year, state.kind);
    cells = [];
    layer.count.forEach((v, c) => v && cells.push([c, v]));
    Object.assign(lens, { values: layer.count, labels: layer.labels, names, domain: [1, doc.domain_max],
      name: t(`silos.lens.${state.kind}`, { year: state.year }), null_label: t(`silos.none.${state.kind}`),
      unit: t(`silos.unit.${state.kind}`), unit_one: t(`silos.unitOne.${state.kind}`) });
    state.total = layer.total;
    if (ours()) app.refreshLens();
  }

  const dots = dotsOverlay(app, { id: "silos-dots", z: 40, active: ours, cells: () => cells, size: DOTS });
  let offDots = null;

  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("silos.lens"), t("silos.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("silos.lens"),
    open(dock) {
      message(dock, "silos.loading");
      offDots = app.registerOverlay(dots);
      load(++token);
    },
    close() {
      token++;
      stop(false);
      offDots?.();
      offDots = null;
      unmark();
      el = {};
      wanted = {};
      if (doc) {
        state = { year: last(), kind: M.DEFAULT_KIND };
        linked = null;
        paint();
      }
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return; // closed meanwhile
    if (!data?.units?.qid?.length) return message(panel.dock, "silos.loadError");
    if (!doc) {
      doc = data;
      P = M.pack(doc.units);
      names = doc.units.qid.map((_, k) => unitText(doc, k));
      bars = M.strip(doc.by_year, doc.years);
      const out = REASONS.reduce((s, r) => s + (doc.left_out[r] || 0), 0);
      lens.description = `${t("silos.desc")} ${t("silos.descCounts", { shown: int(P.n), out: int(out) })}`;
    }
    // A link's year was only checked to be four digits before the file came: one outside the file's years is dropped,
    // and the URL rewritten to what is on screen.
    state = { year: M.parseYear(wanted.year, range()) ?? last(), kind: wanted.kind ?? M.DEFAULT_KIND };
    linked = { year: state.year, kind: state.kind };
    wanted = {};
    paint();
    build();
    render();
    app.hash.update();
  }

  function writeLink() {
    linked = { year: state.year, kind: state.kind };
    app.hash.update();
  }
  /** Show another year or kind; a manual change (`commit`) also writes the URL. */
  function choose(next, commit = true) {
    if (!doc) return;
    const s = { ...state, ...next };
    const same = s.year === state.year && s.kind === state.kind;
    state = s;
    if (!same) {
      unmark();
      paint();
      render();
    }
    if (commit) writeLink();
  }

  // Each key of a link opens the panel unless the link names another lens; a missing key is its default on a link of this
  // lens, and nothing on any other (every link sets every key, to null when absent: avisos' rule).
  const linkFor = (key, parse, def) => ({
    get() {
      if (!panel.dock) return null;
      if (!doc || !linked) return wanted[key] != null ? String(wanted[key]) : null;
      return linked[key] === def() ? null : String(linked[key]);
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l != null && l !== LENS_ID) return;
      // A link without this key on a closed panel (pasted, or Back to a view without it) leaves it closed.
      if (v == null && app.mode !== MODE) return;
      const value = v == null ? null : parse(v);
      if (v != null && value == null) return app.hash.update(); // not a year or a kind: the link shows what is on screen
      if (!doc) {
        if (value == null) delete wanted[key];
        else wanted[key] = value;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      if (app.mode !== MODE) app.setMode(MODE);
      stop(false);
      choose({ [key]: value ?? def() }, false);
      linked = { year: state.year, kind: state.kind }; // what the link names, without writing it back
    },
  });
  // Before the file arrives a year is only checked to be four digits (its range comes with the file).
  app.hash.register(KEYS.year, linkFor("year", (v) => M.parseYear(v, doc ? range() : [1000, 9999]), () => last()));
  app.hash.register(KEYS.kind, linkFor("kind", M.parseKind, () => M.DEFAULT_KIND));

  // --- play: one year a step to the last (from the first at the end); no history entries ----------------------------
  const player = makePlayer({
    ms: () => TICK_MS, stopOnInput: false,
    step: (year) => choose({ year }, false),
    settle: writeLink,
    sync: () => render(),
  });
  function play() {
    if (player.on || !doc) return;
    if (state.year >= last()) choose({ year: range()[0] }, false);
    let first = true;
    player.start({
      next: () => (first ? ((first = false), state.year) : Math.min(last(), state.year + 1)),
      last: (year) => year >= last(),
    });
  }
  function stop(commit = true) {
    if (!player.stop()) return false;
    if (commit) writeLink();
    return true;
  }

  // --- a unit on the map -------------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function show(k) {
    mark = flyToCells(app, [P.cell[k]], FLY_SCALE);
    panel.dock?.querySelectorAll("[data-k][aria-current]").forEach((b) => b.removeAttribute("aria-current"));
    panel.dock?.querySelector(`[data-k="${k}"]`)?.setAttribute("aria-current", "true");
  }

  // --- the dock: built once per opening, then updated in place --------------------------------------------------------
  function build() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const f = doc.fega, w = doc.wikidata, L = lang();
    const chip = (k) => `<button type="button" class="tl-btn" data-kind="${k}" aria-pressed="false">${esc(t(`silos.kind.${k}`))}</button>`;
    const left = REASONS.filter((r) => doc.left_out[r]);
    const out = left.reduce((s, r) => s + doc.left_out[r], 0);
    const reasons = left.map((r) => t(`silos.left.${r}`, { n: int(doc.left_out[r]) })).join(", ");
    const untied = f.owned.rows.filter((r) => !r.qids.length);
    const owned = f.owned.rows.map((r) => `<tr><td>${esc(r.locality)}</td><td>${esc(r.province)}</td><td class="n">${int(r.silos)}</td><td class="n">${int(r.tonnes.reduce((a, b) => a + b, 0))}</td></tr>`).join("");
    const sold = Object.entries(f.sold.by_year).map(([y, c]) => `${y}: ${int(c)}`).join(" · ");
    const link = (href, text) => `<a href="${esc(href)}" target="_blank" rel="noopener">${esc(text)}</a>`;
    dock.innerHTML = `
      ${panelHead("", t("silos.close"))}
      <p class="tl-sum">${esc(t("silos.lead", { n: approx(f.silos + f.graneros, L), from: f.from, to: f.to }))}</p>
      <p class="tl-year"><b class="tl-y"></b></p>
      <span class="tl-seg" role="group" aria-label="${esc(t("silos.kindGroup"))}">${M.KINDS.map(chip).join("")}</span>
      <div class="tl-strip"><svg preserveAspectRatio="none" role="img"></svg></div>
      <input type="range" class="tl-slider" min="${range()[0]}" max="${range()[1]}" step="1" aria-label="${esc(t("silos.slider"))}">
      <div class="tl-controls">
        <button type="button" class="tl-btn tl-prev" aria-label="${esc(t("silos.prev"))}" title="${esc(t("silos.prev"))}">‹</button>
        <button type="button" class="tl-btn tl-next" aria-label="${esc(t("silos.next"))}" title="${esc(t("silos.next"))}">›</button>
        ${playControl({ cls: "tl-btn" })}
      </div>
      ${panelKey()}
      <p class="tl-sum sl-sum"></p>
      <p class="tl-note muted">${esc(note)}</p>
      <h3 class="tl-h3 sl-list-h"></h3>
      <ol class="dk-list sl-list"></ol>
      <h3 class="tl-h3">${esc(t("silos.owned.title"))}</h3>
      <p class="tl-note">${esc(t("silos.owned.lead", { t: approx(f.owned.tonnes, L, { feminine: true }) }))}</p>
      <table class="sl-table"><thead><tr><th>${esc(t("silos.col.locality"))}</th><th>${esc(t("silos.col.province"))}</th><th class="n">${esc(t("silos.col.silos"))}</th><th class="n">${esc(t("silos.col.tonnes"))}</th></tr></thead>
        <tbody>${owned}</tbody>
        <tfoot><tr><td colspan="2">${esc(t("silos.col.total"))}</td><td class="n">${int(f.owned.silos)}</td><td class="n">${int(f.owned.tonnes)}</td></tr></tfoot></table>
      <p class="tl-note muted">${esc(t("silos.sold", { since: Object.keys(f.sold.by_year)[0], n: approx(f.sold.printed, L, { feminine: true }) }))} ${esc(sold)}</p>
      <details class="mu-details sl-fold"><summary>${esc(t("silos.fold"))}</summary>
        <p class="tl-note">${esc(t("silos.exact.fega", { silos: int(f.silos), graneros: int(f.graneros), from: f.from, to: f.to, t: int(f.tonnes), basic: int(f.red_basica), sale: f.sale_from }))}</p>
        <p class="tl-note">${esc(t("silos.exact.wikidata", { items: int(w.items), silos: int(w.silos), castles: int(w.castles), graneros: int(w.graneros), dated: int(w.dated), located: int(w.located), demolished: int(w.demolished), wiki: int(w.wiki) }))}</p>
        <p class="tl-note">${esc(doc.counts)}</p>
        <p class="tl-note">${esc(doc.owned_gap)} ${esc(t("silos.exact.owned", { units: int(f.owned.units), silos: int(f.owned.silos), t: int(f.owned.tonnes) }))}${untied.length ? ` ${esc(t("silos.exact.untied", {
          n: untied.length, count: int(untied.length), tied: int(f.owned.silos - untied.reduce((s, r) => s + r.silos, 0)), silos: int(f.owned.silos),
          places: untied.map((r) => r.locality).join(", ") }))}` : ""}</p>
        <p class="tl-note">${esc(t("silos.exact.sold", { rows: int(f.sold.rows), printed: int(f.sold.printed) }))} ${esc(doc.privacy)}</p>
        <p class="tl-note">${esc(doc.no_capacity)} ${link(doc.links.barciela, t("silos.barciela"))}</p>
        <p class="tl-note muted">${esc(doc.rules)} ${link(doc.links.typology, t("silos.typology"))}</p>
        ${out ? `<p class="tl-note muted">${esc(t("silos.leftOut", { n: out, count: int(out), reasons }))}</p>` : ""}
        <p class="tl-note muted">${t("silos.source", { day: esc(day(doc.retrieved)), fega: link(f.url, "FEGA"), legal: link(f.legal, t("silos.legal")), updated: esc(day(f.updated)) })}</p>
      </details>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), y: q(".tl-y"), svg: q(".tl-strip svg"), slider: q(".tl-slider"), prev: q(".tl-prev"),
      next: q(".tl-next"), sum: q(".sl-sum"), listH: q(".sl-list-h"), list: q(".sl-list"), strip: false };
    el.slider.oninput = () => { stop(false); choose({ year: +el.slider.value }, false); };
    el.slider.onchange = () => choose({ year: +el.slider.value });
    el.svg.onclick = (e) => {
      const r = el.svg.getBoundingClientRect(), span = range()[1] - range()[0] + 1;
      const i = Math.floor(((e.clientX - r.left) / r.width) * span);
      stop(false);
      choose({ year: range()[0] + Math.max(0, Math.min(span - 1, i)) });
    };
    el.prev.onclick = () => { stop(false); choose({ year: Math.max(range()[0], state.year - 1) }); };
    el.next.onclick = () => { stop(false); choose({ year: Math.min(last(), state.year + 1) }); };
    bindPlayControl(dock, { toggle: () => (player.on ? stop() : play()) });
    dock.querySelectorAll("[data-kind]").forEach((b) => (b.onclick = () => { stop(false); choose({ kind: b.dataset.kind }); }));
    el.list.onclick = (e) => {
      if (e.target.closest?.("a")) return; // the name's link opens the article
      const row = e.target.closest?.("[data-k]");
      if (row) show(+row.dataset.k);
    };
  }

  function row(k) {
    const u = doc.units, wiki = u.wiki[k] ? doc.links.wiki.replace("{}", encodeURIComponent(u.wiki[k].replace(/ /g, "_")))
      : `https://www.wikidata.org/wiki/${u.qid[k]}`;
    return `<li class="dk-item bt-row" data-k="${k}">
      <a class="dk-name" href="${esc(wiki)}" target="_blank" rel="noopener">${esc(u.name[k])}</a>
      <span class="dk-where">${esc(unitText(doc, k).slice(u.name[k].length + 2))}</span></li>`;
  }

  function render() {
    if (!doc || !state || !el.slider) return;
    const [from, to] = range(), span = to - from + 1;
    el.title.textContent = lens.name;
    el.y.textContent = String(state.year);
    panel.dock.querySelectorAll("[data-kind]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.kind === state.kind)));
    if (!el.strip) {
      el.strip = true;
      const top = Math.max(1, ...bars.silos.map((s, i) => s + bars.graneros[i])), h = (c) => (40 * c) / top;
      el.svg.setAttribute("viewBox", `0 0 ${span} 40`);
      el.svg.setAttribute("aria-label", t("silos.strip", { from, to }));
      el.svg.innerHTML = bars.silos.map((s, i) => {
        const g = bars.graneros[i];
        return (s ? `<rect x="${i}" y="${40 - h(s)}" width="1" height="${h(s)}"/>` : "")
          + (g ? `<rect x="${i}" y="${40 - h(s) - h(g)}" width="1" height="${h(g)}" fill="${GRANARY_FILL}"/>` : "");
      }).join("") + `<line class="tl-now" y1="0" y2="40"/>`;
    }
    const now = el.svg.querySelector(".tl-now");
    now?.setAttribute("x1", state.year - from + 0.5);
    now?.setAttribute("x2", state.year - from + 0.5);
    el.slider.value = String(state.year);
    el.slider.setAttribute("aria-valuetext", t("silos.valuetext", { year: state.year, n: state.total, count: int(state.total) }));
    el.prev.disabled = state.year <= from;
    el.next.disabled = state.year >= to;
    syncPlayControl(panel.dock, player.on, t("silos.play"));
    el.sum.setAttribute("aria-live", player.on ? "off" : "polite");
    el.sum.textContent = state.total ? t(`silos.summary.${state.kind}`, { year: state.year, n: state.total, count: approx(state.total, lang()) })
      : t("silos.noneUpTo", { none: t(`silos.none.${state.kind}`), year: state.year });
    const shown = M.ofYear(P, state.year, state.kind);
    el.listH.textContent = t("silos.listYear", { year: state.year, n: shown.length, count: int(shown.length) });
    el.list.innerHTML = shown.length ? shown.map(row).join("") : `<li class="muted">${esc(t("silos.empty"))}</li>`;
    if (ours()) panel.updateKey(lens, t(`silos.key.${state.kind}`));
  }
}
