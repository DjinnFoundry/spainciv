// The week control that the reservoirs (embalses/) and COVID-19 (covid/) panels share, in the role month.js plays for the
// fiestas and the climate: a weekly series is an ascending list of ISO days (`dates`), and a week is an index into it.
// Not an extension (it is not in ext/index.js): the extensions that show a week import it. Only weekControls,
// bindWeekControls and syncWeekControls touch the DOM, so tests/test_week_js.py runs the rest in node.
//
//   isoDay(v), parseWeek(v, dates, within)   a URL value as a week
//   sameWeekIn(dates, i, year)               the week of another year nearest the same day
//   weekKey(key, i, dates)                   the week a key on the slider moves to (arrows, PageUp/PageDown, Home/End)
//   weekPainter(paint)                       the map repaint while the slider drags: one per frame, at most every
//                                            PAINT_GAP_MS, and a last one on `change`
//   weekPlayer({ms, sync})                   a play button's stepper: any input stops it, and it never starts alone
//   weekControls(labels, dates), bindWeekControls(host, …), syncWeekControls(host, …)   the slider, ◀ ▶, the year
//                                            select and the play button
//   weekHash(app).page({get, set})           the URL key `semana`, one per app, shared by the panels that show a week:
//                                            the first page with a week writes it, and every page reads a link's value
//                                            (each decides from the link's lens whether it is its own)
import { esc } from "../format.js";

export const PAINT_GAP_MS = 120; // while the slider drags, the map repaints at most this often
export const HASH_KEY = "semana";

const ISO = /^\d{4}-\d{2}-\d{2}$/;
const DAY_MS = 86400e3;
const day = (iso) => Date.parse(iso + "T00:00:00Z");

/** Is v a real calendar day written YYYY-MM-DD ("1995-11-07"; not "1995-02-30")? */
export function isoDay(v) {
  const s = String(v ?? "");
  return ISO.test(s) && !Number.isNaN(Date.parse(s + "T00:00:00Z")) && new Date(s + "T00:00:00Z").toISOString().slice(0, 10) === s;
}

/** The week of a URL value ("1995-11-07"): that day's week, or the latest one before a date between two; null for
 *  anything that is not a date or falls before the first week, and, with `within` (days a week lasts), for a date
 *  that many days or more past the last week's first day. */
export function parseWeek(v, dates, within = null) {
  const s = String(v ?? "");
  if (!isoDay(s)) return null;
  let lo = 0, hi = dates.length - 1;
  if (!dates.length || s < dates[0]) return null;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (dates[mid] <= s) lo = mid;
    else hi = mid - 1;
  }
  if (within != null && day(s) - day(dates[lo]) >= within * DAY_MS) return null;
  return lo;
}

/** The week of `year` nearest the same day of the year as week i (the earlier one on a tie), or null when `year` has
 *  no week within half a week of it (before the first, after the last). */
export function sameWeekIn(dates, i, year) {
  const d = new Date(day(dates[i]));
  const m = d.getUTCMonth(), dd = d.getUTCDate();
  const target = Date.UTC(year, m, m === 1 && dd === 29 ? 28 : dd);
  const k = parseWeek(new Date(target).toISOString().slice(0, 10), dates);
  let best = null, gap = Infinity;
  for (const j of [k, k == null ? 0 : k + 1]) {
    if (j == null || j < 0 || j >= dates.length) continue;
    const g = Math.abs(day(dates[j]) - target);
    if (g < gap) { gap = g; best = j; }
  }
  return gap <= 3.5 * DAY_MS ? best : null;
}

/** The same week a year after week i, or null past the last week. */
export const sameWeekNextYear = (dates, i) => sameWeekIn(dates, i, new Date(day(dates[i])).getUTCFullYear() + 1);

const yearOf = (dates, i) => +dates[i].slice(0, 4);

/** The week a key pressed on the slider at week i moves to, or null for a key it does not handle: an arrow one week
 *  (right and up forward), PageUp/PageDown the same week a year on or back (the last or first week past the ends),
 *  Home and End the first and last weeks. */
export function weekKey(key, i, dates) {
  const last = dates.length - 1;
  const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[key];
  let j;
  if (step) j = i + step;
  else if (key === "PageUp" || key === "PageDown") {
    const up = key === "PageUp";
    j = sameWeekIn(dates, i, yearOf(dates, i) + (up ? 1 : -1)) ?? (up ? last : 0);
  } else if (key === "Home") j = 0;
  else if (key === "End") j = last;
  else return null;
  return Math.max(0, Math.min(last, j));
}

/** The week a year picked in the year select goes to: the same week that year, or the first or last week. */
export const weekOfYear = (dates, i, year) =>
  sameWeekIn(dates, i, year) ?? (year <= yearOf(dates, 0) ? 0 : dates.length - 1);

/** paint() at once (`now`, or schedule(true)) or, while the slider drags (schedule()), at most every `gap` ms and once
 *  a frame. */
