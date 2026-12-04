import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, writeFile, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gzipSync } from "node:zlib";
import { decodeSave, encodeSave, hexDistance, MAX_UNZIPPED, NEIGHBOURS } from "../src/unciv/save.js";
import { summarize, overview } from "../src/unciv/summary.js";
import { uncivFileServer } from "../src/unciv/fileserver.js";
import { uncivContext } from "../src/unciv/context.js";
import { createEngine, unsafeEntry } from "../src/unciv/engine.js";

const AGENT = "42a48f24-9eb3-472c-97b1-2fdeaa0093a4", GAME = "0babc050-daa9-453a-8f3e-182e4a51f5e9";
// A game as Unciv writes it: fields at their defaults left out (playerType AI, population 1, zero coordinates).
const game = (currentPlayer = "Aragón") => ({
  version: { number: 4 }, gameId: GAME, turns: 3, currentPlayer, difficulty: "Prince",
  gameParameters: { mods: ["Spainciv Unciv"], players: [] },
  civilizations: [
    { civName: "Barbarians", civID: "Barbarians" },
    { civName: "Aragón", civID: "Aragón", playerType: "Human", playerId: AGENT, gold: 12,
      tech: { techsResearched: ["Agriculture"], techsToResearch: ["Pottery"], techsInProgress: { Pottery: 8 } },
      cities: [{ name: "Zaragoza", location: { x: 5, y: 20 }, population: { foodStored: 3 }, cityConstructions: { builtBuildings: ["Palace"], constructionQueue: ["Warrior"] }, tiles: [{ x: 5, y: 20 }], workedTiles: [{ x: 6, y: 21 }] }] },
    { civName: "Navarra", civID: "Navarra", cities: [{ name: "Pamplona", location: { x: 9, y: 25 } }, { name: "Tudela", location: { x: 30, y: 30 } }] },
  ],
  tileMap: { mapParameters: { name: "España" }, tileList: [
    { position: { x: 5, y: 20 }, exploredBy: ["Aragón"], militaryUnit: { owner: "Aragón", name: "Warrior", id: 2, currentMovement: 2 } },
    { position: { x: 9, y: 25 }, exploredBy: ["Aragón", "Navarra"], militaryUnit: { owner: "Navarra", name: "Warrior", id: 7 } },
    { position: { x: 30, y: 30 }, exploredBy: ["Navarra"], civilianUnit: { owner: "Navarra", name: "Worker", id: 8 } },
    { position: { y: 1 }, militaryUnit: { owner: "Barbarians", name: "Brute", id: 9 } },
  ] },
});

test("saves decode zipped or plain and encode as the server stores them", () => {
  const g = game();
  const zipped = encodeSave(g);
  assert.match(zipped, /^H4sI/); // gzip's magic bytes in base64
  assert.deepEqual(decodeSave(zipped), g);
  assert.deepEqual(decodeSave(`${zipped.slice(0, 20)}\r\n${zipped.slice(20)}`), g);
  assert.deepEqual(decodeSave(JSON.stringify(g)), g);
});

test("a save that unzips past the bound is refused, not read into memory", () => {
  assert.ok(MAX_UNZIPPED >= 64 * 1024 * 1024);
  const bomb = gzipSync(Buffer.alloc(1_000_000, 32)).toString("base64"); // 1 MB of spaces in 1 KB
  assert.throws(() => decodeSave(bomb, { max: 100_000 }), /larger than/);
});

test("an archive entry that would land outside the mod's folder is found", () => {
  assert.equal(unsafeEntry(["Spainciv Unciv/", "Spainciv Unciv/maps/España"]), null);
  assert.equal(unsafeEntry(["ok/", "ok/../../.ssh/authorized_keys"]), "ok/../../.ssh/authorized_keys");
  assert.equal(unsafeEntry(["/etc/passwd"]), "/etc/passwd");
  assert.equal(unsafeEntry(["C:/x"]), "C:/x");
  assert.equal(unsafeEntry(["a\\..\\b"]), "a\\..\\b");
});

test("Unciv's hex distance and neighbours", () => {
  assert.equal(hexDistance([0, 0], [1, 1]), 1);
  assert.equal(hexDistance([0, 0], [1, -1]), 2);
  assert.equal(hexDistance([0, 0], [3, 1]), 3);
  assert.ok(NEIGHBOURS.every((n) => hexDistance([0, 0], n) === 1));
});

