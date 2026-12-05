// The «Diario» / "Logbook" tab of the game dock (DECISIONS E393-E396): «Tu España» on top (goals.js, E730), with the
// days of this week whose hex can still be played as a reto; then the days with something logged, newest first,
// one sentence per line in the game's voice (one figure at most, the exact figures in a closed fold), the lines with no
// date at the bottom, and «Descargar imagen» for the week (diaryCard.js). A place in a line flies the map to it; an
// expedition's button opens its card (#expedicion=n), and only while card n is still the card that was dealt. The model
// is diary.js; ext/game/index.js imports this module the first time the tab opens. Expedition lines read
// expediciones.json (and wonders.json, novedades.json for their words) through the expeditions' own loader
// (ext/expedicion/model.js loadDeck), only when the diary has one.
import { country } from "../../app/country.js";
import { downloadBlob } from "../../app/share.js";
import { safeStorage } from "../../app/storage.js";
import { dropMark, FLY_SCALE, flyToMark } from "../../app/flyToCells.js";
import { esc, int, pct } from "../../format.js";
import { t } from "../../i18n.js";
import { cardFor, cardPrint, cardText, contextOf, loadDeck, placeCells, placeOf as cardPlace, readCounter } from "../expedicion/model.js";
import { openHash } from "../novedades/model.js";
import { dateText, days, hexPlace, province, weekRows } from "./diary.js";
import { diaryCard } from "./diaryCard.js";
import { CLUES } from "./puzzle.js";
import { guessesOf } from "./levels.js";
import { TOP_LEVEL, missedDays, yourSpain } from "./goals.js";
import * as G from "./progress.js";
import { CONDITIONS, MAX_TRIES, askList } from "./requests.js";

const COND = new Map(CONDITIONS.map((c) => [c.id, c]));
/** Expedition lines shown in a day before the rest fold away (a convention of the game). */
export const XP_SHOWN = 3;
const PLACE = "\u0001"; // stands for {place} while a line is formatted, so the link lands on the placeholder itself
/** c.xp when expediciones.json could not be read this time: the lines say so, and the next paint tries again. */
export const XP_FAILED = Object.freeze({ failed: true });

// --- words (no DOM; tests/test_game_diary_js.py and tests/test_web_copy.py read them) -----------------------------

/** Expedition `item`'s card: card n of the deck (what #expedicion=n opens), only while it is still the card that was
 *  dealt, by kind, id, novedad line and print (expedicion/model.js cardPrint). Null when a rebuilt deck moved it, dropped
 *  it or gave its id another finding, so the line and its button never show two different cards. */
export function findCard(deck, item) {
  if (!deck?.order?.length) return null;
  const e = cardFor(deck, item.n);
  const same = e.card && e.kind === item.kind && e.card.id === item.id && (e.card.line ?? null) === item.line
    && cardPrint(e.card) === item.fp;
  return same ? e : null;
}

const line = (text) => ({ text, place: null, at: -1, xp: null });
/** Line `key` with `place` in its {place}: `at` is where the name starts, for the link. */
function placed(key, params, place) {
  const s = t(key, { ...params, place: PLACE }), at = s.indexOf(PLACE);
  return { text: s.replace(PLACE, place.name), place, at, xp: null };
}

/**
 * One diary line: {text, place: {name, cells|states} or null, at (where the place's name starts in text, or -1), xp: n
 * or null}. c: {w, placeOf(cell), isLand(cell), view (albumView, or null), xp: {deck, ctx} once expediciones.json is
 * read (null: none; undefined: still loading), spoils(cells) (app.game.spoils)}. Null for an item whose words cannot be
 * found.
 */
