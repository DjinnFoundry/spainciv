import { test } from "node:test";
import assert from "node:assert/strict";
import { sites } from "./helpers.js";
import { createBI, lensMethod, SERIES } from "../src/bi.js";

const bi = createBI(sites("es"));
const en = createBI(sites("en"));

test("the catalogue has every lens and the Padrón, with source, licence and date", async () => {
  const lenses = await sites("es").lenses();
  const all = await bi.listDatasets();
  assert.equal(all.count, lenses.size + 2);
  const income = all.datasets.find((d) => d.id === "income");
  assert.equal(income.source, "ine_adrh");
  assert.ok(all.sources.ine_adrh.title && all.sources.ine_adrh.vintage && all.sources.ine_adrh.publisher);
  assert.ok(JSON.stringify(all).length < 60000); // the first call of a session: one line per dataset
  assert.equal(income.method, "resident_mean");
  assert.ok(all.datasets.find((d) => d.id === "residents"));
  assert.deepEqual(all.series.map((s) => s.id), SERIES.map((s) => s.id));
  const edad = (await bi.listDatasets({ search: "edad" })).datasets.map((d) => d.id);
  assert.ok(edad.includes("age"));
  assert.ok(!edad.includes("homeownership")); // «propiedad» holds «edad», but not as a word
  assert.ok((await bi.listDatasets({ search: "Renta media" })).datasets.some((d) => d.id === "income"));
  assert.ok((await bi.listDatasets({ group: "fauna" })).datasets.every((d) => d.group === "fauna"));
});

test("a dataset's card never carries its hex values", async () => {
  const d = await bi.describeDataset("income");
  assert.equal(d.values, undefined);
  assert.ok(JSON.stringify(d).length < 8000);
  const r = await bi.getValues({ places: ["Soria"], datasets: ["income"] });
  assert.equal(r.datasets.income.values, undefined);
  assert.ok(JSON.stringify(r).length < 8000);
  assert.equal((await bi.listDatasets({ search: "renta" })).datasets.find((d) => d.id === "income").values, undefined);
});

test("English names and descriptions come from the site's overlay", async () => {
  const d = await en.describeDataset("income");
  assert.equal(d.name, "Income per person");
  assert.match(d.description, /INE/);
});

test("how each lens adds up", async () => {
  const L = await sites("es").lenses();
  assert.equal(lensMethod(L.get("density")), "land_density");
  assert.equal(lensMethod(L.get("castles")), "sum");
  assert.equal(lensMethod(L.get("forest")), "hex_mean");
  assert.equal(lensMethod(L.get("languages")), "distribution");
  assert.equal(lensMethod(L.get("age")), "resident_mean");
  assert.equal(lensMethod(L.get("livestock")), "hex_mean");
  assert.equal(lensMethod(L.get("repoblacion")), "own_level");
  assert.equal(lensMethod(L.get("casas_vacias")), "dwelling_mean");
  assert.equal(lensMethod(L.get("poblacion_1900")), "resident_ratio");
});

// The check on every method: Spain put together from the hexes lands on the figure the website publishes, for every
// lens that publishes one, or is refused (a figure that does not add up). A new lens whose figure does not add up the
// way its method says fails here.
test("Spain summed from the hexes is Spain's published figure, within 10 %", async () => {
  const L = await sites("es").lenses();
  const ids = [...L.values()].filter((l) => l.format !== "category" && l.national != null).map((l) => l.id);
  const r = await bi.getValues({ places: ["España"], datasets: ids });
  const off = [];
  for (const id of ids) {
    const v = r.spain.values[id];
    if (v.value == null) { assert.equal(v.method, "own_level", id); continue; }
    const ratio = v.value / L.get(id).national;
    if (Math.abs(ratio - 1) > 0.1) off.push(`${id} ${v.method} ${v.value} vs ${L.get(id).national}`);
  }
  assert.deepEqual(off, []);
});

