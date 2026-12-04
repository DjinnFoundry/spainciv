// The site's data from the repository's own copy (sites/es/data), the files the live site publishes: the tests
// run offline and on the data the web tests read.
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { createSites } from "../src/site.js";

export const DATA_DIR = fileURLToPath(new URL("../../sites/es/data/", import.meta.url));
export const folderFetch = (dir = DATA_DIR) => async (path) => JSON.parse(await readFile(`${dir}${path}.json`, "utf8"));
export const sites = createSites({ fetchJSON: folderFetch() });
