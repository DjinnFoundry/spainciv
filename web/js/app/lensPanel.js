// A lens built in the browser that comes with a panel in the left dock (the fiesta calendar, the sun lens, the
// reservoirs, the climate of the month, «Bodas del mes», the timeline): picking the lens opens the panel, and closing
// either closes both. The panel is an app mode, so Esc closes it too. A panel can serve several lenses (the climate's four variables,
// the timeline's two views): picking any of them opens it, moving between them keeps it open, and any other lens
// closes it.
//
//   const panel = lensPanel(app, lens | [lens, ...], {mode, width, label, keeps, open(dock), close(), pick()})
//     label         the dock's accessible name (the first lens's name by default)
//     keeps         other lenses the panel shows (lenses.json's, that a game request or an advisor may put on): picking
//                   one keeps the open panel open, but never opens it
//     open(dock)    fill the dock (it is empty and on screen, one of the lenses already active)
//     close()       forget what the panel holds; the dock is emptied and hidden after it
//     pick()        the lens the panel opens on when none of its lenses is active (the first by default)
//   panel.dock      the dock element while open, else null
//   panel.updateKey(lens, label)   draw the lens into the dock's panelKey(): the label as its caption, then its ramp
//                   and three of its legend ticks, or for a categorical lens the swatches its legend shows (the
//                   legend's hide_empty rule) and, when there are none, the lens's null_label
//   panelHead(title, closeLabel)   the panel's title row, with the close button
//   panelKey()                     a colour key for the panel, shown on phones only: there the dock is a bottom
//                                  sheet that covers the lens legend
// A link that names one of the lenses (#lens=<id>) opens it: the hash's lens key was read before the extension added
// the lens, or, for a lens of lenses.json, already made it the active one without a "lens" event the panel could hear.
// `leaving` keeps the mode's own lens change from re-entering it.
import { esc } from "../format.js";
import { categoryColor, categoryCounts, formatLensTick, isCategorical, shownCategories } from "../ui/lenses.js";

const CLASS = "lens-panel";
const KEY_TICKS = [[0, 0], [0.5, 2], [1, 4]]; // [position on the ramp, legend tick index] of the key's labels

export const panelHead = (title, closeLabel) => `<header class="${CLASS}-head"><h2>${esc(title)}</h2>
  <button type="button" class="icon-btn" data-close aria-label="${esc(closeLabel)}" title="${esc(closeLabel)}">✕</button></header>`;

export const panelKey = () =>
  `<div class="pk-key" role="img"><span class="pk-cap"></span><i class="pk-ramp"></i><div class="pk-ticks"></div></div>`;

// The key's caption is the label; the aria-label adds what the key shows, since a role="img" hides its text.
function drawKey(dock, lens, label, owner) {
  const key = dock?.querySelector(".pk-key");
  if (!key) return;
  const ramp = key.querySelector(".pk-ramp"), ticks = key.querySelector(".pk-ticks");
  key.querySelector(".pk-cap").textContent = label;
  const categorical = isCategorical(lens);
  key.classList.toggle("pk-swatches", categorical);
  ramp.hidden = categorical;
  if (categorical) {
    const shown = shownCategories(lens, categoryCounts(lens, owner)), names = shown.map((k) => lens.categories[k].name);
    ticks.innerHTML = shown.length
      ? shown.map((k, i) => `<span class="pk-cat"><i style="background:${esc(categoryColor(lens, k))}"></i>${esc(names[i])}</span>`).join("")
      : `<span>${esc(lens.null_label ?? "")}</span>`;
    key.setAttribute("aria-label", `${label}: ${shown.length ? names.join(", ") : lens.null_label ?? ""}`);
    return;
  }
  if (!lens.domain) return;
  const marks = KEY_TICKS.map(([p, k]) => formatLensTick(lens, p, k));
  ramp.style.background = `linear-gradient(90deg, ${lens.ramp.join(",")})`;
  ticks.innerHTML = marks.map((m) => `<span>${esc(m)}</span>`).join("");
  key.setAttribute("aria-label", `${label}: ${marks.join(", ")}`);
}

export function lensPanel(app, lensOrLenses, { mode, width = 360, label, keeps = [], open, close, pick }) {
  const lenses = [].concat(lensOrLenses);
  const mine = (l) => lenses.includes(l);
  const kept = (l) => mine(l) || keeps.includes(l);
  let dock = null, leaving = false;
  const onClick = (e) => e.target.closest?.("[data-close]") && app.setMode(null);

  app.on("lens", (l) => {
    if (mine(l)) {
      if (app.mode !== mode) app.setMode(mode);
    } else if (app.mode === mode && !leaving && !kept(l)) app.setMode(null);
  });

  app.registerMode(mode, {
    enter() {
      dock = app.ui.dock("left", { width, label: label ?? lenses[0].name });
      dock.classList.add(CLASS);
      dock.addEventListener("click", onClick);
      if (!mine(app.state.lens) && !mine(app.lensLoading)) app.setLens(pick?.() ?? lenses[0]); // one of ours may be on its way
      open(dock);
    },
    exit() {
      leaving = true;
      try {
        close?.();
        dock?.classList.remove(CLASS);
        dock?.removeEventListener("click", onClick);
        app.ui.undock("left");
        dock = null;
        if (mine(app.state.lens)) app.setLens(null);
        else if (mine(app.lensLoading)) app.setLens(app.state.lens); // one of ours on its way: it does not come
      } finally {
        leaving = false;
      }
    },
  });

  // In a microtask, so the caller has its panel (and its own hash keys registered) before the panel opens.
  queueMicrotask(() => {
    const linked = lenses.find((l) => l.id === app.hash.value("lens"));
    if (!linked) return;
    if (linked !== app.state.lens) app.setLens(linked);
    else if (app.mode !== mode) app.setMode(mode);
  });

  return {
    get dock() {
      return dock;
    },
    updateKey: (lens, label) => drawKey(dock, lens, label, app.w.raw.owner),
  };
}
