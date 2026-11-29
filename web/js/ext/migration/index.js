// "Migraciones" / "Migration", on a map whose data has migration.json (Spain; DECISIONS A64, E211, E212).
//
//   lenses migration_internal, migration_abroad, migration_flows in the lens picker (Población / People, after
//     foreign_born): the balance of moves with the rest of Spain and with other countries per 1,000 residents, on
//     one shared scale, and the moves between the chosen province and every other one (came from, went to, net)
//   mode "migracion" (opens and closes with any of the three): the left dock with the three tabs, the direction
//     switch, a select of the 52 provinces, the chosen province's summary and nationality split, its five largest
//     partners as buttons, the colour key on phones, the rule and the credit
//   while the mode is open a click on a province, or on a city's label, chooses that province (it does not open the
//     province or city panel); on the flow lens
//     the chosen province is outlined, its own hexes read «Provincia elegida», and the static layer "migration-arcs"
//     joins it to its eight largest partners with arrows the way people moved
//   URL hash: #lens=migration_flows&prov=42&flujo=salen (prov an INE code, flujo llegan|salen|saldo; anything else
//     reads as Madrid and llegan)
// migration.json loads the first time the panel opens; until then the lenses have their ramps but no domain, and the
// panel says it is loading. A failed load says so, with a retry button; the next open or lens choice retries too. A new
// choice repaints the lens and the arcs once; nothing moves (A18/A26). While the flow lens joins the chosen province to
// a Canarian one (or is one), the minimap gives way to the Canaries' inset, as for the sun lens.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, int } from "../../format.js";
import * as M from "./model.js";

const MODE = "migracion";
const AFTER = "foreign_born";
const GROUP = "people";
const KINDS = ["internal", "abroad", "flows"];
const ID = { internal: "migration_internal", abroad: "migration_abroad", flows: "migration_flows" };
const ARCS_Z = 85; // over the lens and the sites, under the province names (90)

function linePath(pts) {
  const path = new Path2D();
  pts.forEach(([x, y], k) => (k ? path.lineTo(x, y) : path.moveTo(x, y)));
  return path;
}

