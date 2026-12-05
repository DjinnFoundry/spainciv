// Share popover: copy a link to the current view, or download a 1600×900 PNG of it with a caption strip.
import { drawIcon, hasIcon } from "../icons.js";
import { icon } from "../ui/icon.js";
import { sourceText } from "../ui/lenses.js";
import { country } from "./country.js";
import { t } from "../i18n.js";

// The address printed on shared images: the country's site_url (see app/country.js); when
// empty, the page's own host and path are used, except on a local dev server, where the product name is printed.
export function siteLabel() {
  const SITE_URL = country().site_url, SITE_FALLBACK = country().product;
  if (SITE_URL) return SITE_URL;
  try {
    const { hostname, host, pathname } = location;
    const local = !hostname || /^(localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)$/.test(hostname) || /\.(localhost|test|local)$/.test(hostname);
    if (local || !/^https?:$/.test(location.protocol)) return SITE_FALLBACK;
    const path = pathname.replace(/\/index\.html?$/, "/").replace(/\/$/, "");
    return (host.replace(/^www\./, "") + path).slice(0, 60);
  } catch {
    return SITE_FALLBACK;
  }
}

export const IMG_W = 1600;
export const IMG_H = 900;
export const CAPTION_H = 118;
const CREDIT_W = 480; // the narrowest the data credit's rows over the map wrap to (composeImage)
export const SERIF = '"Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif';
export const SANS = '-apple-system, "Segoe UI", system-ui, sans-serif';

export async function copyText(text) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch { /* fall through to the legacy path */ }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  } catch {
    return false;
  }
}

/** Save a canvas as a PNG file through a temporary link; false when the browser cannot make the image. */
export async function downloadCanvas(canvas, fileName) {
  const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
  return !!blob && downloadBlob(blob, fileName);
}

/** Save a blob as a file through a temporary link. */
export function downloadBlob(blob, fileName) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  return true;
}

function spaced(ctx, px) {
  if ("letterSpacing" in ctx) ctx.letterSpacing = px + "px";
}

/**
 * Compose the share image.
 * info: {renderMap(canvas, w, h) → bool, lens (lens object or null), formatValue(lens, t) → string,
 *        note (a line in the map's bottom-left corner, or null),
 *        selection: {kind, name, sub} | null, sourceParts: [{name, vintage}] | null,
 *        emblem: the country's emblem as a loaded image, or null for usaciv's ring and star}
 * `sourceParts` (a country whose page settings have `share_source`: lensSourceParts of the lens, [] for the terrain)
 * prints the lens's source under its legend and moves the data credit to a strip over the map; null keeps the
 * original caption (the United States).
 */
