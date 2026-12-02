// The rules of «Paraguas sí o no» without the DOM (ext/paraguas/index.js uses them; tests/test_paraguas_js.py runs
// them in node). The lens comes from lenses.json (pipeline/build/spain_paraguas.py): `values` are the hex's days a year
// with 1 mm or more, `stations` [{cell, name, days}] AEMET's WMO normals on their hexes, `verdicts` [{min, text}] our
// convention from the most days down (DECISIONS E325).

/** Days in a year: «uno de cada N días» is this ÷ the hex's days. */
export const YEAR_DAYS = 365.25;

/** One wet day in how many: 365.25 ÷ days, or null without a day. */
export const every = (days) => (days > 0 && Number.isFinite(days) ? YEAR_DAYS / days : null);

/** The text of the first verdict whose `min` the days reach, or null. */
export function verdict(days, verdicts) {
  if (days == null || !Number.isFinite(days)) return null;
  return (verdicts ?? []).find((v) => days >= v.min)?.text ?? null;
}

/** cell → the stations on that hex. */
export function stationIndex(stations) {
  const by = new Map();
  for (const s of stations ?? []) by.set(s.cell, [...(by.get(s.cell) ?? []), s]);
  return by;
}
