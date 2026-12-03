// City View "Ciudadanos" in Spain: ten real, anonymous residents of the urban area from INE's 10 % sample of the
// 2021 census (vecinos.json; DECISIONS A168, E449-E451). The US keeps citizens.js; screen.js picks this module when
// the site lists vecinos.json.
//
//   vecinosHtml(m, data, set = 0) → HTML   figures, cards, the «Otros diez» button and the fold (undefined data: loading)
//   setHtml(entry, data, set) → HTML        one set of ten: the figures and their numbered cards
//   mountVecinos(host, m, data)             paints the figures, cycles the sets, links each figure and its card both ways
//
// The pipeline writes every sentence (pipeline/build/spain_vecinos.py); a card only joins its person's sentences.
// Workers whose occupation has a figure take that `workforce` figure and everyone else an `age` figure, with long or
// short hair by the card's sex: an art convention.
import { esc, int } from "../../format.js";
import { t } from "../../i18n.js";
import { figureCanvas, loadPainter } from "./figures.js";

const PARTS = ["who", "study", "work", "home"];

/** The sentences of a person, in order: who (sex, age and birth), education, activity, household (-1 = not said). */
export function sentences(person, phrases) {
  return PARTS.map((part, j) => (person.p[j] >= 0 ? phrases[part][person.p[j]] : null)).filter(Boolean);
}

const shownOf = (data) => data.rule?.shown || 10;
const setsOf = (entry, data) => Math.floor(entry.people.length / shownOf(data));

export function setHtml(entry, data, set) {
  const shown = shownOf(data);
  const people = entry.people.slice(set * shown, set * shown + shown);
  const figs = people.map((p, i) => `<span class="cv-fig" tabindex="0" role="img" data-i="${i}" data-row="${esc(p.row)}" data-k="${esc(p.fig)}" data-sex="${esc(p.sex || "")}" aria-label="${i + 1}. ${esc(data.phrases.who[p.p[0]] || "")}"></span>`).join("");
  const cards = people.map((p, i) => `<li class="vz-card" tabindex="0" data-i="${i}"><b class="vz-n">${i + 1}</b><span>${esc(sentences(p, data.phrases).join(" "))}</span></li>`).join("");
  return `<div class="cv-figs vz-figs" role="group" aria-label="${esc(t("cv.vz.figures"))}" style="--n:${people.length}">${figs}</div>
    <p class="vz-count">${t("cv.vz.set", { n: set + 1, of: setsOf(entry, data) })}</p>
    <ol class="vz-cards">${cards}</ol>`;
}

function foldHtml(entry, data) {
  const r = data.rule || {};
  const where = entry.munis < entry.members
    ? t("cv.vz.where", { munis: int(entry.munis), total: int(entry.members), min: int(r.min_municipality) })
    : t(entry.members === 1 ? "cv.vz.whereOne" : "cv.vz.whereAll");
  return `<details class="cv-more vz-fold"><summary>${t("cv.vz.fold")}</summary>
    <p class="cv-note">${t("cv.vz.numbers", { sample: int(entry.sample), eligible: int(entry.eligible), where })}</p>
    <p class="cv-note">${esc(r.text || "")}</p>
    <p class="cv-note">${t("cv.vz.how")}</p>
    <p class="cv-note">${t("cv.vz.source", { vintage: esc(data.vintage || "") })}</p>
  </details>`;
}

/** The section's content. data = vecinos.json (undefined while loading, null when it failed). */
export function vecinosHtml(m, data, set = 0) {
  if (data === undefined) return `<p class="muted cv-note">${t("cv.cz.loading")}</p>`;
  if (!data?.cities || !data.phrases) return `<p class="muted cv-note">${t("cv.cz.none")}</p>`;
  const entry = data.cities[m.city.id];
  if (!entry) return `<p class="muted cv-note vz-none">${t("cv.vz.none", { name: esc(m.city.name), min: int(data.rule?.min_municipality) })}</p>`;
  return `<p class="cv-lead">${t("cv.vz.lead", { name: esc(m.city.name) })}</p>
    <div class="vz-set" data-vz-set="${set}" aria-live="polite">${setHtml(entry, data, set)}</div>
    ${setsOf(entry, data) > 1 ? `<button type="button" class="vz-more" data-vz-more>${t("cv.vz.more")}</button>` : ""}
    ${foldHtml(entry, data)}`;
}

function paint(box) {
  const dpr = Math.min(3, Math.max(1, Math.round((globalThis.devicePixelRatio || 1) * 2) / 2));
  box.querySelectorAll(".vz-figs .cv-fig").forEach((el) => {
    const src = figureCanvas(el.dataset.row, el.dataset.k, 36, dpr, el.dataset.sex);
    const cv = document.createElement("canvas");
    cv.width = src.width;
    cv.height = src.height;
    cv.getContext("2d").drawImage(src, 0, 0);
    el.replaceChildren(cv);
  });
}

/** Paint the figures and wire the «Otros diez» button and the figure ↔ card highlight (hover, focus or tap on either). */
export function mountVecinos(host, m, data) {
  const entry = data?.cities?.[m.city.id];
  const box = host?.querySelector("[data-vz-set]");
  if (!entry || !box) return;
  let set = 0, pinned = null;
  const show = (i) => {
    const lit = i == null ? null : String(i);
    box.querySelectorAll("[data-i]").forEach((el) => el.classList.toggle("lit", el.dataset.i === lit));
    box.classList.toggle("focus", lit != null);
  };
  paint(box);
  loadPainter().then(() => { if (host.isConnected !== false) paint(box); });
  const more = host.querySelector("[data-vz-more]");
  if (more) more.addEventListener("click", () => {
    set = (set + 1) % setsOf(entry, data);
    box.innerHTML = setHtml(entry, data, set);
    box.dataset.vzSet = String(set);
    pinned = null;
    show(null); // the box survives the swap: drop the dimming of a figure pinned in the set before
    paint(box);
  });
  const hit = (e) => e.target?.closest?.(".cv-fig[data-i], .vz-card[data-i]");
  box.addEventListener("pointerover", (e) => { const el = hit(e); if (el) show(el.dataset.i); });
  box.addEventListener("pointerleave", () => show(pinned));
  box.addEventListener("focusin", (e) => { const el = hit(e); if (el) show(el.dataset.i); });
  box.addEventListener("focusout", () => show(pinned));
  // A tap pins a figure and its card (phones have no hover); another tap lets go. On a phone the card can sit a
  // screen below the figures: a tapped figure brings its card into view.
  box.addEventListener("click", (e) => {
    const el = hit(e);
    if (!el) return;
    pinned = pinned === el.dataset.i ? null : el.dataset.i;
    show(pinned);
    if (pinned != null && el.classList.contains("cv-fig")) {
      box.querySelector(`.vz-card[data-i="${pinned}"]`)?.scrollIntoView?.({ block: "nearest" });
    }
  });
}
