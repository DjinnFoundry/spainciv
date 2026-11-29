// What's new in the data, "Novedades" / "What's new", on a map whose data has novedades.json (Spain): what changed in
// the latest release of each source against the release before it (pipeline/build/spain_novedades.py).
//
//   top-bar button "btn-novedades", with a dot while the feed has items this browser has not opened
//   mode "novedades": the left dock (a bottom sheet on phones) with one card per item, newest data first; a click on
//     a headline or a line flies to its hexes or provinces and puts on the item's lens, and an item whose lens has
//     its own panel (the reservoirs) opens it there from its headline and its button (Back comes back to the feed);
//     a headline with nowhere to go is plain text
//   URL hash: #novedades (the feed), #novedades=padron-2025 (the feed on that item, which Share then shares)
// novedades.json loads after the first frame, since the dot needs its ids. The seen list is kept in localStorage,
// `<product>.novedades` = {seen: [ids]}; a first visit stores the ids there are and shows no dot or badge, and without
// storage there is no dot. The rules without DOM live in model.js.
import { country } from "../../app/country.js";
import { flyToMark } from "../../app/flyToCells.js";
import { panelHead } from "../../app/lensPanel.js";
import { t } from "../../i18n.js";
import { esc } from "../../format.js";
import * as M from "./model.js";

const MODE = "novedades";
const HASH_KEY = "novedades";
const FILE = "novedades";
const FLY_SCALE = 2.4; // css px per km at most when an item's hexes fly into view
const FEW = 3, FEW_SCALE = 5; // a line of FEW hexes or fewer (an airport, a municipality) flies in closer, to see its ring
const ICON = `<svg class="icon" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.6 2H4.4z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M10 20.5a2 2 0 0 0 4 0" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>`;

const storeKey = () => `${country().product}.novedades`;
const storage = () => {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null; // a sandbox that forbids even reading the property
  }
};

