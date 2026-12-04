// Front-end bench of the 10 km map (main) against the 5 km map (exp/celdas-5km), in the user's Brave over CDP, in
// background tabs only (cdp-bg.mjs: Target.createTarget background, never /json/new, bringToFront or a new window).
// A background tab is hidden and paints nothing, so each tab turns on focus emulation, which makes it visible to the
// page (rAF runs) without bringing it to the front.
//
// Conditions (DECISIONS A18/A26, A316): 1440×900 css px at dpr 2, cache disabled, CPU throttling 1× and 4×, 3 loads
// per version alternating base, 5 km, base… Medians go to the "bench" key of results.json (python results.py bench <out.json>).
//
// Memory: `heap` is JSHeapUsedSize as read, garbage included; `heap_gc` is read after two forced collections
// (HeapProfiler.collectGarbage) and one rAF, and is the figure the verdict uses (E618). Drag and wheel run at four
// views, each with its level-of-detail tier (render/art/lod.js) beside it: the initial view, ×2.5 the fit scale
// (10 km: Rpx 10.4, mid; 5 km: Rpx 5.2, far), the same Rpx on both (10.4, mid) and Rpx 34.6 (near), which the 5 km
// map reaches only with camera.maxScale raised from 6 to 12 for that step. At CPU 1× the run also walks every lens
// once and times each switch (all_lenses).
//
// usage: node bench.mjs <base url> <5 km url> <out.json> [shots folder] [runs=3] [cpu rates=1,4]
import { writeFileSync } from "node:fs";
import { openBackgroundTab, closeTab } from "./cdp-bg.mjs";

const [baseUrl, expUrl, outFile, shots, runs = 3, rates = "1,4"] = process.argv.slice(2);
const CPUS = rates.split(",").map(Number);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const W = 1440, H = 900;

const HOOK = `(() => {
  performance.setResourceTimingBufferSize(5000);
  const m = window.__m = { lt: [], fcp: null, lcp: null, ready: null, bytes: null };
  new PerformanceObserver((l) => { for (const e of l.getEntries()) m.lt.push([e.startTime, e.duration]); }).observe({ type: "longtask", buffered: true });
  new PerformanceObserver((l) => { for (const e of l.getEntries()) if (e.name === "first-contentful-paint") m.fcp = e.startTime; }).observe({ type: "paint", buffered: true });
  new PerformanceObserver((l) => { const es = l.getEntries(); if (es.length) m.lcp = es.at(-1).startTime; }).observe({ type: "largest-contentful-paint", buffered: true });
  const bytes = () => performance.getEntriesByType("resource").reduce((s, e) => s + (e.transferSize || 0), 0)
    + (performance.getEntriesByType("navigation")[0]?.transferSize || 0);
  (function poll() {
    if (window.__app) requestAnimationFrame(() => requestAnimationFrame(() => { m.ready = performance.now(); m.bytes = bytes(); }));
    else setTimeout(poll, 4);
  })();
  // frame recorder: every rAF timestamp while __rec is on, and every map draw the app records (app.perf)
  window.__startRec = () => {
    window.__fr = []; window.__draws = []; window.__rec = true;
    const p = window.__app.perf;
    for (const k of ["static", "frame"]) if (!p[k].__wrapped) {
      const push = p[k].push; p[k].push = function (...a) { window.__draws?.push([performance.now(), k, a[0]]); return push.apply(this, a); }; p[k].__wrapped = true;
    }
    // one loop per recording: a loop left from the last one would see __rec on again and push every frame twice
    const gen = window.__gen = (window.__gen || 0) + 1;
    (function f(t) { if (gen !== window.__gen) return; window.__fr.push(t); if (window.__rec) requestAnimationFrame(f); })(performance.now());
  };
  window.__stopRec = () => { window.__rec = false; return { fr: window.__fr, draws: window.__draws }; };
})();`;

