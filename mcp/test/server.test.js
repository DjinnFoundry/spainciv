// Every tool through MCP itself: listed with its schema, called with valid arguments, and an error returned as the
// tool's own error.
import { test } from "node:test";
import assert from "node:assert/strict";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { sites } from "./helpers.js";
import { createServer } from "../src/server.js";
import { TOOLS, toolsFor } from "../src/tools.js";

async function connect(opts) {
  const server = createServer({ sites, ...opts });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: "test", version: "0" });
  await Promise.all([server.connect(a), client.connect(b)]);
  const call = async (name, args = {}) => {
    const r = await client.callTool({ name, arguments: args });
    return { error: r.isError ? r.content[0].text : null, data: r.isError ? null : JSON.parse(r.content[0].text) };
  };
  return { client, call };
}

const GAME = "0b4c4a0e-5f2b-4d8e-9a77-3c1d2e5f6a7b";
const unciv = {
  setup: async () => ({ ok: "setup" }), server: async (a) => ({ ok: "server", a }), newGame: async (a) => ({ ok: "new", a }),
  games: async () => ({ ok: "games" }), state: async (a) => ({ ok: "state", a }), play: async (a) => ({ ok: "play", a }),
};

test("the local server lists every tool; the Worker's leaves out the local ones", async () => {
  const { client } = await connect({ local: true, extra: { unciv } });
  const { tools } = await client.listTools();
  assert.deepEqual(tools.map((t) => t.name), TOOLS.map((t) => t.name));
  assert.ok(tools.every((t) => t.description.length > 40 && t.inputSchema.type === "object"));
  assert.ok(tools.filter((t) => !t.name.startsWith("unciv_")).every((t) => t.annotations.readOnlyHint));
  const remote = await connect({ local: false });
  const names = (await remote.client.listTools()).tools.map((t) => t.name);
  assert.deepEqual(names, toolsFor({ local: false }).map((t) => t.name));
  assert.ok(!names.some((n) => n.startsWith("unciv_")));
  assert.deepEqual(tools.filter((t) => t.annotations.openWorldHint).map((t) => t.name), ["unciv_setup"]);
});

// The Worker takes calls from anyone: no string or list of any tool is unbounded.
test("every string and list of every input is bounded", async () => {
  const { client } = await connect({ local: true, extra: { unciv } });
  const loose = [];
  const walk = (schema, path) => {
    if (!schema || typeof schema !== "object") return;
    if (schema.type === "string" && !schema.enum && schema.maxLength == null && schema.format !== "uuid") loose.push(path);
    if (schema.type === "array" && schema.maxItems == null && !(schema.minItems != null && schema.minItems === schema.maxItems)) loose.push(path);
    for (const [k, v] of Object.entries(schema.properties || {})) walk(v, `${path}.${k}`);
    if (schema.items) walk(schema.items, `${path}[]`);
    for (const alt of schema.anyOf || []) walk(alt, path);
  };
  for (const t of (await client.listTools()).tools) walk(t.inputSchema, t.name);
  assert.deepEqual(loose, []);
});

test("every tool answers through MCP", async () => {
  const { call } = await connect({ local: true, extra: { unciv } });
  const ok = async (name, args) => {
    const r = await call(name, args);
    assert.equal(r.error, null, `${name}: ${r.error}`);
    return r.data;
  };
  assert.ok((await ok("list_datasets", { search: "edad" })).count >= 1);
  assert.equal((await ok("describe_dataset", { dataset: "age", lang: "en" })).name, "Mean age");
  assert.equal((await ok("find_place", { query: "Teruel", level: "municipality" })).place.id, "44216");
  assert.equal((await ok("get_values", { places: ["Teruel"], datasets: ["age"] })).places[0].place.name, "Teruel");
  assert.equal((await ok("query_places", { level: "community", datasets: ["age"], order_by: "age", limit: 1 })).rows.length, 1);
  assert.ok((await ok("cross_datasets", { datasets: ["age", "income"], level: "community" })).places_joined >= 17);
  assert.equal((await ok("timeseries", { series: "residents", place: "Teruel" })).years.length, 10);
  const h = await ok("hex_game_start", { seed: 1 });
  assert.equal((await ok("hex_game_clue", { token: h.token })).clues_shown, 2);
  assert.equal((await ok("hex_game_guess", { token: h.token, guess: "Soria" })).guesses.length, 1);
  const p = await ok("tres_ciudades_start", { mode: "free" });
  assert.equal((await ok("tres_ciudades_play", { token: p.token, moves: [{ end_turn: true }] })).turn, 2);
  assert.equal((await ok("tres_ciudades_state", { token: p.token })).turn, 1);
  assert.match((await ok("game_link", {})).hex_game, /\/juego#juego$/);
  assert.equal((await ok("unciv_setup", {})).ok, "setup");
  assert.equal((await ok("unciv_server", { action: "status" })).a.action, "status");
  assert.equal((await ok("unciv_new_game", { civ: "Galicia" })).a.difficulty, "Prince");
  assert.equal((await ok("unciv_games", {})).ok, "games");
  assert.equal((await ok("unciv_state", { game_id: GAME })).ok, "state");
  assert.deepEqual((await ok("unciv_play_turn", { game_id: GAME, orders: [{ order: "action", unit: 1, type: "Fortify" }] })).a.orders.length, 1);
});

test("a tool's failure is the tool's error, in words", async () => {
  const { call } = await connect({ local: false });
  assert.match((await call("get_values", { places: ["Atlantis"], datasets: ["age"] })).error, /no place called «Atlantis»/);
  assert.match((await call("describe_dataset", { dataset: "empty_homes" })).error, /no dataset/);
  assert.ok((await call("query_places", { level: "planet", datasets: ["age"] })).error);
});
