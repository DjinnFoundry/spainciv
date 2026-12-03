// The «Tres ciudades» / "Three cities" tab of the game dock: the mode, the turn bar, the preview of a site, the city
// cards with their yields, wonders and resources, the log, the advisors' lines on a founding, the hand-over to an
// advisor, the end with its score, the advisors' own games, share text and card, and a shared game opened from a
// link. It also draws the game on the map: one overlay (z 110) whose Path2D outlines are built again only when the
// game, the previewed hex or the hatched game changes (DECISIONS A130, A213; no static layer, so a drag keeps
// repainting only its strips, A18, A26). It frames the day's community, a new city and a shared
// game in the view, and tells the map's tooltip what a click does while the tab takes the clicks.
// The model is partida.js; ext/game/index.js imports this module the first time the tab opens.
import { country } from "../../app/country.js";
import { FLY_SCALE, creditsBelowTopBar, phoneCover } from "../../app/flyToCells.js";
import { copyText, downloadCanvas } from "../../app/share.js";
import { approx } from "../../approx.js";
import { esc, int } from "../../format.js";
import { t } from "../../i18n.js";
import { setClickHint } from "../../ui/tooltip.js";
import { fileOf, hasVoice, parts as voiceParts } from "../advisors/core/voice.js";
import * as P from "./partida.js";
import { partidaCard } from "./partidaCard.js";
import * as stored from "../../gameStore.js";

const Z = 110; // with the hex game's marks: over the city banners
const { COLORS, ADVISORS } = P;
const RIVAL = "#d8d2c4";
const LABEL_PX = 22; // a border hex's points are written on it once it is this many css px across
const CITY_SCALE = 4; // css px per km a city is framed at, founded or selected: hexes wide enough for those points
const NAMES = 4; // a resource line names this many, then says how many more
// The resources a city card lists, with the lens each one opens.
const RES_LENSES = Object.freeze({ heritage: "heritage", museums: "museums", castles: "castles", fiestas: "fiestas", mw: "renewables_mw",
  crops: "crops", food: "food" });

// A screen without hover (a phone): the rules say tap and tap again (as the request tab does, E247).
const touchFirst = () => globalThis.matchMedia?.("(hover: none)").matches ?? false;
const loadSaved = () => stored.loadSaved("partida");
const save = (change) => stored.save({ ...loadSaved(), ...change }, "partida");

/** The data, the first time the tab opens: partida.json, habitantes.json, wonders.json and the values of the lenses
 *  the game reads (P.LENS_IDS, some in files of their own); the rest is already loaded. */
export async function loadPartida(app, w) {
  const [part, hab, wonders, values] = await Promise.all([...["partida", "habitantes", "wonders"].map((n) => app.loadData(n)),
    app.lensValues(P.LENS_IDS.filter((id) => app.lensById.has(id)))]);
  if (!part || !hab || values.some((v) => !v)) return null;
  const nation = app.data.nation?.nation || app.data.nation;
  return P.partidaData({ w, part, people: hab.people, lenses: app.lensById, wonders: wonders?.wonders || [], resources: app.data.resources,
    states: app.data.states, nation: nation.yields });
}

/**
 * The tab's controller for day `day`. opts: {shareUrl(hashValue, extra)}. Returns {render(el), click(cell, ev) →
 * handled?, hover(cell), open(code) (a code from a link), enter(el), leave()}.
 */
