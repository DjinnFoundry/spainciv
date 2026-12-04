// The Unciv tools' side of the server (local only): the engine (engine.js), the local multiplayer server
// (fileserver.js) and the reader (summary.js) put together. A game lives in the server folder exactly as Unciv's own
// server keeps it, so a person with Unciv and the mod can play in the same game: the agent's civilization is the one
// whose player id is the agent's.
import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import { createEngine, MOD, UNCIV, uncivHome } from "./engine.js";
import { uncivFileServer } from "./fileserver.js";
import { decodeSave } from "./save.js";
import { overview, summarize } from "./summary.js";

export const PORTS = Object.freeze([9255, 9264]); // the range this project's local servers use

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function uncivContext(env = process.env, { engine = createEngine({ home: uncivHome(env), env }) } = {}) {
  let running = null; // {url, close}

  const read = async (gameId, preview = false) => {
    if (!UUID.test(String(gameId))) throw new Error("a game id is a UUID (unciv_games lists them)");
    const text = await readFile(join(engine.serverDir, preview ? `${gameId}_Preview` : gameId), "utf8").catch(() => null);
    if (text == null) throw new Error(`no game ${gameId} in ${engine.serverDir}`);
    return decodeSave(text);
  };
  const agentCiv = async (g) => {
    const id = await engine.agentId();
    return g.civilizations.find((c) => c.playerId === id) ?? null;
  };

  async function server({ action = "start", port = PORTS[0], host = "127.0.0.1" } = {}) {
    if (action === "status") return running ? { running: true, url: running.url, folder: engine.serverDir } : { running: false };
    if (action === "stop") {
      if (running) await running.close();
      running = null;
      return { running: false };
    }
    if (running) return { running: true, url: running.url, folder: engine.serverDir };
    if (port < PORTS[0] || port > PORTS[1]) throw new Error(`use a port from ${PORTS[0]} to ${PORTS[1]}`);
    const s = uncivFileServer(engine.serverDir);
    const url = await s.listen(port, host);
    running = { url, close: s.close };
    return { running: true, url, folder: engine.serverDir,
      unciv_settings: `In Unciv: Options › Multiplayer › Server → ${url} (from another device, this machine's LAN address; start the server with host 0.0.0.0). Then Multiplayer › Add game with the game id.` };
  }

  return {
    async setup(a = {}) {
      const st = await engine.setup({ modZip: a.mod_zip ?? undefined, refreshMod: !!a.refresh_mod });
      return { ...st, agent_user_id: await engine.agentId(), unciv: UNCIV, mod_source: MOD };
    },
    server,

    /**
     * A new game on the spainciv map with the mod, made by Unciv's own GameStarter: the agent plays `civ`, each of
     * `humans` ({civ, user_id}) is a person with Unciv, and `ai` lists the civilizations the AI plays.
     */
    async newGame({ civ, ai = [], humans = [], difficulty = "Prince", city_states = 2, server_url = null }) {
      const st = await engine.status();
      if (!st.bridge || !st.mod) throw new Error("run unciv_setup first");
      for (const h of humans) if (!UUID.test(h.user_id)) throw new Error(`${h.civ}: user_id must be the person's Unciv user id (Options › Multiplayer › Copy user ID)`);
      const url = server_url || running?.url || `http://127.0.0.1:${PORTS[0]}`;
      const players = [{ chosenCiv: civ, playerType: "Human", playerId: await engine.agentId() },
        ...humans.map((h) => ({ chosenCiv: h.civ, playerType: "Human", playerId: h.user_id })),
        ...ai.map((c) => ({ chosenCiv: c, playerType: "AI" }))];
      const config = { gameParameters: { difficulty, players, numberOfCityStates: city_states, baseRuleset: "Civ V - Gods & Kings",
        mods: [MOD.folder], isOnlineMultiplayer: true, multiplayerServerUrl: url }, map: `mods/${MOD.folder}/maps/${MOD.map}` };
      const out = await engine.bridge(["create", await engine.scratch("create", config), engine.serverDir]);
      return { ...out, server_url: url, agent_civ: civ,
        join: humans.length ? `Each person: install the mod «${MOD.repo}» (Unciv › Mods), set the server to ${url}, then Multiplayer › Add game › ${out.gameId}.` : null };
    },

    /** The games in the server folder, from their previews. */
    async games() {
      const names = (await readdir(engine.serverDir).catch(() => [])).filter((n) => n.endsWith("_Preview"));
      const id = await engine.agentId();
      const out = [];
      for (const n of names) {
        // A file anyone on the server's network may have put there: one that does not read is listed as such.
        let p;
        try { p = decodeSave(await readFile(join(engine.serverDir, n), "utf8")); } catch (err) {
          out.push({ gameId: n.replace(/_Preview$/, ""), unreadable: String(err?.message || err).slice(0, 200) });
          continue;
        }
        const o = overview(p);
        const mine = o.players.find((x) => x.playerId === id);
        out.push({ ...o, agent_civ: mine?.civID ?? null, agents_turn: !!mine && o.currentPlayer === mine.civID });
      }
      return { folder: engine.serverDir, games: out };
    },

    /** The game as the agent's civilization sees it, and, on its turn, what Unciv says it can do. */
    async state({ game_id }) {
      const g = await read(game_id);
      const civ = await agentCiv(g);
      const out = summarize(g, civ?.civID ?? civ?.civName ?? null);
      out.agent_civ = civ?.civID ?? null;
      out.agents_turn = !!civ && g.currentPlayer === (civ.civID ?? civ.civName);
      if (out.agents_turn) out.can = await engine.bridge(["inspect", engine.serverDir, game_id, g.currentPlayer]);
      else out.waiting_for = g.currentPlayer;
      return out;
    },

    /**
     * The agent's turn: orders in order ({order: "research", tech}, {order: "build", city, item}, {order: "move",
     * unit, to: [x, y]}, {order: "action", unit, type}), then the end of the turn; Unciv plays the AI civilizations
     * until the next person's turn and writes the game and its preview, which Unciv clients then load.
     */
    async play({ game_id, orders = [] }) {
      const g = await read(game_id);
      const civ = await agentCiv(g);
      if (!civ) throw new Error("the agent plays no civilization in this game");
      const id = civ.civID ?? civ.civName;
      if (g.currentPlayer !== id) throw new Error(`it is ${g.currentPlayer}'s turn; the agent plays ${id}`);
      const out = await engine.bridge(["play", engine.serverDir, game_id, id, await engine.scratch("orders", orders)]);
      return { ...out, agents_turn_again: out.currentPlayer === id };
    },
  };
}
