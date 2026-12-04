// The advisors' voices (DECISIONS A121, A122, E346, E347): a strip under an advisor's title (and at the top of the
// Economy panel's «Hacienda» section) where a literary or historical character says one line with one real figure,
// and, when the character has one, its real quote apart, with work, translator and link.
//
//   data/consejeros_<key>.json (pipeline/build/spain_consejeros.py): the ministry's characters and its lines, in turns
//   (the speaker changes at every step). A map whose page does not list the file (the US) gets nothing, not a request.
//
// The starting line is hash01(dayNumber(), salt(key)): the same all day, a different one per ministry; nothing is
// random. «Otra voz» goes to the next line. Who speaks and the line, with its one figure rounded (E370), are always
// shown; the exact figures with their source and year (the line's `fact`), the data's date, the line's notes, the map
// button, why the character speaks here and the real quote fold under «Fuente y contexto», closed at first so the
// panel's own figures stay in view, and a viewer who opens it keeps it open in this browser.
//
// A player who has met one of the advisor's requests in the daily game (web/js/favor.js, DECISIONS A144, E403) also
// hears the ministry's favor lines (`favor_lines`), added at the end of the turns and tagged as such. favor.js lives outside
// the game's folder, like day.js, and reads the game's localStorage entry through gameStore.js.
//
// The ministry's own file also remembers (DECISIONS A344, E653-E655): app.game.memory(key, doc), a hook the game sets
// at run time (so nothing here imports the game, A144), gives what the advisor recalls from the player's logbook. The
// strip then opens on a line about the remembered place when the ministry has one, and says the memory above that
// first line only, tagged, with its exact figure, its date and a map button in the fold; «Otra voz» leaves it behind.
// Each opening of the panel is noted (app.game.visited) so an advisor can say how long the player stayed away.
// The strip does not wait long for the memory (MEMORY_WAIT): one that comes later joins the first line when it arrives.
import { esc } from "./util.js";
import { lensButton } from "./view.js";
import { t } from "../../../i18n.js";
import { country } from "../../../app/country.js";
import { hash01 } from "../../../hex.js";
import { dayNumber } from "../../../day.js";
import { levelOf, readFavor } from "../../../favor.js";

export const fileOf = (key) => `consejeros_${key}`;
/** How long the strip waits for the advisor's memory before it draws without it (ms; a convention of the page). */
export const MEMORY_WAIT = 150;
/** Whether this map has the ministry's voices (the page lists its data files: pipeline/site.py). */
export const hasVoice = (key) => !!country().data?.includes(fileOf(key));

/** A small number for a ministry key (FNV-1a), so each ministry starts the day on its own line. */
export function salt(key) {
  let h = 0x811c9dc5;
  for (const ch of key) h = Math.imul(h ^ ch.codePointAt(0), 0x01000193) >>> 0;
  return h % 100003;
}
/** The day's first line of a ministry with n lines. */
export const startIndex = (day, key, n) => (n > 0 ? Math.floor(hash01(day, salt(key)) * n) % n : 0);
/** The line after i (the lines are in turns, so the character changes). */
export const next = (i, n) => (n > 0 ? (i + 1) % n : 0);

/** The lines the strip goes round on day `day`: the ministry's, and its favor lines after them once the player's favor
 *  with the panel's advisor is at level 1 or more. The level counts the requests met before `day`, as the request tab
 *  does, so a request met today brings the voice tomorrow (E403). Only the file whose advisor is the panel (`key`)
 *  reads the favor: Hacienda's file, in the Economy panel, gets none. */
export function rotation(doc, key, day = dayNumber()) {
  const favor = doc.favor_lines || [];
  if (!favor.length || doc.advisor !== key) return doc.lines;
  return levelOf(readFavor([key]), key, day) >= 1 ? [...doc.lines, ...favor] : doc.lines;
}

const OPEN_KEY = "spainciv.advisors.voiceOpen";
/** Whether the strip's details start open: the viewer's last choice, else closed. */
export function startsOpen() {
  try {
    return localStorage.getItem(OPEN_KEY) === "1";
  } catch {
    return false; // storage blocked: closed
  }
}
function keepOpen(open) {
  try { localStorage.setItem(OPEN_KEY, open ? "1" : "0"); } catch { /* storage blocked: not kept */ }
}

/** A source's vintage as a reader reads it: an ISO date (2026-11-26) in the page's language (26 nov 2026). */
export function vintageText(vintage, locale) {
  return String(vintage).replace(/\b(\d{4})-(\d{2})-(\d{2})\b/g, (_, y, m, d) =>
    new Date(Date.UTC(+y, +m - 1, +d)).toLocaleDateString(locale, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }));
}