export function partidaTab(app, data, { shareUrl }, day) {
  const lang = country().lang;
  const saved = loadSaved();
  let mode = saved.mode === "free" ? "free" : "daily";
  let notice = "";
  const games = { daily: resume(saved.daily, "daily"), free: resume(saved.free, "free") };
  let challenge = null; // a daily game of another day, from a link: not kept, not in the stats
  let shared = null; // a free game from a link, shown as it ended
  let rival = null; // {game, score}: the sharer's daily game, shown beside one's own of the same day once it is over
  let ghostKey = null; // the advisor whose game is drawn hatched instead of the rival's (A213)
  let framed = null; // the game the view was last framed for
  let selected = -1, preview = -1, pending = -1;
  let voices = []; // the advisors' lines on the player's last founding
  let el = null, offOverlay = null, offHint = null, mark = null, version = 0, paths = null, pathsAt = -1;
  const lineDocs = new Map(); // advisor key → Promise<consejeros doc | null>

  // The saved game; one saved on other data is played again on today's, and the panel says so (as for a link).
  function resume(entry, m) {
    const r = P.resumeGame(data, entry, m, day);
    if (r.warning && m === mode) notice = t("game.pt.code.data");
    return r.game;
  }
  const game = () => shared || challenge || games[mode];
  const playing = () => !shared && !game().over;
  const counts = () => !shared && !challenge && mode === "daily";
  const shownRival = (g) => (P.rivalShown(g, rival) ? rival : null);
  // The advisors' games beside one's own finished game, never beside a shared one.
  const advisorGames = (g) => (shared ? [] : P.advisorGames(g));
  // The game drawn hatched: the advisor's toggled on, else the passed rival's.
  const ghost = (g) => P.ghostGame(advisorGames(g), ghostKey, shownRival(g));

  function persist() {
    const g = game();
    if (shared || challenge) return;
    const entry = { code: P.encode(g), ended: g.turn, ...(mode === "daily" ? { day } : {}) };
    save({ [mode]: entry, mode });
  }
  function changed() {
    version++;
    app.requestDraw();
  }

  // --- the map ------------------------------------------------------------------------------------------------------
  const grid = data.grid;
  // Each hex edge of `cells` that does not face another of them, into `path` (map km).
  function outline(path, cells) {
    const set = cells instanceof Set ? cells : new Set(cells);
    for (const c of set) {
      const x = grid.cx(c), y = grid.cy(c);
      for (let d = 0; d < 6; d++) {
        if (set.has(grid.neighbour(c, d))) continue;
        const [ax, ay] = grid.corners[d], [bx, by] = grid.corners[(d + 1) % 6];
        path.moveTo(x + ax, y + ay);
        path.lineTo(x + bx, y + by);
      }
    }
    return path;
  }
  function hexes(path, cells, f = 1) {
    for (const c of cells) {
      const x = grid.cx(c), y = grid.cy(c);
      path.moveTo(x + grid.corners[0][0] * f, y + grid.corners[0][1] * f);
      for (let k = 1; k < 6; k++) path.lineTo(x + grid.corners[k][0] * f, y + grid.corners[k][1] * f);
      path.closePath();
    }
    return path;
  }
  function build() {
    const g = game();
    const cities = g.cities.map((c) => ({ fill: hexes(new Path2D(), c.cells), edge: outline(new Path2D(), c.cells) }));
    const border = !g.over && selected >= 0 ? P.frontier(g, selected) : [];
    const front = border.length ? hexes(new Path2D(), border, 0.9) : null;
    const year = P.playYear(g);
    const labels = border.map((cell) => ({ cell, text: P.myriadText(P.hexPoints(data, cell, year), lang) }));
    const next = g.over || shared ? [] : P.growth(g).filter((x) => x.cell >= 0);
    const ring = preview >= 0 && selected < 0 && playing() && !P.foundError(g, preview) ? outline(new Path2D(), P.ring(g, preview)) : null;
    const gh = ghost(g), rv = gh && [...P.territory(gh)];
    return { cities, front, labels, next, ring, rival: rv && { fill: hexes(new Path2D(), rv), edge: outline(new Path2D(), rv) } };
  }
  let hatch = null;
  function hatchPattern(ctx) {
    if (hatch) return hatch;
    const c = document.createElement("canvas");
    c.width = c.height = 10;
    const x = c.getContext("2d");
    x.strokeStyle = RIVAL;
    x.lineWidth = 2;
    x.beginPath();
    x.moveTo(0, 10);
    x.lineTo(10, 0);
    x.stroke();
    hatch = ctx.createPattern(c, "repeat");
    return hatch;
  }
  const overlay = {
    id: "game-partida", z: Z,
    draw(ctx, cam) {
      if (pathsAt !== version) [paths, pathsAt] = [build(), version];
      const s = cam.scale;
      ctx.save();
      ctx.lineJoin = "round";
      if (paths.rival) {
        const pat = hatchPattern(ctx);
        pat.setTransform?.(new DOMMatrix().scale(1 / s));
        ctx.fillStyle = pat;
        ctx.globalAlpha = 0.8;
        ctx.fill(paths.rival.fill);
        ctx.globalAlpha = 1;
        ctx.setLineDash([5 / s, 4 / s]);
        ctx.strokeStyle = RIVAL;
        ctx.lineWidth = 2 / s;
        ctx.stroke(paths.rival.edge);
        ctx.setLineDash([]);
      }
      paths.cities.forEach((p, k) => {
        ctx.fillStyle = COLORS[k];
        ctx.globalAlpha = 0.38;
        ctx.fill(p.fill);
        ctx.globalAlpha = 1;
        ctx.strokeStyle = "rgba(20,14,4,.85)";
        ctx.lineWidth = 4 / s;
        ctx.stroke(p.edge);
        ctx.strokeStyle = COLORS[k];
        ctx.lineWidth = (k === selected ? 3 : 2) / s;
        ctx.stroke(p.edge);
      });
      if (paths.front) {
        ctx.setLineDash([4 / s, 3 / s]);
        ctx.strokeStyle = COLORS[selected];
        ctx.lineWidth = 1.5 / s;
        ctx.stroke(paths.front);
        ctx.setLineDash([]);
      }
      // The hex each city takes at the turn's end: a dot, ringed when the player picked it.
      for (const { k, cell, picked } of paths.next) {
        const x = grid.cx(cell), y = grid.cy(cell), r = Math.max(grid.R * 0.28, 3 / s);
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fillStyle = COLORS[k];
        ctx.fill();
        ctx.lineWidth = (picked ? 2.5 : 1.2) / s;
        ctx.strokeStyle = picked ? "#fff8e6" : "rgba(20,14,4,.9)";
        ctx.stroke();
      }
      // The points each border hex would add every turn, once the hexes are wide enough to hold them.
      if (paths.labels.length && 2 * grid.R * s >= LABEL_PX) {
        const px = 11 / s;
        ctx.font = `600 ${px}px system-ui, sans-serif`;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.lineWidth = 3 / s;
        ctx.strokeStyle = "rgba(20,14,4,.9)";
        ctx.fillStyle = "#fff8e6";
        for (const { cell, text } of paths.labels) {
          const x = grid.cx(cell), y = grid.cy(cell) - grid.R * 0.45;
          ctx.strokeText(text, x, y);
          ctx.fillText(text, x, y);
        }
      }
      if (paths.ring) {
        ctx.setLineDash([6 / s, 4 / s]);
        ctx.strokeStyle = "rgba(20,14,4,.85)";
        ctx.lineWidth = 4 / s;
        ctx.stroke(paths.ring);
        ctx.strokeStyle = "#fff1c4";
        ctx.lineWidth = 2 / s;
        ctx.stroke(paths.ring);
        ctx.setLineDash([]);
      }
      ctx.restore();
    },
  };

  // The day's community, the rest dimmed (the app caches the highlight's geometry).
  function highlight() {
    const g = game();
    if (g.mode !== "daily" || shared) {
      if (mark && app.state.highlight === mark) app.setHighlight(null);
      mark = null;
      return;
    }
    if (mark?.region !== g.region) {
      const states = new Set(app.data.states.flatMap((s, i) => (s.community?.code === g.region ? [i] : [])));
      mark = { states, dimOthers: true, region: g.region };
    }
    app.setHighlight(mark);
  }
  const regionName = (code) => app.data.states.find((s) => s.community?.code === code)?.community?.name || "";

  // Bring `target` ({cells} or {states}) into the visible area, zooming in to `scale` at most (never out of a closer
  // view), clear of the bottom sheet and the lens legend on a phone.
  function frame(target, scale = FLY_SCALE) {
    const b = app.highlightBounds?.(target);
    if (!b) return;
    const phone = globalThis.matchMedia?.("(max-width: 700px)").matches;
    const pads = phone ? phoneCover(app) : { padTop: 24 + creditsBelowTopBar(app) };
    app.fitBounds(b.x0, b.y0, b.x1, b.y1, { ...pads, maxScale: Math.max(app.cam.scale, scale) });
  }
  // Once per game shown: its territories (a shared game, a game under way), else the day's community.
  function frameGame() {
    const g = game();
    if (framed === g) return;
    framed = g;
    const cells = P.territory(g);
    if (shownRival(g)) for (const c of P.territory(rival.game)) cells.add(c);
    if (cells.size) frame({ cells });
    else if (g.mode === "daily" && mark) frame(mark);
  }

  // --- moves -------------------------------------------------------------------------------------------------------
  function reveal(cells) {
    if (cells.length) app.emit("reveal", { cells });
  }

  function click(cell, ev = {}) {
    if (!el) return false;
    const g = game();
    if (!playing()) return false; // a finished or shared game lets the map open its panels
    const touch = ev.pointerType === "touch" || ev.pointerType === "pen";
    const k = g.held.get(cell);
    if (selected >= 0 && P.frontier(g, selected).includes(cell)) {
      const err = P.pick(g, selected, cell);
      if (err) app.ui.toast(t(`game.pt.err.${err}`));
      preview = -1; // the preview shows the city's pick now
      after();
      if (touch) el?.querySelector(".pt-preview")?.scrollIntoView?.({ block: "nearest" });
      return true;
    }
    if (k != null) {
      select(selected === k ? -1 : k);
      return true;
    }
    if (g.cities.length >= P.CITIES) {
      app.ui.toast(t(selected >= 0 ? "game.pt.err.notFrontier" : "game.pt.err.pickCity"));
      return true;
    }
    const err = P.foundError(g, cell);
    if (err) {
      pending = -1;
      app.ui.toast(t(`game.pt.err.${err}`));
      return true;
    }
    if (touch && pending !== cell) { // first tap: the preview (E247); a second tap on the same hex founds
      pending = cell;
      setPreview(cell);
      // On a phone the sheet keeps its scroll: bring the preview, with its «tap again», into view.
      el.querySelector(".pt-preview")?.scrollIntoView?.({ block: "nearest" });
      return true;
    }
    pending = -1;
    P.found(g, cell);
    selected = -1;
    preview = -1;
    reveal(g.cities.at(-1).cells);
    frame({ cells: new Set(g.cities.at(-1).cells) }, CITY_SCALE);
    advise(g, g.cities.length - 1);
    after();
    el?.querySelector(".pt-city:last-of-type")?.scrollIntoView?.({ block: "start" }); // its heading, under the turn bar
    return true;
  }
  // Select city k (-1: none) to choose where it grows; its territory and border come into view, close enough for the
  // border's points.
  function select(k) {
    selected = k;
    preview = -1;
    if (k >= 0) frame({ cells: new Set([...game().cities[k].cells, ...P.frontier(game(), k)]) }, CITY_SCALE);
    after(false);
  }

  function endTurn() {
    const g = game();
    if (!playing()) return;
    const before = g.log.length;
    P.endTurn(g);
    reveal(g.log.slice(before).map((e) => e.cell));
    selected = -1;
    if (g.over) finish(g);
    after();
    el?.querySelector(g.over ? ".pt-end" : ".pt-turn")?.scrollIntoView?.({ block: "nearest" });
  }

  // «Que gobierne un consejero»: advisor `key` plays the rest of the game at once (E514). The advisors' lines stay
  // those of the player's own founding: the advisor's foundings were not the player's choice. The view takes in the
  // whole game.
  function govern(key) {
    const g = game();
    if (!playing() || P.governError(g)) return;
    const before = g.log.length, had = g.cities.length;
    P.govern(g, key);
    reveal([...g.cities.slice(had).flatMap((c) => c.cells), ...g.log.slice(before).map((e) => e.cell)]);
    selected = preview = pending = -1;
    finish(g);
    after();
    frame({ cells: P.territory(g) });
    el?.querySelector(".pt-end")?.scrollIntoView?.({ block: "nearest" });
  }

  function finish(g) {
    if (!counts()) return;
    const s = loadSaved();
    save({ stats: P.recordResult(s.stats, day, P.heritageVictory(data, P.territory(g)).won, !!g.governor) });
  }

  function after(store = true) {
    if (store) persist();
    changed();
    render();
  }

  function setPreview(cell) {
    if (cell === preview) return;
    preview = cell;
    changed();
    const box = el?.querySelector(".pt-preview");
    if (box) box.innerHTML = previewHtml();
    wireLensButtons(box);
  }

  function hover(cell) {
    if (!el || pending >= 0) return;
    const g = game();
    const canFound = selected < 0 && g.cities.length < P.CITIES && data.isLand(cell) && !g.held.has(cell);
    const border = selected >= 0 && P.frontier(g, selected).includes(cell);
    setPreview(playing() && (canFound || border) ? cell : -1);
  }

  // What a click on `cell` does while the tab takes the clicks, for the map's tooltip: null keeps the map's own line
  // (a finished or shared game lets the map open its panels).
  function clickHint(cell) {
    const g = game();
    if (!el || !playing()) return null;
    const k = g.held.get(cell);
    if (selected >= 0 && P.frontier(g, selected).includes(cell)) return t("game.pt.tip.pick", { name: g.cities[selected].name });
    if (k != null) return t("game.pt.tip.select", { name: g.cities[k].name });
    return P.foundError(g, cell) ? "" : t("game.pt.tip.found");
  }

  // The advisors' lines on the player's founding of city k: each of the five says its first line about the city's
  // place that it did not say about an earlier city (P.foundingVoices).
  async function advise(g, k) {
    const city = g.cities[k];
    voices = [];
    const keys = ADVISORS.filter(hasVoice);
    const docs = await Promise.all(keys.map((key) => {
      if (!lineDocs.has(key)) lineDocs.set(key, app.loadData(fileOf(key)).catch(() => null));
      return lineDocs.get(key);
    }));
    if (game() !== g || g.cities[k] !== city) return;
    const sources = new Map((app.data.sources || []).map((s) => [s.id, s]));
    voices = P.foundingVoices(keys.map((key, i) => ({ key, doc: docs[i] })), g.cities.slice(0, k + 1), data.stateOf)
      .filter((v) => v.k === k)
      .map(({ key, doc, line }) => {
        const chars = new Map(doc.characters.map((x) => [x.id, x]));
        return { key, k, city: city.name, ...voiceParts(line, chars.get(line.character), lang, sources.get(line.source)) };
      });
    render();
  }

  // --- the panel ----------------------------------------------------------------------------------------------------
  const chip = (key, x, est) => `<span class="pt-chip pt-${key}" title="${esc(t(`game.pt.part.${key}`))}">${P.EMOJI[key]} ${esc(t(`game.pt.part.${key}`))}
    <b>${esc(P.myriadText(x, lang))} ‱</b>${est ? ` <span class="pt-est">${esc(t("game.pt.estimado"))}</span>` : ""}</span>`;

  // What a set of hexes holds this year: the yields and residents in ‱, the wonders, the resources.
  function bodyHtml(cells, year, { perHex = false } = {}) {
    const y = P.territoryYields(data, cells, year);
    const chips = P.YIELDS.map((k) => chip(k, P.perMyriad(y[k], data.nation[k]), y.modelled[k] > 0)).join("")
      + chip("people", P.perMyriad(y.people, data.spainPop(year)), false);
    const set = new Set(cells), wonders = P.wondersIn(data, set), res = P.resourcesIn(data, cells);
    const byClass = P.CLASSES.map((cls) => [cls, wonders.filter((wd) => wd.rule === cls)]).filter(([, l]) => l.length);
    const pat = perHex ? `<p class="pt-pat muted">${esc(t("game.pt.patrimonio"))}: ${cells.map((c) => `<span title="${esc(data.nameOf(c))}">${data.patrimonio(c)}</span>`).join(" · ")}</p>` : "";
    return `<div class="pt-chips">${chips}</div>
      ${pat}
      ${byClass.length ? `<ul class="pt-wonders">${byClass.map(([cls, l]) => `<li><b>${esc(t(`game.pt.class.${cls}`))}</b> ${esc(l.map((wd) => wd.name).join(" · "))}</li>`).join("")}</ul>` : ""}
      ${resHtml(res)}`;
  }

  function resHtml(res) {
    const rows = [];
    const lensBtn = (key) => (app.lensById.has(RES_LENSES[key]) ? `<button type="button" class="adv-mini pt-lens" data-lens="${esc(RES_LENSES[key])}">${esc(t("game.pt.lens"))}</button>` : "");
    const list = (names) => (names.length > NAMES ? [...names.slice(0, NAMES), t("game.pt.more", { n: names.length - NAMES })] : names).join(" · ");
    const named = (key, r) => r.n && rows.push(`<li><span>${esc(t(`game.pt.res.${key}`, { n: r.n }))}${r.names.length ? `: ${esc(list(r.names))}` : ""}</span>${lensBtn(key)}</li>`);
    if (res.heritage) rows.push(`<li><span>${esc(t("game.pt.res.heritage", { n: res.heritage }))}</span>${lensBtn("heritage")}</li>`);
    named("castles", res.castles);
    named("museums", res.museums);
    named("fiestas", res.fiestas);
    named("food", res.food);
    if (res.mw > 0) rows.push(`<li><span>${esc(t("game.pt.res.mw", { n: approx(res.mw, lang) }))}</span>${lensBtn("mw")}</li>`);
    if (res.crops.length) rows.push(`<li><span>${esc(t("game.pt.res.crops", { list: res.crops.join(" · ") }))} ${res.cropsNote ? `<span class="muted" title="${esc(res.cropsNote)}">${esc(res.cropsNote.split(":")[0])}</span>` : ""}</span>${lensBtn("crops")}</li>`);
    if (res.items.length) rows.push(`<li><span>${esc(t("game.pt.res.items", { list: list(res.items.map((it) => `${data.types.get(it.type)?.emoji || ""} ${it.name}`)) }))}</span></li>`);
    return rows.length ? `<ul class="pt-res">${rows.join("")}</ul>` : "";
  }

  // With a city selected: the border hex under the pointer, else the one the city takes now (its pick or default).
  function growHtml(g) {
    const next = P.growth(g).find((x) => x.k === selected);
    const cell = preview >= 0 ? preview : next?.cell ?? -1;
    if (cell < 0) return "";
    const city = g.cities[selected].name, name = data.nameOf(cell);
    const head = cell === next?.cell && !next.picked ? t("game.pt.growDefault", { city, name }) : t("game.pt.growPreview", { city, name });
    return `<h4>${esc(head)}</h4><p>${esc(P.growthSentence(g, cell, lang))}</p>
      ${bodyHtml([cell], P.playYear(g), { perHex: true })}`;
  }

  function previewHtml() {
    const g = game();
    if (!playing()) return "";
    if (selected >= 0) return growHtml(g);
    if (preview < 0) return "";
    const err = P.foundError(g, preview);
    if (err) return "";
    const cells = P.ring(g, preview), year = P.yearOf(g.turn);
    return `<h4>${esc(t("game.pt.preview", { name: data.nameOf(preview) }))}</h4>
      <p>${esc(P.previewSentence(g, preview, lang))}</p>
      ${bodyHtml(cells, year, { perHex: true })}
      <p class="pt-hint muted">${esc(t(pending === preview ? "game.pt.tapAgain" : "game.pt.clickToFound"))}</p>`;
  }

  // The exact figures of a city and where they come from (A128, A129: prose carries one rounded figure).
  function exactHtml(c, year) {
    const y = P.territoryYields(data, c.cells, year), prov = data.provinceOf(c.cell), gold = P.goldYear(data, prov?.fips, year);
    const v = data.part.vintage;
    const row = (label, value, note = "") => `<tr><th scope="row">${esc(label)}</th><td>${esc(value)}</td><td class="muted">${esc(note)}</td></tr>`;
    // What each yield row says beside its figure: Science is always a split of the community's R&D; the rest only
    // when part of it is estimated.
    const note = (k) => [k === "science" ? t("game.pt.exact.science") : "",
      y.modelled[k] ? t("game.pt.exact.modelled", { n: int(y.modelled[k]) }) : ""].filter(Boolean).join(" · ");
    const stage = gold.year != null && data.part.gdp_stage?.[String(gold.year)];
    return `<details class="pt-exact"><summary>${esc(t("game.pt.exact"))}</summary>
      <table>${P.YIELDS.map((k) => row(t(`game.pt.part.${k}`), int(y[k]), note(k))).join("")}
      ${row(t("game.pt.part.people"), int(y.people), String(year))}
      ${gold.value != null ? row(t("game.pt.exact.gold", { province: prov.name }), `${int(gold.value)} €`, stage ? t("game.pt.exact.stage", { year: gold.year, stage }) : String(gold.year)) : ""}</table>
      <p class="muted">${esc([v.census, v.rd, v.padron, v.gdp].filter(Boolean).join(" · "))}</p>
      ${y.modelled.food + y.modelled.production + y.modelled.culture + y.modelled.science ? `<p class="muted">${esc(data.part.notes.estimado)}</p>` : ""}
      ${y.science || y.noScience ? `<p class="muted">${esc(data.part.notes.science)}</p>` : ""}</details>`;
  }

  function cityHtml(g, k) {
    const c = g.cities[k], year = P.playYear(g);
    const sentences = P.citySentences(g, k, lang);
    const gold = sentences.length && P.goldYear(data, data.provinceOf(c.cell)?.fips, year).value != null ? sentences.pop() : null;
    const canPick = playing() && P.frontier(g, k).length;
    return `<li class="pt-city" style="--pt:${COLORS[k]}">
      <h4><span class="pt-dot" aria-hidden="true"></span>${esc(c.name)} <span class="muted">${esc(t("game.pt.founded", { year: P.yearOf(c.founded) }))}</span></h4>
      ${bodyHtml(c.cells, year)}
      ${sentences.map((s) => `<p>${esc(s)}</p>`).join("")}
      ${gold ? `<p class="pt-gold">${esc(gold)}</p>` : ""}
      ${canPick ? `<button type="button" class="btn pt-select" data-city="${k}" aria-pressed="${selected === k}">${esc(t(selected === k ? "game.pt.selectDone" : "game.pt.select"))}</button>` : ""}
      ${exactHtml(c, year)}</li>`;
  }

  function voicesHtml() {
    if (!voices.length) return "";
    const voice = (v) => `<div class="pt-voice"><p><b>${esc(v.name)}</b> <span class="muted">${esc(t(`adv.${v.key}.name`))}</span></p>
        <p>${esc(v.text)}</p>${v.fact ? `<details><summary>${esc(t("adv.voice.more"))}</summary><p class="muted">${esc(v.fact)}</p><p class="muted">${esc(v.data)}</p></details>` : ""}</div>`;
    const cities = [...new Set(voices.map((v) => v.k))]; // by index: two cities may share a name
    return `<section class="pt-voices" aria-label="${esc(t("game.pt.voices"))}">
      ${cities.map((k) => { const vs = voices.filter((v) => v.k === k);
        return `<h4>${esc(t("game.pt.voices.title", { name: vs[0].city }))}</h4>${vs.map(voice).join("")}`; }).join("")}</section>`;
  }

  function title(g) {
    if (shared) return t("game.pt.titleShared");
    return g.mode === "daily" ? t(challenge ? "game.pt.titleChallenge" : "game.pt.titleDaily", { n: g.day, region: regionName(g.region) })
      : t("game.pt.titleFree");
  }

  function scoreHtml(g, s) {
    const head = `<tr><th scope="col">${esc(t("game.pt.city"))}</th>${P.PARTS.map((p) => `<th scope="col" title="${esc(t(`game.pt.part.${p}`))}">${P.EMOJI[p]}</th>`).join("")}<th scope="col">${esc(t("game.pt.total"))}</th></tr>`;
    const row = (name, parts, total) => `<tr><th scope="row">${esc(name)}</th>${P.PARTS.map((p) => `<td>${int(Math.round(parts[p]))}</td>`).join("")}<td><b>${int(Math.round(total))}</b></td></tr>`;
    return `<table class="pt-score"><thead>${head}</thead><tbody>${s.cities.map((c) => row(c.name, c.parts, c.total)).join("")}
      ${s.cities.length > 1 ? row(t("game.pt.total"), s.parts, s.total) : ""}</tbody></table>`;
  }

  // The hand-over fold, closed, once the player has founded a city and while the game is under way.
  function governHtml(g) {
    if (!playing() || P.governError(g)) return "";
    return `<details class="pt-gov"><summary>${esc(t("game.pt.gov.title"))}</summary><p class="muted">${esc(t("game.pt.gov.intro"))}</p>
      <ul>${ADVISORS.map((key) => `<li><button type="button" class="btn pt-govern" data-advisor="${key}">${esc(t(`adv.${key}.name`))}</button>
        <span>${esc(P.styleSentence(key))}</span></li>`).join("")}</ul></details>`;
  }

  // A city list with repeated names collapsed: «Zaragoza ×3».
  function cityNames(cities) {
    const n = new Map();
    for (const c of cities) n.set(c.name, (n.get(c.name) || 0) + 1);
    return [...n].map(([name, k]) => (k > 1 ? `${name} ×${k}` : name)).join(" · ");
  }

  // The advisors' own games beside a finished one (E513): a list that fits a phone, then one sentence per advisor.
  function advisorsHtml(g) {
    const games = advisorGames(g);
    if (!games.length) return "";
    const [summary, ...lines] = P.comparisonSentences(g, lang), on = games.find((a) => a.key === ghostKey);
    return `<section class="pt-advs"><h4>${esc(t("game.pt.adv.title"))}</h4>
      ${g.mode === "free" ? `<p class="muted">${esc(t("game.pt.adv.region", { region: regionName(P.advisorRegion(g)) }))}</p>` : ""}
      <p><b>${esc(summary)}</b></p>
      <ul>${games.map((a, i) => `<li><p><b>${esc(t(`adv.${a.key}.name`))}</b> · ${int(a.score.total)} ${esc(t("game.pt.points"))}
          ${a.victory ? `<span class="pt-victory">${esc(t("game.pt.victory"))}</span>` : ""}</p>
        <p class="muted">${esc(cityNames(a.game.cities))}</p><p>${esc(lines[i])}</p>
        <button type="button" class="adv-mini pt-ghost" data-advisor="${a.key}" aria-pressed="${a.key === ghostKey}">${esc(t(a.key === ghostKey ? "game.pt.adv.hide" : "game.pt.adv.show"))}</button></li>`).join("")}</ul>
      ${on ? `<p class="pt-rival">${esc(t("game.pt.adv.ghost", { name: t(`adv.${on.key}.name`) }))}</p>` : ""}
      <p class="muted">${esc(t("game.pt.adv.rule"))}</p></section>`;
  }

  function endHtml(g) {
    const s = P.score(g), v = P.heritageVictory(data, P.territory(g)), wonders = P.wondersIn(data, P.territory(g));
    const st = { ...P.NO_STATS, ...loadSaved().stats };
    const rv = shownRival(g);
    const text = shared ? "" : shareText(g, s); // a shared game shows no share text (nor its advisors, E513)
    return `<section class="pt-end">
      <p class="pt-total"><b>${int(s.total)}</b> ${esc(t("game.pt.points"))}</p>
      ${v.won ? `<p class="pt-victory">${esc(t("game.pt.victory"))} · ${esc(v.classes.map((c) => t(`game.pt.class.${c}`)).join(" · "))}</p>` : ""}
      <p>${esc(P.verdict(g, !!shared))}</p>
      ${g.governor ? `<p>${esc(t("game.pt.gov.done", { name: t(`adv.${g.governor}.name`), year: P.yearOf(g.governedAt) }))}</p>` : ""}
      ${scoreHtml(g, s)}
      ${wonders.length ? `<p class="muted">${esc(t(shared ? "game.pt.shared.wondersHeld" : "game.pt.wondersHeld"))}: ${esc(wonders.map((wd) => wd.name).join(" · "))}</p>` : ""}
      ${rv ? `<p class="pt-rival">${esc(rivalText(s, rv))}</p>` : ""}
      ${advisorsHtml(g)}
      ${counts() ? `<p class="muted">${esc(t(st.governed ? "game.pt.statsGov" : "game.pt.stats", st))}</p>` : ""}
      ${shared ? `<button type="button" class="btn pt-own">${esc(t("game.pt.playOwn"))}</button>` : `
      <pre class="gm-share">${esc(text)}</pre>
      <div class="gm-buttons"><button type="button" class="btn pt-copy">${esc(t("game.copy"))}</button>
        ${typeof navigator.share === "function" ? `<button type="button" class="btn pt-native">${esc(t("game.share"))}</button>` : ""}
        <button type="button" class="btn pt-image">${esc(t("game.image"))}</button></div>
      ${g.mode === "free" ? `<button type="button" class="btn pt-new">${esc(t("game.pt.newFree"))}</button>` : ""}`}
      ${g.mode === "daily" && !shared ? `<p class="muted">${esc(t("game.pt.next"))}</p>` : ""}</section>`;
  }

  const shareText = (g, s) => P.shareText(g, s, shareUrl("partida", { partida: P.encode(g) }));

  // The passed game beside one's own: who governed it, if an advisor did, and that it is off the map while an
  // advisor's game is hatched in its place.
  function rivalText(s, rv) {
    const gov = rv.game.governor, nums = { mine: int(s.total), theirs: int(rv.score.total) };
    const head = gov ? t("game.pt.rivalGov", { ...nums, name: t(`adv.${gov}.name`), year: P.yearOf(rv.game.governedAt) }) : t("game.pt.rival", nums);
    return ghostKey ? `${head} ${t("game.pt.rivalHidden")}` : head;
  }

  function render(into = el) {
    el = into;
    if (!el) return;
    const g = game(), year = P.playYear(g);
    const modes = shared ? "" : `<fieldset class="pt-modes"><legend class="sr-only">${esc(t("game.pt.modes"))}</legend>
      ${["daily", "free"].map((m) => `<label><input type="radio" name="pt-mode" value="${m}"${(challenge ? "daily" : mode) === m ? " checked" : ""}> ${esc(t(`game.pt.mode.${m}`))}</label>`).join("")}</fieldset>`;
    const turn = g.over ? "" : `<div class="pt-turn"><p><b>${esc(t("game.pt.turn", { n: g.turn + 1, max: P.TURNS }))}</b> · ${year}
        ${g.cities.length < P.CITIES ? `<span class="muted">${esc(t(g.turn === P.TURNS - 1 ? "game.pt.leftLast" : "game.pt.left", { n: P.CITIES - g.cities.length }))}</span>` : ""}</p>
      <button type="button" class="btn pt-end-turn">${esc(t(g.turn === P.TURNS - 1 ? "game.pt.lastTurn" : "game.pt.endTurn"))}</button></div>`;
    const log = g.log.length ? `<details class="pt-log"${g.over ? "" : " open"}><summary>${esc(t("game.pt.log"))}</summary><ol>${[...g.log].reverse().slice(0, g.over ? undefined : 9)
      .map((e) => `<li><span class="muted">${P.yearOf(e.turn)}</span> ${esc(P.logLine(g, e, lang))}</li>`).join("")}</ol></details>` : "";
    el.innerHTML = `<div class="pt">
      <h3 class="gm-sub">${esc(title(g))}</h3>
      ${notice ? `<p class="pt-notice" role="status">${esc(notice)}</p>` : ""}
      ${modes}
      ${g.cities.length || g.turn ? "" : `<p class="gm-rules muted">${esc(t(`game.pt.rules.${g.mode}${touchFirst() ? "Touch" : ""}`, { region: regionName(g.region) }))}</p>`}
      ${turn}
      ${governHtml(g)}
      ${g.over ? endHtml(g) : ""}
      <div class="pt-preview" aria-live="polite">${previewHtml()}</div>
      ${voicesHtml()}
      ${g.cities.length ? `<ol class="pt-cities">${g.cities.map((_, k) => cityHtml(g, k)).join("")}</ol>` : ""}
      ${log}
      <p class="pt-legend muted">${esc(t("game.pt.legend"))}</p>
      <details class="pt-rules"><summary>${esc(t("game.pt.rules"))}</summary>
        ${["found", "grow", "score", "victory"].map((k) => `<p>${esc(t(`game.pt.rule.${k}`))}</p>`).join("")}
        <p class="muted">${esc(data.part.notes.census)}</p><p class="muted">${esc(data.part.notes.gold)}</p></details></div>`;
    wire(g);
  }

  function wireLensButtons(root) {
    root?.querySelectorAll("[data-lens]").forEach((b) => (b.onclick = () => app.setLens(b.dataset.lens)));
  }

  function wire(g) {
    wireLensButtons(el);
    el.querySelector(".pt-modes")?.addEventListener("change", (e) => setMode(e.target.value));
    const end = el.querySelector(".pt-end-turn");
    if (end) end.onclick = endTurn;
    el.querySelectorAll(".pt-govern").forEach((b) => (b.onclick = () => govern(b.dataset.advisor)));
    el.querySelectorAll(".pt-ghost").forEach((b) => (b.onclick = () => toggleGhost(b.dataset.advisor)));
    el.querySelectorAll(".pt-select").forEach((b) => (b.onclick = () => {
      const k = Number(b.dataset.city);
      select(selected === k ? -1 : k);
      el.querySelector(`.pt-select[data-city="${k}"]`)?.focus();
    }));
    const s = g.over && P.score(g);
    const copy = el.querySelector(".pt-copy");
    if (copy) copy.onclick = async () => app.ui.toast(t((await copyText(shareText(g, s))) ? "game.copied" : "game.copyFailed"));
    const native = el.querySelector(".pt-native");
    if (native) native.onclick = () => navigator.share({ text: shareText(g, s) }).catch(() => {});
    const image = el.querySelector(".pt-image");
    if (image) image.onclick = () => downloadImage(image, g, s);
    const own = el.querySelector(".pt-own");
    if (own) own.onclick = () => playFree(P.freeGame(data, games.free));
    const fresh = el.querySelector(".pt-new");
    if (fresh) fresh.onclick = () => playFree(P.newGame(data, "free"));
  }

  // Draw advisor `key`'s game hatched on the map, or take it off; its territories come into view.
  function toggleGhost(key) {
    const g = game();
    ghostKey = ghostKey === key ? null : key;
    const gh = ghost(g);
    if (ghostKey && gh) frame({ cells: new Set([...P.territory(g), ...P.territory(gh)]) });
    changed();
    render();
    el?.querySelector(`.pt-ghost[data-advisor="${key}"]`)?.focus();
  }

  async function downloadImage(button, g, s) {
    if (button.disabled) return;
    button.disabled = true;
    await new Promise((r) => setTimeout(r, 30));
    let ok = false;
    try {
      ok = await downloadCanvas(partidaCard(g, s, data.w, regionName(g.region)), t("game.pt.imageName", { product: country().product }));
    } catch (err) {
      console.warn(err);
    }
    button.disabled = false;
    if (!ok) app.ui.toast(t("share.failed"));
  }

  // Mode `m` on its own game: no challenge, selection, preview, advisors' lines or notice; a game passed for
  // another day goes too.
  function toMode(m) {
    challenge = null;
    mode = m;
    if (m !== "daily" || rival?.game.day !== day) rival = null;
    selected = preview = pending = -1;
    ghostKey = null;
    voices = [];
    notice = "";
  }

  // The free mode with game `g` (the one under way or a new one), kept as the free game.
  function playFree(g) {
    shared = null;
    games.free = g;
    toMode("free");
    persist();
    enter();
  }

  function setMode(m) {
    if (m !== "daily" && m !== "free") return;
    toMode(m);
    save({ mode });
    enter();
  }

  /** A code from a link (#juego=partida&partida=<code>). */
  function open(code) {
    const r = P.decode(data, code);
    if (r.error) {
      notice = t(`game.pt.code.${r.error}`);
      render();
      return;
    }
    notice = r.warning ? t("game.pt.code.data") : "";
    const g = r.game;
    if (g.mode === "free") {
      shared = g;
    } else {
      shared = null;
      rival = { game: g, score: P.score(g) };
      if (g.day !== day) {
        challenge = P.newGame(data, "daily", g.day);
        notice ||= t("game.pt.code.challenge", { n: g.day });
      } else {
        mode = "daily";
        challenge = null;
        if (!games.daily.over) notice ||= t("game.pt.code.today");
      }
    }
    selected = preview = pending = -1;
    ghostKey = null;
    framed = null;
    enter();
  }

  /** The tab is shown (in `into`, or where it was): the overlay, the day's community, the panel. */
  function enter(into = el) {
    el = into;
    offOverlay ||= app.registerOverlay(overlay);
    offHint ||= setClickHint(clickHint);
    highlight();
    changed();
    render();
    if (el) frameGame();
  }

  return {
    render, click, hover, open, enter,
    /** The tab is left or the game closed: the overlay and the highlight go. */
    leave() {
      el = null;
      pending = preview = -1;
      framed = null;
      offOverlay?.();
      offHint?.();
      offOverlay = offHint = null;
      if (mark && app.state.highlight === mark) app.setHighlight(null);
    },
  };
}
