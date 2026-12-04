import { test } from "node:test";
import assert from "node:assert/strict";
import * as S from "../src/stats.js";

test("weighted mean ignores weightless pairs", () => {
  assert.equal(S.weightedMean([1, 3, 100], [1, 1, 0]), 2);
  assert.equal(S.weightedMean([5], [0]), null);
});

test("quantiles interpolate like R's type 7", () => {
  assert.equal(S.quantile([1, 2, 3, 4], 0.5), 2.5);
  assert.deepEqual(S.summary([4, 1, 3, 2]), { n: 4, min: 1, p10: 1.3, p25: 1.75, median: 2.5, p75: 3.25, p90: 3.7, max: 4, mean: 2.5 });
});

test("percentile counts ties as half", () => {
  assert.equal(S.percentileOf([1, 2, 3, 4], 2), 0.375);
});

test("pearson, spearman and the line", () => {
  const x = [1, 2, 3, 4, 5], y = [2, 4, 6, 8, 10], z = [1, 4, 9, 16, 25];
  assert.equal(S.round(S.pearson(x, y), 6), 1);
  assert.ok(S.pearson(x, z) < 1);
  assert.equal(S.spearman(x, z), 1);
  assert.deepEqual(S.linearFit(x, y), { intercept: 0, slope: 2, r2: 1 });
  assert.equal(S.pearson([1, 1, 1], [1, 2, 3]), null);
  assert.deepEqual(S.ranks([10, 20, 20, 5]), [2, 3.5, 3.5, 1]);
});

test("round keeps integers and significant digits", () => {
  assert.equal(S.round(12345), 12345);
  assert.equal(S.round(0.000123456), 0.0001235);
  assert.equal(S.round(98.39773), 98.4);
  assert.equal(S.round(null), null);
});
