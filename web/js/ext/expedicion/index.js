// Expeditions, «Expedición» / "Expedition", on a map whose data has expediciones.json (Spain): one finding from the
// data per click (pipeline/build/spain_expediciones.py, DECISIONS E309-E363, A106, A107).
//
//   button «Expedición {n}» (n: the next one): labelled in the top bar, and on phones in the lens dock, before the lens
//     picker
//   one click (a second one while the first is still loading is ignored): the counter goes up, card n is dealt, its
//     lens goes on without taking a quick-lens slot (or the lens the previous card put on comes off; the visitor's own
//     stays, novedades' lensStep), the map flies to its place, rings it and pins it above the city banners, and once
//     the camera stops the "reveal" event lets «España por descubrir» clear the fog there
//   the card: a floating panel (top right on desktop, beside an open city panel; above the lens dock on phones, where
//     the lens legend folds away while it is open) with the finding (one sentence, one rounded figure), a closed
//     «Ficha» with the exact figures, Spain's, the notes and the source (E369), and «Otra expedición» in a footer that
//     never scrolls; Esc or × closes it
//   URL hash: #expedicion=12 opens card 12 without touching the visitor's counter; Share carries it
// A card near today's hex of the daily game, while that game is on (app.game.spoils), is skipped by the button and
// shows only a note from a link. expediciones.json loads on the first click or link (or, with the fog off and cards
// in the chronicler's log, at once: the button's number skips them). The counter is kept in
// localStorage, `<product>.expedicion` = {n}; without storage it lasts the page. The rules without DOM live in
// model.js; nothing here touches the cached map (A18, A26): a highlight, and the repaint any lens pick causes.
// With «España por descubrir» on (app.explore), the chronicler (cronista.js, DECISIONS E397-E400) picks each card from
// the fog instead: the button reads «Expedición» with no number, the kicker says so, and a line under the finding says
// why when that adds something; the hash carries the card's first place in the fixed order, so its link shows the same
// card to anyone (and the chronicler's kicker again here, on back, forward or a reload). With the fog off again, the
// fixed order skips the cards the chronicler dealt in its current laps while it is in the lap it was in then, and a
// card in the province of the one on screen.
import { country } from "../../app/country.js";
import { retryable } from "../../app/data.js";
import { safeStorage } from "../../app/storage.js";
import { creditsBelowTopBar, FEW_SCALE, FLY_SCALE, flyToMark, phoneCover } from "../../app/flyToCells.js";
import { dayNumber } from "../../day.js";
import { esc } from "../../format.js";
import { t } from "../../i18n.js";
import { lensSourceLine } from "../../ui/lenses.js";
import { lensStep, openHash } from "../novedades/model.js";
import * as C from "./cronista.js";
import * as M from "./model.js";

const FILE = "expediciones";
const HASH_KEY = "expedicion";
const LAND_MS = 1600; // a flight whose landing never reports (a background tab does not animate) reveals after this
const PHONE = "(max-width: 700px)";
const FEW_PIN = 12; // hexes a mark may have and still get a pin (a municipality or a comarca, not a province)
const PIN_FILL = "#f2c45a", PIN_EDGE = "#1a1206";
const ICON = `<svg class="icon" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 21V3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><path d="M6 4h12l-3.5 4L18 12H6" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>`;

const phone = () => globalThis.matchMedia?.(PHONE).matches ?? false;

