// The city screen: a docked dashboard (a bottom sheet on phones) with the header (and its city-type badge),
// Citizens (figure rows from citizens.json; ten census residents from vecinos.json where the site has it), Districts
// (districts.json + military.json), Economy, Workforce, Resources and Compare. Plain HTML strings + inline SVG charts;
// render(el, model, handlers) fills `el`. The citizens and districts files load on demand (h.loadData) and fill their
// sections when they arrive.
import { country } from "../../app/country.js";
import { dollars, esc, fixed, int, pct, withCurrency } from "../../format.js";
import { t } from "../../i18n.js";
import { compact, money, popShort, yieldValue } from "./fmt.js";
import { icon, glyph, incomeIcon } from "../../ui/icon.js";
import { css } from "../../color.js";
import { isCapital } from "../../world.js";
import { sparkline, meter, bar } from "./charts.js";
import { popSeries, rankCount, resourceValue, LAND } from "./model.js";
import { citizensHtml, mountCitizens } from "./citizens.js";
import { badgeHtml, cityDistricts, districtsHtml } from "./districts.js";
import { fresh } from "../../app/stale.js";

const TABS = [
  ["citizens", "cv.tab.citizens", "pop"],
  ["districts", "cv.tab.districts", "l-developed"],
  ["economy", "cv.tab.economy", "y-gold"],
  ["workforce", "cv.tab.workforce", "y-production"],
  ["resources", "cv.tab.resources", "resources"],
  ["compare", "cv.tab.compare", "layers"],
];

const signed = (g, d = 1) => (g == null ? "–" : `${g >= 0 ? "+" : "−"}${pct(Math.abs(g), d)}`);
const isUS = () => country().id === "us";
// Citizens: ten census residents where the site has vecinos.json (Spain; vecinos.js loads only there), the ACS figure
// rows elsewhere. Both say the same «Cargando…» until their file arrives.
const people = () => (country().data?.includes("vecinos")
  ? { file: "vecinos", code: () => fresh(import("./vecinos.js")).then((v) => ({ html: v.vecinosHtml, mount: v.mountVecinos })) }
  : { file: "citizens", code: () => ({ html: citizensHtml, mount: mountCitizens }) });
const areaGroup = () => t("cv.areaGroup");
const rankCache = new WeakMap();
function countOf(cities, key) {
  let m = rankCache.get(cities);
  if (!m) rankCache.set(cities, (m = new Map()));
  if (!m.has(key)) m.set(key, rankCount(cities, key));
  return m.get(key);
}

function rankBadge(rank, of, label, tip) {
  if (rank == null) return "";
  const tier = rank <= 10 ? "gold" : rank <= 50 ? "silver" : "bronze";
  return `<div class="cv-rank ${tier}" title="${esc(tip || t("cv.rank.tip", { label, rank, of, group: areaGroup() }))}">
    <span class="cv-medal">${t("cv.rank.medal", { rank })}</span><span class="cv-rank-l">${esc(label)}</span></div>`;
}

function lqBadge(lq) {
  if (lq == null) return "";
  const tip = t("cv.lq.tip", { lq: fixed(lq, 2) });
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip)}">×${fixed(lq, 1)}</span>`;
}

function medallion(id, fallback, bg, size = 18) {
  return `<span class="cv-med" style="--bg:${esc(bg)}">${icon(id, fallback, { size })}</span>`;
}

