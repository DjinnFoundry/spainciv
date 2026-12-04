// The «Diario» / "Logbook" tab of the game dock (DECISIONS E393-E396): the days with something logged, newest first,
// one sentence per line in the game's voice (one figure at most, the exact figures in a closed fold), the lines with no
// date at the bottom, and «Descargar imagen» for the week (diaryCard.js). A place in a line flies the map to it; an
// expedition's button opens its card (#expedicion=n), and only while card n is still the card that was dealt. The model
// is diary.js; ext/game/index.js imports this module the first time the tab opens. Expedition lines read
// expediciones.json (and wonders.json, novedades.json for their words) through the expeditions' own loader
// (ext/expedicion/model.js loadDeck), only when the diary has one.
import { country } from "../../app/country.js";
import { safeStorage } from "../../app/storage.js";
import { FLY_SCALE, flyToMark } from "../../app/flyToCells.js";
import { dateOfDay } from "../../day.js";
import { esc, int } from "../../format.js";
import { t } from "../../i18n.js";
import { cardFor, cardPrint, cardText, contextOf, loadDeck, placeCells, placeOf as cardPlace, readCounter } from "../expedicion/model.js";
import { openHash } from "../novedades/model.js";
import { days, weekRows } from "./diary.js";
import { diaryCard } from "./diaryCard.js";
import { CLUES } from "./puzzle.js";
import { guessesOf } from "./levels.js";
import { CONDITIONS, MAX_TRIES, askList } from "./requests.js";

const COND = new Map(CONDITIONS.map((c) => [c.id, c]));
/** Expedition lines shown in a day before the rest fold away (a convention of the game). */
export const XP_SHOWN = 3;
const PLACE = "\u0001"; // stands for {place} while a line is formatted, so the link lands on the placeholder itself
/** c.xp when expediciones.json could not be read this time: the lines say so, and the next paint tries again. */
export const XP_FAILED = Object.freeze({ failed: true });

// --- words (no DOM; tests/test_game_diary_js.py and tests/test_web_copy.py read them) -----------------------------

/** A day's date as a heading writes it: «jueves, 3 de diciembre», with the year when it is not `today`'s. */
export function dateText(day, today = day, opts = { weekday: "long", day: "numeric", month: "long" }) {
  const d = dateOfDay(day), year = d.getFullYear() !== dateOfDay(today).getFullYear();
  return new Intl.DateTimeFormat(country().locale, { ...opts, ...(year ? { year: "numeric" } : {}) }).format(d);
}

/** A province of world.json by its INE code: {name, states: [index]} or null. */
function province(c, fips) {
  const idx = c.w.raw.states.findIndex((s) => s.fips === fips);
  return idx < 0 ? null : { name: c.w.raw.states[idx].name, states: [idx] };
}

/** A logged hex as a place: «Pájara (Las Palmas)» while the cell still lies in municipality `muni`, else province
 *  `fips` alone (a rebuilt grid moved the cell), else null. Never a place the entry did not keep. */
function hexPlace(c, cell, fips, muni) {
  const at = c.isLand(cell) ? c.w.raw.counties[c.w.raw.county[cell]]?.geoid : undefined;
  if (muni != null && at === muni) return { name: c.placeOf(cell), cells: [cell] };
  return fips == null ? null : province(c, fips);
}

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
      const place = province(c, item.fips);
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

/** A day's exact figures, for its closed fold: the hex game's and the request's, as their panels gave them. */
export function exactLines(items) {
  return items.flatMap((x) => {
    if (x.k === "hex") {
      const level = x.level ?? 1;
      const line = t("game.diary.exact.hex", { tries: x.tries, max: guessesOf(level), km: t("game.km", { n: int(x.best) }),
        points: t("game.points", { n: x.points }), clues: x.clues, cluesMax: CLUES.length, mode: t(`game.mode.${x.mode}`) });
      return [level > 1 ? `${line} · ${t("game.diary.exact.level", { n: level })}` : line];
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
  return ["hex", "req", "xp"].filter((k) => dated[k] > 0).map((k) => t(`game.diary.totals.${k}`, { n: dated[k] }));
}

/** The week card's rows with their words: weekRows() plus {date, text}; today's and yesterday's texts never name a
 *  place, an older hex's says whether it was found there. */
export function cardRows(list, today, c) {
  return weekRows(list, today).map((r) => {
    const fresh = r.fresh && province(c, r.fips);
    const place = fresh ? null : r.cell != null ? hexPlace(c, r.cell, r.fips, r.muni) : r.fips ? province(c, r.fips) : null;
    const text = r.today ? t("game.diary.card.today") : r.yesterday ? t("game.diary.card.yesterday")
      : fresh ? t("game.diary.card.new", { place: fresh.name })
      : place && r.hex ? t(r.hex.won ? "game.diary.card.hexWon" : "game.diary.card.hexLost", { place: place.name }) : "";
    return { ...r, date: dateText(r.day, today, { weekday: "short", day: "numeric", month: "short" }), text };
  });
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
  if (mark && app.state.highlight === mark) app.setHighlight(null);
  mark = null;
}

/**
 * Draw the tab into `el`. o: {w, view (albumView or null), storageOk, entries (diary.js read()), stats, requestStats,
 * today, placeOf, isLand, onImage(button, draw, fileName), onCard() (an expedition's card is about to open)}. A repaint (a line logged while the tab is open) keeps the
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
  const undated = undatedLines(d.undated);
  if (!d.days.length && !undated.lines.length) return `<section class="gm-diary">${head}<p class="muted">${esc(t("game.diary.empty"))}</p></section>`;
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
  const fold = (id, summary, html) => `<details class="gm-diary-fold" data-fold="${id}"${open.has(id) ? " open" : ""}>
    <summary>${esc(summary)}</summary>${html}</details>`;
  const paras = (lines) => lines.map((l) => `<p>${esc(l)}</p>`).join("");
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
    ${d.days.length ? `<p class="gm-diary-count muted">${esc(t("game.diary.count", { n: d.days.length }))}</p>` : ""}
    ${fold("about", t("game.diary.about"), paras(about))}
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
  const image = el.querySelector(".gm-diary-image");
  if (image) image.onclick = () => c.onImage(image, () => diaryCard(cardRows(d.days, c.today, c)),
    t("game.diary.imageName", { product: country().product, n: c.today }));
}