async function connect(cpu) {
  const tab = await openBackgroundTab("about:blank");
  const ws = new WebSocket(tab.webSocketDebuggerUrl); let id = 0; const pend = new Map();
  ws.onmessage = (ev) => { const m = JSON.parse(ev.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } };
  const send = (method, params = {}) => new Promise((res) => { const i = ++id; pend.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
  await new Promise((r) => (ws.onopen = r));
  const ev = async (e) => { const r = await send("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true }); return r.result.result.value; };
  await send("Network.enable"); await send("Network.setCacheDisabled", { cacheDisabled: true });
  await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 2, mobile: false });
  await send("Emulation.setFocusEmulationEnabled", { enabled: true });
  await send("Emulation.setCPUThrottlingRate", { rate: cpu });
  await send("Page.enable"); await send("Performance.enable");
  await send("Page.addScriptToEvaluateOnNewDocument", { source: HOOK });
  const close = async () => { ws.close(); await closeTab(tab.id); };
  return { send, ev, close };
}

const heap = async (send) => {
  const pm = await send("Performance.getMetrics");
  return Math.round(Object.fromEntries(pm.result.metrics.map((x) => [x.name, x.value])).JSHeapUsedSize);
};
const heapGc = async (send, ev) => {
  await send("HeapProfiler.enable");
  await send("HeapProfiler.collectGarbage"); await send("HeapProfiler.collectGarbage");
  await ev("new Promise((r) => requestAnimationFrame(() => r()))");
  return heap(send);
};
const heaps = async (send, ev) => ({ raw: await heap(send), gc: await heapGc(send, ev) });

function frameStats(fr, t0, t1) {
  const ts = fr.filter((t) => t >= t0 && t <= t1);
  const d = ts.slice(1).map((t, i) => t - ts[i]).sort((a, b) => a - b);
  if (!d.length) return null;
  const q = (p) => d[Math.min(d.length - 1, Math.floor(p * d.length))];
  return { frames: d.length, median_ms: +q(0.5).toFixed(2), p95_ms: +q(0.95).toFixed(2), max_ms: +d.at(-1).toFixed(2),
    over50: d.filter((x) => x > 50).length, fps: +(1000 * d.length / (ts.at(-1) - ts[0])).toFixed(1) };
}

// The map's own draw times during a drag (app.perf: "frame" draws the cached static map plus the moving parts,
// "static" repaints a strip of the static cache). rAF intervals in a focus-emulated background tab come in steps of
// the compositor's frame (16.7 or 33.3 ms), so they cannot tell two maps apart below one step; draw times can.
function drawStats(draws, t0, t1) {
  const ms = draws.filter((d) => d[0] >= t0 && d[0] <= t1 + 1000).map((d) => d[2]).sort((a, b) => a - b);
  if (!ms.length) return null;
  const q = (p) => ms[Math.min(ms.length - 1, Math.floor(p * ms.length))];
  return { n: ms.length, median_ms: +q(0.5).toFixed(2), p95_ms: +q(0.95).toFixed(2), max_ms: +ms.at(-1).toFixed(1),
    sum_ms: +ms.reduce((s, x) => s + x, 0).toFixed(0) };
}

const settle = async (ev, ms = 1500) => { await ev(`new Promise(r => { const c = () => (window.__app.cam.moving ? setTimeout(c, 50) : r()); c(); })`); await sleep(ms); };

// a 600 px drag in 120 steps of 5 px over about 4 s, from the right of the centre to the left
const STEPS = 120;
async function pan(send, ev) {
  await ev("window.__startRec()");
  const t0 = await ev("performance.now()");
  const y = H / 2, x0 = W / 2 + 300;
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x: x0, y, button: "left", buttons: 1, clickCount: 1 });
  for (let k = 1; k <= STEPS; k++) {
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: x0 - (600 / STEPS) * k, y, button: "left", buttons: 1 });
    await sleep(4000 / STEPS);
  }
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: x0 - 600, y, button: "left", buttons: 0, clickCount: 1 });
  const t1 = await ev("performance.now()");
  await settle(ev, 800);
  const { fr, draws } = await ev("window.__stopRec()");
  return { ...frameStats(fr, t0, t1), draw: drawStats(draws, t0, t1) };
}

