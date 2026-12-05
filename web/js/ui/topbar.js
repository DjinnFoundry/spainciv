import { esc } from "../format.js";
import { icon, glyph } from "./icon.js";
import { statDefs, fmtStat } from "./yieldReport.js";
import { hasString, t } from "../i18n.js";
import { country } from "../app/country.js";
import { initTopbarMenu } from "./topbarMenu.js";

/** What a top-bar figure counts, for its tooltip (DECISIONS E739): the map's own word for that figure
 *  (core.unit.<country>.<key>, Spain's R&D staff in full-time equivalents), else the word for its unit (core.unit.<unit>). */
export function statUnit(def) {
  const own = `core.unit.${country().id}.${def.key}`;
  if (hasString(own)) return t(own);
  return hasString(`core.unit.${def.unit}`) ? t(`core.unit.${def.unit}`) : "";
}

// The national stats are buttons: each opens its report (ui/yieldReport.js, wired in main.js).
export function renderTopbar(nation) {
  const items = statDefs(nation).map((d) => {
    const ic = d.yield ? glyph(d.yield, 17) : icon(d.iconId, d.emoji, { size: 17 });
    const value = fmtStat(d, d.value);
    const unit = statUnit(d);
    const tip = t(unit ? "core.topbar.tipUnit" : "core.topbar.tip", { name: d.name, unit, description: d.description });
    return `<button type="button" class="yield" data-report="${esc(d.key)}" aria-expanded="false" aria-haspopup="dialog" aria-controls="yield-report"
      title="${esc(tip)}" aria-label="${esc(t("core.topbar.aria", { name: d.name, value }))}">
      <span class="ico" style="color:${esc(d.color)}">${ic}</span><span style="color:${esc(d.color)}">${esc(value)}</span><span class="caret" aria-hidden="true"></span></button>`;
  });
  const el = document.getElementById("yields");
  el.innerHTML = items.join("");
  // When the bar is too narrow for every yield, the row scrolls on its own (fitBar's last step); a fade on the right
  // edge shows there is more.
  const check = () => el.classList.toggle("clipped", el.scrollWidth > el.clientWidth + 1);
  if (typeof ResizeObserver === "function") new ResizeObserver(check).observe(el);
  check();
  watchBarOverflow(document.getElementById("topbar"));
  initTopbarMenu(document.getElementById("topbar"));
  document.getElementById("turn").innerHTML = t("core.turn", { year: esc(nation.year ?? ""), vintage: esc(nation.vintage || "") });
}

// Above the phone layout every button must show. While the bar overflows, step #topbar[data-fit] up (style.css says
// what each step hides); the last step lets the yields row shrink, so the search and the buttons always fit.
export const FIT_STEPS = 3;
export function fitBar(bar, phone) {
  let step = 0;
  bar.dataset.fit = "0";
  if (!phone) while (step < FIT_STEPS && bar.scrollWidth > bar.clientWidth + 1) bar.dataset.fit = String(++step);
  return step;
}

// Phones scroll the whole bar sideways, and a desktop bar might still overflow. Mark which ends have more to show
// (.more-l / .more-r) so CSS can fade them: without a cue the buttons past the edge look absent.
function watchBarOverflow(bar) {
  if (!bar || bar.dataset.overflowWatch) return;
  bar.dataset.overflowWatch = "1";
  const phone = typeof matchMedia === "function" ? matchMedia("(max-width: 700px)") : null;
  let raf = 0;
  const update = () => {
    raf = 0;
    fitBar(bar, !!phone?.matches);
    const max = bar.scrollWidth - bar.clientWidth;
    bar.classList.toggle("more-l", max > 1 && bar.scrollLeft > 1);
    bar.classList.toggle("more-r", max > 1 && bar.scrollLeft < max - 1);
  };
  const queue = () => { if (!raf) raf = requestAnimationFrame(update); };
  bar.addEventListener("scroll", queue, { passive: true });
  addEventListener("resize", queue);
  if (typeof ResizeObserver === "function") {
    const ro = new ResizeObserver(queue);
    ro.observe(bar);
    for (const child of bar.children) ro.observe(child);
  }
  // Extensions add top-bar buttons, and the language switch rewrites their labels, later.
  if (typeof MutationObserver === "function") new MutationObserver(queue).observe(bar, { childList: true, subtree: true, characterData: true });
  queue();
}
