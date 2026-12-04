// Unciv's save format (core/src/com/unciv/logic/files/FileConversions.kt, UncivFiles.kt): JSON written by libGDX,
// usually gzipped and base64-encoded (always so on the multiplayer server, game and preview). Fields equal to their
// default are left out, so a reader fills them in (DEFAULTS below, from the Kotlin classes).
import { gunzipSync, gzipSync } from "node:zlib";

/** The most a save may unzip to: a late game of the spainciv map is a few MB; a «zip bomb» put on the local server by
 *  someone on the network stops here instead of taking the memory. */
export const MAX_UNZIPPED = 256 * 1024 * 1024;

/** The GameInfo (or GameInfoPreview) in `text`: gzip + base64, or plain JSON, as Unciv's reader accepts both. */
export function decodeSave(text, { max = MAX_UNZIPPED } = {}) {
  const s = String(text).trim().replace(/[\r\n]/g, "");
  if (s.startsWith("{")) return JSON.parse(s);
  return JSON.parse(gunzipSync(Buffer.from(s, "base64"), { maxOutputLength: max }).toString("utf8"));
}

/** `game` as Unciv's multiplayer server stores it: gzip + base64 of its JSON. */
export const encodeSave = (game) => gzipSync(Buffer.from(JSON.stringify(game), "utf8")).toString("base64");

/** Unciv's defaults for the fields this reader summarises (Civilization.kt, City.kt, MapUnit.kt, Tile.kt). */
export const DEFAULTS = Object.freeze({ playerType: "AI", population: 1, gold: 0, health: 100, roadStatus: "None" });

/** A hex position {x, y} (zero components left out by Unciv's writer) as [x, y]. */
export const xy = (p) => [p?.x ?? 0, p?.y ?? 0];

// Unciv's hex axes (logic/map/HexMath.kt): the six neighbours of (x, y) and the distance between two positions.
export const NEIGHBOURS = Object.freeze([[1, 1], [0, 1], [-1, 0], [-1, -1], [0, -1], [1, 0]]);
export function hexDistance([x1, y1], [x2, y2]) {
  const dx = x1 - x2, dy = y1 - y2;
  return dx * dy >= 0 ? Math.max(Math.abs(dx), Math.abs(dy)) : Math.abs(dx) + Math.abs(dy);
}
