// The comparative legend, for a country whose page settings say `compare: true` (pipeline/countries Page.compare,
// written by pipeline/site.py). It lays over the lens legend (ui/lenses.js, through app.lensDock.setCompare):
//
//   the hovered hex: a light tick over the histogram and ramp at its value, and a line under them, "Este hexágono:
//     18.400 € · por encima del 62 % de los hexágonos" (the share strictly below, rounded down; "el valor más alto" or
//     "el valor más bajo" at either end, and the hexes below when under 1 %; the share with the same value when it is
//     10 % or more); a count lens says "Museos en este hexágono: 1"; on a categorical lens its swatch is outlined and
//     the line gives its category's share
//   Spain: a dashed gold tick "ES" at the lens's `national` and the line "España: 15.954 € (media por habitante de los
//     municipios con dato)", the words after it from `national_basis` (DECISIONS E204)
//   a reference: a dashed tick of its own colour at the lens's `reference.value`, labelled `reference.label` (the legal
//     limit of the supplier payment lens, A101)
//   by resident: a switch that counts the histogram, the ranks and the shares by the residents of each hex instead of
//     by hexes (data/habitantes.json, loaded the first time; E205); the choice is kept per viewer in localStorage once
//     the file is in
//   a selected province (from a click or a link): its hexes' bars as an outline over Spain's, scaled to its own
//     largest bar, when it has at least MIN_OUTLINE hexes
// Nothing here repaints the map: a hover moves one tick and rewrites one line (DECISIONS A63, A68).
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { esc, pct, plain } from "../../format.js";
import { exactLensValue, isCategorical } from "../../ui/lenses.js";
import * as M from "./model.js";

const DATA = "habitantes";
const HEXES = "hexes", PEOPLE = "people";
const MIN_OUTLINE = 10; // fewer hexes than this (Ceuta, Melilla: 1 each) make a few full bars, not a shape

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

const share = (s) => s.op + pct(s.x, 0);
const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);

