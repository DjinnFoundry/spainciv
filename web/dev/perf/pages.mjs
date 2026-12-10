// A local stand-in for Cloudflare Pages serving a packaged site (dist/<product>): the `_headers` rules of the folder
// (a path per line, `*` matching anything; its indented `Name: value` lines apply to the paths that match), Pages'
// default `Cache-Control: public, max-age=0, must-revalidate` for the rest, an ETag per file with 304 on a match,
// brotli (quality 5) for text when the browser accepts it, and Pages' clean URLs (/jugar serves jugar.html).
// HTTP/1.1 by default; with a certificate the browser trusts (`mkcert localhost`), HTTP/2 over TLS as Pages serves:
// over HTTP/1.1 a browser opens six connections, and with a phone's latency emulated (load.mjs --net fast4g) the
// number of files outweighs their bytes, which HTTP/2 does not (DECISIONS A488). Its numbers compare two local builds;
// they are not the site's.
//
//   node web/dev/perf/pages.mjs <port> <folder, e.g. dist/spainciv> [--cert localhost.pem --key localhost-key.pem]
import { createHash } from "node:crypto";
import { readFileSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { createSecureServer } from "node:http2";
import { extname, join, normalize } from "node:path";
import { brotliCompressSync, constants } from "node:zlib";

const [port, root, ...rest] = process.argv.slice(2);
if (!port || !root) throw new Error("usage: node pages.mjs <port> <folder> [--cert <pem> --key <pem>]");
const opt = (name) => (rest.includes(name) ? rest[rest.indexOf(name) + 1] : null);
const [cert, key] = [opt("--cert"), opt("--key")];

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "application/javascript", ".mjs": "application/javascript",
  ".css": "text/css; charset=utf-8", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg",
  ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8", ".xml": "application/xml", ".zip": "application/zip",
  ".woff2": "font/woff2", ".webp": "image/webp" };
const TEXT = /^(text\/|application\/(json|javascript|xml)|image\/svg)/;
const DEFAULT = { "cache-control": "public, max-age=0, must-revalidate" };

/** The `_headers` file as [[RegExp of the path, {name: value}]]. */
function rules(folder) {
  let text = "";
  try { text = readFileSync(join(folder, "_headers"), "utf8"); } catch { return []; }
  const out = [];
  for (const line of text.split("\n")) {
    if (!line.trim() || line.trim().startsWith("#")) continue;
    if (!/^\s/.test(line)) {
      const re = new RegExp("^" + line.trim().replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*") + "$");
      out.push([re, {}]);
    } else if (out.length) {
      const [name, ...value] = line.trim().split(":");
      out.at(-1)[1][name.trim().toLowerCase()] = value.join(":").trim();
    }
  }
  return out;
}

const RULES = rules(root);
const files = new Map(); // path → {body, br, etag}: read and compressed once

function file(path) {
  if (files.has(path)) return files.get(path);
  let f = null;
  for (const p of [path, path.endsWith("/") ? path + "index.html" : path + ".html"]) {
    const full = normalize(join(root, p));
    if (!full.startsWith(normalize(root))) break;
    try {
      if (!statSync(full).isFile()) continue;
    } catch { continue; }
    const body = readFileSync(full), type = TYPES[extname(full)] ?? "application/octet-stream";
    f = { body, type, etag: `"${createHash("md5").update(body).digest("hex")}"`,
      br: TEXT.test(type) ? brotliCompressSync(body, { params: { [constants.BROTLI_PARAM_QUALITY]: 5 } }) : null };
    break;
  }
  files.set(path, f);
  return f;
}

function serve(req, res) {
  const path = decodeURIComponent(new URL(req.url, "http://x").pathname);
  const f = file(path);
  if (!f) return res.writeHead(404, { "content-type": "text/plain" }).end("not found");
  const headers = { ...DEFAULT, "content-type": f.type, etag: f.etag };
  for (const [re, h] of RULES) if (re.test(path)) Object.assign(headers, h);
  if (req.headers["if-none-match"] === f.etag) return res.writeHead(304, headers).end();
  let body = f.body;
  if (f.br && /\bbr\b/.test(req.headers["accept-encoding"] ?? "")) {
    body = f.br;
    headers["content-encoding"] = "br";
    headers.vary = "accept-encoding";
  }
  headers["content-length"] = body.length;
  res.writeHead(200, headers).end(req.method === "HEAD" ? undefined : body);
}

const server = cert && key
  ? createSecureServer({ cert: readFileSync(cert), key: readFileSync(key), allowHTTP1: true }, serve)
  : createServer(serve);
const scheme = cert && key ? "https" : "http";
server.listen(+port, "127.0.0.1", () => console.log(`${root} as Pages serves it on ${scheme}://localhost:${port}/`));