export function weekPainter(paint, gap = PAINT_GAP_MS) {
  let timer = 0, raf = 0, last = 0;
  const now = () => {
    last = performance.now();
    paint();
  };
  const cancel = () => {
    clearTimeout(timer);
    cancelAnimationFrame(raf);
  };
  return {
    now,
    cancel,
    schedule(final = false) {
      cancel();
      if (final) return now();
      const wait = Math.max(0, gap - (performance.now() - last));
      timer = setTimeout(() => (raf = requestAnimationFrame(now)), wait);
    },
  };
}

const INPUTS = ["pointerdown", "keydown", "wheel"];

/** A play button's stepper. start({next, last, ready}) steps: next() is the week to show, or null to stop; step(i)
 *  shows it; after it the stepper waits `ms`, unless last() says that was the last step. `ready` (a promise) delays the
 *  first step. Any pointer, key or wheel input outside a [data-play] element stops it; sync(on) follows the state. */
export function weekPlayer({ ms, step, sync = () => {} }) {
  let play = null;
  const onInput = (e) => {
    if (e.target?.closest?.("[data-play]")) return;
    stop();
  };
  function stop() {
    if (!play) return;
    clearTimeout(play.timer);
    play = null;
    for (const ev of INPUTS) removeEventListener(ev, onInput, { capture: true });
    sync(false);
  }
  function start({ next, last = () => false, ready = Promise.resolve() }) {
    stop();
    const me = { timer: 0 };
    const tick = () => {
      if (play !== me) return;
      const i = next();
      if (i == null) return stop();
      step(i);
      if (last(i)) return stop();
      me.timer = setTimeout(tick, ms);
    };
    play = me;
    for (const ev of INPUTS) addEventListener(ev, onInput, { capture: true });
    ready.then(tick);
    sync(true);
  }
  return {
    start,
    stop,
    get on() {
      return !!play;
    },
  };
}

/** The slider, the ◀ ▶ steps, the year select and the play button, as HTML. labels: {slider, prev, next, year,
 *  playTitle}; `extra` goes at the end of the steps row. */
export function weekControls(labels, dates, extra = "") {
  const first = yearOf(dates, 0), last = yearOf(dates, dates.length - 1);
  const years = Array.from({ length: last - first + 1 }, (_, k) => first + k)
    .map((y) => `<option value="${y}">${y}</option>`).join("");
  return `<input type="range" class="wk-slider" min="0" max="${dates.length - 1}" step="1" aria-label="${esc(labels.slider)}">
        <div class="wk-steps">
          <button type="button" class="icon-btn" data-step="-1" aria-label="${esc(labels.prev)}" title="${esc(labels.prev)}">◀</button>
          <button type="button" class="icon-btn" data-step="1" aria-label="${esc(labels.next)}" title="${esc(labels.next)}">▶</button>
          <label class="wk-year"><span class="sr-only">${esc(labels.year)}</span><select data-year aria-label="${esc(labels.year)}">${years}</select></label>
          <button type="button" class="wk-btn" data-play aria-pressed="false" title="${esc(labels.playTitle)}"></button>${extra}
        </div>`;
}

/** Wire weekControls in `host`: week() is the week shown, setWeek(i, {final}) shows another (final false while the
 *  slider drags), toggle() starts or stops the play. */
export function bindWeekControls(host, { dates, week, setWeek, toggle }) {
  const last = dates.length - 1;
  const slider = host.querySelector(".wk-slider");
  slider.oninput = () => setWeek(+slider.value, { final: false });
  slider.onchange = () => setWeek(+slider.value);
  slider.onkeydown = (e) => {
    const i = weekKey(e.key, week(), dates);
    if (i == null) return;
    e.preventDefault();
    setWeek(i);
  };
  host.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => setWeek(Math.max(0, Math.min(last, week() + +b.dataset.step)))));
  host.querySelector("[data-year]").onchange = (e) => setWeek(weekOfYear(dates, week(), +e.target.value));
  host.querySelector("[data-play]").onclick = toggle;
}

/** Show week i in the controls: the slider's value and spoken text, the year select. */
export function syncWeekControls(host, i, dates, text) {
  const slider = host.querySelector(".wk-slider");
  slider.value = String(i);
  slider.setAttribute("aria-valuetext", text);
  host.querySelector("[data-year]").value = dates[i].slice(0, 4);
}

/** The play button's state and text ("▶ Año a año", "■ Parar"). */
export function syncPlayButton(host, on, { play, stop }) {
  const b = host?.querySelector("[data-play]");
  if (!b) return;
  b.setAttribute("aria-pressed", String(on));
  b.textContent = on ? `■ ${stop}` : `▶ ${play}`;
}

const hashes = new WeakMap();

/** The app's `semana` key (see the header). A page added after the key was read from the URL gets the value too. */
export function weekHash(app) {
  if (hashes.has(app)) return hashes.get(app);
  const pages = [];
  app.hash.register(HASH_KEY, {
    get() {
      for (const p of pages) {
        const v = p.get();
        if (v != null) return v;
      }
      return null;
    },
    set: (v) => pages.forEach((p) => p.set(v)),
  });
  const wh = {
    page(p) {
      pages.push(p);
      const v = pages.length > 1 ? app.hash.value(HASH_KEY) : null; // the first page gets it from register()
      if (v != null) queueMicrotask(() => p.set(v));
    },
  };
  hashes.set(app, wh);
  return wh;
}
