// First names, on a map whose data has nombres_bebes.json and nombres_decadas.json (Spain;
// pipeline/build/spain_nombres.py, DECISIONS A248, A249, E548-E550).
//
//   lenses "nombre_bebes" (each community's most given name to the babies of a year and sex) and "nombre_decada" (each
//     province of birth's most frequent name of the people living in Spain born in a period, by sex), group Población,
//     from lenses.json on their default views (the latest year's boys, the 2010s' men)
//   mode "nombres" (app/lensPanel.js: opens and closes with either lens): the left dock «Modas de nombres» with three
//     tabs, «Bebés» (sex, year with previous, next and play, playback.js), «Por década» (sex, period) and «¿De qué
//     década?» (quiz.js); for the two lenses, the colour key on phones, one sentence with one rounded figure, Spain's
//     first names, the communities or provinces ranked by their first name's share (hover lights one, a click flies
//     to it and shows its list) and a fold with the exact figures; and the search «Sigue un nombre» (model.trajectory)
//   URL hash: #lens=nombre_bebes&nombres=2025-f, #lens=nombre_decada&nombres=1970-f, #nombres=decada (the game); the
//     default views are left out
// Both files load the first time the panel opens. A view replaces the lens's values, categories, ramp, domain and
// heading and repaints with refreshLens() only, so A18 and A26 stay intact; closing the panel puts lenses.json's
// default views back, which is what the lens picker shows. While the game is open the lens on screen goes blank, so the
// map gives no clue and its key does not speak of another view. The period texts and the decade headings come from
// nombres_decadas.json, written by the same code as the lens. The rules live in model.js and quiz.js.
import { country } from "../../app/country.js";
import { flyToCells } from "../../app/flyToCells.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { copyText } from "../../app/share.js";
import { dayNumber } from "../../day.js";
import { approx } from "../../approx.js";
import { esc, fixed, int, pct } from "../../format.js";
import { loadSaved, save } from "../../gameStore.js";
import { lang, t } from "../../i18n.js";
import { playOrder } from "../avisos/model.js";
import { bindPlayControl, player as makePlayer, playControl, syncPlayControl } from "../playback.js";
import * as M from "./model.js";
import * as Q from "./quiz.js";

const MODE = "nombres";
const KEY = "nombres";
const FILES = { baby: "nombres_bebes", decade: "nombres_decadas" };
const PLAY_MS = 1200; // one year a step while play runs at ×1
const FLY_SCALE = 1.2; // css px per km at most when a province flies into view
const CSS_ID = "nombres-css";

function injectCss() {
  if (!globalThis.document?.head || document.getElementById(CSS_ID)) return;
  const l = document.createElement("link");
  l.id = CSS_ID;
  l.rel = "stylesheet";
  l.href = new URL("../../../css/nombres.css", import.meta.url).href;
  document.head.appendChild(l);
}

