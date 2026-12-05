// «Accidentes con animales» / "Accidents with animals", on a map whose data has choques_animales.json (Spain; DECISIONS
// A391-A393, E701-E703). The DGT's rows are traffic accidents with an animal involved; the code calls them crashes.
//
//   lens "choques_animales" in the Fauna group, after «Jabalíes cazados» (caza_jabali): the DGT's 2025 accidents placed
//     in each hex for the panel's filter (animal, month, hour), on a square-root scale from 0 to the 98th percentile of
//     the hexes with one (model.domain), recomputed for each filter, so 0 alone has the bottom colour. Land hexes of Cataluña and the País Vasco are null
//     (the DGT publishes neither); every other land hex has a count, 0 included. Its tooltip names the animal and the
//     road with the most crashes, with their km; on a hex with none, the crashes of its province left unplaced.
//   mode "choques" (app/lensPanel.js): the animal buttons, the month and hour strips (every crash of the filter,
//     placed or not, for Spain or the province of the clicked hex; a click on a bar filters, a second click clears),
//     the game-voice lines (model.lines), the roads with the most crashes (a click flies to that road's busiest hex),
//     a button to «Jabalíes cazados» and the «Cazador y presa» panel, and the fold with the exact figures and sources.
//     A click on a land hex picks its province for the strips and lines; a second click goes back to Spain.
//   URL hash: #lens=choques_animales&choque_animal=jabali&choque_mes=11&choque_hora=20 (each left out when it is all).
//     Until the panel shows the file, a key's value waits in `wanted` and the panel opens on it; a link that names the
//     lens opens the panel through lensPanel, and only a link without a lens key opens it from here.
// choques_animales.json loads the first time the lens opens. A filter change replaces the lens's `values` and repaints
// once with refreshLens(): no overlay, so A18 / A26 stay intact.
import { country } from "../../app/country.js";
import { retrying } from "../../app/data.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, int } from "../../format.js";
import { setClickHint } from "../../ui/tooltip.js";
import * as M from "./model.js";

