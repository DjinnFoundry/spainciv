// «Una vida», the model without the DOM (vidaPanel.js draws it; tests/test_vida_js.py runs it in node; DECISIONS
// A355-A357, E665-E667). A life born in a province and year is drawn from INE's age-specific rates: each age reads the
// rates of the year the person reaches it (the cohort diagonal), and the rates of the last year INE has stand in for
// the years after it (E665).
//
// vida.json (pipeline/build/spain_vida.py): {first, last, first_year: {mar, fer, mort, ind}, ages: {mar: [14, 60], fer:
// [15, 49]}, starts, max_age, scale: {rate, q}, tables, provinces, filled, folder}; a province file data/vida/<code>.json:
// {mar: {f, m}, fer: {1-4}, mort: {f, m}, ind: {e0, mar_age, mar_index, icf, mat_age, unmarried, sex_ratio}}.
//
// One seed draws a whole life, always in this order: u0 (the sex, read only when the player leaves it to the draw), W
// (death), V (marriage), U (children, shared by every birth order), N (the name), then one per child for its sex.
import { approx, approxPct, num, numberWords } from "../../approx.js";
import { lang, t } from "../../i18n.js";
import { rng } from "../../render/art/sprites.js";

export const SEXES = ["f", "m"];
export const RANDOM = "random";
export const ORDERS = 4; // INE's fourth order holds the fourth and later births: the count stops there (E666)
const SEED_MAX = 2 ** 32 - 1;
const PER_MILLE = 1000;
const MIN_ADULT = 15; // below this age a life has no marriage or children step
const OLD = 100; // from this age the text says «más de cien» (A129: no three-digit figure)

// --- the code a link carries --------------------------------------------------------------------------------------

/** "<prov>-<year>-<f|m>-<last>-<seed base36>". */
export const makeCode = ({ prov, year, sex, last, seed }) => `${prov}-${year}-${sex}-${last}-${(seed >>> 0).toString(36)}`;

/** A link's code against vida.json: {prov, year, sex, last, seed}, or null when it is malformed or names a province,
 *  year or sex the file does not have. `last` may differ from the file's (the figures were updated since). */
export function parseCode(code, doc) {
  const m = /^(\d{2})-(\d{4})-([fm])-(\d{4})-([0-9a-z]{1,7})$/.exec(String(code ?? ""));
  if (!m || !doc?.provinces?.includes(m[1])) return null;
  const year = +m[2], last = +m[4], seed = parseInt(m[5], 36);
  if (year < doc.first || year > doc.last || year > last || !(seed >= 0 && seed <= SEED_MAX)) return null;
  return { prov: m[1], year, sex: m[3], last, seed };
}

export const newSeed = (random = Math.random) => Math.floor(random() * (SEED_MAX + 1)) >>> 0;

// --- reading the numbers ------------------------------------------------------------------------------------------

/** The year whose rates an age of a person born in `born` reads, capped at the last year with data. */
export const rateYear = (doc, born, age) => Math.min(born + age, doc.last);

/** An indicator of a year (capped at the last one), unscaled, or null where INE has none. */
export function indicator(doc, file, key, part, year) {
  const series = part == null ? file.ind[key] : file.ind[key][part];
  const v = series?.[Math.min(year, doc.last) - doc.first_year.ind];
  return v == null ? null : v / doc.scale.rate;
}

/** The annual death risk at `age` from one year's mortality row ([ₙqₓ of each closed group, then the open group's
 *  rate], per million): a closed group of width n spreads its risk as 1 - (1 - ₙqₓ)^(1/n), the same in every year of
 *  it; the open group's rate m gives 1 - e^(-m) (E665). */
export function annualQ(doc, row, age) {
  const n = row.length - 1, open = doc.starts[n];
  if (age >= open) return 1 - Math.exp(-row[n] / doc.scale.q);
  let k = 0;
  while (k + 1 < n && doc.starts[k + 1] <= age) k++;
  const width = (k + 1 < n ? doc.starts[k + 1] : open) - doc.starts[k];
  return 1 - (1 - row[k] / doc.scale.q) ** (1 / width);
}

const cumulative = (rates) => {
  let c = 0;
  return rates.map((r) => (c += r));
};

/** A cohort's schedules: for `sex` born in `born` in the province of `file`: q[a] and survival S[a] (S[a]: alive at
 *  a, for a = 0..max_age + 1), the death pmf, the cumulative first-marriage M (ages from doc.ages.mar[0]) and the
 *  cumulative births of each order C[k] (ages from doc.ages.fer[0], women's rates for both sexes: E666), each order
 *  capped at the one before (`caps` counts the cells the cap touched). */