export function install(app) {
  if (!country().compare || !app.lensDock?.setCompare) return;
  const dock = app.lensDock;
  const owner = app.w.raw.owner;
  let people = null; // habitantes.json's people, once loaded
  let mode = HEXES; // PEOPLE only once `people` is in
  let load = null; // null | "loading" | "failed"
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
    // A fixed value of the lens's own, such as a legal limit (DECISIONS A101).
    if (continuous(l) && Number.isFinite(l.reference?.value)) out.push({ id: "reference", v: l.reference.value, label: l.reference.label });
    return out;
  }

  // --- the caption -----------------------------------------------------------------------------------------------
  function rankText(p, by) {
    if (p.rank === "top") return t("compare.top");
    if (p.rank === "bottom") return t("compare.bottom");
    if (p.rank === "few") return t(`compare.aboveFew.${by}`, { n: p.n, num: plain(Math.round(p.n)) });
    return t(`compare.above.${by}`, { pct: share(p.below) });
  }

  function hereText(l) {
    if (hover < 0) return "";
    const v = l.values[hover];
    const categorical = isCategorical(l);
    const w = weights();
    const p = M.captionParts({
      lens: l, v, hovered: true, categorical,
      rank: categorical || v == null ? null : M.rankOf(M.sortedFor(l, owner, w), v),
      share: categorical && v != null ? M.weightedShare(l, owner, null, Math.round(v)) : null,
      sharePeople: categorical && v != null && people ? M.weightedShare(l, owner, people, Math.round(v)) : null,
    }).here;
    if (p.noData) return l.null_label ? t("compare.here", { value: l.null_label }) : t("compare.noData");
    if (categorical) {
      const name = l.categories[p.k]?.name ?? "";
      return t("compare.catShare", { name, pct: share(p.share) })
        + (p.sharePeople ? " " + t("compare.catPeople", { pct: share(p.sharePeople) }) : "");
    }
    const value = M.isCount(l)
      ? t("compare.hereCount", { what: capital(l.unit), value: exactLensValue({ ...l, unit: "" }, p.v) })
      : t("compare.here", { value: exactLensValue(l, p.v) });
    // The words follow the weights in use, not the button: until habitantes.json is in, hexes are what is counted.
    const by = w ? PEOPLE : HEXES;
    return `${value} · ${rankText(p, by)}` + (p.same ? " " + t(`compare.same.${by}`, { pct: share(p.same) }) : "");
  }

  function nationText(l) {
    const n = M.captionParts({ lens: l, hovered: false }).nation;
    if (!n) return "";
    // Spain's figure has its own unit where the lens's speaks of one hex (the wildlife lenses), a decimal under 10 %, and
    // its own decimals where a lens sets them (a rare surname's ‰ of Spain, ext/apellidos).
    const shown = { ...l, unit: l.national_unit ?? l.unit, ...(l.format === "pct" && n.v < 0.1 ? { decimals: 1 } : {}),
                    ...(l.national_decimals != null ? { decimals: l.national_decimals } : {}) };
    return t("compare.spain", { value: exactLensValue(shown, n.v) }) + (n.basisKey ? ` (${t(n.basisKey)})` : "");
  }

  function provinceText(l) {
    if (!province || !continuous(l)) return "";
    const { index, cells } = province;
    const name = app.data.states?.[index]?.name || app.w.raw.states[index]?.name || "";
    const hexes = t("core.hexes", { n: cells.length });
    return t(cells.length >= MIN_OUTLINE ? "compare.province" : "compare.provinceSmall", { name, hexes });
  }

  // One switch beside Spain's line: pressed, the histogram counts residents; not pressed, hexes. One button rather than
  // two keeps the caption to two lines on a phone. Busy while habitantes.json loads; off if it could not be loaded.
  const toggleTitle = () => t(load === "loading" ? "compare.byPeople.loading" : load === "failed" ? "compare.byPeople.failed"
    : "compare.byPeople.title");
  const toggleHtml = () => `<button type="button" class="lg-cmp-toggle" aria-pressed="false">${esc(t("compare.byPeople"))}</button>`;
  function paintToggle(b) {
    if (!b) return;
    b.setAttribute("aria-pressed", String(mode === PEOPLE));
    b.setAttribute("aria-busy", String(load === "loading"));
    b.title = toggleTitle();
    b.disabled = load === "failed";
  }

  // Called by the legend after each render with an empty .lg-cmp box.
  function slot(el, l) {
    const withHist = continuous(l);
    el.innerHTML = `<div class="lg-cmp-row"><span class="nat"></span>${withHist ? toggleHtml() : ""}</div>
      <div class="here"></div><div class="sub"></div>`;
    refs = { el, nat: el.querySelector(".nat"), here: el.querySelector(".here"), sub: el.querySelector(".sub"),
             row: el.querySelector(".lg-cmp-row"), toggle: el.querySelector(".lg-cmp-toggle") };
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
    refs.row.hidden = !nat && !refs.toggle;
    paintToggle(refs.toggle);
  }

  // --- by hex / by resident ----------------------------------------------------------------------------------------
  async function loadPeople() {
    load = "loading";
    fill();
    const doc = await app.loadData(DATA).catch(() => null);
    people = Array.isArray(doc?.people) ? doc.people : null;
    load = people ? null : "failed";
    return !!people;
  }

  async function setMode(m) {
    if (load || (m !== HEXES && m !== PEOPLE) || m === mode) return;
    if (m === PEOPLE && !people && !(await loadPeople())) return fill();
    mode = m;
    saveMode(m); // only now: a choice whose file never came is not remembered
    dock.setCompare({ weights: weights() });
    warm();
    fill();
  }

  // --- a selected province ---------------------------------------------------------------------------------------
  const subset = () => (province && province.cells.length >= MIN_OUTLINE ? { cells: province.cells } : null);
  function provinceOf(index) {
    const cells = [];
    for (let i = 0; i < owner.length; i++) if (owner[i] === index) cells.push(i);
    return { index, cells };
  }
  function selectProvince(index) {
    if (index === (province?.index ?? null)) return;
    province = index == null ? null : provinceOf(index);
    if (!lens()) return;
    dock.setCompare({ subset: subset() });
    fill();
  }

  // Sort the lens's values when it opens, so the first hover is as cheap as the others (A68).
  function warm(l = lens()) {
    if (!l?.values || l.compare === false) return;
    if (!isCategorical(l)) return void M.sortedFor(l, owner, weights());
    M.categoryShares(l, owner, null);
    if (people) M.categoryShares(l, owner, people);
  }

  dock.setCompare({ slot });
  warm();
  dock.setCompare({ marks: marks() }); // a lens the URL opened before the extensions came in
  // A province the URL selected before the extensions came in (#state=06) gets its outline as a click would.
  const s = app.state;
  if (!s.selectedCity && s.selectedState != null && s.selectedState >= 0) selectProvince(s.selectedState);
  if (loadMode() === PEOPLE) setMode(PEOPLE);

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
  app.on("select", (sel) => selectProvince(sel?.kind === "state" ? sel.index : null));
}
