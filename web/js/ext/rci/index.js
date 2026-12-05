// «Residencial, comercial, industrial» / "Residential, commercial, industrial", on a map whose data has rci.json
// (Spain; DECISIONS A158, E429–E431).
//
//   lens "rci" in the lens picker (Prosperidad / Prosperity), after "ponencia_age", so the Catastro's lenses stay
//     together: five views of the Catastro's urban properties by use. «Mezcla» (the default) colours each hex with the
//     three classes' colours, each weighing its share over Spain's, with a triangle key (DECISIONS A187); its swatches
//     and filter name the class it leans to most. «Qué destaca» paints the class
//     whose share most exceeds Spain's (the location quotient) when it is twice Spain's or more (rci.json's
//     stands_out), else «Ninguno destaca»; «Residencial», «Comercial» and «Industrial» paint that
//     class's share of the hex's properties of the three. The tooltip gives the three shares out of 100.
//   mode "rci" (opens and closes with the lens): the left dock with the views, the meter (three bars of the hovered or
//     clicked hex next to Spain's, named as the hex around a municipality; the fold adds that municipality's own, and sentences with one rounded figure each, A128/A129; a second click on the pinned
//     hex or a click off the land unpins it) and the fold «Cifras exactas»
//     (exact shares, the uses in each bar, what is left out, Spain by cadastral value, the municipalities that stand
//     out). The bars show what the Catastro has registered, not demand.
//   URL hash: #lens=rci&rci=top|r|c|i (the default view has no key)
// rci.json (pipeline/build/spain_rci.py, docs/DATA_CONTRACTS.md) loads the first time the lens opens; a new view swaps
// the lens's values and calls refreshLens(), so A18 / A26 stay intact.
import { country } from "../../app/country.js";
import { retryable } from "../../app/data.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, int, pct } from "../../format.js";
import { DEFAULT_VIEW, RAMPS, VIEWS, layer, meter, mixRGB, mixWeights, municipalAt, sharesAt, spainShares, tipOf } from "./model.js";
import { css } from "../../color.js";

const FILE = "rci";
const LENS_ID = "rci";
const AFTER = "ponencia_age";
const MODE = "rci";
const KEY = "rci";
const SOURCE = "catastro_municipios";
const CSS_ID = "rci-css";
const SMALL_SHARE = 0.001; // a share of all urban properties below this gets three decimals («Otros usos»: 0,001 %)
const LOW = 15; // a bar under this height (of 100) writes its figure above it
const TRI_STEPS = 8; // «Mezcla»'s triangle key is cut into TRI_STEPS² small triangles, each the colour of its centre
// The triangle key's corners in its 100 × 92 viewBox: residential at the top, commercial bottom left, industrial right.
const CORNERS = [[50, 8], [8, 80], [92, 80]];

