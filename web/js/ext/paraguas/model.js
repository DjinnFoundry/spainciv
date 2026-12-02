// The rules of «Paraguas sí o no» without the DOM (ext/paraguas/index.js uses them; tests/test_paraguas_js.py runs
// them in node). The lens comes from lenses.json (pipeline/build/spain_paraguas.py): `values` are the hex's days a year
// with 1 mm or more, `stations` [{cell, name, days}] AEMET's WMO normals on their hexes, `verdicts` [{min, answer}] our
// convention from the most days down, and `year_days` the year «uno de cada N días» divides (DECISIONS E325).

/** One wet day in how many: yearDays ÷ days, or null without a day or a year. */
export const every = (days, yearDays) =>
  days > 0 && Number.isFinite(days) && yearDays > 0 ? yearDays / days : null;

/** Decimals to write «uno de cada N días» with: one below 3, where a tenth still means something, unless it rounds to a
 *  whole number; none from 3 up, on a figure the grid already puts somewhat high. */
export function everyDigits(n) {
  const tenth = Math.round(n * 10) / 10;
  return n < 3 && !Number.isInteger(tenth) ? 1 : 0;
}

/** The answer of the first verdict whose `min` the days reach, or null. */
export function verdict(days, verdicts) {
  if (days == null || !Number.isFinite(days)) return null;
  return (verdicts ?? []).find((v) => days >= v.min)?.answer ?? null;
}

/** cell → the stations on that hex. */
export function stationIndex(stations) {
  const by = new Map();
  for (const s of stations ?? []) by.set(s.cell, [...(by.get(s.cell) ?? []), s]);
  return by;
}