// --- header --------------------------------------------------------------------------------------------------------
function header(m) {
  const c = m.city, n = m.nation.nation;
  const cities = m.cityList;
  const col = css(m.stateRGB);
  const chips = m.states.map((s) => (s.index >= 0
    ? `<button class="chip" data-state="${s.index}" title="${t("cv.state.open", { name: esc(s.name) })}">${esc(s.abbr)}</button>`
    : `<span class="chip">${esc(s.abbr)}</span>`)).join("");
  const g = Number.isFinite(c.growth) ? c.growth : null;
  const yrs = Array.isArray(c.growth_years) ? c.growth_years : null;
  const growthTip = t("cv.growth.tip", { years: yrs ? `${yrs[0]}–${yrs[1]}` : "", source: t("cv.growth.source"), national: signed(n.growth) });
  const growth = g == null ? "" : `<span class="cv-growth ${g >= 0 ? "good" : "bad"}" title="${growthTip}">${g >= 0 ? "▲" : "▼"} ${pct(Math.abs(g), 1)}${yrs ? ` <small>${t("cv.since", { year: yrs[0] })}</small>` : ""}</span>`;
  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const r = c.ranks || {};
  const N = (k) => countOf(cities, k);
  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-ribbon" aria-hidden="true"></div>
    <button class="icon-btn cv-close" data-close aria-label="${t("cv.close.label")}" title="${t("cv.close.title")}">${icon("close", "✕", { size: 13 })}</button>
    <div class="cv-kind">${t("cv.kind", { kind: isUS() ? (c.metro === false ? "Micropolitan area" : "Metropolitan area") : t("cv.kind.urban") })}</div>
    <div class="cv-title">
      <div class="cv-crest" aria-hidden="true"><span>${esc(popShort(c.population))}</span></div>
      <div class="cv-tt">
        <h2 class="cv-name" tabindex="-1">${isCapital(c) ? `<span class="cv-cap" title="${t("cv.capital")}">★</span> ` : ""}${esc(c.name)}</h2>
        <div class="cv-full">${esc(c.full || "")}</div>
        <div class="cv-typeslot" data-ctype></div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
      </div>
    </div>
    <div class="cv-headline">
      <div class="cv-big"><span class="lbl">${icon("pop", "👥", { size: 13 })} ${t("cv.population")}</span><b>${int(c.population)}</b>${growth}</div>
      <div class="cv-big"><span class="lbl">${icon("y-gold", "💰", { size: 13 })} ${c.gdp_year ? t("cv.gdpYear", { year: c.gdp_year }) : t("cv.gdp")}</span><b>${money(c.gdp)}</b>${
        perCap != null ? `<span class="cv-sub">${t("cv.perPerson", { v: money(perCap) })}</span>` : ""}</div>
    </div>
    <div class="cv-ranks" aria-label="${t("cv.ranks", { n: cities.length, group: areaGroup() })}">
      ${rankBadge(r.population, N("population"), t("cv.rank.population"))}
      ${rankBadge(r.gdp, N("gdp"), t("cv.rank.gdp"))}
      ${rankBadge(r.gdp_per_capita, N("gdp_per_capita"), t("cv.rank.gdpPerson"))}
      ${rankBadge(r.growth, N("growth"), t("cv.rank.growth"), r.growth != null ? t("cv.rank.growthTip", { rank: r.growth, of: N("growth") }) : "")}
    </div>
  </header>
  <nav class="cv-tabs" aria-label="${t("cv.nav")}">
    ${TABS.map(([id, key, ic]) => `<button type="button" data-tab="${id}">${icon(ic, "•", { size: 14 })}<span>${t(key)}</span></button>`).join("")}
  </nav>`;
}

// --- citizens ------------------------------------------------------------------------------------------------------
function citizens(m) {
  const c = m.city, n = m.nation.nation;
  const series = popSeries(c);
  const ch = series.length >= 2 ? series.at(-1).value / series[0].value - 1 : null;
  // sub: the line beside the value, usually the national figure when available.
  // A figure missing here and nationally (Spain's median home value) has no row, as in the panels (infoPanel statRow).
  const row = (ic, fb, label, v, national, fmt, better, max, sub = national != null ? t("cv.national", { v: fmt(national) }) : "", tick = national) => v == null && national == null ? "" : `
    <div class="cv-stat">
      <div class="cv-stat-top"><span class="sl">${icon(ic, fb, { size: 14 })}${esc(label)}</span>
        <span class="sv"><b>${v == null ? "–" : fmt(v)}</b>${sub ? `<small>${sub}</small>` : ""}</span></div>
      ${meter(v, tick, max ?? Math.max(v || 0, national || 0) * 1.35, better)}
    </div>`;
  // Compare the share of residents in employment across the area and the country.
  const empShare = c.employed != null && c.population > 0 ? c.employed / c.population : null;
  const nationalEmpShare = n.employed != null && n.population > 0 ? n.employed / n.population : null;
  const empSub = empShare == null ? ""
    : `${t("cv.empShare", { share: pct(empShare) })}${nationalEmpShare != null ? ` · ${t("cv.national", { v: pct(nationalEmpShare) })}` : ""}`;
  const multi = m.tiles.length > 1;
  const tilesNote = multi
    ? t("cv.tiles.multi", { density: t("cv.tiles.density"), together: m.residentsSum > 0
        ? t("cv.tiles.together", { n: m.tiles.length, people: compact(m.residentsSum) }) : "" })
    : t("cv.tiles.one", { area: compact(m.hexArea) });
  return `
  <section class="cv-sec" id="cv-citizens" data-sec="citizens" aria-labelledby="cv-h-citizens">
    <h3 id="cv-h-citizens">${icon("pop", "👥", { size: 15 })}${t("cv.tab.citizens")}</h3>
    <div class="cv-citizens" data-citizens>${citizensHtml(m, undefined)}</div>
    <h4 class="cv-h4">${t("cv.population")}</h4>
    <div class="cv-card">
      <div class="cv-card-h"><span>${t("cv.popYears", { years: series.length ? `${series[0].year}–${series.at(-1).year}` : "" })}</span>${
        ch != null ? `<span class="${ch >= 0 ? "good" : "bad"}">${signed(ch)}</span>` : ""}</div>
      ${sparkline(series, { fmt: (v) => popShort(v), title: t("cv.popChart", { name: c.name }) })}
      <p class="cv-note">${t("cv.popNote")}</p>
    </div>
    <div class="cv-stats">
      ${row("pop", "👥", t("cv.stat.employed"), c.employed, null, int, null, c.population, empSub, nationalEmpShare != null ? nationalEmpShare * c.population : null)}
      ${row("unemployment", "😐", t("cv.stat.unemployment"), c.unemployment, n.unemployment, (x) => pct(x), "low")}
      ${row(...incomeIcon(), t("cv.stat.income"), c.median_income, n.median_income, dollars, "high")}
      ${row("l-homeownership", "🔑", t("cv.stat.rent"), c.median_rent, n.median_rent, dollars, null)}
      ${row("l-home", "🏠", t("cv.stat.home"), c.home_value, n.home_value, dollars, null)}
      ${row(null, "⚖️", t("cv.stat.burden"), c.rent_burden, n.rent_burden, (x) => pct(x), "low")}
    </div>
    <div class="cv-legend-tiles">${tileLegend(m)}<p>${tilesNote}</p></div>
    <h4 class="cv-h4">${t("cv.members")} <span class="muted">(${(c.counties || []).length})</span></h4>
    ${isUS() ? `<div class="cv-counties" data-counties><p class="muted cv-note">Loading counties…</p></div>` : ""}
  </section>`;
}

function tileLegend(m) {
  const counts = new Map();
  for (const t of m.tiles) if (t.land) counts.set(t.land.key, (counts.get(t.land.key) || 0) + 1);
  return `<div class="cv-tl">${LAND.filter((g) => counts.has(g.key)).map((g) =>
    `<span class="cv-tl-i"><i style="background:${esc(m.landColor(g.key))}"></i>${esc(g.label)} <small>${counts.get(g.key)}</small></span>`).join("")}</div>`;
}

export function countiesTable(m, data) {
  const c = m.city;
  if (!data || !Array.isArray(data.rows)) return `<p class="muted cv-note">County table not available.</p>`;
  const col = Object.fromEntries(data.columns.map((k, j) => [k, j]));
  const want = new Set(c.counties || []);
  const rows = data.rows.filter((r) => want.has(r[col.geoid])).sort((a, b) => (b[col.population] || 0) - (a[col.population] || 0));
  if (!rows.length) return `<p class="muted cv-note">No county rows for this metro.</p>`;
  const maxPop = rows[0][col.population] || 1;
  const show = rows.slice(0, 8);
  const vint = data.vintage ? ` (${esc(data.vintage)})` : "";
  return `<div class="cv-ctable" role="table" aria-label="Member counties">
    <div class="cv-cr cv-cr-h" role="row"><span role="columnheader">County</span><span role="columnheader">People</span><span role="columnheader">/km²</span><span role="columnheader">Income</span></div>
    ${show.map((r) => `<div class="cv-cr" role="row">
      <span role="cell" class="cv-cn">${esc(r[col.name])} <small>${esc(r[col.state])}</small>${bar(r[col.population] / maxPop, "var(--sc, #c9a45c)")}</span>
      <span role="cell">${compact(r[col.population])}</span><span role="cell">${r[col.density] != null ? int(r[col.density]) : "–"}</span>
      <span role="cell">${money(r[col.income])}</span></div>`).join("")}
    ${rows.length > show.length ? `<p class="muted cv-note">and ${rows.length - show.length} more.</p>` : ""}
    <p class="cv-note">ACS 5-year county estimates${vint}.</p>
  </div>`;
}

// --- districts -----------------------------------------------------------------------------------------------------
function districts(m) {
  return `
  <section class="cv-sec" id="cv-districts" data-sec="districts" aria-labelledby="cv-h-districts">
    <h3 id="cv-h-districts">${icon("l-developed", "🏙", { size: 15 })}${t("cv.tab.districts")}</h3>
    <div data-districts>${districtsHtml(m, undefined, null)}</div>
  </section>`;
}

// --- economy -------------------------------------------------------------------------------------------------------
function economy(m) {
  const c = m.city, nat = m.nation, n = nat.nation;
  const r = c.ranks || {};
  const cities = m.cityList;
  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const usPerCap = n.gdp && n.population ? n.gdp / n.population : null;
  const yields = nat.yields.map((y) => {
    const v = c.yields?.[y.key];
    const rk = r[y.key];
    return `<div class="cv-yield" style="--yc:${esc(y.color)}" title="${esc(y.label)}: ${esc(y.description || "")}">
      <div class="ico">${glyph(y, 20)}</div><div class="val">${yieldValue(y, v)}</div>
      <div class="lbl">${esc(y.key === "gold" ? t("cv.gdp") : y.label)}</div>
      ${rk != null ? `<div class="rk">${t("cv.rank.of", { rank: rk, of: countOf(cities, y.key) })}</div>` : ""}</div>`;
  }).join("");
  const gi = m.gdpInds;
  const maxShare = gi.length ? Math.max(...gi.map((d) => Math.max(d.share, d.natShare))) : 1;
  const gdpRow = (d) => d.undisclosed
    ? `<div class="cv-ind und" title="BEA withholds some county figures to protect individual businesses: ${esc(d.missing.map((k) => nat.industries?.[k] || k).join(", ") || "several industries")}. This is the metro's GDP minus every disclosed industry.">
      <span class="cv-ind-ic" style="--bg:${esc(d.color)}">${icon(d.icon, "?", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(d.short)}</span>
      <span class="cv-ind-v">${money(d.value)} <small>${pct(d.share, 0)}</small></span>
      ${bar(d.share / maxShare, "#7c8494", 0)}
    </div>`
    : `<div class="cv-ind" title="${esc(d.label)}: ${money(d.value)} (${pct(d.share)} of the metro's GDP; U.S. ${pct(d.natShare)})${d.estimated ? ". Includes an estimate for small counties whose figure BEA withholds." : ""}">
      <span class="cv-ind-ic" style="--bg:${esc(d.color)}">${icon(d.icon, "•", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(d.short)}${lqBadge(d.lq)}</span>
      <span class="cv-ind-v">${d.estimated ? "≈" : ""}${money(d.value)} <small>${pct(d.share, 0)}</small></span>
      ${bar(d.share / maxShare, d.lq != null && d.lq >= 1.25 ? "#9fd76a" : "#c9a45c", d.natShare / maxShare)}
    </div>`;
  return `
  <section class="cv-sec" id="cv-economy" data-sec="economy" aria-labelledby="cv-h-economy">
    <h3 id="cv-h-economy">${icon("y-gold", "💰", { size: 15 })}${t("cv.tab.economy")}</h3>
    ${isUS() ? `<div class="cv-gdp">
      <div><span class="lbl">GDP${c.gdp_year ? ` (${c.gdp_year})` : ""}</span><b>${money(c.gdp)}</b>${r.gdp != null ? `<small>#${r.gdp} of ${countOf(cities, "gdp")}</small>` : ""}</div>
      <div><span class="lbl">GDP per person</span><b>${money(perCap)}</b>${
        usPerCap ? `<small class="${perCap >= usPerCap ? "good" : "bad"}">US ${money(usPerCap)}</small>` : ""}</div>
      <div><span class="lbl">Share of U.S. GDP</span><b>${c.gdp != null && n.gdp ? pct(c.gdp / n.gdp, 2) : "–"}</b><small>${pct(c.population / n.population, 2)} of people</small></div>
    </div>` : `<p class="cv-note">${t("cv.econ.noGdp")}</p>`}
    <h4 class="cv-h4">${t("cv.econ.yields", { group: areaGroup() })}</h4>
    <div class="cv-yields">${yields}</div>
    ${isUS() ? `<h4 class="cv-h4">GDP by industry <span class="muted">tick = U.S. share</span></h4>
    ${gi.length ? `<div class="cv-inds">${gi.slice(0, 8).map(gdpRow).join("")}</div>
      ${gi.length > 8 ? `<details class="cv-more"><summary>All ${gi.length} industries</summary><div class="cv-inds">${gi.slice(8).map(gdpRow).join("")}</div></details>` : ""}`
      : `<p class="muted cv-note">No industry breakdown for this metro.</p>`}
    <p class="cv-note">${esc(nat.gdp_vintage || "BEA GDP by county")}, current dollars, counted where the work is done; shares are of the metro's total GDP. ×N = the industry's share of GDP compared with its share of U.S. GDP.${
      gi.some((d) => d.estimated) ? " ≈ includes an estimate where BEA withholds a small county's figure (its sector total, split in U.S. proportions)." : ""}${
      gi.some((d) => d.undisclosed) ? " Undisclosed = GDP that BEA withholds for confidentiality." : ""}</p>` : ""}
  </section>`;
}

// --- workforce -----------------------------------------------------------------------------------------------------
function workforce(m) {
  const cards = m.inds.map((d) => {
    const spec = d.lq != null && d.lq >= 1.25;
    return `<div class="cv-bld${spec ? " spec" : ""}" title="${t("cv.wf.tip", { label: esc(d.label), jobs: int(d.jobs), share: pct(d.share), national: pct(d.natShare) })}">
      ${medallion(d.icon, "•", d.color, 17)}
      <div class="cv-bld-t"><span class="cv-bld-n">${esc(d.short)}</span>
        <span class="cv-bld-v">${compact(d.jobs)} <small>${pct(d.share, 1)}</small></span></div>
      ${lqBadge(d.lq)}
    </div>`;
  }).join("");
  return `
  <section class="cv-sec" id="cv-workforce" data-sec="workforce" aria-labelledby="cv-h-workforce">
    <h3 id="cv-h-workforce">${icon("y-production", "⚙️", { size: 15 })}${t("cv.tab.workforce")}</h3>
    <p class="cv-lead">${t("cv.wf.lead")}</p>
    <div class="cv-blds">${cards || `<p class="muted cv-note">${t("cv.wf.none")}</p>`}</div>
    <p class="cv-note">${isUS() ? `${esc(m.nation.vintage)}, table C24030 (by place of residence). Districts use BLS QCEW counts by place of work.` : t("cv.wf.note")}</p>
  </section>`;
}

// --- resources -----------------------------------------------------------------------------------------------------
function resources(m) {
  const list = m.sites.map((s, k) => {
    const ty = s.type;
    const val = resourceValue(s.item, ty, compact);
    return `<button type="button" class="cv-site" data-site="${k}" title="${t("cv.res.fly", { name: esc(s.item.name) })}">
      <span class="cv-med" style="--bg:${esc(ty?.color || "#3a4a5e")}">${glyph(ty, 16)}</span>
      <span class="cv-site-t"><b>${esc(s.item.name)}</b><small>${esc(ty?.name || s.item.type)}${s.item.state ? ` · ${esc(s.item.state)}` : ""}</small>
        ${s.item.detail ? `<small class="cv-site-d">${esc(s.item.detail)}</small>` : ""}</span>
      <span class="cv-site-v">${esc(val)}<i aria-hidden="true">›</i></span>
    </button>`;
  }).join("");
  const cats = {};
  for (const s of m.sites) cats[s.type?.category || "other"] = (cats[s.type?.category || "other"] || 0) + 1;
  const mw = m.sites.filter((s) => s.type?.unit === "MW").reduce((a, s) => a + (s.item.value || 0), 0);
  const summary = m.sites.length
    ? `<p class="cv-lead">${t("cv.res.count", { n: m.sites.length })}${
      mw ? t("cv.res.capacity", { capacity: mw >= 1000 ? `${fixed(mw / 1000, 1)} GW` : `${Math.round(mw)} MW` }) : ""}${t("cv.res.click")}</p>`
    : `<p class="muted cv-note">${t("cv.res.none")}</p>`;
  return `
  <section class="cv-sec" id="cv-resources" data-sec="resources" aria-labelledby="cv-h-resources">
    <h3 id="cv-h-resources">${icon("resources", "⛏️", { size: 15 })}${t("cv.tab.resources")}</h3>
    ${summary}
    <div class="cv-sites">${list}</div>
    ${m.sites.length ? `<p class="cv-note">${t("cv.res.note")}</p>` : ""}
  </section>`;
}

// --- compare -------------------------------------------------------------------------------------------------------
const COMPARE = {
  size: [
    ["cv.cmp.population", (c) => c.population, (v) => popShort(v)],
    ["cv.cmp.gdpPerson", (c) => (c.gdp != null && c.population ? c.gdp / c.population : null), money],
    ["cv.cmp.income", (c) => c.median_income, money],
    ["cv.cmp.growth", (c) => (Number.isFinite(c.growth) ? c.growth : null), (v) => signed(v)],
  ],
  housing: [
    ["cv.cmp.home", (c) => c.home_value, money],
    ["cv.cmp.rent", (c) => c.median_rent, (v) => (v == null ? "–" : withCurrency(int(v)))],
    ["cv.cmp.burden", (c) => c.rent_burden, (v) => pct(v, 0)],
    ["cv.cmp.jobless", (c) => c.unemployment, (v) => pct(v)],
  ],
};

export function compareTable(m, set = "size") {
  const rows = [m.city, ...m.peers];
  const cols = COMPARE[set] || COMPARE.size;
  const max = cols.map(([, f]) => Math.max(...rows.map((c) => Math.abs(f(c) ?? 0))) || 1);
  return `<div class="cv-cmp" role="table" aria-label="${t("cv.cmp.label", { name: esc(m.city.name) })}">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">${t("cv.cmp.metro")}</span>${cols.map(([l]) => `<span role="columnheader">${esc(t(l))}</span>`).join("")}</div>
    ${rows.map((c, k) => `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
      <span role="cell">${k === 0 ? `<b class="cv-cmp-n">${esc(c.name)}</b>` : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="${t("cv.cmp.open", { name: esc(c.full || c.name) })}">${esc(c.name)}</button>`}<small>${esc((c.states || []).join("–"))}</small></span>
      ${cols.map(([, f, fmt], j) => {
        const v = f(c);
        const col = v != null && v < 0 ? "#f08a6a" : k === 0 ? "#ecd08e" : "#8fa6bd";
        return `<span role="cell"><em>${v == null ? "–" : esc(fmt(v))}</em>${bar(v == null ? 0 : Math.abs(v) / max[j], col)}</span>`;
      }).join("")}
    </div>`).join("")}
  </div>`;
}

function compare(m) {
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    <h3 id="cv-h-compare">${icon("layers", "⚖️", { size: 15 })}${t("cv.tab.compare")}</h3>
    <p class="cv-lead">${t("cv.cmp.lead", { n: m.peers.length })}</p>
    <div class="cv-seg" role="group" aria-label="${t("cv.cmp.metrics")}">
      <button type="button" data-set="size" aria-pressed="true">${t("cv.cmp.size")}</button>
      <button type="button" data-set="housing" aria-pressed="false">${t("cv.cmp.housing")}</button>
    </div>
    <div data-compare>${compareTable(m, "size")}</div>
  </section>`;
}

function footer(m) {
  const nat = m.nation;
  const foot = t("cv.foot", {
    vintage: esc(nat.vintage), sources: esc(t("cv.foot.sources")), gdp: isUS() && nat.gdp_vintage ? `; GDP: ${esc(nat.gdp_vintage)}` : "",
    n: m.cityList.length, group: areaGroup(),
  });
  return `<div class="cv-foot">${foot}
    <a href="#" data-pedia>${t("cv.almanac")}</a></div>`;
}

/**
 * Fill the dock. handlers: {onClose, onState(idx), onPeer(id), onSite(site), onSiteHover(site|null), onPedia,
 * loadCounties() → Promise<counties.json|null>, loadData(name) → Promise<data|null>, onDistricts(list)} (the
 * metro's districts once districts.json is in, for the map plaques).
 */
/**
 * Scrolls the dock to a section (its tab id, e.g. "districts"). Citizens and districts arrive later and change the
 * heights above, so the section is re-aligned as they do, for up to 4 s or until the user scrolls themselves.
 */
export function goToSection(el, id) {
  const sec = el?.querySelector(`[data-sec="${id}"]`);
  if (!sec) return false;
  const align = () => {
    const nav = el.querySelector(".cv-tabs");
    el.scrollTop = Math.max(0, sec.offsetTop - (nav?.offsetHeight || 0) - 4);
    el.onscroll?.(); // the tab spy (a scroll event is not always sent for a programmatic jump)
  };
  align();
  let ro = null;
  const stop = () => {
    ro?.disconnect();
    ro = null;
    for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.removeEventListener(t, stop);
  };
  for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.addEventListener(t, stop, { passive: true });
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => { if (sec.isConnected) align(); else stop(); });
    for (const c of el.children) ro.observe(c);
  }
  setTimeout(stop, 4000);
  return true;
}

