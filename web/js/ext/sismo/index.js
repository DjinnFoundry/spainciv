// «¿Aguanta tu casa?» / "Will your house hold?", on a map whose data has sismo.json (Spain; DECISIONS A272-A273,
// E572-E575).
//
//   lens "sismo" in the hazards group, after the wildfires: each land hex takes the IGN's peak ground acceleration for
//     a 475-year return period at its centre (square-root scale from 0 to the highest land hex, E572); its tooltip
//     adds the earthquakes of intensity VII or more whose epicentre is in the hex
//   lens "viviendas_antes" in the daily-life group, after home ownership: the share of main dwellings built before the
//     chosen cut (INE, Census 2021), by listed municipality or rest of province; its name carries the cut and its
//     domain fits the hexes at that cut (model.fitDomain, E573)
//   mode "sismo" (app/lensPanel.js): the dock, opened by either lens; a Ground | Houses switch moves between them and
//     keeps it open. The answer to the title (this map cannot tell), the earthquakes' key and switch, the cut chips
//     (on the houses lens only), the card of a clicked hex (ringed on the map; ground, houses and the province's
//     earthquakes, side by side and never combined), Spain's line and the strongest earthquakes without one, and a
//     fold with the exact figures, the rules and the sources. On a phone the dock is the bottom sheet with the lens's
//     colour key (panelKey).
//   overlay "sismo-quakes": while the panel is open and the switch is on, a ring on each hex with an earthquake,
//     bigger the stronger it was, over either lens: timeline/dots.js with `ring` (hollow, so the hex colour shows
//     through) and at every zoom.
//   URL hash: #lens=sismo or #lens=viviendas_antes, &sismo_corte=1971; the default cut is left out.
// sismo.json loads the first time the panel opens. A cut change replaces the houses lens's `values` and repaints with
// refreshLens() only, so A18 and A26 stay intact. The rules live in model.js.
import { country } from "../../app/country.js";
import { flyToCells } from "../../app/flyToCells.js";
import { dotsOverlay } from "../timeline/dots.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { esc, fixed, int, pct } from "../../format.js";
import * as M from "./model.js";