test("a figure that does not add up is given at its own level only", async () => {
  const r = await bi.getValues({ places: ["Zamora", "Castilla y León"], datasets: ["repoblacion"] });
  assert.ok(r.places[0].values.repoblacion.value > 0);
  assert.equal(r.places[1].values.repoblacion.value, null);
  assert.match(r.places[1].values.repoblacion.why_null, /does not add up/);
  await assert.rejects(bi.queryPlaces({ level: "community", datasets: ["repoblacion"] }), /does not add up/);
  await assert.rejects(bi.crossDatasets({ datasets: ["fragmentacion", "age"], level: "province" }), /does not add up/);
  assert.ok((await bi.queryPlaces({ level: "municipality", datasets: ["fragmentacion"], limit: 1 })).rows.length);
});

test("describe_dataset finds the level the source gives", async () => {
  assert.equal((await bi.describeDataset("escuela_infantil")).native_level, "community");
  assert.equal((await bi.describeDataset("surgery_wait")).native_level, "community");
  assert.equal((await bi.describeDataset("home")).native_level, "province");
  assert.equal((await bi.describeDataset("income")).native_level, "hex");
  const d = await bi.describeDataset("density");
  assert.equal(d.spain_published.value, 98.4);
  assert.ok(d.note === undefined || typeof d.note === "string");
  await assert.rejects(bi.describeDataset("no_such_lens"), /no dataset «no_such_lens»/);
});

test("Spain's aggregates match the figures the site publishes", async () => {
  const r = await bi.getValues({ places: ["España"], datasets: ["density", "income", "age", "residents", "escuela_infantil"] });
  const v = r.places[0].values;
  assert.ok(Math.abs(v.density.value - 98.4) < 0.05, `density ${v.density.value}`);
  assert.ok(Math.abs(v.income.value - 15954) / 15954 < 0.005, `income ${v.income.value}`);
  assert.ok(Math.abs(v.age.value - 44) < 0.1);
  const padron = await sites("es").data("vuelta_padron");
  assert.equal(v.residents.value, padron.padron?.spain?.[0] ?? padron.now.reduce((a, b) => a + (b || 0), 0));
  assert.ok(Math.abs(v.escuela_infantil.value - 0.502) < 0.005);
  assert.equal(r.spain.published.income.value, 15954);
});

test("a place carries its ratio to Spain, percentile and how it was made", async () => {
  const r = await bi.getValues({ places: ["Soria", "municipio:Soria"], datasets: ["age", "residents", "escuela_infantil", "languages"] });
  const [prov, muni] = r.places;
  assert.equal(prov.place.level, "province");
  assert.equal(prov.values.age.method, "resident_mean");
  assert.ok(prov.values.age.ratio_to_spain > 1);
  assert.ok(prov.values.age.percentile_among_peers > 0.5);
  assert.equal(prov.values.residents.coverage.municipalities, 183);
  assert.equal(muni.values.age.method, "main_hex");
  assert.ok(r.notes.some((n) => /^At level municipality, .*main town/.test(n)));
  assert.ok(r.notes.some((n) => /^escuela_infantil is given by community/.test(n)));
  assert.equal(r.notes.length, new Set(r.notes).size);
  assert.equal(muni.values.residents.value, muni.place.residents);
  assert.equal(prov.values.languages.distribution[0].category, "Solo castellano");
  assert.ok(r.datasets.age.source.title);
});

test("query_places filters, ranks and refuses a level finer than the data", async () => {
  const q = await bi.queryPlaces({ level: "province", datasets: ["income", "age"], where: [{ dataset: "age", op: "<", value: 44 }], order_by: "income", limit: 5 });
  assert.equal(q.rows.length, 5);
  const inc = q.rows.map((r) => r.values.income.value);
  assert.deepEqual(inc, [...inc].sort((a, b) => b - a));
  assert.ok(q.rows.every((r) => r.values.age.value < 44));
  const within = await bi.queryPlaces({ level: "hex", datasets: ["castles"], within: "Aragón", order_by: "castles", limit: 3 });
  assert.ok(within.rows.every((r) => r.place.community === "Aragón"));
  const cats = await bi.queryPlaces({ level: "community", datasets: ["languages"], where: [{ dataset: "languages", op: "in", value: ["Gallego (cooficial)"] }] });
  assert.deepEqual(cats.rows.map((r) => r.place.name), ["Galicia"]);
  await assert.rejects(bi.queryPlaces({ level: "province", datasets: ["escuela_infantil"] }), /given by community/);
  const m = await bi.queryPlaces({ level: "municipality", datasets: ["residents"], order_by: "residents", limit: 2 });
  assert.deepEqual(m.rows.map((r) => r.place.name), ["Madrid", "Barcelona"]);
  assert.ok(m.notes.some((n) => /share its figure/.test(n)));
  assert.deepEqual(m.method, { residents: "municipal_sum" });
  assert.equal(m.rows[0].values.residents.method, undefined); // once for the level, not on every row
});

