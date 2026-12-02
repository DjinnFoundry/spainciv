// The phone's fold of the map's credit line, for a country whose page settings have `phone_labels` (DECISIONS E330):
// pipeline/site.py wraps the data sources and usaciv's credit in `.mc-more`, which style.css hides on phones until the
// strip is `.open`; the licence notices are never folded. This adds the button that opens and closes it. On wider
// screens the button is hidden and the whole line shows, as before.
import { country } from "../../app/country.js";
import { t } from "../../i18n.js";
import { esc } from "../../format.js";

export function install() {
  if (!country().phone_labels) return null;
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
  show(false);
  strip.appendChild(btn);
  return btn;
}
