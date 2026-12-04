// The «Una vida» tab of the game dock (DECISIONS A355-A357): pick a province (in the list or on the map), a birth year
// and a sex, and a life drawn from INE's rates is told one step at a time, each with its figure and a fold with the
// exact ones and the tables. The chosen province is the map's highlight while the tab shows; leave() gives it back.
// The model is vida.js; ext/game/index.js imports this module, with vida.json, the first time the tab opens. A
// province's numbers (data/vida/<code>.json) and the names (nombres_decadas.json) load when a life is drawn there.
// The last province, year and sex are remembered in localStorage when the browser allows it (a convenience only).
import { country } from "../../app/country.js";
import { FLY_SCALE, flyToMark, phoneCover } from "../../app/flyToCells.js";
import { copyText } from "../../app/share.js";
import { safeStorage } from "../../app/storage.js";
import { esc } from "../../format.js";
import { t } from "../../i18n.js";
import * as V from "./vida.js";

const STORE = "vida"; // the remembered choice, under `<product>.vida`
const DEFAULT = { prov: "28", year: 1985, sex: V.RANDOM };
const isPhone = () => globalThis.matchMedia?.("(max-width: 700px)").matches ?? false;
const BAR = { w: 300, h: 34, pad: 8 }; // the life bar, in its viewBox units

/**
 * The tab's controller. ctx: {w, shareUrl(hashValue, extra)}. Returns {render(el), click(cell) → true when the click picked a province,
 * open(code) (a shared life), leave()}.
 */
