// Lens values that load the first time something needs them (DECISIONS A178-A180, docs/DATA_CONTRACTS.md). A lens of
// lenses.json with `"values_from": "lenses/<id>"` comes without `values`; data/lenses/<id>.json, `{values}`, holds
// them, and its `labels` and `names` when lenses.json leaves them out too (pipeline/build/lens_files.py; the names in
// the page's language through the file's overlay, A466). app.lensValues(ref)
// fetches that file once, however many ask at the same time, and sets `lens.values` (one per hex, a `values_by:
// "state"` lens spread over its states' hexes), `lens.labels` and `lens.names`, so whatever runs
// after the promise reads the lens as if it had always had them. Everything that reads a lens's values awaits it:
// painting a lens (main.js setLens waits before it switches), the game's clues, the encargos, the expeditions,
// «¿Dónde te mudarías?», the advisors, the comparisons. A lens built in the browser, or one lenses.json carries whole,
// resolves at once.

/** A lens with nothing to wait for: its values are in, or it has no file to bring them (no lens, the terrain, has
 *  none to read). */
export const valuesReady = (lens) => !lens || !lens.values_from || Array.isArray(lens.values);

/** One value per province (`values_by: "state"`) spread over the hexes through world.json's owner. */
export const spreadByState = (values, owner) => Array.from(owner, (o) => (o >= 0 ? values[o] ?? null : null));

/**
 * The accessor. fetchJSON(path) → Promise of the parsed data/<path>.json in the page's language (app/data.js
 * loadData); owner: world.json's; byId(id) → lens.
 * Returns lensValues(ref): ref a lens or an id → Promise<values | null>; a list of them → Promise<[values | null]>,
 * fetched in parallel. null for an unknown lens or a file that failed to load (logged; the next call tries again).
 */
export function createLensValues({ fetchJSON, owner, byId, warn = (...a) => console.warn(...a) }) {
  const loads = new Map(); // lens → Promise<values | null>, while it loads
  function one(ref) {
    const lens = typeof ref === "string" ? byId(ref) : ref;
    if (!lens) return Promise.resolve(null);
    if (valuesReady(lens)) return Promise.resolve(lens.values ?? null);
    if (!loads.has(lens)) {
      loads.set(lens, Promise.resolve().then(() => fetchJSON(lens.values_from)).then((doc) => {
        if (!Array.isArray(doc?.values)) throw new Error(`data/${lens.values_from}.json: no values`);
        // An extension may have put values of its own meanwhile (a month, a surname): those stay. The file may also
        // hold the lens's labels, its tooltip lines per hex, and the names they index, which come with the values.
        if (!valuesReady(lens)) {
          lens.values = lens.values_by === "state" ? spreadByState(doc.values, owner) : doc.values;
          for (const k of ["labels", "names"]) if (Array.isArray(doc[k])) lens[k] = doc[k];
        }
        return lens.values;
      }).catch((err) => {
        warn(`lens ${lens.id}: ${err.message}`);
        return null;
      }).finally(() => loads.delete(lens)));
    }
    return loads.get(lens);
  }
  return (ref) => (Array.isArray(ref) ? Promise.all(ref.map(one)) : one(ref));
}

/**
 * Which lens the map shows, when the one asked for has to load its values first (main.js; DECISIONS A178). The map
 * keeps the lens it shows until they are in, so the shown lens always has its values and nothing that reads it waits.
 * opts: {values (the accessor above), shown() → the lens on the map, show(lens) puts one on, loading(lens | null) says
 * which lens is on its way, failed(lens) when its values did not arrive}.
 *   set(lens)      show it (null: the terrain): at once when its values are in, else once they are, unless another
 *                  set() came meanwhile. A promise of the lens shown then.
 *   request(lens)  set(lens) unless it is already the current one: the shown lens, or the one on its way.
 *   current()      the lens on its way, else the shown one: what the link says and what a click toggles against.
 *   loading        the lens on its way, or null.
 */
export function createLensSwitch({ values, shown, show, loading = () => {}, failed = () => {} }) {
  let wanted, pending = null; // wanted: the lens on its way (undefined: none); pending: the promise of its set()
  const current = () => (wanted !== undefined ? wanted : shown());
  function set(lens) {
    if (valuesReady(lens)) {
      if (wanted !== undefined) {
        wanted = undefined;
        loading(null);
      }
      show(lens);
      return Promise.resolve(lens);
    }
    if (lens === wanted) return pending;
    wanted = lens;
    loading(lens);
    pending = values(lens).then((v) => {
      if (wanted !== lens) return shown(); // another lens was asked for meanwhile
      wanted = undefined;
      loading(null);
      if (v) show(lens);
      else failed(lens);
      return shown();
    });
    return pending;
  }
  function request(lens) {
    if (lens !== current()) return set(lens);
    return lens === wanted ? pending : Promise.resolve(shown());
  }
  return {
    set,
    request,
    current,
    get loading() { return wanted ?? null; },
  };
}
