// «¿Dónde te mudarías?» / «Where would you move?»: the 86 large urban areas ordered by what the visitor says matters,
// on a map whose data has mudarte.json (Spain; DECISIONS A82, E245).
//
//   lens "mudarte" in the life group, after urgent care: each area's footprint takes its score out of 100; every other
//     hex is null. Its tooltip names the area, its rank and its score.
//   mode "mudarte" (app/lensPanel.js): the criteria by group, each with its direction and an importance from 0 (does
//     not matter) to 3; the ranking (top 10, or all 86) with each chosen criterion's value and percentile; the areas
//     left out for a missing value; the formula; what is left out and why. A row flies to the area; a click on an
//     area's hex or banner opens its row.
//   URL hash: #lens=mudarte&mudarte=alquiler-3.invierno2 (model.js); mudarte= alone opens the panel too. The key is
//     written while the panel is open and something is chosen.
// mudarte.json loads the first time the panel opens. Every change builds a new values array and repaints with
// refreshLens() only, so A18 and A26 stay intact; the scoring is in model.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { flyToMark, phoneCover } from "../../app/flyToCells.js";
import { t } from "../../i18n.js";
import { esc, int } from "../../format.js";
import * as M from "./model.js";

const FILE = "mudarte";
const MODE = "mudarte";
const LENS_ID = "mudarte";
const KEY = "mudarte";
const TOP = 10;
const FLY_SCALE = 2.4; // css px per km at most when an area flies into view
// Sequential, dark to bright: low scores recede, high ones stand out over the terrain (CIELAB L* 15 to 90).
const RAMP = ["#1b1a3a", "#33306b", "#3f5f97", "#3f93a8", "#6cc49a", "#d6eb8c"];

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const n = app.w.raw.owner.length;
  const anchor = app.lensById.get("urgent_care");
  const lens = {
    id: LENS_ID, group: anchor?.group ?? "life", name: t("mudarte.lens"), emoji: "🧳",
    format: "int", unit: t("mudarte.unit"), scale: "linear", domain: [0, 100], higher_is: "good", bounded: true,
    // The score is the panel's own: no histogram of hexes or comparisons (compare: false), and the source line leads
    // with that, then the chosen criteria's sources, then AUDES for the areas (paint()).
    ramp: RAMP, compare: false, source: t("mudarte.source"), also_sources: ["audes"], description: t("mudarte.desc", { n: app.data.cities.length }), note: t("mudarte.note"),
    values: new Array(n).fill(null), null_label: t("mudarte.loading"),
  };
  app.addLens(lens, { after: anchor?.id });
  const ours = () => app.state.lens === lens;

  let doc = null, crit = null, values = null, owners = null, cities = null;
  let choice = {}; // id → {dir, w}
  let result = null, ranked = [], rankOf = new Map();
  let all = false, focus = -1, wanted = null, token = 0, mark = null, el = {};

  const dirOf = (c) => choice[c.id]?.dir ?? c.dir;
  const weightOf = (c) => choice[c.id]?.w ?? 0;
  const rankText = (r) => `${r.tied ? "=" : ""}${t("mudarte.rank", { n: r.rank })}`;
  const missingText = (ids) => t("mudarte.missing", { x: ids.map((id) => crit.get(id).name).join(", ") });

  // --- the lens --------------------------------------------------------------------------------------------------
  lens.tip = (i) => {
    if (!result || owners[i] < 0) return null;
    const k = owners[i], name = cities[k].name;
    const r = rankOf.get(k);
    if (r) return t("mudarte.tip", { name, rank: rankText(r), n: doc.cities.length, score: r.score });
    return result.missing[k].length ? `${name} · ${missingText(result.missing[k])}` : null;
  };

  const sourcesOf = (c) => [c.source, ...(c.also_sources ?? [])];

  function paint() {
    const picks = M.chosen(doc, choice);
    result = picks.length ? M.scores(doc, values, choice) : null;
    ranked = result ? M.ranking(result.score) : [];
    rankOf = new Map(ranked.map((r) => [r.k, r]));
    Object.assign(lens, {
      values: M.lensValues(n, owners, result?.score),
      also_sources: [...new Set([...picks.flatMap((p) => sourcesOf(crit.get(p.id))), "audes"])],
      null_label: picks.length ? t("mudarte.outside", { n: doc.cities.length }) : t("mudarte.choose"),
    });
    if (ours()) app.refreshLens();
  }

  function change(next, { hash = true } = {}) {
    choice = next;
    unmark();
    focus = -1;
    paint();
    render();
    if (hash) app.hash.update();
  }

  // --- the panel -------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("mudarte.panel"), t("mudarte.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lens, {
    mode: MODE, label: t("mudarte.panel"),
    open(dock) {
      message(dock, "mudarte.loading");
      load(++token);
    },
    close() {
      token++;
      unmark();
      el = {};
      all = false;
      focus = -1;
      wanted = null;
    },
  });

  async function load(my) {
    const data = doc || await app.loadData(FILE).catch(() => null);
    if (my !== token) return;
    if (!data?.criteria?.length) return message(panel.dock, "mudarte.loadError");
    if (!doc) {
      doc = data;
      crit = new Map(doc.criteria.map((c) => [c.id, c]));
      const by = new Map(app.data.cities.map((c) => [c.id, c]));
      cities = doc.cities.map((id) => by.get(id));
      values = M.criterionValues(doc, app.data.cities, app.lensById);
      owners = M.cellOwners(doc, app.data.cities, n);
    }
    const next = wanted != null ? M.parseChoice(wanted, doc) : choice;
    const rewrite = wanted != null && (M.formatChoice(next, doc) ?? "") !== wanted;
    wanted = null;
    choice = next;
    paint();
    build();
    render();
    if (rewrite) app.hash.update();
  }

  // The key opens the panel unless the link names another lens; a value the file cannot read is dropped and the link
  // rewritten in canonical order.
  app.hash.register(KEY, {
    get() {
      if (!panel.dock) return null;
      if (!doc) return wanted || null;
      return M.formatChoice(choice, doc);
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l != null && l !== LENS_ID) return;
      if (!doc) {
        if (v == null && !panel.dock) return;
        wanted = v ?? "";
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      if (v == null && !panel.dock) return;
      if (app.mode !== MODE) app.setMode(MODE);
      const next = M.parseChoice(v ?? "", doc);
      const canon = M.formatChoice(next, doc);
      if (canon !== M.formatChoice(choice, doc)) change(next, { hash: false });
      if ((canon ?? "") !== (v ?? "")) app.hash.update();
    },
  });

  // --- flying to an area, and a click on the map ----------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  function fly(k) {
    const cells = cities[k]?.footprint;
    if (!cells?.length) return;
    unmark();
    // On a phone the panel is a bottom sheet with the lens legend above it: frame the area in the strip left over.
    mark = flyToMark(app, { cells: new Set(cells) }, FLY_SCALE, app.isMobile() ? phoneCover(app) : {});
  }
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc || !result) return false;
    const k = ev.city ? doc.cities.indexOf(ev.city.id) : ev.cell >= 0 ? owners[ev.cell] : -1;
    if (k < 0) return false;
    const r = rankOf.get(k);
    if (r && r.rank > TOP) all = true;
    focus = k;
    render();
    el.list?.querySelector?.(`[data-row="${k}"]`)?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
    return true;
  });

  function build() {
    const dock = panel.dock;
    if (!dock || !doc) return;
    const crit = (c) => `<li class="mu-crit">
        <span class="mu-cname">${esc(c.name)}</span>
        <button type="button" class="cl-opt mu-dir" data-dir="${esc(c.id)}" title="${esc(t("mudarte.flip"))}"><span class="mu-dir-text"></span><span class="mu-dir-flip" aria-hidden="true">⇄</span></button>
        <span class="mu-ws" role="group" aria-label="${esc(t("mudarte.importance", { name: c.name }))}">${M.WEIGHTS.map((w) =>
          `<button type="button" class="cl-opt mu-w" data-w="${esc(c.id)}:${w}" aria-pressed="false" title="${esc(t(`mudarte.w${w}.title`))}">${esc(t(`mudarte.w${w}`))}</button>`).join("")}</span>
      </li>`;
    const groups = doc.groups.map((g) => `<h3 class="em-h3">${esc(g.name)}</h3>
      <ul class="mu-crits">${doc.criteria.filter((c) => c.group === g.id).map(crit).join("")}</ul>`).join("");
    const rules = doc.criteria.map((c) => `<li><b>${esc(c.name)}</b>: ${esc(c.rule)} <span class="muted">(${esc(vintageOf(c))})</span></li>`).join("");
    dock.innerHTML = `
      ${panelHead(t("mudarte.panel"), t("mudarte.close"))}
      <p class="muted em-note">${esc(t("mudarte.intro"))}</p>
      <div class="mu-groups">${groups}</div>
      ${panelKey()}
      <p class="mu-status" data-status></p>
      <ol class="mu-list" data-list></ol>
      <div data-more></div>
      <div data-out></div>
      <h3 class="em-h3">${esc(t("mudarte.how"))}</h3>
      <p class="muted em-note">${esc(t("mudarte.formula", { n: doc.cities.length }))}</p>
      <p class="muted em-note">${esc(t("mudarte.ties"))}</p>
      <p class="muted em-note" data-nulls></p>
      <details class="mu-details"><summary>${esc(t("mudarte.rules"))}</summary><ul class="mu-rules">${rules}</ul></details>
      <details class="mu-details"><summary>${esc(t("mudarte.excluded"))}</summary>
        <ul class="mu-rules">${(doc.excluded ?? []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>`;
    const q = (s) => dock.querySelector(s);
    el = { status: q("[data-status]"), list: q("[data-list]"), more: q("[data-more]"), out: q("[data-out]"), nulls: q("[data-nulls]") };
    dock.onclick = onClick;
  }

  const vintageOf = (c) => c.vintage ?? app.data.nation?.field_vintages?.[c.field] ?? app.data.nation?.vintage ?? "";

  function onClick(e) {
    const hit = (sel) => e.target.closest?.(sel);
    let b;
    if ((b = hit("[data-dir]"))) {
      const c = crit.get(b.dataset.dir);
      const next = { ...choice, [c.id]: { dir: dirOf(c) === "more" ? "less" : "more", w: weightOf(c) } };
      if (weightOf(c) > 0) change(next);
      else { choice = next; render(); }
    } else if ((b = hit("[data-w]"))) {
      const [id, w] = b.dataset.w.split(":");
      const c = crit.get(id);
      if (+w !== weightOf(c)) change({ ...choice, [id]: { dir: dirOf(c), w: +w } });
    } else if ((b = hit("[data-open]"))) {
      app.selectCity(b.dataset.open);
    } else if ((b = hit("[data-fly]"))) {
      focus = +b.dataset.fly;
      fly(focus);
      render();
    } else if (hit("[data-all]")) {
      all = !all;
      render();
    }
  }

  function row(r) {
    const a = cities[r.k];
    const vals = M.chosen(doc, choice).map((p) => {
      const c = crit.get(p.id), v = values.get(p.id)[r.k], pc = result.p.get(p.id)[r.k];
      const detail = v == null ? c.null_text : c.detail?.[r.k];
      const shown = M.formatValue(c, v);
      return `<li class="mu-v"><span class="mu-vname">${esc(c.name)}</span><span class="mu-vval">${esc(shown)}</span>
        <span class="mu-pbar" title="${esc(t("mudarte.pctTitle", { p: Math.round(100 * pc), n: doc.cities.length }))}"><i style="width:${(100 * pc).toFixed(1)}%"></i></span>
        ${detail ? `<span class="mu-detail muted">${esc(detail)}</span>` : ""}</li>`;
    }).join("");
    return `<li class="mu-row${r.k === focus ? " on" : ""}" data-row="${r.k}">
      <button type="button" class="mu-go" data-fly="${r.k}" title="${esc(t("mudarte.flyTo"))}">
        <span class="mu-rank">${esc(rankText(r))}</span><span class="mu-name">${esc(a.name)}</span>
        <span class="mu-score">${esc(t("mudarte.score", { score: int(r.score) }))}</span></button>
      <ul class="mu-vals">${vals}</ul>
      <button type="button" class="mu-open" data-open="${esc(a.id)}">${esc(t("mudarte.openCity"))}</button>
    </li>`;
  }

  function render() {
    if (!doc || !el.list) return;
    const dock = panel.dock;
    dock.querySelectorAll("[data-dir]").forEach((b) => {
      const c = crit.get(b.dataset.dir);
      b.firstElementChild.textContent = dirOf(c) === "more" ? c.more : c.less;
      b.classList.toggle("on", weightOf(c) > 0);
    });
    dock.querySelectorAll("[data-w]").forEach((b) => {
      const [id, w] = b.dataset.w.split(":");
      const on = weightOf(crit.get(id)) === +w;
      b.setAttribute("aria-pressed", String(on));
      b.classList.toggle("on", on);
    });
    const picks = M.chosen(doc, choice);
    if (!picks.length) {
      el.status.textContent = t("mudarte.choose");
      el.list.innerHTML = el.more.innerHTML = el.out.innerHTML = el.nulls.textContent = "";
    } else {
      el.status.textContent = t("mudarte.status", { n: ranked.length, of: doc.cities.length });
      const shown = all ? ranked : ranked.slice(0, TOP);
      el.list.innerHTML = shown.map(row).join("");
      el.more.innerHTML = ranked.length > TOP ? `<button type="button" class="cl-opt mu-all" data-all aria-expanded="${all}">${esc(t(all ? "mudarte.fewer" : "mudarte.all", { n: ranked.length }))}</button>` : "";
      const out = result.missing.map((m, k) => ({ k, m })).filter((x) => x.m.length);
      el.out.innerHTML = out.length ? `<h3 class="em-h3">${esc(t("mudarte.outTitle"))}</h3><ul class="mu-rules">${out.map((x) =>
        `<li>${esc(cities[x.k].name)}: ${esc(missingText(x.m))}</li>`).join("")}</ul>` : "";
      el.nulls.textContent = picks.map((p) => crit.get(p.id)).filter((c) => c.null_text)
        .map((c) => `${c.name}: ${c.null_text}.`).join(" ");
    }
    if (ours()) panel.updateKey(lens, lens.name);
  }
}
