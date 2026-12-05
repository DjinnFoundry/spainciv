// Surnames by province, on a map whose data has apellidos.json (Spain; DECISIONS A98, E287-E289).
//
//   lenses "apellido_frecuente" (the province's most frequent first surname), "apellidos_diez" (the share with one of
//     the province's ten most frequent) and "apellido" (the ‰ of residents with the chosen surname, GARCIA in
//     lenses.json), group Población, from lenses.json
//   mode "apellidos" (app/lensPanel.js: opens and closes with any of the three): the left dock with the search field
//     «Tu primer apellido» (suggestions from the provinces' fifty), the colour key on phones, and below it, for
//     «Tu apellido», the surname's figures in Spain, the provinces where it is among the fifty (hover rings one, a click
//     flies to it), the others in one sentence and the link to INE's own table of it; for the other three lenses, the
//     52 provinces with their most frequent surname and the share of residents who carry it («Lo llevan»), their most
//     characteristic surname and their ten's share, sortable and clickable
//   URL hash: #lens=apellido&apellido=ALQUEZAR; no key = GARCIA. The surname stays in the browser.
// apellidos.json loads the first time the panel opens; apellidos_espana.json (2 MB, every surname of 20 people or more)
// the first time the search field gets focus or a surname is chosen. A surname replaces the lens's `values` and
// repaints with refreshLens() only, so A18 and A26 stay intact; closing the panel puts GARCIA back, which is what the
// lens picker shows. The rules live in model.js.
import { country } from "../../app/country.js";
import { retrying } from "../../app/data.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { flyToCells } from "../../app/flyToCells.js";
import { t } from "../../i18n.js";
import { esc, fixed, int, pct } from "../../format.js";
import * as M from "./model.js";

const MODE = "apellidos";
const HASH_KEY = "apellido";
const FILE = "apellidos", SPAIN_FILE = "apellidos_espana";
const FLY_SCALE = 1.2; // css px per km at most when a province flies into view

