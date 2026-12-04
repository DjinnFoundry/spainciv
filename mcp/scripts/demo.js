// A real session with the server, written to demo/transcript.json for the README and the «Agentes» page: every call
// goes through MCP (stdio, src/cli.js) on the published data of spainciv.djinnfoundry.com, and each answer is kept as
// it came, cut to the fields `keep` names (nothing is rewritten). With $UNCIV_JAR (and a JDK) it also plays Unciv.
//   node scripts/demo.js                      → demo/transcript.json
//   UNCIV_JAR=… SPAINCIV_UNCIV_MOD=dist/spainciv/unciv/Spainciv-Unciv.zip node scripts/demo.js   (the mod's path from the
//   repository's root, or none for GitHub's)
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

const here = (p) => new URL(p, import.meta.url).pathname;
const home = await mkdtemp(join(tmpdir(), "spainciv-demo-"));
const client = new Client({ name: "spainciv-demo", version: "1" });
// Run from the repository's root, so a local mod zip is named by its path there (no machine's paths in the record).
await client.connect(new StdioClientTransport({ command: process.execPath, args: [here("../src/cli.js")], stderr: "ignore", cwd: here("../.."),
  env: { ...process.env, SPAINCIV_UNCIV_HOME: join(home, "unciv") } }));

/** A path's value in `o` ("places.0.values.age"); "a.*.b" maps over a list. */
function at(o, path) {
  const [head, ...rest] = path.split(".");
  if (o == null) return undefined;
  if (head === "*") return o.map((x) => at(x, rest.join(".")));
  return rest.length ? at(o[head], rest.join(".")) : o[head];
}
const calls = [];
async function call(note, tool, args, keep) {
  const r = await client.callTool({ name: tool, arguments: args });
  const text = r.content[0].text;
  if (r.isError) {
    if (!keep.includes("error")) throw new Error(`${tool}: ${text}`);
    calls.push({ note, tool, arguments: args, error: text }); // a refusal shown on purpose
    return null;
  }
  const full = JSON.parse(text);
  calls.push({ note, tool, arguments: args, result: Object.fromEntries(keep.map((k) => [k, at(full, k)])) });
  return full;
}

await call({ es: "¿Qué datos hay sobre la edad?", en: "What data is there about age?" }, "list_datasets", { search: "edad" },
  ["count", "datasets.*.id", "datasets.*.name", "datasets.0.source", "sources"]);
await call({ es: "Soria frente a España", en: "Soria against Spain" }, "get_values", { places: ["Soria"], datasets: ["age", "income", "residents"] },
  ["spain.values.age", "places.0.place", "places.0.values", "datasets.age.method_text", "datasets.age.source"]);
await call({ es: "Hexágonos de la provincia de Teruel lejos del hospital y con la población más mayor", en: "Hexes of Teruel province far from a hospital and with the oldest population" },
  "cross_datasets", { datasets: ["hospital", "age"], level: "hex", within: "provincia:Teruel", directions: ["high", "high"], limit: 3 },
  ["places_joined", "correlation", "first_pair.quadrants", "extremes.places", "caveats", "datasets.hospital.source"]);
await call({ es: "Provincias de renta alta y población joven", en: "Provinces with high income and a young population" }, "query_places",
  { level: "province", datasets: ["income", "age"], where: [{ dataset: "age", op: "<", value: 43 }], order_by: "income", limit: 3 },
  ["matched", "method", "rows.*.place.name", "rows.*.values"]);
await call({ es: "Habitantes de Soria por año", en: "Soria's residents by year" }, "timeseries", { series: "residents", place: "Soria" },
  ["years", "values", "municipal_padron"]);
await call({ es: "Lo que la fuente no publica", en: "What the source does not publish" }, "timeseries", { series: "gdp_per_capita", place: "municipio:Soria" },
  ["error"]);
const h = await call({ es: "Partida con semilla para un torneo", en: "A seeded game for a tournament" }, "hex_game_start", { seed: 2026 },
  ["token", "clues", "rules"]);
let g = await call({ es: "Primer intento", en: "First guess" }, "hex_game_guess", { token: h.token, guess: "Madrid" }, ["guesses", "clues_shown"]);
const p = await call({ es: "«Tres ciudades», el modo del día 8", en: "«Tres ciudades», day 8's daily mode" }, "tres_ciudades_start", { mode: "daily", day: 8 },
  ["region", "suggested_sites.economy"]);
const site = p.suggested_sites.economy.hex;
await call({ es: "Funda donde dice el consejero de Economía y le deja gobernar", en: "Found where the Economy advisor says and let it govern" },
  "tres_ciudades_play", { token: p.token, moves: [{ found: site }, { end_turn: true }, { govern: "economy" }] },
  ["over", "score.total", "mark", "website.url"]);

if (process.env.UNCIV_JAR) {
  await call({ es: "Unciv: preparar el motor", en: "Unciv: set up the engine" }, "unciv_setup", process.env.SPAINCIV_UNCIV_MOD ? { mod_zip: process.env.SPAINCIV_UNCIV_MOD } : {}, ["unciv.version", "bridge", "mod"]);
  const u = await call({ es: "Unciv: una partida en el mapa España", en: "Unciv: a game on the España map" }, "unciv_new_game",
    { civ: "Aragón", ai: ["Navarra", "Cataluña (Catalunya)"] }, ["ok", "turn", "currentPlayer", "mods"]);
  const s = await call({ es: "Unciv: lo que puede hacer Aragón", en: "Unciv: what Aragón can do" }, "unciv_state", { game_id: u.gameId },
    ["agents_turn", "can.researchable", "can.units"]);
  const settler = s.can.units.find((x) => x.actions.includes("FoundCity"));
  await call({ es: "Unciv: fundar Zaragoza e investigar", en: "Unciv: found Zaragoza and research" }, "unciv_play_turn",
    { game_id: u.gameId, orders: [{ order: "research", tech: "Pottery" }, { order: "action", unit: settler.id, type: "FoundCity" }] },
    ["applied", "turn", "currentPlayer"]);
  await call({ es: "Unciv: la ciudad, ya en el motor", en: "Unciv: the city, now in the engine" }, "unciv_state", { game_id: u.gameId },
    ["turn", "you.cities", "can.cities.0.yields", "can.cities.0.can_build"]);
}
await client.close();
await writeFile(here("../demo/transcript.json"), JSON.stringify({ made: new Date().toISOString().slice(0, 10),
  data: "https://spainciv.djinnfoundry.com", calls }, null, 1) + "\n");
console.log(`demo/transcript.json: ${calls.length} calls`);
