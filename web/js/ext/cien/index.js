// «Cada 100 € del ayuntamiento» / «Every €100 of the town hall», on a map whose data has hacienda_cien.json (Spain;
// DECISIONS A160, E434, E435).
//
//   lens "cada_100" in the lens picker (Hacienda pública / Public finance), after "payment_period": each land hex
//     coloured by how many euros of every 100 its town halls spend on one slice, or take in from it (the pooled share
//     of spain_cien.py); the tooltip names up to TIP_TOWNS of its municipalities with their own figure and how many
//     have a liquidation, and while the panel is open says a click picks one. Until the lens first opens its picker
//     tile describes it in one line; «Cargando…» only while the files load. Spain's figure is the lens's `national`
//     and changes with the slice.
//   mode "cien" (app/lensPanel.js): the left dock, a bottom sheet on phones. The switch «En qué gasta» / «De dónde
//     saca» and the slices with Spain's figure (a pick repaints the map); the colour key on phones; «Tu ayuntamiento»
//     (first on phones): a search over the map's municipalities, or a tap on a hex that lists its municipalities, most
//     residents first (the Padrón spread over the land, rounded), and selects the first; the town hall's two lists of
//     slices, largest first, with Spain's figure beside each, a warning when a slice is extreme and a line when it
//     books nothing under 338 (fiestas), the exact figures in a fold, and «Ver en el mapa», which rings and flies to
//     its hexes (a new town hall takes the ring off).
//   URL hash: #lens=cada_100&cien=gasto.fiestas&ayto=28079 (no `cien` = gasto.fiestas, no `ayto` = none chosen).
// The two files are asked for together the first time the lens opens; the map paints as soon as hacienda_cien.json is
// in, and the search and the town hall wait for the municipal file. A failed request is asked again on the next open
// (app.loadData forgets it, app/data.js loadOnce). A slice replaces the lens's values and repaints with refreshLens()
// only, so A18 and A26 stay intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { retrying } from "../../app/data.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { dropMark, flyToCells, phoneCover } from "../../app/flyToCells.js";
import { landCells } from "../../hex.js";
import { t } from "../../i18n.js";
import { esc, int, longDate } from "../../format.js";
import * as M from "./model.js";

