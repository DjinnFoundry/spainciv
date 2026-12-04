// The site's data files for node, cached on disk: data/<path>.json from spainciv.djinnfoundry.com (or a local folder),
// revalidated with the ETag once per run, so a file is downloaded again only when the site changed it. The cache
// lives in $SPAINCIV_CACHE, else $XDG_CACHE_HOME/spainciv-mcp, else ~/.cache/spainciv-mcp.
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { join } from "node:path";
import { createHash } from "node:crypto";

export const SITE = "https://spainciv.djinnfoundry.com";

export const cacheDir = (env = process.env) => env.SPAINCIV_CACHE
  || join(env.XDG_CACHE_HOME || join(homedir(), ".cache"), "spainciv-mcp");

const keyOf = (url) => createHash("sha256").update(url).digest("hex").slice(0, 32);

/**
 * fetchJSON(path) for site.js. base: the site's URL or a local folder (a path, for an unpublished build); dir: the
 * cache folder. A file revalidated in this run is read from disk; offline, the cached copy is used as it is.
 */
export function cachedFetch({ base = SITE, dir = cacheDir(), fetchImpl = globalThis.fetch, userAgent = "spainciv-mcp" } = {}) {
  if (!/^https?:\/\//.test(base)) {
    return async (path) => JSON.parse(await readFile(join(base, `${path}.json`), "utf8"));
  }
  const fresh = new Set(); // urls revalidated in this run
  const ready = mkdir(dir, { recursive: true });
  return async (path) => {
    await ready;
    const url = `${base}/data/${path}.json`;
    const file = join(dir, `${keyOf(url)}.json`), meta = `${file}.meta`;
    const cached = await readFile(meta, "utf8").then(JSON.parse).catch(() => null);
    if (cached && fresh.has(url)) return JSON.parse(await readFile(file, "utf8"));
    let res;
    try {
      res = await fetchImpl(url, { headers: { "user-agent": userAgent, ...(cached?.etag ? { "if-none-match": cached.etag } : {}) } });
    } catch (err) {
      if (cached) return JSON.parse(await readFile(file, "utf8")); // offline: the copy we have
      throw new Error(`${url}: ${err.message}`);
    }
    if (res.status === 304 && cached) {
      fresh.add(url);
      return JSON.parse(await readFile(file, "utf8"));
    }
    if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
    const text = await res.text();
    const doc = JSON.parse(text);
    const tmp = `${file}.${process.pid}.tmp`;
    await writeFile(tmp, text);
    await rename(tmp, file);
    await writeFile(meta, JSON.stringify({ url, etag: res.headers.get("etag"), at: new Date().toISOString() }));
    fresh.add(url);
    return doc;
  };
}
