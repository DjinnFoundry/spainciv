// The map's games for agents, on the web's own engines run headless: «Adivina el hexágono» (web/js/ext/game/puzzle.js,
// modes.js) and «Tres ciudades» (partida.js, with nota.js's mark against the best game found). Nothing is kept
// between calls: a game travels as a token the agent passes back (the hex game's state in base64url JSON; «Tres
// ciudades»'s own game code, which the website also opens), so the same tools work in the stateless Worker.
import { prepareWorld } from "../../web/js/world.js";
import { mapProjection } from "../../web/js/geo.js";
import { t } from "../../web/js/i18n.js";
import * as P from "../../web/js/ext/game/puzzle.js";
import * as M from "../../web/js/ext/game/modes.js";
import * as T from "../../web/js/ext/game/partida.js";
import * as N from "../../web/js/ext/game/nota.js";
import { placeIndex } from "./places.js";

/** The hex a move names: a hex id, «lat,lon», or a municipality (the hex of its main town). */
function hexOf(idx, q) {
  const text = String(q ?? "").trim();
  const r = /^\d+$/.test(text) ? idx.resolve(text, "hex") : /^-?\d+(\.\d+)?\s*,/.test(text) ? idx.resolve(text) : idx.resolve(text, "municipality");
  if (r.error) throw new Error(r.error);
  const p = r.place;
  return { hex: p.level === "hex" ? p.cells[0] : p.main_cell, place: { ...p, alternatives: r.alternatives.map((a) => `${a.name} (${a.province})`) } };
}


// --- tokens ----------------------------------------------------------------------------------------------------------
const b64 = (s) => btoa(String.fromCharCode(...new TextEncoder().encode(s))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const unb64 = (s) => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0)));
export const encodeToken = (o) => `hx1.${b64(JSON.stringify(o))}`;
/** A hex game's state from its token, checked field by field: a token is the agent's to keep, so it is input like any
 *  other. It is not signed: it holds no secret (the answer follows from the day or seed with the website's public
 *  code), and an edited one only changes the points its holder reports. */
export function decodeToken(token) {
  const m = /^hx1\.([A-Za-z0-9_-]{1,2000})$/.exec(String(token || "").trim());
  if (!m) throw new Error("not a hex game token (it starts with hx1.)");
  let o;
  try { o = JSON.parse(unb64(m[1])); } catch { o = null; }
  const int = (x, lo, hi) => Number.isInteger(x) && x >= lo && x <= hi;
  const ok = o && typeof o === "object" && (o.day != null) !== (o.seed != null)
    && (o.day == null || int(o.day, 1, 1e6)) && (o.seed == null || Number.isSafeInteger(o.seed))
    && PLAYABLE_MODES.includes(o.mode) && int(o.clues, 1, P.CLUES.length)
    && Array.isArray(o.guesses) && o.guesses.length <= P.MAX_GUESSES && o.guesses.every((c) => int(c, 0, 1e7));
  if (!ok) throw new Error("a damaged hex game token: start again with hex_game_start");
  return { v: 1, ...(o.day != null ? { day: o.day } : { seed: o.seed }), mode: o.mode, guesses: o.guesses, clues: o.clues };
}

// --- the day ----------------------------------------------------------------------------------------------------------
// The website numbers its daily games by the player's own calendar day (day.js dayNumber), so on the same instant two
// players can be on different days. A day is refused only when it has not begun anywhere yet (UTC+14).
const dayIn = (timeZone, now = new Date()) => {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "numeric", day: "numeric" })
    .formatToParts(now).map((x) => [x.type, Number(x.value)]));
  return Math.floor((Date.UTC(p.year, p.month - 1, p.day) - P.EPOCH) / 864e5) + 1;
};
const latestDay = () => dayIn("Etc/GMT-14");

const PLAYABLE_MODES = ["normal", "one"]; // «Sin relieve» only takes the relief off the drawn map: nothing for an agent

/**
 * The games over one site (one language). The heavy views of the data are built once, on first use. `timeZone`: whose
 * calendar day is «today» when no day is given (undefined: this machine's, as the website uses the player's; the
 * Worker passes Europe/Madrid).
 */
