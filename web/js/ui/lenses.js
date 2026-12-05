// Lens dock: a quick row (Terrain + the 3 most recent lenses), a grouped lens picker, and a rich legend with a
// histogram of hex values whose ramp can be hovered or dragged to highlight a band of values on the map.
import { clock, compact, dollars, esc, fixed, money, pct, plain, signedPct, trimmed } from "../format.js";
import { hasString, t } from "../i18n.js";
import { lensScale } from "../world.js";
import { rampColor, parseHex } from "../color.js";
import { icon, glyph } from "./icon.js";
import { country } from "../app/country.js";
import { norm } from "../app/search.js";
import { placeLines } from "../app/placeLines.js";

export { glyph };

// Whole numbers read as integers, but a real fractional value under 10 keeps 1–2 significant digits so a sparse
// cell (0.34 people/km²) never shows as "0".
const intish = (v) =>
  Number.isInteger(v) || Math.abs(v) >= 10 ? compact(v) : Math.abs(v) < 1 ? plain(+v.toPrecision(1)) : fixed(v, 1);

/** "15 h 24 min"; "54 min" under an hour, "2 h" on the hour. */
export function formatDuration(minutes) {
  const m = Math.round(minutes), h = Math.floor(m / 60);
  if (!h) return t("core.lens.minutes", { n: m });
  return m % 60 ? t("core.lens.hoursMinutes", { h, m: m % 60 }) : t("core.lens.hours", { n: h });
}

/** A lens's scale is a time of day or a duration: its numbers are minutes, shown as such (legend, tooltip, Almanac). */
export const isTimeLens = (lens) => lens.format === "clock" || lens.format === "duration";

// A lens with `signed` (a balance: the migration lenses; a change: the future climate) writes "+5,4" and "−5,4" (U+2212), and a value that rounds to
// zero without a sign. Only the "int" and "float" formats read it.
const signedNum = (lens, v, f) => {
  if (!lens.signed) return f(v);
  const s = f(Math.abs(v));
  return /[1-9]/.test(s) ? (v < 0 ? "−" : "+") + s : s;
};

// `cell` (optional): a hex listed in the lens's `no_data` reads "No data" even when the lens has a `null_label`.
// A lens with `format_value(v)` (an extension's own units, such as the chimneys' kg, t, kt and Mt) writes its values
// and ticks with it.
export function formatLensValue(lens, v, cell = -1) {
  if (v == null || !Number.isFinite(v)) return (lens.no_data?.includes(cell) ? null : lens.null_label) ?? t("core.lens.noData");
  if (lens.format_value) return lens.format_value(v);
  switch (lens.format) {
    case "category": return lens.categories?.[Math.round(v)]?.name ?? t("core.lens.noData");
    // `decimals: 0`: whole units, never abbreviated ("1049 €", not "1 mil €").
    case "usd": case "eur": return (lens.decimals === 0 ? dollars(v) : money(v)) + (lens.per ? "/" + lens.per : "");
    case "pct": return pct(v, lens.decimals ?? (v < 0.1 ? 1 : 0)) + (lens.unit_in_value && lens.unit ? " " + lens.unit : "");
    // A change, with its sign ("+14,5 %", "−8,1 %"); no change is "0,0 %", which a legend tick shortens to "0 %".
    case "signed_pct": return Math.abs(v) < 1e-9 ? pct(0, lens.decimals ?? 1) : signedPct(v, lens.decimals ?? 1);
    // `unit_one`: the unit after exactly 1 ("1 día", "2 días").
    case "int": return signedNum(lens, v, intish) + (perKm2(lens) ? t("core.lens.perKm2")
      : lens.unit ? " " + (Math.round(v) === 1 && lens.unit_one ? lens.unit_one : lens.unit) : "");
    case "minutes": return t("core.lens.minutes", { n: fixed(v, 0) });
    case "clock": return clock(v);
    case "duration": return formatDuration(v);
    case "years": return t("core.lens.years", { n: fixed(v, lens.decimals ?? 1) });
    case "year": return String(Math.round(v)); // a calendar year ("1863"), never grouped or abbreviated
    // A lens with `decimals` writes every value with that many (the climate's "23,0 °C" next to "23,1 °C"), or none
    // from `whole_from` up (the renewable capacity's "957 MW" next to "4,5 MW"). `max_decimals`: as many as the value
    // has, up to that many (a source's "32" and "9,4" stay as written).
    case "float": return signedNum(lens, v, (x) => (lens.decimals != null
      ? fixed(x, Math.abs(x) >= (lens.whole_from ?? Infinity) ? 0 : lens.decimals)
      : lens.max_decimals != null ? trimmed(x, lens.max_decimals) : x < 10 ? fixed(x, 1) : compact(x)))
      + (lens.unit ? " " + lens.unit : "");
  }
  if (lens.unit?.includes("$") || lens.unit?.includes("€")) return money(v);
  return (v < 10 ? fixed(v, 1) : compact(v)) + (perKm2(lens) ? t("core.lens.perKm2") : "");
}

/** A lens value as formatLensValue writes it, except money in full ("12.512 €", "1.830 €/m²"), not "12,5 mil €": the
 *  daily game's clues and the comparative legend's lines, where one figure is read on its own. */
export function exactLensValue(lens, v) {
  if (v == null || !(lens.format === "eur" || lens.format === "usd")) return formatLensValue(lens, v);
  return dollars(v) + (/\/\s*m²$/.test(lens.unit || "") ? "/m²" : "");
}

// A legend tick of a duration lens: whole and half hours ("2 h", "2,5 h"), minutes under an hour. Only when the five
// ticks lie an hour or more apart (the train's 45 min to 7 h): rounding to the half hour would merge closer ones (the
// sun lens's day length, which spans about an hour across Spain), so those keep their minutes. A lens can ask for short
// ticks with `hour_ticks` (the hospital lens, 0 to 2 h): those never round, so a tick off the half hour reads "1 h 23",
// without "min", and "1 h 23 min" next to "1 h 50 min" cannot overprint.
const hourTicks = (lens) => lens.hour_ticks || lens.domain[1] - lens.domain[0] >= 4 * 60;
const halfHours = (v) => t("core.lens.hours", { n: plain(Math.round(v / 30) / 2) });
const durationTick = (lens, v) => {
  if (v < 60) return formatDuration(v);
  const m = Math.round(v);
  if (!lens.hour_ticks || m % 30 === 0) return halfHours(m);
  return t("core.lens.hoursMinutesShort", { h: Math.floor(m / 60), m: String(m % 60).padStart(2, "0") });
};

