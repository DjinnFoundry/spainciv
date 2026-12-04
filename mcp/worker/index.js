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

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "GET, POST, DELETE, OPTIONS",
  "access-control-allow-headers": "content-type, accept, mcp-session-id, mcp-protocol-version, last-event-id",
  "access-control-expose-headers": "mcp-session-id, mcp-protocol-version",
};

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
    // Everything is made per request: the server, its transport and the sites, so no state outlives a call.
    const sites = createSites({ fetchJSON: edgeFetch(env.SITE_URL, Number(env.DATA_CACHE_TTL) || 300), base: env.SITE_URL });
    const server = createServer({ sites, local: false, timeZone: "Europe/Madrid" });
    const transport = new WebStandardStreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true });
    try {
      await server.connect(transport);
      return withCors(await transport.handleRequest(request));
    } catch (err) {
      console.error(JSON.stringify({ message: "mcp request failed", error: err instanceof Error ? err.message : String(err) }));
      return Response.json({ jsonrpc: "2.0", error: { code: -32603, message: "Internal error" }, id: null }, { status: 500, headers: CORS });
    }
  },
};