test("the summary fills Unciv's defaults and keeps to what the civ has explored", () => {
  const s = summarize(game(), "Aragón");
  assert.equal(s.you.cities[0].population, 1);
  assert.deepEqual(s.you.cities[0].worked, [[6, 21]]);
  assert.equal(s.you.researching, "Pottery");
  assert.deepEqual(s.you.units.map((u) => [u.name, u.health]), [["Warrior", 100]]);
  const navarra = s.civilizations.find((c) => c.civ === "Navarra");
  assert.equal(navarra.type, "AI");
  assert.deepEqual(navarra.cities.map((c) => c.name), ["Pamplona"]); // Tudela's tile is unexplored
  assert.deepEqual(navarra.units_in_explored_tiles.map((u) => u.name), ["Warrior"]);
  assert.deepEqual(s.barbarian_units, []);
  assert.equal(summarize(game()).barbarian_units.length, 1); // a spectator sees everything
  assert.deepEqual(overview(game()).players.map((p) => p.civ), ["Aragón", "Navarra"]);
});

test("the file server speaks Unciv's protocol", async () => {
  const dir = await mkdtemp(join(tmpdir(), "unciv-srv-"));
  const s = uncivFileServer(dir);
  const url = await s.listen(0);
  try {
    assert.deepEqual(await (await fetch(`${url}/isalive`)).json(), { authVersion: 0, chatVersion: 0 });
    assert.equal((await fetch(`${url}/files/${GAME}`)).status, 404);
    assert.equal((await fetch(`${url}/files/${GAME}`, { method: "PUT", body: "abc", headers: { authorization: "Basic eDp5" } })).status, 200);
    assert.equal(await (await fetch(`${url}/files/${GAME}`)).text(), "abc");
    assert.equal((await fetch(`${url}/files/${GAME}_Preview`, { method: "PUT", body: "p" })).status, 200);
    assert.equal(await readFile(join(dir, `${GAME}_Preview`), "utf8"), "p");
    assert.equal((await fetch(`${url}/files/..%2Fetc`, { method: "PUT", body: "x" })).status, 400);
    assert.equal((await fetch(`${url}/auth`)).status, 200);
  } finally {
    await s.close();
  }
});

test("on 127.0.0.1 the server answers only this machine's names, and keeps a bounded number of files", async () => {
  const { request } = await import("node:http");
  const dir = await mkdtemp(join(tmpdir(), "unciv-srv-"));
  const s = uncivFileServer(dir, { maxFiles: 2 });
  const url = await s.listen(0);
  const port = Number(new URL(url).port);
  // A page at http://evil.example:<port>/ whose name resolves to 127.0.0.1 sends its own Host.
  const asHost = (host) => new Promise((ok, fail) => request({ host: "127.0.0.1", port, path: "/isalive", headers: { host } }, (res) => { res.resume(); ok(res.statusCode); }).on("error", fail).end());
  try {
    assert.equal(await asHost(`evil.example:${port}`), 403);
    assert.equal(await asHost(`localhost:${port}`), 200);
    const put = (id) => fetch(`${url}/files/${id}`, { method: "PUT", body: "x" });
    assert.equal((await put(GAME)).status, 200);
    assert.equal((await put(`${GAME}_Preview`)).status, 200);
    assert.equal((await put(AGENT)).status, 507);
    assert.equal((await put(GAME)).status, 200); // replacing a game is always allowed
  } finally {
    await s.close();
  }
});

// The tools' side with the engine replaced by a stand-in that records the bridge's commands.
async function withFakeEngine(current) {
  const home = await mkdtemp(join(tmpdir(), "unciv-home-"));
  const calls = [];
  const engine = { serverDir: home, status: async () => ({ bridge: true, mod: true }), agentId: async () => AGENT,
    scratch: async (name, obj) => { calls.push([name, obj]); return `${name}.json`; },
    bridge: async (args) => { calls.push(args); return { ok: true, gameId: GAME, turn: 4, currentPlayer: "Navarra" }; } };
  await writeFile(join(home, GAME), encodeSave(game(current)));
  await writeFile(join(home, `${GAME}_Preview`), encodeSave({ ...game(current), tileMap: undefined }));
  calls.home = home;
  return { ctx: uncivContext({}, { engine }), calls };
}