export function render(el, m, h) {
  el.classList.add("cv-dock");
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + citizens(m) + districts(m) + economy(m) + workforce(m) + resources(m) + compare(m) + footer(m);
  el.scrollTop = 0;

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelector("[data-pedia]").onclick = (e) => { e.preventDefault(); h.onPedia(); };

  // Sites: hover lights the hex on the map, click flies there.
  el.querySelectorAll("[data-site]").forEach((b) => {
    const s = m.sites[+b.dataset.site];
    b.onclick = () => h.onSite(s);
    b.onmouseenter = b.onfocus = () => h.onSiteHover(s);
    b.onmouseleave = b.onblur = () => h.onSiteHover(null);
  });

  // Compare: metric sets and peer links (delegated, the table is re-rendered).
  const cmp = el.querySelector("[data-compare]");
  el.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => {
    el.querySelectorAll("[data-set]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    cmp.innerHTML = compareTable(m, b.dataset.set);
  }));
  cmp.addEventListener("click", (e) => {
    const b = e.target.closest("[data-peer]");
    if (b) h.onPeer(b.dataset.peer);
  });

  // Tabs scroll to their section; the active tab follows the scroll position.
  const nav = el.querySelector(".cv-tabs");
  const tabs = [...el.querySelectorAll("[data-tab]")];
  const secs = tabs.map((t) => el.querySelector(`[data-sec="${t.dataset.tab}"]`));
  tabs.forEach((t, k) => (t.onclick = () => {
    const top = secs[k].offsetTop - nav.offsetHeight - 4;
    el.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
  const spy = () => {
    const y = el.scrollTop + nav.offsetHeight + 24;
    let k = 0;
    secs.forEach((s, j) => { if (s.offsetTop <= y) k = j; });
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = secs.length - 1;
    tabs.forEach((t, j) => t.classList.toggle("on", j === k));
  };
  el.onscroll = spy;
  spy();

  // Citizens and districts arrive with their files (each loaded once, on demand).
  const czHost = el.querySelector("[data-citizens]");
  const cz = people();
  Promise.all([cz.code(), h.loadData?.(cz.file)]).then(([code, data]) => {
    if (!czHost.isConnected) return;
    czHost.innerHTML = code.html(m, data ?? null);
    code.mount(czHost, m, data);
  }, () => { if (czHost.isConnected) czHost.innerHTML = citizensHtml(m, null); });
  const dHost = el.querySelector("[data-districts]");
  const typeSlot = el.querySelector("[data-ctype]");
  Promise.all([h.loadData?.("districts"), Promise.resolve(h.loadData?.("military")).catch(() => null)]).then(([dd, mil]) => {
    if (!dHost.isConnected) return;
    dHost.innerHTML = districtsHtml(m, dd ?? null, mil ?? null);
    typeSlot.innerHTML = badgeHtml(m, dd ?? null);
    h.onDistricts?.(dd ? cityDistricts(dd, mil, m.city.id) : []);
  }, () => { if (dHost.isConnected) dHost.innerHTML = districtsHtml(m, null, null); });

  // Member counties arrive with counties.json (loaded once, on demand).
  const host = el.querySelector("[data-counties]");
  if (host) {
    Promise.resolve(h.loadCounties()).then((data) => {
      if (host.isConnected) host.innerHTML = countiesTable(m, data);
    }, () => { if (host.isConnected) host.innerHTML = `<p class="muted cv-note">County table not available.</p>`; });
  }
}
