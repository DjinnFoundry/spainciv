// The read-only spainciv MCP server as a Cloudflare Worker, for clients that take a URL (claude.ai connectors,
// ChatGPT): the same tools as the stdio package (src/tools.js) minus the local-only Unciv ones, over MCP's Streamable
// HTTP transport, stateless (no session, no Durable Object): a game travels as a token in the tool calls. The data
// are the site's own static files, fetched from the Pages site with Cloudflare's cache in front.
import { WebStandardStreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js";
import { createSites } from "../src/site.js";
import { createServer, NAME, VERSION } from "../src/server.js";

/** data/<path>.json from the site, cached at the edge; a fresh parse per call, as site.js wants. */
const edgeFetch = (base, ttl) => async (path) => {
  const res = await fetch(`${base}/data/${path}.json`, { cf: { cacheTtl: ttl, cacheEverything: true } });
  if (!res.ok) throw new Error(`data/${path}.json: HTTP ${res.status}`);
  return res.json();
};

// What one call may ask: a tool call is a few hundred bytes, and a batch (JSON-RPC arrays, which MCP dropped in
// 2025-06-18) of more than a few calls is a way to spend the Worker's CPU, not a client's need.
export const MAX_BODY = 64 * 1024;
export const MAX_BATCH = 10;

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "POST, OPTIONS",
  "access-control-allow-headers": "content-type, accept, mcp-session-id, mcp-protocol-version, last-event-id",
  "access-control-expose-headers": "mcp-session-id, mcp-protocol-version",
};

const rpcError = (status, code, message, headers = {}) =>
  Response.json({ jsonrpc: "2.0", error: { code, message }, id: null }, { status, headers: { ...CORS, ...headers } });

/** The body as JSON, refused past MAX_BODY bytes (declared or read) or past MAX_BATCH messages: a Response when refused. */
async function readBody(request) {
  if (Number(request.headers.get("content-length")) > MAX_BODY) return rpcError(413, -32600, `Request body over ${MAX_BODY} bytes`);
  const reader = request.body?.getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    const { done, value } = reader ? await reader.read() : { done: true };
    if (done) break;
    size += value.byteLength;
    if (size > MAX_BODY) { await reader.cancel(); return rpcError(413, -32600, `Request body over ${MAX_BODY} bytes`); }
    chunks.push(value);
  }
  const bytes = new Uint8Array(size);
  chunks.reduce((at, c) => (bytes.set(c, at), at + c.byteLength), 0);
  let body;
  try { body = JSON.parse(new TextDecoder().decode(bytes)); } catch { return rpcError(400, -32700, "Parse error: the body is not JSON"); }
  if (Array.isArray(body) && body.length > MAX_BATCH) return rpcError(400, -32600, `A batch of ${body.length} messages: ${MAX_BATCH} at most`);
  return { body };
}

const withCors = (res) => {
  const out = new Response(res.body, res);
  for (const [k, v] of Object.entries(CORS)) out.headers.set(k, v);
  return out;
};

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
    if (url.pathname === "/" && request.method === "GET") {
      return Response.json({ name: NAME, version: VERSION, mcp: `${url.origin}/mcp`, docs: `${env.SITE_URL}/agentes.html` }, { headers: CORS });
    }
    if (url.pathname !== "/mcp") return new Response("Not found", { status: 404, headers: CORS });
    // Stateless: no session to resume or delete, and no stream for the server to push on (a GET would open one that
    // never ends), so POST is the whole protocol here, as the Streamable HTTP transport allows.
    if (request.method !== "POST") return rpcError(405, -32000, "Method not allowed: POST JSON-RPC to /mcp", { allow: "POST, OPTIONS" });
    if (env.LIMITER) {
      const { success } = await env.LIMITER.limit({ key: request.headers.get("cf-connecting-ip") || "unknown" });
      if (!success) return rpcError(429, -32000, "Too many requests: wait a minute", { "retry-after": "60" });
    }
    const read = await readBody(request);
    if (read instanceof Response) return read;
    // Everything is made per request: the server, its transport and the sites, so no state outlives a call.
    const sites = createSites({ fetchJSON: edgeFetch(env.SITE_URL, Number(env.DATA_CACHE_TTL) || 300), base: env.SITE_URL });
    const server = createServer({ sites, local: false, timeZone: "Europe/Madrid" });
    const transport = new WebStandardStreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true });
    try {
      await server.connect(transport);
      return withCors(await transport.handleRequest(request, { parsedBody: read.body }));
    } catch (err) {
      console.error(JSON.stringify({ message: "mcp request failed", error: err instanceof Error ? err.message : String(err) }));
      return Response.json({ jsonrpc: "2.0", error: { code: -32603, message: "Internal error" }, id: null }, { status: 500, headers: CORS });
    }
  },
};
