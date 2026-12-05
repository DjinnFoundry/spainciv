// «Más» / "More": on a phone, the top bar's buttons (the extensions', Share, Help, the Almanac, the language switch)
// fold into a menu behind one button, instead of a row that scrolls past the edge of the screen (DECISIONS E736).
//
// The menu is .tb-buttons itself, so whatever adds a button there later (app.ui.addTopButton, ext/lang) lands in it;
// style.css lays it out as a list under the bar while #topbar has .menu-open, and hides the «Más» button above the
// phone width, where the row shows as before. It is a disclosure: the button says aria-expanded and aria-controls the
// list. Opening it moves focus to the first item; Esc closes it and gives focus back to «Más»; so does a click outside
// it, and so does focus moving out of it, without taking focus anywhere. Choosing an item closes it after the item's
// own handler has run, with focus on «Más» first, so a dialog the item opens (Share, Help, the Almanac) gives focus
// back there when it closes, not to a hidden button.
import { t } from "../i18n.js";
import { icon } from "./icon.js";

export const PHONE = "(max-width: 700px)";

/** Wire the menu. bar: #topbar; host: its .tb-buttons; phone: a MediaQueryList (matchMedia(PHONE) by default).
 *  Returns {toggle, open(), close(), isOpen}. */
export function initTopbarMenu(bar, host = bar?.querySelector(".tb-buttons"), phone = globalThis.matchMedia?.(PHONE)) {
  if (!bar || !host || bar.querySelector("#btn-more")) return null;
  host.id ||= "tb-buttons";
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.id = "btn-more";
  toggle.className = "btn tb-more";
  toggle.setAttribute("aria-expanded", "false");
  toggle.setAttribute("aria-controls", host.id);
  toggle.title = t("core.topbar.more.title");
  toggle.innerHTML = `${icon("more", "⋯", { size: 15 })}<span class="lbl">${t("core.topbar.more")}</span>`;
  bar.insertBefore(toggle, host);

  const items = () => [...host.querySelectorAll("button")].filter((b) => !b.hidden);
  const isOpen = () => bar.classList.contains("menu-open");
  function open() {
    if (isOpen()) return;
    bar.classList.add("menu-open");
    toggle.setAttribute("aria-expanded", "true");
    items()[0]?.focus();
  }
  function close(refocus = false) {
    if (!isOpen()) return;
    bar.classList.remove("menu-open");
    toggle.setAttribute("aria-expanded", "false");
    if (refocus) toggle.focus();
  }

  toggle.addEventListener("click", () => (isOpen() ? close(true) : open()));
  bar.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !isOpen()) return;
    e.preventDefault();
    e.stopPropagation(); // the map's own Esc (main.js) waits for the next one
    close(true);
  });
  // Before the item's handler (capture): focus on «Más», which is where that item's dialog gives it back.
  document.addEventListener("click", (e) => {
    if (isOpen() && host.contains(e.target)) toggle.focus();
  }, true);
  // After it (bubbling): the menu folds, and a popover the item placed under itself (Share) stays where it opened.
  host.addEventListener("click", (e) => {
    if (e.target.closest?.("button")) close();
  });
  document.addEventListener("pointerdown", (e) => {
    if (isOpen() && !host.contains(e.target) && !toggle.contains(e.target)) close();
  }, true);
  document.addEventListener("focusin", (e) => {
    if (isOpen() && !host.contains(e.target) && !toggle.contains(e.target)) close();
  }, true);
  phone?.addEventListener?.("change", () => close());
  return { toggle, open, close, get isOpen() { return isOpen(); } };
}
