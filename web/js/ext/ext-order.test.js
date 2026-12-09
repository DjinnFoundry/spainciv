import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, existsSync } from "node:fs";
import { MODULES, INSTALL_AFTER } from "./index.js";

const folder = (spec) => spec.split("/")[1];
const order = MODULES.map(folder);

test("every extension folder with an index.js is in MODULES", () => {
  const dirs = readdirSync(new URL(".", import.meta.url), { withFileTypes: true })
    .filter((d) => d.isDirectory() && existsSync(new URL(`./${d.name}/index.js`, import.meta.url)))
    .map((d) => d.name);
  assert.deepEqual(dirs.filter((d) => !order.includes(d)), []);
});

test("each extension follows the one it must come after", () => {
  for (const [later, earlier] of INSTALL_AFTER) {
    assert.ok(order.indexOf(earlier) >= 0 && order.indexOf(later) > order.indexOf(earlier), `${later} must come after ${earlier} in MODULES`);
  }
});

test("welcome installs last", () => {
  assert.equal(order.at(-1), "welcome");
});
