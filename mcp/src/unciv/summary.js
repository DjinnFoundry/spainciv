// A GameInfo read without Unciv: who plays, whose turn it is, and each civilization's gold, technologies, cities and
// units, from the save's own fields (save.js fills in the defaults Unciv leaves out). What a civ *can* do this turn
// (techs it may research, what each city may build, each unit's actions, the yields of worked tiles) needs Unciv's
// rules and comes from the engine (engine.js inspect).
import { DEFAULTS, xy } from "./save.js";

const playerType = (c) => c.playerType ?? DEFAULTS.playerType;

/** The players of a game or a preview: civ, type, whose user id, alive. */
export const players = (g) => g.civilizations
  .filter((c) => c.civID !== "Barbarians" && c.civName !== "Barbarians")
  .map((c) => ({ civ: c.civName, civID: c.civID ?? c.civName, type: playerType(c), playerId: c.playerId || null, alive: c.isAlive ?? true }));

/** What a turn looks like from outside: the turn, whose turn, the players. Works on a preview too. */
export const overview = (g) => ({ gameId: g.gameId, turn: g.turns ?? 0, currentPlayer: g.currentPlayer, difficulty: g.difficulty,
  mods: g.gameParameters?.mods ?? [], baseRuleset: g.gameParameters?.baseRuleset ?? "Civ V - Gods & Kings", players: players(g) });

/** Every unit on the map, by owner: Unciv keeps them on their tiles only. */
function unitsByOwner(g) {
  const out = new Map();
  for (const t of g.tileMap?.tileList || []) {
    for (const u of [t.militaryUnit, t.civilianUnit, ...(t.airUnits || [])].filter(Boolean)) {
      const list = out.get(u.owner) || out.set(u.owner, []).get(u.owner);
      list.push({ id: u.id, name: u.name, at: xy(t.position), health: u.health ?? DEFAULTS.health, movement: u.currentMovement ?? 0,
        ...(u.action ? { action: u.action } : {}), ...(u.automated ? { automated: true } : {}), ...(u.promotions?.promotions?.length ? { promotions: u.promotions.promotions } : {}) });
    }
  }
  return out;
}

/**
 * The game as civilization `civ` (a civID) sees it: its own cities and units in detail, and of the others only what
 * lies on tiles it has explored (Unciv's `exploredBy`; explored is not the same as seen this turn). Without `civ`, the
 * whole save, as a spectator.
 */
export function summarize(g, civ = null) {
  const units = unitsByOwner(g);
  const explored = new Set();
  if (civ) for (const t of g.tileMap?.tileList || []) if ((t.exploredBy || []).includes(civ)) explored.add(xy(t.position).join(","));
  const seen = (at) => !civ || explored.has(at.join(","));
  const one = (c) => {
    const tech = c.tech || {};
    return {
      civ: c.civName, civID: c.civID ?? c.civName, type: playerType(c), gold: c.gold ?? DEFAULTS.gold,
      techs_researched: tech.techsResearched || [], researching: tech.techsToResearch?.[0] ?? null,
      research_progress: tech.techsInProgress || {},
      policies: c.policies?.adoptedPolicies || [],
      cities: (c.cities || []).map((x) => ({
        name: x.name, at: xy(x.location), population: x.population?.population ?? DEFAULTS.population, food_stored: x.population?.foodStored ?? 0,
        queue: x.cityConstructions?.constructionQueue || [], in_progress: x.cityConstructions?.inProgressConstructions || {},
        buildings: x.cityConstructions?.builtBuildings || [], tiles: (x.tiles || []).length, worked: (x.workedTiles || []).map(xy),
        ...(x.isPuppet ? { puppet: true } : {}), ...(x.isBeingRazed ? { razing: true } : {}),
      })),
      units: units.get(c.civID ?? c.civName) || [],
    };
  };
  const civs = g.civilizations.filter((c) => c.civName !== "Barbarians");
  const detail = civ ? civs.find((c) => (c.civID ?? c.civName) === civ) : null;
  return {
    ...overview(g),
    map: { name: g.tileMap?.mapParameters?.name ?? null, tiles: g.tileMap?.tileList?.length ?? 0,
      size: g.tileMap?.mapParameters?.mapSize ?? null },
    ...(detail ? { you: one(detail) } : {}),
    civilizations: civs.filter((c) => c !== detail).map((c) => {
      const o = one(c);
      return { civ: o.civ, civID: o.civID, type: o.type,
        cities: o.cities.filter((x) => seen(x.at)).map((x) => ({ name: x.name, at: x.at, population: x.population })),
        units_in_explored_tiles: o.units.filter((u) => seen(u.at)).map((u) => ({ name: u.name, at: u.at })) };
    }),
    barbarian_units: (units.get("Barbarians") || []).filter((u) => seen(u.at)).map((u) => ({ name: u.name, at: u.at })),
    ...(civ ? { fog: `Only what lies on the ${explored.size} tiles ${civ} has explored.` } : {}),
  };
}
