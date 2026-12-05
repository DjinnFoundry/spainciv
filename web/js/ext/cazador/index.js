// «Cazador y presa» / "Hunter and prey", on a map whose data has cazador_presa.json (Spain; DECISIONS A166,
// E445-E447).
//
//   mode "cazador" (app/lensPanel.js): the left dock, opened by any of its six lenses: the three harvest lenses
//     (caza_conejo, caza_corzo, caza_jabali: animals hunted per 100 km² of the province, Anuario de Estadística
//     Forestal 2024) and three presence lenses of its own (conejo_atlas, corzo_atlas, jabali_atlas: the share of each
//     hex in the 2007 atlas's UTM squares), which are not in the picker: the panel's buttons put them on without a
//     quick slot, as the advisors do. The lynx and wolf lenses of lenses.json (EEA squares, 2013-2018) have buttons
//     too but never open it (`keeps`): a game request or an advisor puts the wolf on in a mode of its own. Two pairs,
//     lynx → rabbit and wolf → roe deer and wild boar, each with its line, its buttons, how many of the predator's
//     hexes have the prey in the atlas (model.js overlap) and where most of the prey is hunted; a fold with the
//     quotes, the exact figures, the province table and the sources. On phones the dock is the bottom sheet, with the
//     lens's colour key (panelKey).
//   URL hash: #lens=conejo_atlas (or any of the six) opens the panel on that lens.
//   A line and a button point to the lens of accidents with animals (ext/choques) when the map has it; the button leaves the panel.
// cazador_presa.json (and the wolf's values, a lazy lens) loads the first time the panel opens; the atlas lenses then
// repaint once with refreshLens(), so
// A18 / A26 stay intact. Predator and prey stay separate lenses on their own grids and periods, never merged.
import { country } from "../../app/country.js";
import { retrying } from "../../app/data.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { lang, t } from "../../i18n.js";
import { approxPct } from "../../approx.js";
import { esc, int, pct } from "../../format.js";
import * as M from "./model.js";

