// The npm package: src/cli.js with everything it imports bundled into dist/cli.js: the web modules of ../web/js (npm
// cannot ship files outside the package folder), the MCP SDK and zod. The package has no dependencies, so `npx
// spainciv-mcp` installs this one tarball, built from the exact versions of package-lock.json, instead of resolving
// the SDK's ranges (express, hono, jose...) on the user's machine on the day. Beside the bundle: the Unciv bridge's
// Java source (engine.js compiles it on the user's machine), the repository's LICENSE, which covers the web code, and
// THIRD_PARTY_LICENSES, the licence of every package inside the bundle.
import { build } from "esbuild";
import { chmod, copyFile, mkdir, readdir, readFile, rm, writeFile } from "node:fs/promises";

const here = (p) => new URL(p, import.meta.url).pathname;
await rm(here("../dist"), { recursive: true, force: true });
await mkdir(here("../dist"), { recursive: true });
const { metafile } = await build({
  entryPoints: [here("../src/cli.js")], outfile: here("../dist/cli.js"), bundle: true, platform: "node", format: "esm",
  target: "node22", legalComments: "inline", logLevel: "warning", metafile: true,
  // Bundled CommonJS (ajv) calls require(): give the ES module one.
  banner: { js: 'import { createRequire as __spaincivRequire } from "node:module"; const require = __spaincivRequire(import.meta.url);' },
});
await chmod(here("../dist/cli.js"), 0o755);
await copyFile(here("../src/unciv/UncivBridge.java"), here("../dist/UncivBridge.java"));
await copyFile(here("../../LICENSE"), here("../LICENSE"));

// Every package with a file in the bundle, with its licence text.
const roots = new Set();
for (const input of Object.keys(metafile.inputs)) {
  const m = /(?:^|\/)node_modules\/((?:@[^/]+\/)?[^/]+)\//.exec(input);
  if (m) roots.add(input.slice(0, m.index + m[0].length));
}
const notices = [];
for (const root of [...roots].sort()) {
  const pkg = JSON.parse(await readFile(here(`../${root}package.json`), "utf8"));
  const file = (await readdir(here(`../${root}`))).find((n) => /^(licen[cs]e|copying)/i.test(n));
  const text = file ? await readFile(here(`../${root}${file}`), "utf8") : `${pkg.license} (no licence file in the package)`;
  notices.push(`${pkg.name}@${pkg.version} (${pkg.license})\n${"-".repeat(72)}\n${text.trim()}\n`);
}
await writeFile(here("../THIRD_PARTY_LICENSES"), `Packages bundled into dist/cli.js\n\n${notices.join("\n")}`);
console.log(`dist/cli.js, dist/UncivBridge.java, LICENSE, THIRD_PARTY_LICENSES (${notices.length} packages)`);