export function schedules(doc, file, born, sex) {
  const { first_year: fy, scale } = doc;
  const q = [], S = [1], death = [];
  for (let a = 0; a <= doc.max_age; a++) {
    q[a] = a === doc.max_age ? 1 : annualQ(doc, file.mort[sex][rateYear(doc, born, a) - fy.mort], a);
    death[a] = S[a] * q[a];
    S[a + 1] = S[a] * (1 - q[a]);
  }
  const ages = ([lo, hi]) => Array.from({ length: hi - lo + 1 }, (_, i) => lo + i);
  const rate = (series, first, lo) => (a) => series[rateYear(doc, born, a) - first][a - lo] / scale.rate / PER_MILLE;
  const M = cumulative(ages(doc.ages.mar).map(rate(file.mar[sex], fy.mar, doc.ages.mar[0])));
  let caps = 0;
  const C = [];
  for (let k = 1; k <= ORDERS; k++) {
    const raw = cumulative(ages(doc.ages.fer).map(rate(file.fer[k], fy.fer, doc.ages.fer[0])));
    C.push(k === 1 ? raw : raw.map((c, i) => {
      if (c <= C[k - 2][i]) return c;
      caps++;
      return C[k - 2][i];
    }));
  }
  return { born, sex, q, S, death, M, C, caps };
}

/** The age at which a cumulative schedule (from age `lo`, capped at 1) first passes `u`, or null when it never does. */
function ageAt(cum, lo, u) {
  const i = cum.findIndex((c) => Math.min(c, 1) > u);
  return i < 0 ? null : lo + i;
}

/** What the draw gives on average for one cohort: the mean age at death (Σ a·P(death at a) + ½), the share who ever
 *  marry with mortality (`married`) and without it (`everMarry`), and P(N ≥ k) for k = 1..4 with (`kids`) and without
 *  mortality (`everKids`). */
export function cohortStats(doc, sch) {
  const alive = (a) => sch.S[a + 1]; // alive past age a: the death age is above a
  const withDeath = (cum, lo) => cum.reduce((s, c, i) => s + (Math.min(c, 1) - Math.min(i ? cum[i - 1] : 0, 1)) * alive(lo + i), 0);
  return {
    meanDeath: sch.death.reduce((s, p, a) => s + a * p, 0) + 0.5,
    married: withDeath(sch.M, doc.ages.mar[0]),
    everMarry: Math.min(sch.M.at(-1), 1),
    kids: sch.C.map((c) => withDeath(c, doc.ages.fer[0])),
    everKids: sch.C.map((c) => Math.min(c.at(-1), 1)),
  };
}

/** P(girl) for a province and year: 100 / (100 + boys per 100 girls), table 1522. */
const girlShare = (doc, file, year) => 100 / (100 + indicator(doc, file, "sex_ratio", null, year));

/** A first name from nombres_decadas.json: the province's most frequent names among people of `sex` born in the
 *  period that holds `born`, weighted by how many carry each (A356, E667), with the share of that group the listed
 *  names cover (`cover`). {missing, to, vintage} when the file's periods end before `born` (they reach the people born
 *  by `to`); null without the file or a list. */
export function drawName(names, prov, born, sex, u) {
  if (!names?.periods) return null;
  const to = Math.max(...names.periods.map((p) => p.to));
  if (born > to) return { missing: true, to, vintage: names.vintage };
  const period = names.periods.find((p) => p.from != null && p.from <= born && born <= p.to);
  const list = period && names.provinces?.[prov]?.[sex]?.[period.id];
  const top = (list?.top ?? []).filter((r) => r[1] > 0);
  if (!top.length) return null;
  const total = top.reduce((s, r) => s + r[1], 0);
  let acc = 0;
  const pick = top.find((r) => (acc += r[1]) / total > u) ?? top.at(-1);
  return { name: names.names[pick[0]], permille: pick[2] / 10, period, size: top.length, cover: total / list.cohort,
    vintage: names.vintage };
}

const PARTICLES = new Set(["de", "del", "la", "las", "los", "y", "i", "da", "das", "do", "dos", "el"]);

/** INE's capitals in title case («MARIA DEL CARMEN» → «Maria del Carmen»); the spelling stays INE's, without accents. */
export const nameCase = (name) => name.toLowerCase().replace(/[\p{L}]+/gu, (w, at) =>
  (at && PARTICLES.has(w) ? w : w[0].toUpperCase() + w.slice(1)));

