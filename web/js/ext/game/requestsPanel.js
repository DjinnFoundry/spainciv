// The "Encargo" / "Request" tab of the game dock: today's advisor's request, its conditions with their sources and
// lenses, the tries with each condition's value, and at the end every hex that met it, the stats and the share text.
// While the tab is open the map's tooltip also gives the values a try would read (requests.js tipValues), and on a
// touch screen the first tap on a hex shows that tooltip and a second tap on the same hex tries it.
// The model is requests.js; ext/game/index.js imports this module the first time the tab opens.
import { country } from "../../app/country.js";
import { copyText } from "../../app/share.js";
import { esc, int } from "../../format.js";
import { t } from "../../i18n.js";
import { lensSourceLine } from "../../ui/lenses.js";
import { addCellTipLines, showCellTooltip } from "../../ui/tooltip.js";
import { dayNumber } from "./puzzle.js";
import * as R from "./requests.js";

/**
 * The tab's controller for day `day`, from the requests' data (loadRequests; null: no request). opts: {isLand(cell),
 * placeOf(cell), saved() (what is stored now), store(change) (index.js: writes over what is stored now),
 * shareUrl(hashValue)}. Returns {day, render(el), click(cell, ev) → handled?, over(), tries(), pending(), allPass(k),
 * enter(), leave()}.
 */
