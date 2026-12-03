import { esc, int, popShort, compact } from "../format.js";
import { formatLensValue } from "./lenses.js";
import { glyph } from "./icon.js";
import { FOREIGN } from "../world.js";
import { t } from "../i18n.js";

const el = () => document.getElementById("tooltip");

const nameOf = (table, id) => table.find((t) => t.id === id)?.name;

// A lens with `names` and per-hex `labels` (indices into names) lists what covers the hex, up to this many.
const LABELS_SHOWN = 8;

// Lines an extension adds to a land hex's tooltip while it is on (the daily game's request: the values its conditions
// read): fn(cell, lens) → plain text, a list of them, or nothing. Returns the function that takes it off.
const extraLines = new Set();
export function addCellTipLines(fn) {
  extraLines.add(fn);
  return () => extraLines.delete(fn);
}
// While an extension takes the map's clicks (a game tab), what a click on a hex does instead of opening a panel:
// fn(cell) → plain text, "" for no line, or null to keep the map's own line. Returns the function that takes it off.
let clickHint = null;
export function setClickHint(fn) {
  clickHint = fn;
  return () => {
    if (clickHint === fn) clickHint = null;
  };
}
// The click line of hex `cell` (or of a city's banner, at its hex) when an extension says it, else null.
function hintLine(cell) {
  const h = clickHint?.(cell) ?? null;
  return h == null ? null : h ? `<span class="muted">${esc(h)}</span>` : "";
}

// What a click on a city does: open it, or, for a lens with `click_city` whose panel takes city clicks too (the route
// panel), what its click_hint says.
const cityHint = (lens) => (lens?.click_city && lens.click_hint ? esc(lens.click_hint) : t("core.tip.openCity"));

// `tapped`: shown by a tap on a touch screen (a lens with touch_details), so the last line says a second tap opens it.
export function showCellTooltip(mx, my, w, i, lens, showResources = true, tapped = false) {
  const raw = w.raw;
  const lines = [];
  const city = w.cityByCell.get(i);
  if (city) lines.push(`<b>${esc(city.name)}</b> <span class="muted">· ${t("core.people", { n: popShort(city.population) })}</span>`);

  const wt = w.water[i];
  if (wt) {
    const depth = raw.elev[i] < 0 ? ` <span class="muted">· ${t("core.tip.deep", { n: int(-raw.elev[i]) })}</span>` : "";
    lines.push(`<b>${esc(nameOf(w.tables.water, wt) || t("core.tip.water"))}</b>${depth}`);
  } else {
    const cover = w.cover[i] > 0 ? nameOf(w.tables.cover, w.cover[i]) : null;
    const relief = w.relief[i] > 0 ? nameOf(w.tables.relief, w.relief[i]) : null;
    const terrain = [cover, relief].filter(Boolean).join(" · ") || (relief ?? t("core.tip.land"));
    lines.push(`<b>${esc(terrain)}</b> <span class="muted">· ${int(raw.elev[i])} m</span>`);
  }
  const o = raw.owner[i];
  if (o >= 0) {
    const county = raw.county[i] >= 0 ? raw.counties[raw.county[i]].name + ", " : "";
    lines.push(`${esc(county)}${esc(raw.states[o].name)}`);
    if (lens) lines.push(`${glyph(lens, 13)} ${esc(lens.heading || lens.name)}: <b>${formatLensValue(lens, lens.values[i], i)}</b>`);
    // A lens's own lines for the hex (lens.tip(i): a string, or a list of them).
    for (const more of [].concat(lens?.tip?.(i) ?? [])) if (more) lines.push(`<span class="muted">${esc(more)}</span>`);
    for (const f of extraLines) for (const more of [].concat(f(i, lens) ?? [])) if (more) lines.push(esc(more));
    // `sited`: the names a resource site of this hex already shows on its own line, left out while that line shows.
    const skip = showResources && lens?.sited && w.resources?.byCell.get(i)?.length ? new Set(lens.sited) : null;
    const named = skip ? lens.labels?.[i]?.filter((k) => !skip.has(k)) : lens?.labels?.[i];
    if (named?.length) {
      const shown = named.slice(0, LABELS_SHOWN).map((k) => esc(lens.names[k])).join(" · ");
      lines.push(`<span class="muted">${shown}${named.length > LABELS_SHOWN ? ` ${t("core.tip.more", { n: named.length - LABELS_SHOWN })}` : ""}</span>`);
    }
  } else if (o === FOREIGN) {
    lines.push(`<span class="muted">${t("core.tip.foreign")}</span>`);
  }
  const res = showResources && w.resources?.byCell.get(i);
  if (res) {
    for (const it of res.slice(0, 4)) {
      const t = w.resources.typeById.get(it.type);
      const num = it.value == null ? "" : Math.abs(it.value) < 1e6 ? int(it.value) : compact(it.value);
      const val = num ? ` · ${num}${t.unit ? " " + esc(t.unit) : ""}` : "";
      const kind = it.name && it.name !== t.name ? ` <span class="muted">· ${esc(t.name)}${val}</span>` : `<span class="muted">${val}</span>`;
      lines.push(`<span style="color:${esc(t.color || "#efe4c6")}">${glyph(t, 13)}</span> ${esc(it.name || t.name)}${kind}`);
    }
    if (res.length > 4) lines.push(`<span class="muted">${t("core.tip.more", { n: res.length - 4 })}</span>`);
  }
  const hint = tapped ? null : hintLine(i);
  if (tapped) lines.push(`<span class="muted">${t("core.tip.tapAgain")}</span>`);
  else if (hint != null) hint && lines.push(hint);
  else if (city) lines.push(`<span class="muted">${cityHint(lens)}</span>`);
  // A lens whose panel takes the click on a hex says what the click does instead (lens.click_hint, plain text).
  else if (o >= 0) lines.push(`<span class="muted">${lens?.click_hint ? esc(lens.click_hint) : t("core.tip.openState", { name: esc(raw.states[o].name) })}</span>`);
  show(mx, my, lines.join("<br>"));
}

/**
 * A tooltip with ready-made content: a string is HTML (escape any data yourself with format.js esc), {text} is
 * plain text. Used for registered static layers' tooltip(item).
 */
export function showHtmlTooltip(mx, my, content) {
  if (content == null || content === "") return hideTooltip();
  const html = typeof content === "string" ? content : esc(content.text ?? "");
  show(mx, my, html);
}

/** A static layer's click: on a touch or pen tap, the tooltip a mouse would get on hover, and the click is taken. */
export const tapShows = (tip, show = showHtmlTooltip) => (item, ev) => {
  if (ev.pointerType === "mouse") return false;
  show(ev.x, ev.y, tip(item));
  return true;
};

export function showCityTooltip(mx, my, city, lens = null) {
  const hint = city.cell != null ? hintLine(city.cell) : null;
  show(mx, my, `<b>${esc(city.full)}</b>${hint == null ? `<br><span class="muted">${cityHint(lens)}</span>` : hint && `<br>${hint}`}`);
}

function show(mx, my, html) {
  const t = el();
  t.innerHTML = html;
  t.hidden = false;
  const r = t.getBoundingClientRect();
  t.style.left = Math.max(4, Math.min(window.innerWidth - r.width - 8, mx + 16)) + "px";
  t.style.top = Math.max(4, Math.min(window.innerHeight - r.height - 8, my + 16)) + "px";
}

export function hideTooltip() {
  el().hidden = true;
}
