import { test } from "node:test";
import assert from "node:assert/strict";
import { sites } from "./helpers.js";
import { placeIndex, fold, brief } from "../src/places.js";

const idx = await placeIndex(sites("es"));

test("fold drops accents, case and punctuation", () => {
  assert.equal(fold("  Castilla - La Mancha "), "castilla la mancha");
  assert.equal(fold("L'Hospitalet"), "lhospitalet");
});

test("a bare name prefers the bigger place and lists the rest", () => {
  const r = idx.resolve("Cuenca");
  assert.equal(r.place.level, "province");
  assert.deepEqual(r.alternatives.map((a) => a.level).sort(), ["city", "municipality"]);
  assert.equal(idx.resolve("municipio:Cuenca").place.id, "16078");
  assert.equal(idx.resolve("Cuenca", "municipality").place.residents > 50000, true);
});

test("codes, hexes, coordinates, Spain and bilingual names", () => {
  assert.equal(idx.resolve("28079").place.name, "Madrid");
  assert.equal(idx.resolve("46").place.level, "province");
  assert.equal(idx.resolve("comunidad:12").place.name, "Galicia");
  assert.equal(idx.resolve("Alacant").place.id, "03");
  assert.equal(idx.resolve("Coruña").place.id, "15");
  assert.equal(idx.resolve("España").place.level, "spain");
  const h = idx.resolve("40.4168,-3.7038").place; // Puerta del Sol
  assert.equal(h.level, "hex");
  assert.ok(h.main_towns.includes("Madrid"));
  assert.equal(idx.resolve(`hex:${h.cells[0]}`).place.cells[0], h.cells[0]);
  assert.ok(idx.resolve("28.1,-15.43").place.province.includes("Palmas")); // the Canary inset is measured on the ground
});

test("what does not resolve says why", () => {
  assert.match(idx.resolve("Xyzzyville").error, /no place/);
  assert.match(idx.resolve("hex:1").error, /not a land hex/);
  assert.match(idx.resolve("0,0").error, /15 km/);
});

test("levels list their places and members", () => {
  assert.equal(idx.all("province").length, 52);
  assert.equal(idx.all("community").length, 19);
  assert.equal(idx.all("city").length, 86);
  assert.equal(idx.all("municipality").length, 8132);
  assert.equal(idx.all("hex").length, idx.land.length);
  const galicia = idx.resolve("Galicia").place;
  assert.equal(idx.all("province", galicia).length, 4);
  assert.equal(galicia.munis.length, 313);
  assert.equal(idx.spain().munis.length, 8132);
  assert.equal(brief(galicia).cells, undefined);
});
