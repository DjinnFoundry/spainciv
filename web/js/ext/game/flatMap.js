// The «Sin relieve» mode of the daily game (modes.js): while it is on, Spain's land is painted in one flat
// parchment colour and foreign land in a darker one, over the biomes, the hex grid and the relief glyphs. Rivers,
// borders, city tiles, resources and the state names are drawn on top as usual (the layer sits between Z.GLYPHS and
// Z.RIVERS_BORDERS), and a lens shows its own colours (the caller's isOn() is false then).
//
// It is an ordinary static layer, so the cached map paints it by regions like any other (DECISIONS A18, A26): two
// batched fills per region, and its visibility is in the cache key, so the map re-renders once when it turns on or
// off. It stays out of shared images (snapshot: false): those show the real map.
import { Z } from "../../render/map.js";

export const FLAT_LAND = "#d6c59b";
export const FLAT_FOREIGN = "#9b8d6c";

// The land hexes of `cells` as two paths, Spain's and foreign, hexes grown by `grow` so neighbours leave no seams.
function landPaths(w, cells, grow) {
  const { grid, raw, water } = w;
  const paths = { own: new Path2D(), foreign: new Path2D() };
  const K = grid.corners.map(([x, y]) => [x * grow, y * grow]);
  for (const i of cells) {
    if (water[i]) continue;
    const p = raw.owner[i] >= 0 ? paths.own : paths.foreign, x = grid.cx(i), y = grid.cy(i);
    p.moveTo(x + K[0][0], y + K[0][1]);
    for (let k = 1; k < 6; k++) p.lineTo(x + K[k][0], y + K[k][1]);
    p.closePath();
  }
  return paths;
}

function paint(ctx, w, cells, grow) {
  const { own, foreign } = landPaths(w, cells, grow);
  ctx.fillStyle = FLAT_FOREIGN;
  ctx.fill(foreign);
  ctx.fillStyle = FLAT_LAND;
  ctx.fill(own);
}

/** The map layer; `isOn()` says when the flat land shows. */
export function flatLayer(isOn) {
  return {
    id: "game-flat", z: Z.GLYPHS + 1, snapshot: false, visible: isOn,
    draw(ctx, vp, w, o) {
      paint(ctx, w, o.cells, 1 + 0.7 / (o.s * w.grid.R));
    },
  };
}

/** The same paint for the minimap's thumbnail (Minimap.setCover; ctx in world km): nothing while `isOn()` is false. */
export function flatCover(w, isOn) {
  let all = null; // every hex, listed once
  return (ctx) => {
    if (!isOn()) return;
    all ||= Array.from({ length: w.grid.size }, (_, i) => i);
    paint(ctx, w, all, 1.15);
  };
}