export function install(app) {
  const lensB = app.lensById.get(M.BABY), lensD = app.lensById.get(M.DECADE);
  if (!Object.values(FILES).every((f) => country().data?.includes(f)) || !lensB || !lensD) return;
  injectCss();
  const ours = (l) => l === lensB || l === lensD;
  const owner = app.w.raw.owner, states = app.w.raw.states;
  const provOf = M.provinceOfCell(owner, states);
  const provName = Object.fromEntries(states.map((s) => [s.fips, s.name]));
  const ownerOf = Object.fromEntries(states.map((s, o) => [s.fips, o]));
  const cellsOf = states.map(() => []);
  owner.forEach((o, c) => o >= 0 && cellsOf[o]?.push(c));
  const FIELDS = ["values", "categories", "ramp", "domain", "heading", "description", "null_label"];
  const base = new Map([lensB, lensD].map((l) => [l, Object.fromEntries(FIELDS.map((k) => [k, l[k]]))]));

  let babies = null, decades = null, commOf = {}, commName = {};
  let keyB = null, keyD = M.decadeDefault(); // the views shown
  let tab = "map"; // "map" (the lens's own controls) or "quiz"
  let picked = null; // a community (babies) or province (decades) whose list shows
  let wanted = null; // a hash value that came before the files
  let el = {}, mark = null, token = 0;
  let round = null, guesses = [], record = null, played = null; // the game

  const isDefault = (l) => (l === lensB ? keyB === M.babyDefault(babies) : keyD === M.decadeDefault());

  // --- the lenses ----------------------------------------------------------------------------------------------------
  const listText = (top, permille = false) => top.map(([n, c, p]) =>
    permille ? `${n} ${fixed(p, 1)}\u00a0‰` : c == null ? n : `${n} ${int(c)}`).join(", ");

  lensB.tip = (i) => {
    const code = provOf[i];
    if (!babies || !code || tab === "quiz") return null;
    const comm = commOf[code], tip = M.babyTip(babies, keyB, comm);
    if (tip.listMissing) return null;
    const { unit, sex } = M.splitView(keyB);
    const lines = [t("nombres.tip.baby", { place: commName[comm], year: unit, list: listText(tip.top) })];
    if (tip.tie) lines.push(t("nombres.tip.tie", { names: tip.leader.join(", ") }));
    else if (tip.oneIn) lines.push(t(`nombres.tip.oneIn.${sex}`, { name: tip.leader[0], n: int(tip.oneIn) }));
    else if (tip.totalMissing) lines.push(t("nombres.tip.noTotal"));
    return lines;
  };
  lensD.tip = (i) => {
    const code = provOf[i];
    const list = decades && code && tab !== "quiz" ? M.provinceList(decades, keyD, code) : null;
    return list ? t(`nombres.tip.decade.${M.splitView(keyD).sex}`, { place: provName[code], list: listText(list.top.slice(0, 3), true) }) : null;
  };

  const sexWord = (sex) => t(`nombres.sex.baby.${sex}`);
  const periodLabel = (id, which = "label") => M.period(decades, id)?.[which] ?? id;
  // the blank view while the game is open: no value, no swatch, a key that names the game
  const QUIZ_CATS = [{ name: "", color: "#000000" }, { name: "", color: "#000000" }];

  function paint(l) {
    const b = base.get(l);
    if (tab === "quiz" && app.state.lens === l) {
      Object.assign(l, { values: provOf.map(() => null), categories: QUIZ_CATS, ramp: QUIZ_CATS.map((c) => c.color), domain: [0, 1],
        heading: t("nombres.quiz.mapHeading"), description: t("nombres.quiz.mapDescription"), null_label: t("nombres.quiz.mapHeading") });
    } else if (l === lensB) {
      if (!babies || isDefault(l)) Object.assign(l, b);
      else {
        const v = M.babyView(babies, keyB, provOf, commOf), { unit, sex } = M.splitView(keyB);
        Object.assign(l, { values: v.values, categories: v.categories, ramp: v.categories.map((c) => c.color),
          domain: [0, v.categories.length - 1], heading: t("nombres.heading.baby", { sex: sexWord(sex), year: unit }) });
      }
    } else if (!decades || isDefault(l)) Object.assign(l, b);
    else {
      const v = M.decadeView(decades, keyD, provOf);
      Object.assign(l, { values: v.values, categories: v.categories, ramp: v.categories.map((c) => c.color),
        domain: [0, v.categories.length - 1], heading: v.heading });
    }
    if (app.state.lens === l) app.refreshLens();
  }

  /** Show a view of a lens; `hash` puts it in the URL. */
  function show(l, key, { keepPlay = false, hash = true } = {}) {
    if (!keepPlay) stop();
    if (l === lensB) keyB = key;
    else keyD = key;
    const fromQuiz = tab === "quiz";
    tab = "map";
    picked = null;
    unmark();
    if (fromQuiz) paint(l === lensB ? lensD : lensB); // the game had blanked the lens on screen
    paint(l);
    if (app.state.lens !== l) app.setLens(l);
    render();
    if (hash) app.hash.update();
  }

  // --- the panel -----------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("nombres.panel"), t("nombres.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, [lensB, lensD], {
    mode: MODE, label: t("nombres.panel"),
    open(dock) {
      message(dock, "nombres.loading");
      load(++token);
    },
    close() {
      token++;
      stop();
      unmark();
      el = {};
      wanted = null;
      tab = "map";
      picked = null;
      if (babies) {
        keyB = M.babyDefault(babies);
        keyD = M.decadeDefault();
        paint(lensB); // the default views again: the picker shows the lenses as lenses.json has them
        paint(lensD);
      }
    },
  });
  app.on("lens", (l) => {
    if (!ours(l) || !panel.dock) return;
    picked = null;
    if (tab === "quiz") { paint(lensB); paint(lensD); } // the game keeps whichever of the two is on screen blank
    render();
  });

  async function load(my) {
    const [b, d, vb, vd] = await Promise.all([babies || app.loadData(FILES.baby).catch(() => null),
      decades || app.loadData(FILES.decade).catch(() => null),
      base.get(lensB).values ?? app.lensValues(lensB), base.get(lensD).values ?? app.lensValues(lensD)]);
    if (my !== token) return;
    if (!b?.views || !d?.views || !vb || !vd) return message(panel.dock, "nombres.loadError");
    base.get(lensB).values = vb;
    base.get(lensD).values = vd;
    if (!babies) {
      babies = b;
      decades = d;
      commOf = M.communityOf(babies);
      commName = babies.community_names;
      keyB = M.babyDefault(babies);
      record = Q.normalize(loadSaved(Q.STORE), decades);
    }
    build();
    const w = wanted;
    wanted = null;
    if (w != null) apply(w);
    else render();
  }

  /** A hash value: the game, or a view of the lens the link names (the year view when it names none). */
  function apply(v) {
    if (v === M.QUIZ) return openQuiz();
    const linked = app.hash.value("lens");
    const l = linked === M.DECADE || (linked == null && !babies.views[v] && decades.views[v]) ? lensD : lensB;
    const doc = l === lensB ? babies : decades;
    if (!doc.views[v]) return render();
    show(l, v, { hash: false });
  }

  app.hash.register(KEY, {
    get() {
      if (!panel.dock) return null;
      if (!babies) return wanted;
      if (tab === "quiz") return M.QUIZ;
      const l = app.state.lens;
      return ours(l) && !isDefault(l) ? (l === lensB ? keyB : keyD) : null;
    },
    set(v) {
      const l = app.hash.value("lens");
      if (l != null && l !== M.BABY && l !== M.DECADE) return;
      if (v == null) { // Back to a link without the key: the default view of the lens on screen
        if (!babies || !panel.dock) return;
        if (tab === "quiz") { tab = "map"; paint(lensB); paint(lensD); render(); }
        const on = app.state.lens;
        if (ours(on) && !isDefault(on)) show(on, on === lensB ? M.babyDefault(babies) : M.decadeDefault(), { hash: false });
        return;
      }
      if (app.mode !== MODE) app.setMode(MODE);
      if (babies) apply(v);
      else wanted = v;
    },
  });

  // --- play: one year a step from the one after this to the last --------------------------------------------------
  const player = makePlayer({
    ms: PLAY_MS,
    step: (y) => show(lensB, M.viewKey(y, M.splitView(keyB).sex), { keepPlay: true, hash: false }),
    sync(on) {
      if (!on && babies) app.hash.update();
      render();
    },
  });
  function start() {
    if (!babies || player.on) return;
    const steps = playOrder(babies.years, +M.splitView(keyB).unit);
    player.start({ next: () => steps.shift() ?? null, last: () => !steps.length });
  }
  const stop = player.stop;

  // --- a province or community on the map -------------------------------------------------------------------------
  function unmark() {
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
  }
  // a community code (two digits, the babies) lights all its provinces; a province code its own
  const cellsFor = (code, isComm) => (isComm ? babies.community_provinces[code] ?? [] : [code])
    .flatMap((p) => cellsOf[ownerOf[p]] ?? []);
  function ring(code, isComm) {
    mark = { cells: new Set(cellsFor(code, isComm)) };
    app.setHighlight(mark);
  }
  function pick(code, isComm) {
    picked = code;
    mark = flyToCells(app, cellsFor(code, isComm), FLY_SCALE);
    render();
  }
  function hoverable(node) {
    const at = (e) => e.target.closest?.("[data-code]");
    node.onpointerover = node.onfocusin = (e) => { const b = at(e); if (b) ring(b.dataset.code, b.dataset.comm === "1"); };
    node.onpointerleave = () => unmark();
    node.onclick = (e) => { const b = at(e); if (b) pick(b.dataset.code, b.dataset.comm === "1"); };
  }

  // --- the dock: built once per opening, then updated in place -----------------------------------------------------
  function build() {
    const dock = panel.dock;
    if (!dock) return;
    const years = babies.years.map((y) => `<option value="${y}">${y}${babies.status[y] === "provisional" ? ` (${esc(t("nombres.provisional"))})` : ""}</option>`).join("");
    const periods = decades.periods.map((p) => `<option value="${p.id}">${esc(periodLabel(p.id))}</option>`).join("");
    const tabs = ["baby", "decade", "quiz"].map((k) => `<button type="button" class="wk-btn" data-tab="${k}" aria-pressed="false">${esc(t(`nombres.tab.${k}`))}</button>`).join("");
    const sexes = (adult) => M.SEXES.map((s) => `<button type="button" class="wk-btn" data-sex="${s}" aria-pressed="false">${esc(t(`nombres.sexButton.${adult ? "adult" : "baby"}.${s}`))}</button>`).join("");
    const names = M.suggestions(babies, decades).map((s) => `<option value="${esc(s)}"></option>`).join("");
    dock.innerHTML = `
      ${panelHead(t("nombres.panel"), t("nombres.close"))}
      <div class="wk-jumps nb-tabs" role="group" aria-label="${esc(t("nombres.tabs"))}" data-tabs>${tabs}</div>
      <div data-map>
        <div class="wk-steps av-ctl" data-baby-ctl>
          <span class="wk-jumps" role="group" aria-label="${esc(t("nombres.sex"))}" data-sexes-b>${sexes(false)}</span>
          <button type="button" class="icon-btn" data-step="-1" aria-label="${esc(t("nombres.prev"))}" title="${esc(t("nombres.prev"))}">◀</button>
          <label class="wk-year"><span class="sr-only">${esc(t("nombres.pickYear"))}</span><select data-year aria-label="${esc(t("nombres.pickYear"))}">${years}</select></label>
          <button type="button" class="icon-btn" data-step="1" aria-label="${esc(t("nombres.next"))}" title="${esc(t("nombres.next"))}">▶</button>
          ${playControl({ cls: "wk-btn", title: t("nombres.playTitle") })}
        </div>
        <div class="wk-steps av-ctl" data-decade-ctl>
          <span class="wk-jumps" role="group" aria-label="${esc(t("nombres.sex"))}" data-sexes-d>${sexes(true)}</span>
          <label class="wk-year"><span class="sr-only">${esc(t("nombres.pickPeriod"))}</span><select data-period aria-label="${esc(t("nombres.pickPeriod"))}">${periods}</select></label>
        </div>
        ${panelKey()}
        <p data-prose></p>
        <p class="muted" data-spain></p>
        <p class="muted" data-abroad></p>
        <div data-list></div>
        <h3 class="wk-h3" data-rank-h></h3>
        <ol class="wk-list" data-rank></ol>
        <p class="muted wk-note" data-small></p>
        <details class="mu-details"><summary>${esc(t("nombres.exact"))}</summary><div data-exact></div></details>
        <form class="ap-search nb-follow" role="search">
          <label for="nb-input">${esc(t("nombres.follow"))}</label>
          <div class="ap-row"><input id="nb-input" type="search" list="nb-names" autocomplete="off" spellcheck="false"
            maxlength="${M.MAX_LENGTH}" placeholder="${esc(t("nombres.placeholder"))}">
          <button type="submit" class="wk-btn">${esc(t("nombres.show"))}</button></div>
          <datalist id="nb-names">${names}</datalist>
        </form>
        <div data-follow></div>
        <p class="wk-note muted" data-note></p>
      </div>
      <div data-quiz hidden></div>
      <p class="wk-note muted" data-source></p>`;
    const q = (s) => dock.querySelector(s);
    el = { tabs: q("[data-tabs]"), map: q("[data-map]"), quiz: q("[data-quiz]"), babyCtl: q("[data-baby-ctl]"),
      decadeCtl: q("[data-decade-ctl]"), sexesB: q("[data-sexes-b]"), sexesD: q("[data-sexes-d]"), year: q("[data-year]"),
      period: q("[data-period]"), prev: q('[data-step="-1"]'), next: q('[data-step="1"]'), prose: q("[data-prose]"),
      spain: q("[data-spain]"), abroad: q("[data-abroad]"), list: q("[data-list]"), rankH: q("[data-rank-h]"),
      rank: q("[data-rank]"), small: q("[data-small]"), exact: q("[data-exact]"), form: q(".nb-follow"), input: q("#nb-input"),
      follow: q("[data-follow]"), note: q("[data-note]"), source: q("[data-source]") };
    el.tabs.onclick = (e) => {
      const b = e.target.closest?.("[data-tab]");
      if (!b) return;
      if (b.dataset.tab === "quiz") return openQuiz();
      show(b.dataset.tab === "baby" ? lensB : lensD, b.dataset.tab === "baby" ? keyB : keyD);
    };
    const sexClick = (l) => (e) => {
      const b = e.target.closest?.("[data-sex]");
      if (!b) return;
      const k = l === lensB ? keyB : keyD;
      show(l, M.viewKey(M.splitView(k).unit, b.dataset.sex));
    };
    el.sexesB.onclick = sexClick(lensB);
    el.sexesD.onclick = sexClick(lensD);
    el.year.onchange = () => show(lensB, M.viewKey(el.year.value, M.splitView(keyB).sex));
    el.period.onchange = () => show(lensD, M.viewKey(el.period.value, M.splitView(keyD).sex));
    const stepYear = (d) => {
      const ys = babies.years, k = ys.indexOf(+M.splitView(keyB).unit) + d;
      if (k >= 0 && k < ys.length) show(lensB, M.viewKey(ys[k], M.splitView(keyB).sex));
    };
    el.prev.onclick = () => stepYear(-1);
    el.next.onclick = () => stepYear(1);
    bindPlayControl(dock, { toggle: () => (player.on ? stop() : start()) });
    hoverable(el.rank);
    el.form.onsubmit = (e) => {
      e.preventDefault();
      follow(M.parseName(el.input.value));
    };
    el.input.onchange = () => { const s = M.parseName(el.input.value); if (s) follow(s); };
  }

  // --- render --------------------------------------------------------------------------------------------------------
  const currentLens = () => (app.state.lens === lensD ? lensD : lensB);

  function render() {
    if (!babies || !el.tabs) return;
    const l = currentLens(), isB = l === lensB;
    const which = tab === "quiz" ? "quiz" : isB ? "baby" : "decade";
    el.tabs.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tab === which)));
    el.map.hidden = tab === "quiz";
    el.quiz.hidden = tab !== "quiz";
    el.source.textContent = t(isB && tab !== "quiz" ? "nombres.source.baby" : "nombres.source.decade",
      { first: babies.years[0], last: babies.years.at(-1), date: longDay(decades.date) });
    if (tab === "quiz") return renderQuiz();
    el.babyCtl.hidden = !isB;
    el.decadeCtl.hidden = isB;
    const { unit, sex } = M.splitView(isB ? keyB : keyD);
    (isB ? el.sexesB : el.sexesD).querySelectorAll("[data-sex]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.sex === sex)));
    if (isB) {
      el.year.value = unit;
      el.prev.disabled = +unit === babies.years[0];
      el.next.disabled = +unit === babies.years.at(-1);
      syncPlayControl(panel.dock, player.on, t("nombres.play"));
      renderBaby(unit, sex);
    } else {
      el.period.value = unit;
      renderDecade(unit, sex);
    }
    if (app.state.lens === l) panel.updateKey(l, l.heading || l.name);
  }

  const longDay = (iso) => new Intl.DateTimeFormat(country().locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(iso + "T00:00:00Z"));
  const listItems = (top, permille) => `<ol class="nb-names">${top.map(([n, c, p]) =>
    `<li><b>${esc(n)}</b> <span class="muted">${esc(permille ? `${fixed(p, 1)}\u00a0‰` : c == null ? t("nombres.noCount") : int(c))}</span></li>`).join("")}</ol>`;

  const smallMark = (r) => (r.small ? ` <span class="muted" aria-label="${esc(t("nombres.smallLabel"))}">*</span>` : "");

  function renderBaby(year, sex) {
    const provisional = babies.status[year] === "provisional";
    const s = M.babySentence(babies, keyB, commName, lang());
    el.prose.textContent = s ? t(`nombres.sentence.baby.${sex}`, s) : "";
    const spain = M.spainList(babies, keyB), lead = M.leaderOf(spain);
    el.spain.textContent = t(`nombres.spain.baby.${sex}`, { year, names: lead.names.join(", "), share: pct(lead.share, 1) })
      + (provisional ? ` ${t("nombres.provisionalNote")}` : "");
    el.abroad.hidden = true;
    const rows = M.communityRanking(babies, keyB, commName);
    el.rankH.textContent = t("nombres.rank.baby");
    el.rank.innerHTML = rows.map((r) => `<li><button type="button" class="wk-row" data-code="${r.code}" data-comm="1" aria-pressed="${r.code === picked}">
      <span class="wk-name">${esc(r.name)}${smallMark(r)}</span><span class="wk-val">${esc(r.leader ? r.leader.join(", ") : t("nombres.noList"))}${r.share == null ? "" : ` · ${esc(pct(r.share, 1))}`}</span></button></li>`).join("");
    el.small.textContent = rows.some((r) => r.small) ? t("nombres.small.baby", { n: int(M.MIN_BIRTHS) }) : "";
    const pickedList = picked && M.communityList(babies, keyB, picked);
    el.list.innerHTML = picked ? `<h3 class="wk-h3">${esc(t("nombres.listOf", { place: commName[picked], period: year }))}</h3>${
      pickedList ? listItems(pickedList.top) : `<p>${esc(t("nombres.noList"))}</p>`}` : "";
    const errata = babies.errata.filter((e) => String(e.year) === year && e.sex === sex);
    el.exact.innerHTML = `<p class="muted wk-note">${esc(t("nombres.exactSpain", { year }))}</p>${listItems(spain.top.slice(0, 10))}
      <p class="muted wk-note">${esc(t("nombres.births", { n: int(spain.total) }))}</p>
      ${errata.length ? `<ul class="cv-list muted wk-note">${errata.map((e) => `<li>${esc(t(`nombres.errata.${e.what}`, { place: commName[e.community], published: typeof e.published === "number" ? int(e.published) : e.published }))}</li>`).join("")}</ul>` : ""}`;
    el.note.textContent = t("nombres.note.baby");
  }

  function renderDecade(pid, sex) {
    const s = M.decadeSentence(decades, keyD, provName, lang());
    el.prose.textContent = s ? t(`nombres.sentence.decade.${sex}`, s) : "";
    const spain = M.spainPeriod(decades, keyD), abroad = M.abroadPeriod(decades, keyD), when = periodLabel(pid, "when");
    el.spain.textContent = t(`nombres.spain.decade.${sex}`, { when, names: M.provinceLeader(spain).join(", "),
      permille: fixed(spain.top[0][2], 1) });
    el.abroad.hidden = false;
    el.abroad.textContent = t(`nombres.abroad.${sex}`, { names: M.provinceLeader(abroad).join(", "), permille: fixed(abroad.top[0][2], 1),
      share: pct(abroad.cohort / spain.cohort, 0), when });
    const rows = M.provinceRanking(decades, keyD, provName);
    el.rankH.textContent = t("nombres.rank.decade");
    el.rank.innerHTML = rows.map((r) => `<li><button type="button" class="wk-row" data-code="${r.code}" aria-pressed="${r.code === picked}">
      <span class="wk-name">${esc(r.name)}${smallMark(r)}</span><span class="wk-val">${esc(r.leader.join(", "))} · ${esc(fixed(r.permille, 1))}\u00a0‰</span></button></li>`).join("");
    el.small.textContent = rows.some((r) => r.small) ? t("nombres.small.decade", { n: int(M.MIN_COHORT) }) : "";
    const list = picked && M.provinceList(decades, keyD, picked);
    el.list.innerHTML = list ? `<h3 class="wk-h3">${esc(t("nombres.listOf", { place: provName[picked], period: periodLabel(pid) }))}</h3>${listItems(list.top, true)}` : "";
    el.exact.innerHTML = `<p class="muted wk-note">${esc(t("nombres.exactPeriod", { when, n: approx(spain.cohort, lang(), { feminine: true }) }))}</p>
      ${listItems(spain.top.slice(0, 20), true)}`;
    el.note.textContent = t("nombres.note.decade");
  }

  // --- «Sigue un nombre» -----------------------------------------------------------------------------------------------
  function follow(name) {
    if (!name || !el.follow) return;
    const tr = M.trajectory(babies, decades, name);
    const sexes = Object.keys(tr);
    const ine = `<a href="${esc(M.INE_APP)}" target="_blank" rel="noopener">${esc(t("nombres.ine"))}</a>`;
    if (!sexes.length) {
      el.follow.innerHTML = `<h3 class="wk-h3">${esc(name)}</h3><p>${esc(t("nombres.notListed"))}</p><p class="ap-link">${ine}</p>`;
      return;
    }
    el.follow.innerHTML = `<h3 class="wk-h3">${esc(name)}</h3>${sexes.map((sex) => {
      const x = tr[sex];
      const years = x.years.length ? `<p>${esc(t(`nombres.followYears.${sex}`, { n: x.years.length }))}</p><ol class="nb-years">${x.years.map((r) =>
        `<li>${r.year}: ${esc(t("nombres.followRank", { rank: r.rank, count: int(r.count) }))}</li>`).join("")}</ol>` : "";
      const periods = x.periods.length ? `<p>${esc(t(`nombres.followPeriods.${sex}`))}</p><ol class="nb-years">${x.periods.map((r) =>
        `<li>${esc(periodLabel(r.period))}: ${esc(fixed(r.permille, 1))}\u00a0‰</li>`).join("")}</ol>` : "";
      const comms = leads(x.communities, "year", (r) => commName[r.code], String, "comm");
      const provs = leads(x.provinces, "period", (r) => provName[r.code], periodLabel, "prov");
      return years + periods + comms + provs;
    }).join("")}<p class="ap-link">${ine}</p>`;
  }
  // Where a name leads, newest first: one line per year or period, the places in alphabetical order, folded when more
  // than one ("2022: 10 comunidades" opens to the list).
  const leads = (rows, key, name, label, what) => {
    if (!rows.length) return "";
    const by = new Map();
    for (const r of rows) by.set(r[key], [...(by.get(r[key]) ?? []), name(r)]);
    const items = [...by].reverse().map(([k, ns]) => {
      const sorted = ns.sort((a, b) => a.localeCompare(b, "es"));
      return `<li>${sorted.length === 1 ? `${esc(label(k))}: ${esc(sorted[0])}`
        : `<details><summary>${esc(label(k))}: ${esc(t(`nombres.followCount.${what}`, { n: sorted.length }))}</summary>${esc(sorted.join(", "))}</details>`}</li>`;
    }).join("");
    return `<p class="muted">${esc(t(`nombres.followLeads.${what}`, { n: by.size }))}</p><ul class="nb-leads muted">${items}</ul>`;
  };

  // --- «¿De qué década?» -------------------------------------------------------------------------------------------
  function openQuiz() {
    stop();
    if (app.mode !== MODE) app.setMode(MODE);
    if (!decades) return void (wanted = M.QUIZ);
    tab = "quiz";
    unmark();
    paint(currentLens());
    if (!round || round.day != null) {
      round = Q.daily(decades, dayNumber());
      guesses = Q.todaysGuesses(record, round);
    }
    render();
    app.hash.update();
  }

  function onGuess(id) {
    const before = guesses;
    guesses = Q.guess(decades, round, guesses, id);
    if (guesses === before) return;
    if (round.day != null) {
      record = Q.afterGuess(decades, record, round, guesses);
      save(record, Q.STORE);
    }
    renderQuiz();
  }

  function renderQuiz() {
    const s = Q.standing(decades, round, guesses);
    const daily = round.day != null;
    const sexLine = t(`nombres.quiz.ask.${round.sex}`);
    const answer = periodLabel(round.period);
    const last = s.won ? t("nombres.quiz.right", { period: answer }) : s.over ? t("nombres.quiz.lost", { period: answer })
      : [s.last ? t(`nombres.quiz.${s.last}`) : "", t("nombres.quiz.left", { n: s.left })].filter(Boolean).join(" ");
    const tried = new Map(guesses.map((g) => [g, Q.square(decades, round, g)]));
    const buttons = decades.periods.map((p) => `<button type="button" class="wk-btn" data-guess="${p.id}"${s.over || tried.has(p.id) ? " disabled" : ""}>${
      tried.has(p.id) ? `${tried.get(p.id)} ` : ""}${esc(periodLabel(p.id))}</button>`).join("");
    const stats = record?.stats;
    const exact = s.over ? `<details class="mu-details"><summary>${esc(t("nombres.quiz.exact"))}</summary>
      <div class="nb-scroll"><table class="ap-table nb-exact"><thead><tr><th scope="col">${esc(t("nombres.quiz.period"))}</th>${round.names.map((n) => `<th scope="col">${esc(n)}</th>`).join("")}</tr></thead>
      <tbody>${decades.periods.map((p) => {
        const top = M.spainPeriod(decades, M.viewKey(p.id, round.sex)).top;
        return `<tr${p.id === round.period ? ' aria-current="true"' : ""}><th scope="row">${esc(periodLabel(p.id, "short"))}</th>${round.names.map((n) => {
          const r = top.find((x) => x[0] === n);
          return `<td class="ap-num">${r ? esc(fixed(r[2], 1)) : "–"}</td>`;
        }).join("")}</tr>`;
      }).join("")}</tbody></table></div><p class="muted wk-note">${esc(t("nombres.quiz.exactNote"))}</p></details>` : "";
    el.quiz.innerHTML = `
      <h3 class="wk-h3">${esc(daily ? t("nombres.quiz.title", { n: round.day }) : t("nombres.quiz.free"))}</h3>
      <p>${esc(sexLine)}</p>
      <ol class="nb-chips">${round.names.slice(0, s.shown).map((n) => `<li>${esc(n)}</li>`).join("")}</ol>
      <p class="nb-feedback" aria-live="polite">${esc(last)}</p>
      <div class="nb-periods" role="group" aria-label="${esc(t("nombres.quiz.pick"))}">${buttons}</div>
      ${s.over && daily ? `<p><button type="button" class="wk-btn" data-share>${esc(t("nombres.quiz.share"))}</button></p>` : ""}
      ${daily && stats?.played ? `<p class="muted">${esc(t("nombres.quiz.stats", { played: stats.played, won: stats.won,
        streak: Q.currentStreak(stats, dayNumber()) }))}</p>` : ""}
      ${exact}
      <p><button type="button" class="wk-btn" data-other>${esc(t("nombres.quiz.other"))}</button>${daily ? "" :
        ` <button type="button" class="wk-btn" data-today>${esc(t("nombres.quiz.today"))}</button>`}</p>
      <p class="muted wk-note">${esc(t("nombres.quiz.help"))}</p>`;
    el.quiz.onclick = async (e) => {
      const g = e.target.closest?.("[data-guess]");
      if (g) return onGuess(g.dataset.guess);
      if (e.target.closest?.("[data-other]")) {
        round = Q.free(decades, Math.floor(Math.random() * 2 ** 31));
        guesses = [];
        return renderQuiz();
      }
      if (e.target.closest?.("[data-today]")) {
        round = null;
        return openQuiz();
      }
      if (e.target.closest?.("[data-share]")) {
        const title = t("nombres.quiz.shareTitle", { product: country().product, n: round.day });
        const text = `${Q.shareText(decades, round, guesses, title)}\nhttps://${country().site_url}/#${KEY}=${M.QUIZ}`;
        app.ui.toast(t((await copyText(text)) ? "nombres.quiz.copied" : "nombres.quiz.copyFailed"));
      }
    };
  }
}
