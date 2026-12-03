// Spain's general elections, one at a time, on a map whose data has elecciones.json (Spain; DECISIONS E121–E124, A40).
//
//   lenses "elecciones" (the list with most votes), "participacion" (turnout) and "fragmentacion" (effective number
//     of parties), group Gobierno, from lenses.json with the latest election's values; their tooltip adds the hex's
//     three most voted lists with their share of the valid vote, each named by the list that ran there ("PSC (PSOE)")
//   mode "elecciones" (app/lensPanel.js: opens and closes with any of the three): the left dock with the election
//     picker, previous / next, play (one election a step, PLAY_MS at ×1, playback.js), the official-data badge,
//     Spain's figure for the lens on screen, the file's national row with the residents abroad, the five most voted
//     lists nationally, the file's coverage and the source line; on phones the lens's colour key (the sheet covers the
//     legend)
//   URL hash: #lens=elecciones&eleccion=1982-10 (the month tells the two 2019 elections apart); no key or an unknown
//     one = the latest
// elecciones.json (the panel's data and the latest election's tooltip lists) loads the first time a lens opens;
// elecciones_votos.json (the other elections) only when one of them is asked for, or play starts. Until it is there the
// map and the panel stay on the election shown and the panel says it is loading; if it fails, the panel says so and
// keeps the latest. A switch replaces the lenses' `values` and repaints with refreshLens() only, so A18 and A26 stay
// intact; closing the panel puts the latest election back, which is what the lens picker and the daily game read. The
// rules live in model.js.
import { country } from "../../app/country.js";
import { lensPanel, panelHead, panelKey } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc, fixed, int, pct } from "../../format.js";
import { bindPlayControl, player as makePlayer, playControl, syncPlayControl } from "../playback.js";
import * as M from "./model.js";

const MODE = "elecciones";
const HASH_KEY = "eleccion";
const FILE = "elecciones", VOTES_FILE = "elecciones_votos";
const PLAY_MS = 1200; // one election a step while play runs at ×1
const NAMES_SHOWN = 3; // municipalities named in the coverage line before "and n more"

