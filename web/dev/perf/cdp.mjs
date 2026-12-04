// What load.mjs and ahora.mjs share: a tab of the Brave (or Chrome) already listening for DevTools on port 9222,
// opened in the background (Target.createTarget with background: true, so the window in front keeps its tab), and the
// emulation of a phone or a desktop, a slower CPU and a slower network. Node 22 or later (global WebSocket and fetch).
// Never brings a tab to the front and never opens a window; the caller closes its tab in `finally`.

const BASE = process.env.CDP ?? "http://127.0.0.1:9222";

// DevTools' «Fast 4G» preset (front_end/core/sdk/NetworkManager.ts, Fast4GConditions): 9 Mb/s down and 1.5 Mb/s up,
// each × 0.9, and 60 ms of latency × 2.75.
export const NET = { fast4g: { latency: 165, downloadThroughput: (9e6 / 8) * 0.9, uploadThroughput: (1.5e6 / 8) * 0.9 } };
// Lighthouse's mid phone (core/config/constants.js, MOTOGPOWER_EMULATION_METRICS) and a laptop screen.
export const SCREEN = {
  phone: { width: 412, height: 823, deviceScaleFactor: 1.75, mobile: true },
  desktop: { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false },
};

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** "--phone --cpu 4 --runs 3 url" → {_: ["url"], phone: true, cpu: "4", runs: "3"}. */
export function args(argv, defaults = {}) {
  const o = { ...defaults, _: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith("--")) o._.push(a);
    else if (typeof defaults[a.slice(2)] === "boolean") o[a.slice(2)] = true;
    else o[a.slice(2)] = argv[++i];
  }
  return o;
}

/** A new background tab: {send(method, params), ev(expression), on(method, f), close()}. */
export async function openTab() {
  const { webSocketDebuggerUrl } = await (await fetch(`${BASE}/json/version`)).json();
  const browser = new WebSocket(webSocketDebuggerUrl);
  await new Promise((r) => (browser.onopen = r));
  const created = await new Promise((resolve) => {
    browser.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id === 1) resolve(m); };
    browser.send(JSON.stringify({ id: 1, method: "Target.createTarget", params: { url: "about:blank", background: true, newWindow: false } }));
  });
  browser.close();
  const id = created.result.targetId;
  const target = (await (await fetch(`${BASE}/json/list`)).json()).find((x) => x.id === id);
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let n = 0;
  const pending = new Map(), handlers = new Map();
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    else if (m.method) for (const f of handlers.get(m.method) ?? []) f(m.params);
  };
  const send = (method, params = {}) => new Promise((res) => { const i = ++n; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
  const ev = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description ?? "evaluate failed");
    return r.result?.result?.value;
  };
  const on = (method, f) => handlers.set(method, [...(handlers.get(method) ?? []), f]);
  const close = async () => { ws.close(); await fetch(`${BASE}/json/close/${id}`); };
  return { send, ev, on, close };
}

/** Screen, CPU and network of a run: {phone, cpu, net} as the scripts' flags give them. */
export async function emulate(tab, { phone = false, cpu = 1, net = "" } = {}) {
  await tab.send("Page.enable");
  await tab.send("Emulation.setFocusEmulationEnabled", { enabled: true }); // a background tab still paints
  await tab.send("Emulation.setDeviceMetricsOverride", SCREEN[phone ? "phone" : "desktop"]);
  if (phone) await tab.send("Emulation.setTouchEmulationEnabled", { enabled: true });
  await tab.send("Emulation.setCPUThrottlingRate", { rate: +cpu || 1 });
  if (net) {
    if (!NET[net]) throw new Error(`--net: one of ${Object.keys(NET)}`);
    await tab.send("Network.enable");
    await tab.send("Network.emulateNetworkConditions", { offline: false, ...NET[net] });
  }
}

/** Median, min and max of a list of numbers. */
export function stats(xs) {
  const s = xs.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
  return s.length ? { median: s[(s.length - 1) >> 1], min: s[0], max: s.at(-1), n: s.length } : null;
}

/** The machine's load average, to print beside the numbers. */
export async function loadAverage() {
  const { loadavg } = await import("node:os");
  return loadavg().map((x) => +x.toFixed(1));
}