// A lens with `names_from` names its hexes from that data file, loaded the first time the lens opens (main.js):
// {people: [{name, note?, cell}]}, most famous first. names[k] = "name (note)"; labels[cell] = the people born there.
// A lens with `places_from` does the same from a file that already has the lens's {names, labels}, or its lines as
// rows that app/placeLines.js writes in the page's language with `counties`, world.json's (Spain's public finance
// lines), which the search box does not read.
export const namesFile = (lens) => lens?.names_from ?? lens?.places_from ?? null;

export function namesFrom(doc, n, counties = []) {
  if (Array.isArray(doc?.names)) return { names: doc.names, labels: doc.labels };
  if (Array.isArray(doc?.rows)) return { names: placeLines(doc, counties), labels: doc.labels };
  const names = [];
  const labels = new Array(n);
  (doc?.people || []).forEach((p, k) => {
    names.push(p.note ? `${p.name} (${p.note})` : p.name);
    (labels[p.cell] ||= []).push(k);
  });
  return { names, labels };
}

// A density unit ("people / km²", "habitantes / km²", "inhabitants / km²") prints as " /km²" after the number; a count
// of people ("people", the great people lens in English) does not.
const perKm2 = (lens) => /\/\s*km²$/.test(lens.unit || "");

// A legend tick: the number alone (a long unit such as "adherents per 100 residents" is printed once on the legend's
// unit line instead, so five ticks never overprint), "0" rather than "≤ 0.0" when the scale starts at zero, and
// ≤ / ≥ on the ends because the ramp clamps values beyond its domain. A float lens with `round_ticks` writes its
// ticks from 10 up as whole numbers ("≥ 5000", not "≥ 5000,0") and keeps `decimals` below 10 and in the tooltip.
export function formatLensTick(lens, t, k = -1) {
  const raw = lensValueAt(lens, t);
  const v = lens.format === "int" && Number.isFinite(raw) ? Math.round(raw) : raw; // a count never reads "4.5"
  let short = ((lens.format === "int" || lens.format === "float") && lens.unit && lens.unit.length > 4
    && !(lens.format === "int" && perKm2(lens))) || lens.unit_in_value || lens.per ? { ...lens, unit: null, per: null } : lens;
  if (lens.round_ticks && Math.abs(v) >= 10) short = { ...short, decimals: 0 };
  // A years lens whose unit says more than "years" ("años al nacer") prints that unit on its own line too: the ticks
  // are then the number alone, as "20,0 años21,0 años" would overprint.
  const yearsAlone = lens.format === "years" && lens.unit && lens.unit.length > 5 && Number.isFinite(v);
  let s = lens.format === "duration" && Number.isFinite(v) && hourTicks(lens) ? durationTick(lens, v)
    : yearsAlone ? fixed(v, lens.decimals ?? 1) : formatLensValue(short, v);
  const zero = Number.isFinite(v) && Math.abs(v) < 1e-9;
  if (zero) s = s.replace(/^(\$?)0[.,]0+(?!\d)/, (_, d) => d + "0");
  if (lens.bounded) return s; // the domain is the value's natural range (a share from 0 to 1): nothing lies beyond
  if (k === 0 && !zero) s = "≤ " + s;
  else if (k === 4) s = "≥ " + s;
  return s;
}

// Value at position t (0..1) along the lens ramp: the inverse of world.js lensScale().
export function lensValueAt(lens, t) {
  const [d0, d1] = lens.domain;
  if (lens.scale === "log") return Math.exp(Math.log(d0) + t * (Math.log(d1) - Math.log(d0)));
  if (lens.scale === "sqrt") return (Math.sqrt(Math.max(d0, 0)) + t * (Math.sqrt(d1) - Math.sqrt(Math.max(d0, 0)))) ** 2;
  return d0 + t * (d1 - d0);
}

// Categorical lenses (format "category"): values are indices into lens.categories. These three are the legend's rule
// for which swatches it shows and in which colour; a lens panel's phone key (app/lensPanel.js) draws the same ones.
export const isCategorical = (l) => l?.format === "category" && Array.isArray(l.categories) && l.categories.length > 0;
/** Land hexes (owner >= 0) per category. */
export function categoryCounts(lens, owner) {
  const counts = new Array(lens.categories.length).fill(0);
  for (let i = 0; i < lens.values.length; i++) {
    const v = lens.values[i];
    if (v == null || owner[i] < 0) continue;
    const k = Math.round(v);
    if (k >= 0 && k < counts.length) counts[k]++;
  }
  return counts;
}
export const categoryColor = (lens, k) => lens.categories[k].color || lens.ramp?.[k] || "#888";
/** The categories the legend shows: all of them, or with `hide_empty` only those some hex has. */
export const shownCategories = (lens, counts) => lens.categories.flatMap((_, k) => (!lens.hide_empty || counts[k] > 0 ? [k] : []));

/**
 * The legend's histogram of a continuous lens: BINS bins along its ramp (values beyond the domain go to the end bins),
 * over the land hexes (owner >= 0) with a value, or over `cells` only. Each hex counts 1, or `weights[cell]` (its
 * residents, say). {counts, n (what was counted), max (the largest bin, at least 1)}.
 */
export function lensBins(lens, owner, { weights = null, cells = null } = {}) {
  const counts = new Array(BINS).fill(0);
  const t = lensScale(lens);
  let n = 0;
  const add = (i) => {
    const v = lens.values[i];
    if (v == null || owner[i] < 0) return;
    const tv = t(v);
    if (!Number.isFinite(tv)) return;
    const wt = weights ? weights[i] || 0 : 1;
    counts[Math.max(0, Math.min(BINS - 1, Math.floor(tv * BINS)))] += wt;
    n += wt;
  };
  if (cells) for (const i of cells) add(i);
  else for (let i = 0; i < lens.values.length; i++) add(i);
  return { counts, n, max: Math.max(1, ...counts) };
}

/** Where value v sits along a lens's ramp, 0..1, clamped: {t, side: -1 below the domain, 1 above, 0 inside}. */
export function rampPosition(lens, v) {
  const t = lensScale(lens)(v);
  return { t: Math.max(0, Math.min(1, t)), side: t < 0 ? -1 : t > 1 ? 1 : 0 };
}