export function requestTab(app, g, { isLand, placeOf, saved, store, shareUrl }, day = dayNumber()) {
  const req = g && R.dailyRequest(g.pool, day);
  const kept = req && R.savedRequest(saved(), day, req.id);
  const tries = (kept?.tries || []).filter(isLand).slice(0, R.MAX_TRIES);
  const source = lensSourceLine(app.data.lenses, app.data.sources);
  let el = null, mark = null, offTip = null;
  let pending = -1; // a hex tapped once on a touch screen: its tooltip is up, a second tap tries it
  const now = () => R.standing({ req, tries, check: g.check });
  // The finished request in the game's diary (diary.js; once a day, so logging it again changes nothing).
  const log = (s) => app.game?.log?.({ k: "req", day, id: req.id, conds: [...req.conds], asker: R.asker(g, req), won: s.won,
    tries: tries.length, cell: s.won ? tries[s.marks.findIndex((m) => m.every(Boolean))] : -1 });
  if (req && now().over) log(now()); // finished before the diary existed, or in another tab
  const tipLines = (cell, lens) => (req && !now().over && isLand(cell)
    ? [...R.tipValues(g, req, cell, lens).map((v) => t("game.req.tip", { value: v })), ...(cell === pending ? [t("game.req.tapAgain")] : [])]
    : []);

  function highlight() {
    mark ||= { cells: new Set(g.answers(req)), dimOthers: true };
    app.setHighlight(mark);
  }

  function click(cell, ev = {}) {
    if (!req || now().over) return false;
    if (!isLand(cell) || tries.includes(cell)) {
      pending = -1;
      app.ui.toast(t(isLand(cell) ? "game.again" : "game.notLand"));
      return true;
    }
    if ((ev.pointerType === "touch" || ev.pointerType === "pen") && pending !== cell) {
      pending = cell;
      showCellTooltip(ev.x, ev.y, app.w, cell, app.state.lens, app.state.showResources);
      app.requestDraw();
      return true;
    }
    pending = -1;
    tries.push(cell);
    store(() => ({ request: { day, id: req.id, tries: [...tries] } }));
    const s = now();
    if (s.over) {
      store((x) => ({ requestStats: R.recordResult(x.requestStats, day, s.won) }));
      log(s);
      highlight();
    }
    render();
    // On a phone the sheet keeps its scroll: bring the try's result (or the verdict) into view.
    el?.querySelector(s.over ? ".gm-end" : ".gm-req-try:last-child")?.scrollIntoView?.({ block: "nearest" });
    app.requestDraw();
    return true;
  }

  // One condition of the request: what it asks, where its figures come from, and its lens (elevation and climate,
  // which have none here, show in the map's tooltip).
  const condLine = (c) => `<li class="gm-req-cond"><span>${esc(R.conditionText(c))}</span>
    <span class="gm-req-src muted">${source(c.lens || { source: c.source })}</span>
    ${c.lens ? `<button type="button" class="btn gm-req-lens" data-lens="${esc(c.lens.id)}">${esc(t("game.req.lens"))}</button>`
      : `<span class="gm-req-hint muted">${esc(t("game.req.hover"))}</span>`}</li>`;

  // One condition at a tried hex: ✓ or ✗ and the value as its lens writes it (Spain's figure, when it is the threshold,
  // is in the condition's line above, once).
  const checkLine = ({ cond: c, value, pass }) => `<li class="gm-req-${pass ? "ok" : "no"}"><span class="gm-req-mark" aria-hidden="true">${pass ? "✓" : "✗"}</span>
      <span class="sr-only">${esc(t(pass ? "game.req.pass" : "game.req.fail"))}: </span>${esc(R.valueText(c, value))}</li>`;

  const text = (s) => R.shareText({ day, marks: s.marks, won: s.won, url: shareUrl("encargo") });

  function end(s) {
    const st = { ...R.NO_STATS, ...saved().requestStats };
    return `<section class="gm-end">
      <p class="gm-verdict">${esc(s.won ? t("game.req.won", { n: tries.length }) : t("game.req.lost", { max: R.MAX_TRIES }))}</p>
      <p>${esc(t("game.req.answers", { n: int(req.n), p: int(g.provinces(req)) }))}</p>
      <p class="muted">${esc(t("game.req.stats", { played: st.played, won: st.won, streak: R.currentStreak(st, day), best: st.best }))}</p>
      <pre class="gm-share">${esc(text(s))}</pre>
      <div class="gm-buttons"><button type="button" class="btn gm-copy">${esc(t("game.copy"))}</button>
        ${typeof navigator.share === "function" ? `<button type="button" class="btn gm-native">${esc(t("game.share"))}</button>` : ""}</div>
      <p class="muted">${esc(t("game.req.next"))}</p></section>`;
  }

  function render(into = el) {
    el = into;
    if (!el) return;
    if (!req) {
      el.innerHTML = `<p class="gm-loading muted">${esc(t("game.req.unavailable"))}</p>`;
      return;
    }
    const s = now(), conds = req.conds.map((id) => g.byId.get(id));
    const triesHtml = tries.map((cell, k) => `<li class="gm-req-try"><p>${esc(t("game.req.try", { n: k + 1, place: placeOf(cell) }))}</p>
      <ul>${g.check(req, cell).map(checkLine).join("")}</ul></li>`).join("");
    el.innerHTML = `
      <h3 class="gm-sub">${esc(t("game.req.title", { n: day }))}</h3>
      <p class="gm-req-ask">${esc(R.requestText(g, req))}</p>
      <ul class="gm-req-conds" aria-label="${esc(t("game.req.conditions"))}">${conds.map(condLine).join("")}</ul>
      ${tries.length ? "" : `<p class="gm-rules muted">${esc(t("game.req.rules", { max: R.MAX_TRIES }))}</p>`}
      ${s.over ? end(s) : `<p class="gm-prompt">${esc(t("game.req.prompt"))}</p>`}
      ${triesHtml ? `<h3 class="gm-sub">${esc(t("game.req.tries"))} <span class="muted">${tries.length}/${R.MAX_TRIES}</span></h3>
        <ol class="gm-req-tries">${triesHtml}</ol>` : ""}`;
    el.querySelectorAll("[data-lens]").forEach((b) => (b.onclick = () => app.setLens(b.dataset.lens)));
    const copy = el.querySelector(".gm-copy");
    if (copy) copy.onclick = async () => app.ui.toast(t((await copyText(text(s))) ? "game.copied" : "game.copyFailed"));
    const native = el.querySelector(".gm-native");
    if (native) native.onclick = () => navigator.share({ text: text(s) }).catch(() => {});
  }

  return {
    day, render, click,
    over: () => !req || now().over,
    tries: () => (req ? tries : []),
    pending: () => pending,
    allPass: (k) => g.check(req, tries[k]).every((x) => x.pass),
    /** The tab is shown: the answers stay highlighted once the request is over; the tooltip gives the values. */
    enter() {
      if (req && now().over) highlight();
      else app.setHighlight(null);
      offTip ||= addCellTipLines(tipLines);
    },
    /** The tab is left or the game closed: its highlight and its tooltip lines go. */
    leave() {
      el = null;
      pending = -1;
      offTip?.();
      offTip = null;
      if (mark && app.state.highlight === mark) app.setHighlight(null);
    },
  };
}

// The data: the lenses are already there; clima.json only where the country has it. A country whose data lists clima
// but whose file fails to load gets no request (null) until the page is loaded again: drawing from a pool without the
// climate conditions would give its players another request than everyone else's.
export async function loadRequests(app, w) {
  const has = country().data?.includes("clima");
  const clima = has ? await app.loadData("clima").catch(() => null) : null;
  return has && !clima ? null : R.requestData({ w, lenses: app.lensById, clima });
}
