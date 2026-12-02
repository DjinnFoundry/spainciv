// The Explorer's «Parecido no es causa» section: pairs of lenses whose province figures rise and fall together, and
// what is left of each likeness among provinces of similar density (data/parecidos.json,
// pipeline/build/spain_parecidos.py). The Explorer imports this module only on a map whose page lists the file, and
// mount() returns null (and adds nothing to the DOM) when the file is missing or has no pairs.
import { esc, fin, colorScale, RAMPS } from "../core/util.js";
import { fixed, fmtShort, fmtValue, int, pct } from "../core/fmt.js";
import { rampLegend } from "../core/charts.js";
import { createScatter } from "../core/scatter.js";
import { section, segmented, lensButton, sourcesHtml } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { ordered, crossesZero, sample, points, fisher } from "../core/pairs.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";

export const FILE = "parecidos";
const PAGE = 12; // rows shown at first, and added by «Ver 12 más»
const LABELLED = 6; // the most populous provinces named on the scatter
const EXAMPLE_R = 0.5; // the r whose interval the method note gives as an example

/** A correlation as the page writes it: 0,91 / −0,48. */
export const corr = (v) => `${v < 0 ? "−" : ""}${fixed(Math.abs(v), 2)}`;
/** A correlation with its sign always shown: +0,31 / −0,48. */
export const signedCorr = (v) => `${v < 0 ? "−" : "+"}${fixed(Math.abs(v), 2)}`;

/**
 * Mount the section in `host` (a node of the Explorer, not yet in the page). Returns {onMapHover, onEscape, jumpLink}
 * or null when the map has no parecidos.json or it lists no pair. opts.restore() puts the Explorer's own map
 * highlight back.
 */
