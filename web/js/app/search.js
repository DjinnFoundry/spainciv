// Top-bar search over cities and states, the people of a map that has them (addPeople) and its municipalities
// (addMunicipalities, app/municipalities.js): prefix matches first, then word-prefix, then substring; ties by population
// (people, who have none, keep their file's order: most famous first). A place matches by each of its nameKeys() (a
// name in two languages by either, with or without its article), a person by name and birthplace. norm() and
// nameKeys() are shared with the place search of web/js/ext/vuelta.
import { esc, popShort } from "../format.js";
import { icon } from "../ui/icon.js";
import { country } from "./country.js";
import { t } from "../i18n.js";

export const norm = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
// A leading article a name is also found without, as in «A Coruña», «L'Hospitalet», «Es Mercadal» (after norm()).
const ARTICLE = /^(?:a|o|os|as|el|la|los|las|l|les|els|es|sa|ses) (?=\S)/;
/** The names a place is found by: each part of a name in two languages («Donostia/San Sebastián»), with and without
 *  its leading article, normalised. */
export const nameKeys = (name) =>
  String(name).split("/").map(norm).filter(Boolean).flatMap((n) => (ARTICLE.test(n) ? [n, n.replace(ARTICLE, "")] : [n]));
const MAX = 8;
const ICONS = {
  city: () => icon("pop", "🏙️", { size: 16 }),
  state: () => icon("terrain", "🗺️", { size: 16 }),
  person: () => icon("l-great-people", "⭐", { size: 16 }),
  municipality: () => icon("l-people", "🏘️", { size: 16 }),
};
// What onPick receives for each kind of entry.
const PICKS = {
  city: (e) => ({ kind: "city", city: e.city }),
  state: (e) => ({ kind: "state", index: e.index }),
  person: (e) => ({ kind: "person", person: e.person }),
  municipality: (e) => ({ kind: "municipality", municipality: e.municipality }),
};

/**
 * opts: {cities, states (list of {name, abbr, population?}),
 *        onPick({kind: 'city'|'state'|'person'|'municipality', city?, index?, person?, municipality?}),
 *        onFirstInput()?: called once, at the first keystroke (the municipalities load then)}
 */
