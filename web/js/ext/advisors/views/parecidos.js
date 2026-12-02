// The Explorer's «Parecido no es causa» section: pairs of lenses whose province figures rise and fall together, and
// what is left of each likeness among provinces of similar density (data/parecidos.json,
// pipeline/build/spain_parecidos.py). A map without the file (the US) gets nothing: no section, no DOM change.
import { esc, fin, colorScale, RAMPS } from "../core/util.js";
import { fixed, fmtShort, int, pct } from "../core/fmt.js";
import { rampLegend } from "../core/charts.js";
import { createScatter } from "../core/scatter.js";
import { section, segmented, lensButton, sourcesHtml } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { ordered, crossesZero, sample, points } from "../core/pairs.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";

export const FILE = "parecidos";
const PAGE = 12; // rows shown at first, and added by «Ver 12 más»
const LABELLED = 6; // the most populous provinces named on the scatter

/** A correlation as the page writes it: 0,91 / −0,48. */
export const corr = (v) => `${v < 0 ? "−" : ""}${fixed(Math.abs(v), 2)}`;
/** A correlation with its sign always shown: +0,31 / −0,48. */
export const signedCorr = (v) => `${v < 0 ? "−" : "+"}${fixed(Math.abs(v), 2)}`;

/**
 * Mount the section in `host` (a node of the Explorer). Returns {onMapHover, onEscape} or null when the map has no
 * parecidos.json. opts.restore() puts the Explorer's own map highlight back when a pair closes.
 */
