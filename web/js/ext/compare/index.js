// The comparative legend, for a country whose page settings say `compare: true` (pipeline/countries Page.compare,
// written by pipeline/site.py). It lays over the lens legend (ui/lenses.js, through app.lensDock.setCompare):
//
//   the hovered hex: a light tick over the histogram and ramp at its value, and a line under them, "Este hexágono:
//     18.400 € · por encima del 62 % de los hexágonos" (the share strictly below; the share with the same value when
//     it is 10 % or more); on a categorical lens its swatch is outlined and the line gives its category's share
//   Spain: a dashed gold tick "ES" at the lens's `national` and the line "España: 15.954 € (media por habitante de los
//     municipios con dato)", the words after it from `national_basis` (DECISIONS E196)
//   by hex / by resident: two buttons that count the histogram, the ranks and the shares by hexes or by the residents of
//     each hex (data/habitantes.json, loaded the first time; E197); the choice is kept per viewer in localStorage
//   a selected province: its hexes' bars as a gold outline over Spain's, scaled to its own largest bar
// Nothing here repaints the map: a hover moves one tick and rewrites one line (DECISIONS A60, A61).
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { esc, pct } from "../../format.js";
import { exactLensValue, isCategorical } from "../../ui/lenses.js";
import * as M from "./model.js";

const DATA = "habitantes";
const HEXES = "hexes", PEOPLE = "people";

const storeKey = () => `${country().product}.legendWeight`;
function loadMode() {
  try {
    return globalThis.localStorage?.getItem(storeKey()) === PEOPLE ? PEOPLE : HEXES;
  } catch {
    return HEXES; // storage blocked: by hexes, and the choice is not remembered
  }
}
function saveMode(mode) {
  try {
    globalThis.localStorage?.setItem(storeKey(), mode);
  } catch { /* private mode: fine */ }
}

