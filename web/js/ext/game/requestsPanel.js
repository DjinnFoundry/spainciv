// The "Encargo" / "Request" tab of the game dock: today's advisor's request, its conditions with their sources and
// lenses, the tries with each condition's value, and at the end every hex that met it, the stats and the share text.
// While the tab is open the map's tooltip also gives the values a try would read (requests.js tipValues), and on a
// touch screen the first tap on a hex shows that tooltip and a second tap on the same hex tries it.
// Each request met adds favor with the advisor who asked (favor.js, DECISIONS E401-E402): with it the advisor opens with
// another sentence and, at the second step, gives a hint; a closed fold at the end of the tab says where each advisor
// stands. When the asking ministry has its voices (consejeros_<key>.json), one of its characters asks on the role's
// behalf, chosen by its trait (caracter.js, DECISIONS E516-E517): a row names them above the request, a closed fold says
// why, and they say one sentence when it ends. The model is requests.js; ext/game/index.js imports this module the first
// time the tab opens.
import { country } from "../../app/country.js";
import { copyText } from "../../app/share.js";
import * as F from "../../favor.js";
import { esc, int, trimmed } from "../../format.js";
import { canStore } from "../../gameStore.js";
import { t } from "../../i18n.js";
import { lensSourceLine } from "../../ui/lenses.js";
import { addCellTipLines, showCellTooltip } from "../../ui/tooltip.js";
import { fileOf, hasVoice } from "../advisors/core/voice.js";
import * as K from "./caracter.js";
import { nextLine } from "./dailies.js";
import { dayNumber } from "./puzzle.js";
import * as R from "./requests.js";
import { dropMark } from "../../app/flyToCells.js";

/**
 * The tab's controller for day `day`, from the requests' data (loadRequests; null: no request). opts: {isLand(cell),
 * placeOf(cell), saved() (what is stored now), store(change) (index.js: writes over what is stored now),
 * shareUrl(hashValue), states (states.json when index.js has checked it against world.json, else null: no hint),
 * footer(own, next) (index.js: the dailies left today and the line `next`)}. Returns {day, render(el), click(cell, ev) → handled?, over(), tries(), pending(), allPass(k),
 * enter(), leave()}.
 */