test("query_places refuses a condition that cannot mean anything, and says what would", async () => {
  const q = (where, more = {}) => bi.queryPlaces({ level: "province", datasets: ["age"], where, ...more });
  await assert.rejects(q([{ dataset: "age", op: "in", value: [40] }]), /numeric: «in» and «not_in» take category names; use «between»/);
  await assert.rejects(q([{ dataset: "age", op: "between", value: 40 }]), /«between» takes \[min, max\]/);
  await assert.rejects(q([{ dataset: "age", op: ">", value: "40" }]), /takes a number \(age\), in the dataset's own unit/);
  await assert.rejects(q([{ dataset: "languages", op: ">", value: 1 }]), /languages is categorical: use op «in» or «not_in»/);
  await assert.rejects(q([], { datasets: ["languages"], order_by: "languages" }), /categorical: it has no order/);
  assert.equal((await q([{ dataset: "age", op: "between", value: [40, 45] }])).rows.every((r) => r.values.age.value >= 40 && r.values.age.value <= 45), true);
});

test("cross_datasets correlates, fits, finds outliers and extremes", async () => {
  const c = await bi.crossDatasets({ datasets: ["income", "bachelors", "age"], level: "province", directions: ["low", "low", "high"], limit: 3 });
  assert.equal(c.places_joined, 52);
  assert.ok(c.correlation["income × bachelors"].pearson > 0.8);
  assert.equal(Object.values(c.first_pair.quadrants).reduce((a, b) => a + b, 0), 52);
  assert.equal(c.first_pair.outliers.length, 3);
  assert.match(c.weight, /every place counts once/);
  assert.equal(c.extremes.places.length, 3);
  assert.ok(c.extremes.places[0].score >= c.extremes.places[2].score);
  assert.ok(c.caveats.some((x) => /ecological/.test(x)));
  const h = await bi.crossDatasets({ datasets: ["hospital", "age"], level: "hex", within: "Teruel" });
  assert.ok(h.caveats.some((x) => /not independent/.test(x)));
  await assert.rejects(bi.crossDatasets({ datasets: ["income", "languages"] }), /categorical/);
  await assert.rejects(bi.crossDatasets({ datasets: ["income", "escuela_infantil"], level: "province" }), /given by community/);
});

test("series by year, and the levels they are not published at", async () => {
  const r = await bi.timeseries({ series: "residents", place: "Soria" });
  assert.equal(r.years.length, r.values.length);
  assert.equal(r.years[0], 2016);
  assert.equal(r.municipal_padron.value, (await bi.getValues({ places: ["Soria"], datasets: ["residents"] })).places[0].values.residents.value);
  assert.ok(Math.abs(r.municipal_padron.hex_sum_differs_by) < 0.05);
  const s = await bi.timeseries({ series: "strike_days", place: "España" });
  assert.equal(s.years.length, s.values.length);
  const c = await bi.timeseries({ series: "gdp_per_capita", place: "Aragón" });
  assert.ok(c.values.every((v) => v > 10000));
  const p = await bi.timeseries({ series: "population_projection", place: "Galicia" });
  assert.equal(p.old65_share.length, p.years.length);
  await assert.rejects(bi.timeseries({ series: "gdp_per_capita", place: "municipio:Soria" }), /published for province/);
  assert.ok(r.sources[0].license);
});
