// A local Unciv multiplayer file server: the protocol of Unciv's own UncivServer
// (server/src/com/unciv/app/server/UncivServer.kt), the routes a client uses with authentication off. Unciv on a
// desktop or phone sets it under Options › Multiplayer › Server and plays the agent's games like any online game; the
// agent's side writes the same folder (engine.js). Games are opaque text to the server, as they are to Unciv's.
//   GET /isalive               {"authVersion":0,"chatVersion":0}: no passwords, no chat
//   GET /files/<id>            the stored text, or 404
//   PUT /files/<id>            stores the body (a UUID, optionally with _Preview; 32 MiB at most)
//   GET /auth                  200: with authentication off every user id is accepted
import { createServer } from "node:http";
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { join } from "node:path";

export const MAX_BYTES = 32 * 1024 * 1024;
const NAME = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(_Preview)?$/i;

export function uncivFileServer(dir) {
  const server = createServer(async (req, res) => {
    const send = (code, body = "", type = "text/plain") => { res.writeHead(code, { "content-type": type }); res.end(body); };
    try {
      const path = new URL(req.url, "http://x").pathname;
      if (req.method === "GET" && path === "/isalive") return send(200, JSON.stringify({ authVersion: 0, chatVersion: 0 }), "application/json");
      if (path === "/auth") return send(200);
      const m = /^\/files\/([^/]+)$/.exec(path);
      if (!m) return send(404, "Not found");
      const name = decodeURIComponent(m[1]);
      if (!NAME.test(name)) return send(400, "Invalid game filename!");
      const file = join(dir, name);
      if (req.method === "GET") {
        const text = await readFile(file, "utf8").catch(() => null);
        return text == null ? send(404, "File does not exist") : send(200, text);
      }
      if (req.method === "PUT") {
        const chunks = [];
        let size = 0;
        for await (const c of req) {
          size += c.length;
          if (size > MAX_BYTES) return send(413, "Game file is too large");
          chunks.push(c);
        }
        const tmp = `${file}.${process.pid}.tmp`;
        await writeFile(tmp, Buffer.concat(chunks));
        await rename(tmp, file);
        return send(200);
      }
      return send(405, "Method not allowed");
    } catch (err) {
      return send(500, String(err?.message || err));
    }
  });
  return {
    server,
    /** Listen on host:port; resolves with the URL Unciv's settings take. */
    async listen(port = 9255, host = "127.0.0.1") {
      await mkdir(dir, { recursive: true });
      await new Promise((ok, fail) => { server.once("error", fail); server.listen(port, host, () => { server.off("error", fail); ok(); }); });
      return `http://${host === "0.0.0.0" ? "<this machine's address>" : host}:${server.address().port}`;
    },
    close: () => new Promise((ok) => server.close(() => ok())),
  };
}
