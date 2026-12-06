import { test } from "node:test";
import assert from "node:assert/strict";
import { sites } from "./helpers.js";
import { createGames, decodeToken, encodeToken } from "../src/games.js";
import { dayNumber } from "../../web/js/ext/game/puzzle.js";

const G = createGames(sites("es"));
const E = createGames(sites("en"));

test("tokens round-trip and refuse what is not one", () => {
  const o = { v: 1, day: 3, mode: "normal", guesses: [1, 2], clues: 2 };
  assert.deepEqual(decodeToken(encodeToken(o)), o);
  assert.throws(() => decodeToken("P2-x"), /hx1/);
  // A token is input: every field is checked, and only the known ones come back.
  const bad = (o) => assert.throws(() => decodeToken(encodeToken(o)), /damaged/);
  bad({ ...o, clues: 99 });
  bad({ ...o, clues: 0 });
  bad({ ...o, guesses: Array(7).fill(1) });
  bad({ ...o, guesses: [-1] });
  bad({ ...o, mode: "x" });
  bad({ ...o, seed: 4 });
  bad({ v: 1, mode: "normal", guesses: [], clues: 1 });
  assert.throws(() => decodeToken("hx1.bm90IGpzb24"), /damaged/);
  assert.throws(() => decodeToken(`hx1.${"A".repeat(3000)}`), /not a hex game token/);
  assert.deepEqual(decodeToken(encodeToken({ ...o, extra: "x" })), o);
});

test("«today» is a calendar day of a time zone; a day is refused only before it begins anywhere", async () => {
  const madrid = createGames(sites("es"), { timeZone: "Europe/Madrid" });
  const day = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" }).format(new Date());
  const n = Math.floor((Date.parse(`${day}T00:00:00Z`) - Date.UTC(2026, 10, 27)) / 864e5) + 1;
  const s = await madrid.partidaStart({ mode: "daily" });
  assert.equal(s.day, n);
  const kiritimati = new Intl.DateTimeFormat("en-CA", { timeZone: "Pacific/Kiritimati" }).format(new Date());
  const last = Math.floor((Date.parse(`${kiritimati}T00:00:00Z`) - Date.UTC(2026, 10, 27)) / 864e5) + 1;
  assert.equal((await madrid.partidaStart({ mode: "daily", day: last })).day, last);
  await assert.rejects(madrid.partidaStart({ mode: "daily", day: last + 1 }), /nobody|latest that has begun/);
});

test("day 1 is the website's day 1 (Guadix), and guessing it wins", async () => {
  let s = await G.hexStart({ day: 1 });
  assert.equal(s.clues.length, 1);
  assert.equal(s.guesses_left, 6);
  s = await G.hexGuess({ token: s.token, guess: "16283" }); // tests/test_game_js.py pins day 1's hex
  assert.equal(s.won, true);
  assert.equal(s.over, true);
  assert.equal(s.points, 100);
  assert.equal(s.answer.municipality, "Guadix");
  assert.match(s.share_text, /n\.º 1 · 1\/6 · 100 puntos/);
  await assert.rejects(G.hexGuess({ token: s.token, guess: "Madrid" }), /over/);
});

test("a miss gives distance, direction and the next clue; clues cost points", async () => {
  let s = await G.hexStart({ day: 1 });
  s = await G.hexGuess({ token: s.token, guess: "Lugo" });
  assert.equal(s.guesses[0].municipality, "Lugo");
  assert.ok(s.guesses[0].km > 500);
  assert.equal(s.guesses[0].direction_to_answer, "se"); // Guadix lies south-east of Lugo
  assert.equal(s.clues_shown, 2);
  s = await G.hexClue({ token: s.token });
  assert.equal(s.clues_shown, 3);
  s = await G.hexGuess({ token: s.token, guess: "37.3,-3.14" });
  assert.equal(s.won, true);
  assert.equal(s.points, 80); // 100, less 10 for each clue after the first
});

test("in mode «one» a miss opens no clue and still costs its points (E721)", async () => {
  let s = await G.hexStart({ day: 1, mode: "one" });
  assert.match(s.rules, /per missed guess/);
  s = await G.hexGuess({ token: s.token, guess: "Lugo" });
  assert.equal(s.clues_shown, 1);
  s = await G.hexGuess({ token: s.token, guess: "16283" });
  assert.equal(s.won, true);
  assert.equal(s.points, 90);
  assert.match(s.share_text, /Una pista · 2\/6 · 90 puntos/);
});