function injectCss() {
  if (!globalThis.document?.head || document.getElementById(CSS_ID)) return;
  const l = document.createElement("link");
  l.id = CSS_ID;
  l.rel = "stylesheet";
  l.href = new URL("../../../css/rci.css", import.meta.url).href;
  document.head.appendChild(l);
}

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  injectCss();
  const { w } = app;
  const n = w.grid.size;
  const after = app.lensById.get(AFTER);
  const lens = {
    id: LENS_ID, group: after?.group ?? "prosperity", name: t("rci.lens"), icon: null, emoji: "🏬", format: "pct",
    scale: "linear", domain: null, higher_is: "neutral", unit: t("rci.unit"), source: SOURCE, touch_details: true,
    heading: t("rci.lens"), description: t("rci.loading"), null_label: t("rci.loading"), ramp: RAMPS.r,
    values: new Array(n).fill(null),
  };
  app.addLens(lens, { after: after?.id });

  let doc = null, view = DEFAULT_VIEW, shown = -1, pinned = -1;
  const placeOf = (i) => w.raw.counties?.[w.raw.county?.[i]]?.name || w.raw.states?.[w.raw.owner[i]]?.name || "";

  function paint() {
    if (!doc) return;
    Object.assign(lens, layer(doc, view), { note: doc.note, null_label: doc.null_label, tip: (i) => tipOf(doc, i) });
    if (app.state.lens === lens) app.refreshLens();
    update();
  }

  // A failed load is forgotten (retryable), so the next open of the lens or the panel asks again.
  const load = retryable(() => app.loadData(FILE).catch(() => null).then((d) => {
    if (d?.share) {
      doc = d;
      paint();
      return true;
    }
    Object.assign(lens, { description: t("rci.loadError"), null_label: t("rci.loadError") });
    if (app.state.lens === lens) app.refreshLens();
    fail();
    return false;
  }));
  app.on("lens", (l) => { if (l === lens) load(); });

  function setView(v) {
    if (!VIEWS.includes(v) || v === view) return;
    view = v;
    paint();
    app.hash.update();
  }
  app.hash.register(KEY, {
    get: () => (app.state.lens === lens && view !== DEFAULT_VIEW ? view : null),
    set: (v) => {
      view = VIEWS.includes(v) ? v : DEFAULT_VIEW;
      if (v != null && app.state.lens !== lens) app.setLens(lens);
      paint();
    },
  });

  const panel = lensPanel(app, lens, { mode: MODE, width: 340, open: build, close: () => { pinned = -1; shown = -1; } });

  // --- the meter: the hovered hex, or the one clicked while the panel is open. A second click on it, or a click
  // off the land, lets it go and the meter follows the pointer again ------------------------------------------------
  app.on("hover", (h) => {
    if (!panel.dock || pinned >= 0 || h.cell === shown) return;
    shown = h.cell;
    drawMeter();
  });
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || ev.city) return false;
    const off = ev.cell < 0 || w.raw.owner[ev.cell] < 0;
    if (off || ev.cell === pinned) {
      // let it go: the meter goes back to the hint until the pointer (or a tap) finds a hex
      const was = pinned;
      pinned = shown = -1;
      if (was >= 0) drawMeter();
      return !off;
    }
    pinned = shown = ev.cell;
    drawMeter();
    return true;
  });

  // --- the dock ----------------------------------------------------------------------------------------------------
  function build(dock) {
    const views = VIEWS.map((v) => `<button type="button" class="sn-mode" role="radio" data-view="${v}">${esc(t(`rci.view.${v}`))}</button>`).join("");
    dock.innerHTML = `
      ${panelHead(lens.name, t("rci.close"))}
      <div class="sn-modes rci-views" role="radiogroup" aria-label="${esc(t("rci.views"))}">${views}</div>
      ${panelKey()}
      <figure class="rci-tri" hidden></figure>
      <section class="rci-meter" aria-live="polite">
        <p class="rci-place"></p>
        <div class="rci-bars" role="img"></div>
        <div class="rci-say"></div>
      </section>
      <details class="rci-exact"><summary>${esc(t("rci.exact"))}</summary><div class="rci-fold"></div></details>
      <p class="muted">${esc(t("rci.why"))}</p>`;
    const strip = dock.querySelector(".rci-views");
    strip.onclick = (e) => {
      const b = e.target.closest?.("[data-view]");
      if (b) setView(b.dataset.view);
    };
    strip.onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      setView(VIEWS[(VIEWS.indexOf(view) + step + VIEWS.length) % VIEWS.length]);
      strip.querySelector(".on")?.focus();
    };
    load();
    update();
  }

  function fail() {
    const say = panel.dock?.querySelector(".rci-say");
    if (say) say.textContent = t("rci.loadError");
  }

  function update() {
    const dock = panel.dock;
    if (!dock) return;
    dock.querySelectorAll("[data-view]").forEach((b) => {
      const on = b.dataset.view === view;
      b.classList.toggle("on", on);
      b.setAttribute("aria-checked", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    if (!doc) {
      dock.querySelector(".rci-say").textContent = t("rci.loading");
      return;
    }
    panel.updateKey(lens, lens.heading);
    const tri = dock.querySelector(".rci-tri");
    tri.hidden = view !== "mix";
    if (!tri.hidden && !tri.firstChild) tri.innerHTML = triangleHtml();
    dock.querySelector(".rci-fold").innerHTML = foldHtml();
    drawMeter();
  }

  function bars(parts, label) {
    const cols = doc.classes.map((c, k) => `<span class="rci-bar${parts[k] < LOW ? " low" : ""}"><i style="height:${parts[k]}%;background:${esc(c.color)}"></i><b>${parts[k]}</b></span>`).join("");
    return `<div class="rci-group"><div class="rci-cols">${cols}</div><span class="rci-cap">${esc(label)}</span></div>`;
  }

  function drawMeter() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const i = shown, m = meter(doc, i);
    const place = i >= 0 && w.raw.owner[i] >= 0 ? placeOf(i) : "";
    // the bars are the hex's pooled figure, so the line names the hex and the municipality is only where it lies
    dock.querySelector(".rci-place").textContent = place ? t("rci.place", { place })
      : t(app.isMobile?.() ? "rci.hintTouch" : "rci.hint");
    const key = doc.classes.map((c) => `<span class="rci-key"><i style="background:${esc(c.color)}"></i>${esc(c.name)}</span>`).join("");
    const box = dock.querySelector(".rci-bars");
    box.innerHTML = `<div class="rci-pair">${m.here ? bars(m.here, t("rci.here")) : ""}${bars(m.spain, t("rci.spain"))}</div><div class="rci-keys">${key}</div>`;
    const said = m.here ? doc.classes.map((c, k) => `${c.name} ${m.here[k]}`).join(", ") : "";
    box.setAttribute("aria-label", t("rci.barsLabel", { here: said || t("rci.noHex"), spain: doc.classes.map((c, k) => `${c.name} ${m.spain[k]}`).join(", ") }));
    const say = dock.querySelector(".rci-say");
    say.innerHTML = m.lines.length ? m.lines.map((s) => `<p>${esc(s)}</p>`).join("")
      : i >= 0 && w.raw.owner[i] >= 0 ? `<p class="muted">${esc(doc.null_label)}</p>` : "";
    const here = dock.querySelector(".rci-here");
    if (here) here.innerHTML = exactHere(i);
    const dot = dock.querySelector(".rci-tri-here"), p = view === "mix" ? mixWeights(doc, i) : null;
    if (dot) {
      dot.style.display = p ? "" : "none";
      if (p) at(p).forEach((v, d) => dot.setAttribute(d ? "cy" : "cx", v.toFixed(2)));
    }
  }

  // --- «Mezcla»'s key: a triangle with a class at each corner, coloured as the map mixes them, a ring where a hex like
  // Spain falls (the centre) and a dot on the hovered or pinned hex --------------------------------------------------
  const at = (p) => [0, 1].map((d) => CORNERS.reduce((a, c, k) => a + c[d] * p[k], 0));
  function triangleHtml() {
    const n = TRI_STEPS, cells = [];
    // barycentric grid: bary(a, b) is a/n of the way to commercial and b/n to industrial
    const bary = (a, b) => [(n - a - b) / n, a / n, b / n];
    const tri = (q) => {
      const p = [0, 1, 2].map((k) => q.reduce((s, v) => s + v[k], 0) / 3);
      const xy = q.map((v) => at(v).map((x) => x.toFixed(2)).join(",")).join(" ");
      const c = css(mixRGB(doc, p)); // stroked in its own colour so no seam shows between neighbours
      cells.push(`<polygon points="${xy}" fill="${c}" stroke="${c}" stroke-width=".4"/>`);
    };
    for (let a = 0; a < n; a++) {
      for (let b = 0; a + b < n; b++) {
        tri([bary(a, b), bary(a + 1, b), bary(a, b + 1)]);
        if (a + b + 2 <= n) tri([bary(a + 1, b), bary(a + 1, b + 1), bary(a, b + 1)]);
      }
    }
    const [cx, cy] = at([1 / 3, 1 / 3, 1 / 3]);
    const label = (k, x, y, anchor) => `<text x="${x}" y="${y}" text-anchor="${anchor}">${esc(doc.classes[k].name)}</text>`;
    return `<svg viewBox="0 0 100 92" role="img" aria-label="${esc(t("rci.mix.key"))}">${cells.join("")}
        <circle cx="${cx.toFixed(2)}" cy="${cy.toFixed(2)}" r="2.6" class="rci-tri-spain"/>
        <circle r="2.2" class="rci-tri-here" style="display:none"/>
        ${label(0, 50, 5, "middle")}${label(1, 0, 89, "start")}${label(2, 100, 89, "end")}</svg>
      <figcaption class="muted">${esc(t("rci.mix.key"))}</figcaption>`;
  }

  // --- the fold: exact figures and where they come from ------------------------------------------------------------
  const exact = (shares) => doc.classes.map((c, k) => `${esc(c.name)} ${pct(shares[k], 1)}`).join(" · ");
  // the hex's pooled shares, then the named municipality's own: the name goes with its own figure
  function exactHere(i) {
    const s = sharesAt(doc, i);
    if (!s) return "";
    const own = municipalAt(doc, w.raw.county?.[i]), place = placeOf(i);
    return `${esc(t("rci.fold.hex"))}: ${exact(s)}` + (own && place
      ? `<br>${esc(t("rci.fold.muni", { place }))}: ${exact(own)}` : "");
  }

  function foldHtml() {
    const o = doc.others, total = o.total, share = (x) => pct(x / total, x / total < SMALL_SHARE ? 3 : 1);
    const uses = doc.classes.map((c) => `<li><b>${esc(c.name)}</b>: ${esc(c.uses.map((u) => t(`rci.use.${u}`)).join(", "))}</li>`).join("");
    const out = [
      ["almacen", o.almacen], ["solar", o.solar], ["publicos", o.publicos], ["otros", o.otros],
    ].map(([k, v]) => `<li>${esc(t(`rci.out.${k}`))}: ${int(v)} (${share(v)})</li>`).join("");
    const vs = doc.value_share;
    const lead = ["c", "i"].map((id) => {
      const c = doc.classes.find((x) => x.id === id);
      const rows = doc.leaders[id].map((m) => `${esc(m.name)} ${pct(m.share, 1)}`).join("; ");
      return `<li><b>${esc(c.name)}</b>: ${rows}</li>`;
    }).join("");
    return `
      <p class="rci-here"></p>
      <p>${esc(t("rci.fold.spain"))}: ${exact(spainShares(doc))}</p>
      <h3>${esc(t("rci.fold.uses"))}</h3><ul>${uses}</ul>
      <h3>${esc(t("rci.fold.out"))}</h3><ul>${out}</ul>
      <p class="muted">${esc(t("rci.fold.total", { n: int(total) }))}</p>
      <h3>${esc(t("rci.fold.value"))}</h3>
      <p>${exact(doc.classes.map((c) => vs[c.id]))}</p>
      <p class="muted">${esc(t("rci.fold.hidden", { n: int(vs.hidden_units) }))}</p>
      <h3>${esc(t("rci.fold.leaders", { n: int(doc.floor) }))}</h3><ul>${lead}</ul>
      <p class="muted">${esc(t("rci.fold.source", { vintage: doc.vintage }))}</p>`;
  }
}