export function itemText(item, c) {
  switch (item.k) {
    case "hex": {
      const place = hexPlace(c, item.cell, item.fips, item.muni), tries = t(`game.diary.try.${item.tries}`);
      if (!place) return line(item.won ? t("game.diary.hex.wonPlain", { try: tries }) : t("game.diary.hex.lostPlain"));
      return placed(item.won ? "game.diary.hex.won" : "game.diary.hex.lost", { try: tries }, place);
    }
    case "album":
    case "new": {
      const place = province(c.w.raw, item.fips);
      return place && placed(item.k === "album" ? "game.diary.hex.album" : "game.diary.album.new", {}, place);
    }
    case "community": {
      const cm = c.view?.communities.find((x) => x.code === item.code);
      return cm && line(t("game.diary.community", { community: cm.name }));
    }
    case "mode":
      return line(t("game.diary.mode", { mode: t(`game.mode.${item.id}`) }));
    case "streak":
      return line(t(`game.diary.streak.${item.n}`));
    case "req": {
      const role = t(`adv.${item.asker}.role`);
      if (!item.won) return line(t("game.diary.req.lost", { role }));
      const conds = askList(item.conds.map((id) => COND.get(id))), place = hexPlace(c, item.cell, item.fips, item.muni);
      return place ? placed("game.diary.req.won", { role, conds }, place) : line(t("game.diary.req.wonPlain", { role, conds }));
    }
    case "pt": {
      // The first city names the game; a game handed to an advisor says who played the rest (DECISIONS A343).
      const place = hexPlace(c, item.cells[0], item.fips[0], item.munis[0]);
      if (!place) return line(t("game.diary.pt.plain"));
      if (item.gov) return placed("game.diary.pt.gov", { role: t(`adv.${item.gov}.role`) }, place);
      return placed(`game.diary.pt.${item.cells.length}`, {}, place);
    }
    case "xp": {
      // The button that opens card n shows only once the deck says card n is still the one that was dealt.
      const n = { n: item.n };
      if (c.xp === undefined) return line(t("game.diary.xp.loading", n));
      if (c.xp === XP_FAILED) return line(t("game.diary.xp.loadError", n));
      const entry = c.xp && findCard(c.xp.deck, item);
      const finding = entry && cardText(c.xp.ctx, entry, c.xp.deck.floor).finding;
      if (!finding) return line(t("game.diary.xp.gone", n));
      const linked = (text) => ({ ...line(text), xp: item.n, cronista: !!item.cronista });
      if (c.spoils?.(placeCells(cardPlace(c.xp.ctx, entry), c.w.raw.owner))) return linked(t("game.diary.xp.hidden"));
      return linked(finding);
    }
    default:
      return null;
  }
}

/** A day's exact figures, for its closed fold: the hex game's, the request's and «Tres ciudades»'s, as their panels
 *  gave them. */
export function exactLines(items) {
  return items.flatMap((x) => {
    if (x.k === "hex") {
      const level = x.level ?? 1;
      const line = t("game.diary.exact.hex", { tries: x.tries, max: guessesOf(level), km: t("game.km", { n: int(x.best) }),
        points: t("game.points", { n: x.points }), clues: x.clues, cluesMax: CLUES.length, mode: t(`game.mode.${x.mode}`) });
      return [level > 1 ? `${line} · ${t("game.diary.exact.level", { n: level })}` : line];
    }
    if (x.k === "pt") {
      return [t("game.diary.exact.pt", { n: x.cells.length, gov: x.gov ? t(`adv.${x.gov}.role`) : "—",
        won: t(x.won ? "game.diary.yes" : "game.diary.no") })];
    }
    return x.k === "req" ? [t("game.diary.exact.req", { tries: x.tries, max: MAX_TRIES })] : [];
  });
}

/** The undated lines (E394): games and requests the diary cannot date, counted; the expeditions as the number they
 *  reached, never as a count; and the note under them, singular when they come to one game, request or expedition. */
export function undatedLines(u) {
  const lines = [
    ...(u.games > 0 ? [t("game.diary.before.games", { n: u.games })] : []),
    ...(u.requests > 0 ? [t("game.diary.before.requests", { n: u.requests })] : []),
    ...(u.upTo > 0 ? [t("game.diary.before.expeditions", { n: u.upTo })] : []),
  ];
  return { lines, note: lines.length ? t("game.diary.before.note", { n: u.games + u.requests + u.upTo }) : null };
}