test("seeds are reproducible, future days refused, mode one has one clue", async () => {
  const a = await G.hexStart({ seed: 99 }), b = await G.hexStart({ seed: 99 });
  assert.deepEqual(a.clues, b.clues);
  await assert.rejects(G.hexStart({ day: dayNumber() + 3 }), /nobody has played yet/);
  const one = await E.hexStart({ seed: 5, mode: "one" });
  assert.equal(one.clues[0].title, "Where it is");
  assert.equal(one.can_buy_clue, false);
  await assert.rejects(E.hexClue({ token: one.token }), /one clue/);
  const g = await E.hexGuess({ token: one.token, guess: "Madrid" });
  assert.equal(g.clues_shown, 1);
});

test("«Tres ciudades»: found, refuse, govern, and the finished game opens on the website", async () => {
  let p = await G.partidaStart({ mode: "daily", day: 5 });
  assert.equal(p.region.name, "Comunidad Foral de Navarra");
  assert.deepEqual(p.can, ["found", "explore", "end_turn"]);
  p = await G.partidaPlay({ token: p.token, moves: [{ found: "Madrid" }] });
  assert.match(p.refused.why, /comunidad del día/);
  p = await G.partidaPlay({ token: p.token, moves: [{ found: p.suggested_sites.economy.hex }, { end_turn: true }] });
  assert.equal(p.cities.length, 1);
  assert.equal(p.turn, 2);
  const border = p.cities[0].best_border_hexes[0].hex;
  p = await G.partidaPlay({ token: p.token, moves: [{ pick: { city: 0, hex: border } }, { govern: "economy" }] });
  assert.equal(p.over, true);
  assert.ok(p.score.total > 0);
  assert.ok(p.mark.versus_best_found > 0 && p.mark.versus_best_found <= 1);
  assert.match(p.website.url, /\/juego#juego=partida&partida=P\d+-/);
  const again = await G.partidaState({ token: p.code });
  assert.equal(again.score.total, p.score.total);
  await assert.rejects(G.partidaState({ token: "nonsense" }), /does not open/);
});

test("«Tres ciudades»: the vocations stand in the score while the game is on and add their share at its end", async () => {
  let p = await G.partidaStart({ mode: "daily", day: 5 });
  assert.match(p.rules, /Vocations: .*three different vocations add 20 % of the points, two different ones 3 %/);
  assert.match(p.code, /^P6-/);
  // Each advisor's site as the game stands: the one before may have taken the next one's first choice.
  for (const style of ["economy", "land", "culture"]) p = await G.partidaPlay({ token: p.token, moves: [{ found: p.suggested_sites[style].hex }] });
  p = await G.partidaPlay({ token: p.token, moves: [{ end_turn: true }] });
  const yields = ["food", "production", "science", "culture"];
  const on = p.score.vocations;
  assert.equal(on.cities.length, 3);
  assert.ok(on.cities.every((v) => yields.includes(v)));
  assert.equal(on.different, new Set(on.cities).size);
  assert.equal(on.share, { 1: 0, 2: 0.03, 3: 0.2 }[on.different]);
  assert.equal(p.score.parts.vocation, 0); // nothing scores until the last turn settles them
  const sum = (parts) => Object.entries(parts).reduce((a, [k, v]) => a + (k === "vocation" ? 0 : v), 0);
  assert.ok(Math.abs(on.points_if_it_ended_now - on.share * sum(p.score.parts)) <= 1);
  assert.equal("points" in on, false);
  p = await G.partidaPlay({ token: p.token, moves: Array.from({ length: 9 }, () => ({ end_turn: true })) });
  assert.equal(p.over, true);
  const end = p.score.vocations;
  assert.ok(Math.abs(end.points - end.share * sum(p.score.parts)) <= 1);
  assert.ok(Math.abs(p.score.parts.vocation - end.points) <= 1);
  assert.ok(Math.abs(p.score.total - sum(p.score.parts) * (1 + end.share)) <= 1);
  assert.equal("points_if_it_ended_now" in end, false);
  // The same moves as a P5 code: its own rules, no vocations, no mark against today's reference.
  const old = await G.partidaState({ token: p.code.replace(/^P6/, "P5") });
  assert.equal(old.score.vocations, undefined);
  assert.equal(old.score.parts.vocation, 0);
  assert.ok(Math.abs(old.score.total - sum(p.score.parts)) <= 1);
  assert.equal(old.mark.versus_best_found, null);
  assert.match(old.code, /^P5-/);
});

test("game_link without a token lists every game", async () => {
  const l = await G.gameLink();
  assert.match(l.tres_ciudades, /\/juego#juego=partida$/);
  assert.match((await E.gameLink()).hex_game, /&lang=en$/);
});
