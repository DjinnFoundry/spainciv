// «El médico que viene» (DECISIONS A373-A375): with the lens atencion_primaria on, the hex under the pointer (or the
// one a tap opened, touch_details) gets a thin dashed line from the capital of each of its consultorio-only
// municipalities to the capital of each municipality with a centro de salud of its basic health zone, with a dot at
// the health-centre end (model.js links). Straight lines between SIANE capitals, never a road.
// A world overlay drawn each frame on top of the cached map: no static layer and no invalidate(), so A18 and A26 stay
// as they are. main.js already redraws when the hovered hex changes. The walker's data (atencion_primaria.json) loads
// the first time the lens is on; the labels are the lens's own, loaded with its tooltip lines (places_from). A map
// without that file (the United States) registers nothing.
import { country } from "../../app/country.js";
import { links } from "./model.js";

const FILE = "atencion_primaria";
const LENS = "atencion_primaria";
const INK = "#fdf6e3";
const UNDER = "rgba(20,14,4,.8)";

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  let doc = null, asked = false;
  app.registerOverlay({
    id: "medico", z: 105, space: "world",
    draw(ctx, cam, a) {
      const lens = a.state.lens;
      if (lens?.id !== LENS || !(a.state.hoverCell >= 0)) return;
      if (!asked) {
        asked = true;
        a.loadData(FILE).then((d) => { doc = d; a.requestDraw(); }, () => {});
      }
      const lines = links(doc, lens.labels, a.state.hoverCell);
      if (!lines.length) return;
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