export async function mount(ctx, host, opts = {}) {
  const { app, data, link } = ctx;
  // Only a map that lists the file asks for it: the US site, which lists none, never requests it (no 404).
  if (!country().data?.includes(FILE)) return null;
  const doc = await app.loadData(FILE).catch(() => null);
  const states = data.levels?.states;
  if (!doc || !states || !doc.pairs?.rows?.length) return null;
  const lensOf = (id) => app.lensById?.get(id) || null;
  const name = (id) => lensOf(id)?.name || id;
  const unit = (id) => lensOf(id)?.unit || "";
  const rowOf = (i) => states.rows.find((r) => r.ref === i) || null;
  const st = { order: "change", shown: PAGE, open: null, mode: "values", sel: null };
  const [nMin, nMax] = doc.n_range;

  const body = section(host, { title: t("adv.par.title"), cls: "adv-par" });
  const sec = body.parentElement;
  body.insertAdjacentHTML("beforeend", `<p class="adv-note">${esc(t("adv.par.intro"))}</p>
    <p class="adv-note">${esc(t("adv.par.many", { tested: int(doc.tested), nmin: int(nMin), nmax: int(nMax),
      rcrit: corr(doc.r_crit), rcritMax: corr(doc.r_crit_max) }))}</p>
    <p class="adv-note">${esc(t("adv.par.provinces"))}</p>`);
  const ctl = document.createElement("div");
  ctl.className = "adv-row";
  body.appendChild(ctl);
  segmented(ctl, {
    label: t("adv.par.order"), value: st.order,
    options: [{ value: "change", label: t("adv.par.order.change") }, { value: "r", label: t("adv.par.order.r") }],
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
  // The open pair's scatter goes right under its row; when the row is not on show (another order), under the list.
  function renderList() {
    rows = ordered(doc, st.order);
    list.innerHTML = rows.slice(0, st.shown).map(rowHtml).join("");
    more.hidden = st.shown >= rows.length;
    if (!st.open) return;
    const btn = [...list.querySelectorAll("[data-pair]")].find((b) => b.dataset.pair === pairKey(st.open));
    if (btn) btn.parentElement.appendChild(detail);
    else body.insertBefore(detail, more);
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
    <div class="adv-par-scatter"></div><div class="adv-par-legend"></div><p class="adv-note adv-par-units"></p>
    <p class="adv-note adv-par-control"></p><div class="adv-row adv-par-lenses"></div><div class="adv-par-sources"></div>`;
  const $ = (sel) => detail.querySelector(sel);
  segmented($(".adv-par-mode"), {
    label: t("adv.par.mode"), value: st.mode,
    options: [{ value: "values", label: t("adv.par.mode.values") }, { value: "resid", label: t("adv.par.mode.resid") }],
    onChange: (v) => { st.mode = v; draw(); },
  });
  const sampleRows = () => sample(doc, st.open).map(rowOf).filter(Boolean);
  const comparable = doc.provinces.filter((f) => doc.excluded_provinces?.[f] == null).length;
  // The map frames the brushed provinces, or the pair's own when it leaves some out; when every province is in the
  // pair and nothing is brushed, it keeps the Explorer's highlight (framing all of Spain would dim nothing).
  function applyBase() {
    const inPair = sampleRows();
    const sel = st.sel ? inPair.filter((r) => st.sel.has(r.key)) : [];
    const shown = sel.length ? sel : inPair.length < comparable ? inPair : null;
    if (shown) link.base(rowsHighlight(states, shown, { dim: true }));
    else if (opts.restore) opts.restore();
    else link.base(null);
  }
  const scatter = createScatter($(".adv-par-scatter"), {
    height: 300, points: [],
    onHover: (q) => link.hover(q ? rowsHighlight(states, [q.row]) : null),
    onClick: (q) => states.focus(q.row),
    onBrush: (set) => { st.sel = set; applyBase(); },
  });
  const densityLabel = t("adv.par.density", { unit: unit(doc.control.lens) });
  const densFmt = (v) => fmtShort(lensOf(doc.control.lens)?.format || "int", v);
  const withUnit = (text, id) => (unit(id) ? t("adv.par.withUnit", { v: text, unit: unit(id) }) : text);

  function draw() {
    const p = st.open;
    const A = doc.lenses[p.ia], B = doc.lenses[p.ib];
    const resid = st.mode === "resid";
    const pts = points(doc, p, st.mode).map((q) => ({ ...q, row: rowOf(q.i) })).filter((q) => q.row);
    const dens = pts.map((q) => q.density).filter((v) => fin(v) && v > 0);
    const domain = dens.length ? [Math.min(...dens), Math.max(...dens)] : [1, 10];
    const cs = colorScale({ type: "seq", domain, log: true, ramp: RAMPS.seq });
    const axis = (lens) => {
      const l = lensOf(lens.id);
      if (!resid) {
        return { label: name(lens.id), fmt: (v) => fmtShort(l?.format, v), log: !!lens.log,
          tip: (v) => withUnit(fmtValue(l?.format, v), lens.id) };
      }
      const fmt = residFmt(lens, l);
      return { label: t("adv.par.residAxis", { name: name(lens.id) }), fmt, log: false,
        tip: lens.log ? fmt : (v) => withUnit(fmt(v), lens.id) };
    };
    const big = [...pts].sort((x, y) => (y.row.v.population || 0) - (x.row.v.population || 0)).slice(0, LABELLED);
    scatter.update({
      points: pts.map((q) => ({ key: q.row.key, x: q.x, y: q.y, c: q.density, label: q.row.name, row: q.row })),
      x: axis(A), y: axis(B),
      color: (c) => cs(c), colorLabel: densityLabel, colorFmt: densFmt,
      labels: big.map((q) => q.row.key), radius: 4,
      ariaLabel: t("adv.par.aria", { a: name(p.a), b: name(p.b), n: int(pts.length) }),
    });
    scatter.setSelected(st.sel);
    $(".adv-par-legend").innerHTML = rampLegend({ ramp: RAMPS.seq, domain, log: true, fmt: densFmt, label: densityLabel });
    const cap = $(".adv-par-caption");
    cap.hidden = !resid;
    cap.textContent = [t("adv.par.caption"), A.log || B.log ? t("adv.par.factor") : ""].filter(Boolean).join(" ");
    $(".adv-par-units").textContent = [A, B].filter((l) => unit(l.id))
      .map((l) => t("adv.par.unit", { name: name(l.id), unit: unit(l.id) })).join(" · ");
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
    $(".adv-par-sources").innerHTML = sourcesHtml(data, [lensOf(p.a)?.source, lensOf(p.b)?.source, "ine_padron", "siane"].filter(Boolean));
    renderList();
    draw();
    applyBase();
    detail.scrollIntoView?.({ block: "nearest" });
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
      if (st.sel) { st.sel = null; scatter.setSelected(null); applyBase(); return true; }
      close();
      return true;
    },
    /** A button that scrolls to the section, for the Explorer's head. */
    jumpLink() {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "adv-mini adv-par-jump";
      b.textContent = t("adv.par.jump", { title: t("adv.par.title") });
      b.addEventListener("click", () => sec.scrollIntoView({ block: "start", behavior: "smooth" }));
      return b;
    },
  };
}

/** A residual on an axis: in a lens's units with its sign, or as a factor (×1,3 / ÷1,3) for a lens compared in log. */
export function residFmt(lens, l) {
  if (lens.log) return (v) => (fin(v) ? `${v < 0 ? "÷" : "×"}${fixed(10 ** Math.abs(v), 2)}` : "–");
  return (v) => (fin(v) ? `${v < 0 ? "−" : v > 0 ? "+" : ""}${fmtShort(l?.format, Math.abs(v))}` : "–");
}

/** The folded «Cómo se calcula»: the method, the excluded provinces, the agreement, the trivial pairs, the lenses out.
 *  Every list and number comes from the file. */
function methodHtml(doc, name, states) {
  const provName = (fips) => states.rows.find((r) => doc.provinces[r.ref] === fips)?.name || fips;
  const names = (basis) => doc.lenses.filter((l) => basis(l)).map((l) => name(l.id)).join(", ");
  const agree = doc.agreement.map((a) => `<li>${esc(t("adv.par.m.agreeRow", {
    name: name(a.lens), median: pct(a.median, 1), max: pct(a.max, 1), worst: provName(a.worst) }))}</li>`).join("");
  const li = (text) => `<li>${esc(text)}</li>`;
  const [lo, hi] = fisher(EXAMPLE_R, doc.n_range[1]);
  const published = names((l) => l.basis === "published");
  return `<details class="adv-par-method"><summary>${esc(t("adv.par.m.title"))}</summary>
    <p>${esc(t("adv.par.m.pearson"))}</p>
    <p>${esc(t("adv.par.m.log", { span: int(doc.log_span), lenses: names((l) => l.log) }))}</p>
    <p>${esc(t("adv.par.m.partial"))}</p>
    <p>${esc(t("adv.par.m.fisher", { n: int(doc.n_range[1]), r: corr(EXAMPLE_R), lo: corr(lo), hi: corr(hi) }))}</p>
    <p>${esc(t("adv.par.m.out"))}</p><ul>${Object.values(doc.excluded_provinces).map(li).join("")}</ul>
    <p>${esc(t("adv.par.m.figure", { cover: pct(doc.coverage, 0), counts: names((l) => l.basis === "per_100k") }))}</p>
    ${published ? `<p>${esc(t("adv.par.m.published", { lenses: published }))}</p>` : ""}
    <p>${esc(t("adv.par.m.agree"))}</p><ul>${agree}</ul>
    <p>${esc(t("adv.par.m.trivial"))}</p><ul>${doc.trivial.map((g) => li(t("adv.par.m.group", { lenses: g.lens_ids.map(name).join(", "), reason: g.reason }))).join("")}</ul>
    <p>${esc(t("adv.par.m.leftOut"))}</p><ul>${doc.left_out.map((x) => li(t("adv.par.m.group", { lenses: name(x.id), reason: x.reason }))).join("")}</ul>
  </details>`;
}
