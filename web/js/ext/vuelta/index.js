// «Desde tu última visita» / "Since your last visit", on a map whose data has vuelta.json (Spain; DECISIONS A138,
// A139, E389-E392): what moved in the reservoirs, AEMET's warnings and the Padrón since the data the visitor last saw.
//
//   the card: a floating panel (top right on desktop, beside an open city panel; above the lens dock on phones), like
//     the expedition's, with one sentence per series that moved (one rounded figure, model.js), a closed «Ficha» with
//     the exact figures, both dates and the source under each, the novedades not opened yet, the visitor's place and
//     «Seguir»; a click on a sentence flies to its basin, zone or municipality, and for the reservoirs and the warnings
//     puts on their lens
//   it opens by itself after the first frame on a visit with a stored record, no view in the link (the camera alone
//     is no view: model.js linkHasView), «Por dónde empezar» already closed and some line with news (E389); when the
//     series moved without news, the baseline is written and nothing opens. The help dialog's action opens it at any
//     time, on the baseline this session started from; Esc, ✕, «Seguir» and sending an expedition close it, and
//     closing writes the new baseline. On a phone, a sentence that opens a lens with its own sheet hides the card
//     while that lens is on: it comes back when the visitor leaves the lens, with nothing written
//   the place row and «Seguir» sit under the scrolling lines; on a desktop the card keeps clear of the lens legend
//   mode "vuelta": «Elegir municipio» takes the next map click (a banner means its city's municipality; a hex with
//     several municipalities lists them) or a name typed in the card
// The record is `<product>.vuelta` in localStorage (model.js); without storage there is neither card nor help action.
// vuelta.json loads only when the visitor has a record (or once, on a first visit, to write it); embalses.json and
// avisos.json only when their series moved; vuelta_padron.json when the Padrón moved or a place is set or being chosen. Nothing here touches the cached map (A18, A26): a
// highlight, and the repaint a lens pick causes.
import { country } from "../../app/country.js";
import { retryable } from "../../app/data.js";
import { creditsBelowTopBar, FEW, FEW_SCALE, FLY_SCALE, flyToMark, phoneCover } from "../../app/flyToCells.js";
import { esc } from "../../format.js";
import { lang, t } from "../../i18n.js";
import { openHash, readSeen } from "../novedades/model.js";
import { seen as welcomeSeen } from "../welcome/model.js";
import * as M from "./model.js";

const FILE = "vuelta", PADRON_FILE = "vuelta_padron";
const MODE = "vuelta";
const PHONE = "(max-width: 700px)";

const storage = () => {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null; // a sandbox that forbids even reading the property
  }
};
const phone = () => globalThis.matchMedia?.(PHONE).matches ?? false;

function injectCss() {
  if (!globalThis.document?.head || document.getElementById("vuelta-css")) return;
  const l = document.createElement("link");
  l.id = "vuelta-css";
  l.rel = "stylesheet";
  l.href = new URL("../../../css/vuelta.css", import.meta.url).href;
  document.head.appendChild(l);
}