export function composeImage(info, { height = IMG_H } = {}) {
  const imgH = Math.max(CAPTION_H + 100, Math.round(height)); // a shorter frame serves 1.91:1 social cards
  const cv = document.createElement("canvas");
  cv.width = IMG_W;
  cv.height = imgH;
  const ctx = cv.getContext("2d");
  const mapH = imgH - CAPTION_H;
  const sourced = Array.isArray(info.sourceParts);

  // --- map ---
  ctx.fillStyle = "#0d2a47";
  ctx.fillRect(0, 0, IMG_W, mapH);
  const map = document.createElement("canvas");
  map.width = IMG_W;
  map.height = mapH;
  let ok = false;
  try {
    ok = info.renderMap(map, IMG_W, mapH);
  } catch (err) {
    console.warn("share: map render failed", err);
  }
  if (ok) ctx.drawImage(map, 0, 0);

  // Licence notices the map must carry (e.g. the attribution of CC BY boundaries), bottom-right of the map; a sourced
  // image puts the data credit on the rows above them, wrapped after its commas to the notices' width (at least
  // CREDIT_W), so the block stays in the corner and clear of the city banners further left.
  ctx.font = `13px ${SANS}`;
  const notice = (country().notices || []).join(" · ");
  let noticeW = 0;
  const creditRows = sourced ? wrapList(ctx, country().data_credit, Math.max(CREDIT_W, ctx.measureText(notice).width)) : [];
  const strip = [notice, ...creditRows.reverse()].filter(Boolean);
  strip.forEach((line, k) => {
    const w = ctx.measureText(line).width + 16;
    noticeW = Math.max(noticeW, w);
    const y = mapH - 22 * (k + 1);
    ctx.fillStyle = "rgba(13,20,30,.72)";
    ctx.fillRect(IMG_W - w, y, w, 22);
    ctx.fillStyle = "#d8cba8";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    ctx.fillText(line, IMG_W - 8, y + 11);
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
  });
  // What the lens's marks on the map mean (info.note, from the lens's shareNote()), bottom-left of the map.
  if (info.note) {
    ctx.font = `13px ${SANS}`;
    const text = fit(ctx, info.note, IMG_W - noticeW - 40);
    const w = ctx.measureText(text).width + 16;
    ctx.fillStyle = "rgba(13,20,30,.72)";
    ctx.fillRect(0, mapH - 22, w, 22);
    ctx.fillStyle = "#d8cba8";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 8, mapH - 11);
    ctx.textBaseline = "alphabetic";
  }

  // --- caption strip ---
  const y0 = mapH;
  const g = ctx.createLinearGradient(0, y0, 0, imgH);
  g.addColorStop(0, "#24364a");
  g.addColorStop(1, "#111a25");
  ctx.fillStyle = g;
  ctx.fillRect(0, y0, IMG_W, CAPTION_H);
  ctx.fillStyle = "#c9a45c";
  ctx.fillRect(0, y0, IMG_W, 3);
  ctx.fillStyle = "rgba(0,0,0,.6)";
  ctx.fillRect(0, y0 + 3, IMG_W, 1);
  ctx.fillStyle = "rgba(236,208,142,.25)";
  ctx.fillRect(0, y0 + 7, IMG_W, 1);
  const cy = y0 + CAPTION_H / 2 + 3;

  // Emblem + title
  const ex = 64;
  if (info.emblem) ctx.drawImage(info.emblem, ex - 32, cy - 32, 64, 64);
  else {
    ctx.beginPath();
    ctx.arc(ex, cy, 30, 0, Math.PI * 2);
    ctx.fillStyle = "#120d06";
    ctx.fill();
    ctx.beginPath();
    ctx.arc(ex, cy, 28, 0, Math.PI * 2);
    ctx.fillStyle = "#c9a45c";
    ctx.fill();
    ctx.beginPath();
    ctx.arc(ex, cy, 24.5, 0, Math.PI * 2);
    ctx.fillStyle = "#2a4d8f";
    ctx.fill();
    star(ctx, ex, cy + 1, 14, 6, "#f8f0d8");
  }

  ctx.textBaseline = "alphabetic";
  ctx.fillStyle = "#ecd08e";
  ctx.font = `bold 36px ${SERIF}`;
  spaced(ctx, 5);
  ctx.fillText(country().name.toUpperCase(), 112, cy + 2);
  spaced(ctx, 0);
  ctx.fillStyle = "#b9ab88";
  ctx.font = `italic 17px ${SERIF}`;
  ctx.fillText(t("share.tagline"), 114, cy + 28);

  // The data credit, right-aligned under the selection (unless it went to the map strip): a long one takes a smaller
  // font and shortens the legend ramp.
  const rx = IMG_W - 44;
  const mx = 640;
  const credit = sourced ? "" : country().data_credit;
  let creditFont = `14px ${SANS}`;
  ctx.font = creditFont;
  let creditW = ctx.measureText(credit).width;
  if (creditW > rx - (mx + 50 + 330) - 24) {
    creditFont = `12px ${SANS}`;
    ctx.font = creditFont;
    creditW = ctx.measureText(credit).width;
  }

  // Lens + legend ramp; a sourced image lifts them to leave room for its source line.
  const lens = info.lens;
  const ly = sourced ? cy - 6 : cy;
  const iconOk = (id) => id && hasIcon(id);
  const lensIcon = lens ? (iconOk(lens.icon) ? lens.icon : null) : "terrain";
  if (lensIcon) drawIcon(ctx, lensIcon, mx + 20, ly - 16, 40, { shadow: true });
  ctx.fillStyle = "#ecd08e";
  ctx.font = `24px ${SERIF}`;
  spaced(ctx, 1.5);
  ctx.fillText(lens ? t("share.lens", { name: lens.name.toUpperCase() }) : t("share.terrain").toUpperCase(), mx + 50, ly - 8);
  spaced(ctx, 0);
  if (lens?.ramp?.length) {
    const rx = mx + 50, ry = ly + 4, rh = 12;
    const rw = Math.max(200, Math.min(330, IMG_W - 44 - creditW - 24 - rx));
    const rg = ctx.createLinearGradient(rx, 0, rx + rw, 0);
    lens.ramp.forEach((c, i) => rg.addColorStop(i / (lens.ramp.length - 1), c));
    ctx.fillStyle = "rgba(0,0,0,.6)";
    ctx.fillRect(rx - 1, ry - 1, rw + 2, rh + 2);
    ctx.fillStyle = rg;
    ctx.fillRect(rx, ry, rw, rh);
    ctx.font = `14px ${SANS}`;
    ctx.fillStyle = "#d8cba8";
    ctx.textAlign = "left";
    // A `bounded` lens's ends are its values' own range, as on the legend: no ≤ / ≥.
    const [lo, hi] = lens.bounded ? ["", ""] : ["≤ ", "≥ "];
    ctx.fillText(lo + info.formatValue(lens, 0), rx, ry + rh + 18);
    ctx.textAlign = "right";
    ctx.fillText(hi + info.formatValue(lens, 1), rx + rw, ry + rh + 18);
    ctx.textAlign = "left";
  } else {
    ctx.font = `15px ${SANS}`;
    ctx.fillStyle = "#b9ab88";
    ctx.fillText(t("share.terrainLine"), mx + 50, ly + 16);
  }
  if (sourced && info.sourceParts.length) {
    ctx.fillStyle = "#b9ab88";
    const line = fitSource(ctx, info.sourceParts, rx - (mx + 50), {
      label: (source) => t("share.source", { source }), more: (n) => t("share.sourceMore", { n }), fonts: [`13px ${SANS}`, `12px ${SANS}`] });
    ctx.fillText(line, mx + 50, cy + 46);
  }

  // Selection, credits, site
  ctx.textAlign = "right";
  const sel = info.selection;
  if (sel?.name) {
    ctx.font = `13px ${SANS}`;
    ctx.fillStyle = "#b9ab88";
    spaced(ctx, 2);
    ctx.fillText((sel.kind === "state" ? country().levels.region.one : t("share.city")).toUpperCase(), rx, cy - 30);
    spaced(ctx, 0);
    ctx.font = `bold 24px ${SERIF}`;
    ctx.fillStyle = "#f3e6c4";
    ctx.fillText(fit(ctx, sel.name, 460), rx, cy - 6);
  }
  if (!sourced) {
    ctx.font = creditFont;
    ctx.fillStyle = "#b9ab88";
    ctx.fillText(credit, rx, cy + 20);
  }
  ctx.font = `bold 17px ${SERIF}`;
  ctx.fillStyle = "#c9a45c";
  spaced(ctx, 1);
  ctx.fillText(siteLabel(), rx, sourced ? cy + 20 : cy + 42);
  spaced(ctx, 0);
  ctx.textAlign = "left";

  // Thin gold frame around the whole picture
  ctx.strokeStyle = "rgba(201,164,92,.85)";
  ctx.lineWidth = 2;
  ctx.strokeRect(1, 1, IMG_W - 2, imgH - 2);
  return cv;
}