function injectCss() {
  if (!globalThis.document?.head || document.getElementById("expedicion-css")) return;
  const l = document.createElement("link");
  l.id = "expedicion-css";
  l.rel = "stylesheet";
  l.href = new URL("../../../css/expedicion.css", import.meta.url).href;
  document.head.appendChild(l);
}

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  injectCss();
  const key = `${country().product}.expedicion`;
  const raw = app.w.raw;
  let deck = null;
  let sent = M.readCounter(safeStorage(), key); // also counts on a page whose storage refuses
  let shown = null; // the number of the card on screen
  let card = null, mark = null, putOn = null, offCamera = null, landTimer = 0, token = 0;
  let sending = false; // a click's load is under way: another click waits for nothing and is dropped
  let fogTold = false; // the fog line shows on the first card of the page only
  const logKey = `${country().product}.cronista`;
  let log = C.readLog(safeStorage(), logKey); // the chronicler's: its count, the cards it dealt and every lens seen
  let lastProv = -1; // the province of the last card on screen, which the next one avoids
  let lensTold = false; // the chronicler's lens sentence shows once a page, on the first line whose lens is new
  let lastWhy = null; // the reason the chronicler's last line gave: the next line leaves it out when it is the same
  const provsByKey = new Map(); // a card's provinces, which do not change while the page is open

  const count = () => Math.max(sent, M.readCounter(safeStorage(), key)); // another tab may have sent some
  const ctx = () => M.contextOf(app);
  const spoils = (entry) => !!app.game?.spoils?.(M.placeCells(M.placeOf(ctx(), entry), raw.owner));
  const provsOf = (entry) => {
    const key = C.cardKey(entry.kind, entry.card);
    if (!provsByKey.has(key)) provsByKey.set(key, M.placeProvinces(M.placeOf(ctx(), entry), raw.owner));
    return provsByKey.get(key);
  };
  // The fixed order's next expedition: past the cards the chronicler dealt in its current laps (C.dealtBefore), past a
  // card in the province of the one on screen (E312's rule, which the chronicler's cards and links can break) and, on a
  // click (`spoiling`), past those that would give today's game away.
  const nextFixed = (spoiling) => {
    if (!deck) return count() + 1;
    const dealt = C.dealtBefore(deck, log);
    return M.nextTurn(deck, count() + 1, (e) => dealt(C.cardKey(e.kind, e.card), e.n)
      || (lastProv >= 0 && raw.owner[e.card.cell] === lastProv) || (spoiling && spoils(e)));
  };
  // The fog per province while «España por descubrir» is on (ext/explore), or null: the chronicler deals then.
  const director = () => app.explore?.fog?.() ?? null;

  // --- the buttons ----------------------------------------------------------------------------------------------
  const top = app.ui.addTopButton({ id: "btn-expedicion", label: t("expedicion.button", { n: 1 }), onClick: () => send() });
  top?.classList.add("xp-btn");
  let dockBtn = null;
  const lensDock = globalThis.document?.getElementById?.("lens-dock");
  if (lensDock) {
    dockBtn = document.createElement("button");
    dockBtn.type = "button";
    dockBtn.className = "lens-btn xp-dock-btn";
    dockBtn.addEventListener("click", () => send());
    lensDock.insertBefore(dockBtn, document.getElementById("btn-lenses"));
  }
  function labels() {
    const n = nextFixed(false), chronicler = !!app.explore?.on?.();
    const label = t(chronicler ? "expedicion.button.cronista" : "expedicion.button", { n });
    const title = t(chronicler ? "expedicion.button.cronista.title" : "expedicion.button.title", { n });
    for (const b of [top, dockBtn]) {
      if (!b) continue;
      b.innerHTML = `${ICON}<span class="lbl">${esc(label)}</span>`;
      b.title = title;
      b.setAttribute("aria-label", title);
    }
  }
  labels();
  // The fixed order's number skips the chronicler's cards, so with the fog off and a log the deck loads at once; with
  // the fog on the button has no number and the deck waits for the first click.
  const numbered = () => log.dealt.length > 0 && !app.explore?.on?.();
  const loadLabels = () => void (numbered() && load().then(() => labels()));
  // the fog went on or off: a link's #layers=explore may come before or after
  app.on("explore", () => (labels(), loadLabels()));

  // Every lens that has been on this browser's map: a pick, a link, an expedition, Novedades.
  const seeLens = (lens) => {
    if (lens?.id && !log.lenses.includes(lens.id)) log = C.writeLog(safeStorage(), logKey, { ...log, lenses: [...log.lenses, lens.id] });
  };
  app.on("lens", seeLens);
  seeLens(app.state?.lens); // set by the URL before this extension was installed

  // A failed load is forgotten (retryable): a later click tries again.
  const load = retryable(() => M.loadDeck(app).then((d) => (deck = d), (err) => {
    console.info(`${FILE}.json not loaded (${err?.message || err})`);
    return null;
  }));
  loadLabels();

  // --- one expedition -------------------------------------------------------------------------------------------
  // The game's diary (A140): `from` is the fixed counter's next number, below n when cards were skipped. The
  // chronicler's card leaves that counter alone, so it goes as its own (`cronista`), with from = n.
  function logXp(n, from, cronista = false) {
    const { kind, card } = M.cardFor(deck, n);
    app.game?.log?.({ k: "xp", day: dayNumber(), n, from, kind, id: card.id, line: card.line ?? null, fp: M.cardPrint(card),
                      ...(cronista ? { cronista: true } : {}) });
  }

  async function send() {
    if (sending) return;
    sending = true;
    try {
      if (!deck) panel(`<p class="muted">${esc(t("expedicion.loading"))}</p>`);
      if (!(await load())) return void panel(`<p class="muted">${esc(t("expedicion.loadError"))}</p>`);
      log = C.mergeLog(log, C.readLog(safeStorage(), logKey)); // another tab may have dealt some
      const fog = director();
      if (fog) return void deal(fog);
      const from = count() + 1, n = nextFixed(true);
      sent = n;
      M.writeCounter(safeStorage(), key, n);
      logXp(n, from);
      show(n);
    } finally {
      sending = false;
    }
  }

  // The chronicler's card: picked from the fog at the moment of the click; its count and the card go in its log, and
  // the fixed counter stays where it was. When the fixed order would have dealt the same card, the fog changed nothing
  // and the card has no line.
  function deal(fog) {
    const fixed = M.cardFor(deck, nextFixed(true));
    const got = C.pick(deck, { fog, owner: raw.owner, provs: provsOf, lenses: log.lenses, dealt: log.dealt, sent: count(),
                               laps: log.laps, prev: lastProv >= 0 ? lastProv : log.p, k: log.k, spoils });
    log = C.writeLog(safeStorage(), logKey, C.afterDeal(log, got, raw.owner[got.card.cell] ?? -1, count()));
    logXp(got.n, got.n, true);
    show(got.n, { chronicler: true, why: C.cardKey(fixed.kind, fixed.card) === got.key ? null : got.why });
  }

  /** The chronicler's line under the finding: why it picked the card, with no figure (E400), or "" when that is what
   *  its last line said and no new lens is to be told. The finding already names the place. */
  function whyLine(why) {
    const reason = C.whyKey(why);
    const lens = why.newLens && !lensTold && (lensTold = true);
    const said = reason === lastWhy;
    if (reason) lastWhy = reason;
    return [reason && !said ? t(reason) : "", lens ? t("expedicion.cronista.lens") : ""].filter(Boolean).join(" ");
  }

  /** Card n on screen: its lens, its flight and its words; from a link (`link`), a card that would give today's game
   *  away shows only the note. A card of the chronicler (`chronicler`) has its kicker, and `why` its line. */
  function show(n, { link = false, chronicler = false, why = null } = {}) {
    const entry = M.cardFor(deck, n);
    shown = n;
    lastProv = raw.owner[entry.card.cell] ?? -1;
    labels(); // the next fixed card avoids this one's province
    if (link && spoils(entry)) {
      clearMark();
      panel(`<p class="xp-find">${esc(t("expedicion.spoiler"))}</p>`, n, chronicler);
      return app.hash.update();
    }
    app.emit("expedicion", entry); // before the words: a lens with a panel puts its default view back (ext/despensa)
    const c = ctx(), place = M.placeOf(c, entry), words = M.cardText(c, entry, deck.floor);
    const step = lensStep(place.lens && app.lensById.has(place.lens) ? place.lens : null, app.state.lens?.id ?? null, putOn);
    putOn = step.putOn;
    if (step.set !== undefined) app.setLens(step.set, { remember: false });
    panel(body(words, why), n, chronicler);
    clearMark();
    mark = flyToMark(app, { cells: place.cells, states: place.states }, place.few ? FEW_SCALE : FLY_SCALE, pads());
    pinMark();
    landing(entry.card.cell);
    app.hash.update();
  }

  // The fog clears once the flight lands: the "camera" event that says it stopped, or LAND_MS when it never does.
  function landing(cell) {
    const my = ++token;
    offCamera?.();
    clearTimeout(landTimer);
    const land = () => {
      if (my !== token) return;
      offCamera?.();
      offCamera = null;
      clearTimeout(landTimer);
      app.emit("reveal", { cell });
    };
    offCamera = app.on("camera", (cam) => { if (!cam.moving) land(); });
    landTimer = setTimeout(land, LAND_MS);
  }

  // The map's padding for the card: it floats over the right of the visible area on desktop and over its bottom on
  // phones.
  function pads() {
    const r = card?.getBoundingClientRect?.();
    if (phone()) {
      const p = phoneCover(app), a = app.visibleArea();
      return r?.height ? { ...p, padBottom: Math.max(p.padBottom, Math.round(a.y1 - r.top) + 12) } : p;
    }
    return { padTop: 24 + creditsBelowTopBar(app), padRight: 24 + Math.round(r?.width ?? 0) };
  }

  // The ring of a small place can sit under a city's banner (Vigo under its own, a town beside Barcelona), so a pin
  // drawn over the banners (an overlay above z 100) points at it while the mark is the map's.
  let unpin = null;
  function pinMark() {
    if (unpin || !app.registerOverlay) return;
    unpin = app.registerOverlay({ id: "xp-pin", z: 110, space: "screen", draw: drawPin });
  }
  function drawPin(g) {
    if (!mark || app.state.highlight !== mark || mark.states?.size || mark.cells.size > FEW_PIN) return;
    const b = app.highlightBounds(mark);
    if (!b) return;
    const [x0, y0] = app.cam.toScreen(b.x0, b.y0), [x1, y1] = app.cam.toScreen(b.x1, b.y1);
    const x = (x0 + x1) / 2, y = Math.min(y0, y1) - 2, r = 9;
    g.save();
    g.beginPath();
    g.moveTo(x, y);
    g.lineTo(x - r * 0.75, y - r * 1.4);
    g.arc(x, y - r * 2, r, Math.PI * 0.8, Math.PI * 0.2);
    g.closePath();
    g.fillStyle = PIN_FILL;
    g.strokeStyle = PIN_EDGE;
    g.lineWidth = 2;
    g.fill();
    g.stroke();
    g.restore();
  }

  function clearMark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
    app.requestDraw?.();
  }

  function close() {
    if (!card) return;
    token++;
    offCamera?.();
    offCamera = null;
    clearTimeout(landTimer);
    clearMark();
    card.remove();
    card = null;
    shown = null;
    document.body.classList.remove("xp-open");
    app.hash.update();
  }

  // --- the card -------------------------------------------------------------------------------------------------
  const sourceLine = lensSourceLine(app.data.lenses, app.data.sources);
  const fogOff = () => app.ui.mapToggles?.().some((x) => x.id === "explore" && !x.on);

  function body(w, why = null) {
    const p = (cls, text) => (text ? `<p class="${cls}">${esc(text)}</p>` : "");
    const src = w.source ? sourceLine(w.source) : "";
    const ficha = w.ficha.map((f) => p("xp-fine", f)).join("") + (src ? `<p class="xp-src">${src}</p>` : "");
    return `${p("xp-find", w.finding)}
      ${why ? p("xp-why", whyLine(why)) : ""}
      ${ficha ? `<details class="xp-ficha"><summary>${esc(t("expedicion.ficha"))}</summary>${ficha}</details>` : ""}
      ${fog() ? p("xp-fog", t("expedicion.fog", { explore: t("explore.title", { name: country().name }) })) : ""}
      ${w.novedad ? `<button type="button" class="btn xp-open" data-open="${esc(w.novedad)}">${esc(t("expedicion.open"))}</button>` : ""}`;
  }
  // The fog line, once a page: on the first card dealt while «España por descubrir» is off.
  const fog = () => fogOff() && !fogTold && (fogTold = true);

  /** Put `html` in the card (made on first use), under the kicker of expedition n when there is one (the chronicler's
   *  kicker, which has no number, for its own card: n is the card's place in the fixed order, not the visitor's count). */
  function panel(html, n = null, chronicler = false) {
    const kicker = n ? t(chronicler ? "expedicion.kicker.cronista" : "expedicion.kicker", { n }) : "";
    if (!card) {
      card = document.createElement("section");
      card.className = "panel float-card xp-card";
      card.setAttribute("role", "region");
      card.addEventListener("click", onClick);
      const area = phone() && document.getElementById("lens-area");
      area ? area.insertBefore(card, area.firstChild) : document.body.appendChild(card);
      document.body.classList.add("xp-open");
    }
    card.setAttribute("aria-label", kicker || t("expedicion.loading"));
    card.innerHTML = `<header class="xp-head"><span class="xp-kicker">${esc(kicker)}</span>
        <button type="button" class="icon-btn xp-close" data-close aria-label="${esc(t("expedicion.close"))}">✕</button></header>
      <div class="xp-body" aria-live="polite">${html}</div>
      ${n ? `<div class="xp-actions"><button type="button" class="btn xp-next" data-next>${esc(t("expedicion.next"))}</button></div>` : ""}`;
  }

  function onClick(e) {
    const el = e.target.closest?.("[data-close], [data-next], [data-open]");
    if (!el) return;
    if (el.hasAttribute("data-close")) close();
    else if (el.hasAttribute("data-open")) location.hash = openHash(location.hash, { novedades: el.getAttribute("data-open") });
    else send();
  }

  app.on("escape", () => {
    if (!card) return false;
    close();
    return true;
  });

  app.hash.register(HASH_KEY, {
    get: () => (shown ? String(shown) : null),
    set(v) {
      const n = M.parseHash(v);
      if (!n) return void close();
      if (n === shown) return;
      if (!deck) panel(`<p class="muted">${esc(t("expedicion.loading"))}</p>`);
      // back, forward or a reload to a card this browser's chronicler dealt: its kicker, without the line (its fog is gone)
      load().then((d) => (d ? show(n, { link: true, chronicler: C.dealtHere(deck, log, n) }) : panel(`<p class="muted">${esc(t("expedicion.loadError"))}</p>`)));
    },
  });
}