/** What the diary holds, one line per kind that has any (album days count as hex games: they are dated). */
export function totalLines(dated) {
  return ["hex", "req", "pt", "xp"].filter((k) => dated[k] > 0).map((k) => t(`game.diary.totals.${k}`, { n: dated[k] }));
}

/** The week card's rows with their words: weekRows() plus {date, text}; today's and yesterday's texts never name a
 *  place, an older hex's says whether it was found there. */
export function cardRows(list, today, c) {
  return weekRows(list, today).map((r) => {
    const fresh = r.fresh && province(c.w.raw, r.fips);
    const place = fresh ? null : r.cell != null ? hexPlace(c, r.cell, r.fips, r.muni) : r.fips ? province(c.w.raw, r.fips) : null;
    const text = r.today ? t("game.diary.card.today") : r.yesterday ? t("game.diary.card.yesterday")
      : fresh ? t("game.diary.card.new", { place: fresh.name })
      : place && r.hex ? t(r.hex.won ? "game.diary.card.hexWon" : "game.diary.card.hexLost", { place: place.name }) : "";
    return { ...r, date: dateText(r.day, today, { weekday: "short", day: "numeric", month: "short" }), text };
  });
}

/** A row of «Tu España» (goals.js yourSpain) as {label, value}: the album's counts as «12/50», the Camino's stages
 *  («5 de 33 etapas») and the week as phrases, the share explored as the fog's panel shows it, the rest as days. */
export function yoursRow(r) {
  const label = t(`game.yours.${r.id}`, { level: TOP_LEVEL });
  const value = r.id === "explored" ? pct(r.n, r.d)
    : r.id === "camino" || r.id === "week" ? t(`game.yours.${r.id}.value`, { n: r.n, total: r.total })
    : r.total != null ? `${int(r.n)}/${int(r.total)}` : t("game.yours.days", { n: r.n });
  return { label, value };
}

// «Tu España»: its rows, and the days of this week whose hex can still be played as a reto (index.js takes the click,
// data-reto, on the dock).
function yoursHtml(d, c) {
  const rows = yourSpain({ view: c.view, list: d.days, entries: c.entries, stats: c.stats, camino: c.camino ?? null,
    explored: c.explored ?? null, today: c.today }).map(yoursRow);
  const missed = missedDays(d.days, c.today).map((day) => `<button type="button" class="btn" data-reto="${day}">${esc(dateText(day, c.today,
    { weekday: "short", day: "numeric", month: "short" }))}</button>`);
  return `<section class="gm-yours" aria-labelledby="gm-yours-title"><h4 id="gm-yours-title">${esc(t("game.yours.title"))}</h4>
    <dl>${rows.map((r) => `<div><dt>${esc(r.label)}</dt><dd>${esc(r.value)}</dd></div>`).join("")}</dl>
    ${missed.length ? `<p class="gm-left">${esc(t("game.yours.retos"))} ${missed.join(" ")}</p><p class="muted">${esc(t("game.reto.rules"))}</p>` : ""}</section>`;
}

// --- the tab ------------------------------------------------------------------------------------------------------

let mark = null; // the place a line flew to
let painted = 0; // the latest paint: a deck that loads after another paint started does not repaint an old one
let xpData; // {deck, ctx} once read, null when there is none; undefined until then (and after a failed read)
let xpLoad = null;

/** Read the deck once for the diary: resolves to {deck, ctx}, null when the page has none, or XP_FAILED when it could
 *  not be read (xpData stays undefined then, so the next paint tries again). */
export function loadExpeditions(app) {
  if (!country().data?.includes("expediciones")) return Promise.resolve((xpData = null));
  return (xpLoad ||= loadDeck(app).then((deck) => (xpData = deck ? { deck, ctx: contextOf(app) } : null), (err) => {
    console.warn(err);
    xpLoad = null;
    return XP_FAILED;
  }));
}