/** Whether a lens answers the picker's filter: every word of `q` starts a word of its name or description (so «paro»
 *  finds «Paro registrado» and not «Amparo»). An empty filter keeps every lens. */
export function lensMatches(lens, q) {
  const words = norm(q).split(" ").filter(Boolean);
  if (!words.length) return true;
  const hay = ` ${norm(lens.name)} ${norm(lens.description)} ${norm(lensSubtitle(lens) ?? "")}`;
  return words.every((word) => hay.includes(` ${word}`));
}

// A lens's label on the phone's bottom bar (`short`, at most 10 characters, DECISIONS E737) and the plain words under
// a technical name in the picker (`subtitle`, E738): the lens's own field, or the strings lens.<country>.<id>.short and
// .sub of the interface tables (web/js/i18n/<lang>/lensLabels.js), which hold them for the lenses of lenses.json and
// of the extensions alike. null when it has none: the bar shows the name, the picker nothing more.
function lensText(lens, field, part) {
  if (lens?.[field]) return lens[field];
  const key = `lens.${country().id}.${lens?.id}.${part}`;
  return lens?.id && hasString(key) ? t(key) : null;
}
export const lensShort = (lens) => lensText(lens, "short", "short");
export const lensSubtitle = (lens) => lensText(lens, "subtitle", "sub");

// The lens's name as a bottom-bar button writes it: the whole name, and its short label beside it for the phone, which
// shows the short one and keeps the name for screen readers (style.css body.phone-labels .has-short).
const nameSpans = (lens) => {
  const short = lensShort(lens);
  return `<span class="lens-name">${esc(lens.name)}</span>${short ? `<span class="lens-short" aria-hidden="true">${esc(short)}</span>` : ""}`;
};

// The phone's bottom-bar labels (body.phone-labels, E329) wrap at spaces, never inside a word: a word wider than its
// column takes a smaller font, half a pixel at a time down to MIN_LABEL_PX, instead of a hyphen or «…» (E737). Only the
// labels style.css clamps to two lines are measured, so nothing changes elsewhere.
const MIN_LABEL_PX = 7.5;
export function fitDockLabels(dock) {
  if (!dock || typeof getComputedStyle !== "function" || !document.body?.classList.contains("phone-labels")) return;
  for (const span of dock.querySelectorAll(".lens-btn span")) {
    span.style.fontSize = "";
    const style = getComputedStyle(span);
    if (!/^\d/.test(style.getPropertyValue("-webkit-line-clamp")) || span.clientWidth <= 1) continue; // not a label, or read aloud only
    let px = parseFloat(style.fontSize);
    while (span.scrollWidth > span.clientWidth + 0.5 && px > MIN_LABEL_PX) span.style.fontSize = `${(px -= 0.5)}px`;
  }
}

// The no-lens chip. A country's own map has a «Mapa» layers button beside it with the folded map: there it shows the
// relief (the US map keeps usaciv's icon).
const TERRAIN = {
  id: null, emoji: "🗺️",
  get icon() { return country().id === "us" ? "terrain" : "relief"; },
  get name() { return t("core.lens.terrain"); },
};
const RECENT_KEY = "civusa.recentLenses";
const DEFAULT_RECENT = ["density", "income", "bachelors"];
const BINS = 40;
const HOVER_HALF = 0.08; // half-width of the hover band, in ramp units
const QUANT = 80; // band edges snap to 1/80 of the ramp so tiny mouse moves don't re-render the map

const loadRecent = () => {
  try {
    const v = JSON.parse(localStorage.getItem(RECENT_KEY) || "null");
    return Array.isArray(v) ? v.filter((x) => typeof x === "string") : null;
  } catch {
    return null;
  }
};
const saveRecent = (ids) => {
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(ids)); } catch { /* private mode: fine */ }
};

/** The sources of a lens as plain text, [{name, vintage}]: each source's title (or publisher) and vintage, else the
 *  lens file's vintage, but only for the lenses the file had when this was made. A lens built in the browser
 *  (app.addLens) never takes the file's vintage: the municipal register's date is not the date of a calendar or of the
 *  sun's equations. A lens that also draws on other sources (`also_sources`, e.g. the longevity zones) names each. */
export function lensSourceParts(lensFile, sources = []) {
  const fromFile = new Set(lensFile?.lenses || []);
  const one = (lens, id) => {
    const src = sources.find((s) => s.id === id);
    const name = src ? src.publisher && src.title.length > 44 ? src.publisher : src.title : id;
    const vintage = src?.vintage || (fromFile.has(lens) ? lensFile.vintage : "") || "";
    return { name, vintage };
  };
  return (lens) => [lens.source, ...(lens.also_sources || [])].map((id) => one(lens, id));
}

/** Source parts (lensSourceParts) as one line of plain text: "name · vintage + name · vintage". */
export const sourceText = (parts) => parts.map((p) => [p.name, p.vintage].filter(Boolean).join(" · ")).join(" + ");

/** The legend's source line of a lens, as HTML (sourceText of its lensSourceParts). */
export function lensSourceLine(lensFile, sources = []) {
  const parts = lensSourceParts(lensFile, sources);
  return (lens) => esc(sourceText(parts(lens)));
}

/**
 * opts: {lenses (lenses.json), sources (sources.json list), w (prepared world), onPick(lens|null), onBand(band|null)}
 */
