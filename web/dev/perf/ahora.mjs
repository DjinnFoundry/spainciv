// The measures of «España ahora» (DECISIONS A242, A304), in a background tab of the browser on port 9222 (cdp.mjs).
//
//   node web/dev/perf/ahora.mjs <url of the map> [--cpu 4] [--phone] [--runs 5] [--ticks 12] [--at sunset|midday|<ISO>]
//
// The page's clock is set to the moment `--at` and steps one minute per tick, so every tick recomputes a real new
// minute. The two moments are on a fixed day, the winter solstice of 2026, so runs compare across the year: sunset is
// 16:45 UTC, when the line crosses the peninsula (sun/solar.js sunTimesUTC: sunset at 16:25 UTC in Barcelona, 17:01
// in A Coruña) and hexes cross the horizon every minute; midday is 12:00 UTC, no line. Each run is a new tab: the page
// loads with the toggle on, and the run prints the build slices («ahora-build», [step, ms] with the step model.js
// nightSteps names), the raster, the first paint and the canvas's paint inside it («ahora-canvas»), the ticks
// («ahora-night», the whole minute with the card), the overlay's draw (100 draws onto a canvas the size of the map)
// and the JS of the map's frames during a drag of the map, with the night on and off (main.js perf.frame), after an
// untimed first drag and in alternating order. The last
// line has the medians over the runs and the load average. Both moments by default.
import { args, emulate, loadAverage, openTab, sleep, stats } from "./cdp.mjs";

const o = args(process.argv.slice(2), { phone: false, cpu: "4", runs: "5", ticks: "12", at: "", wait: "60000" });
const base = o._[0];
if (!base) throw new Error("usage: node ahora.mjs <url> [--cpu 4] [--phone] [--runs 5] [--ticks 12] [--at sunset|midday|ISO]");
const DAY = "2026-12-21";
const MOMENTS = { sunset: `${DAY}T16:45:00Z`, midday: `${DAY}T12:00:00Z` };
const moments = o.at ? [MOMENTS[o.at] ?? o.at] : Object.values(MOMENTS);

// The page's Date starts at the moment and moves with real time; __clock.step(ms) jumps ahead.
const clock = (iso) => `(() => {
  const Real = Date, start = Real.parse(${JSON.stringify(iso)}), t0 = Real.now();
  let ahead = 0;
  const now = () => start + (Real.now() - t0) + ahead;
  window.__clock = { step: (ms) => (ahead += ms) };
  window.Date = class extends Real {
    constructor(...a) { super(...(a.length ? a : [now()])); }
    static now() { return now(); }
  };
})();`;

const MEASURES = `(() => {
  const m = (n) => performance.getEntriesByName(n).map((e) => +e.duration.toFixed(1));
  const build = performance.getEntriesByName("ahora-build").map((e) => [e.detail, +e.duration.toFixed(1)]);
  return { build, raster: m("ahora-raster"), paint: m("ahora-paint"), canvas: m("ahora-canvas")[0] };
})()`;

const TICKS = (n) => `(async () => {
  const out = [];
  for (let k = 0; k < ${n}; k++) {
    performance.clearMeasures("ahora-night");
    __clock.step(60e3);
    __app.ahora.tick();
    out.push(+(performance.getEntriesByName("ahora-night")[0]?.duration ?? NaN).toFixed(2));
    await new Promise((r) => setTimeout(r, 150));
  }
  return out;
})()`;

const DRAW = `(() => {
  if (typeof __app.ahora.draw !== "function") return null; // before A304 the draw was not exposed
  const cv = document.createElement("canvas"), map = document.getElementById("map");
  cv.width = map.width; cv.height = map.height;
  const ctx = cv.getContext("2d"), cam = __app.cam, out = [];
  ctx.setTransform(cam.scale, 0, 0, cam.scale, cam.w / 2 - cam.x * cam.scale, cam.h / 2 - cam.y * cam.scale);
  for (let k = 0; k < 100; k++) { const t0 = performance.now(); __app.ahora.draw(ctx, cam); out.push(performance.now() - t0); }
  out.sort((a, b) => a - b);
  return { median: +out[50].toFixed(3), p95: +out[95].toFixed(3) };
})()`;