/** The tab is left or the game closed: the place a line flew to loses its outline. */
export function leaveDiary(app) {
  mark = dropMark(app, mark);
}

/**
 * Draw the tab into `el`. o: {w, view (albumView or null), storageOk, entries (diary.js read()), stats, requestStats,
 * today, placeOf, isLand, onImage(button, draw, fileName), onCard() (an expedition's card is about to open), camino
 * (camino.js normalize()d, or null), explored (the fog's shownShare, or null)}. A repaint (a line logged while the tab is open) keeps the
 * folds that were open and where the dock was scrolled.
 */
export function renderDiary(el, app, o) {
  const my = ++painted;
  const d = days({ entries: o.entries, view: o.view, stats: o.stats, requestStats: o.requestStats,
    expeditions: readCounter(safeStorage(), `${country().product}.expedicion`) });
  const c = { ...o, xp: xpData, spoils: app.game?.spoils };
  const paint = () => {
    const open = new Set([...(el.querySelectorAll?.("details[open][data-fold]") ?? [])].map((x) => x.dataset.fold));
    const scroller = el.parentElement, top = scroller?.scrollTop ?? 0;
    el.innerHTML = diaryHtml(d, c, open);
    if (scroller) scroller.scrollTop = top;
    wire(el, app, d, c);
  };
  paint();
  if (xpData === undefined && o.entries.some((e) => e.k === "xp")) {
    loadExpeditions(app).then((x) => {
      if (my !== painted) return;
      c.xp = x;
      paint();
    });
  }
}

function diaryHtml(d, c, open) {
  const head = `<h3 class="gm-diary-title">${esc(t("game.diary.title"))}</h3>`;
  if (!c.storageOk) return `<section class="gm-diary">${head}<p class="muted">${esc(t("game.diary.noStorage"))}</p></section>`;
  const fold = (id, summary, html) => `<details class="gm-diary-fold" data-fold="${id}"${open.has(id) ? " open" : ""}>
    <summary>${esc(summary)}</summary>${html}</details>`;
  const paras = (lines) => lines.map((l) => `<p>${esc(l)}</p>`).join("");
  // Also on an empty diary: a new browser is where a file is opened.
  const progress = fold("progress", t("game.progress.title"), `${paras([t("game.progress.about")])}
    <div class="gm-buttons"><button type="button" class="btn gm-progress-save">${esc(t("game.progress.save"))}</button>
      <button type="button" class="btn gm-progress-open">${esc(t("game.progress.open"))}</button></div>
    <input type="file" class="gm-progress-file" accept=".json,application/json" hidden>
    <p class="muted">${esc(t("game.progress.replace"))}</p>`);
  const undated = undatedLines(d.undated);
  if (!d.days.length && !undated.lines.length) return `<section class="gm-diary">${head}<p class="muted">${esc(t("game.diary.empty"))}</p>${progress}</section>`;
  c.marks = [];
  const lineHtml = (x) => {
    if (!x) return "";
    let body = esc(x.text);
    if (x.place && x.at >= 0) {
      c.marks.push(x.place);
      const end = x.at + x.place.name.length;
      body = `${esc(x.text.slice(0, x.at))}<button type="button" class="gm-diary-place" data-mark="${c.marks.length - 1}">${esc(x.place.name)}</button>${esc(x.text.slice(end))}`;
    }
    // the chronicler's card has no number of the visitor's (E400), so its button names the chronicler instead
    const label = (k) => t(x.cronista ? `game.diary.xp.${k}.cronista` : `game.diary.xp.${k}`, { n: x.xp });
    const xp = x.xp ? `<button type="button" class="gm-diary-xp" data-xp="${x.xp}" aria-label="${esc(label("open"))}">${esc(label("label"))}</button> ` : "";
    return `<li>${xp}${body}</li>`;
  };
  const dayHtml = ({ day, items }) => {
    const xp = items.filter((x) => x.k === "xp"), rest = items.filter((x) => x.k !== "xp");
    const shown = [...rest, ...xp.slice(0, XP_SHOWN)], more = xp.slice(XP_SHOWN), exact = exactLines(items);
    const lines = (list) => list.map((x) => lineHtml(itemText(x, c))).join("");
    return `<li class="gm-diary-day">
    <h4>${esc(t("game.diary.dayHead", { date: dateText(day, c.today), number: t("game.day", { n: day }) }))}</h4>
    <ul class="gm-diary-lines">${lines(shown)}</ul>
    ${more.length ? fold(`xp-${day}`, t("game.diary.xp.more", { n: more.length }), `<ul class="gm-diary-lines">${lines(more)}</ul>`) : ""}
    ${exact.length ? fold(`exact-${day}`, t("game.diary.exact"), paras(exact)) : ""}</li>`;
  };
  const about = [...(d.first ? [t("game.diary.since", { date: dateText(d.first, c.today) }), ...totalLines(d.dated)] : []),
    t("game.diary.local")];
  return `<section class="gm-diary">${head}
    ${d.days.length ? yoursHtml(d, c) : ""}
    ${d.days.length ? `<p class="gm-diary-count muted">${esc(t("game.diary.count", { n: d.days.length }))}</p>` : ""}
    ${fold("about", t("game.diary.about"), paras(about))}
    ${progress}
    ${d.days.length ? `<div class="gm-buttons"><button type="button" class="btn gm-diary-image">${esc(t("game.image"))}</button></div>` : ""}
    <ol class="gm-diary-days">${d.days.map(dayHtml).join("")}</ol>
    ${undated.lines.length ? `<section class="gm-diary-undated"><h4>${esc(t("game.diary.before.title"))}</h4>
      ${paras(undated.lines)}<p class="muted">${esc(undated.note)}</p></section>` : ""}
  </section>`;
}