export function initLensDock(opts) {
  const { lenses: lensFile, w } = opts;
  const lenses = lensFile?.lenses || [];
  const sources = opts.sources || [];
  const byId = new Map(lenses.map((l) => [l.id, l]));
  const quick = document.getElementById("lens-quick");
  const moreBtn = document.getElementById("btn-lenses");
  const picker = document.getElementById("lens-picker");
  const legend = document.getElementById("legend");
  let active = null;
  let band = null;
  let loadingId = null; // a lens whose values are on their way (loading()): its button says so
  // The quick row's lenses as stored, and as shown: a stored id an extension adds later (add) waits in `saved` and
  // takes its place back when its lens arrives; until then lenses.json fills the row.
  let saved = loadRecent() || DEFAULT_RECENT;
  const fromSaved = () => {
    const ids = saved.filter((id) => byId.has(id));
    for (const l of lenses) if (ids.length < 3 && !ids.includes(l.id)) ids.push(l.id);
    return ids.slice(0, 3);
  };
  let recent = fromSaved();
  const putFirst = (id) => {
    recent = saved = [id, ...recent].slice(0, 3);
    saveRecent(recent);
  };
  let restoreFocus = null;
  const histCache = new Map();
  // Comparisons laid over the legend (setCompare; the compare extension): nothing until something sets them.
  const cmp = { weights: null, marks: [], subset: null, slot: null };

  // ---- quick row + picker -------------------------------------------------------------------------------------
  // CSS gradient stops: a smooth ramp, or hard-edged blocks for a categorical lens.
  const rampStops = (l) => (l.format === "category"
    ? l.ramp.map((c, k, a) => `${esc(c)} ${(k / a.length) * 100}% ${((k + 1) / a.length) * 100}%`).join(",")
    : l.ramp.map(esc).join(","));
  const isActive = (l) => (l.id ?? null) === (active?.id ?? null);
  const busy = (l) => (l.id != null && l.id === loadingId ? ` busy" aria-busy="true` : "");
  const quickBtn = (l) =>
    `<button class="lens-btn ${isActive(l) ? "active" : ""}${lensShort(l) ? " has-short" : ""}${busy(l)}" data-id="${esc(l.id ?? "")}" aria-pressed="${isActive(l)}"
      title="${esc(t(l.id ? "core.lens.lensTitle" : "core.lens.noLensTitle", { name: l.name }))}">${glyph(l, 15)}${nameSpans(l)}</button>`;

  function renderQuick() {
    const row = [TERRAIN, ...recent.map((id) => byId.get(id)).filter(Boolean)];
    quick.innerHTML = row.map(quickBtn).join("");
    const inRow = !active || recent.includes(active.id);
    moreBtn.classList.toggle("active", !inRow);
    moreBtn.classList.toggle("busy", loadingId != null && !recent.includes(loadingId));
    moreBtn.classList.toggle("has-short", !inRow && !!lensShort(active));
    moreBtn.innerHTML = `${icon("layers", "▤", { size: 15 })}${inRow ? `<span>${t("core.lens.lenses")}</span>` : nameSpans(active)}<span class="caret" aria-hidden="true">▾</span>`;
    moreBtn.title = t("core.lens.allTitle");
    moreBtn.hidden = !lenses.length;
    fitQuick();
  }

  // When the quick row does not fit its dock (a panel open beside it), the lenses that are not active show their
  // icon only, instead of the last button being cut off; if even that does not fit (a dock and a panel open at once),
  // the recent lenses that are not active go, the last first: they stay in the picker. Measured with everything shown;
  // nothing changes when it fits.
  function fitQuick() {
    const over = () => quick.scrollWidth > quick.clientWidth + 1;
    const recents = [...quick.querySelectorAll(".lens-btn")].filter((b) => b.dataset.id && !b.classList.contains("active"));
    for (const b of recents) b.hidden = false;
    quick.classList.remove("icons");
    quick.classList.toggle("icons", over());
    for (const b of recents.reverse()) {
      if (!over()) break;
      b.hidden = true;
    }
    fitDockLabels(quick.parentNode);
  }
  const area = document.getElementById("lens-area");
  if (area && typeof ResizeObserver === "function") new ResizeObserver(() => fitQuick()).observe(area);
  // The extensions add bottom-bar buttons (the map layers, the expedition), rewrite their labels and bring their own
  // style sheets later (ext/expedicion): each one narrows the columns, changes a word or lays a label out anew, so the
  // labels are fitted again (attributes are not watched: fitting sets them).
  const dockEl = quick.parentNode;
  if (dockEl && typeof MutationObserver === "function") {
    let queued = 0;
    const refit = () => {
      if (!queued) queued = setTimeout(() => { queued = 0; fitDockLabels(dockEl); }); // once per batch of changes
    };
    new MutationObserver(refit).observe(dockEl, { childList: true, subtree: true, characterData: true });
    document.addEventListener("load", (e) => e.target?.rel === "stylesheet" && refit(), true); // load does not bubble
  }

  // A page with `lens_filter` (pipeline/site.py) puts a filter and a row of group chips over the picker's tiles.
  const filterOn = !!country().lens_filter;
  let query = "";

  function renderPicker() {
    const groups = [...(lensFile?.groups || [])];
    const known = new Set(groups.map((g) => g.id));
    if (lenses.some((l) => !known.has(l.group))) groups.push({ id: "__other", name: t("core.lens.other") });
    const sections = [{ g: { id: "base", name: t("core.lens.baseMap"), icon: "terrain" }, items: [TERRAIN] },
      ...groups.map((g) => ({ g, items: lenses.filter((l) => (g.id === "__other" ? !known.has(l.group) : l.group === g.id)) }))]
      .filter((x) => x.items.length);
    const tile = (l) => `<button class="lp-tile ${isActive(l) ? "active" : ""}${busy(l)}" data-id="${esc(l.id ?? "")}" aria-pressed="${isActive(l)}"
        title="${esc(l.description || l.name)}">
        <span class="lp-ic">${glyph(l, 20)}</span><span class="lp-nm">${esc(l.name)}</span>${lensSubtitle(l) ? `<span class="lp-sub">${esc(lensSubtitle(l))}</span>` : ""}
        ${l.ramp ? `<i class="lp-ramp" style="background:linear-gradient(90deg, ${rampStops(l)})"></i>` : `<i class="lp-ramp terrain"></i>`}
      </button>`;
    const sec = ({ g, items }) => `<section class="lp-group" data-group="${esc(g.id)}"><h4>${icon(g.icon || `g-${g.id}`, "", { size: 14 })}${esc(g.name)}</h4>
        <div class="lp-tiles">${items.map(tile).join("")}</div></section>`;
    const head = `<div class="lp-head"><span>${t("core.lens.choose")}</span><button class="icon-btn lp-close" aria-label="${t("core.lens.closePicker")}">${icon("close", "✕", { size: 12 })}</button></div>`;
    const body = sections.map(sec).join("");
    if (!filterOn) {
      picker.innerHTML = `${head}<div class="lp-body">${body}</div>`;
      return;
    }
    // The head and the filter are written once, so a re-render (a lens loads while the picker is open) keeps what the
    // visitor is typing and where the caret is.
    if (!picker.querySelector(".lp-filter")) {
      picker.innerHTML = `${head}<div class="lp-find"><input type="search" class="lp-filter" placeholder="${esc(t("core.lens.filter"))}"
        aria-label="${esc(t("core.lens.filterLabel"))}" autocomplete="off" spellcheck="false"><nav class="lp-jump" aria-label="${esc(t("core.lens.jump"))}"></nav></div>
      <div class="lp-body"></div><p class="lp-none" role="status" hidden></p>`;
    }
    picker.querySelector(".lp-body").innerHTML = body;
    picker.querySelector(".lp-jump").innerHTML = sections.map(({ g }) => `<button type="button" class="lp-chip" data-jump="${esc(g.id)}">${icon(g.icon || `g-${g.id}`, "", { size: 13 })}<span>${esc(g.name)}</span></button>`).join("");
    applyFilter();
  }

  // Hide the tiles the filter leaves out, then the groups (and their chips) left empty; say so when nothing is left.
  function applyFilter() {
    let shown = 0;
    for (const section of picker.querySelectorAll(".lp-group")) {
      let here = 0;
      for (const tile of section.querySelectorAll(".lp-tile")) {
        tile.hidden = !lensMatches(byId.get(tile.dataset.id) || TERRAIN, query);
        if (!tile.hidden) here++;
      }
      shown += here;
      section.hidden = !here;
      const chip = picker.querySelector(`.lp-chip[data-jump="${section.dataset.group}"]`);
      if (chip) chip.hidden = !here;
    }
    const none = picker.querySelector(".lp-none");
    none.hidden = shown > 0;
    none.textContent = shown ? "" : t("core.lens.noMatch", { q: query.trim() });
  }
  const visibleTiles = () => [...picker.querySelectorAll(".lp-tile")].filter((el) => !el.hidden && !el.closest(".lp-group")?.hidden);

  /** Put the caret in the picker's filter, when it has one: true if it did. */
  function focusFilter() {
    const input = picker.hidden ? null : picker.querySelector(".lp-filter");
    input?.focus();
    input?.select();
    return !!input;
  }

  function pick(id, fromPicker) {
    const lens = id ? byId.get(id) || null : null;
    if (lens && fromPicker && !recent.includes(lens.id)) putFirst(lens.id);
    opts.onPick(lens);
  }

  // The note's `see_also` button (seeAlsoHtml): one listener for every legend render.
  legend.onclick = (e) => {
    const b = e.target.closest?.("[data-see]");
    if (b) pick(b.dataset.see);
  };

  quick.onclick = (e) => {
    const b = e.target.closest("button[data-id]");
    if (b) pick(b.dataset.id, false);
  };
  picker.onclick = (e) => {
    if (e.target.closest(".lp-close")) return closePicker();
    const chip = e.target.closest(".lp-chip");
    if (chip) {
      const body = picker.querySelector(".lp-body");
      const section = picker.querySelector(`.lp-group[data-group="${chip.dataset.jump}"]`);
      if (!section) return;
      body.scrollTop += section.getBoundingClientRect().top - body.getBoundingClientRect().top;
      section.querySelector(".lp-tile:not([hidden])")?.focus({ preventScroll: true });
      return;
    }
    const b = e.target.closest("button[data-id]");
    if (!b) return;
    pick(b.dataset.id, true);
    closePicker();
  };
  moreBtn.onclick = () => (picker.hidden ? openPicker() : closePicker());
  document.addEventListener("pointerdown", (e) => {
    if (!picker.hidden && !picker.contains(e.target) && !moreBtn.contains(e.target)) closePicker(false);
  });
  picker.addEventListener("input", (e) => {
    if (!e.target.classList?.contains("lp-filter")) return;
    query = e.target.value;
    applyFilter();
  });
  picker.addEventListener("keydown", (e) => {
    const tiles = visibleTiles();
    // From the filter, Down goes to the first tile and Enter picks it.
    if (e.target.classList?.contains("lp-filter")) {
      if (e.key === "ArrowDown" && tiles.length) { e.preventDefault(); tiles[0].focus(); }
      else if (e.key === "Enter" && tiles.length) { e.preventDefault(); tiles[0].click(); }
      return;
    }
    const i = tiles.indexOf(document.activeElement);
    if (i < 0) return;
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (step) {
      e.preventDefault();
      tiles[(i + step + tiles.length) % tiles.length].focus();
    }
  });

  function openPicker() {
    query = "";
    const input = picker.querySelector(".lp-filter");
    if (input) input.value = "";
    renderPicker();
    restoreFocus = document.activeElement;
    picker.hidden = false;
    legend.classList.add("behind");
    moreBtn.setAttribute("aria-expanded", "true");
    // With a mouse the caret goes to the filter; on a touch screen it would pop up the keyboard over the tiles.
    const fine = typeof matchMedia === "function" && matchMedia("(pointer: fine)").matches;
    if (!(fine && focusFilter())) (picker.querySelector(".lp-tile.active") || picker.querySelector(".lp-tile"))?.focus();
  }
  function closePicker(restore = true) {
    if (picker.hidden) return;
    picker.hidden = true;
    legend.classList.remove("behind");
    moreBtn.setAttribute("aria-expanded", "false");
    if (restore && restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    else if (restore) moreBtn.focus();
  }

  // ---- legend ---------------------------------------------------------------------------------------------------
  // Cached per lens while its values array stays the same (a lens whose values are replaced, such as the fiesta
  // calendar's month, is counted again).
  // Also per weights and subset: `dep` is what else the data was made from (compared by identity).
  const cached = (key, lens, make, dep = null) => {
    const c = histCache.get(key);
    if (c?.values === lens.values && c.dep === dep) return c.data;
    const data = make();
    histCache.set(key, { values: lens.values, dep, data });
    return data;
  };
  const histogram = (lens) => (cmp.weights
    ? cached(`w:${lens.id}`, lens, () => lensBins(lens, w.raw.owner, { weights: cmp.weights }), cmp.weights)
    : cached(lens.id, lens, () => lensBins(lens, w.raw.owner)));
  const subsetBins = (lens) => cached(`s:${lens.id}:${cmp.weights ? "w" : "h"}`, lens, () =>
    lensBins(lens, w.raw.owner, { weights: cmp.weights, cells: cmp.subset.cells }), cmp.subset.cells);

  const sourceLine = lensSourceLine(lensFile, sources);

  // Categorical lenses (format "category"): values are indices into lens.categories, whose colours are the ramp
  // stops (domain [0, n-1], linear), so world.js colours them exactly. The legend is a row of swatches; clicking
  // one shows only that category (the same band mechanism as the histogram). A lens with `hide_empty` leaves out
  // the swatches of categories no hex has (shownCategories; the timeline's trades of a year).
  const catBand = (l, k) => {
    const n = l.categories.length;
    if (n < 2) return [-Infinity, Infinity];
    const h = 0.5 / (n - 1);
    return [k === 0 ? -Infinity : k / (n - 1) - h, k === n - 1 ? Infinity : k / (n - 1) + h];
  };
  const catCounts = (l) => cached(`cat:${l.id}`, l, () => categoryCounts(l, w.raw.owner));
  // A lens's `author_note`: a line from the map's author, shown only in the full legend (DECISIONS A184).
  const authorNoteHtml = (l) => (l.author_note ? `<div class="lg-note lg-author">${esc(l.author_note)}</div>` : "");
  // A lens with `see_also` ({lens, label}, set by an extension) ends its note with a button to that lens (the annual
  // tourists per resident to «Turistas del mes», A379).
  const seeAlsoHtml = (l) => (l.see_also && byId.has(l.see_also.lens)
    ? `<div class="lg-see"><button type="button" class="lg-fly-btn" data-see="${esc(l.see_also.lens)}">${esc(l.see_also.label)}</button></div>` : "");
  const noteHtml = (l) => (l.note ? `<div class="lg-note">${esc(l.note)}</div>` : "") + seeAlsoHtml(l) + authorNoteHtml(l);
  // A lens with `fly_to` (indices into its names) lists those names under its swatches; a click brings the hexes
  // labelled with one into view (a zone hidden under a city banner, the longevity zones of Madrid and Barcelona).
  const flyHtml = (l) => (l.fly_to?.length && l.names && l.labels ? `<div class="lg-fly"><span>${t("core.lens.flyTo")}</span>
      ${l.fly_to.map((k) => `<button type="button" class="lg-fly-btn" data-k="${k}">${esc(l.names[k])}</button>`).join("")}</div>` : "");
  const flyCells = (l, k) => l.labels.flatMap((ks, c) => (ks?.includes(k) ? [c] : []));
  // Both legends' title row: the lens, the details toggle and the close button.
  const legendHead = (l) => `<div class="lg-head"><span class="lg-ic">${glyph(l, 18)}</span><span class="title">${esc(l.heading || l.name)}</span>
        <button class="icon-btn lg-more" aria-expanded="${legendExpanded}" aria-label="${t("core.lens.showFull")}" title="${t("core.lens.details")}">${legendExpanded ? "−" : "+"}</button>
        <button class="icon-btn lg-close" aria-label="${t("core.lens.off")}" title="${t("core.lens.backToTerrain")}">${icon("close", "✕", { size: 11 })}</button></div>`;

  // A lens built in the browser whose values are not in yet (domain null): its name and description, no scale.
  function renderPendingLegend(l) {
    legend.hidden = false;
    legend.innerHTML = `
      ${legendHead(l)}
      <div class="desc">${esc(l.description || l.unit || "")}</div>
      ${noteHtml(l)}`;
    legend.querySelector(".lg-close").onclick = () => opts.onPick(null);
    legend.querySelector(".lg-more").onclick = () => {
      legendExpanded = !legendExpanded;
      renderLegend();
    };
  }

  function renderCategoricalLegend(l) {
    const counts = catCounts(l);
    const sw = shownCategories(l, counts).map((k) => { const c = l.categories[k]; return `<button type="button" class="lg-cat" data-k="${k}" aria-pressed="false"
        title="${esc(c.description || c.name)} (${t("core.hexes", { n: counts[k] })})"><i style="background:${esc(categoryColor(l, k))}"></i><span>${esc(c.name)}</span></button>`; }).join("");
    legend.hidden = false;
    legend.innerHTML = `
      ${legendHead(l)}
      <div class="desc">${esc(l.description || l.unit || "")}</div>
      ${noteHtml(l)}
      <div class="lg-cats" role="group" aria-label="${esc(t("core.lens.categories", { name: l.name }))}">${sw}</div>
      ${flyHtml(l)}
      ${cmpHtml()}
      <div class="lg-meta"><span class="src">${sourceLine(l)}</span></div>
      <div class="lg-hint" aria-live="polite">${t("core.lens.catHint")}</div>`;
    legend.querySelector(".lg-close").onclick = () => opts.onPick(null);
    legend.classList.toggle("expanded", legendExpanded);
    legend.querySelector(".lg-more").onclick = () => {
      legendExpanded = !legendExpanded;
      renderLegend();
    };
    const fly = legend.querySelector(".lg-fly");
    if (fly) fly.onclick = (e) => {
      const b = e.target.closest("button[data-k]");
      if (b) opts.onFly?.(flyCells(l, +b.dataset.k));
    };
    legend.querySelector(".lg-cats").onclick = (e) => {
      const b = e.target.closest(".lg-cat");
      if (!b) return;
      const nb = catBand(l, +b.dataset.k);
      setBand(same(nb, band) ? null : nb);
    };
    afterLegend();
  }

  function showCategoricalBand() {
    const l = active;
    const hint = legend.querySelector(".lg-hint");
    let picked = -1;
    legend.querySelectorAll(".lg-cat").forEach((b) => {
      const on = !!band && same(catBand(l, +b.dataset.k), band);
      if (on) picked = +b.dataset.k;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
    });
    legend.querySelector(".lg-cats")?.classList.toggle("filtered", !!band);
    if (hint) {
      hint.textContent = picked >= 0 ? t("core.lens.showingOnly", { what: l.categories[picked].name }) : t("core.lens.catHint");
      hint.classList.toggle("on", picked >= 0);
    }
  }

  let legendExpanded = false;
  function renderLegend() {
    if (!active) {
      legend.hidden = true;
      legend.innerHTML = "";
      return;
    }
    const l = active;
    // A lens with `touch_details` shows its description on a phone once the legend is expanded (style.css).
    legend.classList.toggle("touch-details", !!l.touch_details);
    if (isCategorical(l)) return renderCategoricalLegend(l);
    if (!l.domain) return renderPendingLegend(l);
    const ticks = [0, 0.25, 0.5, 0.75, 1]
      .map((t, k) => `<span style="left:${t * 100}%;transform:translateX(-${t * 100}%)">${esc(formatLensTick(l, t, k))}</span>`)
      .join("");
    const hib = l.higher_is === "good" ? `<span class="hib good">${t("core.lens.higherBetter")}</span>`
      : l.higher_is === "bad" ? `<span class="hib bad">${t("core.lens.higherWorse")}</span>` : "";
    // A lens with `compare: false` (a score of places, not of hexes) has no histogram and no comparisons.
    const hexes = l.compare !== false;
    legend.hidden = false;
    legend.innerHTML = `
      ${legendHead(l)}
      <div class="desc">${esc(l.description || l.unit || "")}</div>
      ${noteHtml(l)}
      <div class="lg-scale" role="slider" tabindex="0" aria-label="${esc(t("core.lens.scaleLabel", { name: l.name }))}"
        aria-valuemin="0" aria-valuemax="100" aria-valuenow="50">
        ${hexes ? `<canvas class="lg-hist" aria-hidden="true"></canvas>` : ""}
        <div class="ramp" style="background:linear-gradient(90deg, ${l.ramp.map(esc).join(",")})"><div class="band-mark" hidden></div></div>
        ${hexes && cmp.slot ? `<div class="lg-marks" aria-hidden="true"></div>` : ""}
      </div>
      <div class="ticks">${ticks}</div>
      ${l.unit ? `<div class="lg-unit">${esc(l.unit)}</div>` : ""}
      ${hexes ? cmpHtml() : ""}
      <div class="lg-meta">${hib}<span class="src">${l.unit ? esc(l.unit) + " · " : ""}${sourceLine(l)}</span></div>
      <div class="lg-hint" aria-live="polite">${t("core.lens.scaleHint")}</div>`;
    legend.querySelector(".lg-close").onclick = () => opts.onPick(null);
    legend.classList.toggle("expanded", legendExpanded);
    legend.querySelector(".lg-more").onclick = () => {
      // Beside a docked dashboard the legend is a compact strip; this expands it (and remembers it for the session).
      legendExpanded = !legendExpanded;
      renderLegend();
    };
    wireScale(legend.querySelector(".lg-scale"));
    drawHist();
    afterLegend();
  }

  // ---- comparisons (setCompare) ---------------------------------------------------------------------------------
  const cmpHtml = () => (cmp.slot ? `<div class="lg-cmp"></div>` : "");
  // After a legend render: the slot fills its box and the marks take their places.
  function afterLegend() {
    const el = legend.querySelector(".lg-cmp");
    if (el && cmp.slot && active) cmp.slot(el, active);
    placeMarks();
  }

  // The ticks over the histogram and ramp (continuous lenses), or the hovered hex's swatch (categorical ones). A "here"
  // mark reads its hex's value now, so a lens whose values were replaced (refreshLens) never shows a stale one.
  function placeMarks() {
    if (!active) return;
    const valueOf = (m) => (m.id === "here" ? (m.cell >= 0 ? active.values[m.cell] : null) : m.v);
    if (isCategorical(active)) {
      const here = cmp.marks.find((m) => m.id === "here");
      const k = here ? valueOf(here) : null;
      // Two lookups, not a pass over every swatch: the ancient peoples lens has a swatch per people.
      legend.querySelector(".lg-cat.here")?.classList.remove("here");
      if (k != null && Number.isFinite(k)) legend.querySelector(`.lg-cat[data-k="${Math.round(k)}"]`)?.classList.add("here");
      return;
    }
    const box = legend.querySelector(".lg-marks");
    if (!box || !active.domain) return;
    const byId = new Map([...box.children].map((el) => [el.dataset.id, el]));
    for (const m of cmp.marks) {
      const v = valueOf(m);
      let el = byId.get(m.id);
      byId.delete(m.id);
      if (v == null || !Number.isFinite(v)) {
        if (el) el.hidden = true;
        continue;
      }
      if (!el) {
        el = document.createElement("div");
        el.className = `lg-mark ${m.id}`;
        el.dataset.id = m.id;
        box.appendChild(el);
      }
      const { t: at, side } = rampPosition(active, v);
      el.hidden = false;
      el.style.left = at * 100 + "%";
      el.classList.toggle("flip", at > 0.8); // the label goes left of a tick near the right end
      // A value beyond the domain sits at the end of the ramp, with ≤ / ≥ as the end ticks have (CSS shows the label).
      const label = m.label ? (side < 0 && !active.bounded ? "≤ " : side > 0 && !active.bounded ? "≥ " : "") + m.label : "";
      if (el.dataset.label !== label) el.dataset.label = label;
    }
    for (const el of byId.values()) el.remove();
  }

  /** Merge comparison settings (see docs/DATA_CONTRACTS.md, extension API): weights, marks, subset, slot. */
  function setCompare(partial = {}) {
    const redraw = "weights" in partial || "subset" in partial;
    Object.assign(cmp, partial);
    if ("slot" in partial) return renderLegend();
    if (redraw) drawHist();
    if ("marks" in partial) placeMarks();
  }

  function drawHist() {
    const cv = legend.querySelector(".lg-hist");
    if (!cv || !active) return;
    const dpr = window.devicePixelRatio || 1;
    const cssW = cv.clientWidth || 256, cssH = cv.clientHeight || 38;
    if (cv.width !== Math.round(cssW * dpr)) cv.width = Math.round(cssW * dpr);
    if (cv.height !== Math.round(cssH * dpr)) cv.height = Math.round(cssH * dpr);
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (!active.ramp) return;
    ctx.clearRect(0, 0, cssW, cssH);
    const h = histogram(active);
    const stops = active.ramp.map(parseHex);
    const bw = cssW / BINS;
    for (let b = 0; b < BINS; b++) {
      const c = h.counts[b];
      if (!c) continue;
      const tc = (b + 0.5) / BINS;
      const hh = Math.max(1.5, Math.sqrt(c / h.max) * (cssH - 2));
      const inBand = !band || (tc >= band[0] && tc <= band[1]);
      const [r, g, bl] = rampColor(stops, tc);
      ctx.fillStyle = `rgba(${r | 0},${g | 0},${bl | 0},${inBand ? 1 : 0.22})`;
      ctx.fillRect(b * bw + 0.5, cssH - hh, Math.max(1, bw - 1), hh);
    }
    ctx.fillStyle = "rgba(201,164,92,.45)";
    ctx.fillRect(0, cssH - 1, cssW, 1);
    if (cmp.subset) drawOutline(ctx, subsetBins(active), bw, cssH);
  }

  // A subset's bars (a province) as an outline over the whole's, scaled to its own largest bin, so the two shapes are
  // what is compared. Light on a dark casing, so it reads over every ramp (the income ramp's bars are gold).
  function drawOutline(ctx, s, bw, cssH) {
    ctx.beginPath();
    let open = false;
    for (let b = 0; b < BINS; b++) {
      const c = s.counts[b];
      if (!c) {
        if (open) ctx.lineTo(b * bw, cssH - 0.5);
        open = false;
        continue;
      }
      const y = cssH - Math.max(1.5, Math.sqrt(c / s.max) * (cssH - 2));
      if (!open) ctx.moveTo(b * bw, cssH - 0.5);
      ctx.lineTo(b * bw, y);
      ctx.lineTo((b + 1) * bw, y);
      open = true;
    }
    if (open) ctx.lineTo(BINS * bw, cssH - 0.5);
    ctx.lineJoin = "round";
    ctx.strokeStyle = "rgba(10,14,20,.85)";
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.strokeStyle = "#fff";
    ctx.lineWidth = 1.25;
    ctx.stroke();
  }

  function showBand() {
    if (isCategorical(active)) return showCategoricalBand();
    const mark = legend.querySelector(".band-mark");
    const hint = legend.querySelector(".lg-hint");
    const scale = legend.querySelector(".lg-scale");
    if (!mark || !active) return;
    if (!band) {
      mark.hidden = true;
      hint.textContent = t("core.lens.scaleHint");
      hint.classList.remove("on");
    } else {
      const a = Math.max(0, band[0]), b = Math.min(1, band[1]);
      mark.hidden = false;
      mark.style.left = a * 100 + "%";
      mark.style.width = Math.max(0.5, (b - a) * 100) + "%";
      const lo = band[0] <= 0 && !active.bounded ? "≤ " + formatLensValue(active, lensValueAt(active, b)) : null;
      const hi = band[1] >= 1 && !active.bounded ? "≥ " + formatLensValue(active, lensValueAt(active, a)) : null;
      const txt = band[0] <= 0 && band[1] >= 1 ? t("core.lens.allValues")
        : lo || hi || `${formatLensValue(active, lensValueAt(active, a))} – ${formatLensValue(active, lensValueAt(active, b))}`;
      hint.textContent = t("core.lens.showingOnly", { what: txt });
      hint.classList.add("on");
      scale.setAttribute("aria-valuenow", String(Math.round(((a + b) / 2) * 100)));
    }
    drawHist();
  }

  // Normalise a raw [t0, t1] into a quantised band that reaches past the ends of the ramp when it touches them
  // (so "the top" includes values above the domain).
  function normBand(t0, t1) {
    let a = Math.min(t0, t1), b = Math.max(t0, t1);
    a = Math.round(a * QUANT) / QUANT;
    b = Math.round(b * QUANT) / QUANT;
    if (b - a < 1 / QUANT) b = a + 1 / QUANT;
    return [a <= 0 ? -Infinity : a, b >= 1 ? Infinity : b];
  }
  const same = (p, q) => (p === q) || (p && q && p[0] === q[0] && p[1] === q[1]);
  function setBand(b) {
    if (same(b, band)) return;
    band = b;
    showBand();
    opts.onBand(b);
  }

  function wireScale(el) {
    let dragFrom = null;
    let center = 0.5;
    const tAt = (e) => {
      const r = el.getBoundingClientRect();
      return Math.max(0, Math.min(1, (e.clientX - r.left) / Math.max(1, r.width)));
    };
    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      el.setPointerCapture(e.pointerId);
      dragFrom = tAt(e);
      setBand(normBand(dragFrom - HOVER_HALF / 2, dragFrom + HOVER_HALF / 2));
    });
    el.addEventListener("pointermove", (e) => {
      const t = tAt(e);
      center = t;
      if (dragFrom != null) {
        if (Math.abs(t - dragFrom) > 0.01) setBand(normBand(dragFrom, t));
      } else if (e.pointerType === "mouse") {
        // Near either end the band runs off the ramp, so "the top" includes values above the domain.
        let a = t - HOVER_HALF, b = t + HOVER_HALF;
        if (b > 0.96) b = 1;
        if (a < 0.04) a = 0;
        setBand(normBand(a, b));
      }
    });
    const end = (e) => {
      if (dragFrom == null) return;
      const wasTap = Math.abs(tAt(e) - dragFrom) <= 0.01;
      dragFrom = null;
      // Touch: a tap with no drag clears the highlight; a drag keeps it until the next tap.
      if (e.pointerType !== "mouse" && wasTap) setBand(null);
    };
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", () => (dragFrom = null));
    el.addEventListener("pointerleave", (e) => {
      if (e.pointerType === "mouse" && dragFrom == null) setBand(null);
    });
    el.addEventListener("keydown", (e) => {
      const step = { ArrowRight: 0.05, ArrowUp: 0.05, ArrowLeft: -0.05, ArrowDown: -0.05 }[e.key];
      if (step) {
        e.preventDefault();
        center = Math.max(0, Math.min(1, center + step));
        setBand(normBand(center - HOVER_HALF, center + HOVER_HALF));
      } else if (e.key === "Escape" && band) {
        e.stopPropagation();
        setBand(null);
      }
    });
    el.addEventListener("blur", () => band && dragFrom == null && setBand(null));
  }

  window.addEventListener("resize", () => drawHist());

  return {
    // Called by main whenever the lens changes (band is reset by main at the same time).
    render(lens, b = null) {
      // A new lens drops the marks and the subset of the old one; the weights (by hex or by resident) stay.
      if (lens !== active) Object.assign(cmp, { marks: [], subset: null });
      active = lens;
      band = b;
      renderQuick();
      if (!picker.hidden) renderPicker();
      renderLegend();
      showBand();
    },
    // A lens whose values are on their way (main.js setLens), or null once they are in or failed: its button pulses.
    loading(lens) {
      const id = lens?.id ?? null;
      if (id === loadingId) return;
      loadingId = id;
      renderQuick();
      if (!picker.hidden) renderPicker();
    },
    // A lens main.js added to lenses.json's list after the dock started (app.addLens).
    add(lens) {
      byId.set(lens.id, lens);
      if (saved.includes(lens.id) && !recent.includes(lens.id)) {
        recent = fromSaved();
        renderQuick();
      }
      if (!picker.hidden) renderPicker();
    },
    remember(id) {
      if (!byId.has(id) || recent.includes(id)) return;
      putFirst(id);
      renderQuick();
    },
    openPicker,
    closePicker,
    focusFilter,
    setCompare,
    clearBand() { setBand(null); },
    get pickerOpen() { return !picker.hidden; },
    get band() { return band; },
  };
}