const FILE = "sismo";
const MODE = "sismo";
const KEY = "sismo_corte";
const IDS = { ground: "sismo", houses: "viviendas_antes" };
const AFTER = { ground: "wildfires", houses: "homeownership" };
const FLY_SCALE = 2.4; // css px per km at most when an earthquake's hex flies into view
const TOP_QUAKES = 12; // the strongest earthquakes listed without a hex
const DOT = { min: 2.5, per: 1.1, max: 7 }; // ring radius in css px: min + per × log2(weight) (model.dotCells)
const RING = "rgba(255,244,214,.95)";
const BAR_BEFORE = M.HOUSES_RAMP[4], BAR_AFTER = "rgba(255,244,214,.28)"; // the card's bars: built before / after the cut

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const n = app.w.raw.owner.length;
  const locale = country().locale;
  const anchor = (k) => app.lensById.get(AFTER[k]);
  const ground = {
    id: IDS.ground, group: anchor("ground")?.group ?? "hazards", name: t("sismo.ground.lens"), emoji: "〰️",
    format: "float", decimals: 2, unit: "g", unit_in_value: true, scale: "sqrt", domain: [0, 0.3], higher_is: "neutral",
    source: "ign_peligrosidad", description: t("sismo.ground.desc"), ramp: M.GROUND_RAMP,
    values: new Array(n).fill(null), null_label: t("sismo.loading"), click_hint: t("sismo.clickHint"),
  };
  const houses = {
    id: IDS.houses, group: anchor("houses")?.group ?? "life", name: t("sismo.houses.lensBare"), emoji: "🏚️",
    format: "pct", decimals: 0, scale: "linear", domain: [0, 1], higher_is: "neutral",
    unit: t("sismo.houses.unit"), source: "ine_censo_viviendas", description: t("sismo.houses.desc"),
    ramp: M.HOUSES_RAMP, values: new Array(n).fill(null), null_label: t("sismo.loading"), click_hint: t("sismo.clickHint"),
  };
  app.addLens(ground, { after: anchor("ground")?.id });
  app.addLens(houses, { after: anchor("houses")?.id });
  const lenses = [ground, houses];
  const ours = () => lenses.includes(app.state.lens);

  let doc = null, byCode = new Map(), cut = null, wanted = null, picked = null, token = 0, el = {}, mark = null, dots = [];
  let showDots = true;
  const loading = () => (doc ? Promise.resolve(doc) : app.loadData(FILE).catch(() => null).then((d) => {
    if (!d?.pga || !d.units || d.pga.length !== n) return null;
    doc = d;
    dots = M.dotCells(doc);
    byCode = new Map(doc.units.map((u) => [u.code, u]));
    Object.assign(ground, { values: M.pgaValues(doc), domain: [0, doc.pga_domain[1] / M.MILLI], note: doc.notes.pga,
                            null_label: t("sismo.none") });
    return doc;
  }));

  // --- the lenses --------------------------------------------------------------------------------------------------
  ground.tip = (i) => (doc ? M.quakeTip(doc, i) : null);
  houses.tip = (i) => {
    const k = doc?.unit_of[i];
    if (k == null) return null;
    const u = doc.units[k];
    const s = M.share(doc, u, cut);
    return s == null ? null : t("sismo.tip.unit", { name: u.name, pct: pct(s, 0) });
  };

  function paintHouses() {
    const values = M.hexValues(doc, cut);
    Object.assign(houses, { values, domain: M.fitDomain(values), name: t("sismo.houses.lens", { year: cut }),
                            null_label: t("sismo.none"), note: doc.notes.units });
    if (app.state.lens === houses) app.refreshLens();
  }

  function choose(next, { hash = true } = {}) {
    if (!doc || !doc.cuts.includes(next)) return;
    cut = next;
    paintHouses();
    render();
    if (hash) app.hash.update();
  }

  // --- the earthquakes' rings --------------------------------------------------------------------------------------
  const overlay = dotsOverlay(app, { id: "sismo-quakes", z: 40, active: () => !!doc && showDots && ours() && !!panel.dock,
                                     cells: () => dots, size: DOT, ring: RING, hideZoomed: false });
  let offDots = null;

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("sismo.title"), t("sismo.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lenses, {
    mode: MODE, label: t("sismo.title"),
    open(dock) {
      message(dock, "sismo.loading");
      offDots = app.registerOverlay(overlay);
      const my = ++token;
      loading().then((d) => {
        if (my !== token || !panel.dock) return;
        if (!d) return message(dock, "sismo.loadError");
        cut = doc.cuts.includes(wanted) ? wanted : doc.default_cut; // a cut the file lacks: the default
        wanted = null;
        if (app.state.lens === ground) app.refreshLens(); // the houses lens repaints in paintHouses()
        paintHouses();
        build();
        render();
        app.hash.update();
      });
    },
    close() {
      token++;
      offDots?.();
      offDots = null;
      unmark();
      el = {};
      wanted = picked = null;
    },
  });

  // A link's cut opens the panel unless the link names another lens; a missing key is the default cut.
  app.hash.register(KEY, {
    get() {
      if (!panel.dock) return null;
      if (!doc || cut == null) return wanted != null ? String(wanted) : null;
      return M.hashOf(doc, cut);
    },
    set(v) {
      const l = app.hash.value("lens");
      if (!Object.values(IDS).includes(l) && (l != null || v == null)) return;
      if (!doc) {
        wanted = v != null && /^\d{4}$/.test(v) ? +v : null;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      const value = v == null ? doc.default_cut : M.parseCut(v, doc);
      if (value == null) return app.hash.update(); // a cut the file does not have: the link shows the one on screen
      if (app.mode !== MODE) app.setMode(MODE);
      if (value !== cut) choose(value, { hash: false });
    },
  });

  // A click on a land hex shows its card; the sea or abroad leaves the card as it is.
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc) return false;
    const cell = ev.city ? ev.city.cell : ev.cell;
    if (cell == null || cell < 0 || app.w.raw.owner[cell] < 0) return true;
    picked = cell;
    unmark();
    mark = { cells: new Set([cell]) };
    app.setHighlight(mark);
    render();
    return true;
  });

  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }

  // --- the dock ----------------------------------------------------------------------------------------------------
  function build() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const chips = doc.cuts.map((c) => `<button type="button" class="wk-btn" data-cut="${c}" aria-pressed="false">${c}</button>`).join("");
    const switches = ["ground", "houses"].map((k) => `<button type="button" class="wk-btn" data-lens="${IDS[k]}" aria-pressed="false">${esc(t(`sismo.switch.${k}`))}</button>`).join("");
    const links = Object.keys(doc.links).map((k) => `<a href="${esc(doc.links[k])}" target="_blank" rel="noopener">${esc(t(`sismo.link.${k}`))}</a>`).join(" · ");
    dock.innerHTML = `
      ${panelHead(t("sismo.title"), t("sismo.close"))}
      <p>${esc(t("sismo.answer"))}</p>
      <div class="wk-jumps av-ctl" role="group" aria-label="${esc(t("sismo.switchLabel"))}" data-switch>${switches}</div>
      ${panelKey()}
      <div class="wk-jumps av-ctl"><button type="button" class="wk-btn" data-dots aria-pressed="true">${esc(t("sismo.dots"))}</button></div>
      <p class="muted wk-note">${esc(t("sismo.dotsKey"))}</p>
      <div data-cutbox>
        <h3 class="wk-h3">${esc(t("sismo.cuts"))}</h3>
        <div class="wk-jumps av-ctl" role="group" aria-label="${esc(t("sismo.cuts"))}" data-cuts>${chips}</div>
      </div>
      <div data-site></div>
      <details class="mu-details">
        <summary>${esc(t("sismo.exactTitle"))}</summary>
        <p class="muted wk-note">${esc(doc.notes.no_index)}</p>
        <div data-exact></div>
        <h3 class="wk-h3">${esc(t("sismo.rules"))}</h3>
        <p class="muted wk-note">${esc(doc.rules)}</p>
        <ul class="cv-list muted wk-note">${["pga", "floor", "units", "intensity", "before_1370"].map((k) => `<li>${esc(doc.notes[k])}</li>`).join("")}</ul>
        <p class="muted wk-note">${esc(t("sismo.credit"))}</p>
        <p class="muted wk-note">${esc(doc.vintage)}</p>
        <p class="muted wk-note">${links}</p>
      </details>`;
    const q = (s) => dock.querySelector(s);
    el = { site: q("[data-site]"), exact: q("[data-exact]"), cuts: q("[data-cuts]"), switch: q("[data-switch]"),
           cutbox: q("[data-cutbox]"), dots: q("[data-dots]") };
    el.dots.onclick = () => {
      showDots = !showDots;
      el.dots.setAttribute("aria-pressed", String(showDots));
      app.requestDraw();
    };
    el.cuts.onclick = (e) => {
      const b = e.target.closest?.("[data-cut]");
      if (b) choose(+b.dataset.cut);
    };
    el.switch.onclick = (e) => {
      const b = e.target.closest?.("[data-lens]");
      if (b) app.setLens(lenses.find((l) => l.id === b.dataset.lens));
    };
    el.site.onclick = (e) => {
      if (e.target.closest?.("[data-unpick]")) {
        picked = null;
        unmark();
        return render();
      }
      const c = e.target.closest?.("[data-cell]")?.dataset.cell;
      if (c == null) return;
      unmark();
      mark = flyToCells(app, [+c], FLY_SCALE);
    };
  }

  // The map's name of a hex: the listed municipality whose unit it is (one may have claimed it, E573), else the
  // municipality at its centre, else its province.
  const hexName = (cell) => {
    const k = doc.unit_of[cell], unit = k == null ? null : doc.units[k];
    if (unit && !unit.rest_of) return unit.name;
    const c = app.w.raw.county[cell];
    return c >= 0 ? app.w.raw.counties[c].name : app.w.raw.states[app.w.raw.owner[cell]].name;
  };

  // A magnitude with its type as the catalogue gives it: «magnitud 5,1 (Mw)», «magnitud 5,7 (Mw estimada)».
  const magText = (qk) => qk.mag == null ? "" : ` · ${t(qk.mag_type ? (qk.mag_est ? "sismo.quake.magEst" : "sismo.quake.mag")
    : "sismo.quake.magNoType", { mag: fixed(qk.mag, 1), type: qk.mag_type })}`;

  // A row leads with the map's municipality; the catalogue's own place («NE LORCA.MU») follows, as it writes it.
  const quakeRow = (qk) => {
    const day = new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })
      .format(new Date(qk.date + "T00:00:00Z"));
    return `<li><button type="button" class="wk-row" data-cell="${qk.cell}" title="${esc(t("sismo.quake.show"))}">
      <span class="wk-name">${esc(hexName(qk.cell))}</span><span class="wk-val">${esc(qk.int)}</span>
      <span class="wk-amt muted">${esc(day)}${esc(magText(qk))} · ${esc(t("sismo.quake.place", { place: qk.place }))}</span></button></li>`;
  };

  // «Sin Cartagena, Lorca, Molina de Segura y Murcia»: the listed municipalities a rest of province leaves out; and
  // those it keeps because they have no hex (E573).
  const list = (names) => new Intl.ListFormat(locale, { type: "conjunction" }).format(names);
  const restLine = (unit) => [
    unit.rest_of.length ? t("sismo.site.restOf", { list: list(unit.rest_of.map((c) => byCode.get(c)?.name ?? c)) }) : "",
    unit.with ? t("sismo.site.restWith", { list: list(unit.with) }) : "",
  ].filter(Boolean).join(" ");

  function siteCard(cell) {
    const l = lang();
    const k = doc.unit_of[cell], unit = k == null ? null : doc.units[k];
    const prov = app.w.raw.states[app.w.raw.owner[cell]];
    const quakes = doc.quakes.filter((qk) => qk.province === prov.fips);
    const groundText = M.groundLine(doc, cell, l) ?? t("sismo.site.noGround");
    const homes = unit ? M.housesLine(doc, unit, cut, l) : null;
    const rows = unit ? M.bars(doc, unit, cut) : [];
    const top = Math.max(...rows.flatMap((b) => [b.share, b.spain])) || 1;
    const w = (v) => `${(100 * v / top).toFixed(1)}%`;
    const bars = rows.map((b) => `<li class="wk-row wk-fixed">
        <span class="wk-name">${esc(b.name)}</span><span class="wk-val">${esc(pct(b.share, 0))}</span>
        <span class="wk-bar" style="position:relative"><i style="width:${w(b.share)};background:${b.before ? BAR_BEFORE : BAR_AFTER}"></i>
        <i style="position:absolute;top:0;left:0;height:100%;width:${w(b.spain)};background:none;box-shadow:inset 0 0 0 2px rgba(255,244,214,.9)"></i></span></li>`).join("");
    return `
      <h3 class="wk-h3">${esc(t("sismo.site.title", { name: hexName(cell) }))}</h3>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:4px 14px">
        <section><h3 class="wk-h3">${esc(t("sismo.site.groundHead"))}</h3><p>${esc(groundText)}</p></section>
        <section><h3 class="wk-h3">${esc(t("sismo.site.housesHead"))}</h3>
          <p>${esc(homes ?? t("sismo.site.noHouses"))}</p>
          ${unit?.rest_of && restLine(unit) ? `<p class="muted wk-note">${esc(restLine(unit))}</p>` : ""}
        </section>
      </div>
      ${unit ? `<p class="muted wk-note">${esc(t("sismo.barsNote", { year: cut }))}</p><ol class="wk-list">${bars}</ol>` : ""}
      <h3 class="wk-h3">${esc(t("sismo.site.quakesHead", { name: prov.name }))}</h3>
      ${quakes.length ? `<ol class="wk-list">${quakes.map(quakeRow).join("")}</ol>` : `<p class="muted">${esc(t("sismo.site.noQuakes"))}</p>`}
      <div class="wk-jumps"><button type="button" class="wk-btn" data-unpick>${esc(t("sismo.site.clear"))}</button></div>`;
  }

  function spainCard() {
    const top = M.byIntensity(doc.quakes).slice(0, TOP_QUAKES);
    return `
      <p>${esc(M.spainLine(doc, cut, lang()))}</p>
      <p class="muted wk-note">${esc(t("sismo.pick"))}</p>
      <h3 class="wk-h3">${esc(t("sismo.strongest"))}</h3>
      <ol class="wk-list">${top.map(quakeRow).join("")}</ol>`;
  }

  function exact(cell) {
    const prov = cell == null ? null : app.w.raw.states[app.w.raw.owner[cell]];
    const k = cell == null ? null : doc.unit_of[cell];
    const unit = k == null ? doc.spain : doc.units[k];
    const name = k == null ? t("sismo.spainName") : unit.name;
    const rows = doc.bands.map((b, j) => `<li class="wk-row wk-fixed"><span class="wk-name">${esc(b.name)}</span>
      <span class="wk-val">${int(unit.principal[j])}</span></li>`).join("");
    const pga = cell == null || doc.pga[cell] == null ? "" : `<p class="muted wk-note">${esc(t("sismo.exact.pga",
      { g: fixed(doc.pga[cell] / M.MILLI, 3) }))}</p>`;
    const p = prov && doc.provinces[prov.fips]?.pga;
    const spread = p ? `<p class="muted wk-note">${esc(t("sismo.exact.province", { name: prov.name,
      min: fixed(p[0] / M.MILLI, 3), mid: fixed(p[1] / M.MILLI, 3), max: fixed(p[2] / M.MILLI, 3) }))}</p>` : "";
    return `${pga}${spread}
      <p class="muted wk-note">${esc(t("sismo.exact.houses", { name, total: int(unit.total), known: int(unit.total - unit.no_consta),
        none: int(unit.no_consta) }))}</p>
      <ol class="wk-list">${rows}</ol>`;
  }

  function render() {
    if (!doc || !el.site || cut == null) return;
    const dock = panel.dock;
    dock.querySelectorAll("[data-cut]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.cut === cut)));
    dock.querySelectorAll("[data-lens]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lens === app.state.lens?.id)));
    el.cutbox.hidden = app.state.lens !== houses; // a cut changes only the houses lens
    el.site.innerHTML = picked == null ? spainCard() : siteCard(picked);
    el.exact.innerHTML = exact(picked);
    const l = app.state.lens;
    if (ours()) panel.updateKey(l, l.name);
  }

  app.on("lens", (l) => { if (lenses.includes(l) && panel.dock) render(); });
}