/** `text` shortened with an ellipsis to fit `maxW` px in the context's current font. */
export function fit(ctx, text, maxW) {
  if (ctx.measureText(text).width <= maxW) return text;
  let t = text;
  while (t.length > 3 && ctx.measureText(t + "…").width > maxW) t = t.slice(0, -1);
  return t + "…";
}

/** `text` (a list such as "Datos: INE, IGN, …") in rows no wider than `maxW` px, broken after its commas, as few rows
 *  as fit and those rows as even as they can be (no last row of a single word). */
export function wrapList(ctx, text, maxW) {
  const pieces = String(text ?? "").split(/(?<=,) /).filter(Boolean);
  const greedy = (w) => {
    const rows = [];
    for (const piece of pieces) {
      const last = rows.length ? `${rows[rows.length - 1]} ${piece}` : null;
      if (last && ctx.measureText(last).width <= w) rows[rows.length - 1] = last;
      else rows.push(piece);
    }
    return rows;
  };
  let rows = greedy(maxW);
  for (let w = maxW - 8; w > 0; w -= 8) {
    const next = greedy(w);
    if (next.length > rows.length) break;
    rows = next;
  }
  return rows;
}

const NAME_MIN = 12; // fitSource never cuts a name below this many characters

/** The acronym a source's name gives in parentheses, "Instituto Nacional de Estadística (INE)" → "INE", else null. */
export function acronym(name) {
  for (const [, inner] of String(name ?? "").matchAll(/\(([^()]+)\)/g)) {
    if (/^[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑ.\-]{1,9}$/.test(inner) && (inner.match(/[A-ZÁÉÍÓÚÑ]/g) || []).length >= 2) return inner;
  }
  return null;
}