export function install(app) {
  const has = (f) => !!country().data?.includes(f);
  if (!has(FILE) || !M.readVisit(storage(), country().product).ok) return;
  injectCss();
  const product = country().product, locale = country().locale, raw = app.w.raw;
  const startHash = globalThis.location?.hash ?? ""; // before the app writes its own state into the URL
  let doc = null, detail = null;
  // The record the card compares with: read the first time the card is worked out, then kept for the session, so the
  // help action shows the same lines after a close has stored the new baseline.
  let visit = null;
  let card = null, mark = null, miss = false, choices = null, query = "";
  let live = false; // the card is meant to be on screen (a refresh that lands after a close draws nothing)
  let fresh = false; // the baseline was written by this session, on a first visit: there is nothing to compare yet
  let sheet = null; // on a phone, the lens whose sheet the card stepped aside for: {lens, fly}
  let shown = { lines: [], unopened: 0 };

  // A failed load is forgotten (retryable): the next call asks again.
  const load = retryable(() => app.loadData(FILE).then((d) => (doc = d?.vintages ? d : null), (err) => {
    console.info(`${FILE}.json not loaded (${err?.message || err})`);
    return null;
  }));
  const optional = (name, want) => (want && has(name) ? app.loadData(name).catch(() => null) : Promise.resolve(null));
  const loadDetail = async () => (detail ||= await optional(PADRON_FILE, true));
  const write = (v) => M.writeVisit(storage(), product, v);

  // --- when it opens --------------------------------------------------------------------------------------------
  async function start() {
    if (M.linkHasView(startHash)) return; // a link with a view neither opens the card nor rewrites the record
    const { visit: stored } = M.readVisit(storage(), product);
    if (stored && country().welcome && !welcomeSeen(storage(), product)) return; // welcome first; keep the baseline
    if (!(await load())) return;
    if (!stored) return void firstVisit(); // the baseline, no card
    visit = stored;
    if (M.shouldOpen({ hash: startHash, storage: storage(), product, doc, welcome: !!country().welcome })) {
      await work();
      if (M.hasNews(shown)) return void show();
    }
    write(M.nextVisit(stored, doc, M.localDay())); // nothing moved, or nothing worth a card
  }
  app.on("extensions", () => setTimeout(start, 0)); // after the first frame and after «Por dónde empezar»

  function firstVisit() {
    visit = M.nextVisit(null, doc, M.localDay());
    fresh = true;
    write(visit);
  }

  /** Open the card on this session's baseline (the stored one the first time; a first visit's own, written now). */
  async function open() {
    live = true;
    if (!doc) panel(`<p class="muted">${esc(t("vuelta.loading"))}</p>`);
    if (!(await load())) return void (live && panel(`<p class="muted">${esc(t("vuelta.loadError"))}</p>`));
    if (!visit) visit = M.readVisit(storage(), product).visit;
    if (!visit) firstVisit();
    await work();
    if (live) show(); // unless it was closed while loading
  }

  /** Put the card on screen with the lines worked out (one floating card at a time). */
  function show() {
    document.querySelector?.(".xp-card [data-close]")?.click?.();
    live = true;
    render();
  }

  /** Load what the moved series and the place need, then work out the lines for the baseline. */
  async function work() {
    const m = M.moved(doc.vintages, visit.seen);
    const [embalses, avisos, padron, nov] = await Promise.all([optional("embalses", m.embalses), optional("avisos", m.avisos),
      visit.home ? loadDetail() : null, optional("novedades", true)]);
    const home = M.homeOf(raw, visit.home, padron);
    // Without vuelta_padron.json the place has no hex: the lines speak of Spain rather than of the wrong place.
    const at = home && home.cell >= 0 ? home : null;
    shown = M.lines({ doc, seen: visit.seen, home: at, embalses, avisos, padron: at ? padron : null, raw, lang: lang(), locale,
                      novedades: nov?.items ?? null, novSeen: readSeen(storage(), `${product}.novedades`) });
  }

  async function refresh() {
    await work();
    if (live && card) render();
  }

  function close() {
    live = false;
    sheet = null;
    if (app.mode === MODE) app.setMode(null);
    if (doc && visit) write(M.nextVisit(M.readVisit(storage(), product).visit ?? visit, doc, M.localDay()));
    clearMark();
    card?.remove();
    card = null;
    document.body.classList.remove("vt-open");
  }

  /** On a phone, step aside for a lens's sheet (`lens`), and fly to `fly` once that lens is on and its sheet laid out. */
  function stepAside(lens, fly) {
    sheet = { lens, fly };
    card.hidden = true;
    document.body.classList.remove("vt-open"); // the lens legend shows with its lens
    if (app.state.lens?.id === lens) flyAfterSheet();
  }
  function flyAfterSheet() {
    const f = sheet?.fly;
    if (!f) return;
    sheet.fly = null;
    setTimeout(() => sheet && fly(f), 0); // after the lens's own "lens" listeners have opened its sheet
  }
  /** Back from a lens's sheet, as it was. */
  function comeBack() {
    sheet = null;
    if (!card) return;
    card.hidden = false;
    document.body.classList.add("vt-open");
    place();
  }
  app.on("lens", (lens) => {
    if (!sheet) return;
    if (lens?.id === sheet.lens) flyAfterSheet();
    else comeBack();
  });

  // --- the card -------------------------------------------------------------------------------------------------
  const sourceTitle = (id) => (app.data.sources || []).find((s) => s.id === id)?.title ?? null;
  const btn = (attr, label) => `<button type="button" class="btn vt-small" ${attr}>${esc(label)}</button>`;
  const label = (h) => M.placeLabel(h.name, h.province);

  function lineHtml(l, k) {
    const src = sourceTitle(l.source);
    const fine = [...l.ficha, ...(src ? [t("vuelta.source", { title: src })] : [])].map((f) => `<p class="vt-fine">${esc(f)}</p>`).join("");
    return `<li class="vt-line"><button type="button" class="vt-go" data-go="${k}" title="${esc(t("vuelta.show"))}">${esc(l.text)}</button>
      <details class="vt-ficha"><summary>${esc(t("vuelta.ficha"))}</summary>${fine}</details></li>`;
  }

  const homeButtons = (list) => list.map((r) => M.homeOf(raw, r, detail)).filter(Boolean)
    .map((h) => btn(`data-home="${esc(h.geoid)}"`, label(h))).join("");

  function pickHtml() {
    const prompt = choices ? "vuelta.home.which" : miss ? "vuelta.home.miss" : "vuelta.home.pick";
    return `<p class="vt-home-text">${esc(t(prompt))}</p>
      ${choices ? `<div class="vt-choices">${homeButtons(choices)}</div>` : ""}
      <input type="search" class="vt-search" data-search autocomplete="off" spellcheck="false" placeholder="${esc(t("vuelta.home.search"))}"
        aria-label="${esc(t("vuelta.home.search"))}" value="${esc(query)}">
      <div class="vt-choices" data-results aria-live="polite">${resultsHtml()}</div>${btn("data-cancel", t("vuelta.home.cancel"))}`;
  }

  function resultsHtml() {
    if (!query.trim()) return "";
    const hits = M.searchHomes(raw, detail, query);
    return hits.length ? homeButtons(hits) : `<p class="vt-home-text">${esc(t("vuelta.home.noMatch"))}</p>`;
  }

  function homeHtml() {
    const home = M.homeOf(raw, visit.home);
    if (!home) return `<p class="vt-home-text">${esc(t("vuelta.home.none"))}</p>${btn("data-pick", t("vuelta.home.choose"))}`;
    return `<p class="vt-home-text">${esc(t("vuelta.home", { place: label(home) }))}</p>
      ${btn("data-pick", t("vuelta.home.change"))}${btn("data-unset", t("vuelta.home.remove"))}`;
  }

  function render() {
    const date = M.dayText(visit.at, locale);
    const body = shown.lines.length
      ? `<p class="vt-intro">${esc(t("vuelta.intro", { date }))}</p><ul class="vt-lines">${shown.lines.map(lineHtml).join("")}</ul>
         ${shown.unopened ? `<p class="vt-nov">${esc(M.novedadesText(shown.unopened, lang()))}
           <button type="button" class="btn vt-small" data-nov>${esc(t("vuelta.novedades.open"))}</button></p>` : ""}`
      : `<p class="vt-intro">${esc(fresh ? t("vuelta.first") : t("vuelta.nothing", { date }))}</p>`;
    // While choosing, the picker takes the scrolling body; otherwise the place row stays in view under the lines.
    if (app.mode === MODE) panel(`<div class="vt-home vt-picking">${pickHtml()}</div>`, "");
    else panel(body, `<div class="vt-home">${homeHtml()}</div>`);
    if (app.mode === MODE && !phone()) card.querySelector?.("[data-search]")?.focus?.(); // a phone keeps its keyboard down
  }

  /** Put `html` in the card's scrolling body (the card made on first use), and `foot` with «Seguir» under it. */
  function panel(html, foot = null) {
    if (!card) {
      card = document.createElement("section");
      card.className = "panel float-card vt-card";
      card.setAttribute("role", "region");
      card.setAttribute("aria-label", t("vuelta.title"));
      card.addEventListener("click", onClick);
      card.addEventListener("input", onInput);
      card.addEventListener("toggle", place, true); // a fold opened or closed
      const area = phone() && document.getElementById("lens-area");
      area ? area.insertBefore(card, area.firstChild) : document.body.appendChild(card);
      document.body.classList.add("vt-open");
    }
    card.innerHTML = `<header class="vt-head"><span class="vt-kicker">${esc(t("vuelta.title"))}</span>
        <button type="button" class="icon-btn vt-close" data-close aria-label="${esc(t("vuelta.close"))}">✕</button></header>
      <div class="vt-body" aria-live="polite">${html}</div>
      ${foot != null ? `<footer class="vt-foot">${foot}<div class="vt-actions"><button type="button" class="btn vt-done" data-close>${esc(t("vuelta.continue"))}</button></div></footer>` : ""}`;
    place();
  }

  function onClick(e) {
    const el = e.target.closest?.("[data-close], [data-go], [data-nov], [data-pick], [data-unset], [data-cancel], [data-home]");
    if (!el) return;
    if (el.hasAttribute("data-close")) return close();
    if (el.hasAttribute("data-nov")) return void (location.hash = openHash(location.hash, { novedades: "1" }));
    if (el.hasAttribute("data-pick")) return void app.setMode(MODE);
    if (el.hasAttribute("data-cancel")) return void app.setMode(null);
    if (el.hasAttribute("data-unset")) return setHome(null);
    if (el.hasAttribute("data-home")) return setHome({ geoid: el.getAttribute("data-home") });
    const line = shown.lines[+el.getAttribute("data-go")];
    if (line) go(line);
  }

  function onInput(e) {
    if (!e.target?.hasAttribute?.("data-search")) return;
    query = e.target.value;
    const box = card?.querySelector?.("[data-results]");
    if (box) box.innerHTML = resultsHtml();
  }

  /** A sentence's click: its lens, if it has one (a lens with its own panel, through the link, as Novedades opens it),
   *  then the flight. On a phone that lens's sheet would cover the card, so the card steps aside until the visitor
   *  leaves the lens, and the flight waits for the sheet. */
  function go(line) {
    const { cells = [], states = [], open: params } = line.go;
    const target = cells.length || states.length ? { cells, states } : null;
    clearMark();
    if (params && phone()) stepAside(params.lens, target);
    if (params) location.hash = openHash(location.hash, params);
    if (target && !(params && phone())) fly(target);
  }

  function fly({ cells, states }) {
    clearMark();
    const few = !states.length && cells.length <= FEW;
    mark = flyToMark(app, { cells: new Set(cells), states: new Set(states) }, few ? FEW_SCALE : FLY_SCALE, pads());
  }

  function pads() {
    const r = card && !card.hidden ? card.getBoundingClientRect?.() : null;
    if (phone()) {
      const p = phoneCover(app), a = app.visibleArea();
      return r?.height ? { ...p, padBottom: Math.max(p.padBottom, Math.round(a.y1 - r.top) + 12) } : p;
    }
    return { padTop: 24 + creditsBelowTopBar(app), padRight: 24 + Math.round(r?.width ?? 0) };
  }

  function clearMark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
    app.requestDraw?.();
  }

  /** On a desktop, keep the card clear of the lens legend: below it when the legend is a strip at the top right (beside
   *  a docked panel), above it when it is the card at the bottom right. */
  function place() {
    if (!card?.style) return;
    card.style.top = card.style.maxHeight = "";
    const lg = document.getElementById?.("legend");
    if (phone() || !lg || lg.hidden) return;
    const l = lg.getBoundingClientRect(), c = card.getBoundingClientRect();
    if (!l.height || l.left >= c.right || l.right <= c.left) return;
    if (l.top < c.top + 40) {
      const top = Math.round(l.bottom + 8);
      card.style.top = `${top}px`;
      card.style.maxHeight = `calc(100dvh - ${top + 24}px)`;
    }
    else if (l.top < c.bottom + 8) card.style.maxHeight = `${Math.max(160, Math.round(l.top - c.top - 8))}px`;
  }
  const legend = globalThis.document?.getElementById?.("legend");
  if (legend && typeof ResizeObserver === "function") new ResizeObserver(() => place()).observe(legend);
  app.on("lens", () => setTimeout(place, 0));
  globalThis.addEventListener?.("resize", place);

  // --- the place ------------------------------------------------------------------------------------------------
  /** Store the place (null removes it) on the stored baseline, and redraw the lines for it. */
  function setHome(home) {
    visit = { ...visit, home };
    write({ ...(M.readVisit(storage(), product).visit ?? visit), home });
    if (app.mode === MODE) app.setMode(null);
    else refresh();
  }

  app.registerMode(MODE, {
    async enter() {
      miss = false;
      choices = null;
      query = "";
      clearMark(); // the last line's place is not where the visitor will tap
      if (card) render();
      await loadDetail(); // the municipalities of each hex, and the residents that order the search
      if (card && app.mode === MODE && query) onInput({ target: card.querySelector("[data-search]") });
    },
    exit() {
      choices = null;
      if (card) refresh();
    },
  });
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE) return false;
    const homes = M.homesAt(raw, detail, ev.city?.cell ?? ev.cell, ev.city);
    if (homes.length === 1) setHome(homes[0]);
    else {
      miss = !homes.length;
      choices = homes.length ? homes : null;
      render();
    }
    return true;
  });

  // --- the ways in and out --------------------------------------------------------------------------------------
  app.on("escape", () => {
    if (!card || sheet) return false; // with the card aside, Esc is the lens sheet's
    close();
    return true;
  });
  // Sending an expedition puts its own card where this one floats.
  globalThis.document?.addEventListener?.("click", (e) => {
    if (card && e.target?.closest?.("#btn-expedicion, .xp-dock-btn")) close();
  }, true);
  app.help?.addAction?.({ label: t("vuelta.help"), onClick: () => (card ? (comeBack(), refresh()) : open()) });
}
