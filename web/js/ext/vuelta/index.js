// «Desde tu última visita» / "Since your last visit", on a map whose data has vuelta.json (Spain; DECISIONS A138,
// A139, E389-E392): what moved in the reservoirs, AEMET's warnings and the Padrón since the data the visitor last saw.
//
//   the card: a floating panel (top right on desktop, beside an open city panel; above the lens dock on phones), like
//     the expedition's, with one sentence per series that moved (one rounded figure, model.js), a closed «Ficha» with
//     the exact figures, both dates and the source under each, the novedades not opened yet, the visitor's place and
//     «Seguir»; a click on a sentence flies to its basin, zone or municipality and puts on its lens
//   it opens by itself after the first frame on a visit with a stored record, no view in the link, «Por dónde
//     empezar» already closed and some series moved; the help dialog's action opens it at any time; Esc, ✕, «Seguir»
//     and sending an expedition close it, and closing writes the new baseline
//   mode "vuelta": «Elegir en el mapa» waits for the next map click, which picks the municipality under it
// The record is `<product>.vuelta` in localStorage (model.js); without storage there is neither card nor help action.
// vuelta.json loads only when the visitor has a record (or once, on a first visit, to write it); embalses.json,
// avisos.json and vuelta_padron.json only when their series moved. Nothing here touches the cached map (A18, A26): a
// highlight, and the repaint a lens pick causes.
import { country } from "../../app/country.js";
import { creditsBelowTopBar, FEW, FEW_SCALE, FLY_SCALE, flyToMark, phoneCover } from "../../app/flyToCells.js";
import { esc } from "../../format.js";
import { lang, t } from "../../i18n.js";
import { lensStep, openHash, readSeen } from "../novedades/model.js";
import { linkHasState, seen as welcomeSeen } from "../welcome/model.js";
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
  let doc = null, loading = null;
  let visit = null; // the record the card compares with, read when it opens
  let card = null, mark = null, putOn = null, miss = false;
  let live = false; // the card is meant to be on screen (a refresh that lands after a close draws nothing)
  let shown = { lines: [], unopened: 0 };

  const load = () => (loading ||= app.loadData(FILE).then((d) => (doc = d?.vintages ? d : null), (err) => {
    console.info(`${FILE}.json not loaded (${err?.message || err})`);
    loading = null;
    return null;
  }));
  const optional = (name, want) => (want && has(name) ? app.loadData(name).catch(() => null) : Promise.resolve(null));
  const write = (v) => M.writeVisit(storage(), product, v);

  // --- when it opens --------------------------------------------------------------------------------------------
  async function start() {
    if (linkHasState(startHash)) return; // a link with a view neither opens the card nor rewrites the record
    const { visit: stored } = M.readVisit(storage(), product);
    if (stored && country().welcome && !welcomeSeen(storage(), product)) return; // welcome first; keep the baseline
    if (!(await load())) return;
    if (!stored) return void write(M.nextVisit(null, doc, M.localDay())); // a first visit: the baseline, no card
    if (M.shouldOpen({ hash: startHash, storage: storage(), product, doc, welcome: !!country().welcome })) open();
    else write(M.nextVisit(stored, doc, M.localDay())); // nothing moved
  }
  app.on("extensions", () => setTimeout(start, 0)); // after the first frame and after «Por dónde empezar»

  /** Open the card on the stored baseline (a first visit's own, written now). */
  async function open() {
    if (!(await load())) return void panel(`<p class="muted">${esc(t("vuelta.loadError"))}</p>`);
    visit = M.readVisit(storage(), product).visit;
    if (!visit) write((visit = M.nextVisit(null, doc, M.localDay())));
    document.querySelector?.(".xp-card [data-close]")?.click?.(); // one floating card at a time
    live = true;
    await refresh();
  }

  /** Load what the moved series need, then draw the lines for the stored baseline. */
  async function refresh() {
    const m = M.moved(doc.vintages, visit.seen), home = M.homeOf(raw, visit.home);
    const [embalses, avisos, padron, nov] = await Promise.all([optional("embalses", m.embalses), optional("avisos", m.avisos),
      optional(PADRON_FILE, m.padron && home), optional("novedades", true)]);
    if (!live) return;
    shown = M.lines({ doc, seen: visit.seen, home, embalses, avisos, padron, raw, lang: lang(), locale,
                      novedades: nov?.items ?? null, novSeen: readSeen(storage(), `${product}.novedades`) });
    render();
  }

  function close() {
    if (!card) return;
    live = false;
    if (app.mode === MODE) app.setMode(null);
    write(M.nextVisit(visit, doc, M.localDay()));
    clearMark();
    card.remove();
    card = null;
    document.body.classList.remove("vt-open");
  }

  // --- the card -------------------------------------------------------------------------------------------------
  const sourceTitle = (id) => (app.data.sources || []).find((s) => s.id === id)?.title ?? null;

  function lineHtml(l, k) {
    const src = sourceTitle(l.source);
    const fine = [...l.ficha, ...(src ? [t("vuelta.source", { title: src })] : [])].map((f) => `<p class="vt-fine">${esc(f)}</p>`).join("");
    return `<li class="vt-line"><button type="button" class="vt-go" data-go="${k}" title="${esc(t("vuelta.show"))}">${esc(l.text)}</button>
      <details class="vt-ficha"><summary>${esc(t("vuelta.ficha"))}</summary>${fine}</details></li>`;
  }

  function homeHtml() {
    const btn = (attr, key) => `<button type="button" class="btn vt-small" ${attr}>${esc(t(key))}</button>`;
    if (app.mode === MODE) {
      return `<p class="vt-home-text">${esc(t(miss ? "vuelta.home.miss" : "vuelta.home.pick"))}</p>${btn("data-cancel", "vuelta.home.cancel")}`;
    }
    const home = M.homeOf(raw, visit.home);
    if (!home) return `<p class="vt-home-text">${esc(t("vuelta.home.none"))}</p>${btn("data-pick", "vuelta.home.choose")}`;
    return `<p class="vt-home-text">${esc(t("vuelta.home", { name: home.name, province: home.province }))}</p>
      ${btn("data-pick", "vuelta.home.change")}${btn("data-unset", "vuelta.home.remove")}`;
  }

  function render() {
    const date = M.dayText(visit.at, locale);
    const body = shown.lines.length
      ? `<p class="vt-intro">${esc(t("vuelta.intro", { date }))}</p><ul class="vt-lines">${shown.lines.map(lineHtml).join("")}</ul>
         ${shown.unopened ? `<p class="vt-nov">${esc(M.novedadesText(shown.unopened, lang()))}
           <button type="button" class="btn vt-small" data-nov>${esc(t("vuelta.novedades.open"))}</button></p>` : ""}`
      : `<p class="vt-intro">${esc(t("vuelta.nothing", { date }))}</p>`;
    panel(`${body}<div class="vt-home">${homeHtml()}</div>`, true);
  }

  /** Put `html` in the card (made on first use), with «Seguir» under it when `done`. */
  function panel(html, done = false) {
    if (!card) {
      card = document.createElement("section");
      card.className = "panel vt-card";
      card.setAttribute("role", "region");
      card.setAttribute("aria-label", t("vuelta.title"));
      card.addEventListener("click", onClick);
      const area = phone() && document.getElementById("lens-area");
      area ? area.insertBefore(card, area.firstChild) : document.body.appendChild(card);
      document.body.classList.add("vt-open");
    }
    card.innerHTML = `<header class="vt-head"><span class="vt-kicker">${esc(t("vuelta.title"))}</span>
        <button type="button" class="icon-btn vt-close" data-close aria-label="${esc(t("vuelta.close"))}">✕</button></header>
      <div class="vt-body" aria-live="polite">${html}</div>
      ${done ? `<div class="vt-actions"><button type="button" class="btn vt-done" data-close>${esc(t("vuelta.continue"))}</button></div>` : ""}`;
  }

  function onClick(e) {
    const el = e.target.closest?.("[data-close], [data-go], [data-nov], [data-pick], [data-unset], [data-cancel]");
    if (!el) return;
    if (el.hasAttribute("data-close")) return close();
    if (el.hasAttribute("data-nov")) return void (location.hash = openHash(location.hash, { novedades: "1" }));
    if (el.hasAttribute("data-pick")) return void app.setMode(MODE);
    if (el.hasAttribute("data-cancel")) return void app.setMode(null);
    if (el.hasAttribute("data-unset")) return setHome(null);
    const line = shown.lines[+el.getAttribute("data-go")];
    if (line) go(line);
  }

  /** A sentence's click: its lens (a lens with its own panel through the link, as Novedades opens it), then the flight. */
  function go(line) {
    const { cells = [], states = [], open: params, lens } = line.go;
    if (params) {
      putOn = null;
      location.hash = openHash(location.hash, params);
    } else {
      const step = lensStep(lens && app.lensById.has(lens) ? lens : null, app.state.lens?.id ?? null, putOn);
      putOn = step.putOn;
      if (step.set !== undefined) app.setLens(step.set, { remember: false });
    }
    clearMark();
    if (!cells.length && !states.length) return;
    const few = !states.length && cells.length <= FEW;
    mark = flyToMark(app, { cells: new Set(cells), states: new Set(states) }, few ? FEW_SCALE : FLY_SCALE, pads());
  }

  function pads() {
    const r = card?.getBoundingClientRect?.();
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

  // --- the place ------------------------------------------------------------------------------------------------
  /** Store the place (null removes it) with the same baseline, and redraw the lines for it. */
  function setHome(home) {
    visit = { ...visit, home };
    write(visit);
    if (app.mode === MODE) app.setMode(null);
    else refresh();
  }

  app.registerMode(MODE, {
    enter() {
      miss = false;
      clearMark(); // the last line's place is not where the visitor will tap
      if (card) render();
    },
    exit() {
      if (card) refresh();
    },
  });
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE) return false;
    const home = M.homeAt(raw, ev.cell);
    if (home) setHome(home);
    else {
      miss = true;
      render();
    }
    return true;
  });

  // --- the ways in and out --------------------------------------------------------------------------------------
  app.on("escape", () => {
    if (!card) return false;
    close();
    return true;
  });
  // Sending an expedition puts its own card where this one floats.
  globalThis.document?.addEventListener?.("click", (e) => {
    if (card && e.target?.closest?.("#btn-expedicion, .xp-dock-btn")) close();
  }, true);
  app.help?.addAction?.({ label: t("vuelta.help"), onClick: () => (card ? refresh() : open()) });
}
