// The «Diario» / "Logbook" tab of the game dock (DECISIONS E393-E396): the days with something logged, newest first,
// one sentence per line in the game's voice (one figure at most, the exact figures in a closed fold), the lines with no
// date at the bottom, and «Descargar imagen» for the week (diaryCard.js). A place in a line flies the map to it; an
// expedition's number opens its card (#expedicion=n). The model is diary.js; ext/game/index.js imports this module the
// first time the tab opens. Expedition lines read expediciones.json (and wonders.json, novedades.json for their words)
// through the app's memoised loader, only when the diary has one.
import { country } from "../../app/country.js";
import { FLY_SCALE, flyToMark } from "../../app/flyToCells.js";
import { dateOfDay } from "../../day.js";
import { esc, int } from "../../format.js";
import { t } from "../../i18n.js";
import { cardText, placeCells, placeOf as cardPlace, readCounter } from "../expedicion/model.js";
import { openHash } from "../novedades/model.js";
import { days, weekRows } from "./diary.js";
import { diaryCard } from "./diaryCard.js";
import { CLUES, MAX_GUESSES } from "./puzzle.js";
import { CONDITIONS, MAX_TRIES, askList } from "./requests.js";

const COND = new Map(CONDITIONS.map((c) => [c.id, c]));

const storage = () => {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
};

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

/** A logged hex as a place: «Pájara (Las Palmas)» when the hex still lies in province `fips` (or no province was kept),
 *  else the province alone (a rebuilt grid), else null. */
function hexPlace(c, cell, fips = null) {
  const owner = c.isLand(cell) ? c.w.raw.states[c.w.raw.owner[cell]]?.fips : undefined;
  if (owner !== undefined && (fips == null || owner === fips)) return { name: c.placeOf(cell), cells: [cell] };
  return fips == null ? null : province(c, fips);
}

/** Expedition `item`'s card in the deck by its id (and novedad line), never by its number: a rebuilt deck reorders. */
export function findCard(deck, item) {
  const card = deck?.piles?.[item.kind]?.find((x) => x.id === item.id && (item.kind !== "novedad" || (x.line ?? null) === item.line));
  return card ? { n: item.n, kind: item.kind, card } : null;
}

/**
 * One diary line: {text, place: {name, cells|states} or null, xp: n or null}. c: {w, placeOf(cell), isLand(cell), view
 * (albumView, or null), xp: {deck, ctx} once expediciones.json is read (null: none; undefined: still loading),
 * spoils(cells) (app.game.spoils)}. Null for an item whose words cannot be found.
 */
export function itemText(item, c) {
  const line = (text, place = null) => ({ text, place, xp: null });
  switch (item.k) {
    case "hex": {
      const place = hexPlace(c, item.cell, item.fips), tries = t(`game.diary.try.${item.tries}`);
      if (!place) return line(item.won ? t("game.diary.hex.wonPlain", { try: tries }) : t("game.diary.hex.lostPlain"));
      return line(t(item.won ? "game.diary.hex.won" : "game.diary.hex.lost", { place: place.name, try: tries }), place);
    }
    case "album":
    case "new": {
      const place = province(c, item.fips);
      return place && line(t(item.k === "album" ? "game.diary.hex.album" : "game.diary.album.new", { place: place.name }), place);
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
      const conds = askList(item.conds.map((id) => COND.get(id))), place = hexPlace(c, item.cell);
      return place ? line(t("game.diary.req.won", { role, conds, place: place.name }), place)
        : line(t("game.diary.req.wonPlain", { role, conds }));
    }
    case "xp": {
      const out = (text) => ({ text, place: null, xp: item.n });
      if (c.xp === undefined) return out(t("game.diary.xp.loading"));
      const entry = c.xp && findCard(c.xp.deck, item);
      if (!entry) return out(t("game.diary.xp.gone"));
      if (c.spoils?.(placeCells(cardPlace(c.xp.ctx, entry), c.w.raw.owner))) return out(t("game.diary.xp.hidden"));
      return out(cardText(c.xp.ctx, entry, c.xp.deck.floor).finding || t("game.diary.xp.gone"));
    }
    default:
      return null;
  }
}

/** A day's exact figures, for its closed fold: the hex game's and the request's, as their panels gave them. */
export function exactLines(items) {
  return items.flatMap((x) => {
    if (x.k === "hex") {
      return [t("game.diary.exact.hex", { tries: x.tries, max: MAX_GUESSES, km: t("game.km", { n: int(x.best) }),
        points: t("game.points", { n: x.points }), clues: x.clues, cluesMax: CLUES.length, mode: t(`game.mode.${x.mode}`) })];
    }
    return x.k === "req" ? [t("game.diary.exact.req", { tries: x.tries, max: MAX_TRIES })] : [];
  });
}

/** The undated lines: games, requests and expeditions the diary cannot date (E394). */
export function undatedLines(u) {
  return [["games", u.games], ["requests", u.requests], ["expeditions", u.expeditions]]
    .filter(([, n]) => n > 0).map(([k, n]) => t(`game.diary.before.${k}`, { n }));
}

/** The week card's rows with their words: weekRows() plus {date, text}; today's text never names a place. */
export function cardRows(list, today, c) {
  return weekRows(list, today).map((r) => {
    const fresh = r.fresh && province(c, r.fips);
    const place = r.today ? null : fresh ? null : r.cell != null ? hexPlace(c, r.cell, r.fips) : r.fips ? province(c, r.fips) : null;
    const text = r.today ? t("game.diary.card.today") : fresh ? t("game.diary.card.new", { place: fresh.name }) : place?.name ?? "";
    return { ...r, date: dateText(r.day, today, { weekday: "short", day: "numeric", month: "short" }), text };
  });
}

