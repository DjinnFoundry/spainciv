// The phone's fold of the map's credit line, for a country whose page settings have `credits_fold` (DECISIONS E330,
// F137): pipeline/site.py wraps the data sources and usaciv's credit in `.mc-more`, which style.css hides on phones
// while the strip is `.foldable` and not `.open`; the licence notices are never folded. The strip starts open, so
// OpenStreetMap's credit is on screen when the map first paints, and folds by itself on the first pan, tap, zoom or
// map key, as the OSMF attribution guidelines allow; the button added here opens and closes it from then on. On wider
// screens the button is hidden and the whole line shows, as before.
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { esc } from "../../format.js";

// The keys main.js pans and zooms the map with.
const MAP_KEYS = new Set(["w", "a", "s", "d", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "+", "=", "-", "_"]);

export function install() {
  if (!country().credits_fold) return null;
  const strip = document.getElementById("map-credits");
  if (!strip?.querySelector(".mc-more")) return null;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "mc-toggle";
  btn.setAttribute("aria-controls", "map-credits");
  const show = (open) => {
    strip.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", String(open));
    btn.innerHTML = `${esc(t(open ? "credits.less" : "credits.more"))} <span aria-hidden="true">${open ? "▴" : "▾"}</span>`;
  };
  btn.addEventListener("click", () => show(!strip.classList.contains("open")));
  strip.classList.add("foldable");
  show(true);
  strip.appendChild(btn);

  // The strip's height where a phone puts it under the top bar, as --credits-h on <html>: what a phone pins under the
  // top bar (the city view's key, the map cards) goes below the strip instead of over its credits. 0 on wider
  // screens, where the strip sits at the bottom and its height is --credits-foot-h instead (the minimap clears it).
  const measure = () => {
    const r = strip.getBoundingClientRect?.();
    const top = r?.height && r.top < (globalThis.innerHeight ?? Infinity) / 2;
    const h = r?.height ? Math.round(r.height) : 0;
    document.documentElement?.style.setProperty("--credits-h", `${top ? h : 0}px`);
    document.documentElement?.style.setProperty("--credits-foot-h", `${top ? 0 : h}px`);
  };
  if (globalThis.ResizeObserver) new ResizeObserver(measure).observe(strip); // opening, folding, a new width
  else window.addEventListener("resize", measure);
  measure();

  // The first interaction with the map folds it, once.
  const map = document.getElementById("map");
  const fold = () => {
    map?.removeEventListener("pointerdown", fold);
    map?.removeEventListener("wheel", fold);
    window.removeEventListener("keydown", onKey);
    show(false);
  };
  const onKey = (e) => {
    const k = e.key?.length === 1 ? e.key.toLowerCase() : e.key;
    const target = e.target;
    if (MAP_KEYS.has(k) && (!target || target === document.body || target === map)) fold();
  };
  map?.addEventListener("pointerdown", fold, { passive: true });
  map?.addEventListener("wheel", fold, { passive: true });
  window.addEventListener("keydown", onKey);
  return btn;
}
