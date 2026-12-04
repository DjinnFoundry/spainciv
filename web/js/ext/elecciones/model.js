// The election selector's rules, without the DOM (ext/elecciones/index.js draws them; tests/test_elecciones_js.py runs
// them in node): which election a link names, the per-hex values of an election for each lens, the name of a list,
// the tooltip's lists, the order play steps through, and the coverage of an election in a few words.
//
// The files store land cells only, those with an owner in index order (pipeline/build/spain_elecciones.py
// land_cells), and a hex's tooltip as `per` pairs [list, share of the valid vote in ‰], -1 where there are fewer.

/** The lens id → the per-hex field of elecciones_votos.json it shows. */
export const FIELDS = { elecciones: "winner", participacion: "turnout", fragmentacion: "fragmentation" };

/** The index of the election a link names ("1982-10"), or null for anything that is not one of `ids`. */
export function parseElection(value, ids) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}$/.test(value)) return null;
  const k = ids.indexOf(value);
  return k < 0 ? null : k;
}

/** Each cell's place among the land cells the files store, or -1 off the land. */
export function landIndex(owner) {
  const out = new Int32Array(owner.length).fill(-1);
  let j = 0;
  owner.forEach((o, c) => { if (o >= 0) out[c] = j++; });
  return out;
}

/** A land-cells array spread over every cell (null off the land): a fresh array. */
export function unpack(values, index) {
  return Array.from(index, (j) => (j < 0 ? null : values[j]));
}

/** The values each lens shows for election `k`: the latest election's are the lenses' own (`base`, from lenses.json),
 *  the others come from elecciones_votos.json (`votes`, which has every election but the latest; null while it
 *  loads: then null). Always fresh arrays for another election, so a switch replaces `values` rather than writing into
 *  the one on screen. */
export function valuesFor(k, latest, base, votes, index) {
  if (k === latest) return { ...base };
  const e = votes?.elections?.[k];
  if (!e) return null;
  return Object.fromEntries(Object.entries(FIELDS).map(([lens, field]) => [lens, unpack(e[field], index)]));
}

/** A list as the panel and the tooltip name it: its party's name in the legend (doc.parties) when it has one, else
 *  its siglas; a list that counts with another (PSC with PSOE) adds the other's name, "PSC (PSOE)", unless its siglas
 *  already name it ("PSE-EE (PSOE)", "PSE-EE/PSOE", "IU-EB" with IU). */
export function listLabel(lists, k, parties) {
  const name = (l) => (l.party != null && parties[l.party] ? parties[l.party].name : l.siglas);
  const l = lists[k];
  if (!l) return "?";
  if (l.head == null) return name(l);
  const head = name(lists[l.head]);
  return l.siglas.split(/[^\p{L}\p{N}]+/u).includes(head) ? l.siglas : `${l.siglas} (${head})`;
}

/** The tooltip's lists for land cell `j`: [{label, share}] of the election's most voted lists there (`top`, `per`
 *  pairs a cell), or null without a result. */
export function tipLists(top, j, per, lists, parties) {
  if (!top || j < 0) return null;
  const out = [];
  for (let t = 0; t < per; t++) {
    const k = top[(j * per + t) * 2];
    if (k == null || k < 0) break;
    out.push({ label: listLabel(lists, k, parties), share: top[(j * per + t) * 2 + 1] / 1000 });
  }
  return out.length ? out : null;
}

/** The elections play steps through, in order: from the one after `from` to the latest, or from the first when
 *  `from` is the latest already. */
export function playOrder(n, from) {
  const start = from >= n - 1 ? 0 : from + 1;
  return Array.from({ length: n - start }, (_, k) => start + k);
}

/** An election's coverage for the panel: municipalities in the file, the units that join several codes, today's
 *  municipalities without a result, the rows with more voters than census and what is left out. */
export function coverage(c) {
  return { municipalities: c.municipalities, merged: c.merged, noResult: c.no_result, overCensus: c.over_census ?? [],
    leftOut: c.left_out };
}

// --- the vote-share lens (DECISIONS E590-E592, E611) ------------------------------------------------------------------
// An election's `options` are its lists with enough of the vote, its blocs in each view and the rest: [{key, kind:
// "list" | "bloc" | "other", list?, bloc?, view?, share}], the most voted list first; data/elecciones_cuotas/<id>.json
// has one land-cells array per option, each hex's share of the valid vote in ‰. The blocs come in two views (A300):
// "territorial", keys "bloc:<id>", with the nationalists apart, and "familia", keys "familia:<id>", with them by their
// European family; a list option names its bloc in each view (`blocs`, {view: key}); elecciones.json's voto.blocs
// lists every bloc of both, [{id, key, view, name, short}].

/** The lens id of the vote-share lens. */
export const VOTE = "voto";

/** The index of the option `key` names in `options`, else 0 (the most voted list): a party the election lacks falls
 *  back to the first option, and keeps its key for the next election that has it. */
export function optionIndex(options, key) {
  const k = key == null ? -1 : options.findIndex((o) => o.key === key);
  return k < 0 ? 0 : k;
}

/** A key a link may carry: a party clave, "bloc:<id>", "familia:<id>" or "otros"; anything else is null. */
export function parseOption(value) {
  return typeof value === "string" && /^[\p{L}\p{N} .+¡!'-]{1,40}$|^(bloc|familia):[a-z]+$/u.test(value) ? value : null;
}

/** The view of the blocs an option key belongs to: "familia" for "familia:<id>", "territorial" for "bloc:<id>", null
 *  for a list or the rest (they are in both). */
export function viewOf(key) {
  return /^familia:/.test(key ?? "") ? "familia" : /^bloc:/.test(key ?? "") ? "territorial" : null;
}

// The blocs that have no namesake in the other view stand for each other: the nationalists apart and those of them
// without a European family.
const PAIRED = { territorial: "sin", sin: "territorial" };

/** The key that stands for `key` in `view` among an election's `options`, so that changing the view shows something
 *  of it: a bloc of the other view becomes the bloc of the same id, else its PAIRED one, else null, the election's
 *  most voted list (Centro in 1996 is only in the familia view); a list, or null for the most voted one, becomes its
 *  bloc in `view`, and stays if it has none there; the rest, or a bloc of `view` already, stay as they are. */
export function counterpart(options, key, view) {
  const from = viewOf(key);
  if (from === view) return key;
  if (!from) return options[optionIndex(options, key)].blocs?.[view] ?? key;
  const id = key.slice(key.indexOf(":") + 1);
  const mine = options.filter((o) => o.kind === "bloc" && o.view === view);
  return (mine.find((o) => o.bloc === id) ?? mine.find((o) => o.bloc === PAIRED[id]))?.key ?? null;
}

/** The share of option `k` per cell, 0–1 (null off the land or without a result): a fresh array. */
export function shareValues(file, k, index) {
  const shares = file?.shares?.[k];
  if (!shares) return null;
  return Array.from(index, (j) => (j < 0 || shares[j] == null ? null : shares[j] / 1000));
}

/** How the panel, the heading and the tooltip name an option; `short`, how the option picker names a bloc, under a
 *  group that names its view. */
export function optionLabel(option, lists, parties, voto, short = false) {
  if (!option) return "?";
  if (option.kind === "bloc") {
    const b = voto.blocs.find((x) => x.key === option.key);
    return (short ? b?.short : null) ?? b?.name ?? option.bloc;
  }
  if (option.kind === "other") return voto.others;
  return listLabel(lists, option.list, parties);
}