const MARKS = { es: ["«", "»"], en: ["“", "”"] };
// A quote that opens with a line of dialogue keeps its own marks (or dashes) and gets no outer ones.
const DIALOGUE = /^["«“\-—]/;

/** What the strip shows for a line, as plain strings: the character with its trait (or null; DECISIONS E516), the line,
 *  its fact (the exact figures and source) and its data label, and the quote (or null). `source` is the line's entry of sources.json (title, publisher, vintage). */
export function parts(line, character, lang, source = null) {
  const q = character.quote;
  const quote = q ? (() => {
    const translated = lang !== q.original_lang;
    const [open, close] = DIALOGUE.test(q.text) ? ["", ""] : MARKS[lang] || MARKS.en;
    return {
      text: q.text, open, close, url: q.url, work: q.work, locator: q.locator || "",
      credit: !translated ? null : lang === "en" && q.translator
        ? t("adv.voice.translatedBy", { name: q.translator.name, year: q.translator.year }) : t("adv.voice.ownTranslation"),
      original: translated ? q.original : null, originalLang: translated ? q.original_lang : null,
      citedIn: q.cited_in || null,
    };
  })() : null;
  return {
    id: line.id, name: character.name, initials: character.initials, fit: character.fit,
    tag: `${t(character.kind === "literario" ? "adv.voice.literary" : "adv.voice.historical")} · ${character.tagline}`,
    trait: character.trait || null,
    text: line.text, fact: line.fact || null,
    data: source?.vintage || source?.title
      ? t("adv.voice.data", { vintage: vintageText(source.vintage || source.title, country().locale) }) : t("adv.voice.dataBare"),
    caveat: line.caveat || null, lens: line.lens || null, open: line.open || null, place: line.place || null, quote,
  };
}

function quoteHtml(q, lang) {
  if (!q) return "";
  const orig = q.original ? `<p class="adv-voice-orig" lang="${esc(q.originalLang)}"><span class="k">${esc(t("adv.voice.original"))}</span> ${esc(q.original)}</p>` : "";
  const cite = [q.locator && esc(q.locator), q.credit && esc(q.credit),
    q.citedIn && esc(q.citedIn),
    `<a href="${esc(q.url)}" target="_blank" rel="noopener">${esc(t("adv.voice.link"))}</a>`].filter(Boolean).join(" · ");
  return `<div class="adv-voice-quote">
    <p class="adv-voice-k">${esc(t("adv.voice.quoteOf", { work: q.work }))}</p>
    <blockquote cite="${esc(q.url)}" lang="${esc(lang)}">${esc(q.open)}${esc(q.text)}${esc(q.close)}</blockquote>
    ${orig}<p class="adv-voice-cite">${cite}</p>
  </div>`;
}

/** The memory's part of the fold (E655): its exact figures and source, where it comes from, and the map button's place. */
function memoryFold(mem) {
  const from = t(mem.kind === "away" ? "adv.voice.memoryAway" : "adv.voice.memoryFrom", { date: mem.date });
  return `<div class="adv-voice-memory-more">
    ${mem.exact.map((x) => `<p class="adv-voice-fact">${esc(x)}</p>`).join("")}
    ${mem.source ? `<p class="adv-voice-src">${esc(mem.source)}</p>` : ""}
    <p class="adv-voice-src">${esc(from)}</p>
    ${mem.place ? `<div class="adv-voice-memory-acts"></div>` : ""}
  </div>`;
}

/** Fill `host`, an empty element, with the ministry's voice strip; the strip's class and look come only with its
 *  content. On a map without the file, or when it does not load or has no lines, the host is removed and this returns
 *  null: nothing shows while the file loads, and nothing stays if it fails. */
export async function mountVoice(host, ctx, key) {
  if (!host) return null;
  const drop = () => { host.remove?.(); return null; };
  if (!hasVoice(key)) return drop();
  const { app } = ctx;
  const doc = await app.loadData(fileOf(key)).catch(() => null);
  if (!host.isConnected) return null;
  if (!doc?.lines?.length) return drop();
  const lang = country().lang;
  const chars = new Map(doc.characters.map((c) => [c.id, c]));
  const lines = rotation(doc, key), favor = new Set(doc.favor_lines || []);
  const n = lines.length;
  const own = doc.advisor === key; // only the panel's own file remembers (Hacienda's, in Economía, never)
  const game = app.game;
  const recalled = own && game?.memory ? game.memory(key, doc).catch(() => null) : null;
  if (own) game?.visited?.(key)?.catch?.(() => {});
  // The memory gets MEMORY_WAIT ms to arrive before the strip draws; one that comes later is added while the strip still
  // shows its first line, so a slow lens file never holds the strip back.
  let mem = recalled ? await Promise.race([recalled, new Promise((ok) => setTimeout(ok, MEMORY_WAIT, null))]) : null;
  if (!host.isConnected) return null;
  const hover = matchMedia("(hover: hover)").matches;
  let open = startsOpen();
  let moved = false; // «Otra voz» was pressed: a late memory no longer belongs
  const opening = (m) => {
    const about = m?.lineId ? lines.findIndex((l) => l.id === m.lineId) : -1;
    return about >= 0 ? about : startIndex(dayNumber(), key, n);
  };
  let i = opening(mem);
  host.classList.add("adv-voice");
  host.setAttribute("role", "region");
  host.setAttribute("aria-label", t("adv.voice.label"));
  host.style.setProperty("--adv", ctx.advisor?.color || "#c9a45c");

  // A button that outlines `place` ({cells} or {states}) on the map and frames it.
  const mapButton = (label, place) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "adv-mini adv-voice-map";
    b.textContent = label;
    b.addEventListener("click", () => {
      ctx.link.base({ cells: new Set(place.cells || []), states: new Set(place.states || []), dimOthers: true });
      ctx.link.frame();
    });
    return b;
  };

  const render = () => {
    const line = lines[i];
    const p = parts(line, chars.get(line.character), lang, ctx.data?.source?.(line.source));
    host.innerHTML = `<div class="adv-voice-who">
        <span class="adv-voice-mono" aria-hidden="true">${esc(p.initials)}</span>
        <span class="adv-voice-names"><b${hover ? ` title="${esc(p.fit)}"` : ""}>${esc(p.name)}</b><span class="adv-voice-tag">${esc(p.tag)}</span></span>
        <button type="button" class="adv-mini adv-voice-next">${esc(t("adv.voice.another"))}</button>
      </div>
      ${mem ? `<div class="adv-voice-memory"><p class="adv-voice-memory-tag">${esc(t("adv.voice.memoryTag"))}</p>
        <p class="adv-voice-memory-text">${esc(mem.text)}</p></div>` : ""}
      <p class="adv-voice-line" aria-live="polite">${esc(p.text)}</p>
      ${favor.has(line) ? `<p class="adv-voice-favor">${esc(t("adv.voice.favor", { role: t(`adv.${key}.role`) }))}</p>` : ""}
      <details class="adv-voice-more"${open ? " open" : ""}>
        <summary>${esc(t("adv.voice.more"))}</summary>
        ${mem ? memoryFold(mem) : ""}
        ${p.fact ? `<p class="adv-voice-fact">${esc(p.fact)}</p>` : ""}
        <p class="adv-voice-src">${esc(p.data)}${p.caveat ? ` · ${esc(p.caveat)}` : ""}</p>
        <div class="adv-voice-acts"></div>
        <p class="adv-voice-fit"><span class="adv-voice-k">${esc(t("adv.voice.why"))}</span> ${esc(p.fit)}</p>
        ${p.trait ? `<p class="adv-voice-fit">${esc(t(`adv.voice.trait.${p.trait.from}`, { word: p.trait.word, evidence: p.trait.evidence }))}</p>` : ""}
        ${quoteHtml(p.quote, lang)}
      </details>`;
    const more = host.querySelector(".adv-voice-more");
    // The parser's own open attribute fires a toggle too: only the viewer's change is kept.
    more.addEventListener("toggle", () => { if (more.open !== open) { open = more.open; keepOpen(open); } });
    const memActs = mem?.place && host.querySelector(".adv-voice-memory-acts");
    if (memActs) memActs.appendChild(mapButton(t("adv.voice.memoryMap", { place: mem.place.name }), mem.place));
    const acts = host.querySelector(".adv-voice-acts");
    const lb = p.lens && lensButton(app, p.lens, undefined, p.open);
    if (lb) acts.appendChild(lb);
    if (p.place) acts.appendChild(mapButton(t("adv.voice.onMap"), p.place));
    if (!acts.children.length) acts.remove();
    host.querySelector(".adv-voice-next").addEventListener("click", () => {
      mem = null; // the memory goes with the first line
      moved = true;
      i = next(i, n);
      render();
      host.querySelector(".adv-voice-next")?.focus();
    });
  };
  render();
  if (recalled && !mem) {
    recalled.then((m) => {
      if (!m || moved || !host.isConnected) return;
      mem = m;
      i = opening(m);
      render();
    });
  }
  return { get index() { return i; } };
}