export function requestTab(app, g, { isLand, placeOf, saved, store, shareUrl, states = null, footer = nextLine }, day = dayNumber()) {
  const req = g && R.dailyRequest(g.pool, day);
  const kept = req && R.savedRequest(saved(), day, req.id);
  const tries = (kept?.tries || []).filter(isLand).slice(0, R.MAX_TRIES);
  // The favor: today's level counts the days before today, so a win today changes neither the lead nor the hint.
  const storageOk = canStore();
  const adv = req && R.asker(g, req);
  // Without storage the favor is {} everywhere, also what index.js keeps in memory after a save that failed.
  const favor = () => (storageOk ? F.normalize(saved().favor, R.ADVISORS) : {});
  const withWin = (x) => ({ favor: F.addWin(F.normalize(x.favor, R.ADVISORS), adv, day) });
  const level = req ? F.levelOf(favor(), adv, day) : 0;
  const hint = level >= 2 && states ? R.hintText(g, req, states) : "";
  let asks = null; // R.askerShare(g), worked out the first time the fold is drawn
  let cast = null; // {who (the character who asks, or null: the role), casting} once the ministry's file loads
  let loadingCast = !!req && hasVoice(adv); // the ministry's file is on its way: the row keeps its place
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
    app.emit?.("reveal", { cell }); // «España por descubrir» keeps it, the fog shown or not (A453)
    store(() => ({ request: { day, id: req.id, tries: [...tries] } }));
    const s = now();
    if (s.over) {
      store((x) => ({ requestStats: R.recordResult(x.requestStats, day, s.won), ...(s.won ? withWin(x) : {}) }));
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

  // Who asks: the character whose trait fits (E516), on the role's behalf (the lead below is the role's, and so is the
  // favor), with the initials the advisors' voices use. While the file loads the row is kept empty, so nothing moves.
  function whoHtml() {
    const c = cast?.who;
    if (!c) return loadingCast ? `<p class="gm-req-who gm-req-wait" aria-hidden="true"></p>` : "";
    return `<p class="gm-req-who"><span class="gm-req-mono" aria-hidden="true">${esc(c.initials)}</span>
      <span>${esc(t("game.req.by", { role: role(adv), name: K.shortName(c), trait: c.trait.word }))}</span></p>`;
  }

  // What the rule reads on this request, so the player can check it: the area of each condition (curioso), or, once the
  // request is over (the count of right hexes is not given before), the median it is set against (exigente, ahorrador,
  // andariego).
  function checkText(c, k) {
    if (c.trait.id === "curioso") {
      return t("game.req.why.areas", { areas: req.conds.map((id) => t(`adv.${g.byId.get(id).advisor}.name`)).join(" · ") });
    }
    if (!now().over) return "";
    switch (c.trait.id) {
      case "exigente":
      case "ahorrador":
        return t("game.req.why.median", { n: int(req.n), median: trimmed(k.median.n, 1), area: t(`adv.${adv}.name`) });
      case "andariego":
        return t("game.req.why.medianP", { n: int(g.provinces(req)), median: trimmed(k.median.provinces, 1), area: t(`adv.${adv}.name`) });
      default:
        return "";
    }
  }

  // Why this character asks (or the role): the rule as a convention, what it reads here, our reading of the character
  // and its words (with a link when they are the quote's), and how the ministry's requests are shared out, with the
  // exact numbers (A128, A129: only here).
  function whyHtml(open) {
    if (!cast) return "";
    const { who: c, casting: k } = cast, area = t(`adv.${adv}.name`);
    const lines = c ? [
      esc(t("game.req.why.rule", { rule: c.trait.rule })),
      esc(checkText(c, k)),
      esc(t(`adv.voice.trait.${c.trait.from}`, { word: c.trait.word, evidence: c.trait.evidence }))
        + (c.trait.from === "quote" && c.quote?.url ? ` <a href="${esc(c.quote.url)}" target="_blank" rel="noopener">${esc(t("adv.voice.link"))}</a>` : ""),
      esc(t("game.req.why.share")),
      esc(t("game.req.why.count", { total: int(k.total), role: role(adv), name: K.shortName(c), n: int(k.counts[c.id]) })),
      ...(k.role ? [esc(t("game.req.why.role", { n: int(k.role), role: role(adv) }))] : []),
    ].filter(Boolean) : [esc(t("game.req.why.none", { area, role: role(adv) }))];
    return `<details class="gm-req-why"${open ? " open" : ""}><summary>${esc(t("game.req.why.title"))}</summary>
      ${lines.map((x) => `<p class="muted">${x}</p>`).join("")}</details>`;
  }

  // What the character who asked says when the request ends (E517).
  function sayHtml(s) {
    const c = cast?.who;
    return c ? `<p class="gm-req-say">${esc(t("game.said", { name: K.shortName(c), text: t(K.sayKey(c.trait.id, s)) }))}</p>` : "";
  }

  const text = (s) => R.shareText({ day, marks: s.marks, won: s.won, url: shareUrl("encargo"), hint: !!hint });
  const role = (a) => t(`adv.${a}.role`);
  const nextText = (n) => {
    const next = F.nextStep(n);
    return next ? t("game.favor.next", { n: next.need, gift: t(`game.favor.gift.${next.level}`) }) : t("game.favor.done");
  };

  // After a win: the favor it gave, what a new level brings from tomorrow, and what the next step needs.
  function favorLine() {
    if (!storageOk) return "";
    const f = favor(), n = F.count(f, adv, day + 1), after = F.levelOf(f, adv, day + 1);
    const said = after > level
      ? [t("game.favor.up", { role: role(adv), level: t(`game.favor.level.${after}`) }), t("game.favor.from", { gift: t(`game.favor.gift.${after}`) })]
      : [t("game.favor.won", { n, role: role(adv) })];
    if (F.nextStep(n) || after === level) said.push(nextText(n));
    return `<p class="gm-favor-line">${esc(said.join(" "))}</p>`;
  }

  // The closing fold: one line per advisor who asks (requests met, level, how many of the draw they ask for), then
  // what each level gives, said once, and the rules. A level that today's win gave counts from tomorrow, and says so.
  function favorFold(open) {
    asks ||= R.askerShare(g);
    const f = favor(), total = int(g.pool.length);
    const rows = R.ADVISORS.map((a) => {
      const n = F.count(f, a, day + 1), now = F.levelOf(f, a, day), then = F.levelOf(f, a, day + 1);
      const lvl = t(`game.favor.level.${then}`);
      return `<li><b>${esc(role(a))} (${esc(t(`adv.${a}.name`))})</b>${esc(t("game.favor.row", { n }))} · ${esc(then > now ? t("game.favor.fromTomorrow", { level: lvl }) : lvl)} · ${esc(t("game.favor.asks", { n: int(asks[a]), total }))}</li>`;
    }).join("");
    return `<details class="gm-favor"${open ? " open" : ""}><summary>${esc(t("game.favor.title"))}</summary>
      ${storageOk ? "" : `<p class="muted">${esc(t("game.favor.noStorage"))}</p>`}
      <ul class="gm-favor-rows">${rows}</ul>
      <p class="muted">${esc(t("game.favor.gifts"))}</p>
      <p class="muted">${esc(t("game.favor.rules"))}</p>
      <p class="muted">${esc(t("game.favor.uneven"))}</p>
      <p class="muted">${esc(t("game.favor.never"))}</p></details>`;
  }

  function end(s) {
    const st = { ...R.NO_STATS, ...saved().requestStats };
    return `<section class="gm-end">
      <p class="gm-verdict">${esc(s.won ? t("game.req.won", { n: tries.length }) : t("game.req.lost", { max: R.MAX_TRIES }))}</p>
      ${sayHtml(s)}
      ${s.won ? favorLine() : ""}
      <p>${esc(t("game.req.answers", { n: int(req.n), p: int(g.provinces(req)) }))}</p>
      <p class="muted">${esc(t("game.req.stats", { played: st.played, won: st.won, streak: R.currentStreak(st, day), best: st.best }))}</p>
      <pre class="gm-share">${esc(text(s))}</pre>
      <div class="gm-buttons"><button type="button" class="btn gm-copy">${esc(t("game.copy"))}</button>
        ${typeof navigator.share === "function" ? `<button type="button" class="btn gm-native">${esc(t("game.share"))}</button>` : ""}</div>
      ${footer("request", "game.req.next")}</section>`;
  }

  function render(into = el) {
    el = into;
    if (!el) return;
    if (!req) {
      el.innerHTML = `<p class="gm-loading muted">${esc(t("game.req.unavailable"))}</p>`;
      return;
    }
    const s = now(), conds = req.conds.map((id) => g.byId.get(id)), open = el.querySelector?.(".gm-favor")?.open === true,
      whyOpen = el.querySelector?.(".gm-req-why")?.open === true;
    const triesHtml = tries.map((cell, k) => `<li class="gm-req-try"><p>${esc(t("game.req.try", { n: k + 1, place: placeOf(cell) }))}</p>
      <ul>${g.check(req, cell).map(checkLine).join("")}</ul></li>`).join("");
    el.innerHTML = `
      <h3 class="gm-sub">${esc(t("game.req.title", { n: day }))}</h3>
      ${whoHtml()}
      <p class="gm-req-ask">${esc(R.requestText(g, req, level))}</p>
      ${hint ? `<p class="gm-req-clue">${esc(hint)}</p>` : ""}
      <ul class="gm-req-conds" aria-label="${esc(t("game.req.conditions"))}">${conds.map(condLine).join("")}</ul>
      ${whyHtml(whyOpen)}
      ${tries.length ? "" : `<p class="gm-rules muted">${esc(t("game.req.rules", { max: R.MAX_TRIES }))}</p>`}
      ${s.over ? end(s) : `<p class="gm-prompt">${esc(t("game.req.prompt"))}</p>`}
      ${triesHtml ? `<h3 class="gm-sub">${esc(t("game.req.tries"))} <span class="muted">${tries.length}/${R.MAX_TRIES}</span></h3>
        <ol class="gm-req-tries">${triesHtml}</ol>` : ""}
      ${favorFold(open)}`;
    el.querySelectorAll("[data-lens]").forEach((b) => (b.onclick = () => app.setLens(b.dataset.lens)));
    const copy = el.querySelector(".gm-copy");
    if (copy) copy.onclick = async () => app.ui.toast(t((await copyText(text(s))) ? "game.copied" : "game.copyFailed"));
    const native = el.querySelector(".gm-native");
    if (native) native.onclick = () => navigator.share({ text: text(s) }).catch(() => {});
  }

  // Today's request, won before this tab existed (in another tab, or before the favor did), gets its favor now. Wins of
  // earlier days are not credited: their request is drawn again from today's pool, and a rebuild may have changed it
  // (DECISIONS E401).
  if (req && storageOk && now().won && !favor()[adv]?.includes(day)) store(withWin);

  // The asking ministry's characters, when this map has them: drawn again once they arrive, if the tab is still shown
  // (render does nothing after leave()).
  if (loadingCast) {
    app.loadData(fileOf(adv)).then((doc) => {
      const chars = doc?.characters;
      if (chars?.length) cast = { who: K.whoAsks(g, req, chars), casting: K.casting(g, adv, chars) };
    }).catch(() => {}).finally(() => {
      loadingCast = false;
      render();
    });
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
      dropMark(app, mark);
    },
  };
}

// The data: the values of the lenses the conditions read (R.LENS_IDS, some in files of their own, DECISIONS A178) and
// clima.json only where the country has it. A country whose data lists clima, or a lens whose values fail to load,
// gets no request (null) until the page is loaded again: drawing from a smaller pool would give its players another
// request than everyone else's.
export async function loadRequests(app, w) {
  const has = country().data?.includes("clima");
  const [clima, values] = await Promise.all([has ? app.loadData("clima").catch(() => null) : null,
    app.lensValues(R.LENS_IDS.filter((id) => app.lensById.has(id)))]);
  return (has && !clima) || values.some((v) => !v) ? null : R.requestData({ w, lenses: app.lensById, clima });
}
