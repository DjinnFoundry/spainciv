// The lens a URL write keeps while the page loads (app/api.js createHashState, DECISIONS A61, A65). A link can name a lens that an
// extension adds; until the extensions have installed, a write of the hash (the camera, the language key) would drop
// it before the extension reads it. So, while `ready` is false, a lens id from the URL that `known` (a Map or Set of
// lens ids) does not have yet stays; once ready, or for a lens the map already has, the active lens decides.
export function linkedLens(urlLens, known, ready) {
  return !ready && urlLens && !known.has(urlLens) ? urlLens : null;
}
