import test from "node:test";
import assert from "node:assert/strict";
import { GALVANIC_MIDPOINT_DE0_V, PART_PRESETS } from "./config";
import { BENCHMARK_CASES, CRITIC_RULES, MATERIALS } from "./data";
import {
  computeAppliedStressMPa,
  computeAshbyIndex,
  computeCostBreakdown,
  computeGalvanicProbability,
  computeMass,
  computeThicknessForStiffness,
  evaluateFlaws,
  evaluateReliability,
  minMaxLowerBetter,
  normalCdf,
  normalizeWeights,
  runBenchmarkSuite,
  runMatDuel,
} from "./engine";

test("thickness, mass, and Ashby index formulas match analytical values", () => {
  const b = 1.2;
  const L = 1.6;
  const E = 69;
  const S = 10000;
  const t = computeThicknessForStiffness(S, L, b, E);
  const recoveredS = (4 * (E * 1e9) * b * Math.pow(t, 3)) / Math.pow(L, 3);
  assert.ok(Math.abs(recoveredS - S) < 1e-3);
  assert.ok(Math.abs(computeMass(2700, b, L, t) - 2700 * b * L * t) < 1e-6);
  assert.ok(Math.abs(computeAshbyIndex(2700, E) - 2700 / Math.cbrt(E)) < 1e-6);
});

test("applied stress and zero load edge case", () => {
  assert.equal(computeAppliedStressMPa(0, 1.6, 1.2, 0.005), 0);
  const expected = (3 * 900 * 1.6) / (2 * 1.2 * 0.005 * 0.005) / 1e6;
  assert.ok(Math.abs(computeAppliedStressMPa(900, 1.6, 1.2, 0.005) - expected) < 1e-6);
});

test("cost breakdown sums components exactly", () => {
  const cb = computeCostBreakdown("mild steel", 50, 72, 0.12, 1.0, 0.08, 50000, 1000);
  assert.ok(Math.abs(cb.materialCostInr - 50 * 72 * 1.12) < 1e-5);
  assert.ok(
    Math.abs(
      cb.totalCostInr -
        (cb.materialCostInr +
          cb.processCostInr +
          cb.joinCostInr +
          cb.expectedRepairCostInr +
          1000),
    ) < 1e-5,
  );
});

test("FORM reliability and Monte Carlo Pf agree closely and handle zero load", () => {
  const zero = evaluateReliability(250, 0.08, 0.9, 0.1, 0, 500, 42);
  assert.equal(zero.beta, Infinity);
  assert.equal(zero.pfAnalytical, 0);
  assert.equal(zero.reliability, 1);
  assert.ok(Math.abs(normalCdf(0) - 0.5) < 1e-6);

  const rel = evaluateReliability(250, 0.08, 0.8, 0.1, 150, 15000, 123);
  assert.ok(Math.abs(rel.pfMc - rel.pfAnalytical) < 0.015);
  assert.ok(Math.abs(rel.reliability - (1 - rel.pfAnalytical)) < 1e-9);
});

test("galvanic logistic curve and identical-material check", () => {
  assert.equal(computeGalvanicProbability(-0.6, -0.6), 0);
  assert.ok(Math.abs(computeGalvanicProbability(0, GALVANIC_MIDPOINT_DE0_V) - 0.5) < 1e-6);
  const steel = MATERIALS[0];
  const { flaws, surv } = evaluateFlaws(steel, steel, CRITIC_RULES, new Set());
  assert.equal(flaws.length, 0);
  assert.equal(surv, 1);
});

test("normalization, weights, and all-rejected edge case", () => {
  assert.deepEqual(minMaxLowerBetter([5, 5, 5]), [1, 1, 1]);
  assert.deepEqual(minMaxLowerBetter([10, 20, 30]), [1, 0.5, 0]);
  const [a, b, c] = normalizeWeights(2, 1, 1);
  assert.ok(Math.abs(a + b + c - 1) < 1e-9);

  const impossible = { ...PART_PRESETS["battery tray"], maxMassKg: 1, maxCostInr: 100 };
  const out = runMatDuel(MATERIALS, CRITIC_RULES, impossible, { nMcRuns: 300, seed: 42 });
  assert.equal(out.winner, null);
  assert.equal(out.allRejectedShare, 1);
});

test("seeded MatDuel run is deterministic and two-agent critic engages", () => {
  const spec = PART_PRESETS["battery tray"];
  const a = runMatDuel(MATERIALS, CRITIC_RULES, spec, { useCritic: true, nMcRuns: 500, seed: 77 });
  const b = runMatDuel(MATERIALS, CRITIC_RULES, spec, { useCritic: true, nMcRuns: 500, seed: 77 });
  assert.equal(a.winner?.material.name, b.winner?.material.name);
  assert.equal(a.winner?.pBest, b.winner?.pBest);
  assert.ok(a.transcript.some((m) => m.speaker === "Critic"));
  const pSum = a.evaluations.reduce((acc, e) => acc + e.pBest, 0);
  assert.ok(Math.abs(pSum - 1) < 1e-6);

  const bench = runBenchmarkSuite(MATERIALS, CRITIC_RULES, BENCHMARK_CASES, 300, 42);
  assert.equal(bench.rows.length, 10);
  assert.ok(bench.duelHits >= bench.singleHits);
});