export function install(app) {
  if (!country().data?.includes("migration")) return;
  const { w } = app;
  const n = w.grid.size;
  const owner = w.raw.owner;
  const states = w.raw.states;
  const names = states.map((s) => s.name);
  const codes = states.map((s) => s.fips);
  const prov = new Map(codes.map((c, i) => [c, i]));

  const lenses = new Map(KINDS.map((k) => [k, {
    id: ID[k], group: app.lensById.get(AFTER)?.group ?? GROUP, name: t(`migration.lens.${k}`), icon: "l-migration",
    emoji: "🔀", format: k === "flows" ? "int" : "float", decimals: k === "flows" ? undefined : 1, signed: k !== "flows",
    scale: "linear", domain: null, higher_is: "neutral", unit: "", source: "ine_migraciones",
    description: t("migration.loading"), ramp: k === "flows" ? M.RAMPS.llegan : M.RAMPS.rate,
    values: new Array(n).fill(null), click_hint: t(k === "flows" ? "migration.click.flows" : "migration.click.rates"),
  }]));
  let after = AFTER;
  for (const lens of lenses.values()) {
    app.addLens(lens, { after });
    after = lens.id;
  }
  const kindOf = (l) => KINDS.find((k) => lenses.get(k) === l) ?? null;
  const flowLens = lenses.get("flows");

  let doc = null, loading = null, failed = false, built = false;
  let kind = "internal";
  let { prov: chosenCode, dir } = M.parseHash({}, codes);
  const chosen = () => prov.get(chosenCode);
  let arcs = []; // the arcs of the current choice (world km); each keeps its Path2D once drawn
  let highlight = null;

  // --- the lenses --------------------------------------------------------------------------------------------------
  function paintRates() {
    for (const k of ["internal", "abroad"]) {
      const lens = lenses.get(k), L = doc.lenses[ID[k]];
      Object.assign(lens, {
        values: L.values, domain: L.domain, unit: L.unit, description: L.description, note: L.note,
        heading: t(`migration.heading.${k}`, { year: doc.year }),
        tip: (i) => M.cellTip(doc, i, k, names, prov, owner[i]),
      });
    }
  }

  function paintFlows() {
    const c = chosen();
    const { scale, domain } = M.flowDomain(doc, c, dir);
    Object.assign(flowLens, {
      values: M.flowValues(doc, owner, c, dir), scale, domain, ramp: M.RAMPS[dir], signed: dir === "saldo",
      unit: t("migration.unit.people"), description: doc.lenses[ID.flows].description, note: doc.lenses[ID.flows].note,
      heading: t(`migration.heading.flows.${dir}`, { name: names[c], year: doc.year }),
      null_label: t("migration.chosen"),
      tip: (i) => M.flowTip(doc, owner[i], c, dir, names),
    });
    const anchor = (p) => { // the province name's anchor (states.json label), in the Canaries' inset for theirs
      const l = app.data.states[p]?.label;
      return l ? [l.x, l.y] : null;
    };
    arcs = M.arcs(doc, c, dir, anchor);
  }

  /** The chosen province's outline on the flow lens, and the minimap out of the Canaries' way when they are in play. */
  function syncMap() {
    const want = app.state.lens === flowLens && doc;
    if (want) {
      highlight = { states: new Set([chosen()]) };
      app.setHighlight(highlight);
    } else if (highlight) {
      if (app.state.highlight === highlight) app.setHighlight(null);
      highlight = null;
    }
    const inset = want && (M.INSET.has(chosenCode) || arcs.some((a) => M.INSET.has(codes[a.p])));
    document.body.classList.toggle("mg-inset", !!inset);
  }

  const setDescriptions = (text) => {
    for (const lens of lenses.values()) lens.description = text;
    if (kindOf(app.state.lens)) app.refreshLens();
  };

  function ready(d) {
    doc = d;
    paintRates();
    paintFlows();
    if (panel.dock) build(panel.dock);
    if (kindOf(app.state.lens)) app.refreshLens();
    syncMap();
    app.invalidate();
  }

  // A failed load is forgotten, so the retry button, the next open or the next lens choice loads again.
  function fail(err) {
    console.error("migration: migration.json could not be loaded", err);
    loading = null;
    failed = true;
    setDescriptions(t("migration.loadError"));
    if (panel.dock) placeholder(panel.dock);
  }

  function load() {
    if (doc) return Promise.resolve();
    if (!loading) {
      if (failed) setDescriptions(t("migration.loading"));
      loading = app.loadData("migration").then((d) => {
        if (!d?.lenses || !d.flows) throw new Error("no lenses or flows");
        return d;
      }).then(ready, fail);
    }
    return loading;
  }

  /** The dock before the data is in: the title and close button, and «loading» or the error with a retry button. */
  function placeholder(dock) {
    built = false;
    const error = failed && !loading;
    dock.innerHTML = `
      ${panelHead(t("migration.mode"), t("migration.close"))}
      <p class="muted mg-state" role="status">${esc(t(error ? "migration.loadError" : "migration.loading"))}</p>
      ${error ? `<button type="button" class="chip mg-retry">${esc(t("migration.retry"))}</button>` : ""}`;
    if (error) {
      dock.querySelector(".mg-retry").onclick = () => {
        load();
        if (!doc) placeholder(dock);
      };
    }
  }

  /** A new province or direction: the flow lens and the arcs again, the panel, the URL. */
  function choose(code, d = dir) {
    if (code === chosenCode && d === dir) return;
    chosenCode = code;
    dir = d;
    if (doc) {
      paintFlows();
      if (app.state.lens === flowLens) app.refreshLens();
      syncMap();
      update();
    }
    app.hash.update();
  }

  const panel = lensPanel(app, [...lenses.values()], {
    mode: MODE, label: t("migration.mode"), pick: () => lenses.get(kind),
    open(dock) {
      built = false;
      load();
      if (doc) build(dock);
      else placeholder(dock);
    },
    close() {
      built = false;
      document.body.classList.remove("mg-inset");
    },
  });

  app.on("lens", (l) => {
    const k = kindOf(l);
    if (k) {
      kind = k;
      load();
      update();
    }
    syncMap();
  });

  const flowOn = () => app.state.lens === flowLens;
  app.hash.register("prov", {
    get: () => (flowOn() ? chosenCode : null),
    set: (v) => v != null && choose(M.parseHash({ prov: v, flujo: dir }, codes).prov),
  });
  app.hash.register("flujo", {
    get: () => (flowOn() ? dir : null),
    set: (v) => v != null && choose(chosenCode, M.parseHash({ prov: chosenCode, flujo: v }, codes).dir),
  });

  // A city's label chooses the province of the hex it stands on: the labels cover much of the map on a phone.
  app.on("mapclick", (ev) => {
    if (app.mode !== MODE || !doc) return false;
    const p = ev.city ? owner[ev.city.cell] : ev.state;
    if (p == null || p < 0) return false;
    choose(codes[p]);
    return true;
  });

  // --- the arcs ------------------------------------------------------------------------------------------------------
  app.registerStaticLayer({
    id: "migration-arcs", z: ARCS_Z,
    visible: () => flowOn() && !!doc && arcs.length > 0,
    sig: () => `${chosenCode}|${dir}`,
    draw(ctx, vp) {
      const px = 1 / vp.s; // km per css px
      ctx.lineJoin = ctx.lineCap = "round";
      for (const pass of ["casing", "line"]) {
        for (const a of arcs) {
          const wpx = M.arcWidth(a.weight);
          ctx.strokeStyle = pass === "casing" ? "rgba(255,250,238,.85)" : "#1d1a18";
          ctx.lineWidth = (pass === "casing" ? wpx + 2.4 : wpx) * px;
          a.path ??= linePath(a.pts);
          ctx.stroke(a.path);
          // the arrowhead at the arrival end, along the last stretch of the arc
          const [x1, y1] = a.pts.at(-1), [x0, y0] = a.pts.at(-3);
          const len = Math.hypot(x1 - x0, y1 - y0) || 1, ux = (x1 - x0) / len, uy = (y1 - y0) / len;
          const head = (4 + wpx * 1.3) * px, half = head * 0.6;
          ctx.beginPath();
          ctx.moveTo(x1 + ux * head * 0.5, y1 + uy * head * 0.5);
          ctx.lineTo(x1 - ux * head * 0.5 - uy * half, y1 - uy * head * 0.5 + ux * half);
          ctx.lineTo(x1 - ux * head * 0.5 + uy * half, y1 - uy * head * 0.5 - ux * half);
          ctx.closePath();
          if (pass === "casing") ctx.stroke();
          else {
            ctx.fillStyle = "#1d1a18";
            ctx.fill();
          }
        }
      }
    },
  });

  // --- the dock ------------------------------------------------------------------------------------------------------
  function build(dock) {
    const tabs = KINDS.map((k) => `<button type="button" class="cl-tab" role="tab" data-k="${k}">${esc(lenses.get(k).name)}</button>`).join("");
    const dirs = M.DIRS.map((d) => `<button type="button" class="cl-tab" data-d="${d}" aria-pressed="false">${esc(t(`migration.dir.${d}`))}</button>`).join("");
    const options = codes.map((c, i) => [c, names[i]]).sort((a, b) => a[1].localeCompare(b[1], country().locale))
      .map(([c, name]) => `<option value="${esc(c)}">${esc(name)}</option>`).join("");
    dock.innerHTML = `
      ${panelHead(t("migration.title", { year: doc.year }), t("migration.close"))}
      <div class="cl-tabs mg-tabs" role="tablist" aria-label="${esc(t("migration.tabs"))}">${tabs}</div>
      <div class="cl-tabs mg-dirs" role="group" aria-label="${esc(t("migration.dirs"))}">${dirs}</div>
      <label class="mg-pick">${esc(t("migration.pick"))} <select>${options}</select></label>
      ${panelKey()}
      <p class="muted mg-unit"></p>
      <p class="cl-sum mg-sum"></p>
      <p class="mg-nat muted"></p>
      <h3 class="mg-top-h"></h3>
      <div class="mg-top"></div>
      <p class="cl-rule muted mg-rule"></p>
      <p class="cl-rule muted mg-note"></p>
      <p class="cl-credit muted">${esc(t("migration.credit", { year: doc.year }))}</p>`;
    built = true;
    dock.querySelector(".mg-tabs").onclick = (e) => {
      const b = e.target.closest("[data-k]");
      if (b) app.setLens(lenses.get(b.dataset.k));
    };
    dock.querySelector(".mg-tabs").onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const next = KINDS[(KINDS.indexOf(kind) + step + KINDS.length) % KINDS.length];
      app.setLens(lenses.get(next));
      dock.querySelector(`.mg-tabs [data-k="${next}"]`)?.focus();
    };
    dock.querySelector(".mg-dirs").onclick = (e) => {
      const b = e.target.closest("[data-d]");
      if (b) choose(chosenCode, b.dataset.d);
    };
    dock.querySelector(".mg-pick select").onchange = (e) => choose(e.target.value);
    dock.querySelector(".mg-top").onclick = (e) => {
      const b = e.target.closest("[data-p]");
      if (b) choose(codes[+b.dataset.p]);
    };
    update();
  }

  function update() {
    const dock = panel.dock;
    if (!dock || !doc || !built) return;
    const c = chosen(), lens = lenses.get(kind), flows = kind === "flows";
    dock.querySelectorAll(".mg-tabs [data-k]").forEach((b) => {
      const on = b.dataset.k === kind;
      b.classList.toggle("on", on);
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    dock.querySelector(".mg-dirs").hidden = !flows;
    dock.querySelectorAll(".mg-dirs [data-d]").forEach((b) => {
      b.classList.toggle("on", b.dataset.d === dir);
      b.setAttribute("aria-pressed", String(b.dataset.d === dir));
    });
    dock.querySelector(".mg-pick select").value = chosenCode;
    panel.updateKey(lens, lens.heading ?? lens.name);
    dock.querySelector(".mg-unit").textContent = lens.unit;
    dock.querySelector(".mg-sum").textContent = M.summary(doc, c, names, kind);
    dock.querySelector(".mg-nat").textContent = M.nationality(doc, c);
    const top = flows ? M.topPartners(doc, c, dir) : [];
    dock.querySelector(".mg-top-h").textContent = flows ? t(`migration.top.${dir}`, { name: names[c] }) : "";
    dock.querySelector(".mg-top-h").hidden = !flows;
    dock.querySelector(".mg-top").innerHTML = top.map(({ p, value }) =>
      `<button type="button" class="mg-row" data-p="${p}"><span>${esc(names[p])}</span><b>${esc(dir === "saldo" ? M.signed(value) : int(value))}</b></button>`).join("");
    // The note is in the legend; on a phone the sheet covers the legend, so there the panel shows it (CSS).
    dock.querySelector(".mg-rule").textContent = lens.description;
    dock.querySelector(".mg-note").textContent = lens.note ?? "";
  }
}
