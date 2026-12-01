// The play control every panel with a play shares (the timeline, the reservoirs, COVID-19, the jobs, the elections and
// the warnings; DECISIONS A90, E265): a toggle with the panel's own step name and a ×1 ×2 ×4 speed group. A step is
// still the panel's own (a week, a year, an election); the speed divides the panel's wait between steps, and a step
// never starts before the one before it has had two frames to be painted, so ×4 never queues repaints.
// Not an extension (it is not in ext/index.js): the extensions that play import it, as week.js and month.js. Only
// playControl, bindPlayControl and syncPlayControl touch the DOM, so tests/test_playback_js.py runs the rest in node.
//
//   SPEEDS, parseSpeed(v)                       the speeds, a stored value as one of them (null otherwise)
//   speed(), setSpeed(n)                        one speed per viewer for every panel, kept in localStorage under
//                                               `<product>.playSpeed` (×1 without it); setSpeed re-arms a play's wait
//   player({ms, step, sync, settle, stopOnInput}) → {start({next, last, ready}), stop(), on}   the stepper (below)
//   playControl({cls, title})                   the toggle and the speed group, as HTML ([data-playback] wraps both)
//   bindPlayControl(host, {toggle})             wire them in `host`
//   syncPlayControl(host, on, label)            the toggle's state and text ("▶ Año a año", "❚❚ Pausa") and the speed
import { country } from "../app/country.js";
import { esc } from "../format.js";
import { t } from "../i18n.js";

export const SPEEDS = [1, 2, 4];
const INPUTS = ["pointerdown", "keydown", "wheel"];
const storeKey = () => `${country().product}.playSpeed`;

/** A stored or typed value as a speed (1, 2 or 4), or null. */
export function parseSpeed(v) {
  const n = v == null || v === "" ? NaN : Number(v);
  return SPEEDS.includes(n) ? n : null;
}

let current = null; // read from storage the first time it is asked for: the country is only known after main.js starts
const live = new Set(); // the players playing now, re-armed when the speed changes

/** The viewer's speed. */
export function speed() {
  if (current == null) {
    try {
      current = parseSpeed(globalThis.localStorage?.getItem(storeKey())) ?? 1;
    } catch {
      current = 1; // storage blocked: ×1, and a choice lasts until the page closes
    }
  }
  return current;
}

/** Set the speed (a value that is not a speed is ignored), keep it, and re-arm the wait of any play. */
export function setSpeed(n) {
  const s = parseSpeed(n);
  if (s == null) return;
  current = s;
  try {
    globalThis.localStorage?.setItem(storeKey(), String(s));
  } catch { /* private mode: fine */ }
  for (const p of live) p.rearm();
}

/** A panel's stepper. start({next, last, ready}) waits for `ready` (a promise; `false` stops), then steps: next() is
 *  what to show, or null at the end; step(i) shows it (a promise is awaited; `false` stops); unless last(i) says that
 *  was the last, it waits ms / speed() (`ms` a number or a function) from then, and the next step also waits until two
 *  animation frames have passed since this one (the step is on screen), so a short wait never queues repaints. The end of the series and a hidden tab stop it and call settle(); a pointer, key or wheel input outside
 *  [data-playback] (with stopOnInput) or stop() only stop it. sync(on) follows the state; stop() says whether it
 *  was playing. */
export function player({ ms, step, sync = () => {}, settle = () => {}, stopOnInput = true }) {
  const delay = () => (typeof ms === "function" ? ms() : ms) / speed();
  let run = null;
  const onInput = (e) => {
    if (!e.target?.closest?.("[data-playback]")) stop();
  };
  const onVisibility = () => {
    if (globalThis.document?.hidden && run) end();
  };
  function listen(on) {
    const how = on ? "addEventListener" : "removeEventListener";
    if (stopOnInput) for (const ev of INPUTS) globalThis[how](ev, onInput, { capture: true });
    globalThis.document?.[how]?.("visibilitychange", onVisibility);
  }
  function end() {
    stop();
    settle();
  }
  function stop() {
    if (!run) return false;
    clearTimeout(run.timer);
    cancelAnimationFrame(run.raf);
    live.delete(run);
    run = null;
    listen(false);
    sync(false);
    return true;
  }
  function start({ next, last = () => false, ready = Promise.resolve(true) }) {
    stop();
    const me = { timer: 0, raf: 0, armedAt: null, shown: null };
    const arm = (wait) => {
      me.timer = setTimeout(tick, wait);
    };
    // A new speed while waiting: the wait left at the new speed, counted from when the wait began.
    me.rearm = () => {
      if (me.armedAt == null) return;
      clearTimeout(me.timer);
      arm(Math.max(0, delay() - (performance.now() - me.armedAt)));
    };
    async function tick() {
      me.armedAt = null;
      if (run !== me) return;
      if (me.shown) await me.shown; // the frames are a floor: at ×1 they have passed long before the wait ends
      if (run !== me) return;
      const i = next();
      if (i == null) return end();
      const r = await step(i);
      if (run !== me) return;
      if (r === false) return stop();
      if (last(i)) return end();
      me.shown = new Promise((done) => (me.raf = requestAnimationFrame(() => (me.raf = requestAnimationFrame(done)))));
      me.armedAt = performance.now();
      arm(delay());
    }
    run = me;
    live.add(me);
    listen(true);
    sync(true);
    Promise.resolve(ready).then((ok) => {
      if (run !== me) return;
      if (ok === false) return stop();
      tick();
    });
  }
  return {
    start,
    stop,
    get on() {
      return !!run;
    },
  };
}

/** The toggle (`cls`, and the panel's `title` when it has one; [data-play]) and the speed group with a visible "Velocidad"
 *  (so it does not read as the panel's own step selector), as HTML. */
export function playControl({ cls, title = "" }) {
  const s = speed();
  const speeds = SPEEDS.map((n) => `<button type="button" class="${cls}" data-speed="${n}" aria-pressed="${n === s}" aria-label="${esc(t("play.speed", { n }))}">×${n}</button>`).join("");
  return `<span class="pb" data-playback><button type="button" class="${cls} pb-toggle" data-play aria-pressed="false"${title ? ` title="${esc(title)}"` : ""}></button><span class="pb-label" aria-hidden="true">${esc(t("play.speedGroup"))}</span><span class="pb-speed" role="group" aria-label="${esc(t("play.speedGroup"))}" title="${esc(t("play.speedTitle"))}">${speeds}</span></span>`;
}

const syncSpeed = (host) =>
  host.querySelectorAll("[data-speed]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.speed === speed())));

/** Wire playControl in `host`: the toggle calls toggle(), a speed button sets the speed (and never stops a play). */
export function bindPlayControl(host, { toggle }) {
  host.querySelector("[data-play]").onclick = toggle;
  host.querySelector(".pb-speed").onclick = (e) => {
    const b = e.target.closest("[data-speed]");
    if (!b) return;
    setSpeed(+b.dataset.speed);
    syncSpeed(host);
  };
}

/** The toggle's state and text (the panel's `label`, or "Pausa" while it plays) and the pressed speed. */
export function syncPlayControl(host, on, label) {
  const b = host?.querySelector("[data-play]");
  if (!b) return;
  b.setAttribute("aria-pressed", String(on));
  b.innerHTML = `<span aria-hidden="true">${on ? "❚❚" : "▶"}</span> ${esc(on ? t("play.pause") : label)}`;
  syncSpeed(host);
}