function wire(el, app, d, c) {
  el.querySelectorAll("[data-mark]").forEach((b) => (b.onclick = () => {
    const m = c.marks[Number(b.dataset.mark)];
    mark = flyToMark(app, { cells: new Set(m.cells ?? []), states: new Set(m.states ?? []) }, FLY_SCALE);
  }));
  el.querySelectorAll("[data-xp]").forEach((b) => (b.onclick = () => {
    c.onCard?.();
    location.hash = openHash(location.hash, { expedicion: b.dataset.xp });
  }));
  wireProgress(el, app, c.today);
  const image = el.querySelector(".gm-diary-image");
  if (image) image.onclick = () => c.onImage(image, () => diaryCard(cardRows(d.days, c.today, c)),
    t("game.diary.imageName", { product: country().product, n: c.today }));
}

// «Llevar mi progreso»: the file holds every entry the site keeps in this browser (progress.js); opening one writes
// its entries over this browser's, once the player confirms, and reloads the page so every module reads them.
function wireProgress(el, app, today) {
  const product = country().product, storage = safeStorage();
  const save = el.querySelector(".gm-progress-save"), file = el.querySelector(".gm-progress-file");
  if (save) save.onclick = () => {
    const doc = storage && G.collect(storage, product);
    const ok = !!doc && !!Object.keys(doc.items).length && downloadBlob(new Blob([JSON.stringify(doc)], { type: "application/json" }),
      t("game.progress.fileName", { product, n: today }));
    if (!ok) app.ui.toast(t("game.progress.nothing"));
  };
  const open = el.querySelector(".gm-progress-open");
  if (open && file) open.onclick = () => file.click();
  if (file) file.onchange = async () => {
    const f = file.files?.[0];
    file.value = "";
    const items = f && G.parse(await f.text().catch(() => null), product);
    if (!items) return app.ui.toast(t("game.progress.bad"));
    if (!globalThis.confirm?.(t("game.progress.confirm", { n: Object.keys(items).length }))) return;
    if (G.restore(storage, product, items) < Object.keys(items).length) return app.ui.toast(t("game.progress.failed"));
    location.reload();
  };
}