const FILE = "choques_animales";
const MODE = "choques";
const LENS_ID = "choques_animales";
const ANCHOR = "caza_jabali"; // the lens it follows in the picker and the panel's button to the hunting panel
const FLY_R = 70; // the camera's scale on a road's hex: FLY_R / the hex radius, the City View's zoom
const KEYS = { sp: "choque_animal", month: "choque_mes", hour: "choque_hora" };
const STRIP = { w: 328, h: 64, top: 4, bottom: 14, left: 2, right: 2 };

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const anchor = app.lensById.get(ANCHOR);
  const owner = app.w.raw.owner;
  const names = app.w.raw.states.map((s) => s.name);
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "fauna", name: t("choques.lens"), emoji: "🦌", source: "dgt_animales",
    also_sources: ["ign_hitos"], format: "int", unit: t("choques.unit"), unit_one: t("choques.unitOne"), scale: "sqrt",
    domain: [0, 2],
    higher_is: "neutral", touch_details: true, ramp: anchor?.ramp ?? ["#222", "#ddd"],
    description: t("choques.loading"), null_label: t("choques.loading"), values: new Array(owner.length).fill(null),
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;

  let doc = null, token = 0;
  let filter = M.ALL, place = null; // the panel's filter, and the province (owner index) of its strips, or null
  let ready = false; // the panel is open and shows the file
  let wanted = {}; // what a link named before the panel was ready

  // A failed load is asked again on the next open.
  const load = retrying(() => app.loadData(FILE).catch(() => null).then((d) => {
    if (!d?.crashes?.cell || d.provinces?.length !== names.length) return null;
    doc = d;
    return doc;
  }));

  lens.tip = (i) => (doc && lens.values[i] != null ? M.tipLines(doc, i, filter, owner[i] >= 0 ? owner[i] : null) : null);

  function paint() {
    const values = M.cellValues(doc, owner, filter);
    Object.assign(lens, {
      values, domain: M.domain(values), ramp: doc.lens.ramp, description: doc.lens.description, note: doc.lens.note,
      null_label: doc.lens.out_label, heading: heading(),
    });
    if (ours()) app.refreshLens();
    else app.requestDraw();
  }

  // The lens's name with the filter: «Accidentes con animales · jabalí · noviembre · 20:00».
  function heading() {
    const parts = [lens.name];
    if (filter.sp != null) parts.push(t(`choques.sp.${doc.species[filter.sp].id}`).toLowerCase());
    if (filter.month != null) parts.push(t(`choques.monthMid.${filter.month}`));
    if (filter.hour != null) parts.push(`${filter.hour}:00`);
    return parts.join(" · ");
  }

  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("choques.title"),
    open(dock) {
      dock.innerHTML = `${panelHead(t("choques.title"), t("choques.close"))}<p class="muted">${esc(t("choques.loading"))}</p>`;
      const my = ++token;
      load().then((d) => {
        if (my !== token || !panel.dock) return;
        if (!d) {
          dock.innerHTML = `${panelHead(t("choques.title"), t("choques.close"))}<p class="muted">${esc(t("choques.loadError"))}</p>`;
          return;
        }
        const linked = M.parseFilter(doc, wanted);
        wanted = {};
        filter = linked ?? M.ALL;
        ready = true;
        paint();
        render();
        app.hash.update();
        offHint ||= setClickHint(clickHint);
      });
    },
    close() {
      token++;
      ready = false;
      place = null;
      wanted = {};
      offHint?.();
      offHint = null;
    },
  });

  function set(next, { hash = true } = {}) {
    filter = { ...filter, ...next };
    paint();
    render();
    if (hash) app.hash.update();
  }

  // A key of a link is ours unless the link names another lens. A link without a lens key opens the panel here; one
  // that names the lens has lensPanel open it (opening it here too could run before the core lens key is applied).
  // A value the file does not have is dropped and the link says so.
  const fromLink = () => {
    const l = app.hash.value("lens");
    if (l != null && l !== LENS_ID) return false;
    if (l == null && app.mode !== MODE) app.setMode(MODE);
    return true;
  };
  for (const [key, name] of Object.entries(KEYS)) {
    app.hash.register(name, {
      get: () => (!panel.dock ? null : ready ? M.hashOf(doc, filter)[key] : wanted[key] ?? null),
      set(v) {
        if (v != null && !fromLink()) return;
        if (!ready) { // the panel opens on it (open() reads `wanted`)
          wanted[key] = v;
          return;
        }
        const x = v == null ? null : M.parseFilter(doc, { [key]: v })?.[key];
        if (v != null && x == null) return app.hash.update();
        if (filter[key] !== x) set({ [key]: x }, { hash: false });
      },
    });
  }

  // A click on a land hex picks its province for the strips and lines; on the same province, Spain again. The
  // tooltip's last line says so while the panel is open.
  let offHint = null;
  const clickHint = (cell) => {
    const o = owner[cell];
    if (o == null || o < 0 || !doc?.provinces[o]) return null;
    return t(place === o ? "choques.clickSpain" : "choques.clickProvince", { name: names[o] });
  };
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc || ev.state == null || ev.cell < 0) return false;
    place = place === ev.state || !doc.provinces[ev.state] ? null : ev.state;
    render();
    return true;
  });

  function strip(counts, key, labels) {
    const top = Math.max(1, ...counts), n = counts.length;
    const w = (STRIP.w - STRIP.left - STRIP.right) / n, base = STRIP.h - STRIP.bottom;
    const y = (v) => STRIP.top + (1 - v / top) * (base - STRIP.top);
    const on = filter[key];
    const first = key === "month" ? 1 : 0;
    const bars = counts.map((v, k) => {
      const value = k + first, pressed = on === value;
      return `<rect class="ch-bar${on != null && !pressed ? " ch-off" : ""}" data-${key}="${value}" x="${(STRIP.left + k * w + 0.5).toFixed(1)}"
        y="${y(v).toFixed(1)}" width="${Math.max(1, w - 1).toFixed(1)}" height="${(base - y(v)).toFixed(1)}"><title>${esc(labels(k, v))}</title></rect>`;
    }).join("");
    const ticks = counts.map((_, k) => (key === "month" || k % 6 === 0
      ? `<text class="wk-axis" x="${(STRIP.left + (k + 0.5) * w).toFixed(1)}" y="${STRIP.h - 3}" text-anchor="middle">${esc(
        key === "month" ? t(`choques.monthShort.${k + 1}`) : `${k}`)}</text>` : "")).join("");
    const caption = t(`choques.strip.${key}`);
    return `<figure class="wk-chart ch-strip"><svg viewBox="0 0 ${STRIP.w} ${STRIP.h}" role="img" aria-label="${esc(caption)}">${bars}${ticks}</svg>
      <figcaption class="muted">${esc(caption)}</figcaption></figure>`;
  }

  function render() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const l = lang();
    const { months, hours } = M.strips(doc, filter, place);
    const tot = M.totals(doc, filter, place);
    const roads = M.topRoads(doc, filter, place);
    const spBtn = (k) => `<button type="button" class="tl-btn" data-sp="${k}" aria-pressed="${filter.sp === k}">${esc(
      k == null ? t("choques.sp.all") : t(`choques.sp.${doc.species[k].id}`))}</button>`;
    const buttons = [null, ...doc.species.map((s, k) => (s.kind === "unknown" ? null : k)).filter((k) => k != null)];
    const where = place == null ? t("choques.spain") : names[place];
    const roadRows = roads.map((r, k) => `<li><button type="button" class="wk-row" data-road="${k}" ${r.cell < 0 ? "disabled" : ""}
      title="${esc(t("choques.flyTo"))}"><span class="wk-name">${esc(r.road)}</span><span class="wk-val">${esc(int(r.n))}</span>
      <span class="muted">${esc(names[r.prov])}</span></button></li>`).join("");
    const hunted = app.lensById.get(ANCHOR);
    dock.innerHTML = `
      ${panelHead(t("choques.title"), t("choques.close"))}
      <p class="muted">${esc(t("choques.intro"))}</p>
      ${panelKey()}
      <div class="cz-btns" role="group" aria-label="${esc(t("choques.animal"))}">${buttons.map(spBtn).join("")}</div>
      <p class="wk-big"><b>${esc(where)}</b> ${esc(t(tot.total === 1 ? "choques.count1" : "choques.count", { n: int(tot.total) }))}</p>
      ${place == null ? `<p class="muted ch-hint">${esc(t("choques.pickHint"))}</p>`
        : `<div class="cz-btns"><button type="button" class="tl-btn" data-spain>${esc(t("choques.backToSpain"))}</button></div>`}
      ${M.lines(doc, filter, place, l).map((s) => `<p class="cz-top">${esc(s)}</p>`).join("")}
      ${strip(months, "month", (k, v) => `${t(`choques.month.${k + 1}`)}: ${int(v)}`)}
      ${strip(hours, "hour", (k, v) => `${k}:00–${k + 1}:00: ${int(v)}`)}
      ${filter.month != null || filter.hour != null ? `<div class="cz-btns"><button type="button" class="tl-btn" data-clear>${esc(t("choques.clear"))}</button></div>` : ""}
      <h3 class="tl-h3">${esc(t("choques.roads"))}</h3>
      ${roads.length ? `<ol class="wk-list">${roadRows}</ol>` : `<p class="muted">${esc(t("choques.noRoads"))}</p>`}
      ${hunted ? `<p class="tl-note">${esc(t("choques.hunting"))}</p>
      <div class="cz-btns"><button type="button" class="tl-btn" data-hunt>${esc(hunted.name)}</button></div>` : ""}
      <p class="tl-note muted">${esc(t("choques.caveat"))}</p>
      <details class="cz-exact"><summary>${esc(t("choques.exact"))}</summary>${fold()}</details>`;
    dock.querySelectorAll("[data-sp]").forEach((b) => (b.onclick = () => set({ sp: b.dataset.sp === "null" ? null : +b.dataset.sp })));
    dock.querySelectorAll("[data-month]").forEach((b) => (b.onclick = () => set({ month: filter.month === +b.dataset.month ? null : +b.dataset.month })));
    dock.querySelectorAll("[data-hour]").forEach((b) => (b.onclick = () => set({ hour: filter.hour === +b.dataset.hour ? null : +b.dataset.hour })));
    dock.querySelector("[data-clear]")?.addEventListener("click", () => set({ month: null, hour: null }));
    dock.querySelector("[data-spain]")?.addEventListener("click", () => { place = null; render(); });
    dock.querySelector("[data-hunt]")?.addEventListener("click", () => app.setLens(hunted));
    dock.querySelectorAll("[data-road]").forEach((b) => (b.onclick = () => {
      const r = roads[+b.dataset.road], g = app.w.grid;
      if (r.cell >= 0) app.flyTo(g.cx(r.cell), g.cy(r.cell), Math.max(app.cam.scale, FLY_R / g.R), 700);
    }));
    if (ours()) panel.updateKey(lens, lens.heading || lens.name);
  }

  // The exact figures: the year's totals and victims, each animal, what was placed and what was not, and the sources.
  function fold() {
    const v = doc.victims, n = doc.crashes.cell.length, placed = doc.crashes.cell.filter((c) => c >= 0).length;
    const bySp = M.totals(doc, M.ALL).bySp;
    const sp = doc.species.map((s, k) => `${t(`choques.sp.${s.id}`)} ${int(bySp[k])}`).join(" · ");
    const reasons = Object.entries(doc.unplaced).filter(([, c]) => c)
      .map(([r, c]) => `${t(`choques.why.${r}`)} ${int(c)}`).join(" · ");
    const provs = doc.provinces.map((p, k) => (p && Object.keys(p.unplaced).length
      ? [names[k], Object.values(p.unplaced).reduce((a, b) => a + b, 0)] : null)).filter(Boolean)
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], country().locale))
      .map(([name, c]) => `<tr><th scope="row">${esc(name)}</th><td>${esc(int(c))}</td></tr>`).join("");
    const a = doc.agreement;
    const p = (key, vars = {}) => `<p class="tl-note muted">${esc(t(`choques.fold.${key}`, vars))}</p>`;
    return p("total", { n: int(n), damage: int(n - v.crashes), victims: int(v.crashes) })
      + p("victims", { dead: int(v.dead30), hospital: int(v.hospital), light: int(v.light) })
      + p("species", { list: sp })
      + p("placed", { placed: int(placed), n: int(n) })
      + p("unplaced", { list: reasons }) + p("byProvince")
      + `<div class="cz-scroll"><table class="cz-table"><tbody>${provs}</tbody></table></div>`
      + p("agreement", { with: int(a.with_muni), inside: int(a.inside), within2: int(a.within2), within5: int(a.within5), beyond5: int(a.beyond5) })
      + p("how")
      + `<p class="tl-note muted">${esc(doc.lens.scope)}</p><p class="tl-note muted">${esc(doc.lens.credit)}</p>`;
  }
}
