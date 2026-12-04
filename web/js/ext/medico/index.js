// «El médico que viene» (DECISIONS A373-A375): with the lens atencion_primaria on, the hex under the pointer (or the
// one a tap opened, touch_details) gets a thin dashed line from the capital of each of its consultorio-only
// municipalities to the capital of each municipality with a centro de salud of its basic health zone, with a dot at
// the health-centre end (model.js links); a capital outside the hex starts its line at the hex's centre. Straight lines
// between SIANE capitals, never a road. The shared tooltip opens below and to the right of the pointer and would hide a
// line heading that way, so while lines show this moves it to the side around the pointer that hides the fewest
// (model.js placeTip), after ui/tooltip.js has placed it: on each pointer move (a window listener runs after the map's
// own) and on each draw (a tap's tooltip comes with one). ui/tooltip.js is not touched.
// A world overlay drawn each frame on top of the cached map: no static layer and no invalidate(), so A18 and A26 stay
// as they are. main.js already redraws when the hovered hex changes. The walker's data (atencion_primaria.json) loads
// the first time the lens is on; the labels are the lens's own, loaded with its tooltip lines (places_from). A map
// without that file (the United States) registers nothing.
import { country } from "../../app/country.js";
import { links, placeTip } from "./model.js";

const FILE = "atencion_primaria";
const LENS = "atencion_primaria";
const INK = "#fdf6e3";
const UNDER = "rgba(20,14,4,.8)";

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  let doc = null, asked = false;
  // the last pointer position (client px), the lines drawn (world km) and the map's canvas they were drawn on
  let pointer = null, shown = [], canvas = null;
  const grid = app.w.grid;
  // The tooltip to the side that hides the fewest lines, now that the map has placed it.
  const dodge = () => {
    const tip = document.getElementById("tooltip");
    if (!shown.length || !pointer || !tip || tip.hidden) return;
    const box = canvas?.getBoundingClientRect?.() ?? { left: 0, top: 0 };
    const screen = ([x, y]) => { const [sx, sy] = app.cam.toScreen(x, y); return [sx + box.left, sy + box.top]; };
    const lines = shown.map(([x1, y1, x2, y2]) => [...screen([x1, y1]), ...screen([x2, y2])]);
    const r = tip.getBoundingClientRect();
    const [left, top] = placeTip({ w: r.width, h: r.height }, pointer[0], pointer[1], lines,
                                 { w: window.innerWidth, h: window.innerHeight });
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  };
  const track = (e) => { pointer = [e.clientX, e.clientY]; dodge(); };
  window.addEventListener("pointermove", track, { passive: true });
  window.addEventListener("pointerup", track, { passive: true });
  app.registerOverlay({
    id: "medico", z: 105, space: "world",
    draw(ctx, cam, a) {
      const lens = a.state.lens, cell = a.state.hoverCell;
      if (cam === a.cam) shown = [];
      if (lens?.id !== LENS || !(cell >= 0)) return;
      if (!asked) {
        asked = true;
        a.loadData(FILE).then((d) => { doc = d; a.requestDraw(); }, () => {});
      }
      // a capital outside the hex (a large municipality's) starts its line at the hex's centre
      const start = (x, y) => (grid.cellAt(x, y) === cell ? [x, y] : [grid.cx(cell), grid.cy(cell)]);
      const lines = links(doc, lens.labels, cell, start);
      if (!lines.length) return;
      if (cam === a.cam) { shown = lines; canvas = ctx.canvas; dodge(); } // not for a snapshot's camera
      const s = cam.scale;
      ctx.save();
      ctx.lineCap = "round";
      for (const [width, colour, dash] of [[3.2, UNDER, null], [1.6, INK, [5, 4]]]) {
        ctx.beginPath();
        for (const [x1, y1, x2, y2] of lines) { ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); }
        ctx.setLineDash(dash ? dash.map((v) => v / s) : []);
        ctx.strokeStyle = colour;
        ctx.lineWidth = width / s;
        ctx.stroke();
      }
      ctx.setLineDash([]);
      for (const [, , x2, y2] of lines) {
        ctx.beginPath();
        ctx.arc(x2, y2, 3.4 / s, 0, Math.PI * 2);
        ctx.fillStyle = INK;
        ctx.fill();
        ctx.strokeStyle = UNDER;
        ctx.lineWidth = 1.4 / s;
        ctx.stroke();
      }
      ctx.restore();
    },
  });
}