export function createGames(site, { timeZone } = {}) {
  const today = () => (timeZone ? dayIn(timeZone) : P.dayNumber());
  let hexData = null, partData = null;

  async function world() {
    const [w, cities] = await Promise.all([site.data("world"), site.data("cities")]);
    return { prepared: prepareWorld(w, cities, {}), proj: mapProjection(w.country.projection), cities };
  }

  // What ext/game/index.js loadGameData() gives P.gameData.
  const hexGame = () => (hexData ||= (async () => {
    const [{ prepared: w, proj, cities }, lenses, speakNow] = await Promise.all([world(), site.lenses(), site.speak()]);
    const ids = P.LENS_IDS.filter((id) => lenses.has(id));
    const [, people, wonders, resources, infrastructure, battles, silos] = await Promise.all([site.lensValues(ids),
      ...["personajes", "wonders", "resources", "infrastructure", "batallas", "silos"].map((n) => site.data(n))]);
    const names = [...w.raw.counties, ...w.raw.states, ...cities].map((x) => x.name);
    speakNow();
    const g = P.gameData({ w, proj, lenses, names, cities, people: people.people, wonders: wonders.wonders, resources, infrastructure, battles, silos });
    return { g, w, proj, idx: await placeIndex(site), speakNow };
  })().catch((err) => { hexData = null; throw err; }));

  // What partidaPanel.js loadPartida() gives P.partidaData.
  const partida = () => (partData ||= (async () => {
    const [{ prepared: w }, lenses, speakNow] = await Promise.all([world(), site.lenses(), site.speak()]);
    const [, part, hab, wonders, resources, states, nation, best] = await Promise.all([site.lensValues(T.LENS_IDS.filter((id) => lenses.has(id))),
      ...["partida", "habitantes", "wonders", "resources", "states", "nation", "partida_mejor"].map((n) => site.data(n))]);
    speakNow();
    const data = T.partidaData({ w, part, people: hab.people, lenses, wonders: wonders.wonders, resources, states, nation: nation.nation.yields });
    data.best = best?.best || null;
    return { data, w, idx: await placeIndex(site), speakNow, states };
  })().catch((err) => { partData = null; throw err; }));

  const link = (hash) => `${site.base}/juego${hash}${site.lang === "en" ? "&lang=en" : ""}`;

  // --- «Adivina el hexágono» ---------------------------------------------------------------------------------------
  /** The answer of a game: the day's hex (P.dailyCell), or a seeded free game's (the pool shuffled with `seed`). */
  const answerOf = (g, o) => (o.day != null ? P.dailyCell(g.pool, o.day) : P.shuffled(g.pool, o.seed)[0]);

  function hexView(ctx, o, extra = {}) {
    const { g, w, proj, idx, speakNow } = ctx;
    speakNow();
    const cell = answerOf(g, o);
    const st = P.standing({ grid: w.grid, proj, cell, guesses: o.guesses, clues: o.clues });
    const list = P.buildClues(g, cell);
    const shown = list.slice(0, st.clues).map((c) => ({ title: c.title, facts: c.facts.map((f) => ({ label: f.label, value: f.value })) }));
    const at = (c) => proj.inverse(w.grid.cx(c), w.grid.cy(c));
    const guesses = o.guesses.map((c, k) => {
      const h = idx.hex(c);
      return { hex: c, municipality: h?.municipality, province: h?.province, km: Math.round(st.kms[k]),
        direction_to_answer: c === cell ? null : P.compass(at(c), at(cell)), square: P.square(st.kms[k]) };
    });
    const points = st.kms.length ? P.score(st) : null;
    const out = {
      game: "adivina_el_hexagono", token: encodeToken(o), ...(o.day != null ? { day: o.day } : { seed: o.seed }), mode: o.mode,
      guesses_left: P.MAX_GUESSES - o.guesses.length, clues_shown: st.clues, clues_total: P.CLUES.length,
      can_buy_clue: !st.over && M.canBuyClue(o.mode, o.clues), clues: shown, guesses, won: st.won, over: st.over,
      points_now: points, ...extra,
    };
    if (st.over) {
      const h = idx.hex(cell);
      out.answer = { hex: cell, lat: h.lat, lon: h.lon, municipality: h.municipality, main_towns: h.main_towns, province: h.province, community: h.community };
      out.points = P.score(st);
      if (o.day != null) {
        out.share_text = P.shareText({ day: o.day, kms: st.kms, won: st.won, clues: st.clues, url: link("#juego"), mode: o.mode });
      }
    }
    out.website = o.day != null && o.day === today()
      ? { url: link("#juego"), note: "Today's game on the website (the site plays only today's hex)." }
      : { url: link("#juego"), note: "The website plays only today's hex; this game is not playable there." };
    return out;
  }

  // --- «Tres ciudades» ---------------------------------------------------------------------------------------------
  const errText = (key) => {
    const s = t(`game.pt.err.${key}`);
    return s === `game.pt.err.${key}` ? key : s;
  };
  const tokenOf = (game) => `${T.encode(game)}@${game.turn}`;
  function openPartida(data, token) {
    const m = /^(.+?)(?:@(\d+))?$/.exec(String(token || "").trim());
    const r = T.decode(data, m[1], { ended: m[2] != null ? Number(m[2]) : T.TURNS });
    if (r.error) throw new Error(`that game code does not open: ${r.error}`);
    return r;
  }

  function partidaView(ctx, game, extra = {}) {
    const { data, idx, speakNow, states } = ctx;
    speakNow();
    const year = T.playYear(game);
    const sc = T.score(game);
    const hexBrief = (c) => {
      const h = idx.hex(c);
      return { hex: c, municipality: h?.municipality, province: h?.province, residents: data.popOf(c, year) };
    };
    const regionName = (code) => states.find((s) => s.community?.code === code)?.community?.name ?? null;
    const out = {
      game: "tres_ciudades", token: tokenOf(game), code: T.encode(game), mode: game.mode, ...(game.day ? { day: game.day } : {}),
      region: game.region ? { code: game.region, name: regionName(game.region) } : null,
      turn: Math.min(game.turn + 1, T.TURNS), turns: T.TURNS, year, over: game.over, governor: game.governor,
      score: { total: sc.total, unit: "‱ (ten-thousandths) of Spain's yields summed over the turns; the residents part is the square root of their ‱; «diminish», at or below 0, is what the diminishing returns take away; «vocation» is what the cities' vocations add once the game is over, 0 until then (in 1900, each hex's growth in ‱ from the first census to the last)", parts: round1(sc.parts),
        cities: sc.cities.map((c) => ({ name: c.name, total: Math.round(c.total) })),
        // The vocations as the cities stand (E765): the game's last turn settles them.
        ...(sc.vocation ? { vocations: { cities: sc.vocation.list, different: sc.vocation.distinct, share: sc.vocation.pct,
          [game.over ? "points" : "points_if_it_ended_now"]: Math.round(sc.vocation.points) } } : {}) },
      cities: game.cities.map((c, k) => {
        const best = T.frontier(game, k).map((x) => ({ x, gain: T.hexGain(game, x, k) })).sort((a, b) => b.gain - a.gain).slice(0, 5);
        return { city: k, name: c.name, hex: c.cell, founded_turn: c.founded + 1, hexes: c.cells.length, pick: game.picks[k] ?? null,
          default_pick: game.over ? null : T.defaultPick(game, k, new Set(game.picks.filter((p) => p != null))),
          best_border_hexes: game.over ? [] : best.map(({ x, gain }) => ({ ...hexBrief(x), gain_per_turn: +gain.toFixed(2) })) };
      }),
      wonders: T.wondersIn(data, T.territory(game)).map((wd) => wd.name),
      heritage_victory: T.heritageVictory(game),
      can: game.over ? [] : [
        game.cities.length < T.CITIES && !T.turnSpent(game) ? "found" : null,
        game.cities.length && !T.turnSpent(game) ? "pick" : null,
        !T.scoutTurnError(game) ? "explore" : null,
        !T.governError(game) ? "govern" : null, "end_turn",
      ].filter(Boolean),
      ...extra,
    };
    if (!game.over && game.cities.length < T.CITIES) {
      out.suggested_sites = Object.fromEntries(T.ADVISORS.map((s) => {
        const c = T.advisorSite(game, s, game.region);
        return [s, c >= 0 ? hexBrief(c) : null];
      }));
    }
    if (game.over) {
      const bench = N.benchmark(data, game);
      out.mark = { versus_best_found: bench ? +(sc.total / bench.total).toFixed(3) : null, best_total: bench?.total ?? null,
        sentence: N.notaSentence(game, bench, site.lang) };
      out.website = { url: link(`#juego=partida&partida=${T.encode(game)}`), note: "Opens this finished game on the website." };
    } else {
      out.website = { url: link("#juego=partida"), note: "A game under way is shared once it is over (a link plays every turn left by the default rule)." };
    }
    return out;
  }

  return {
    /** A new hex game: today's (or an earlier day's) puzzle, or a free game from an integer seed. */
    async hexStart({ day = null, seed = null, mode = "normal" } = {}) {
      if (!PLAYABLE_MODES.includes(mode)) throw new Error(`mode must be one of ${PLAYABLE_MODES.join(", ")}`);
      if (day != null && seed != null) throw new Error("give a day or a seed, not both");
      if (seed == null && day == null) day = today();
      const last = latestDay();
      if (day != null && (!Number.isInteger(day) || day < 1 || day > last)) throw new Error(`day must be a puzzle number from 1 to ${last}, the latest that has begun somewhere (today is ${today()} here): a later day is a puzzle nobody has played yet`);
      if (seed != null && !Number.isInteger(seed)) throw new Error("seed must be an integer");
      const ctx = await hexGame();
      return hexView(ctx, { v: 1, ...(day != null ? { day } : { seed }), mode, guesses: [], clues: 1 },
        { rules: `Find the 10 km hex the clues describe. ${P.MAX_GUESSES} guesses; within ${P.HIT_KM} km wins. Points: 100 within ${P.HIT_KM} km, falling to 0 at ${P.ZERO_KM} km, minus ${P.CLUE_COST} per clue after the first or per missed guess, whichever are more; a lost game scores at most ${P.LOST_MAX}. A miss opens the next clue${mode === "one" ? " (not in mode «one»: one clue only)" : ""}. Guess with a hex id, «lat,lon» or a municipality name.`,
          pool_size: ctx.g.pool.length });
    },
    /** Shows the next clue, at its cost. */
    async hexClue({ token }) {
      const o = decodeToken(token), ctx = await hexGame();
      const st = P.standing({ grid: ctx.w.grid, proj: ctx.proj, cell: answerOf(ctx.g, o), guesses: o.guesses, clues: o.clues });
      if (st.over) throw new Error("the game is over");
      if (!M.canBuyClue(o.mode, o.clues)) throw new Error(o.mode === "one" ? "mode «one» has one clue only" : "every clue is shown");
      return hexView(ctx, { ...o, clues: o.clues + 1 });
    },
    /** A guess: a hex id, «lat,lon» or a municipality (its main town's hex). */
    async hexGuess({ token, guess }) {
      const o = decodeToken(token), ctx = await hexGame();
      const cell = answerOf(ctx.g, o);
      const before = P.standing({ grid: ctx.w.grid, proj: ctx.proj, cell, guesses: o.guesses, clues: o.clues });
      if (before.over) throw new Error("the game is over");
      const { hex, place: p } = hexOf(ctx.idx, guess);
      const guesses = [...o.guesses, hex];
      const after = P.standing({ grid: ctx.w.grid, proj: ctx.proj, cell, guesses, clues: o.clues });
      const clues = M.cluesAfterGuess(o.mode, o.clues, guesses.length, after.won);
      return hexView(ctx, { ...o, guesses, clues }, { guessed: { as: p.level === "hex" ? `hex ${hex}` : `${p.name} (${p.province}), its main town's hex ${hex}` },
        ...(p.alternatives?.length ? { other_places_with_that_name: p.alternatives } : {}) });
    },
    async hexState({ token }) { return hexView(await hexGame(), decodeToken(token)); },

    /** A new «Tres ciudades»: the daily game (today's or an earlier day's community) or a free game in all of Spain. */
    async partidaStart({ mode = "daily", day = null } = {}) {
      const ctx = await partida();
      if (mode === "daily") {
        day ??= today();
        const last = latestDay();
        if (!Number.isInteger(day) || day < 1 || day > last) throw new Error(`day must be from 1 to ${last}, the latest that has begun somewhere (today is ${today()} here)`);
      } else if (mode !== "free") throw new Error("mode must be daily or free");
      const game = T.newGame(ctx.data, mode, mode === "daily" ? day : null);
      return partidaView(ctx, game, { rules: `Found ${T.CITIES} cities on the real map and grow them for ${T.TURNS} turns, the Padrón years ${T.FIRST_YEAR}-${T.yearOf(T.TURNS - 1)}. Each turn every city takes one border hex (your pick, else the one with the most heritage) and scores its Food, Production, Science and Culture workers in ten-thousandths of Spain's, the square root of its residents' ten-thousandths, plus ${T.ENTORNO_PCT} % per river, coast or wonder beside it. Diminishing returns: a hex's four yields together count in full up to ${T.DIMINISH.at} ten-thousandths of Spain's and as ${T.DIMINISH.at}·(x/${T.DIMINISH.at})^${T.DIMINISH.power} above, and a hex touching the territory of another of your cities counts ${T.DIMINISH.near} of its yields, surroundings and trades; the part «diminish» is what they take away. Vocations: when the game ends each city's vocation is the yield (food, production, science or culture) its territory holds the largest share of, out of the day's community's total (Spain's in the free game); three cities with three different vocations add ${100 * T.VOCATION.three} % of the points, two different ones ${100 * T.VOCATION.two} %, a single one nothing (score.vocations says how they stand; no border hex's gain_per_turn counts it). In the daily game the cities never grow out of the community of the day. Wonders of ${T.VICTORY_CLASSES} of the 4 classes win a Heritage victory (in the daily game, of every class the community has when it has fewer: see heritage_victory.need). The scout reveals hexes but uses the turn, except before the first city; an advisor can govern the rest of the game. Moves: found, pick, explore, govern, end_turn.` });
    },
    async partidaState({ token }) {
      const ctx = await partida();
      const r = openPartida(ctx.data, token);
      return partidaView(ctx, r.game, r.warning ? { warning: r.warning } : {});
    },
    /**
     * Moves in order, stopping at the first one the rules refuse: {found: hex}, {pick: {city, hex}}, {explore: hex},
     * {govern: advisor}, {end_turn: true}. A hex can be a hex id, «lat,lon» or a municipality.
     */
    async partidaPlay({ token, moves }) {
      const ctx = await partida();
      const { game } = openPartida(ctx.data, token);
      ctx.speakNow();
      const at = (q) => hexOf(ctx.idx, q).hex;
      const done = [];
      for (const mv of moves) {
        let err;
        if (mv.found != null) err = T.found(game, at(mv.found));
        else if (mv.pick) err = T.pick(game, mv.pick.city, at(mv.pick.hex));
        else if (mv.explore != null) err = T.explore(game, at(mv.explore));
        else if (mv.govern) err = T.govern(game, mv.govern);
        else if (mv.end_turn) err = T.endTurn(game);
        else err = "unknown move";
        if (err) return partidaView(ctx, game, { applied: done, refused: { move: mv, why: errText(err) } });
        done.push(mv);
      }
      return partidaView(ctx, game, { applied: done });
    },

    /** The website's link for a game token (or today's games when none is given). */
    async gameLink({ token = null } = {}) {
      if (!token) return { hex_game: link("#juego"), requests: link("#juego=encargo"), tres_ciudades: link("#juego=partida"), camino: link("#juego=camino") };
      if (String(token).startsWith("hx1.")) return (await this.hexState({ token })).website;
      return (await this.partidaState({ token })).website;
    },
  };
}

const round1 = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, Math.round(v * 10) / 10]));