export function initSearch(opts) {
  const input = document.getElementById("search-input");
  const box = document.getElementById("search-results");
  if (!input || !box) return { focus() {}, close() {}, get isOpen() { return false; } };
  // The full placeholder only fits the wide search box; narrower ones say just "Search".
  const narrow = matchMedia("(max-width: 1120px)");
  const setPlaceholder = () => (input.placeholder = narrow.matches ? t("search.short") : t("page.search.placeholder"));
  setPlaceholder();
  narrow.addEventListener?.("change", setPlaceholder);

  const entries = [];
  for (const c of opts.cities || []) {
    entries.push({ kind: "city", city: c, name: c.name, keys: nameKeys(c.name), full: norm(c.full), pop: c.population || 0,
      sub: c.full || "", label: c.name });
  }
  (opts.states || []).forEach((s, index) => {
    if (!s) return;
    entries.push({ kind: "state", index, name: s.name, keys: nameKeys(s.name), full: norm(s.abbr), abbr: (s.abbr || "").toLowerCase(),
      pop: s.population || 0, sub: country().levels.region.one, label: s.name });
  });

  let results = [];
  let sel = -1;

  // 0 exact (or a state's abbreviation), 1 prefix, 2 word prefix, 3 word prefix of `full`, 4 anywhere, 5 anywhere in
  // `full`; -1 no match. An entry with several names (keys) takes the best.
  const nameScore = (n, q) => (n.startsWith(q) ? (n === q ? 0 : 1) : (" " + n).includes(" " + q) ? 2 : n.includes(q) ? 4 : -1);
  function score(e, q) {
    if (e.abbr && e.abbr === q) return 0;
    const own = e.keys.map((n) => nameScore(n, q)).filter((s) => s >= 0);
    if ((" " + e.full).includes(" " + q)) own.push(3);
    else if (e.full.includes(q)) own.push(5);
    return own.length ? Math.min(...own) : -1;
  }

  function query(q) {
    q = norm(q);
    if (!q) return [];
    const out = [];
    for (const e of entries) {
      const s = score(e, q);
      if (s >= 0) out.push([s, e]);
    }
    out.sort((a, b) => a[0] - b[0] || b[1].pop - a[1].pop);
    return out.slice(0, MAX).map((x) => x[1]);
  }

  function position() {
    const r = input.getBoundingClientRect();
    const width = Math.min(Math.max(r.width, 320), window.innerWidth - 16);
    box.style.top = r.bottom + 6 + "px";
    box.style.left = Math.max(8, Math.min(window.innerWidth - width - 8, r.left)) + "px";
    box.style.width = width + "px";
  }

  function render() {
    if (!results.length) {
      box.innerHTML = input.value.trim() ? `<div class="sr-empty">${t("search.none", { q: esc(input.value.trim()) })}</div>` : "";
      box.hidden = !input.value.trim();
      input.setAttribute("aria-expanded", String(!box.hidden));
      input.removeAttribute("aria-activedescendant");
      if (!box.hidden) position();
      return;
    }
    box.innerHTML = results
      .map((e, i) => `<div class="sr-item ${i === sel ? "sel" : ""}" role="option" id="sr-${i}" aria-selected="${i === sel}" data-i="${i}">
        <span class="sr-ic">${ICONS[e.kind]()}</span>
        <span class="sr-main"><b>${esc(e.label)}</b><span class="sr-sub">${esc(e.sub)}</span></span>
        <span class="sr-pop">${e.pop ? popShort(e.pop) : ""}</span></div>`)
      .join("");
    box.hidden = false;
    input.setAttribute("aria-expanded", "true");
    if (sel >= 0) input.setAttribute("aria-activedescendant", `sr-${sel}`);
    else input.removeAttribute("aria-activedescendant");
    position();
  }

  function choose(i) {
    const e = results[i];
    if (!e) return;
    close();
    input.value = "";
    input.blur();
    opts.onPick(PICKS[e.kind](e));
  }

  function close() {
    box.hidden = true;
    results = [];
    sel = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  // Re-run the query and select its first result.
  function refresh() {
    results = query(input.value);
    sel = results.length ? 0 : -1;
    render();
  }

  input.addEventListener("input", refresh);
  if (opts.onFirstInput) input.addEventListener("input", opts.onFirstInput, { once: true });
  input.addEventListener("focus", () => {
    if (input.value.trim()) refresh();
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!results.length) return;
      sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
      render();
      box.querySelector(".sel")?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (results.length) choose(Math.max(0, sel));
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      if (!box.hidden && input.value) { input.value = ""; close(); }
      else { close(); input.blur(); }
    }
  });
  input.addEventListener("blur", () => setTimeout(() => {
    if (document.activeElement !== input) close();
  }, 150));
  box.addEventListener("pointerdown", (e) => e.preventDefault()); // keep focus in the input
  box.addEventListener("click", (e) => {
    const it = e.target.closest(".sr-item");
    if (it) choose(+it.dataset.i);
  });
  box.addEventListener("pointermove", (e) => {
    const it = e.target.closest(".sr-item");
    if (it && +it.dataset.i !== sel) {
      sel = +it.dataset.i;
      box.querySelectorAll(".sr-item").forEach((x, i) => {
        x.classList.toggle("sel", i === sel);
        x.setAttribute("aria-selected", String(i === sel));
      });
    }
  });
  window.addEventListener("resize", () => !box.hidden && position());

  // Entries joined after the first query: the open results take them in.
  const added = () => {
    if (document.activeElement === input && input.value.trim()) refresh();
  };

  return {
    focus() {
      input.focus();
      input.select();
    },
    close() {
      close();
      input.blur();
    },
    query,
    // people: [{name, note, place, cell}] (personajes.json), searchable by name and birthplace.
    addPeople(people) {
      for (const p of people || []) {
        entries.push({ kind: "person", person: p, name: p.name, keys: [norm(p.name)], full: norm(p.place), pop: 0,
          sub: [p.note, p.place].filter(Boolean).join(" · "), label: p.name });
      }
      added();
    },
    // municipalities: municipalityEntries() of app/municipalities.js; `unit` names the level ("Municipio").
    addMunicipalities(municipalities, unit) {
      for (const m of municipalities || []) {
        entries.push({ kind: "municipality", municipality: m, name: m.name, keys: m.keys, full: "",
          pop: m.pop, sub: [unit, m.province].filter(Boolean).join(" · "), label: m.name });
      }
      added();
    },
    get isOpen() { return document.activeElement === input || !box.hidden; },
  };
}
