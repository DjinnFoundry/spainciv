// Energy & Resources advisor: the mapped power sites, mines and oil & gas plays.
import { esc, fin } from "../core/util.js";
import { fmtValue, mw, int, count3, fixed } from "../core/fmt.js";
import { barList, shareBar, stackedBars, sizeLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, chips, sourcesHtml } from "../core/view.js";
import { frameBox, focusPoint } from "../core/frame.js";
import { glyph } from "../../../ui/icon.js";
import { lang, t, usOr } from "../../../i18n.js";
import { country } from "../../../app/country.js";
import { mountOutages } from "./energyOutages.js";

const GROUPS = [
  { id: "thermal", types: ["nuclear", "coal_plant", "gas_plant", "oil_plant", "geothermal"] },
  { id: "water", types: ["hydro", "pumped_storage"] },
  { id: "renew", types: ["wind", "solar", "battery"] },
  { id: "mines", types: ["coal_mine", "gold", "copper", "iron", "silver", "platinum", "molybdenum", "lead_zinc", "rare_earths", "uranium", "tungsten", "tin_tantalum", "potash", "fluorite", "celestine", "magnesite", "sodium_sulfate"] },
  { id: "plays", types: ["oil", "gas"] },
];
const groupLabel = (g) => t(`adv.energy.g.${g.id}`);
// Spain's energy lenses (pipeline/build/spain_renewables.py); the section that reads them shows only where all three exist.
export const RENEW_LENSES = ["wind_speed", "solar_ghi", "renewables_mw"];
export const LENSES = RENEW_LENSES; // their values load before the view mounts (advisors/index.js)

/** Per province (owner index): the hex mean of wind and irradiation and the Σ MW of the installed lens, from the
 *  lenses' hex values (a hex without a plant is null). `mw` is null for the lens's `partial_states`, whose total the
 *  sources cannot give (the Canary Islands). */
export function renewablesByProvince([wind, sun, power], owner, provinces) {
  const acc = Array.from({ length: provinces }, () => ({ w: 0, nw: 0, s: 0, ns: 0, mw: 0 }));
  for (let i = 0; i < owner.length; i++) {
    const a = acc[owner[i]];
    if (!a) continue;
    if (wind.values[i] != null) { a.w += wind.values[i]; a.nw++; }
    if (sun.values[i] != null) { a.s += sun.values[i]; a.ns++; }
    if (power.values[i] != null) a.mw += power.values[i];
  }
  const partial = new Set(power.partial_states || []);
  return acc.map((a, k) => ({ wind: a.nw ? a.w / a.nw : null, sun: a.ns ? a.s / a.ns : null, mw: partial.has(k) ? null : a.mw }));
}

/** The section "Wind, sun and capacity by province", only where the map has all three energy lenses: their list, or
 *  null with `el` untouched (the US map). */