/** A life drawn from a seed. opts: {prov, year, sex: "f" | "m" | RANDOM, seed}. Returns {prov, year, sex, seed, last,
 *  death: {age, year}, marriage: {age, year} | {never} | {diesFirst} | null (a child), children: [{order, age, year,
 *  sex}], name, sch, stats}. */
export function drawLife(doc, file, { prov, year: born, sex, seed }, names = null) {
  const r = rng(seed);
  const u0 = r(), W = r(), V = r(), U = r(), N = r();
  const s = SEXES.includes(sex) ? sex : u0 < girlShare(doc, file, born) ? "f" : "m";
  const sch = schedules(doc, file, born, s);
  let acc = 0;
  const i = sch.death.findIndex((p) => (acc += p) > W);
  const deathAge = i < 0 ? doc.max_age : i; // the pmf adds up to just under 1 in floating point: the last age
  const life = { prov, year: born, sex: s, seed: seed >>> 0, last: doc.last, drawnSex: !SEXES.includes(sex),
    death: { age: deathAge, year: born + deathAge }, marriage: null, children: [], name: null, sch,
    stats: cohortStats(doc, sch) };
  if (deathAge >= MIN_ADULT) {
    const mAge = ageAt(sch.M, doc.ages.mar[0], V);
    life.marriage = mAge == null ? { never: true } : mAge < deathAge ? { age: mAge, year: born + mAge } : { diesFirst: true };
    for (let k = 1; k <= ORDERS; k++) {
      const a = ageAt(sch.C[k - 1], doc.ages.fer[0], U);
      if (a == null || a >= deathAge) break;
      life.children.push({ order: k, age: a, year: born + a });
    }
  }
  life.name = drawName(names, prov, born, s, N);
  for (const c of life.children) c.sex = r() < girlShare(doc, file, c.year) ? "f" : "m";
  return life;
}

// --- the words --------------------------------------------------------------------------------------------------------

const exact = (x, l) => num(x, 2, l);
const exactPct = (share, l) => (l === "es" ? `el ${num(100 * share, 2, l)} %` : `${num(100 * share, 2, l)}%`);

/** An age as the steps say it: open buckets («menos de 15 años», «60 años o más») at the ends of a schedule. */
function ageWords(age, [lo, hi], { below = false } = {}) {
  if (age === lo && below) return t("game.vida.age.below", { n: lo + 1 });
  if (age === lo) return t("game.vida.age.under", { n: lo });
  if (age === hi) return t("game.vida.age.over", { n: hi });
  return t("game.vida.age", { n: age });
}

/** The table a key of vida.json's `tables` points to, as a fold's link. */
const tableLink = (doc, key) => ({ href: doc.tables[key].url, label: t("game.vida.table", { id: doc.tables[key].id }) });

/** The steps of a life in the page's language, in the order they happen: [{kind, year, frozen, lines: [main, figure,
 *  note…], fold: [text], links: [{href, label}]}]. The dated steps (the wedding, each child) go in order of year, the
 *  wedding first within a year; the undated ones stay where they read: the name after the birth, «No te casas» before
 *  the children, «No tienes hijos» after them, then the death. Main lines and figures carry at most one rounded figure
 *  (A129, A357); the exact ones are in the fold. Every figure that reads a rate past doc.last says so: a cohort's
 *  figure in its own words («con las tasas de cada año (las de 2025 desde 2026)») and in its fold, and the first step
 *  in time whose own year is past it, unless an earlier one said it already (E665). `provName`: the province's name. */