const FILE = "cazador_presa";
const MODE = "cazador";
const CRASHES = "choques_animales"; // the lens of accidents with animals (ext/choques), which the panel points to
const SOURCE = "bdn_ieet"; // the atlas lenses' source (the harvest lenses cite miteco_caza in lenses.json)
const PREDATORS = ["lynx", "wolf"];
const EMOJI = { conejo: "🐇", corzo: "🦌", jabali: "🐗" };
const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  const [lynx, wolf] = PREDATORS.map((id) => app.lensById.get(id));
  const hunt = Object.fromEntries(M.SPECIES.map((sp) => [sp, app.lensById.get(`caza_${sp}`)]));
  if (!lynx || !wolf || M.SPECIES.some((sp) => !hunt[sp])) return;
  const owner = app.w.raw.owner;
  const names = app.w.raw.states.map((s) => s.name);
  // Each atlas lens has the lynx lens's unit and scale, and the colours of its species' harvest lens.
  const atlas = Object.fromEntries(M.SPECIES.map((sp) => [sp, {
    id: `${sp}_atlas`, group: lynx.group, name: t(`cazador.atlas.${sp}`), emoji: EMOJI[sp], source: SOURCE,
    format: "pct", decimals: 0, unit: lynx.unit, unit_in_value: true, scale: "linear", domain: [0, 1], bounded: true,
    scale_text: lynx.scale_text, national_unit: lynx.national_unit, higher_is: "neutral", ramp: hunt[sp].ramp,
    description: t("cazador.loading"), null_label: t("cazador.loading"), values: new Array(owner.length).fill(null),
  }]));
  const lenses = [...M.SPECIES.map((sp) => hunt[sp]), ...M.SPECIES.map((sp) => atlas[sp])];
  const shown = [lynx, wolf, ...lenses]; // every lens with a button in the panel
  const isAtlas = (l) => M.SPECIES.some((sp) => atlas[sp] === l);

  let doc = null, token = 0, overlaps = null;
  // A failed load is asked again on the next open.
  const load = retrying(() => Promise.all([app.loadData(FILE).catch(() => null), app.lensValues([lynx, wolf])])
    .then(([d, values]) => {
      if (!d?.atlas || !d.harvest?.provinces || d.harvest.provinces.length !== names.length || values.some((v) => !v)) return null;
      doc = d;
      // pred → [{sp, predator, both, land, prey}] in the order of the pair's prey (model.js overlap)
      overlaps = Object.fromEntries(doc.pairs.map((p) => [p.predator,
        p.prey.map((sp) => ({ sp, ...M.overlap(values[PREDATORS.indexOf(p.predator)], doc, sp, owner) }))]));
      for (const sp of M.SPECIES) {
        const { values: shares, national } = M.atlasValues(doc, sp, owner);
        Object.assign(atlas[sp], { values: shares, description: doc.atlas[sp].description, note: doc.atlas[sp].note,
          null_label: undefined, ...(national == null ? {} : { national, national_basis: "hexes" }) });
      }
      if (isAtlas(app.state.lens)) app.refreshLens();
      return doc;
    }));

  const panel = lensPanel(app, lenses, {
    mode: MODE, label: t("cazador.title"), keeps: [lynx, wolf],
    open(dock) {
      dock.innerHTML = `${panelHead(t("cazador.title"), t("cazador.close"))}<p class="muted">${esc(t("cazador.loading"))}</p>`;
      const my = ++token;
      load().then((d) => {
        if (my !== token || !panel.dock) return;
        if (!d) {
          dock.innerHTML = `${panelHead(t("cazador.title"), t("cazador.close"))}<p class="muted">${esc(t("cazador.loadError"))}</p>`;
          return;
        }
        render(dock);
      });
    },
    close() { token++; },
  });

  // A button puts its lens on. It takes no quick slot: the panel is a mode, and a mode's lenses are never remembered
  // (main.js setLens); the atlas lenses are not in the picker either.
  const btn = (l, label) => `<button type="button" class="tl-btn" data-lens="${esc(l.id)}">${esc(label)}</button>`;
  const prey = (sp) => `${btn(atlas[sp], t(`cazador.atlas.${sp}`))}${btn(hunt[sp], t(`cazador.hunt.${sp}`))}`;

  function render(dock) {
    const crashes = app.lensById.get(CRASHES); // ext/choques's lens, added after this extension installs
    const pairs = Object.fromEntries(doc.pairs.map((p) => [p.predator, p]));
    const l = lang();
    const lines = (sps) => sps.map((sp) => `<p class="cz-top">${esc(M.topLine(doc, sp, names, l))}</p>`).join("");
    const cite = (p) => `<a href="${esc(p.cite.url)}" target="_blank" rel="noopener">${esc(p.cite.title)}</a>, ${esc(t("cazador.page", { page: p.cite.page }))}`;
    const quote = (p) => `<p class="tl-note">${esc(t("cazador.quoted"))} «${esc(p.quote)}»<br><span class="muted">${cite(p)}</span></p>`;
    const words = (pred, o) => ({ pred: t(`cazador.word.${pred}`), prey: t(`cazador.word.${o.sp}`) });
    const near = (pred) => overlaps[pred].map((o) => `<p class="cz-top">${esc(t("cazador.overlap",
      { ...words(pred, o), pct: approxPct(o.both / o.predator, l) }))} ${esc(t("cazador.overlapAll",
      { pct: approxPct(o.prey / o.land, l) }))}</p>`).join("");
    const exact = PREDATORS.flatMap((pred) => overlaps[pred].map((o) => `<p class="tl-note muted">${esc(capital(t("cazador.overlapExact",
      { ...words(pred, o), both: int(o.both), n: int(o.predator), share: pct(o.both / o.predator), preyN: int(o.prey),
        land: int(o.land), shareAll: pct(o.prey / o.land) })))}</p>`)).join("");
    const { rows, missing } = M.foldRows(doc, names, country().locale);
    const spain = doc.harvest.spain.hunted;
    const head = ["province", "km2", ...M.TABLE].map((c) => `<th scope="col">${esc(t(`cazador.col.${c}`))}</th>`).join("");
    const body = rows.map(({ name, row }) => `<tr><th scope="row">${esc(name)}</th><td>${int(row.km2)}</td>${
      M.TABLE.map((sp) => `<td>${esc(M.cell(row[sp]))}</td>`).join("")}</tr>`).join("");
    const total = `<tr class="cz-spain"><th scope="row">${esc(t("cazador.spain"))}</th><td></td>${
      M.TABLE.map((sp) => `<td>${esc(M.cell(spain[sp]))}</td>`).join("")}</tr>`;
    dock.innerHTML = `
      ${panelHead(t("cazador.title"), t("cazador.close"))}
      <p class="muted">${esc(t("cazador.intro"))}</p>
      ${panelKey()}
      <h3 class="tl-h3">${esc(t("cazador.pair.lynx"))}</h3>
      <p>${esc(pairs.lynx.line)} <span class="muted cz-cite">${cite(pairs.lynx)}</span></p>
      <div class="cz-btns">${btn(lynx, t("cazador.btn.lynx"))}${prey("conejo")}</div>
      ${near("lynx")}
      ${lines(pairs.lynx.prey)}
      <h3 class="tl-h3">${esc(t("cazador.pair.wolf"))}</h3>
      <p>${esc(pairs.wolf.line)} <span class="muted cz-cite">${cite(pairs.wolf)}</span></p>
      <div class="cz-btns">${btn(wolf, t("cazador.btn.wolf"))}${pairs.wolf.prey.map(prey).join("")}</div>
      ${near("wolf")}
      ${lines(pairs.wolf.prey)}
      <p class="tl-note muted">${esc(t("cazador.caveat"))}</p>
      ${crashes ? `<p class="tl-note">${esc(t("cazador.crashes"))}</p><div class="cz-btns">${btn(crashes, crashes.name)}</div>` : ""}
      <details class="cz-exact"><summary>${esc(t("cazador.exact"))}</summary>
        ${quote(pairs.lynx)}
        ${quote(pairs.wolf)}
        <p class="tl-note muted">${esc(t("cazador.overlapHow"))}</p>
        ${exact}
        <p class="tl-note">${esc(t("cazador.table", { label: doc.harvest.label }))}</p>
        <div class="cz-scroll"><table class="cz-table"><thead><tr>${head}</tr></thead><tbody>${body}${total}</tbody></table></div>
        <p class="tl-note muted">${esc(t("cazador.blank", { names: missing.join(", ") }))}</p>
        <p class="tl-note muted">${esc(M.releasedLine(doc))}</p>
        <p class="tl-note muted">${esc(t("cazador.header", { header: doc.harvest.header }))}</p>
        <p class="tl-note muted">${esc(t("cazador.quoted"))} ${esc(t("cazador.method", { quote: doc.harvest.method.quote, page: doc.harvest.method.page }))}</p>
        <p class="tl-note muted">${esc(t("cazador.source", { label: doc.harvest.label }))}</p>
      </details>`;
    dock.querySelectorAll("[data-lens]").forEach((b) => (b.onclick = () => {
      const target = b.dataset.lens === CRASHES ? crashes : shown.find((x) => x.id === b.dataset.lens);
      app.setLens(target);
    }));
    update();
  }

  // The pressed button and the phone's colour key follow the lens.
  function update() {
    const l = app.state.lens;
    panel.dock?.querySelectorAll("[data-lens]").forEach((b) => b.setAttribute("aria-pressed", String(l?.id === b.dataset.lens)));
    if (doc && shown.includes(l)) panel.updateKey(l, l.name);
  }
  app.on("lens", (l) => { if (shown.includes(l)) update(); });
}