export function renewSection(el, { app, states, link, region }) {
  const renew = RENEW_LENSES.map((id) => app.lensById?.get(id));
  if (!renew.every(Boolean)) return null;
  const rBody = section(el, { title: t("adv.energy.renew.title"), kicker: t("adv.energy.renew.kicker"), note: esc(t("adv.energy.renew.note")) });
  const per = renewablesByProvince(renew, app.w.raw.owner, states.length);
  const rows = states.map((s, i) => ({ key: s.abbr, name: s.name, idx: i, ...per[i] }));
  createTable(rBody, {
    caption: t("adv.energy.renew.caption"),
    rank: true,
    columns: [
      { key: "name", label: region, align: "l", width: "minmax(0,1.5fr)", value: (r) => r.name },
      { key: "wind", label: t("adv.energy.renew.wind"), title: t("adv.energy.renew.windTitle"), value: (r) => r.wind, text: (r) => (fin(r.wind) ? `${fixed(r.wind, 1)} m/s` : "–") },
      { key: "sun", label: t("adv.energy.renew.sun"), title: t("adv.energy.renew.sunTitle"), value: (r) => r.sun, text: (r) => (fin(r.sun) ? int(Math.round(r.sun)) : "–") },
      { key: "mw", label: t("adv.energy.renew.mw"), title: t("adv.energy.renew.mwTitle"), value: (r) => r.mw, text: (r) => (fin(r.mw) ? mw(r.mw) : "–") },
    ],
    rows,
    sort: { key: "mw", dir: "desc" },
    maxHeight: 320,
    onHover: (r) => link.hover(r ? { states: new Set([r.idx]), dimOthers: true, label: r.name } : null),
    onClick: (r) => {
      const b = app.highlightBounds({ states: new Set([r.idx]) });
      if (b) frameBox(app, b, { pad: 30, maxScale: 2.6 });
    },
  });
  const blank = rows.filter((r) => r.mw == null).map((r) => r.name);
  if (blank.length) rBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.energy.renew.partial", { list: new Intl.ListFormat(lang(), { type: "conjunction" }).format(blank), label: renew[2].partial_label || "" }))}</p>`);
  return renew;
}
const nSites = (n) => t("adv.energy.nSites", { n, count: int(n) });

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const res = app.data.resources;
  if (!res) {
    el.innerHTML = `<p class="adv-empty pad">${t("adv.energy.none")}</p>`;
    return {};
  }
  const types = res.types;
  const typeById = new Map(types.map((ty) => [ty.id, ty]));
  const items = res.items.map((it, i) => ({ ...it, idx: i, key: String(i) }));
  const nat = res.summary?.national || {};
  const isMW = (id) => typeById.get(id)?.unit === "MW";
  const mwTypes = types.filter((ty) => ty.unit === "MW");
  const states = app.data.states || [];
  const stateIdx = new Map(states.map((s, i) => [s.abbr, i]));
  const region = country().levels.region.one;
  // Draw groups in GROUPS order, plus any type the groups do not list.
  const listed = new Set(GROUPS.flatMap((g) => g.types));
  const groups = GROUPS.map((g) => ({ ...g, types: g.types.filter((id) => typeById.has(id)) })).filter((g) => g.types.length);
  const extra = types.filter((ty) => !listed.has(ty.id)).map((ty) => ty.id);
  if (extra.length) groups.push({ id: "other", types: extra });

  const st = { on: new Set(types.map((ty) => ty.id)), min: 0, state: null };
  ctx.setShowResources(true);

  // --- headline -------------------------------------------------------------------------------------------------
  const totalMW = mwTypes.reduce((a, ty) => a + (nat[ty.id]?.value || 0), 0);
  const sites = mwTypes.reduce((a, ty) => a + (nat[ty.id]?.count || 0), 0);
  const groupCount = (id) => groups.find((g) => g.id === id)?.types.reduce((a, type) => a + (nat[type]?.count || 0), 0);
  const mines = groupCount("mines"), plays = groupCount("plays");
  const top = el.appendChild(document.createElement("div"));
  top.innerHTML = tiles([
    { label: t("adv.f.energy"), value: mw(totalMW), sub: nSites(sites) },
    { label: t("adv.energy.g.mines"), value: int(mines || 0), sub: usOr("adv.energy.minesSub") },
    ...(plays != null ? [{ label: t("adv.energy.plays"), value: int(plays), sub: t("adv.energy.playsSub") }] : []),
  ]) + `<p class="adv-callout">${esc(res.summary?.note || t("adv.energy.callout"))}</p>`;

  // --- national mix ---------------------------------------------------------------------------------------------
  const mixBody = section(el, { title: t("adv.energy.mix.title"), kicker: t("adv.energy.mix.kicker"), note: t("adv.energy.mix.note") });
  const mixParts = mwTypes.map((ty) => ({ key: ty.id, label: ty.name, value: nat[ty.id]?.value || 0, color: ty.color, text: mw(nat[ty.id]?.value), icon: glyph(ty, 14) })).sort((a, b) => b.value - a.value);
  const mixHover = (p) => {
    if (!p) { link.hover(null); bubbles.setSelected(null); return; }
    const set = new Set(visible().filter((it) => it.type === p.key).map((it) => it.idx));
    link.hover({ resources: set, dimOthers: true });
    bubbles.setSelected(new Set(visible().filter((it) => it.type === p.key).map((it) => it.key)));
  };
  const solo = (typeId) => {
    const only = st.on.size === 1 && st.on.has(typeId);
    st.on = only ? new Set(types.map((ty) => ty.id)) : new Set([typeId]);
    typeChips.set(st.on);
    apply();
  };
  shareBar(mixBody, { parts: mixParts, legend: false, onHover: mixHover, onClick: (p) => solo(p.key) });
  const mixBars = barList(mixBody, {
    rows: mixParts.map((p) => ({ ...p, sub: nSites(nat[p.key]?.count || 0) })),
    onHover: mixHover, onClick: (p) => solo(p.key), ariaLabel: t("adv.energy.mix.aria"),
  });

  // --- filters --------------------------------------------------------------------------------------------------
  const fBody = section(el, { title: t("adv.energy.filter.title"), note: t("adv.energy.filter.note") });
  const typeChips = chips(fBody, {
    label: t("adv.energy.types"),
    items: groups.flatMap((g) => g.types.map((id) => {
      const ty = typeById.get(id);
      return { key: id, label: ty.name.replace(/ \(shale play\)/, ""), color: ty.color, icon: glyph(ty, 13), count: nat[id]?.count ?? null };
    })),
    onChange: (on) => { st.on = on; apply(); },
  });
  const quick = document.createElement("div");
  quick.className = "adv-row";
  quick.innerHTML = groups.map((g) => `<button type="button" class="adv-mini" data-g="${g.id}">${esc(groupLabel(g))}</button>`).join("") +
    `<button type="button" class="adv-mini" data-g="all">${t("adv.energy.allTypes")}</button><button type="button" class="adv-mini" data-g="none">${t("adv.energy.noTypes")}</button>`;
  fBody.appendChild(quick);
  quick.addEventListener("click", (e) => {
    const g = e.target.closest("[data-g]")?.dataset.g;
    if (!g) return;
    st.on = g === "all" ? new Set(types.map((ty) => ty.id)) : g === "none" ? new Set() : new Set(groups.find((x) => x.id === g).types);
    typeChips.set(st.on);
    apply();
  });
  const slider = document.createElement("div");
  slider.className = "adv-slider";
  slider.innerHTML = `<label><span>${t("adv.energy.minSize")}</span><input type="range" min="0" max="3000" step="100" value="0" aria-label="${t("adv.energy.minAria")}"><b>${t("adv.energy.anySize")}</b></label>
    <p class="adv-note adv-min-note" hidden>${t(plays != null ? "adv.energy.minNote.plays" : "adv.energy.minNote")}</p>`;
  fBody.appendChild(slider);
  const range = slider.querySelector("input");
  range.addEventListener("input", () => {
    st.min = +range.value;
    slider.querySelector("b").textContent = st.min ? `≥ ${int(st.min)} MW` : t("adv.energy.anySize");
    slider.querySelector(".adv-min-note").hidden = !st.min;
    apply();
  });
  const stateChip = document.createElement("div");
  stateChip.className = "adv-row adv-filterbar";
  fBody.appendChild(stateChip);
  stateChip.addEventListener("click", (e) => { if (e.target.closest("[data-clear-state]")) setState(null); });
  const legendBox = document.createElement("div");
  fBody.appendChild(legendBox);

  // --- top sites ------------------------------------------------------------------------------------------------
  const tBody = section(el, { title: t("adv.energy.sites.title"), note: t("adv.energy.sites.note") });
  const sizeSort = (r) => (isMW(r.type) && fin(r.value) ? r.value : null);
  const table = createTable(tBody, {
    caption: t("adv.energy.sites.caption"),
    search: t("adv.energy.sites.search"),
    searchText: (r) => `${r.name} ${r.state || ""} ${r.detail || ""} ${typeById.get(r.type)?.name || ""}`,
    rank: true,
    columns: [
      { key: "name", label: t("adv.energy.col.site"), align: "l", width: "minmax(0,1.7fr)", value: (r) => r.name, html: (r) => `<span class="ic">${glyph(typeById.get(r.type), 13)}</span>${esc(r.name)}` },
      { key: "type", label: t("adv.energy.col.type"), align: "l", width: "minmax(0,1fr)", value: (r) => typeById.get(r.type)?.name, text: (r) => typeById.get(r.type)?.name.replace(/ \(shale play\)/, "") || r.type },
      { key: "state", label: region, align: "l", width: "46px", value: (r) => r.state, text: (r) => r.state || "–" },
      { key: "value", label: t("adv.energy.col.size"), width: "minmax(0,.95fr)", value: sizeSort, text: (r) => sizeText(r), title: t("adv.energy.col.sizeTitle") },
    ],
    rows: [],
    sort: { key: "value", dir: "desc" },
    maxHeight: 300,
    onHover: (r) => {
      link.hover(r ? { resources: new Set([r.idx]), dimOthers: true, label: r.name } : null);
      bubbles.setHot(r ? r.key : null);
    },
    onClick: (r) => flyTo(r),
  });
  function sizeText(r) {
    const unit = typeById.get(r.type)?.unit || "";
    if (!fin(r.value)) return "–";
    if (unit === "MW") return mw(r.value);
    if (unit === "employees") return t("adv.energy.staff", { v: int(r.value) });
    if (/tons/.test(unit)) return t("adv.energy.tonsYr", { v: count3(r.value) });
    if (/km/.test(unit)) return `${count3(r.value)} km²`;
    return fmtValue("float", r.value);
  }
  function flyTo(r) {
    focusPoint(app, r.x, r.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2)));
  }

  // --- per state ------------------------------------------------------------------------------------------------
  const sBody = section(el, { title: t("adv.energy.byRegion.title"), note: t("adv.energy.byRegion.note") });
  const stateRows = states
    .map((s, i) => ({ key: s.abbr, label: s.name, idx: i, parts: s.energy?.by_type || {}, total: s.energy?.total || 0, text: mw(s.energy?.total) }))
    .filter((r) => r.total > 0)
    .sort((a, b) => b.total - a.total);
  const stacks = stackedBars(sBody, {
    rows: stateRows, keys: mwTypes.map((ty) => ({ key: ty.id, label: ty.name, color: ty.color })), fmt: (v) => mw(v),
    ariaLabel: t("adv.energy.byRegion.aria"),
    onHover: (x) => {
      if (!x) return link.hover(null);
      const sIdx = x.row.idx;
      const set = x.part ? new Set(items.filter((it) => it.state === x.row.key && it.type === x.part).map((it) => it.idx)) : undefined;
      link.hover({ states: new Set([sIdx]), resources: set, dimOthers: true, label: x.part ? `${x.row.label}: ${typeById.get(x.part)?.name || x.part}` : x.row.label });
    },
    onClick: (x) => setState(st.state === x.row.key ? null : x.row.key, true),
  });
  // A state without energy (null) has no figures built, which is not the same as no mapped plant.
  const noPower = states.filter((s) => s.energy && !(s.energy.total > 0)).map((s) => s.abbr);
  if (noPower.length) sBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${t("adv.energy.noPower", { list: esc(noPower.join(", ")) })}</p>`);

  // --- wind, sun and installed renewables by province (Spain's energy lenses) ------------------------------------
  const renew = renewSection(el, { app, states, link, region }) || [];
  mountOutages(ctx); // Spain's power cuts by province, where cortes.json exists

  // --- explainer ------------------------------------------------------------------------------------------------
  const eBody = section(el, { title: t("adv.energy.explain.title"), note: t("adv.energy.explain.note") });
  eBody.innerHTML = groups.map((g) => `<h4 class="adv-h4">${esc(groupLabel(g))}</h4>${g.types.map((id) => {
    const ty = typeById.get(id);
    const s = nat[id] || {};
    const src = data.source(ty.source);
    const total = fin(s.value) ? (ty.unit === "MW" ? mw(s.value) : `${count3(s.value)} ${ty.unit}`) : ty.unit === "km² play area" ? t("adv.energy.notAdditive") : "";
    return `<div class="adv-explain" style="--cc:${esc(ty.color)}"><span class="ic">${glyph(ty, 22)}</span><div>
      <b>${esc(ty.name)}</b> <span class="sub">${t("adv.energy.nMapped", { n: int(s.count || 0) })}${total ? ` · ${esc(total)}` : ""}${ty.unit ? ` · ${t("adv.energy.measuredIn", { unit: esc(ty.unit) })}` : ""}</span>
      <p>${esc(ty.description)}</p><span class="src">${t("adv.energy.source", { src: esc(src ? `${src.title} (${src.vintage || src.publisher})` : ty.source) })}</span></div></div>`;
  }).join("")}`).join("");

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, [...types.map((ty) => ty.source), ...renew.map((l) => l.source)], [
    usOr("adv.energy.c.threshold"), usOr("adv.energy.c.capacity"), usOr("adv.energy.c.mines"), usOr("adv.energy.c.owner"),
  ]));

  // --- map ------------------------------------------------------------------------------------------------------
  const bubbles = ctx.bubbles("sites", {
    rMax: 24,
    tip: (b) => {
      const it = b.it, ty = typeById.get(it.type);
      return `<b>${esc(it.name)}</b><br>${esc(ty.name)} · <b>${esc(mw(it.value))}</b>${it.state ? ` · ${esc(it.state)}` : ""}${it.detail ? `<br><span class="sub">${esc(it.detail)}</span>` : ""}`;
    },
    onHover: (b) => table.setHot(b ? b.key : null),
    onClick: (b) => { table.setHot(b.key); flyTo(b.it); },
  });

  function visible() {
    return items.filter((it) => st.on.has(it.type) && (!st.min || (isMW(it.type) && fin(it.value) && it.value >= st.min)) && (!st.state || it.state === st.state));
  }

  function setState(abbr, fly = false) {
    st.state = abbr;
    stacks.setSelected(abbr);
    apply();
    if (abbr && fly) {
      const b = app.highlightBounds({ states: new Set([stateIdx.get(abbr)]) });
      if (b) frameBox(app, b, { pad: 30, maxScale: 2.6 });
    }
  }

  function apply() {
    const typesOn = st.min ? new Set([...st.on].filter(isMW)) : st.on;
    const all = typesOn.size === types.length && !st.min;
    ctx.setResourceFilter(all ? null : { types: new Set(typesOn), minValue: st.min || undefined });
    const vis = visible();
    table.setRows(vis);
    const mwVis = vis.filter((it) => isMW(it.type) && fin(it.value));
    const vMax = Math.max(1, ...items.filter((it) => isMW(it.type) && fin(it.value)).map((it) => it.value));
    bubbles.set(mwVis.map((it) => ({ key: it.key, x: it.x, y: it.y, value: it.value, color: typeById.get(it.type).color, it })), { vMax });
    const sIdx = st.state ? stateIdx.get(st.state) : null;
    link.base({ dimOthers: true, states: sIdx != null ? new Set([sIdx]) : undefined });
    stateChip.innerHTML = st.state
      ? `<span class="adv-fchip">${esc(region)}: <b>${esc(states[sIdx]?.name || st.state)}</b> · ${nSites(vis.length)}<button type="button" data-clear-state aria-label="${t("adv.energy.clearRegion")}">✕</button></span>`
      : "";
    const r = (v) => 24 * Math.sqrt(v / vMax);
    legendBox.innerHTML = sizeLegend([250, 1000, 4000].filter((v) => v <= vMax * 1.2), r, (v) => `${int(v)} MW`, t("adv.energy.legend"));
    mixBars.setSelected(st.on.size === 1 ? [...st.on][0] : null);
  }
  apply();

  return {
    onMapHover(h) {
      if (h.resource) {
        const it = items[res.items.indexOf(h.resource)];
        if (it) table.setHot(it.key);
      }
    },
    onEscape() {
      if (st.state) { setState(null); return true; }
      return false;
    },
    destroy() {},
  };
}