// A drag of the map from the middle of the screen: 40 moves of 8 px, one every 20 ms; the median JS of its frames.
async function drag(tab) {
  const { w, h } = await tab.ev("({ w: innerWidth, h: innerHeight })");
  await tab.ev("__app.perf.frame.length = 0");
  const mouse = (type, x, y) => tab.send("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: type === "mouseReleased" ? 0 : 1, clickCount: 1 });
  let x = w / 2, y = h / 2;
  await mouse("mousePressed", x, y);
  for (let k = 0; k < 40; k++) { x += k < 20 ? 8 : -8; y += 3; await mouse("mouseMoved", x, y); await sleep(20); }
  await mouse("mouseReleased", x, y);
  await sleep(300);
  const m = stats(await tab.ev("__app.perf.frame.slice()"))?.median;
  return m == null ? null : +m.toFixed(2);
}

const all = [];
for (const at of moments) {
  for (let k = 0; k < +o.runs; k++) {
    const tab = await openTab();
    try {
      await emulate(tab, { ...o, cpu: 1 });
      await tab.send("Network.enable");
      await tab.send("Network.setCacheDisabled", { cacheDisabled: true }); // the scripts as served now
      await tab.send("Page.addScriptToEvaluateOnNewDocument", { source: clock(at) });
      await tab.send("Page.navigate", { url: `${base.replace(/#.*/, "")}#layers=ahora` });
      // The load at full speed; the night's build starts on the first idle callback after the extensions install.
      for (let t0 = Date.now(); Date.now() - t0 < +o.wait;) {
        await sleep(100);
        if (await tab.ev("typeof window.__app?.ahora?.on === 'function'").catch(() => false)) break;
      }
      await tab.send("Emulation.setCPUThrottlingRate", { rate: +o.cpu });
      for (let t0 = Date.now(); Date.now() - t0 < +o.wait;) {
        await sleep(200);
        if (await tab.ev("!!__app.ahora.built()").catch(() => false)) break;
      }
      await sleep(500);
      const r = { at, ...(await tab.ev(MEASURES)), ticks: await tab.ev(TICKS(+o.ticks)), draw: await tab.ev(DRAW) };
      await drag(tab); // untimed: the first drag after a load also paints the view's margin and re-renders the map
      // On and off in turn, the order flipped every other run, so neither side always drags second.
      for (const on of k % 2 ? [false, true] : [true, false]) {
        await tab.ev(`__app.ui.setMapToggle('ahora', ${on})`);
        r[on ? "dragOn" : "dragOff"] = await drag(tab);
      }
      r.tick = stats(r.ticks)?.median;
      all.push(r);
      console.log(JSON.stringify(r));
    } finally {
      await tab.close();
    }
  }
}
const load = await loadAverage();
for (const at of moments) {
  const rs = all.filter((r) => r.at === at), pick = (f) => stats(rs.flatMap(f));
  const slices = (step) => pick((r) => r.build.filter(([s]) => s === step).map(([, ms]) => ms));
  console.log(JSON.stringify({ at, cpu: +o.cpu, phone: o.phone, load, lonlat: slices("lonlat"), neighbours: slices("neighbours"),
    buildMax: pick((r) => [Math.max(...r.build.map(([, ms]) => ms))]),
    raster: pick((r) => r.raster), paint: pick((r) => r.paint), canvas: pick((r) => [r.canvas]), tick: pick((r) => [r.tick]), draw: pick((r) => [r.draw?.median]),
    dragOn: pick((r) => [r.dragOn]), dragOff: pick((r) => [r.dragOff]) }));
}
process.exit(0);
