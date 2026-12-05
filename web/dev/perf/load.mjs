// First load of the map, in a background tab of the browser listening on port 9222 (cdp.mjs).
//
//   node web/dev/perf/load.mjs <url> [--phone] [--cpu 4] [--net fast4g] [--runs 3] [--warm] [--wait 30000]
//
// Each run opens a new tab with the cache off (--warm: loads the page once in a tab of its own, closes it and measures
// the visit in a new tab, so the second visit finds the disk cache and nothing in memory) and prints one JSON line: the
// first map paint (the first drawImage onto #map), the bytes (transferSize, the page included) and requests before it,
// the data and JS files before it, the long tasks before and after it, the time until `__app.extensions` is set, the
// data URLs requested more than once (a preload the fetch did not match), and the whole visit as the network saw it
// until the extensions are in and 1.5 s more (`net`: requests that reached the server, 304s included, those the cache
// answered, and the bytes received with their headers; `loadEnd`: when the last of them finished, in ms from the
// navigation), and the requests that failed. The last line has the medians, with min and max, and the machine's load average.
import { args, emulate, loadAverage, openTab, sleep, stats } from "./cdp.mjs";

const o = args(process.argv.slice(2), { phone: false, warm: false, cpu: "1", net: "", runs: "3", wait: "30000" });
const url = o._[0];
if (!url) throw new Error("usage: node load.mjs <url> [--phone] [--cpu 4] [--net fast4g] [--runs 3] [--warm]");

// Runs in the page before its scripts: the first drawImage onto #map, the long tasks, the extensions.
const PROBE = `(() => {
  const P = CanvasRenderingContext2D.prototype, drawImage = P.drawImage;
  const S = (window.__perf = { lt: [], first: null, ext: null });
  P.drawImage = function (...a) {
    if (S.first == null && this.canvas?.id === "map") S.first = performance.now();
    return drawImage.apply(this, a);
  };
  try {
    new PerformanceObserver((l) => { for (const e of l.getEntries()) S.lt.push([e.startTime, e.duration]); })
      .observe({ type: "longtask", buffered: true });
  } catch {}
  const poll = setInterval(() => {
    if (Array.isArray(window.__app?.extensions)) { S.ext = performance.now(); clearInterval(poll); }
  }, 25);
})();`;

const REPORT = `(() => {
  const S = __perf, first = S.first ?? Infinity, nav = performance.getEntriesByType("navigation")[0];
  const res = performance.getEntriesByType("resource").map((e) => ({ name: e.name.replace(location.origin, ""),
    transfer: e.transferSize, decoded: e.decodedBodySize, end: e.responseEnd }));
  const before = res.filter((x) => x.end <= first), sum = (a, k) => a.reduce((p, x) => p + x[k], 0);
  const js = before.filter((x) => /\\.m?js$/.test(x.name)), data = before.filter((x) => x.name.includes("/data/"));
  const after = S.lt.filter(([s]) => s >= first);
  const r = (x) => Math.round(x);
  return {
    first: r(first), dcl: r(nav.domContentLoadedEventEnd), ext: S.ext && r(S.ext),
    before: { requests: before.length + 1, bytes: sum(before, "transfer") + nav.transferSize, decoded: sum(before, "decoded"),
      js: js.length, jsBytes: sum(js, "transfer"), data: data.map((x) => [x.name, x.transfer, r(x.end)]) },
    longBefore: S.lt.filter(([s]) => s < first).map(([, d]) => r(d)),
    tbtAfter: r(after.reduce((p, [, d]) => p + Math.max(0, d - 50), 0)), longMaxAfter: r(Math.max(0, ...after.map(([, d]) => d))),
  };
})()`;

/** One visit of `url` in a new background tab, closed afterwards: the report, `twice` and `net`. */
async function visit({ cold }) {
  const tab = await openTab();
  try {
    await tab.send("Network.enable");
    const asked = new Map(), cached = new Set(), sent = new Map(), done = new Map();
    let start = null;
    tab.on("Network.requestWillBeSent", ({ requestId, request, timestamp }) => {
      if (!/^https?:/.test(request.url)) return; // data: URLs and the browser's own extensions
      start ??= timestamp;
      sent.set(requestId, request.url);
      if (request.url.includes("/data/")) asked.set(request.url, (asked.get(request.url) ?? 0) + 1);
    });
    tab.on("Network.requestServedFromCache", ({ requestId }) => cached.add(requestId));
    const failed = [];
    tab.on("Network.loadingFailed", ({ requestId, errorText }) => failed.push(`${sent.get(requestId)} ${errorText}`));
    tab.on("Network.responseReceived", ({ requestId, response }) => {
      if (response.status >= 400) failed.push(`${response.url} ${response.status}`);
      if (response.fromDiskCache || response.fromPrefetchCache || response.fromServiceWorker) cached.add(requestId);
    });
    tab.on("Network.loadingFinished", ({ requestId, timestamp, encodedDataLength }) =>
      done.set(requestId, [timestamp, encodedDataLength]));
    await emulate(tab, o);
    if (cold) await tab.send("Network.setCacheDisabled", { cacheDisabled: true });
    await tab.send("Page.addScriptToEvaluateOnNewDocument", { source: PROBE });
    await tab.send("Page.navigate", { url });
    const t0 = Date.now();
    while (Date.now() - t0 < +o.wait) {
      await sleep(250);
      if (await tab.ev("!!window.__perf?.ext").catch(() => false)) break;
    }
    await sleep(1500); // the long tasks after the extensions
    const r = await tab.ev(REPORT);
    r.twice = [...asked].filter(([, n]) => n > 1).map(([u]) => u.replace(/^https?:\/\/[^/]+/, ""));
    const net = [...sent.keys()].filter((id) => done.has(id) && !cached.has(id));
    r.net = { requests: net.length, cached: [...sent.keys()].filter((id) => cached.has(id)).length,
      bytes: net.reduce((p, id) => p + done.get(id)[1], 0) };
    r.failed = failed;
    r.loadEnd = Math.round((Math.max(...[...done.values()].map(([t]) => t)) - start) * 1000);
    return r;
  } finally {
    await tab.close();
  }
}

const runs = [];
for (let k = 0; k < +o.runs; k++) {
  if (o.warm) await visit({ cold: false });
  const r = await visit({ cold: !o.warm });
  runs.push(r);
  console.log(JSON.stringify(r));
}
const pick = (f) => stats(runs.map(f));
console.log(JSON.stringify({ url, ...o, _: undefined, load: await loadAverage(), first: pick((r) => r.first),
  bytes: pick((r) => r.before.bytes), requests: pick((r) => r.before.requests), ext: pick((r) => r.ext),
  netRequests: pick((r) => r.net.requests), netBytes: pick((r) => r.net.bytes), loadEnd: pick((r) => r.loadEnd),
  twice: [...new Set(runs.flatMap((r) => r.twice))] }));
process.exit(0);