test("state asks the engine only on the agent's turn; play refuses out of turn", async () => {
  let { ctx, calls } = await withFakeEngine("Aragón");
  const st = await ctx.state({ game_id: GAME });
  assert.equal(st.agents_turn, true);
  assert.deepEqual(calls[0].slice(0, 1), ["inspect"]);
  const played = await ctx.play({ game_id: GAME, orders: [{ order: "research", tech: "Pottery" }] });
  assert.equal(played.agents_turn_again, false);
  assert.deepEqual(calls.at(-1)[0], "play");
  const games = await ctx.games();
  assert.equal(games.games[0].agents_turn, true);
  // A preview that does not read (put there by anyone on the server's network) is listed, not fatal.
  await writeFile(join(calls.home, `${AGENT}_Preview`), "H4sIAAAA-not-a-save");
  const listed = (await ctx.games()).games;
  assert.equal(listed.length, 2);
  assert.ok(listed.find((g) => g.gameId === AGENT).unreadable);

  ({ ctx, calls } = await withFakeEngine("Navarra"));
  assert.equal((await ctx.state({ game_id: GAME })).waiting_for, "Navarra");
  assert.equal(calls.length, 0);
  await assert.rejects(ctx.play({ game_id: GAME, orders: [] }), /Navarra's turn/);
  await assert.rejects(ctx.state({ game_id: "x" }), /UUID/);
});

test("new games: players, mod and map as Unciv's game starter takes them", async () => {
  const { ctx, calls } = await withFakeEngine("Aragón");
  const out = await ctx.newGame({ civ: "Aragón", ai: ["Navarra"], humans: [{ civ: "Madrid", user_id: "11111111-2222-3333-4444-555555555555" }] });
  const [, config] = calls.find((c) => c[0] === "create");
  assert.deepEqual(config.gameParameters.players.map((p) => [p.chosenCiv, p.playerType]), [["Aragón", "Human"], ["Madrid", "Human"], ["Navarra", "AI"]]);
  assert.equal(config.gameParameters.players[0].playerId, AGENT);
  assert.deepEqual(config.gameParameters.mods, ["Spainciv Unciv"]);
  assert.equal(config.map, "mods/Spainciv Unciv/maps/España");
  assert.match(out.join, /Add game/);
  await assert.rejects(ctx.newGame({ civ: "Aragón", humans: [{ civ: "Madrid", user_id: "me" }] }), /user id/);
});

// With $UNCIV_JAR (and a JDK), the real engine: a game on the España map, a founded city, a turn ended by Unciv.
test("the real engine plays a turn", { skip: !process.env.UNCIV_JAR && "set UNCIV_JAR to a Unciv 5.0.4 jar to run it" }, async () => {
  const home = await mkdtemp(join(tmpdir(), "unciv-e2e-"));
  const env = { ...process.env, SPAINCIV_UNCIV_HOME: home };
  const ctx = uncivContext(env, { engine: createEngine({ home, env }) });
  const mod = process.env.SPAINCIV_UNCIV_MOD || new URL("../../dist/spainciv/unciv/Spainciv-Unciv.zip", import.meta.url).pathname;
  const setup = await ctx.setup({ mod_zip: mod });
  assert.ok(setup.bridge && setup.mod);
  const g = await ctx.newGame({ civ: "Galicia", ai: ["Asturias"], city_states: 0 });
  let s = await ctx.state({ game_id: g.gameId });
  const settler = s.can.units.find((u) => u.actions.includes("FoundCity"));
  const tech = s.can.researchable[0];
  const turn = await ctx.play({ game_id: g.gameId, orders: [{ order: "research", tech }, { order: "action", unit: settler.id, type: "FoundCity" }] });
  assert.equal(turn.turn, 1);
  s = await ctx.state({ game_id: g.gameId });
  assert.equal(s.you.cities.length, 1);
  assert.equal(s.you.researching, tech);
  assert.equal(s.can.researching, tech);
  assert.ok(s.can.cities[0].can_build.includes("Warrior"));
});
