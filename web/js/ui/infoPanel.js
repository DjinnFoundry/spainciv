// Shared building blocks for the city and state panels (both render into #city-panel).
import { compact, dollars, esc, fixed, int, isMoney, money, pct, signedPct, yieldValue } from "../format.js";
import { icon, glyph, incomeIcon } from "./icon.js";
import { country } from "../app/country.js";
import { t } from "../i18n.js";

// Industry → a "district" glyph: SVG icons i-<key> from icons.js; these emoji are only the fallback.
export const DISTRICT_ICON = {
  agriculture: "🌾", mining: "⛏️", construction: "🏗️", manufacturing: "🏭", wholesale: "📦", retail: "🛍️",
  transportation: "🚢", utilities: "⚡", information: "📡", finance: "🏦", real_estate: "🏘️", professional: "🔬",
  management: "🏢", admin: "🗂️", education: "🎓", health: "🏥", arts: "🎭", accommodation: "🍽️", other: "🔧",
  public_admin: "🏛️",
};

const panelEl = () => document.getElementById("city-panel");

// Yield tiles; `ranks` (optional) adds "#3 of 49" under each. A long amount of money may wrap after its number ("18,3" / "mil M €").
export function yieldGrid(nation, yields, ranks = null, rankOf = 0) {
  return nation.yields
    .map((y) => {
      const v = yields?.[y.key];
      const r = ranks?.[y.key];
      const label = y.key === "gold" ? t("core.panel.gdpLabel") : y.label;
      return `<div class="yield-tile" title="${esc(y.label)}${y.key === "gold" ? ` (${t("core.panel.gdpLabel")})` : ""}: ${esc(y.description || "")}">
        <div class="ico" style="color:${esc(y.color)}">${glyph(y, 20)}</div>
        <div class="val" style="color:${esc(y.color)}">${isMoney(y.unit) ? yieldValue(y, v).replace("\u00a0", " ") : yieldValue(y, v)}</div>
        <div class="lbl">${esc(label)}</div>
        ${r ? `<div class="rank" title="${t("core.panel.rankTitle", { count: rankOf, levels: country().levels.region.many.toLowerCase() })}">${t("core.panel.rank", { rank: r, count: rankOf })}</div>` : ""}</div>`;
    })
    .join("");
}

// One "value ▲ US value" row. higherIsGood: true / false / null (neutral).
// A row whose figure the country has neither here nor nationally (Spain's median home value: the INE does not publish
// it) is left out rather than shown as a bare «–».
export function statRow(ic, fallback, label, v, nv, fmt, higherIsGood) {
  if (v == null && nv == null) return "";
  let cmp = "";
  if (v != null && nv != null && nv !== 0) {
    const ratio = v / nv;
    const cls = Math.abs(ratio - 1) < 0.03 || higherIsGood == null ? "" : (higherIsGood ? ratio >= 1 : ratio <= 1) ? "good" : "bad";
    // Within 3% of the U.S. value reads as level: no arrow, no colour (the colour uses the same band).
    const arrow = Math.abs(ratio - 1) < 0.03 ? "≈" : ratio > 1 ? "▲" : "▼";
    cmp = `<span class="cmp ${cls}">${arrow} ${t("core.panel.nation", { value: fmt(nv) })}</span>`;
  }
  return `<div class="stat-row"><span class="sl">${icon(ic, fallback, { size: 14 })}${esc(label)}</span><span><b>${fmt(v)}</b>${cmp}</span></div>`;
}

export function amenities(o, n) {
  return `
    ${statRow("unemployment", "😐", t("core.panel.unemployment"), o.unemployment, n.unemployment, (x) => pct(x), false)}
    ${statRow(...incomeIcon(), t("core.panel.income"), o.median_income, n.median_income, dollars, true)}
    ${statRow("l-home", "🏠", t("core.panel.homeValue"), o.home_value, n.home_value, dollars, null)}
    ${statRow("l-homeownership", "🔑", t("core.panel.rent"), o.median_rent, n.median_rent, dollars, false)}
    ${statRow(null, "⚖️", t("core.panel.rentBurden"), o.rent_burden, n.rent_burden, (x) => pct(x), false)}`;
}

// Workforce by industry with location quotients vs. the nation ("specialisation"). limit = max rows (0 = all).
export function industries(o, nation, limit = 0) {
  const n = nation.nation;
  const total = o.employed || 1;
  const nTotal = n.employed || 1;
  let rows = Object.entries(o.jobs || {})
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1]);
  if (limit) rows = rows.slice(0, limit);
  if (!rows.length) return `<p class="muted">${t("core.panel.noIndustries")}</p>`;
  const maxShare = rows[0][1] / total;
  return rows
    .map(([k, v]) => {
      const share = v / total;
      const nShare = (n.jobs?.[k] || 0) / nTotal;
      const lq = nShare > 0 ? share / nShare : 1;
      const tip = t("core.panel.lqTip", { lq: fixed(lq, 1) });
      const badge = lq >= 1.3 ? `<span class="lq hi" title="${tip}">×${fixed(lq, 1)}</span>`
        : lq <= 0.6 ? `<span class="lq lo" title="${tip}">×${fixed(lq, 1)}</span>` : "";
      return `<div class="ind"><span aria-hidden="true">${icon(`i-${k}`, DISTRICT_ICON[k] || "•")}</span>
        <span>${esc(nation.industries?.[k] || k)}${badge}</span><span class="n">${compact(v)} · ${pct(share, 0)}</span>
        <div class="bar"><i style="width:${(share / maxShare) * 100}%;background:${lq >= 1.3 ? "#9fd76a" : "#c9a45c"}"></i></div></div>`;
    })
    .join("");
}

