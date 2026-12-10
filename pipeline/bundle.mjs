// The site's scripts as a few minified chunks instead of 440 modules (DECISIONS A487), for a packaged site whose
// assets are fingerprinted (pipeline/assets.py, which then hashes the chunks like any other script).
//
//   node pipeline/bundle.mjs <site folder>      (pipeline/package.py runs it)
//
// js/boot.js and js/main.js are the entries (boot.js asks for the page's strings early); every import() becomes a
// chunk of its own, the extensions' too (web/js/ext/index.js imports each folder with a literal path), and the modules
// shared between chunks go to chunks of their own. Everything lands flat in js/, so the entries keep their URLs for
// index.html and every chunk is one folder below the site's root: a stylesheet's
// `new URL("../../../css/x.css", import.meta.url)` is rewritten to the path from js/, `../css/x.css`, which assets.py
// fingerprints. The esbuild is mcp's devDependency, the one of the repository (CI installs it with
// `npm ci --prefix mcp`). Minified, no source maps, no lowering: the browsers that run the modules today run the code
// as written.
import { build } from "../mcp/node_modules/esbuild/lib/main.js";
import { readFile, realpath, rm, rename } from "node:fs/promises";
import { dirname, join, relative, resolve } from "node:path";

const site = process.argv[2];
if (!site) throw new Error("usage: node pipeline/bundle.mjs <site folder>");
// esbuild hands the plugin real paths (/private/var for /var on macOS): js/ must be one too.
const js = await realpath(resolve(site, "js")), out = resolve(site, "js.bundle");

// The interface strings: the package loads only the page's language (web/js/i18n/lazy.js in all.js's place, A488).
const strings = {
  name: "strings-of-the-page-language",
  setup(b) {
    b.onResolve({ filter: /\/all\.js$/ }, ({ path, resolveDir }) =>
      resolve(resolveDir, path) === join(js, "i18n", "all.js") ? { path: join(js, "i18n", "lazy.js") } : undefined);
  },
};

const STYLESHEET = /new URL\((["'])(\.\.?\/[^"']+\.css)\1,\s*import\.meta\.url\)/g;
const stylesheets = {
  name: "stylesheet-urls",
  setup(b) {
    b.onLoad({ filter: /\.js$/ }, async ({ path }) => {
      const text = await readFile(path, "utf8");
      const contents = text.replace(STYLESHEET, (_, q, rel) => {
        const to = relative(js, resolve(dirname(path), rel)).split("\\").join("/");
        return `new URL(${q}${to.startsWith(".") ? to : "./" + to}${q}, import.meta.url)`;
      });
      return { contents, loader: "js" };
    });
  },
};

await rm(out, { recursive: true, force: true });
const { metafile } = await build({
  entryPoints: [join(js, "boot.js"), join(js, "main.js")], outdir: out, bundle: true, splitting: true, format: "esm",
  minify: true,
  entryNames: "[name]", chunkNames: "[name]-[hash]", legalComments: "eof", logLevel: "warning", metafile: true,
  charset: "utf8", plugins: [strings, stylesheets],
});
await rm(js, { recursive: true });
await rename(out, js);
const outputs = Object.entries(metafile.outputs);
const bytes = outputs.reduce((n, [, o]) => n + o.bytes, 0);
const modules = Object.keys(metafile.inputs).length;
console.error(`  js/: ${modules} modules bundled into ${outputs.length} files, ${(bytes / 1e6).toFixed(2)} MB`);
// stdout, for pipeline/package.py: the chunk of each language's strings ({"es": "js/es-<hash>.js", ...}), so the page
// can preload the one of its data language (A488).
const chunks = {};
for (const [file, o] of outputs) {
  const m = /(?:^|\/)i18n\/([\w.-]+)\.js$/.exec(o.entryPoint ?? "");
  if (m) chunks[m[1]] = `js/${relative(out, file).split("\\").join("/")}`;
}
console.log(JSON.stringify({ strings: chunks }));