export function vidaTab(app, doc, ctx) {
  const { w } = ctx;
  const stateIndex = new Map(w.raw.states.map((s, i) => [s.fips, i]));
  const provName = (code) => w.raw.states[stateIndex.get(code)]?.name ?? code;
  const provinces = doc.provinces.filter((c) => stateIndex.has(c)).sort((a, b) => provName(a).localeCompare(provName(b), "es"));
  const key = () => `${country().product}.${STORE}`;
  let choice = { ...DEFAULT, ...remembered() };
  let el = null, mark = null, life = null, file = null, shown = 0, note = "", token = 0;
  let drawing = false; // a life's files are loading: the buttons wait
  let names = null; // nombres_decadas.json once asked for, or null
  const namesOn = !!country().data?.includes("nombres_decadas");

  function remembered() {
    try {
      const v = JSON.parse(safeStorage()?.getItem(key()) ?? "null");
      if (!v || typeof v !== "object") return {};
      const out = {};
      if (doc.provinces.includes(v.prov)) out.prov = v.prov;
      if (Number.isInteger(v.year) && v.year >= doc.first && v.year <= doc.last) out.year = v.year;
      if ([...V.SEXES, V.RANDOM].includes(v.sex)) out.sex = v.sex;
      return out;
    } catch {
      return {};
    }
  }
  function remember() {
    try {
      safeStorage()?.setItem(key(), JSON.stringify(choice));
    } catch {
      // storage refused: the choice is simply not remembered
    }
  }

  // --- the map ------------------------------------------------------------------------------------------------------
  function highlight(fly = false) {
    const i = stateIndex.get(choice.prov);
    if (i == null) return;
    mark = { states: new Set([i]) };
    if (fly) flyToMark(app, mark, FLY_SCALE, isPhone() ? phoneCover(app) : {});
    else app.setHighlight(mark);
  }

  /** A map click picks its province (a click off land is ignored). */
  function click(cell) {
    const s = w.raw.states[w.raw.owner[cell]];
    if (!s || !doc.provinces.includes(s.fips)) return true;
    pick({ prov: s.fips });
    return true;
  }

  function pick(change, fly = false) {
    token++; // a life still loading was for the old choice
    drawing = false;
    choice = { ...choice, ...change };
    remember();
    life = null;
    shown = 0;
    note = "";
    highlight(fly);
    render();
  }

  // --- drawing ------------------------------------------------------------------------------------------------------
  async function load(prov) {
    const [f, n] = await Promise.all([app.loadNumbers(`${doc.folder}/${prov}`),
      namesOn && !names ? app.loadData("nombres_decadas").catch(() => null) : names]);
    names = n;
    return f;
  }

  /** Draws a life once its province's file has loaded. The life and the file it was drawn from are set together, and
   *  only by the latest call: an older load that ends later changes nothing. */
  async function tell(opts, count = 1) {
    const my = ++token;
    drawing = true;
    render();
    const f = await load(opts.prov).catch(() => null);
    if (my !== token) return;
    drawing = false;
    if (!f) {
      app.ui.toast(t("game.vida.unavailable"));
      return render();
    }
    file = f;
    life = V.drawLife(doc, f, opts, names);
    shown = count;
    render();
  }

  function open(code) {
    const c = V.parseCode(code, doc);
    if (!c) {
      note = t("game.vida.badCode");
      return render();
    }
    choice = { prov: c.prov, year: c.year, sex: c.sex };
    highlight(true);
    note = c.last !== doc.last ? t("game.vida.updated") : "";
    tell({ prov: c.prov, year: c.year, sex: c.sex, seed: c.seed }, Infinity);
  }

  const shareLink = () => ctx.shareUrl("vida", { vida: V.makeCode(life) });

  // --- the dock -----------------------------------------------------------------------------------------------------
  const para = (text, cls = "") => (text ? `<p${cls ? ` class="${cls}"` : ""}>${esc(text)}</p>` : "");

  function form() {
    const opt = (v, label, sel) => `<option value="${esc(v)}"${sel ? " selected" : ""}>${esc(label)}</option>`;
    const years = [];
    for (let y = doc.last; y >= doc.first; y--) years.push(opt(y, String(y), y === choice.year));
    const radio = (v) => `<label><input type="radio" name="gm-vida-sex" value="${v}"${choice.sex === v ? " checked" : ""}> ${esc(t(`game.vida.sex.${v}`))}</label>`;
    return `<div class="gm-vida-form">
      <label>${esc(t("game.vida.province"))} <select class="gm-vida-prov">${provinces.map((c) => opt(c, provName(c), c === choice.prov)).join("")}</select></label>
      <label>${esc(t("game.vida.year"))} <select class="gm-vida-year">${years.join("")}</select></label>
      <fieldset class="gm-vida-sex"><legend>${esc(t("game.vida.sex"))}</legend>${[...V.SEXES, V.RANDOM].map(radio).join("")}</fieldset>
    </div>${para(t("game.vida.mapHint"), "muted gm-vida-hint")}`;
  }

  function stepHtml(s) {
    const [main, ...rest] = s.lines;
    const links = s.links.map((l) => `<a href="${esc(l.href)}" target="_blank" rel="noopener">${esc(l.label)}</a>`).join(" · ");
    return `<li class="gm-vida-step gm-vida-${s.kind}"><p class="gm-vida-main">${esc(main)}</p>${rest.map((x) => para(x, "gm-vida-fig")).join("")}
      ${s.fold.length ? `<details class="gm-vida-fold"><summary>${esc(t("game.vida.fold"))}</summary>${s.fold.map((x) => para(x)).join("")}${links ? `<p>${links}</p>` : ""}</details>` : ""}</li>`;
  }

  /** A thin bar from birth to death with a tick for the marriage and each child, a key for the ticks it has and the
   *  events with their years in its label. */
  function bar() {
    const end = Math.max(1, life.death.age), x = (a) => BAR.pad + (a / end) * (BAR.w - 2 * BAR.pad), mid = BAR.h / 2;
    const tall = { marriage: 9, child: 6 };
    const tick = (kind, at, y0 = mid) => `<line x1="${at}" x2="${at}" y1="${y0 - tall[kind]}" y2="${y0 + tall[kind]}" class="gm-vida-tick gm-vida-tick-${kind}"/>`;
    const ticks = V.marks(life).map((m) => (m.kind === "birth" || m.kind === "death"
      ? `<circle cx="${x(m.age)}" cy="${mid}" r="4" class="gm-vida-dot"/>` : tick(m.kind, x(m.age)))).join("");
    const kids = life.children.map((c) => c.year);
    const events = [life.marriage?.year != null ? t("game.vida.bar.mar", { year: life.marriage.year }) : "",
      kids.length ? t("game.vida.bar.kids", { n: kids.length, years: kids.join(", ") }) : ""].filter(Boolean);
    const label = [t("game.vida.bar", { from: life.year, to: life.death.year }), ...events].join("; ");
    const key = (kind, text) => `<span><svg viewBox="0 0 6 20" aria-hidden="true">${tick(kind, 3, 10)}</svg>${esc(text)}</span>`;
    const keys = [life.marriage?.year != null ? key("marriage", t("game.vida.key.mar")) : "",
      kids.length ? key("child", t("game.vida.key.child")) : ""].join("");
    return `<figure class="gm-vida-bar"><svg viewBox="0 0 ${BAR.w} ${BAR.h}" role="img" aria-label="${esc(label)}">
      <line x1="${x(0)}" x2="${x(end)}" y1="${mid}" y2="${mid}" class="gm-vida-line"/>${ticks}</svg>
      <figcaption class="muted"><span>${life.year}</span>${keys ? `<span class="gm-vida-key">${keys}</span>` : ""}<span>${life.death.year}</span></figcaption></figure>`;
  }

  function render(into = el) {
    el = into;
    if (!el) return;
    if (!mark) highlight();
    let body = para(t("game.vida.intro"), "muted") + form() + para(note, "gm-vida-note");
    const wait = drawing ? " disabled" : "";
    if (!life) body += `<div class="gm-buttons"><button type="button" class="btn gm-vida-tell"${wait}>${esc(t("game.vida.tell"))}</button></div>`;
    else {
      const all = V.steps(doc, file, life, { provName: provName(life.prov) });
      const n = Math.min(shown, all.length), done = n >= all.length;
      body += `<ol class="gm-vida-steps">${all.slice(0, n).map(stepHtml).join("")}</ol>`;
      if (done) {
        body += bar() + para(V.closing(provName(life.prov)), "muted")
          + para(t("game.vida.source", { vintage: doc.vintage }), "muted gm-vida-source");
      }
      body += `<div class="gm-buttons">
        ${done ? "" : `<button type="button" class="btn gm-vida-next">${esc(t("game.vida.next"))}</button>
          <button type="button" class="btn gm-vida-all">${esc(t("game.vida.all"))}</button>`}
        <button type="button" class="btn gm-vida-again"${wait}>${esc(t("game.vida.again"))}</button>
        ${done ? `<button type="button" class="btn gm-vida-share">${esc(t("game.vida.share"))}</button>` : ""}</div>`;
    }
    if (drawing) body += para(t("game.vida.loading"), "muted gm-vida-drawing");
    el.innerHTML = `<section class="gm-vida">${body}</section>`;
    wire();
  }

  function wire() {
    const q = (sel) => el.querySelector(sel);
    q(".gm-vida-prov").onchange = (e) => pick({ prov: e.target.value }, true);
    q(".gm-vida-year").onchange = (e) => pick({ year: +e.target.value });
    q(".gm-vida-sex").onchange = (e) => pick({ sex: e.target.value });
    const draw = () => tell({ ...choice, seed: V.newSeed() });
    const tellBtn = q(".gm-vida-tell");
    if (tellBtn) tellBtn.onclick = draw;
    const again = q(".gm-vida-again");
    if (again) again.onclick = () => {
      note = "";
      draw();
    };
    const next = q(".gm-vida-next");
    if (next) next.onclick = () => {
      shown++;
      render();
      el.querySelector(".gm-vida-step:last-child")?.scrollIntoView?.({ block: "nearest" });
    };
    const all = q(".gm-vida-all");
    if (all) all.onclick = () => {
      shown = Infinity;
      render();
    };
    const share = q(".gm-vida-share");
    if (share) share.onclick = async () => {
      const text = V.shareText(doc, life, { provName: provName(life.prov), url: shareLink() });
      app.ui.toast(t((await copyText(text)) ? "game.vida.copied" : "game.copyFailed"));
    };
  }

  function leave() {
    token++;
    drawing = false;
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
    el = null;
  }

  return { render, click, open, leave };
}
