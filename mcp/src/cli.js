#!/usr/bin/env node
// spainciv-mcp: the MCP server over stdio. The data come from spainciv.djinnfoundry.com (cached on disk, node/fetch.js)
// or from $SPAINCIV_DATA, a local folder of data files (sites/es/data in the repository).
import "./node/nostorage.js"; // first: before the website's modules load
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { createSites } from "./site.js";
import { createServer } from "./server.js";
import { cachedFetch, SITE } from "./node/fetch.js";
import { uncivContext } from "./unciv/context.js";

const base = process.env.SPAINCIV_DATA || process.env.SPAINCIV_SITE || SITE;
const sites = createSites({ fetchJSON: cachedFetch({ base }), base: process.env.SPAINCIV_SITE || SITE });
const server = createServer({ sites, local: true, extra: { unciv: uncivContext(process.env) } });
await server.connect(new StdioServerTransport());