const FILE = "hacienda_cien", TOWNS_FILE = "hacienda_cien_municipios";
const LENS_ID = "cada_100", AFTER = "payment_period";
const BASE = { gasto: "municipal_spending", ingreso: "municipal_taxes" }; // the per-inhabitant lens each side points to
const MODE = "cien";
const KEYS = { slice: "cien", town: "ayto" };
const FLY_SCALE = 5; // css px per km at most when a town hall's hexes fly into view
const RAMP = ["#14121f", "#2f2850", "#55447a", "#8a6a99", "#c79aa4", "#f4d9b8"]; // dusk violet to warm sand

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const after = app.lensById.get(AFTER);
  const counties = app.data.world.counties;
  const size = app.w.raw.owner.length, cells = landCells(app.w.raw.owner); // the rows of hacienda_cien.json
  const lens = {
    id: LENS_ID, group: after?.group ?? "hacienda", name: t("cien.title"), emoji: "🪙", format: "float", decimals: 1,
    scale: "linear", domain: null, higher_is: "neutral", unit: t("cien.unit.gasto"), source: "conprel_liquidaciones",
    touch_details: true, national_basis: "source", heading: t("cien.title"), description: t("cien.about"),
    null_label: t("cien.loading"), ramp: RAMP, values: new Array(size).fill(null), format_value: (v) => M.euros100(v),
  };
  app.addLens(lens, { after: after?.id });

  let doc = null, towns = null, index = null, failed = false;
  let slice = M.parseSlice(M.DEFAULT);
  let town = null; // the county index «Tu ayuntamiento» shows
  let hexTowns = []; // the municipalities of the last hex tapped
  let side = slice.side; // the side the slice list shows
  let mark = null, el = {};
  const bySize = (k) => towns?.get(k)?.residents ?? 0; // search results: the bigger town halls first

  // --- the lens ----------------------------------------------------------------------------------------------------
  function paint() {
    if (!doc) return;
    const s = M.sliceOf(doc, slice);
    Object.assign(lens, {
      values: M.cellValues(doc, cells, slice, size), domain: doc.domain[slice.side][slice.id],
      heading: t(`cien.heading.${slice.side}`, { slice: s.name }), unit: t(`cien.unit.${slice.side}`),
      national: doc.spain[slice.side][slice.id], description: doc.description, null_label: doc.null_label,
      note: `${t(`cien.note.${slice.side}`, { other: app.lensById.get(BASE[slice.side])?.name ?? t(`cien.base.${slice.side}`) })} ${doc.note[slice.side]}`,
    });
    if (app.state.lens === lens) app.refreshLens();
  }
  lens.tip = (i) => {
    if (!doc || !towns) return null;
    const list = M.cellTowns(doc, index, towns, i);
    if (!list.length) return null;
    // The hex's own figure is the tooltip's lens line already.
    const lines = [];
    const named = list.filter((x) => x.town).slice(0, M.TIP_TOWNS)
      .map((x) => `${counties[x.county].name}: ${M.euros100(x.town[slice.side][slice.id])}`);
    if (named.length) lines.push(named.join(" · "));
    const reporting = list.filter((x) => x.town).length;
    if (reporting < list.length) lines.push(t("cien.tip.reporting", { n: reporting, of: list.length }));
    return lines;
  };

  function gotSlices(d) {
    if (doc || !d?.hex) return;
    doc = d;
    index = M.cellIndex(cells);
    if (!M.parseSlice(M.sliceKey(slice), doc)) {
      slice = M.parseSlice(M.DEFAULT); // a link's slice the data does not have: the default, and the link says so
      side = slice.side;
      app.hash.update();
    }
    paint();
    render();
  }
  // The map paints from the first file (230 kB gzipped); the second (322 kB) is for the search, the taps and the
  // tooltip's town halls. A failed load is forgotten, so the next opening of the lens or the panel tries again.
  const load = retrying(() => {
    if (!doc) Object.assign(lens, { description: t("cien.loading"), heading: t("cien.loading") });
    return Promise.all([
      app.loadData(FILE).catch(() => null).then(gotSlices),
      app.loadData(TOWNS_FILE).catch(() => null).then((m) => { if (!towns && m?.rows) towns = M.municipalIndex(m); }),
    ]).then(() => {
      failed = !(doc && towns);
      if (failed) {
        if (!doc) {
          Object.assign(lens, { description: t("cien.loadError"), null_label: t("cien.loadError"), heading: t("cien.loadError") });
          if (app.state.lens === lens) app.refreshLens();
        }
      }
      render();
      return failed ? null : doc;
    });
  });
  app.on("lens", (l) => { if (l === lens) load(); });

  // --- choices -----------------------------------------------------------------------------------------------------
  function pickSlice(s, { hash = true } = {}) {
    slice = s;
    side = s.side;
    paint();
    render();
    if (hash) app.hash.update();
  }
  function pickTown(k, { hash = true } = {}) {
    if (k !== town) unmark(); // the ring marks the town hall the panel shows, or none
    town = k;
    render();
    if (hash) app.hash.update();
  }

  app.hash.register(KEYS.slice, {
    get: () => (app.state.lens === lens && M.sliceKey(slice) !== M.DEFAULT ? M.sliceKey(slice) : null),
    set(v) {
      const s = M.parseSlice(v ?? M.DEFAULT, doc);
      if (s) pickSlice(s, { hash: false });
      else if (doc) pickSlice(M.parseSlice(M.DEFAULT)); // a slice the data does not have: the default, in the link too
    },
  });
  app.hash.register(KEYS.town, {
    get: () => (app.state.lens === lens && town != null ? counties[town].geoid : null),
    set(v) { pickTown(M.parseTown(v, counties), { hash: false }); },
  });

  // A tap on a hex while the panel is open lists its municipalities and selects the first.
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc || !towns) return false;
    const cell = ev.city ? ev.city.cell : ev.cell;
    hexTowns = cell == null || cell < 0 ? [] : M.cellTowns(doc, index, towns, cell);
    if (!hexTowns.length) return true; // the sea or abroad: the panel keeps the tap
    pickTown(hexTowns[0].county);
    return true;
  });

  // --- the panel ---------------------------------------------------------------------------------------------------
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("cien.title"),
    open(dock) {
      lens.click_hint = t("cien.clickHint"); // the tooltip: a click picks a town hall, not the province
      build(dock);
      load();
      render();
    },
    close() {
      delete lens.click_hint;
      unmark();
      el = {};
      hexTowns = [];
    },
  });

  function unmark() {
    mark = dropMark(app, mark);
  }
  function fly(k) {
    const its = cells.filter((_, j) => doc.parts[j].some(([c]) => c === k));
    mark = flyToCells(app, its, FLY_SCALE, app.isMobile?.() ? phoneCover(app) : {});
  }

  function build(dock) {
    const slices = `
      <div class="cn-sides" role="group" aria-label="${esc(t("cien.sides"))}"></div>
      <ol class="wk-list cn-slices" data-slices></ol>
      ${panelKey()}`;
    // Finding one's own town hall is the panel's main use: on a phone's bottom sheet it goes first, within reach.
    const yours = `
      <h3 class="wk-h3">${esc(t("cien.yours"))}</h3>
      <form class="ap-search" role="search">
        <label for="cn-input">${esc(t("cien.search"))}</label>
        <div class="ap-row"><input id="cn-input" type="search" autocomplete="off" spellcheck="false"
          placeholder="${esc(t("cien.placeholder"))}"></div>
      </form>
      <ol class="dk-list cn-results" data-results></ol>
      <div data-town></div>`;
    dock.innerHTML = `
      ${panelHead(t("cien.title"), t("cien.close"))}
      ${app.isMobile?.() ? yours + slices : slices + yours}
      <p class="wk-note muted" data-source></p>`;
    const q = (s) => dock.querySelector(s);
    el = { slices: q("[data-slices]"), sides: q(".cn-sides"), input: q("#cn-input"), results: q("[data-results]"),
           town: q("[data-town]"), source: q("[data-source]"), form: q(".ap-search") };
    el.sides.onclick = (e) => {
      const b = e.target.closest?.("[data-side]");
      if (b) { side = b.dataset.side; render(); }
    };
    el.slices.onclick = (e) => {
      const b = e.target.closest?.("[data-slice]");
      if (b) pickSlice(M.parseSlice(b.dataset.slice));
    };
    el.form.onsubmit = (e) => {
      e.preventDefault();
      const first = M.search(counties, el.input.value, 1, bySize)[0];
      if (first != null) { hexTowns = []; pickTown(first); }
    };
    el.input.oninput = () => renderResults();
    el.results.onclick = (e) => {
      const b = e.target.closest?.("[data-county]");
      if (!b) return;
      if (b.closest("[data-results]") && el.input) el.input.value = "";
      if (!b.dataset.hex) hexTowns = [];
      pickTown(+b.dataset.county);
    };
    el.town.onclick = (e) => { if (e.target.closest?.("[data-fly]") && town != null) fly(town); };
  }

  function render() {
    if (!el.slices) return;
    const status = `<li class="muted">${esc(t(failed ? "cien.loadError" : "cien.loading"))}</li>`;
    // Nothing to search until the town halls' accounts are in.
    el.form.hidden = el.results.hidden = !towns;
    el.town.hidden = !doc;
    if (!doc) {
      el.slices.innerHTML = status;
      return;
    }
    el.sides.innerHTML = M.SIDES.map((s) => `<button type="button" class="wk-btn" data-side="${s}" aria-pressed="${s === side}">${
      esc(doc.sides[s].name)}</button>`).join("");
    el.slices.innerHTML = doc.sides[side].slices.map((s) => {
      const key = M.sliceKey({ side, id: s.id }), on = key === M.sliceKey(slice);
      return `<li><button type="button" class="wk-row cn-slice" data-slice="${esc(key)}" aria-pressed="${on}">
        <span class="wk-name">${esc(s.name)}</span>
        <span class="wk-val muted">${esc(t("cien.spainValue", { value: M.euros100(doc.spain[side][s.id]) }))}</span></button>${
        // the chosen slice's note (the foral route of «Del Estado», what «Gobierno» holds) where the map is read
        on && s.note ? `<p class="wk-note muted">${esc(M.sentence(s.note))}</p>` : ""}</li>`;
    }).join("");
    panel.updateKey(lens, lens.heading);
    el.source.textContent = t("cien.source", { year: doc.year, date: longDate(...doc.updated.split("-").map(Number)) });
    if (!towns) {
      el.town.innerHTML = `<ol class="wk-list">${status}</ol>`;
      return;
    }
    renderResults();
    renderTown();
  }

  function renderResults() {
    if (!el.results || !towns) return;
    const query = String(el.input.value ?? "").trim();
    const found = M.search(counties, query, M.RESULTS, bySize);
    const list = query ? found.map((k) => ({ county: k })) : hexTowns;
    const fromHex = !query && hexTowns.length > 0;
    el.results.innerHTML = (fromHex ? `<li class="muted">${esc(t("cien.hexTowns", { n: hexTowns.length }))}</li>` : "")
      + list.map((x) => `<li><button type="button" class="dk-item" data-county="${x.county}"${fromHex ? " data-hex=\"1\"" : ""}
        ${x.county === town ? "aria-current=\"true\"" : ""}><span class="dk-name">${esc(counties[x.county].name)}</span>
        ${x.residents != null ? `<span class="dk-when muted">${esc(t("cien.residentsHere", { n: int(M.roughly(x.residents)) }))}</span>` : ""}</button></li>`).join("")
      + (query && !found.length ? `<li class="muted">${esc(t("cien.noMatch"))}</li>` : "");
  }

  function bars(row, side) {
    const rows = M.townRows(doc, row, side);
    const max = Math.max(1e-9, ...rows.map((r) => Math.abs(r.value ?? 0)));
    const other = M.SIDES.find((s) => s !== side);
    const warn = M.extreme(row, side) ? `<p class="wk-note muted">${esc(t(`cien.extreme.${side}`, {
      year: doc.year, total: int(side === "gasto" ? row.spending : row.income), other: int(other === "gasto" ? row.spending : row.income) }))}</p>` : "";
    // A zero under 338 says how the town hall books, not that it holds no festivities (Madrid is one).
    const zero = side === "gasto" && M.noFiestas(row) ? `<p class="wk-note muted">${esc(t("cien.fiestasZero"))}</p>` : "";
    return `<h4 class="cn-h4">${esc(t(`cien.list.${side}`))}</h4><ol class="wk-list">${rows.map((r) => `
      <li class="wk-row cn-bar"><span class="wk-name">${esc(r.name)}</span>
        <span class="wk-val"><b>${esc(M.euros100(r.value))}</b> <span class="muted">${esc(t("cien.spainValue", { value: M.euros100(r.spain) }))}</span></span>
        <span class="wk-bar"><i style="width:${(Math.max(0, r.value ?? 0) / max * 100).toFixed(1)}%;background:var(--gold)"></i></span></li>`).join("")}</ol>${warn}${zero}`;
  }

  function exact(row) {
    const per = (v) => (row.residents ? int(v / row.residents) : "–");
    const lines = M.SIDES.map((s) => `<tr><th colspan="3">${esc(doc.sides[s].name)}</th></tr>` + doc.sides[s].slices.map((x) => `
      <tr><td>${esc(x.name)}${x.note ? `<br><span class="muted">${esc(M.sentence(x.note))}</span>` : ""}</td>
        <td class="ap-num">${esc(M.euros100(row[s][x.id], 2))}</td><td class="muted">${esc(x.codes.join(", "))}${M.nested(doc, s, x) ? ` ${esc(t("cien.exact.nested"))}` : ""}</td></tr>`).join(""));
    return `<details class="cn-exact"><summary>${esc(t("cien.exact"))}</summary>
      <p>${esc(t("cien.exact.totals", { spending: int(row.spending), income: int(row.income), perSpending: per(row.spending),
        perIncome: per(row.income), residents: row.residents == null ? "–" : int(row.residents), year: doc.year }))}</p>
      <table class="ap-table"><thead><tr><th>${esc(t("cien.exact.slice"))}</th><th>${esc(t("cien.exact.share"))}</th>
        <th>${esc(t("cien.exact.codes"))}</th></tr></thead><tbody>${lines.join("")}</tbody></table></details>`;
  }

  function renderTown() {
    if (!el.town) return;
    if (town == null) {
      el.town.innerHTML = `<p class="muted">${esc(t("cien.pick"))}</p>`;
      return;
    }
    const row = towns.get(town), name = counties[town].name;
    const head = `<p class="cn-town"><b>${esc(name)}</b>
      <button type="button" class="wk-btn" data-fly>${esc(t("cien.fly"))}</button></p>`;
    if (!row) {
      el.town.innerHTML = `${head}<p>${esc(doc.null_label)}</p>`;
      return;
    }
    el.town.innerHTML = head + M.SIDES.map((s) => bars(row, s)).join("") + exact(row);
  }
}
