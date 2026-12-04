// The npm package: src/cli.js and the web modules it imports from ../web/js bundled into dist/cli.js (npm cannot ship
// files outside the package folder), the MCP SDK and zod left as dependencies, the Unciv bridge's Java source beside
// the bundle (engine.js compiles it on the user's machine) and the repository's LICENSE, which covers the web code.
import { build } from "esbuild";
import { chmod, copyFile, mkdir, rm } from "node:fs/promises";

const here = (p) => new URL(p, import.meta.url).pathname;
await rm(here("../dist"), { recursive: true, force: true });
await mkdir(here("../dist"), { recursive: true });
await build({
  entryPoints: [here("../src/cli.js")], outfile: here("../dist/cli.js"), bundle: true, platform: "node", format: "esm",
  target: "node22", external: ["@modelcontextprotocol/sdk", "zod"], legalComments: "inline", logLevel: "warning",
});
await chmod(here("../dist/cli.js"), 0o755);
await copyFile(here("../src/unciv/UncivBridge.java"), here("../dist/UncivBridge.java"));
await copyFile(here("../../LICENSE"), here("../LICENSE"));
console.log("dist/cli.js, dist/UncivBridge.java, LICENSE");