export function install(app) {
  if (!country().compare || !app.lensDock?.setCompare) return;
  const dock = app.lensDock;
  const owner = app.w.raw.owner;
  let mode = loadMode();
  let people = null; // habitantes.json's people, once loaded
  let hover = -1; // the land hex under the pointer, or -1
  let province = null; // the selected province: {index, cells}, or null
  let refs = null; // the caption's lines in the current legend

  const lens = () => app.state.lens;
  const weights = () => (mode === PEOPLE ? people : null);
  const continuous = (l) => l && !isCategorical(l) && l.domain;

  function marks() {
    const l = lens(), out = [];
    if (hover >= 0) out.push({ id: "here", cell: hover });
    if (continuous(l) && Number.isFinite(l.national)) out.push({ id: "nation", v: l.national, label: t("compare.spainShort") });
    return out;
  }

  // --- the caption -----------------------------------------------------------------------------------------------
  function hereText(l) {
    if (hover < 0) return "";
    const v = l.values[hover];
    const categorical = isCategorical(l);
    const parts = M.captionParts({
      lens: l, v, hovered: true, categorical,
      rank: categorical || v == null ? null : M.rankOf(M.sortedFor(l, owner, weights()), v),
      share: categorical && v != null ? M.weightedShare(l, owner, null, Math.round(v)) : null,
      sharePeople: categorical && v != null && people ? M.weightedShare(l, owner, people, Math.round(v)) : null,
    }).here;
    if (parts.noData) return l.null_label ? t("compare.here", { value: l.null_label }) : t("compare.noData");
    if (categorical) {
      const name = l.categories[parts.k]?.name ?? "";
      return t("compare.catShare", { name, pct: pct(parts.share, 0) })
        + (parts.sharePeople != null ? " " + t("compare.catPeople", { pct: pct(parts.sharePeople, 0) }) : "");
    }
    return `${t("compare.here", { value: exactLensValue(l, parts.v) })} · ${t(mode === PEOPLE ? "compare.above.people" : "compare.above.hexes", { pct: pct(parts.below, 0) })}`
      + (parts.same != null ? " " + t("compare.same", { pct: pct(parts.same, 0) }) : "");
  }

  function nationText(l) {
    const n = M.captionParts({ lens: l, hovered: false }).nation;
    if (!n) return "";
    return t("compare.spain", { value: exactLensValue(l, n.v) }) + (n.basisKey ? ` (${t(n.basisKey)})` : "");
  }

  function provinceText(l) {
    if (!province || !continuous(l)) return "";
    const { index, cells } = province;
    const name = app.data.states?.[index]?.name || app.w.raw.states[index]?.name || "";
    return t("compare.province", { region: country().levels.region.one, name, hexes: t("core.hexes", { n: cells.length }) });
  }

  // One switch beside Spain's line: pressed, the histogram counts residents; not pressed, hexes. One button rather than
  // two keeps the caption to two lines on a phone.
  const toggleHtml = () => `<button type="button" class="lg-cmp-toggle" aria-pressed="${mode === PEOPLE}"
      title="${esc(t("compare.byPeople.title"))}">${esc(t("compare.byPeople"))}</button>`;

  // Called by the legend after each render with an empty .lg-cmp box.
  function slot(el, l) {
    const withHist = continuous(l);
    el.innerHTML = `<div class="lg-cmp-row"><span class="nat"></span>${withHist ? toggleHtml() : ""}</div>
      <div class="here"></div><div class="sub"></div>`;
    refs = { el, nat: el.querySelector(".nat"), here: el.querySelector(".here"), sub: el.querySelector(".sub"),
             row: el.querySelector(".lg-cmp-row") };
    el.onclick = (e) => {
      if (e.target.closest(".lg-cmp-toggle")) setMode(mode === PEOPLE ? HEXES : PEOPLE);
    };
    fill(l);
  }

  // The hovered hex's line alone: all a hover changes.
  function fillHere(l = lens()) {
    if (!refs || !l || !refs.el.isConnected) return;
    const here = hereText(l);
    refs.here.textContent = here;
    refs.here.hidden = !here;
  }

  function fill(l = lens()) {
    if (!refs || !l || !refs.el.isConnected) return;
    const nat = nationText(l), sub = provinceText(l);
    fillHere(l);
    refs.nat.textContent = nat;
    refs.sub.textContent = sub;
    refs.sub.hidden = !sub;
    refs.row.hidden = !nat && !refs.row.querySelector(".lg-cmp-toggle");
    refs.el.querySelector(".lg-cmp-toggle")?.setAttribute("aria-pressed", String(mode === PEOPLE));
  }

  // --- by hex / by resident ----------------------------------------------------------------------------------------
  async function setMode(m) {
    if (m !== HEXES && m !== PEOPLE) return;
    mode = m;
    saveMode(m);
    if (m === PEOPLE && !people) {
      fill();
      const doc = await app.loadData(DATA).catch(() => null);
      people = Array.isArray(doc?.people) ? doc.people : null;
      if (!people) mode = HEXES; // no file: back to hexes, as if nothing had been pressed
    }
    dock.setCompare({ weights: weights() });
    warm();
    fill();
  }

  // --- a selected province ---------------------------------------------------------------------------------------
  const subset = () => (province ? { cells: province.cells, label: provinceText(lens()) } : null);
  function provinceOf(index) {
    const cells = [];
    for (let i = 0; i < owner.length; i++) if (owner[i] === index) cells.push(i);
    return { index, cells };
  }

  // Sort the lens's values when it opens, so the first hover is as cheap as the others (A61).
  function warm(l = lens()) {
    if (l && !isCategorical(l) && l.values) M.sortedFor(l, owner, weights());
  }

  dock.setCompare({ slot });
  warm();
  dock.setCompare({ marks: marks() }); // a lens the URL opened before the extensions came in
  if (mode === PEOPLE) setMode(PEOPLE);

  app.on("lens", () => {
    // The legend has just been drawn for the new lens, which dropped the old marks and outline.
    dock.setCompare({ marks: marks(), subset: subset() });
    fill();
    warm();
  });
  app.on("hover", (h) => {
    const cell = h?.cell >= 0 && owner[h.cell] >= 0 ? h.cell : -1;
    if (cell === hover) return;
    hover = cell;
    if (!lens()) return;
    dock.setCompare({ marks: marks() });
    fillHere();
  });
  app.on("select", (s) => {
    const next = s?.kind === "state" ? s.index : null;
    if (next === (province?.index ?? null)) return;
    province = next == null ? null : provinceOf(next);
    if (!lens()) return;
    dock.setCompare({ subset: subset() });
    fill();
  });
}
