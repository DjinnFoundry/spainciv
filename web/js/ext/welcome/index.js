// «Por dónde empezar» / «Where to start», for a country whose page settings say `welcome: true` (DECISIONS A113,
// E327, E328): two lines on how the map works (the lenses, the panel) and three doors, to the daily game, to «¿Dónde te mudarías?» and to the advisors, each shown
// only when the map has it (model.js). It opens by itself on a plain visit until the visitor closes it once (the mark
// is kept in localStorage, `<product>.welcome`); a link that opens a view skips it without marking it. The help
// dialog gets a button to open it again.
//
// The card is built here (index.html is the United States' page) as a modal dialog: focus goes to the first door and
// Tab stays inside; while it is open every key stops at a document listener in the capture phase, wherever focus is
// (a click on the card's text leaves it on the body), so the map's shortcuts (WASD, L, /, ?) do not run under it;
// Esc, the ✕, «Ir al mapa» and a click outside close it, and focus goes back to where it was, or to the help button
// when that place is now hidden (the help dialog's own button). A door closes the card, then opens its target and
// moves focus to the panel it opened.
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { glyph, icon } from "../../ui/icon.js";
import * as M from "./model.js";

const storage = () => {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
};

const el = (tag, className, text) => {
  const e = document.createElement(tag);
  if (className) e.className = className;
  if (text) e.textContent = text;
  return e;
};

// The icon of the top-bar button that opens the same thing, so the door shows where to find it later.
const buttonIcon = (id) => document.getElementById(id)?.querySelector("svg")?.outerHTML ?? "";

// The first panel a door opened (the game, the lens panel, the advisors all dock beside the map).
function focusDock() {
  const dock = [...document.querySelectorAll(".app-dock")].find((d) => !d.hidden);
  if (!dock) return;
  if (!dock.hasAttribute("tabindex")) dock.setAttribute("tabindex", "-1");
  dock.focus({ preventScroll: true });
}

export function install(app) {
  if (!country().welcome) return null;
  const product = country().product;
  const startHash = globalThis.location?.hash ?? ""; // before the app writes its own state into the URL
  const icons = {
    game: () => buttonIcon("btn-game"),
    mudarte: () => glyph(app.lensById.get("mudarte"), 24),
    advisors: () => buttonIcon("btn-advisors"),
  };
  let modal = null, restore = null;

  // Every key while the card is open: Esc closes it, Tab cycles its buttons, and nothing reaches the map.
  function onKey(e) {
    e.stopPropagation(); // the map's shortcuts (main.js, on window) wait until the card is closed
    if (e.key === "Escape") {
      e.preventDefault();
      close();
    } else if (e.key === "Tab") {
      const stops = [...modal.querySelectorAll("button, a[href]")];
      const k = stops.indexOf(document.activeElement);
      e.preventDefault();
      stops[k < 0 ? (e.shiftKey ? stops.length - 1 : 0) : (k + (e.shiftKey ? -1 : 1) + stops.length) % stops.length]?.focus();
    }
  }

  // Where focus goes back: where it was; the page itself when it was nowhere; the help button when that place is gone
  // or inside something now hidden (the help dialog's own button).
  const visible = (node) => document.contains(node) && !node.closest?.("[hidden]");
  function close() {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    document.removeEventListener("keydown", onKey, true);
    M.remember(storage(), product);
    if (!restore || restore === document.body) document.activeElement?.blur?.();
    else (visible(restore) ? restore : document.getElementById("btn-help"))?.focus?.();
    restore = null;
  }

  function build(list) {
    const root = el("div", "modal welcome");
    root.hidden = true;
    const card = el("div", "welcome-card panel");
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-modal", "true");
    card.setAttribute("aria-labelledby", "welcome-title");
    card.setAttribute("aria-describedby", "welcome-lead");
    const x = el("button", "icon-btn wc-close");
    x.type = "button";
    x.innerHTML = icon("close", "✕", { size: 13 });
    x.setAttribute("aria-label", t("welcome.close"));
    x.addEventListener("click", close);
    const title = el("h2", "", t("welcome.title"));
    title.id = "welcome-title";
    const lead = el("p", "wc-lead", t("welcome.lead"));
    lead.id = "welcome-lead";
    // How the map works, before the doors: the lenses and the panel (the game's door says how it plays).
    const how = el("ul", "wc-how");
    for (const key of ["welcome.how.lenses", "welcome.how.panel"]) {
      const li = el("li");
      li.innerHTML = t(key); // our own string, with a <b>
      how.appendChild(li);
    }
    const doors = el("div", "wc-doors");
    for (const d of list) {
      const b = el("button", "wc-door");
      b.type = "button";
      b.dataset.door = d.id;
      const ic = el("span", "wc-ic");
      ic.setAttribute("aria-hidden", "true");
      ic.innerHTML = icons[d.id]?.() ?? "";
      b.append(ic, el("span", "wc-title", d.title), el("span", "wc-body", d.body));
      b.addEventListener("click", () => {
        close();
        d.go();
        setTimeout(focusDock, 0); // after the panel's own microtasks
      });
      doors.appendChild(b);
    }
    const toMap = el("button", "btn wc-map", t("welcome.toMap"));
    toMap.type = "button";
    toMap.addEventListener("click", close);
    const foot = el("div", "wc-foot");
    foot.appendChild(toMap);
    card.append(x, title, lead, how, doors, foot);
    root.appendChild(card);

    root.addEventListener("click", (e) => {
      if (e.target === root) close();
    });
    return root;
  }

  function open() {
    const list = M.doors(app);
    if (!list.length) return false;
    modal?.remove();
    modal = build(list);
    document.body.appendChild(modal);
    restore = document.activeElement;
    modal.hidden = false;
    document.addEventListener("keydown", onKey, true);
    modal.querySelector(".wc-door")?.focus();
    return true;
  }

  // Always, so a visitor who arrived through a link can still open it.
  app.help?.addAction?.({ label: t("welcome.again"), onClick: open });
  app.on("extensions", () => {
    if (M.shouldShow({ flag: true, hash: startHash, storage: storage(), product, doors: M.doors(app) })) open();
  });
  return { open, close, get isOpen() { return !!modal && !modal.hidden; } };
}