export const gdpRow = (o) =>
  o.gdp != null
    ? `<div class="stat-row"><span class="sl">${icon("y-gold", "💰", { size: 14 })}${o.gdp_year ? t("core.panel.gdpYear", { year: o.gdp_year }) : t("core.panel.gdpLabel")}</span><span><b>${money(o.gdp)}</b>${
        o.population ? `<span class="cmp">${t("core.panel.perPerson", { value: money(o.gdp / o.population) })}</span>` : ""}</span></div>`
    : "";

/** The end of a panel's source line: "; GDP: <vintage>" and "; <yield>: <vintage>" for each yield with a source of its
 * own (Spain's Science), or "". */
export const extraSources = (nation) =>
  (nation.gdp_vintage ? t("core.panel.gdpSource", { vintage: esc(nation.gdp_vintage) }) : "") +
  (nation.yields || []).filter((y) => y.vintage).map((y) => t("core.panel.yieldSource", { label: esc(y.label), vintage: esc(y.vintage) })).join("");

// " · ▲ 3.4% since 2021" from growth / growth_years (cities and states), compared with the U.S. in the tooltip.
// Empty when growth is missing (null means "not measured", never zero).
export function growthSpan(o, n = null) {
  if (!Number.isFinite(o?.growth)) return "";
  const yrs = Array.isArray(o.growth_years) && o.growth_years.length === 2 ? o.growth_years : null;
  const period = yrs ? `${yrs[0]}–${yrs[1]}` : t("core.growth.lastYears");
  const nation = Number.isFinite(n?.growth) ? t("core.growth.nation", { value: signedPct(n.growth) }) : "";
  const tip = t("core.growth.tip", { period, value: signedPct(o.growth), nation });
  const cls = o.growth >= 0 ? "good" : "bad";
  return ` · <span class="growth ${cls}" title="${esc(tip)}">${o.growth >= 0 ? "▲" : "▼"} ${pct(Math.abs(o.growth))}${
    yrs ? ` <span class="since">${t("core.growth.since", { year: yrs[0] })}</span>` : ""}</span>`;
}

export const popLine = (o, extra = "") =>
  `<div class="cp-pop">${icon("pop", "👥", { size: 16 })} ${t("core.panel.pop", { pop: int(o.population), employed: int(o.employed), extra })}</div>`;

/**
 * Fill and show the panel.
 * spec: {kind: "city"|"state", stripe, title, sub, headExtra, sections: [{title, html}], foot, onClose, onPedia, wire(panel)}
 */
export function showPanel(spec) {
  const panel = panelEl();
  panel.dataset.kind = spec.kind;
  const kind = spec.kind === "state" ? country().levels.region.one : t("core.panel.city");
  panel.setAttribute("aria-label", `${kind}: ${spec.title}`);
  panel.innerHTML = `
    <div class="sheet-grip" aria-hidden="true"></div>
    <div class="cp-head">
      <div class="stripe" style="background:${spec.stripe}"></div>
      <button class="icon-btn cp-close" aria-label="${t("core.panel.close")}" title="${t("core.panel.closeTitle")}">${icon("close", "✕", { size: 13 })}</button>
      <div class="cp-kind">${kind}</div>
      <h2 class="cp-name">${spec.titleHtml ?? esc(spec.title)}</h2>
      ${spec.sub ? `<div class="cp-full">${spec.sub}</div>` : ""}
      ${spec.headExtra || ""}
    </div>
    ${spec.sections.filter(Boolean).map((s) => `<section class="cp-section"><h3>${s.title}</h3>${s.html}</section>`).join("")}
    <div class="cp-foot">${spec.foot || ""} <a href="#" data-pedia>${t("core.panel.almanac")}</a></div>`;
  panel.hidden = false;
  panel.scrollTop = 0;
  panel.classList.remove("dragging-sheet");
  panel.style.transform = "";
  document.body.classList.add("panel-open");
  panel.querySelector(".cp-close").onclick = spec.onClose;
  panel.querySelector("[data-pedia]").onclick = (e) => {
    e.preventDefault();
    spec.onPedia?.();
  };
  spec.wire?.(panel);
}

export function hidePanel() {
  const panel = panelEl();
  panel.hidden = true;
  panel.innerHTML = "";
  delete panel.dataset.kind;
  document.body.classList.remove("panel-open");
}

// Bottom-sheet swipe-down to close (mobile). Installed once.
export function installSheetSwipe(onClose) {
  const panel = panelEl();
  let start = null;
  panel.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" || !matchMedia("(max-width: 700px)").matches) return;
    // Only from the grip/head, or anywhere while the sheet is scrolled to the top.
    const fromHead = e.target.closest(".sheet-grip, .cp-head");
    if (!fromHead && panel.scrollTop > 0) return;
    if (e.target.closest("button, a, input")) return;
    start = { y: e.clientY, id: e.pointerId, dy: 0, head: !!fromHead };
  });
  panel.addEventListener("pointermove", (e) => {
    if (!start || e.pointerId !== start.id) return;
    start.dy = Math.max(0, e.clientY - start.y);
    if (start.dy > 6 && (start.head || panel.scrollTop <= 0)) {
      panel.classList.add("dragging-sheet");
      panel.style.transform = `translateY(${start.dy}px)`;
    }
  });
  const end = (e) => {
    if (!start || e.pointerId !== start.id) return;
    const dy = start.dy;
    start = null;
    panel.classList.remove("dragging-sheet");
    panel.style.transform = "";
    if (dy > 80) onClose();
  };
  panel.addEventListener("pointerup", end);
  panel.addEventListener("pointercancel", end);
}