export function install(app) {
  const lenses = Object.keys(M.FIELDS).map((id) => app.lensById.get(id));
  if (!country().data?.includes(FILE) || lenses.some((l) => !l)) return;
  // The latest election, as lenses.json has it; some of its lenses keep their values in a file of their own
  // (app.lensValues), fetched when the panel first opens.
  const base = {};
  let baseLoad = null;
  const loadBase = () => (baseLoad ??= app.lensValues(lenses).then((vs) => {
    lenses.forEach((l, i) => { if (vs[i]) base[l.id] = vs[i]; });
    if (lenses.some((l) => !base[l.id])) baseLoad = null; // a file failed: the next opening tries again
  }));
  const names = Object.fromEntries(lenses.map((l) => [l.id, l.name]));
  // What changes with the election besides the values; the latest's are lenses.json's.
  const baseOf = Object.fromEntries(lenses.map((l) => [l.id, { heading: l.heading, note: l.note, national: l.national }]));
  const NATIONAL = { participacion: "turnout_cer", fragmentacion: "fragmentation" }; // the national figure of each lens
  const ours = (l) => lenses.includes(l);
  const fromHash = () => ours(app.lensById.get(app.hash.value("lens")));
  const land = M.landIndex(app.w.raw.owner);

  const fmt = (iso, opts) => new Intl.DateTimeFormat(country().locale, { ...opts, timeZone: "UTC" }).format(new Date(iso + "T00:00:00Z"));
  const month = (iso) => fmt(iso, { month: "long", year: "numeric" });
  const day = (iso) => fmt(iso, { day: "numeric", month: "long", year: "numeric" });

  let doc = null, votes = null, votesLoad = null, votesFailed = false;
  let k = null; // the election on screen (index in doc.elections)
  let pending = null; // an election asked for while its values load
  let wanted = null; // an election the URL named before the data arrived
  let token = 0, el = {};

  const latest = () => doc.elections.length - 1;
  const ids = () => doc.elections.map((e) => e.id);
  const loading = () => !!votesLoad && !votes && !votesFailed;

  // --- the lenses --------------------------------------------------------------------------------------------------
  const tip = (i) => {
    const meta = doc?.elections?.[k];
    if (!meta) return null;
    const top = k === latest() ? meta.top : votes?.elections?.[k]?.top;
    const shown = M.tipLists(top, land[i], doc.tooltip_lists, meta.lists, doc.parties);
    if (!shown) return null;
    return t("elecciones.tip", { lists: shown.map((x) => `${x.label} ${pct(x.share, 1)}`).join(" · ") });
  };
  lenses.forEach((l) => (l.tip = tip));

  /** Show election `to`: at once when its values are there (the latest always are); else the panel says it is loading
   *  and the election follows when elecciones_votos.json arrives. */
  function setElection(to, { keepPlay = false, hash = true } = {}) {
    if (!doc || to == null || to < 0 || to > latest()) return;
    if (!keepPlay) stop();
    if (M.valuesFor(to, latest(), base, votes, land)) {
      pending = null;
      k = to;
      paint();
    } else if (!votesFailed) {
      pending = to;
      needVotes();
    }
    render();
    if (hash) app.hash.update();
  }

  function paint() {
    const values = M.valuesFor(k, latest(), base, votes, land);
    const e = doc.elections[k], when = month(e.date), last = k === latest();
    for (const l of lenses) {
      const b = baseOf[l.id];
      l.values = values[l.id];
      l.heading = last ? b.heading : t("elecciones.heading", { name: names[l.id], month: when });
      if (NATIONAL[l.id]) l.national = last ? b.national : e.national[NATIONAL[l.id]];
      if (l.id === "participacion") l.note = last ? b.note : e.note;
      l.election_date = e.date;
    }
    if (ours(app.state.lens)) app.refreshLens();
  }

  function needVotes() {
    votesLoad ??= app.loadData(VOTES_FILE).catch(() => null).then((d) => {
      if (d?.elections?.length === doc.elections.length - 1) votes = d;
      else votesFailed = true;
      const to = pending;
      pending = null;
      if (votes && to != null) setElection(to, { keepPlay: true, hash: false });
      else render();
      return votes;
    });
    return votesLoad;
  }

  // --- the panel ---------------------------------------------------------------------------------------------------
  const message = (dock, key) => {
    dock.innerHTML = `${panelHead(t("elecciones.panel"), t("elecciones.close"))}<p class="muted">${esc(t(key))}</p>`;
  };
  const panel = lensPanel(app, lenses, {
    mode: MODE, label: t("elecciones.panel"),
    open(dock) {
      message(dock, "elecciones.loading");
      load(++token);
    },
    close() {
      token++;
      stop();
      el = {};
      wanted = pending = null;
      if (doc && k !== latest()) {
        k = latest();
        paint(); // the latest again: the picker and the game read the lenses as lenses.json has them
      }
    },
  });
  app.on("lens", (l) => { if (ours(l)) render(); }); // Spain's figure and the phone key follow the lens
  // The lenses come from lenses.json, so a link's lens may be on before this install: open the panel for it.
  queueMicrotask(() => { if (ours(app.state.lens) && app.mode !== MODE) app.setMode(MODE); });

  async function load(my) {
    const [data] = await Promise.all([doc || app.loadData(FILE).catch(() => null), loadBase()]);
    if (my !== token) return;
    if (!data?.elections?.length || lenses.some((l) => !base[l.id])) return message(panel.dock, "elecciones.loadError");
    doc = data;
    k ??= latest();
    const w = wanted != null ? M.parseElection(wanted, ids()) : null;
    wanted = null;
    build();
    setElection(w ?? k, { hash: true });
  }

  // A link with an election opens the panel unless it names another lens; without the key, the lens key decides, and
  // one of ours means the latest election (Back from "#lens=elecciones&eleccion=1982-10" to "#lens=elecciones").
  app.hash.register(HASH_KEY, {
    get: () => {
      if (!panel.dock) return null;
      if (!doc || k == null) return wanted;
      const shown = pending ?? k;
      return shown === latest() ? null : doc.elections[shown].id;
    },
    set(v) {
      if (v == null) {
        wanted = null;
        if (doc && panel.dock && fromHash()) setElection(latest(), { hash: false });
        return;
      }
      if (!/^\d{4}-\d{2}$/.test(v)) return;
      const l = app.hash.value("lens");
      if (l != null && !ours(app.lensById.get(l))) return;
      if (!doc) {
        wanted = v;
        if (app.mode !== MODE) app.setMode(MODE);
        return;
      }
      const i = M.parseElection(v, ids());
      if (i == null) return;
      if (app.mode !== MODE) app.setMode(MODE);
      setElection(i, { hash: false });
    },
  });

  // --- play: one election a step from the one after this to the latest (from 1977 at the end) ------------------------
  // It waits for the other elections' values; stopping it puts the election shown in the URL.
  const player = makePlayer({
    ms: PLAY_MS,
    step: (i) => setElection(i, { keepPlay: true, hash: false }),
    sync(on) {
      if (!on && doc) app.hash.update();
      render();
    },
  });
  function start() {
    if (!doc || player.on || votesFailed) return;
    const order = M.playOrder(doc.elections.length, k);
    player.start({ next: () => order.shift() ?? null, last: () => !order.length, ready: needVotes().then(Boolean) });
  }
  const stop = player.stop;

  function build() {
    const dock = panel.dock;
    if (!dock) return;
    const options = doc.elections.map((e, i) => `<option value="${i}">${esc(month(e.date))}</option>`).join("");
    dock.innerHTML = `
      ${panelHead("", t("elecciones.close"))}
      <p class="wk-sub" data-badge></p>
      <div class="wk-steps">
        <button type="button" class="icon-btn" data-step="-1" aria-label="${esc(t("elecciones.prev"))}" title="${esc(t("elecciones.prev"))}">◀</button>
        <label class="wk-year"><span class="sr-only">${esc(t("elecciones.pick"))}</span><select data-pick aria-label="${esc(t("elecciones.pick"))}">${options}</select></label>
        <button type="button" class="icon-btn" data-step="1" aria-label="${esc(t("elecciones.next"))}" title="${esc(t("elecciones.next"))}">▶</button>
        ${playControl({ cls: "wk-btn", title: t("elecciones.playTitle") })}
      </div>
      <p class="em-status" data-status role="status" aria-live="polite"></p>
      ${panelKey()}
      <p class="wk-big"><span class="wk-where muted" data-figure-label></span> <b data-figure></b></p>
      <p class="muted" data-national></p>
      <h3 class="wk-h3">${esc(t("elecciones.top"))}</h3>
      <ol class="dk-list" data-top></ol>
      <p class="wk-note muted" data-coverage></p>
      <p class="wk-note muted" data-source></p>`;
    const q = (s) => dock.querySelector(s);
    el = { title: q(".lens-panel-head h2"), badge: q("[data-badge]"), pick: q("[data-pick]"), play: q("[data-play]"),
      prev: q('[data-step="-1"]'), next: q('[data-step="1"]'), status: q("[data-status]"), label: q("[data-figure-label]"),
      figure: q("[data-figure]"), national: q("[data-national]"), top: q("[data-top]"), coverage: q("[data-coverage]"),
      source: q("[data-source]") };
    el.pick.onchange = () => setElection(+el.pick.value);
    el.prev.onclick = () => setElection(k - 1);
    el.next.onclick = () => setElection(k + 1);
    bindPlayControl(dock, { toggle: () => (player.on ? stop() : start()) });
  }

  function render() {
    if (!doc || !el.pick || k == null) return;
    const e = doc.elections[k], nat = e.national, play = player.on, waiting = pending != null || (play && loading());
    el.title.textContent = t("elecciones.title", { month: month(e.date) });
    el.pick.value = String(pending ?? k);
    el.pick.disabled = votesFailed;
    el.prev.disabled = waiting || votesFailed || k <= 0;
    el.next.disabled = waiting || votesFailed || k >= latest();
    el.play.disabled = votesFailed || (waiting && !play);
    syncPlayControl(panel.dock, play, t("elecciones.play"));
    el.status.textContent = votesFailed ? t("elecciones.loadVotesError", { month: month(e.date) })
      : waiting ? t("elecciones.loadingMap", { month: month(doc.elections[pending ?? k].date) }) : "";
    el.status.classList.toggle("em-error", votesFailed);
    el.badge.textContent = `${day(e.date)} · ${t(e.official ? "elecciones.official" : "elecciones.unofficial")}`;
    const frag = app.state.lens?.id === "fragmentacion";
    el.label.textContent = t(frag ? "elecciones.fragmentation" : "elecciones.turnout");
    el.figure.textContent = frag ? t("elecciones.parties", { n: fixed(nat.fragmentation, 1) }) : pct(nat.turnout_cer, 1);
    el.national.textContent = t(nat.cera_consistent ? "elecciones.turnoutAll" : "elecciones.turnoutFile",
      { pct: pct(nat.turnout, 1), census: int(nat.census), voters: int(nat.voters) });
    el.top.innerHTML = nat.top.map((x) => {
      const l = e.lists[x.list], party = l.party == null ? null : doc.parties[l.party];
      const swatch = party ? `<i class="el-swatch" style="background:${esc(party.color)}"></i>` : "";
      return `<li class="dk-item"><span class="dk-name" title="${esc(l.siglas)}">${swatch}${esc(M.listLabel(e.lists, x.list, doc.parties))} <span class="el-share">${esc(pct(x.share, 1))}</span></span>
        <span class="dk-where">${esc(l.name)} · ${esc(t("elecciones.votes", { votes: int(x.votes) }))}</span></li>`;
    }).join("");
    el.coverage.textContent = coverageText(M.coverage(e.coverage));
    el.source.textContent = t("elecciones.source", { file: e.file, updated: day(new Date(e.last_modified).toISOString().slice(0, 10)) });
    const l = app.state.lens;
    if (ours(l)) panel.updateKey(l, t(`elecciones.key.${l.id}`));
  }

  function listNames(list) {
    const shown = list.slice(0, NAMES_SHOWN).join(", ");
    return list.length > NAMES_SHOWN ? t("elecciones.more", { names: shown, count: int(list.length - NAMES_SHOWN) }) : shown;
  }
  function coverageText(c) {
    const parts = [t("elecciones.cov.municipalities", { count: int(c.municipalities) })];
    if (c.merged.length === 1) {
      const m = c.merged[0];
      parts.push(t("elecciones.cov.mergedOne", { names: m.names.join(", "), into: m.name }));
    } else if (c.merged.length) parts.push(t("elecciones.cov.merged", { count: int(c.merged.length) }));
    if (c.noResult.length) parts.push(t("elecciones.cov.noResult", { n: c.noResult.length, count: int(c.noResult.length), names: listNames(c.noResult.map((x) => x.name)) }));
    if (c.overCensus.length) parts.push(t("elecciones.cov.overCensus", { n: c.overCensus.length, count: int(c.overCensus.length), names: listNames(c.overCensus.map((x) => x.name)) }));
    if (c.leftOut.length) parts.push(t("elecciones.cov.leftOut", { names: listNames(c.leftOut.map((x) => t("elecciones.cov.leftOne", { name: x.name, census: int(x.census) }))) }));
    return parts.join(" · ");
  }
}
