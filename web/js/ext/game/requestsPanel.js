// The "Encargo" / "Request" tab of the game dock: today's advisor's request, its conditions with their sources and
// lenses, the tries with each condition's value, and at the end every hex that met it, the stats and the share text.
// The model is requests.js; ext/game/index.js imports this module the first time the tab opens.
import { country } from "../../app/country.js";
import { copyText } from "../../app/share.js";
import { esc, int } from "../../format.js";
import { t } from "../../i18n.js";
import { exactLensValue, lensSourceLine } from "../../ui/lenses.js";
import { dayNumber } from "./puzzle.js";
import * as R from "./requests.js";

/**
 * The tab's controller, once its data is loaded. opts: {w, isLand(cell), placeOf(cell), saved() (what is stored now),
 * store(change) (index.js: writes over what is stored now), shareUrl(hashValue)}. Returns
 * {render(el), click(cell) → handled?, over(), tries(), allPass(k), enter(), leave()}.
 */
export async function requestTab(app, { w, isLand, placeOf, saved, store, shareUrl }) {
  const g = await loadRequests(app, w);
  const day = dayNumber();
  const req = g && R.dailyRequest(g.pool, day);
  const kept = req && R.savedRequest(saved(), day, req.id);
  const tries = (kept?.tries || []).filter(isLand).slice(0, R.MAX_TRIES);
  const source = lensSourceLine(app.data.lenses, app.data.sources);
  let el = null, mark = null;
  const now = () => R.standing({ req, tries, check: g.check });

  function highlight() {
    mark ||= { cells: new Set(g.answers(req)), dimOthers: true };
    app.setHighlight(mark);
  }

  function click(cell) {
    if (!req || now().over) return false;
    if (!isLand(cell) || tries.includes(cell)) {
      app.ui.toast(t(isLand(cell) ? "game.again" : "game.notLand"));
      return true;
    }
    tries.push(cell);
    store(() => ({ request: { day, id: req.id, tries: [...tries] } }));
    const s = now();
    if (s.over) {
      store((x) => ({ requestStats: R.recordResult(x.requestStats, day, s.won) }));
      highlight();
    }
    render();
    app.requestDraw();
    return true;
  }

  // One condition of the request: what it asks, where its figures come from, and its lens.
  const condLine = (c) => `<li class="gm-req-cond"><span>${esc(R.conditionText(c))}</span>
    <span class="gm-req-src muted">${source(c.lens || { source: c.source })}</span>
    ${c.lens ? `<button type="button" class="btn gm-req-lens" data-lens="${esc(c.lens.id)}">${esc(t("game.req.lens"))}</button>` : ""}</li>`;

  // One condition at a tried hex: ✓ or ✗, the value as its lens writes it, Spain's figure when that is the threshold.
  const checkLine = ({ cond: c, value, pass }) => {
    const what = R.valueText(c, value);
    const spain = c.national ? ` (${t("game.req.national", { value: exactLensValue(c.lens, c.threshold) })})` : "";
    return `<li class="gm-req-${pass ? "ok" : "no"}"><span class="gm-req-mark" aria-hidden="true">${pass ? "✓" : "✗"}</span>
      <span class="sr-only">${esc(t(pass ? "game.req.pass" : "game.req.fail"))}: </span>${esc(what + spain)}</li>`;
  };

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
      ${s.over ? end(s) : `<p class="gm-prompt">${esc(t("game.prompt"))}</p>`}
      ${triesHtml ? `<h3 class="gm-sub">${esc(t("game.req.tries"))} <span class="muted">${tries.length}/${R.MAX_TRIES}</span></h3>
        <ol class="gm-req-tries">${triesHtml}</ol>` : ""}`;
    el.querySelectorAll("[data-lens]").forEach((b) => (b.onclick = () => app.setLens(b.dataset.lens)));
    const copy = el.querySelector(".gm-copy");
    if (copy) copy.onclick = async () => app.ui.toast(t((await copyText(text(s))) ? "game.copied" : "game.copyFailed"));
    const native = el.querySelector(".gm-native");
    if (native) native.onclick = () => navigator.share({ text: text(s) }).catch(() => {});
  }

  return {
    render, click,
    over: () => !req || now().over,
    tries: () => (req ? tries : []),
    allPass: (k) => g.check(req, tries[k]).every((x) => x.pass),
    /** The tab is shown: the answers stay highlighted once the request is over. */
    enter() {
      if (req && now().over) highlight();
      else app.setHighlight(null);
    },
    /** The tab is left or the game closed: its highlight goes. */
    leave() {
      el = null;
      if (mark && app.state.highlight === mark) app.setHighlight(null);
    },
  };
}

// The data: the lenses are already there; clima.json only where the country has it. A country whose data lists clima
// but whose file fails to load gets no request (null) until the page is loaded again: drawing from a pool without the
// climate conditions would give its players another request than everyone else's.
async function loadRequests(app, w) {
  const has = country().data?.includes("clima");
  const clima = has ? await app.loadData("clima").catch(() => null) : null;
  return has && !clima ? null : R.requestData({ w, lenses: app.lensById, clima });
}