export function install(app) {
  const lenses = M.LENS_IDS.map((id) => app.lensById.get(id));
  if (!country().data?.includes(FILE) || lenses.some((l) => !l)) return;
  const yours = lenses[M.LENS_IDS.indexOf(M.YOURS)];
  const ours = (l) => lenses.includes(l);
  const owner = app.w.raw.owner, states = app.w.raw.states;
  const provOf = M.provinceOfCell(owner, states);
  const ownerOf = Object.fromEntries(states.map((s, o) => [s.fips, o]));
  const cellsOf = states.map(() => []);
  owner.forEach((o, c) => o >= 0 && cellsOf[o]?.push(c));
  // GARCIA as lenses.json has it; its values may be in a file of their own (app.lensValues), in by the first paint.
  const base = { values: yours.values, heading: yours.heading, national: yours.national, surname: yours.surname,
                 national_decimals: yours.national_decimals };
  const lang = () => country().lang;

  let doc = null, national = null, nationalIndex = null, nationalAsked = false, nationalFailed = false;
  let surname = base.surname; // the surname «Tu apellido» shows
  let wanted = null; // a surname a link named before the data arrived
  let sort = { key: "name", dir: 1 };
  let el = {}, mark = null, token = 0;

  const spainPermille = (s) => (nationalIndex ? M.spainFigures(national, nationalIndex, s)?.permille ?? null : M.spainFromDoc(doc, s));

  // --- the lens ----------------------------------------------------------------------------------------------------
  yours.tip = (i) => {
    const code = provOf[i], p = code && doc?.provinces[code];
    if (!p) return null;
    const line = M.tipLine(p, surname);
    if (!line.in) return t("apellidos.tip.out", { last: line.last, permille: fixed(line.lastPermille, 1) });
    const r = M.ratio(line.permille, spainPermille(surname));
    return r == null ? t("apellidos.tip.rank", { rank: line.rank })
      : t("apellidos.tip.in", { rank: line.rank, times: fixed(r, r < 10 ? 1 : 0) });
  };

  /** Show `s` on «Tu apellido» (GARCIA when null); `hash` puts it in the URL. */
  function choose(s, { hash = true } = {}) {
    s = s ?? M.DEFAULT;
    if (!doc) return void (wanted = s);
    surname = s;
    paint();
    if (s !== M.DEFAULT || nationalAsked) needNational();
    if (app.state.lens !== yours) app.setLens(yours);
    render();
    if (hash) app.hash.update();
  }

  function paint() {
    const isBase = surname === base.surname;
    yours.values = isBase ? base.values : M.valuesFor(doc, surname, provOf);
    yours.heading = isBase ? base.heading : t("apellidos.heading", { surname });
    yours.surname = surname;
    const sp = spainPermille(surname);
    // Spain's ‰ to three significant figures, shown with two (compare's legend line): 0,00049 ‰, not 0 ‰
    yours.national = isBase ? base.national : sp == null ? undefined : +sp.toPrecision(3);
    yours.national_decimals = isBase ? base.national_decimals : sp == null ? undefined : M.decimalsFor(sp);
    if (app.state.lens === yours) app.refreshLens();
  }

  // Spain's surnames, the first time a surname is typed or chosen. A failed load says so and is asked again the next
  // time a surname needs it.
  const loadNational = retrying(() => app.loadData(SPAIN_FILE).catch(() => null).then((d) => {
    if (d?.rows?.length) {
      national = d;
      nationalIndex = M.nationalIndex(d);
      if (doc) paint(); // Spain's ‰ for a surname outside Spain's hundred
    }
    nationalFailed = !national;
    render();
    return national;
  }));
  function needNational() {
    nationalAsked = true;
    return loadNational();
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("apellidos.panel"), t("apellidos.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lenses, {
    mode: MODE, label: t("apellidos.panel"), pick: () => yours,
    open(dock) {
      message(dock, "apellidos.loading");
      load(++token);
    },
    close() {
      token++;
      unmark();
      el = {};
      wanted = null;
      if (doc && surname !== base.surname) {
        surname = base.surname;
        paint(); // GARCIA again: the picker shows the lens as lenses.json has it
      }
    },
  });
  app.on("lens", (l) => { if (ours(l)) render(); });

  async function load(my) {
    const [data, values] = await Promise.all([doc || app.loadData(FILE).catch(() => null), base.values ?? app.lensValues(yours)]);
    if (my !== token) return;
    base.values = values;
    if (!values || !data?.provinces || Object.keys(data.provinces).length !== states.length) return message(panel.dock, "apellidos.loadError");
    doc = data;
    build();
    const w = wanted;
    wanted = null;
    if (w != null && w !== surname) choose(w, { hash: false });
    else render();
  }

  // A link with a surname opens «Tu apellido» unless it names another lens; without the key, GARCIA.
  app.hash.register(HASH_KEY, {
    get: () => (panel.dock && app.state.lens === yours && (wanted ?? surname) !== M.DEFAULT ? wanted ?? surname : null),
    set(v) {
      if (v == null) { // Back to a link without the key: GARCIA, if «Tu apellido» is on
        wanted = null;
        if (doc && panel.dock && app.state.lens === yours && surname !== M.DEFAULT) choose(null, { hash: false });
        return;
      }
      const l = app.hash.value("lens");
      const s = M.parseSurname(v);
      if ((l != null && l !== yours.id) || s == null) return;
      if (app.mode !== MODE) app.setMode(MODE);
      if (app.state.lens !== yours) app.setLens(yours);
      if (doc) choose(s, { hash: false });
      else wanted = s;
    },
  });

  // --- a province on the map ---------------------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  const ring = (code) => { mark = { cells: new Set(cellsOf[ownerOf[code]] ?? []) }; app.setHighlight(mark); };
  const fly = (code) => { mark = flyToCells(app, cellsOf[ownerOf[code]] ?? [], FLY_SCALE); };
  function hoverable(node) {
    const at = (e) => e.target.closest?.("[data-code]");
    node.onpointerover = node.onfocusin = (e) => { const b = at(e); if (b) ring(b.dataset.code); };
    node.onpointerleave = () => unmark();
    node.onclick = (e) => {
      const s = e.target.closest?.("[data-sort]");
      if (s) return sortBy(s.dataset.sort);
      const b = at(e);
      if (b) fly(b.dataset.code);
    };
  }

  // --- the dock: built once per opening, then updated in place (the search field keeps its focus) -----------------
  function build() {
    const dock = panel.dock;
    if (!dock) return;
    const options = M.suggestions(doc).map((s) => `<option value="${esc(s)}"></option>`).join("");
    dock.innerHTML = `
      ${panelHead(t("apellidos.panel"), t("apellidos.close"))}
      <form class="ap-search" role="search">
        <label for="ap-input">${esc(t("apellidos.field"))}</label>
        <div class="ap-row"><input id="ap-input" type="search" list="ap-names" autocomplete="off" spellcheck="false"
          maxlength="${M.MAX_LENGTH}" placeholder="${esc(t("apellidos.placeholder"))}">
        <button type="submit" class="wk-btn">${esc(t("apellidos.show"))}</button></div>
        <datalist id="ap-names">${options}</datalist>
      </form>
      <p class="muted ap-how">${esc(t("apellidos.how"))}</p>
      ${panelKey()}
      <div data-yours></div>
      <div data-table></div>
      <p class="wk-note muted">${esc(t("apellidos.note"))}</p>
      <p class="wk-note muted">${esc(t("apellidos.source", { date: longDay(doc.date) }))}</p>`;
    const q = (s) => dock.querySelector(s);
    el = { input: q("#ap-input"), form: q(".ap-search"), yours: q("[data-yours]"), table: q("[data-table]") };
    el.input.onfocus = () => needNational();
    el.form.onsubmit = (e) => {
      e.preventDefault();
      const s = M.parseSurname(el.input.value);
      if (s) choose(s);
    };
    el.input.onchange = () => { const s = M.parseSurname(el.input.value); if (s && M.suggestions(doc).includes(s)) choose(s); };
    hoverable(el.yours);
    hoverable(el.table);
  }

  const longDay = (iso) => new Intl.DateTimeFormat(country().locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(iso + "T00:00:00Z"));
  // `listed` false: not in the national list, so INE's application may have a figure (5 to 19 people) or none
  const ineLink = (s, listed = true) => `<a href="${esc(M.ineLink(s, lang()))}" target="_blank" rel="noopener">${esc(t(
    !M.ineDirect(s) ? "apellidos.ineForm" : listed ? "apellidos.ine" : "apellidos.ineLookup"))}</a>`;
  const count = (n) => (n == null ? t("apellidos.unpublished") : int(n));

  function render() {
    if (!doc || !el.yours) return;
    const l = app.state.lens;
    const showYours = l === yours || !ours(l);
    el.yours.hidden = !showYours;
    el.table.hidden = showYours;
    // The field holds the surname only on «Tu apellido»; `surname` keeps it for a return there
    if (document.activeElement !== el.input) el.input.value = l === yours ? surname : "";
    const nowhere = showYours ? renderYours() : (renderTable(), false);
    if (ours(l)) panel.updateKey(l, l === yours ? t("apellidos.key.yours", { surname }) : t(`apellidos.key.${l.id}`));
    if (l === yours && nowhere) blankKey();
  }

  // A surname outside every province's fifty leaves the map grey: the key says so instead of showing the ramp
  function blankKey() {
    const key = panel.dock?.querySelector(".pk-key");
    if (!key) return;
    key.querySelector(".pk-ramp").hidden = true;
    key.querySelector(".pk-ticks").innerHTML = `<span>${esc(yours.null_label ?? "")}</span>`;
    key.setAttribute("aria-label", `${t("apellidos.key.yours", { surname })}: ${yours.null_label ?? ""}`);
  }

  /** The surname's figures; true when it is in no province's fifty (the map is all grey). */
  function renderYours() {
    // Spain's figures: the national list's once it is in, else Spain's hundred of apellidos.json (no second surname)
    const spain = nationalIndex ? M.spainFigures(national, nationalIndex, surname) : M.spainTopFigures(doc, surname);
    const sp = spain?.permille ?? M.spainFromDoc(doc, surname);
    const { inside, outside } = M.provincesOf(doc, surname, sp);
    const parts = [`<h3 class="wk-h3">${esc(surname)}</h3>`];
    if (!inside.length) parts.push(`<p class="ap-nowhere">${esc(t("apellidos.nowhere"))}</p>`);
    if (spain) {
      parts.push(`<p>${esc(t("apellidos.spain", { rank: int(spain.rank), first: int(spain.first), permille: fixed(spain.permille, M.decimalsFor(spain.permille)) }))}</p>`);
      if ("second" in spain) parts.push(`<p class="muted">${esc(t("apellidos.spainMore", { second: count(spain.second), both: count(spain.both) }))}</p>`);
    } else if (national || nationalFailed) {
      parts.push(`<p>${esc(t(nationalFailed ? "apellidos.nationalError" : "apellidos.unknown"))}</p>`);
    } else parts.push(`<p class="muted">${esc(t("apellidos.loadingSpain"))}</p>`);
    if (inside.length) {
      parts.push(`<h3 class="wk-h3">${esc(t(inside.length === 1 ? "apellidos.insideOne" : "apellidos.inside", { n: inside.length }))}</h3><ol class="dk-list">${inside.map((x) => `
        <li><button type="button" class="dk-item" data-code="${esc(x.code)}" title="${esc(t("apellidos.fly"))}">
          <b class="dk-name">${esc(x.name)}</b>
          <span class="dk-when">${esc(t(x.ratio == null ? "apellidos.row" : "apellidos.rowRatio", {
            permille: fixed(x.permille, 1), rank: x.rank, times: x.ratio == null ? "" : fixed(x.ratio, x.ratio < 10 ? 1 : 0) }))}</span></button></li>`).join("")}</ol>`);
    }
    if (inside.length) parts.push(`<p class="muted">${esc(outside.length === 0 ? t("apellidos.everywhere") : t("apellidos.outside", { n: outside.length }))}</p>`);
    parts.push(`<p class="ap-link">${ineLink(surname, !!spain || !national)}</p>`);
    el.yours.innerHTML = parts.join("");
    return !inside.length;
  }

  // «Alicante/Alacant» may break after its slash, so five columns fit the dock
  const wrapSlash = (name) => esc(name).replace(/\//g, "/<wbr>");

  function sortBy(key) {
    sort = { key, dir: sort.key === key ? -sort.dir : key === "name" ? 1 : -1 };
    renderTable();
  }

  function renderTable() {
    const rows = M.provinceRows(doc, sort.key, sort.dir);
    const head = (key) => {
      const on = sort.key === key, aria = on ? (sort.dir > 0 ? "ascending" : "descending") : "none";
      return `<th scope="col" aria-sort="${aria}"><button type="button" class="ap-sort" data-sort="${key}">${esc(t(`apellidos.col.${key}`))}${on ? (sort.dir > 0 ? " ▲" : " ▼") : ""}</button></th>`;
    };
    // Spain's figure of each share column: «Lo llevan», Σ of the leaders ÷ the residents; «Diez», Spain's ten
    const share = M.spainShare(doc);
    el.table.innerHTML = `${share == null ? "" : `<p class="muted">${esc(t("apellidos.spainShare", { pct: pct(share, 1) }))}</p>`}
      <p class="muted">${esc(t("apellidos.spainTen", { pct: pct(doc.spain.top10_share, 1) }))}</p>
      <table class="ap-table"><thead><tr>${M.SORTS.map(head).join("")}</tr></thead><tbody>${rows.map((r) => `
        <tr data-code="${esc(r.code)}" tabindex="0" title="${esc(t("apellidos.fly"))}"><th scope="row">${wrapSlash(r.name)}</th>
          <td>${esc(r.leader)}</td><td class="ap-num">${esc(pct(r.share, 1))}</td>
          <td>${esc(r.characteristic)} <span class="muted">×${esc(fixed(r.ratio, 0))}</span></td>
          <td>${esc(pct(r.ten, 1))}</td></tr>`).join("")}</tbody></table>`;
    el.table.querySelectorAll("tr[data-code]").forEach((tr) => (tr.onkeydown = (e) => { if (e.key === "Enter") fly(tr.dataset.code); }));
  }
}
