// Tooltip lines a places_from file gives as rows (DECISIONS A470): the file carries the numbers, the map writes each
// line in the page's language from one template per form, `lines.<lines>.<form>` (i18n/<lang>/lines.js), so the
// English layer of the file is empty.
//
//   doc {lines: id, vars?: {name: value}, rows: [[form, ...args]], labels}
//
// A template's `{i}` or `{i:spec}` writes argument i of its row, `{name}` or `{name:spec}` a value of `vars`. A missing
// argument writes nothing (an optional tail). What a value writes:
//   number       a whole number in the country's locale ("10.364", "10,364"); `:1`, `:2` with that many decimals;
//                `:+`, `:+1` with its sign ("+2066", "−25", "0"); `:y` as a year ("2025")
//   `:month`     a month (1-12) by its name ("septiembre", "September")
//   `:place`     a municipality: an index into world.json's counties writes its name; a string is the name itself
//   `:and`       a list of places: "A, B y C", "A, B and C"; `:list` with commas only: "A, B, C"
//   string       as it is: a proper name the same in every language
//   [form, ...]  a line of its own form, whose own `{i}` are its own arguments; [[form, ...], ...] several, one after
//                another; `:cap` capitalises what it writes
import { t, lang } from "../i18n.js";
import { fixed } from "../format.js";
import { country } from "./country.js";

const MINUS = "\u2212";

/** "A, B y C" / "A, B and C", with the Spanish "e" before an i- sound ("Ávila e Ibiza"), as pipeline/core/lang.py
 *  and_list writes it. */
export function andList(names) {
  if (names.length < 2) return names.join("");
  const last = names[names.length - 1];
  const word = lang() === "es" ? (/^h?i(?![aeiouáéíóú])/i.test(last) ? "e" : "y") : "and";
  return `${names.slice(0, -1).join(", ")} ${word} ${last}`;
}

const monthName = (m) => new Intl.DateTimeFormat(country().locale, { month: "long", timeZone: "UTC" })
  .format(new Date(Date.UTC(2000, m - 1, 1)));

function signed(x, d) {
  const sign = x > 0 ? "+" : x < 0 ? MINUS : "";
  return sign + fixed(Math.abs(x), d);
}

/** The rows of `doc` as lines, in order. `counties` = world.json's counties ({name}), which a `:place` index names. */
export function placeLines(doc, counties) {
  const prefix = `lines.${doc.lines}.`;
  const vars = doc.vars || {};
  const place = (p) => (typeof p === "number" ? counties[p].name : show(p));

  function show(v, spec = "") {
    if (v == null) return "";
    if (Array.isArray(v)) {
      if (spec === "and") return andList(v.map(place));
      if (spec === "list") return v.map(place).join(", ");
      const s = Array.isArray(v[0]) ? v.map((x) => line(x)).join("") : line(v);
      return spec === "cap" ? s.charAt(0).toUpperCase() + s.slice(1) : s;
    }
    if (typeof v !== "number") return String(v);
    if (spec === "place") return place(v);
    if (spec === "y") return String(v);
    if (spec === "month") return monthName(v);
    if (spec[0] === "+") return signed(v, +spec.slice(1));
    return fixed(v, +spec);
  }

  function line([form, ...args]) {
    return t(prefix + form).replace(/\{(\w+)(?::([^}]+))?\}/g, (_, key, spec) =>
      show(/^\d+$/.test(key) ? args[+key] : vars[key], spec));
  }

  return doc.rows.map(line);
}
