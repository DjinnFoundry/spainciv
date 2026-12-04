// The Worker's fetch handler over the repository's data: stateless MCP over Streamable HTTP, with CORS.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { DATA_DIR } from "./helpers.js";
import worker, { MAX_BATCH, MAX_BODY } from "../worker/index.js";

const env = { SITE_URL: "https://spainciv.example", DATA_CACHE_TTL: "300" };
const realFetch = globalThis.fetch;
const asked = [];
globalThis.fetch = async (url, init) => {
  asked.push([String(url), init?.cf]);
  const m = /\/data\/(.+)\.json$/.exec(String(url));
  const text = m && await readFile(`${DATA_DIR}${m[1]}.json`, "utf8").catch(() => null);
  return text == null ? new Response("no", { status: 404 }) : new Response(text, { headers: { "content-type": "application/json" } });
};
test.after(() => { globalThis.fetch = realFetch; });

const rpc = (body) => worker.fetch(new Request("https://mcp.example/mcp", { method: "POST", body: JSON.stringify(body),
  headers: { "content-type": "application/json", accept: "application/json, text/event-stream", "mcp-protocol-version": "2025-06-18" } }), env);

test("the root says where the endpoint and the docs are; other paths are 404", async () => {
  const r = await (await worker.fetch(new Request("https://mcp.example/"), env)).json();
  assert.equal(r.mcp, "https://mcp.example/mcp");
  assert.equal(r.docs, "https://spainciv.example/agentes.html");
  assert.equal((await worker.fetch(new Request("https://mcp.example/x"), env)).status, 404);
  assert.equal((await worker.fetch(new Request("https://mcp.example/mcp", { method: "OPTIONS" }), env)).headers.get("access-control-allow-origin"), "*");
});

test("initialize, list and call a tool without a session", async () => {
  const init = await rpc({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "t", version: "0" } } });
  assert.equal(init.status, 200);
  assert.equal(init.headers.get("mcp-session-id"), null);
  assert.equal((await init.json()).result.serverInfo.name, "spainciv");
  const list = await (await rpc({ jsonrpc: "2.0", id: 2, method: "tools/list" })).json();
  assert.ok(!list.result.tools.some((t) => t.name.startsWith("unciv_")));
  const call = await (await rpc({ jsonrpc: "2.0", id: 3, method: "tools/call", params: { name: "get_values", arguments: { places: ["Lugo"], datasets: ["age"] } } })).json();
  const out = JSON.parse(call.result.content[0].text);
  assert.equal(out.places[0].place.name, "Lugo");
  assert.ok(asked.every(([url, cf]) => url.startsWith("https://spainciv.example/data/") && cf.cacheEverything && cf.cacheTtl === 300));
});

const post = (body, headers = {}, e = env) => worker.fetch(new Request("https://mcp.example/mcp", { method: "POST", body,
  headers: { "content-type": "application/json", accept: "application/json, text/event-stream", "mcp-protocol-version": "2025-06-18", ...headers } }), e);

test("only POST: a GET would open a server stream that never ends", async () => {
  for (const method of ["GET", "DELETE", "PUT"]) {
    const r = await worker.fetch(new Request("https://mcp.example/mcp", { method, headers: { accept: "text/event-stream" } }), env);
    assert.equal(r.status, 405, method);
    assert.equal(r.headers.get("allow"), "POST, OPTIONS");
  }
});

test("a body too big, not JSON or a batch too long is refused before any tool runs", async () => {
  const call = (id) => ({ jsonrpc: "2.0", id, method: "tools/call", params: { name: "find_place", arguments: { query: "Soria" } } });
  assert.equal((await post(JSON.stringify({ x: "a".repeat(MAX_BODY) }))).status, 413);
  assert.equal((await post("{not json")).status, 400);
  const batch = await post(JSON.stringify(Array.from({ length: MAX_BATCH + 1 }, (_, k) => call(k))));
  assert.equal(batch.status, 400);
  assert.match((await batch.json()).error.message, /at most/);
  const ok = await post(JSON.stringify([call(1), call(2)]));
  assert.equal(ok.status, 200);
  assert.equal((await ok.json()).length, 2);
});

test("past the rate limit a client is told to wait", async () => {
  const keys = [];
  const limited = { ...env, LIMITER: { limit: async ({ key }) => (keys.push(key), { success: false }) } };
  const r = await post(JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list" }), { "cf-connecting-ip": "203.0.113.9" }, limited);
  assert.equal(r.status, 429);
  assert.equal(r.headers.get("retry-after"), "60");
  assert.deepEqual(keys, ["203.0.113.9"]);
});
