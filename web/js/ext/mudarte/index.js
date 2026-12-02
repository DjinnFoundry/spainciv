// «¿Dónde te mudarías?» / «Where would you move?»: the 86 large urban areas ordered by what the visitor says matters,
// on a map whose data has mudarte.json (Spain; DECISIONS A84, E250).
//
//   lens "mudarte" in the life group, after urgent care: each area's footprint takes its score out of 100; every other
//     hex is null. Its tooltip names the area, its rank and its score.
//   mode "mudarte" (app/lensPanel.js): the criteria by group, each with its direction and an importance from 0 (does
//     not matter) to 3; the ranking (top 10, or all 86) with each chosen criterion's value and percentile; the areas
//     left out for a missing value; the formula; what is left out and why. A row flies to the area; a click on an
//     area's hex or banner opens its row.
//   places on the map: the areas ranked 1 to 10 carry a pill with their place, in a screen overlay over the banners
//     (z 110) and a twin under them for share images (z 95); a pill does what its row does. Which rows get one, where
//     the pill sits and the hit test are in model.js; the layout is kept per ranking, scale and phone, so a pan only
//     moves the pills (DECISIONS A116, A117, E339-E341).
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
const MAX_BADGES = 15; // a tie group that would take the pills past this is left unnumbered (model.js badgeRows)
const FLY_SCALE = 2.4; // css px per km at most when an area flies into view
// Sequential, dark to bright: low scores recede, high ones stand out over the terrain (CIELAB L* 15 to 90).
const RAMP = ["#1b1a3a", "#33306b", "#3f5f97", "#3f93a8", "#6cc49a", "#d6eb8c"];
const PILL_BG = "rgba(14,13,30,.9)";
const PILL_INK = "#f6f1de";
const PILL_RING = RAMP[RAMP.length - 1];
const SANS = "-apple-system, system-ui, sans-serif";
const TOUCH_PAD = 6; // css px a finger gets around a pill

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
  let badges = { rows: [], cut: null }, version = 0, anchorsKm = null;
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
    badges = M.badgeRows(ranked, TOP, MAX_BADGES);
    version++;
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
  // The top list holds every numbered area; a row outside it shows the whole ranking.
  const listLength = () => Math.max(TOP, badges.rows.length);
  function reveal(k) {
    const at = ranked.findIndex((r) => r.k === k);
    if (at >= listLength()) all = true;
  }
  const scrollTo = (k) => el.list?.querySelector?.(`[data-row="${k}"]`)?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  function goTo(k) {
    reveal(k);
    focus = k;
    fly(k);
    render();
    app.requestDraw?.();
    scrollTo(k);
  }
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc || !result) return false;
    const b = M.hitBadge(liveBadges.onScreen(app.cam), ev.x, ev.y, ev.pointerType === "mouse" ? 0 : TOUCH_PAD);
    if (b >= 0) {
      goTo(b);
      return true;
    }
    const k = ev.city ? doc.cities.indexOf(ev.city.id) : ev.cell >= 0 ? owners[ev.cell] : -1;
    if (k < 0) return false;
    reveal(k);
    focus = k;
    render();
    app.requestDraw?.();
    scrollTo(k);
    return true;
  });

  // --- the places on the map -----------------------------------------------------------------------------------
  const shows = () => ours() && app.mode === MODE && doc && badges.rows.length > 0;
  // One per overlay (the live map and share images have their own scales): the pills' text, size and offset off
  // their anchors, rebuilt when the ranking, the scale or the phone layout changes.
  function badgeLayout() {
    let memo = null;
    function layout(ctx, cam) {
      const phone = app.isMobile();
      const key = `${version}|${cam.scale}|${phone}`;
      if (memo?.key === key) return memo;
      anchorsKm ??= M.anchors(doc, app.data.cities, app.w.grid);
      const h = phone ? 22 : 18;
      const font = `700 ${phone ? 13 : 11}px ${SANS}`;
      ctx.font = font;
      const pills = badges.rows.filter((r) => anchorsKm[r.k]).map((r) => {
        const text = M.badgeLabel(r), a = anchorsKm[r.k];
        return { k: r.k, text, ax: a.x, ay: a.y, x: a.x * cam.scale, y: a.y * cam.scale, h,
                 w: Math.max(h, Math.ceil(ctx.measureText(text).width) + 12) };
      });
      M.placeBadges(pills).forEach((p, i) => Object.assign(pills[i], { dx: p.dx, dy: p.dy }));
      return (memo = { key, font, pills });
    }
    return {
      layout,
      /** The pills as the last frame drew them for cam, with screen centres; none when the layout is stale. */
      onScreen(cam) {
        if (!shows() || memo?.key !== `${version}|${cam.scale}|${app.isMobile()}`) return [];
        return memo.pills.map((p) => {
          const [sx, sy] = cam.toScreen(p.ax, p.ay);
          return { k: p.k, x: sx + p.dx, y: sy + p.dy, w: p.w, h: p.h };
        });
      },
      draw(ctx, cam) {
        if (!shows()) return;
        const { font, pills } = layout(ctx, cam);
        const seen = pills.map((p) => {
          const [ax, ay] = cam.toScreen(p.ax, p.ay);
          return { ...p, ax, ay, sx: ax + p.dx, sy: ay + p.dy };
        }).filter((p) => p.sx + p.w / 2 > 0 && p.sx - p.w / 2 < cam.w && p.sy + p.h / 2 > 0 && p.sy - p.h / 2 < cam.h);
        drawPills(ctx, seen, font);
      },
    };
  }

  function drawPills(ctx, pills, font) {
    // Leaders first, under every pill: a dark under-stroke, the line, a dot on the anchor.
    for (const p of pills) {
      if (!p.dx && !p.dy) continue;
      ctx.beginPath();
      ctx.moveTo(p.ax, p.ay);
      ctx.lineTo(p.sx, p.sy);
      ctx.strokeStyle = PILL_BG;
      ctx.lineWidth = 3;
      ctx.stroke();
      ctx.strokeStyle = PILL_RING;
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(p.ax, p.ay, 2.5, 0, 2 * Math.PI);
      ctx.fillStyle = PILL_RING;
      ctx.fill();
      ctx.strokeStyle = PILL_BG;
      ctx.stroke();
    }
    ctx.font = font;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    // The best place last, so it sits on top where two pills touch (the hit test prefers it too).
    for (let i = pills.length - 1; i >= 0; i--) {
      const p = pills[i], on = p.k === focus;
      const x = p.sx - p.w / 2, y = p.sy - p.h / 2, r = p.h / 2;
      ctx.beginPath();
      ctx.roundRect(x, y, p.w, p.h, r);
      ctx.fillStyle = on ? PILL_RING : PILL_BG;
      ctx.fill();
      ctx.strokeStyle = on ? PILL_BG : PILL_RING;
      ctx.lineWidth = 1.5;
      ctx.stroke();
      ctx.fillStyle = on ? PILL_BG : PILL_INK;
      ctx.fillText(p.text, p.sx, p.sy + 0.5);
    }
  }

  const liveBadges = badgeLayout(), shareBadges = badgeLayout();
  app.registerOverlay({ id: "mudarte-puestos", z: 110, space: "screen", draw: (ctx, cam) => liveBadges.draw(ctx, cam) });
  // Share images take overlays under z 100 only (main.js), so their pills sit under the banners.
  app.registerOverlay({
    id: "mudarte-puestos-share", z: 95, space: "screen", snapshot: true,
    draw: (ctx, cam) => { if (cam !== app.cam) shareBadges.draw(ctx, cam); },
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
      <p class="muted em-note" data-badges></p>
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
    el = { status: q("[data-status]"), badges: q("[data-badges]"), list: q("[data-list]"), more: q("[data-more]"), out: q("[data-out]"), nulls: q("[data-nulls]") };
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
      goTo(+b.dataset.fly);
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
      el.list.innerHTML = el.more.innerHTML = el.out.innerHTML = el.nulls.textContent = el.badges.textContent = "";
    } else {
      el.status.textContent = t("mudarte.status", { n: ranked.length, of: doc.cities.length });
      const top = listLength();
      el.badges.textContent = [badges.rows.length ? t("mudarte.badges") : "",
        badges.cut ? t("mudarte.badgesCut", { n: badges.cut.n, rank: t("mudarte.rank", { n: badges.cut.rank }) }) : ""]
        .filter(Boolean).join(" ");
      const shown = all ? ranked : ranked.slice(0, top);
      el.list.innerHTML = shown.map(row).join("");
      el.more.innerHTML = ranked.length > top ? `<button type="button" class="cl-opt mu-all" data-all aria-expanded="${all}">${esc(all ? t("mudarte.fewer", { n: top }) : t("mudarte.all", { n: ranked.length }))}</button>` : "";
      const out = result.missing.map((m, k) => ({ k, m })).filter((x) => x.m.length);
      el.out.innerHTML = out.length ? `<h3 class="em-h3">${esc(t("mudarte.outTitle"))}</h3><ul class="mu-rules">${out.map((x) =>
        `<li>${esc(cities[x.k].name)}: ${esc(missingText(x.m))}</li>`).join("")}</ul>` : "";
      el.nulls.textContent = picks.map((p) => crit.get(p.id)).filter((c) => c.null_text)
        .map((c) => `${c.name}: ${c.null_text}.`).join(" ");
    }
    if (ours()) panel.updateKey(lens, lens.name);
  }
}