export function steps(doc, file, life, { provName }) {
  const l = lang();
  const { sex, year: born, stats } = life;
  const ind = (key, part, y) => indicator(doc, file, key, part, y);
  const frozenWords = { y: doc.last + 1, last: doc.last };
  const past = (age) => born + age > doc.last; // a cohort figure up to `age` reads rates past the data
  const rates = (age) => t(past(age) ? "game.vida.rates.frozen" : "game.vida.rates", frozenWords);
  const frozenFold = (age) => (past(age) ? [t("game.vida.frozen", frozenWords)] : []);
  const step = (kind, year, lines, fold = [], links = [], said = false) =>
    ({ kind, year, frozen: (year != null && year > doc.last) || said, said, lines, fold, links });
  const [marTop, ferTop] = [doc.ages.mar[1], doc.ages.fer[1]];

  // Birth.
  const e0 = ind("e0", sex, born);
  const mortKey = born <= 1990 ? "mortality_1975" : "mortality_1991";
  const head = [step("birth", born, [t(`game.vida.birth.${sex}`, { prov: provName, year: born }), t(`game.vida.birth.fig.${sex}`, { fig: approx(e0, l) })],
    [t("game.vida.birth.fold", { prov: provName, year: born, e0: exact(e0, l), sex: t(`game.vida.people.${sex}`) }),
      ...(life.drawnSex ? [t("game.vida.birth.sexDraw", { prov: provName, year: born, ratio: exact(ind("sex_ratio", null, born), l) })] : [])],
    [tableLink(doc, mortKey), ...(life.drawnSex ? [tableLink(doc, "sex_ratio")] : [])])];

  // Name.
  const n = life.name;
  if (n?.missing) head.push(step("name", null, [t("game.vida.name.none", { to: n.to })], [t("game.vida.name.noneFold", { vintage: n.vintage })]));
  else if (n) {
    head.push(step("name", null, [t("game.vida.name", { name: nameCase(n.name) }),
      t(`game.vida.name.fig.${sex}`, { pct: approxPct(n.permille / PER_MILLE, l), prov: provName, from: n.period.from, to: n.period.to })],
    [t("game.vida.name.fold", { n: n.size, cover: exactPct(n.cover, l), vintage: n.vintage })]));
  }

  // Marriage.
  const m = life.marriage, dated = [], undated = [], tail = [];
  if (m) {
    const marFold = [t("game.vida.mar.fold", { p: exact(stats.everMarry, l), pm: exact(stats.married, l) }), ...frozenFold(marTop), t("game.vida.mar.buckets")];
    if (m.never) {
      undated.push(step("marriage", null, [t("game.vida.mar.never"), t("game.vida.mar.never.fig", { rates: rates(marTop), pct: approxPct(1 - stats.everMarry, l) })],
        marFold, [tableLink(doc, "marriage_rates")], past(marTop)));
    } else if (m.diesFirst) undated.push(step("marriage", null, [t("game.vida.mar.dies")], marFold, [tableLink(doc, "marriage_rates")]));
    else {
      const y = Math.min(m.year, doc.last), late = m.age === doc.ages.mar[1];
      dated.push(step("marriage", m.year, [
        t(late ? "game.vida.mar.late" : "game.vida.mar", { age: ageWords(m.age, doc.ages.mar, { below: true }), year: m.year }),
        t(`game.vida.mar.fig.${sex}`, { y, prov: provName, fig: approx(ind("mar_age", sex, y), l) })],
      [...marFold, t("game.vida.mar.foldYear", { prov: provName, y, age: exact(ind("mar_age", sex, y), l), idx: exact(ind("mar_index", sex, y), l) })],
      [tableLink(doc, "marriage_rates"), tableLink(doc, "marriage_age"), tableLink(doc, "marriage_index")]));
    }
  }

  // Children.
  if (m) {
    const general = (y) => {
      const lines = [t("game.vida.child.foldUnmarried", { y, pct: exactPct(ind("unmarried", null, y) / 100, l), prov: provName })];
      if (sex === "m") lines.push(t("game.vida.child.men"));
      return lines;
    };
    const links = [tableLink(doc, "fertility_rates"), tableLink(doc, "maternity_age"), tableLink(doc, "fertility_index"), tableLink(doc, "unmarried")];
    if (!life.children.length) {
      const y = Math.min(born + ferTop, doc.last);
      tail.push(step("child", null, [t("game.vida.child.none"),
        t("game.vida.child.none.fig", { rates: rates(ferTop), pct: approxPct(1 - stats.everKids[0], l), prov: provName, born }),
        ...(sex === "m" ? [t("game.vida.child.menShort")] : [])], [...general(y), ...frozenFold(ferTop)], links, past(ferTop)));
    }
    life.children.forEach((c, i) => {
      const y = Math.min(c.year, doc.last), same = i > 0 && life.children[i - 1].year === c.year;
      const byOrder = ind("mat_age", String(c.order), y);
      const lines = [same ? t(`game.vida.child.same.${c.sex}`, { ord: t(`game.vida.ord.${c.order}`) })
        : t(`game.vida.child.${c.sex}`, { ord: t(`game.vida.ord.${c.order}`), year: c.year, age: ageWords(c.age, doc.ages.fer) }),
      byOrder != null ? t(`game.vida.child.fig.${c.order}`, { y, prov: provName, fig: approx(byOrder, l) })
        : t("game.vida.child.fig.all", { y, prov: provName, fig: approx(ind("mat_age", "all", y), l) })];
      if (i === 0 && sex === "m") lines.push(t("game.vida.child.menShort"));
      if (c.order === ORDERS) lines.push(t("game.vida.child.more"));
      const fold = [t("game.vida.child.fold", { ord: t(`game.vida.ord.${c.order}`), p: exact(stats.everKids[c.order - 1], l), pm: exact(stats.kids[c.order - 1], l) }),
        ...frozenFold(ferTop)];
      fold.push(byOrder != null
        ? t("game.vida.child.foldYear", { prov: provName, y, age: exact(byOrder, l), icf: exact(ind("icf", String(c.order), y), l) })
        : t("game.vida.child.foldFilled", { prov: provName, y }));
      const filled = (doc.filled[life.prov] ?? []).filter((fy) => fy >= born + doc.ages.fer[0] && fy <= born + ferTop);
      if (i === 0 && filled.length) fold.push(t("game.vida.child.foldFilledRates", { prov: provName, years: filled.join(", ") }));
      if (c.order === ORDERS) {
        const [three, four] = [3, 4].map((k) => ind("icf", String(k), y));
        fold.push(three != null && four != null ? t("game.vida.child.foldFour", { prov: provName, y, three: exact(three, l), four: exact(four, l) })
          : t("game.vida.child.foldFourAll"));
      }
      fold.push(t("game.vida.child.foldSex", { prov: provName, y, ratio: exact(ind("sex_ratio", null, y), l) }));
      if (i === 0) fold.push(...general(y));
      dated.push(step("child", c.year, lines, fold, i === 0 ? [...links, tableLink(doc, "sex_ratio")] : [tableLink(doc, "maternity_age"), tableLink(doc, "sex_ratio")]));
    });
  }

  // Death.
  const d = life.death;
  const deathLine = d.age === 0 ? t("game.vida.death.baby", { year: d.year })
    : d.age >= OLD ? t("game.vida.death.old", { year: d.year }) : t("game.vida.death", { n: d.age, age: d.age, year: d.year });
  tail.push(step("death", d.year, [deathLine, t(`game.vida.death.fig.${sex}`, { rates: rates(doc.max_age), prov: provName, born, fig: approx(stats.meanDeath, l) })],
    [t("game.vida.death.fold", { age: d.age, mean: exact(stats.meanDeath, l), prov: provName, last: doc.last, sex: t(`game.vida.people.${sex}`),
      e0: exact(ind("e0", sex, doc.last), l) }), ...frozenFold(doc.max_age), t("game.vida.death.method", { max: doc.max_age })],
    [...(born <= 1990 ? [tableLink(doc, "mortality_1975")] : []), tableLink(doc, "mortality_1991")], past(doc.max_age)));

  // In time order (a stable sort keeps the wedding before a child of the same year); the first step past the data
  // says so, unless one before it said it in its own words.
  dated.sort((a, b) => a.year - b.year);
  const out = [...head, ...undated, ...dated, ...tail];
  const first = out.find((s) => s.frozen);
  if (first && !first.said) first.lines.push(t("game.vida.frozen", frozenWords));
  return out.map(({ said, ...s }) => s);
}