// --- the tab ------------------------------------------------------------------------------------------------------

let mark = null; // the place a line flew to
let painted = 0; // the latest paint: a deck that loads after another paint started does not repaint an old one
let xpData; // {deck, ctx} once read, null when there is none; undefined until then
let xpLoad = null;

function loadExpeditions(app) {
  const has = (n) => country().data?.includes(n);
  if (!has("expediciones")) return Promise.resolve((xpData = null));
  return (xpLoad ||= Promise.all([app.loadData("expediciones"), has("wonders") ? app.loadData("wonders") : null,
    has("novedades") ? app.loadData("novedades") : null]).then(([deck, wonders, novedades]) => (xpData = deck?.order?.length
    ? { deck, ctx: { lensById: app.lensById, raw: app.w.raw, wonders, novedades: novedades?.items ?? [], locale: country().locale } }
    : null), (err) => {
    console.warn(err);
    xpLoad = null; // the next opening tries again
    return (xpData = null);
  }));
}

/** The tab is left or the game closed: the place a line flew to loses its outline. */
export function leaveDiary(app) {
  if (mark && app.state.highlight === mark) app.setHighlight(null);
  mark = null;
}

/**
 * Draw the tab into `el`. o: {w, view (albumView or null), storageOk, entries (diary.js read()), stats, requestStats,
 * today, placeOf, isLand, onImage(button, draw, fileName)}.
 */
export function renderDiary(el, app, o) {
  const my = ++painted;
  const d = days({ entries: o.entries, view: o.view, stats: o.stats, requestStats: o.requestStats,
    expeditions: readCounter(storage(), `${country().product}.expedicion`) });
  const c = { ...o, xp: xpData, spoils: app.game?.spoils };
  const paint = () => {
    el.innerHTML = diaryHtml(d, c);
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

function diaryHtml(d, c) {
  const head = `<h3 class="gm-diary-title">${esc(t("game.diary.title"))}</h3>`;
  if (!c.storageOk) return `<section class="gm-diary">${head}<p class="muted">${esc(t("game.diary.noStorage"))}</p></section>`;
  const undated = undatedLines(d.undated);
  if (!d.days.length && !undated.length) return `<section class="gm-diary">${head}<p class="muted">${esc(t("game.diary.empty"))}</p></section>`;
  c.marks = [];
  const lineHtml = (x) => {
    if (!x) return "";
    let body = esc(x.text);
    const at = x.place ? x.text.indexOf(x.place.name) : -1;
    if (at >= 0) {
      c.marks.push(x.place);
      body = `${esc(x.text.slice(0, at))}<button type="button" class="gm-diary-place" data-mark="${c.marks.length - 1}">${esc(x.place.name)}</button>${esc(x.text.slice(at + x.place.name.length))}`;
    }
    const xp = x.xp ? `<button type="button" class="gm-diary-xp" data-xp="${x.xp}" aria-label="${esc(t("game.diary.xp.open", { n: x.xp }))}">${esc(t("game.diary.xp.label", { n: x.xp }))}</button> ` : "";
    return `<li>${xp}${body}</li>`;
  };
  const fold = (lines) => (lines.length ? `<details class="gm-diary-fold"><summary>${esc(t("game.diary.exact"))}</summary>
    ${lines.map((l) => `<p>${esc(l)}</p>`).join("")}</details>` : "");
  const dayHtml = ({ day, items }) => `<li class="gm-diary-day">
    <h4>${esc(t("game.diary.dayHead", { date: dateText(day, c.today), number: t("game.day", { n: day }) }))}</h4>
    <ul class="gm-diary-lines">${items.map((x) => lineHtml(itemText(x, c))).join("")}</ul>${fold(exactLines(items))}</li>`;
  const totals = d.first ? [t("game.diary.since", { date: dateText(d.first, c.today) }),
    t("game.diary.totals", { hex: d.logged.hex, req: d.logged.req, xp: d.logged.xp }), t("game.diary.local")] : [t("game.diary.local")];
  return `<section class="gm-diary">${head}
    ${d.days.length ? `<p class="gm-diary-count muted">${esc(t("game.diary.count", { n: d.days.length }))}</p>` : ""}
    ${fold(totals)}
    ${d.days.length ? `<div class="gm-buttons"><button type="button" class="btn gm-diary-image">${esc(t("game.image"))}</button></div>` : ""}
    <ol class="gm-diary-days">${d.days.map(dayHtml).join("")}</ol>
    ${undated.length ? `<section class="gm-diary-undated"><h4>${esc(t("game.diary.before.title"))}</h4>
      ${undated.map((l) => `<p>${esc(l)}</p>`).join("")}<p class="muted">${esc(t("game.diary.before.note"))}</p></section>` : ""}
  </section>`;
}

function wire(el, app, d, c) {
  el.querySelectorAll("[data-mark]").forEach((b) => (b.onclick = () => {
    const m = c.marks[Number(b.dataset.mark)];
    mark = flyToMark(app, { cells: new Set(m.cells ?? []), states: new Set(m.states ?? []) }, FLY_SCALE);
  }));
  el.querySelectorAll("[data-xp]").forEach((b) => (b.onclick = () => {
    location.hash = openHash(location.hash, { expedicion: b.dataset.xp });
  }));
  const image = el.querySelector(".gm-diary-image");
  if (image) image.onclick = () => c.onImage(image, () => diaryCard(cardRows(d.days, c.today, c)),
    t("game.diary.imageName", { product: country().product, n: c.today }));
}