export function install(app) {
  if (!country().data?.includes(FILE)) return;
  let items = null; // novedades.json's items once loaded
  let fresh = new Set(); // the ids that were new when the feed last opened
  let selected = null, wanted = null; // the item shown, and the one a link asked for before the data arrived
  let dock = null, mark = null, loading = null;
  let putOn = null; // the lens the feed last put on, which an item without a lens takes off (the visitor's own stays)

  const btn = app.ui.addTopButton({
    id: "btn-novedades", label: t("novedades.button"), title: t("novedades.button.title"),
    onClick: () => app.setMode(app.mode === MODE ? null : MODE),
  });
  if (btn) btn.innerHTML = `${ICON}<span class="lbl">${esc(t("novedades.button"))}</span><i class="nv-dot" hidden></i>`;
  btn?.classList.add("nv-btn");
  btn?.setAttribute("aria-pressed", "false");
  app.on("mode", ({ name }) => btn?.setAttribute("aria-pressed", String(name === MODE)));

  function updateDot() {
    if (!btn || !items) return;
    const seen = M.firstVisit(storage(), storeKey(), items, M.readSeen(storage(), storeKey()));
    const on = M.showDot(items, seen);
    btn.querySelector(".nv-dot").hidden = !on;
    const n = M.newIds(items, seen.seen).length;
    const title = on ? t("novedades.button.unseen", { n }) : t("novedades.button.title");
    btn.title = title;
    btn.setAttribute("aria-label", title);
  }

  const load = () => (loading ||= app.loadData(FILE).then((d) => {
    items = Array.isArray(d?.items) ? d.items : [];
    updateDot();
    return items;
  }, (err) => {
    console.info(`${FILE}.json not loaded (${err?.message || err})`);
    return null;
  }));
  setTimeout(load, 0); // after the first frame: the dot must not hold the map back

  app.hash.register(HASH_KEY, {
    get: () => (app.mode === MODE ? selected ?? "1" : null),
    set(v) {
      const want = M.parseHash(v);
      if (!want) {
        if (app.mode === MODE) app.setMode(null);
        return;
      }
      wanted = want.id;
      if (app.mode !== MODE) app.setMode(MODE);
      else if (items && wanted !== selected) choose(M.pick(items, wanted)); // Back to the same item: no new flight
    },
  });

  app.registerMode(MODE, {
    enter() {
      app.clearSelection();
      dock = app.ui.dock("left", { width: 360, label: t("novedades.title") });
      dock.classList.add("nv-dock");
      dock.innerHTML = `${panelHead(t("novedades.title"), t("novedades.close"))}<p class="muted">${esc(t("novedades.loading"))}</p>`;
      dock.addEventListener("click", onClick);
      load().then((list) => {
        if (!dock) return; // closed meanwhile
        if (!list) {
          dock.querySelector("p.muted").textContent = t("novedades.loadError");
          return;
        }
        const seen = M.readSeen(storage(), storeKey());
        fresh = new Set(M.freshIds(list, seen));
        M.writeSeen(storage(), storeKey(), M.seenAfterOpening(list));
        updateDot();
        render();
        const first = M.pick(list, wanted);
        wanted = null;
        if (first) choose(first);
      });
    },
    exit() {
      if (mark && app.state.highlight === mark) app.setHighlight(null);
      mark = null;
      selected = null;
      putOn = null;
      dock?.removeEventListener("click", onClick);
      dock?.classList.remove("nv-dock");
      app.ui.undock("left");
      dock = null;
    },
  });

  // --- a click in the dock ----------------------------------------------------------------------------------------
  function onClick(e) {
    const el = e.target.closest?.("[data-close], [data-item], [data-open]");
    if (!el) return;
    if (el.hasAttribute("data-close")) return void app.setMode(null);
    const it = items?.[+(el.dataset.item ?? el.dataset.open)];
    if (!it) return;
    if (el.hasAttribute("data-open")) return void (location.hash = M.openHash(location.hash, it.open));
    choose(it, el.dataset.line == null ? null : it.lines[+el.dataset.line]);
  }

  /** Select an item (and one of its lines): fly to its place, put on its lens, write it in the link. */
  function choose(it, line = null) {
    if (!it || !dock) return;
    selected = it.id;
    const { highlight, lens } = M.action(it, line);
    const step = M.lensStep(lens && app.lensById.has(lens) ? lens : null, app.state.lens?.id ?? null, putOn);
    putOn = step.putOn;
    if (step.set !== undefined) app.setLens(step.set);
    if (mark && app.state.highlight === mark) app.setHighlight(null);
    mark = null;
    if (highlight) {
      const few = !highlight.states.size && highlight.cells.size <= FEW;
      mark = flyToMark(app, highlight, few ? FEW_SCALE : FLY_SCALE, { padTop: 24 + creditsBelowTopBar() });
    }
    const k = items.indexOf(it);
    dock.querySelectorAll(".nv-card[aria-current]").forEach((c) => c.removeAttribute("aria-current"));
    const el = dock.querySelector(`.nv-card[data-k="${k}"]`);
    el?.setAttribute("aria-current", "true");
    el?.scrollIntoView?.({ block: "nearest" });
    app.hash.update();
  }

  /** css px of the credits band that phones put just under the top bar, where the map's visible area still starts;
   *  0 where the band sits at the bottom (desktop) or there is none. */
  function creditsBelowTopBar() {
    const r = globalThis.document?.querySelector?.(".map-credits")?.getBoundingClientRect?.();
    return r?.height && r.top < app.cam.h / 2 ? Math.round(r.height) : 0;
  }

  // --- the dock ---------------------------------------------------------------------------------------------------
  const sourceOf = (id) => (app.data.sources || []).find((s) => s.id === id);
  const fmtDay = (iso) => {
    const d = new Date(iso);
    return Number.isNaN(+d) ? iso : d.toLocaleDateString(country().locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  };

  function sourceLine(it) {
    const s = sourceOf(it.source);
    if (!s) return "";
    const got = (s.files || []).map((f) => f.retrieved).filter(Boolean).sort().at(-1);
    const text = got ? t("novedades.source", { title: s.title, date: fmtDay(got) }) : s.title;
    return `<p class="nv-src">${esc(text)}</p>`;
  }

  function card(it, k) {
    const clickable = (a) => a.highlight || a.lens;
    const lensName = it.open ? app.lensById.get(it.open.lens)?.name : null;
    const openText = lensName ? esc(t("novedades.open", { lens: lensName })) : "";
    const title = `<b class="nv-title">${esc(it.title)}</b>`;
    const head = clickable(M.action(it))
      ? `<button type="button" class="nv-head" data-item="${k}" title="${esc(t("novedades.show"))}">${title}</button>`
      : lensName
        ? `<button type="button" class="nv-head" data-open="${k}" title="${openText}">${title}</button>`
        : `<div class="nv-head">${title}</div>`;
    const lines = it.lines.map((l, j) => {
      const text = esc(l.text);
      return clickable(M.action(it, l))
        ? `<li><button type="button" class="nv-line" data-item="${k}" data-line="${j}" title="${esc(t("novedades.show"))}">${text}</button></li>`
        : `<li><span class="nv-line">${text}</span></li>`;
    }).join("");
    const tag = it.tag ? `<span class="nv-tag">${esc(t(`novedades.${it.tag}`))}</span>` : "";
    const open = lensName ? `<button type="button" class="btn nv-open" data-open="${k}">${openText}</button>` : "";
    return `<li class="nv-card" data-k="${k}">
      <div class="nv-meta"><span class="nv-period">${esc(it.period)}</span>${fresh.has(it.id) ? `<span class="nv-new">${esc(t("novedades.new"))}</span>` : ""}${tag}</div>
      ${head}
      ${lines ? `<ul class="nv-lines">${lines}</ul>` : ""}
      ${sourceLine(it)}${open}
    </li>`;
  }

  function render() {
    if (!dock || !items) return;
    const kinds = [...new Set(items.map((it) => it.kind))];
    dock.innerHTML = `
      ${panelHead(t("novedades.title"), t("novedades.close"))}
      <p class="nv-intro">${esc(t("novedades.intro"))}</p>
      <ol class="nv-list">${items.map(card).join("")}</ol>
      <details class="nv-how"><summary>${esc(t("novedades.how"))}</summary>
        <ul>${kinds.map((k) => `<li>${esc(t(`novedades.how.${k}`))}</li>`).join("")}<li>${esc(t("novedades.how.lens"))}</li><li>${esc(t("novedades.how.dates"))}</li></ul>
      </details>`;
  }
}
