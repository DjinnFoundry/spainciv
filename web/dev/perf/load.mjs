// First load of the map, in a background tab of the browser listening on port 9222 (cdp.mjs).
//
//   node web/dev/perf/load.mjs <url> [--phone] [--cpu 4] [--net fast4g] [--runs 3] [--warm] [--wait 30000]
//
// Each run opens a new tab with the cache off (--warm: loads the page once and measures the second visit) and prints
// one JSON line: the first map paint (the first drawImage onto #map), the bytes (transferSize, the page included) and
// requests before it, the data and JS files before it, the long tasks before and after it, the time until
// `__app.extensions` is set, and the data URLs requested more than once (a preload the fetch did not match). The last
// line has the medians, with min and max, and the machine's load average.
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

const runs = [];
for (let k = 0; k < +o.runs; k++) {
  const tab = await openTab();
  try {
    await tab.send("Network.enable");
    const asked = new Map();
    tab.on("Network.requestWillBeSent", ({ request }) => {
      if (request.url.includes("/data/")) asked.set(request.url, (asked.get(request.url) ?? 0) + 1);
    });
    await emulate(tab, o);
    await tab.send("Page.addScriptToEvaluateOnNewDocument", { source: PROBE });
    const visit = async () => {
      asked.clear();
      await tab.send("Page.navigate", { url });
      const t0 = Date.now();
      while (Date.now() - t0 < +o.wait) {
        await sleep(250);
        if (await tab.ev("!!window.__perf?.ext").catch(() => false)) break;
      }
      await sleep(1500); // the long tasks after the extensions
    };
    if (o.warm) await visit();
    else await tab.send("Network.setCacheDisabled", { cacheDisabled: true });
    await visit();
    const r = await tab.ev(REPORT);
    r.twice = [...asked].filter(([, n]) => n > 1).map(([u]) => u.replace(/^https?:\/\/[^/]+/, ""));
    runs.push(r);
    console.log(JSON.stringify(r));
  } finally {
    await tab.close();
  }
}
const pick = (f) => stats(runs.map(f));
console.log(JSON.stringify({ url, ...o, _: undefined, load: await loadAverage(), first: pick((r) => r.first),
  bytes: pick((r) => r.before.bytes), requests: pick((r) => r.before.requests), ext: pick((r) => r.ext),
  twice: [...new Set(runs.flatMap((r) => r.twice))] }));
process.exit(0);