// three wheel notches in, then three out, at the centre (A26); a notch is deltaY 100 (e^0.22 in main.js)
async function zoom(send, ev) {
  await ev("window.__startRec()");
  const t0 = await ev("performance.now()");
  for (const dir of [-1, 1]) {
    for (let k = 0; k < 3; k++) {
      await send("Input.dispatchMouseEvent", { type: "mouseWheel", x: W / 2, y: H / 2, deltaX: 0, deltaY: 100 * dir });
      await sleep(120);
    }
    await settle(ev, 1200);
  }
  const { fr, draws } = await ev("window.__stopRec()");
  const lastDraw = draws.length ? draws.at(-1)[0] : t0;
  const s = frameStats(fr, t0, fr.at(-1));
  return { ...s, repaint_ms: +(lastDraw - t0).toFixed(0), draws: draws.length,
    longest_draw_ms: +Math.max(0, ...draws.map((d) => d[2])).toFixed(1) };
}

// a view: { mult } × the fit scale, or { rpx } the hex radius in css px; maxScale replaces camera.maxScale (6) until the
// next call. Returns the scale reached and its LOD tier from the app's own lod.js.
const MAX_SCALE = 6;
const toView = (ev, { mult, rpx, maxScale = MAX_SCALE }) => ev(`(async () => {
  const a = window.__app, c = a.cam; c.stop?.(); c.maxScale = ${maxScale};
  c.scale = c.clampScale(${rpx ? `${rpx} / a.w.grid.R` : `c.fitScale * ${mult}`}); c.clamp?.(); a.invalidate();
  const Rpx = a.w.grid.R * c.scale, { lodFor } = await import("/js/render/art/lod.js");
  return { scale: +c.scale.toFixed(4), maxScale: c.maxScale, R: +a.w.grid.R.toFixed(4), Rpx: +Rpx.toFixed(2), lod: lodFor(Rpx) };
})()`);
const toScale = (ev, mult) => toView(ev, { mult });
const VIEWS = [["initial", { mult: 1 }], ["x25", { mult: 2.5 }], ["rpx10", { rpx: 10.4 }], ["rpx35", { rpx: 34.64, maxScale: 12 }]];
const LENSES = ["density", "clima_temp", "heritage", "dishes", "lynx"]; // dishes and lynx: eager at 10 km, lazy at 5 km

const timeLens = (ev, id) => ev(`(async () => { const t0 = performance.now(); await window.__app.setLens(${JSON.stringify(id)});
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); return +(performance.now() - t0).toFixed(0); })()`);

async function allLenses(ev) {
  const ids = await ev("[...window.__app.lensById.keys()]");
  const per = {};
  for (const id of ids) per[id] = await timeLens(ev, id);
  const ms = Object.values(per);
  return { count: ids.length, total_ms: ms.reduce((s, x) => s + x, 0), over_1500: ms.filter((x) => x > 1500).length,
    slowest: Object.entries(per).sort((a, b) => b[1] - a[1]).slice(0, 10), per_lens: per };
}