/** sourceText of `parts` wrapped by `wrap`, the longest name giving way first until it fits `maxW` px in the context's
 *  font: a name first becomes its acronym (acronym()), else it is cut ("…") down to NAME_MIN characters; null when it
 *  does not fit with every name at its shortest. Vintages are never touched. */
function shortNames(ctx, parts, maxW, wrap) {
  const full = parts.map((p) => String(p.name ?? ""));
  const abbr = full.map((n) => { const a = acronym(n); return a && a.length < n.length ? a : null; });
  const names = full.slice();
  const shorter = (k) => {
    if (abbr[k]) return names[k] === full[k] ? abbr[k] : null; // an acronym is as short as a name gets
    const keep = names[k].endsWith("…") ? names[k].length - 2 : full[k].length - 1;
    return keep >= NAME_MIN ? full[k].slice(0, keep).trimEnd() + "…" : null;
  };
  for (;;) {
    const text = wrap(sourceText(parts.map((p, k) => ({ ...p, name: names[k] }))));
    if (ctx.measureText(text).width <= maxW) return text;
    let k = -1;
    names.forEach((n, j) => { if (shorter(j) != null && (k < 0 || n.length > names[k].length)) k = j; });
    if (k < 0) return null;
    names[k] = shorter(k);
  }
}

/** The leading clauses of a vintage made of several ("Horario del 9 de diciembre de 2026; ficheros del …"), longest
 *  first, each a whole clause or more; [] for a vintage of one clause. */
const leadClauses = (vintage) => {
  const clauses = String(vintage ?? "").split("; ");
  return clauses.slice(1).map((_, k) => clauses.slice(0, clauses.length - 1 - k).join("; "));
};

/**
 * The share image's source line of a lens (lensSourceParts) in `maxW` px, wrapped by `label` (e.g. "Fuente: {source}").
 * Every vintage is printed whole: names are shortened first, the longest first; then a smaller font of `fonts` is
 * tried; then the last sources give way to `more(n)` ("2 más"), the full list being in the legend. When even the first
 * source does not fit so, a vintage of several clauses keeps its leading ones, whole (E331). Only a single source whose
 * first clause alone is too wide is cut with fit(). The context's font is left at the one used.
 */
export function fitSource(ctx, parts, maxW, { label = (s) => s, more = (n) => `+${n}`, fonts = [ctx.font] } = {}) {
  const attempt = (list) => {
    for (let k = list.length; k >= 1; k--) {
      const wrap = (s) => label(k < list.length ? `${s} + ${more(list.length - k)}` : s);
      for (const font of fonts) {
        ctx.font = font;
        const text = shortNames(ctx, list.slice(0, k), maxW, wrap);
        if (text) return text;
      }
    }
    return null;
  };
  const whole = attempt(parts);
  if (whole) return whole;
  for (const lead of leadClauses(parts[0]?.vintage)) {
    const text = attempt([{ ...parts[0], vintage: lead }, ...parts.slice(1)]);
    if (text) return text;
  }
  return fit(ctx, label(sourceText(parts)), maxW);
}

