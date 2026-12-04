// A local stand-in for the published site's transfer: proxies `pipeline serve` and compresses with brotli (quality 5)
// what the browser accepts it for, with the Cache-Control the site sends (pipeline/site.py HEADERS; Pages' default for
// the rest). HTTP/1.1, so its numbers are for comparing two local builds, not for quoting as the site's.
//
//   node web/dev/perf/brproxy.mjs <port> <upstream, e.g. http://127.0.0.1:9119>
import { createServer } from "node:http";
import { brotliCompressSync, constants } from "node:zlib";

const [port, upstream] = process.argv.slice(2);
if (!port || !upstream) throw new Error("usage: node brproxy.mjs <port> <upstream url>");
const TEXT = /^(text\/|application\/(json|javascript)|image\/svg)/;
const packed = new Map(); // url → [last-modified, compressed body]: compressed once per version of a file

createServer(async (req, res) => {
  const headers = {};
  for (const k of ["if-none-match", "if-modified-since", "range"]) if (req.headers[k]) headers[k] = req.headers[k];
  const r = await fetch(upstream + req.url, { headers }).catch(() => null);
  if (!r) return res.writeHead(502).end();
  const type = r.headers.get("content-type") ?? "";
  const out = { "content-type": type, "cache-control": "public, max-age=0, must-revalidate" };
  for (const k of ["etag", "last-modified"]) if (r.headers.has(k)) out[k] = r.headers.get(k);
  let body = Buffer.from(await r.arrayBuffer());
  if (r.status === 200 && TEXT.test(type) && /\bbr\b/.test(req.headers["accept-encoding"] ?? "")) {
    const key = out["last-modified"] ?? "", hit = packed.get(req.url);
    body = hit?.[0] === key && key ? hit[1] : brotliCompressSync(body, { params: { [constants.BROTLI_PARAM_QUALITY]: 5 } });
    packed.set(req.url, [key, body]);
    out["content-encoding"] = "br";
    out.vary = "accept-encoding";
  }
  out["content-length"] = body.length;
  res.writeHead(r.status, out).end(req.method === "HEAD" ? undefined : body);
}).listen(+port, "127.0.0.1", () => console.log(`brotli proxy on http://127.0.0.1:${port}/ → ${upstream}`));