async function load(url, cpu) {
  const { send, ev, close } = await connect(cpu);
  try {
    await send("Page.navigate", { url });
    let m = null;
    for (let k = 0; k < 600 && !(m && m.ready); k++) { await sleep(200); m = await ev("window.__m && JSON.parse(JSON.stringify(window.__m))"); }
    if (!m?.ready) throw new Error(`no map in 120 s: ${url}`);
    const now = await ev("performance.now()");
    if (now < 10000) await sleep(10000 - now);
    m = await ev("JSON.parse(JSON.stringify(window.__m))");
    const lt = m.lt.filter((x) => x[0] < 10000).map((x) => x[1]);
    const out = { first_paint_ms: +m.ready.toFixed(0), fcp_ms: m.fcp && +m.fcp.toFixed(0), lcp_ms: m.lcp && +m.lcp.toFixed(0),
      bytes_until_ready: m.bytes, longtasks: { count: lt.length, sum_ms: +lt.reduce((s, x) => s + x, 0).toFixed(0), max_ms: +Math.max(0, ...lt).toFixed(0) },
      heap: {}, heap_gc: {} };
    const mem = async (k) => { const h = await heaps(send, ev); out.heap[k] = h.raw; out.heap_gc[k] = h.gc; };
    await mem("load");
    await settle(ev, 500);
    out.visibility = await ev("document.visibilityState");
    out.views = {};
    for (const [name, view] of VIEWS) {
      out.views[name] = await toView(ev, view); await settle(ev, 1500);
      out[`pan_${name}`] = await pan(send, ev);
      out[`zoom_${name}`] = await zoom(send, ev);
    }
    await mem("after_pan_zoom");
    await toScale(ev, 1); await settle(ev, 1500);
    const known = await ev("[...window.__app.lensById.keys()]");
    out.lenses = {};
    for (const id of LENSES.filter((k) => known.includes(k))) out.lenses[id] = await timeLens(ev, id);
    await mem("after_lenses");
    if (cpu === 1) { out.all_lenses = await allLenses(ev); await mem("after_all_lenses"); }
    return out;
  } finally { await close(); }
}

async function shotsFor(tag, url) {
  const { send, ev, close } = await connect(1);
  try {
    await send("Page.navigate", { url });
    for (let k = 0; k < 600; k++) { await sleep(200); if (await ev("!!(window.__m && window.__m.ready)")) break; }
    await settle(ev, 2500);
    const views = {};
    for (const [name, view] of VIEWS) {
      views[name] = await toView(ev, view);
      await settle(ev, 4000);
      const s = await send("Page.captureScreenshot", { format: "png" });
      writeFileSync(`${shots}/${tag}-${name}.png`, Buffer.from(s.result.data, "base64"));
    }
    return views;
  } finally { await close(); }
}

const median = (xs) => { const v = xs.filter((x) => x != null).sort((a, b) => a - b); return v.length ? v[Math.floor((v.length - 1) / 2)] : null; };
function medians(list) {
  const walk = (objs) => {
    const o = objs[0];
    if (typeof o === "number" || o == null) return median(objs);
    if (Array.isArray(o) || typeof o !== "object") return o;
    return Object.fromEntries(Object.keys(o).map((k) => [k, walk(objs.map((x) => x?.[k]))]));
  };
  return walk(list);
}

const raw = { base: { 1: [], 4: [] }, exp: { 1: [], 4: [] } };
for (const cpu of CPUS) {
  for (let r = 0; r < +runs; r++) {
    for (const [tag, url] of [["base", baseUrl], ["exp", expUrl]]) {
      const t = Date.now();
      // a tab the browser throttled (hidden, or rAF slowed to a crawl) is discarded and loaded again, once
      let run = await load(url, cpu);
      if (run.visibility !== "visible" || !(run.pan_initial?.fps > 10)) {
        console.error(`cpu ${cpu}× run ${r + 1} ${tag}: throttled (${run.visibility}, ${run.pan_initial?.fps} fps), again`);
        run = await load(url, cpu);
        run.retried = true;
      }
      raw[tag][cpu].push(run);
      console.error(`cpu ${cpu}× run ${r + 1} ${tag}: ${((Date.now() - t) / 1000).toFixed(0)} s, first paint ${raw[tag][cpu].at(-1).first_paint_ms} ms`);
    }
  }
}
const views = shots ? { base: await shotsFor("base", baseUrl), exp: await shotsFor("exp", expUrl) } : null;
const result = { conditions: { width: W, height: H, dpr: 2, cpu: CPUS, runs: +runs, cache: "disabled", order: "alternating base, 5 km" },
  median: Object.fromEntries(["base", "exp"].map((v) => [v, Object.fromEntries(CPUS.map((c) => [`cpu${c}`, medians(raw[v][c])]))])),
  raw, views };
writeFileSync(outFile, JSON.stringify(result, null, 1));
console.log(JSON.stringify(result.median, null, 1));
process.exit(0);