/** The closing line. */
export const closing = (provName) => t("game.vida.close", { prov: provName });

/** The share text: one figure a sentence, then the link (A357). */
export function shareText(doc, life, { provName, url }) {
  const lines = [t("game.vida.share.head", { prov: provName, year: life.year })];
  const m = life.marriage;
  if (m?.never) lines.push(t("game.vida.share.never"));
  else if (m?.diesFirst) lines.push(t("game.vida.share.dies"));
  else if (m) lines.push(t("game.vida.share.mar", { age: ageWords(m.age, doc.ages.mar, { below: true }) }));
  if (m) {
    const k = life.children.length, girls = life.children.filter((c) => c.sex === "f").length;
    const kind = !k ? null : k === ORDERS ? "more" : girls === k ? "f" : girls === 0 ? "m" : "mixed";
    lines.push(kind ? t(`game.vida.share.kids.${kind}`, { n: k, w: numberWords(k, lang()) }) : t("game.vida.share.none"));
  }
  const d = life.death.age;
  lines.push(d === 0 ? t("game.vida.share.baby") : d >= OLD ? t("game.vida.share.old") : t("game.vida.share.death", { n: d, age: d }));
  return `${lines.join("\n")}\n${url}`;
}

/** The life bar's marks: birth at 0, the marriage and each child at their age, death at the end ([{kind, age}]). */
export function marks(life) {
  const out = [{ kind: "birth", age: 0 }];
  if (life.marriage?.age != null) out.push({ kind: "marriage", age: life.marriage.age });
  for (const c of life.children) out.push({ kind: "child", age: c.age });
  out.push({ kind: "death", age: life.death.age });
  return out;
}