function star(ctx, x, y, R, r, color) {
  ctx.beginPath();
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + (i * Math.PI) / 5;
    const rr = i % 2 ? r : R;
    ctx[i ? "lineTo" : "moveTo"](x + Math.cos(a) * rr, y + Math.sin(a) * rr);
  }
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
}

/** The link the share button copies: while a lens with a share page is on (one of `paged`, on a site whose page
 *  settings have `lens_page`: pipeline/site.py lens_pages, DECISIONS A462), that page with the view's hash, so a link
 *  preview names the lens; else the address as it is. */
export function shareLink(lensId, paged, loc = location) {
  const c = country();
  return c.lens_page && paged.has(lensId) ? `https://${c.site_url}/${c.lens_page}/${lensId}${loc.hash}` : loc.href;
}

/**
 * opts: {button, getInfo() → composeImage info, fileName() → string, onToast(msg), link() → the link to copy (else
 *        the address)}
 */
export function initShare(opts) {
  const btn = opts.button;
  const pop = document.getElementById("share-pop");
  if (!btn || !pop) return { close() {}, get isOpen() { return false; } };
  let restore = null;
  // The country's emblem (page settings `emblem`, pipeline/emblem.py), loaded with the button; until it has, and
  // without one, the image keeps usaciv's star.
  let emblem = null;
  if (country().emblem) {
    const img = new Image();
    img.onload = () => (emblem = img);
    img.src = country().emblem;
  }

  pop.innerHTML = `
    <div class="sp-title">${t("share.title")}</div>
    <button class="sp-item" data-act="copy">${icon("share", "🔗", { size: 16 })}<span>${t("share.copy")}</span></button>
    <button class="sp-item" data-act="image">${icon("terrain", "🖼️", { size: 16 })}<span>${t("share.image")} <span class="muted">1600×900 PNG</span></span></button>
    <div class="sp-status" role="status" aria-live="polite"></div>
    <input class="sp-url" type="text" readonly hidden aria-label="${t("share.urlLabel")}">`;
  const status = pop.querySelector(".sp-status");
  const urlBox = pop.querySelector(".sp-url");

  function position() {
    const r = btn.getBoundingClientRect();
    const w = pop.offsetWidth || 250;
    pop.style.top = r.bottom + 8 + "px";
    pop.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.right - w)) + "px";
  }
  function open() {
    restore = document.activeElement;
    status.textContent = "";
    urlBox.hidden = true;
    pop.hidden = false;
    btn.setAttribute("aria-expanded", "true");
    position();
    pop.querySelector(".sp-item")?.focus();
  }
  function close(restoreFocus = true) {
    if (pop.hidden) return;
    pop.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    if (restoreFocus && restore && document.contains(restore)) restore.focus();
  }
  btn.addEventListener("click", () => (pop.hidden ? open() : close()));
  document.addEventListener("pointerdown", (e) => {
    if (!pop.hidden && !pop.contains(e.target) && !btn.contains(e.target)) close(false);
  });
  window.addEventListener("resize", () => !pop.hidden && position());

  pop.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-act]");
    if (!b) return;
    if (b.dataset.act === "copy") {
      opts.beforeCopy?.();
      const link = opts.link ? opts.link() : location.href;
      if (await copyText(link)) {
        status.textContent = t("share.copied");
        opts.onToast?.(t("share.copiedToast"));
      } else {
        status.textContent = t("share.copyThis");
        urlBox.hidden = false;
        urlBox.value = link;
        urlBox.focus();
        urlBox.select();
      }
    } else if (b.dataset.act === "image") {
      status.textContent = t("share.drawing");
      await new Promise((r) => setTimeout(r, 30)); // let the status paint
      try {
        const name = opts.fileName();
        if (!(await downloadCanvas(composeImage({ ...opts.getInfo(), emblem }), name))) throw new Error("toBlob failed");
        status.textContent = t("share.saved", { name });
      } catch (err) {
        console.warn(err);
        status.textContent = t("share.failed");
      }
    }
  });

  return {
    open,
    close,
    get isOpen() { return !pop.hidden; },
  };
}
