// A tab left open across a deploy (DECISIONS A480). A packaged site serves its scripts and data under names with their
// content's hash (pipeline/assets.py, A437), and a deploy removes the old names: a tab opened before it that later
// imports a module (an extension's panel) or fetches a hashed data file asks for a name the site no longer has. When
// that happens, recover() asks the server for the page without the cache; if it now loads another main.js, the site
// changed under the tab and the page reloads, once per version of the page (sessionStorage), so it can never loop.
// Offline, or on a page that is still the one served (a module that fails for another reason), nothing happens: the
// caller's own failure path (a null file, a panel that says it could not load) stays as it was.

const KEY = "stale-reload"; // sessionStorage: the main.js of the page that reloaded itself
const MAIN = /<script\b(?=[^>]*\btype="module")[^>]*\bsrc="([^"]+)"/;

/** The main.js the page `html` loads (its hashed name on a packaged site), or null. */
export const mainOf = (html) => MAIN.exec(html || "")?.[1] ?? null;

let pending = null;

/** Reload the page when the site was deployed again since it loaded: the served page loads another main.js. One check
 *  at a time; resolves to whether it reloaded. `env` replaces the browser in tests. */
export function recover(env = globalThis) {
  return (pending ||= check(env).finally(() => (pending = null)));
}

async function check({ document, location, fetch, sessionStorage }) {
  const mine = document?.querySelector?.('script[type="module"][src]')?.getAttribute("src");
  if (!mine || !fetch || !location) return false;
  let served;
  try {
    const r = await fetch(new URL("./", location.href).href, { cache: "no-store" });
    if (!r.ok) return false;
    served = mainOf(await r.text());
  } catch {
    return false; // offline: the old names may come back with the network, and a reload would show nothing
  }
  if (!served || served === mine) return false;
  try {
    if (sessionStorage.getItem(KEY) === mine) return false; // this page already reloaded once
    sessionStorage.setItem(KEY, mine);
  } catch {
    return false; // no storage, no guard: better a failed panel than a reload loop
  }
  location.reload();
  return true;
}

/** `load` (a dynamic import's promise) as it is; when it fails, recover() runs before the failure goes on. */
export const fresh = (load) => load.catch(async (err) => {
  await recover();
  throw err;
});