export async function mount(ctx, host, opts = {}) {
  const { app, data, link } = ctx;
  // Only a map that lists the file asks for it: the US site, which lists none, never requests it (no 404).
  if (!country().data?.includes(FILE)) return null;
  const doc = await app.loadData(FILE).catch(() => null);
  const states = data.levels?.states;
  if (!doc || !states) return null;
  const lensOf = (id) => app.lensById?.get(id) || null;
  const name = (id) => lensOf(id)?.name || id;
  const rowOf = (i) => states.rows.find((r) => r.ref === i) || null;
  const st = { order: "r", shown: PAGE, open: null, mode: "values", sel: null };

  const n = Math.max(...doc.pairs.rows.map((r) => r[doc.pairs.columns.indexOf("n")]));
  const body = section(host, { title: t("adv.par.title"), cls: "adv-par" });
  body.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.par.intro"))}</p>
    <p class="adv-note">${esc(t("adv.par.many", { tested: int(doc.tested), n: int(n), rcrit: corr(doc.r_crit) }))}</p>`);
  const ctl = document.createElement("div");
  ctl.className = "adv-row";
  body.appendChild(ctl);
  segmented(ctl, {
    label: t("adv.par.order"), value: st.order,
    options: [{ value: "r", label: t("adv.par.order.r") }, { value: "drop", label: t("adv.par.order.drop") }],
    onChange: (v) => { st.order = v; st.shown = PAGE; renderList(); },
  });
  const list = document.createElement("ol");
  list.className = "adv-par-list";
  body.appendChild(list);
  const more = document.createElement("button");
  more.type = "button";
  more.className = "adv-mini adv-par-more";
  more.textContent = t("adv.par.more", { n: PAGE });
  body.appendChild(more);
  const detail = document.createElement("div");
  detail.className = "adv-par-detail";
  detail.hidden = true;
  body.appendChild(detail);
  body.insertAdjacentHTML("beforeend", methodHtml(doc, name, states));

  // --- the list -------------------------------------------------------------------------------------------------
  const pairKey = (p) => `${p.a}|${p.b}`;
  function rowHtml(p) {
    const on = st.open && pairKey(st.open) === pairKey(p);
    const zero = crossesZero(p.plo, p.phi);
    return `<li><button type="button" class="adv-par-row" data-pair="${esc(pairKey(p))}" aria-expanded="${on}">
      <span class="adv-par-names">${esc(t("adv.par.pair", { a: name(p.a), b: name(p.b) }))}</span>
      <span class="adv-par-r">${esc(t("adv.par.r", { r: corr(p.r), lo: corr(p.lo), hi: corr(p.hi) }))}</span>
      <span class="adv-par-pr">${esc(t("adv.par.partial", { r: corr(p.pr), lo: corr(p.plo), hi: corr(p.phi) }))}</span>
      <span class="adv-par-n">${esc(t("adv.par.n", { n: int(p.n) }))}</span>
      ${zero ? `<span class="adv-par-zero">${esc(t("adv.par.zero"))}</span>` : ""}</button></li>`;
  }
  let rows = [];
  function renderList() {
    rows = ordered(doc, st.order);
    list.innerHTML = rows.slice(0, st.shown).map(rowHtml).join("");
    more.hidden = st.shown >= rows.length;
  }
  more.addEventListener("click", () => { st.shown += PAGE; renderList(); });
  list.addEventListener("click", (e) => {
    const k = e.target.closest("[data-pair]")?.dataset.pair;
    if (!k) return;
    const p = rows.find((x) => pairKey(x) === k);
    if (st.open && pairKey(st.open) === k) close();
    else open(p);
  });

  // --- a pair's scatter -----------------------------------------------------------------------------------------
  detail.innerHTML = `<div class="adv-row adv-par-mode"></div><p class="adv-note adv-par-caption" hidden></p>
    <div class="adv-par-scatter"></div><div class="adv-par-legend"></div><p class="adv-note adv-par-control"></p>
    <div class="adv-row adv-par-lenses"></div><div class="adv-par-sources"></div>`;
  const $ = (sel) => detail.querySelector(sel);
  const mode = segmented($(".adv-par-mode"), {
    label: t("adv.par.mode"), value: st.mode,
    options: [{ value: "values", label: t("adv.par.mode.values") }, { value: "resid", label: t("adv.par.mode.resid") }],
    onChange: (v) => { st.mode = v; draw(); },
  });
  const sampleRows = () => sample(doc, st.open).map(rowOf).filter(Boolean);
  const baseHighlight = () => {
    const sel = st.sel ? sampleRows().filter((r) => st.sel.has(r.key)) : [];
    return rowsHighlight(states, sel.length ? sel : sampleRows(), { dim: true });
  };
  const scatter = createScatter($(".adv-par-scatter"), {
    height: 300, points: [],
    onHover: (q) => link.hover(q ? rowsHighlight(states, [q.row]) : null),
    onClick: (q) => states.focus(q.row),
    onBrush: (set) => { st.sel = set; link.base(baseHighlight()); },
  });

  function draw() {
    const p = st.open;
    const A = doc.lenses[p.ia], B = doc.lenses[p.ib];
    const la = lensOf(p.a), lb = lensOf(p.b);
    const resid = st.mode === "resid";
    const pts = points(doc, p, st.mode).map((q) => ({ ...q, row: rowOf(q.i) })).filter((q) => q.row);
    const dens = pts.map((q) => q.density).filter((v) => fin(v) && v > 0);
    const domain = [Math.min(...dens), Math.max(...dens)];
    const cs = colorScale({ type: "seq", domain, log: true, ramp: RAMPS.seq });
    const densFmt = (v) => fmtShort(lensOf(doc.control.lens)?.format || "int", v);
    const axis = (lens, l, label) => (resid
      ? { label: t("adv.par.residAxis", { name: label }), fmt: residFmt(lens, l), log: false }
      : { label, fmt: (v) => fmtShort(l?.format, v), log: !!lens.log });
    const big = [...pts].sort((x, y) => (y.row.v.population || 0) - (x.row.v.population || 0)).slice(0, LABELLED);
    scatter.update({
      points: pts.map((q) => ({ key: q.row.key, x: q.x, y: q.y, c: q.density, label: q.row.name, row: q.row })),
      x: axis(A, la, name(p.a)), y: axis(B, lb, name(p.b)),
      color: (c) => cs(c), colorLabel: t("adv.par.density"), colorFmt: densFmt,
      labels: big.map((q) => q.row.key), radius: 4,
      ariaLabel: t("adv.par.aria", { a: name(p.a), b: name(p.b), n: int(pts.length) }),
    });
    scatter.setSelected(st.sel);
    $(".adv-par-legend").innerHTML = rampLegend({ ramp: RAMPS.seq, domain, log: true, fmt: densFmt, label: t("adv.par.density") });
    const cap = $(".adv-par-caption");
    cap.hidden = !resid;
    cap.textContent = t("adv.par.caption");
    $(".adv-par-control").textContent = t("adv.par.control", { a: name(p.a), ra: signedCorr(A.r_control), b: name(p.b), rb: signedCorr(B.r_control) });
  }

  function open(p) {
    st.open = p;
    st.sel = null;
    detail.hidden = false;
    const lensRow = $(".adv-par-lenses");
    lensRow.innerHTML = "";
    for (const id of [p.a, p.b]) {
      const b = lensButton(app, id, t("adv.par.showLens", { name: name(id) }));
      if (b) lensRow.appendChild(b);
    }
    $(".adv-par-sources").innerHTML = sourcesHtml(data, [lensOf(p.a)?.source, lensOf(p.b)?.source, "ine_padron"].filter(Boolean));
    draw();
    renderList();
    link.base(baseHighlight());
  }
  function close() {
    st.open = null;
    st.sel = null;
    detail.hidden = true;
    renderList();
    link.hover(null);
    if (opts.restore) opts.restore(); else link.base(null);
  }

  renderList();
  return {
    onMapHover(h) {
      if (!st.open) return;
      const r = h && h.cell >= 0 ? states.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
    },
    onEscape() {
      if (!st.open) return false;
      if (st.sel) { st.sel = null; scatter.setSelected(null); link.base(baseHighlight()); return true; }
      close();
      return true;
    },
  };
}

/** A residual on an axis: in a lens's units with its sign, or as a factor (×1,3 / ÷1,3) for a lens compared in log. */
export function residFmt(lens, l) {
  if (lens.log) return (v) => (fin(v) ? `${v < 0 ? "÷" : "×"}${fixed(10 ** Math.abs(v), 2)}` : "–");
  return (v) => (fin(v) ? `${v < 0 ? "−" : v > 0 ? "+" : ""}${fmtShort(l?.format, Math.abs(v))}` : "–");
}

/** The folded «Cómo se calcula»: the method, the excluded provinces, the agreement, the trivial pairs, the lenses out. */
function methodHtml(doc, name, states) {
  const provName = (fips) => states.rows.find((r) => doc.provinces[r.ref] === fips)?.name || fips;
  const logged = doc.lenses.filter((l) => l.log).map((l) => name(l.id));
  const agree = doc.agreement.map((a) => `<li>${esc(t("adv.par.m.agreeRow", {
    name: name(a.lens), median: pct(a.median, 1), max: pct(a.max, 1), worst: provName(a.worst) }))}</li>`).join("");
  const li = (text) => `<li>${esc(text)}</li>`;
  return `<details class="adv-par-method"><summary>${esc(t("adv.par.m.title"))}</summary>
    <p>${esc(t("adv.par.m.pearson"))}</p>
    <p>${esc(t("adv.par.m.log", { lenses: logged.join(", ") }))}</p>
    <p>${esc(t("adv.par.m.partial"))}</p>
    <p>${esc(t("adv.par.m.fisher"))}</p>
    <p>${esc(t("adv.par.m.out"))}</p><ul>${Object.values(doc.excluded_provinces).map(li).join("")}</ul>
    <p>${esc(t("adv.par.m.figure"))}</p><ul>${agree}</ul>
    <p>${esc(t("adv.par.m.trivial"))}</p><ul>${doc.trivial.map((g) => li(t("adv.par.m.group", { lenses: g.lenses.map(name).join(", "), reason: g.reason }))).join("")}</ul>
    <p>${esc(t("adv.par.m.leftOut"))}</p><ul>${doc.left_out.map((x) => li(t("adv.par.m.group", { lenses: name(x.id), reason: x.reason }))).join("")}</ul>
  </details>`;
}
