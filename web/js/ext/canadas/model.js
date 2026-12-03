// The rules of the drove roads that need no canvas (ext/canadas/index.js draws; tests/test_canadas_js.py runs this in
// node): what canadas.json gives the lens «Vías pecuarias», the hex's lines, the tooltip of an itinerary's link and
// the note under the map switch. canadas.json is described in docs/DATA_CONTRACTS.md.
import { t, lang as uiLang } from "../../i18n.js";
import { esc, fixed } from "../../format.js";
import { num, word } from "../../approx.js";
import { linkIndex } from "../layers/links.js";

export const LENS_ID = "vias_pecuarias";
export const EMOJI = "🐑";
// Pale straw to dark earth: no colour of the livestock lenses or of the roads.
const RAMP = ["#f4ecd4", "#e3cd94", "#c9a05a", "#9a6a30", "#5b3a18"];
export const GREAT = 0, GROUP = 1; // the piece classes: cañadas reales 1-11, groups of roads 12-15
export const TYPES = ["ca", "cor", "ve", "otras"]; // lens.by_type's order: cañada, cordel, vereda, colada and other roads

const lang = () => String(uiLang()).slice(0, 2);
const km1 = (x) => fixed(x, 1);

/** {id: itinerary} of canadas.json. */
export const itineraries = (doc) => new Map((doc.itineraries || []).map((it) => [it.id, it]));

/** The links of canadas.json as buildPieces wants them: [[a, b, GREAT | GROUP]]. */
export function pieces(doc) {
  const its = itineraries(doc);
  return (doc.links || []).map(([a, b, it]) => [a, b, its.get(it)?.great ? GREAT : GROUP]);
}

/** Whether the lens comes before the bands: at country zoom (Rpx under `minRpx`, where full bands cover a third of
 *  the hexes on a desktop and half on a phone) while the lens is on. Then the bands are drawn thin and a pointer gets
 *  the hex's own figure; zoomed in, or under another lens, the bands are full and a pointer picks them. */
export const lensFirst = (lensOn, Rpx, minRpx) => lensOn && Rpx < minRpx;

/** The i18n key of the hint under the switch: with the lens on, the bands answer only zoomed in (lensFirst). */
export const hoverKey = (lensOn) => (lensOn ? "canadas.key.hoverLens" : "canadas.key.hover");

/** {cell: [items]} of the links for hit tests, item = {a, b, it, name}. */
export const byCell = (doc) => linkIndex((doc.links || []).map(([a, b, it, name]) => ({ a, b, it, name })));

/** The hex's lines under the lens value: the km by type (those above zero) and the longest road's local name; none
 *  without a value; for a 0, that the layer has no piece there (which does not prove there is no road). */
export function hexTip(doc, i) {
  const lens = doc.lens, parts = lens.by_type?.[i];
  if (lens.values[i] == null || !parts) return [];
  if (lens.values[i] === 0) return [t("canadas.tip.none")];
  const out = [];
  const shown = TYPES.map((k, n) => [k, parts[n]]).filter(([, v]) => v > 0);
  if (shown.length) out.push(shown.map(([k, v]) => t(`canadas.type.${k}`, { km: km1(v / 10) })).join(" · "));
  const name = lens.name_idx?.[i];
  if (name != null) out.push(t("canadas.tip.longest", { name: doc.names[name] }));
  return out;
}

/** The lens before canadas.json arrives (values empty, no domain: DECISIONS A99); `group` is the picker's. */
export const lensBase = (n, group = "land") => ({
  id: LENS_ID, group, name: t("canadas.lens"), emoji: EMOJI, format: "float", decimals: 1, scale: "linear",
  domain: null, higher_is: "neutral", unit: "km", source: "miteco_vias_pecuarias", touch_details: true,
  heading: t("canadas.heading"), description: t("canadas.loading"), null_label: t("canadas.loading"), ramp: RAMP,
  values: new Array(n).fill(null),
});

/** What canadas.json gives the lens: values, domain, Spain's figure, texts and the hex's lines. */
export function layer(doc) {
  const l = doc.lens;
  return { values: l.values, domain: l.domain, national: l.national, national_basis: l.national_basis,
           description: l.description, note: l.note, null_label: t("canadas.noData"), tip: (i) => hexTip(doc, i) };
}

/** The decree's and the layer's km of an itinerary, each with the word that keeps it true (approx.js), rounded to the
 *  same step, two significant digits of the larger (A129), and in digits, so the two sentences compare: «casi 1100» and
 *  «más de 1000». */
export function kmPair(a, b, lang) {
  const step = 10 ** Math.max(0, Math.floor(Math.log10(Math.max(a, b, 1))) - 1);
  return [a, b].map((x) => {
    const v = Math.round(x / step) * step;
    return word(v, x, lang) + num(v, null, lang);
  });
}

/** The tooltip of an itinerary's link (HTML; data escaped): its name, the section's local name and the decree's length
 *  against the layer's, one rounded figure per sentence (DECISIONS A129). */
export function linkTip(doc, hit) {
  const it = itineraries(doc).get(hit.it);
  if (!it) return "";
  const out = [`<b>${esc(it.name)}</b>`];
  const local = doc.names?.[hit.name];
  if (local && local !== it.name) out.push(t("canadas.tip.local", { name: esc(local) }));
  const [rd, drawn] = kmPair(it.rd_km, it.layer_km, lang());
  out.push(t("canadas.tip.rd", { km: rd }));
  out.push(t("canadas.tip.layer", { km: drawn }));
  out.push(`<span class="muted">${esc(doc.attribution)} · ${t("canadas.tip.rdDate")}</span>`);
  return out.join("<br>");
}

/** The note under the switch (HTML; data escaped): how the layer is made and, folded, every itinerary's exact
 *  figures with the decree and the layer cited. */
export function howHtml(doc) {
  const rules = ["layer", "gaps", "bands"].map((k) => doc.rules?.[k]).filter(Boolean).map((x) => `<p>${esc(x)}</p>`);
  const rows = (doc.itineraries || []).map((it) => `<tr><td>${it.id}</td><td>${esc(it.name)}</td>`
    + `<td class="n">${km1(it.rd_km)}</td><td class="n">${km1(it.layer_km)}</td></tr>`).join("");
  const table = `<table class="cn-table"><thead><tr><th>#</th><th>${t("canadas.how.itinerary")}</th>`
    + `<th class="n">${t("canadas.how.rd")}</th><th class="n">${t("canadas.how.layer")}</th></tr></thead><tbody>${rows}</tbody></table>`;
  const cite = `<p class="muted"><a href="${esc(doc.rd?.url)}" target="_blank" rel="noopener">${esc(doc.rd?.title)}</a>. `
    + `${esc(doc.attribution)}.</p>`;
  return `${rules.join("")}<details><summary>${t("canadas.how.figures")}</summary>${table}${cite}</details>`;
}
