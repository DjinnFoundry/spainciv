// Minimap: a pre-rendered thumbnail of the current colours + the camera's view box. Extensions may lay covers over
// the colours (setCover: the fog of war, the game's flat land), composed into the thumbnail once, not on every frame.
// While the minimap is not displayed (phones, an open dock or panel) nothing is painted: a lens change marks the
// thumbnail stale and it is rebuilt when the minimap shows again.
const SEA = [13, 42, 71]; // #0d2a47, around the land and the sea cells

export class Minimap {
  constructor(canvas, world, camera, onJump) {
    this.canvas = canvas;
    this.w = world;
    this.cam = camera;
    const W = 230;
    this.k = W / world.raw.width;
    this.cssW = W;
    this.cssH = Math.round(world.raw.height * this.k);
    const dpr = window.devicePixelRatio || 1;
    canvas.width = this.cssW * dpr;
    canvas.height = this.cssH * dpr;
    canvas.style.width = this.cssW + "px";
    canvas.style.height = this.cssH + "px";
    this.dpr = dpr;
    this.base = document.createElement("canvas");
    this.base.width = canvas.width;
    this.base.height = canvas.height;
    this.shown = this.base; // the thumbnail drawn under the view box: base, or base + cover
    this.covers = new Map(); // id -> {draw: cover(ctx), z}, drawn from low z to high
    this.stale = null; // what waits for the minimap to show: "rebuild", "compose" or nothing
    // Displayed or not, from the canvas's size (0 under display: none). Without ResizeObserver it counts as shown.
    this.visible = typeof ResizeObserver !== "function";
    if (!this.visible) new ResizeObserver(([e]) => this.setVisible(e.contentRect.width > 0)).observe(canvas);

    let dragging = false;
    const jump = (e) => {
      const r = canvas.getBoundingClientRect();
      onJump((e.clientX - r.left) / this.k, (e.clientY - r.top) / this.k);
    };
    canvas.addEventListener("pointerdown", (e) => { dragging = true; canvas.setPointerCapture(e.pointerId); jump(e); });
    canvas.addEventListener("pointermove", (e) => dragging && jump(e));
    canvas.addEventListener("pointerup", () => (dragging = false));
  }

  setVisible(on) {
    if (on === this.visible) return;
    this.visible = on;
    if (!on) return;
    const stale = this.stale;
    this.stale = null;
    if (stale === "rebuild") this.rebuild();
    else if (stale === "compose") this.compose();
    else {
      this.sig = "";
      this.draw();
    }
  }

  /** For each thumbnail pixel, the cell painted there (-1: the sea around): the last cell, in cell order, whose
   *  rectangle holds the pixel's centre. Built once, so a rebuild writes pixels instead of a fill per cell. */
  cellOfPixel() {
    if (this.pixelCell) return this.pixelCell;
    const g = this.w.grid, k = this.k * this.dpr, W = this.base.width, H = this.base.height;
    const cw = g.W * k + 1, ch = g.H * k + 1;
    const idx = new Int32Array(W * H).fill(-1);
    for (let i = 0; i < g.size; i++) {
      const x0 = (g.cx(i) - g.W / 2) * k, y0 = (g.cy(i) - g.H / 2) * k;
      const px0 = Math.max(0, Math.ceil(x0 - 0.5)), px1 = Math.min(W, Math.ceil(x0 + cw - 0.5));
      const py0 = Math.max(0, Math.ceil(y0 - 0.5)), py1 = Math.min(H, Math.ceil(y0 + ch - 0.5));
      if (px1 > px0) for (let y = py0; y < py1; y++) idx.fill(i, y * W + px0, y * W + px1);
    }
    return (this.pixelCell = idx);
  }

  /** Repaint the thumbnail from the world's colours (w.rgb), or mark it stale while the minimap is hidden. */
  rebuild() {
    if (!this.visible) {
      this.stale = "rebuild";
      return;
    }
    const idx = this.cellOfPixel(), rgb = this.w.rgb;
    const ctx = this.base.getContext("2d");
    const img = ctx.createImageData(this.base.width, this.base.height);
    const d = img.data;
    for (let p = 0, o = 0; p < idx.length; p++, o += 4) {
      const i = idx[p], c = i < 0 ? SEA : rgb[i];
      d[o] = c[0] | 0; // truncated, as css() writes the map's colours
      d[o + 1] = c[1] | 0;
      d[o + 2] = c[2] | 0;
      d[o + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    this.compose();
  }

  /** Lay cover(ctx) over the colours, ctx in world km, under the name `id` (null removes it); call again when the
   *  cover changed. Covers stack by `z`, low first, whatever order they were set in. */
  setCover(cover, id = "default", z = 0) {
    if (cover) this.covers.set(id, { draw: cover, z });
    else this.covers.delete(id);
    this.compose();
  }

  compose() {
    if (!this.visible) {
      this.stale ||= "compose";
      return;
    }
    if (this.covers.size) {
      if (this.shown === this.base) {
        this.shown = document.createElement("canvas");
        this.shown.width = this.base.width;
        this.shown.height = this.base.height;
      }
      const ctx = this.shown.getContext("2d");
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.drawImage(this.base, 0, 0);
      const k = this.k * this.dpr;
      for (const { draw } of [...this.covers.values()].sort((a, b) => a.z - b.z)) {
        ctx.setTransform(k, 0, 0, k, 0, 0);
        draw(ctx);
      }
      ctx.setTransform(1, 0, 0, 1, 0, 0);
    } else this.shown = this.base;
    this.sig = "";
    this.draw();
  }

  // Called every map frame: repaints only when the view box moved (or rebuild() changed the thumbnail).
  draw() {
    if (!this.visible) return;
    const v = this.cam.view();
    const sig = `${v.x0},${v.y0},${v.x1},${v.y1}`;
    if (sig === this.sig) return;
    this.sig = sig;
    const ctx = this.canvas.getContext("2d");
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(this.shown, 0, 0);
    const k = this.k * this.dpr;
    ctx.strokeStyle = "#ffe9a8";
    ctx.lineWidth = 1.5 * this.dpr;
    ctx.strokeRect(v.x0 * k, v.y0 * k, (v.x1 - v.x0) * k, (v.y1 - v.y0) * k);
  }
}
