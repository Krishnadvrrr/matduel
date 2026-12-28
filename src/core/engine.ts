import {
  DEFAULT_JOIN_COST_INR,
  DEFAULT_MC_RUNS,
  DEFAULT_PROCESS_BASE_INR,
  DEFAULT_RANDOM_SEED,
  DEFAULT_REPAIR_BASE_INR,
  DEFAULT_TOOLING_INR,
  DIRICHLET_CONCENTRATION_SCALE,
  GALVANIC_MIDPOINT_DE0_V,
  GALVANIC_MITIGATION_COST_INR,
  GALVANIC_MITIGATION_NAME,
  GALVANIC_MITIGATION_P_FACTOR,
  GALVANIC_STEEPNESS_A,
  LOAD_STRESS_COV,
  MATERIAL_PROCESS_COSTS,
  MAX_DEBATE_ROUNDS,
  MIN_FLAW_PROB_TO_ATTACK,
  MIN_STD_PA,
  MIN_THICKNESS_M,
  PROPERTY_DENSITY_COV,
  PROPERTY_PRICE_COV,
  PROPERTY_REPAIR_COV,
  STIFFNESS_GEOMETRY_FACTOR,
  STRESS_GEOMETRY_FACTOR,
  SURVIVAL_THRESHOLD,
  type PartSpec,
} from "./config";
import type { BenchmarkCase, CriticRule, Material } from "./data";

// Seeded Mulberry32 PRNG for reproducible demos and tests
class SeededRng {
  private state: number;
  private spare: number | null = null;

  constructor(seed: number) {
    this.state = seed >>> 0;
  }

  next(): number {
    let t = (this.state += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }

  gauss(mean = 0, std = 1): number {
    if (this.spare !== null) {
      const val = this.spare;
      this.spare = null;
      return mean + std * val;
    }
    let u = 0;
    let v = 0;
    while (u === 0) u = this.next();
    while (v === 0) v = this.next();
    const mag = Math.sqrt(-2.0 * Math.log(u));
    const z0 = mag * Math.cos(2.0 * Math.PI * v);
    this.spare = mag * Math.sin(2.0 * Math.PI * v);
    return mean + std * z0;
  }

  // Marsaglia-Tsang Gamma(shape, 1) sampler for Dirichlet weights
  gamma(shape: number): number {
    const k = Math.max(shape, 1e-3);
    if (k < 1) {
      const u = Math.max(this.next(), 1e-12);
      return this.gamma(k + 1) * Math.pow(u, 1 / k);
    }
    const d = k - 1 / 3;
    const c = 1 / Math.sqrt(9 * d);
    while (true) {
      let x = this.gauss(0, 1);
      let v = 1 + c * x;
      if (v <= 0) continue;
      v = v * v * v;
      const u = this.next();
      if (u < 1 - 0.0331 * x * x * x * x) return d * v;
      if (Math.log(Math.max(u, 1e-12)) < 0.5 * x * x + d * (1 - v + Math.log(v))) {
        return d * v;
      }
    }
  }

  dirichlet(alphas: number[]): number[] {
    const draws = alphas.map((a) => this.gamma(a));
    const sum = draws.reduce((acc, x) => acc + x, 0);
    if (sum <= 0) return alphas.map(() => 1 / alphas.length);
    return draws.map((d) => d / sum);
  }
}

// Abramowitz-Stegun erf approximation (max error < 1.5e-7)
function erf(x: number): number {
  const sign = x < 0 ? -1 : 1;
  const ax = Math.abs(x);
  const t = 1 / (1 + 0.3275911 * ax);
  const y =
    1 -
    (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) *
      t +
      0.254829592) *
      t) *
      Math.exp(-ax * ax);
  return sign * y;
}

export function normalCdf(x: number): number {
  return 0.5 * (1 + erf(x / Math.SQRT2));
}

export function isAluminum(name: string): boolean {
  const low = name.toLowerCase();
  return ["aluminium", "aluminum", "6061", "7075", "5052"].some((k) =>
    low.includes(k),
  );
}

export function isSteel(name: string): boolean {
  return name.toLowerCase().includes("steel");
}

export function isMagnesium(name: string): boolean {
  const low = name.toLowerCase();
  return low.includes("magnesium") || low.includes("az31");
}

export function isLightAlloy(name: string): boolean {
  return isAluminum(name) || isMagnesium(name);
}

export function computeThicknessForStiffness(
  stiffnessNM: number,
  lengthM: number,
  widthM: number,
  eGPa: number,
): number {
  const ePa = eGPa * 1e9;
  const tCubed =
    (stiffnessNM * Math.pow(lengthM, 3)) /
    (STIFFNESS_GEOMETRY_FACTOR * ePa * widthM);
  return Math.max(Math.cbrt(tCubed), MIN_THICKNESS_M);
}

export function computeMass(
  density: number,
  widthM: number,
  lengthM: number,
  thicknessM: number,
): number {
  return density * widthM * lengthM * thicknessM;
}

export function computeAshbyIndex(density: number, eGPa: number): number {
  return density / Math.cbrt(eGPa);
}

export function computeAppliedStressMPa(
  loadFN: number,
  lengthM: number,
  widthM: number,
  thicknessM: number,
): number {
  if (loadFN === 0) return 0;
  return (
    (STRESS_GEOMETRY_FACTOR * loadFN * lengthM) /
    (widthM * thicknessM * thicknessM) /
    1e6
  );
}

export function computeGalvanicProbability(
  potentialAV: number,
  potentialBV: number,
): number {
  const dE = Math.abs(potentialAV - potentialBV);
  if (dE === 0) return 0;
  const exponent = -GALVANIC_STEEPNESS_A * (dE - GALVANIC_MIDPOINT_DE0_V);
  if (exponent > 700) return 0;
  if (exponent < -700) return 1;
  return 1 / (1 + Math.exp(exponent));
}

export interface CostBreakdown {
  materialCostInr: number;
  processCostInr: number;
  joinCostInr: number;
  expectedRepairCostInr: number;
  mitigationCostInr: number;
  totalCostInr: number;
}

export function computeCostBreakdown(
  materialName: string,
  massKg: number,
  priceInrPerKg: number,
  scrapFraction: number,
  repairCostFactor: number,
  pDamage: number,
  annualVolume: number,
  extraMitigationCostInr = 0,
): CostBreakdown {
  const ov = MATERIAL_PROCESS_COSTS[materialName];
  const processBase = ov?.processBaseInr ?? DEFAULT_PROCESS_BASE_INR;
  const joinBase = ov?.joinCostInr ?? DEFAULT_JOIN_COST_INR;
  const toolingTotal = ov?.toolingInr ?? DEFAULT_TOOLING_INR;
  const materialCostInr = massKg * priceInrPerKg * (1 + scrapFraction);
  const processCostInr = processBase + toolingTotal / Math.max(annualVolume, 1);
  const joinCostInr = joinBase;
  const expectedRepairCostInr =
    pDamage * DEFAULT_REPAIR_BASE_INR * repairCostFactor;
  return {
    materialCostInr,
    processCostInr,
    joinCostInr,
    expectedRepairCostInr,
    mitigationCostInr: extraMitigationCostInr,
    totalCostInr:
      materialCostInr +
      processCostInr +
      joinCostInr +
      expectedRepairCostInr +
      extraMitigationCostInr,
  };
}

export interface ReliabilityResult {
  muR: number;
  sigmaR: number;
  muS: number;
  sigmaS: number;
  combinedCov: number;
  beta: number;
  pfAnalytical: number;
  reliability: number;
  pfMc: number;
}

export function evaluateReliability(
  yieldMPa: number,
  yieldCov: number,
  weldKnockdown: number,
  weldCov: number,
  sigmaAppliedMPa: number,
  nMcSamples = 2000,
  seed = DEFAULT_RANDOM_SEED,
): ReliabilityResult {
  const muR = yieldMPa * weldKnockdown;
  const combinedCov = Math.hypot(yieldCov, weldCov);
  const sigmaR = Math.max(muR * combinedCov, MIN_STD_PA);
  const muS = sigmaAppliedMPa;
  const sigmaS = LOAD_STRESS_COV * sigmaAppliedMPa;

  if (sigmaAppliedMPa === 0) {
    return {
      muR,
      sigmaR,
      muS: 0,
      sigmaS: 0,
      combinedCov,
      beta: Infinity,
      pfAnalytical: 0,
      reliability: 1,
      pfMc: 0,
    };
  }

  const denom = Math.hypot(sigmaR, sigmaS);
  const beta = (muR - muS) / denom;
  const pfAnalytical = Math.min(Math.max(normalCdf(-beta), 0), 1);
  const rng = new SeededRng(seed);
  let failures = 0;
  for (let i = 0; i < nMcSamples; i++) {
    if (rng.gauss(muR, sigmaR) < rng.gauss(muS, sigmaS)) failures++;
  }
  return {
    muR,
    sigmaR,
    muS,
    sigmaS,
    combinedCov,
    beta,
    pfAnalytical,
    reliability: 1 - pfAnalytical,
    pfMc: failures / nMcSamples,
  };
}

export interface TriggeredFlaw {
  id: string;
  title: string;
  basePk: number;
  effectivePk: number;
  evidence: string;
  explanation: string;
  mitigation: string;
  mitigationName: string;
  mitigationCostInr: number;
  mitigationPFactor: number;
  mitigated: boolean;
}

function ruleMatches(
  ruleId: string,
  mat: Material,
  joined: Material,
): boolean {
  switch (ruleId) {
    case "brittle_intermetallic_joint":
      return isAluminum(mat.name) && isSteel(joined.name);
    case "high_repair_cost":
      return mat.repair_cost_factor >= 2.2;
    case "supply_price_volatility":
      return mat.price_inr_per_kg >= 500;
    case "high_carbon_footprint":
      return mat.density_kg_m3 < 5000 && mat.price_inr_per_kg >= 250;
    case "low_weldability":
      return mat.weld_knockdown <= 0.72;
    case "thermal_distortion":
      return isLightAlloy(mat.name) && isSteel(joined.name);
    default:
      return false;
  }
}

export function evaluateFlaws(
  mat: Material,
  joined: Material,
  rules: CriticRule[],
  mitigatedIds: Set<string>,
): { flaws: TriggeredFlaw[]; surv: number } {
  const flaws: TriggeredFlaw[] = [];
  const dE = Math.abs(mat.galvanic_potential_V - joined.galvanic_potential_V);
  const pGal = computeGalvanicProbability(
    mat.galvanic_potential_V,
    joined.galvanic_potential_V,
  );
  if (pGal >= MIN_FLAW_PROB_TO_ATTACK) {
    const mit = mitigatedIds.has("galvanic_corrosion");
    flaws.push({
      id: "galvanic_corrosion",
      title: "Galvanic Corrosion Couple",
      basePk: pGal,
      effectivePk: mit ? pGal * GALVANIC_MITIGATION_P_FACTOR : pGal,
      evidence: `|dE| = |(${mat.galvanic_potential_V.toFixed(2)} V) - (${joined.galvanic_potential_V.toFixed(2)} V)| = ${dE.toFixed(2)} V`,
      explanation: `Potential difference of ${dE.toFixed(2)} V against ${joined.name} drives accelerated galvanic corrosion in wet road-salt exposure.`,
      mitigation: `Apply ${GALVANIC_MITIGATION_NAME} to break electrical continuity across the fastener and flange interface.`,
      mitigationName: GALVANIC_MITIGATION_NAME,
      mitigationCostInr: GALVANIC_MITIGATION_COST_INR,
      mitigationPFactor: GALVANIC_MITIGATION_P_FACTOR,
      mitigated: mit,
    });
  }

  for (const r of rules) {
    if (ruleMatches(r.id, mat, joined)) {
      const mit = mitigatedIds.has(r.id);
      flaws.push({
        id: r.id,
        title: r.title,
        basePk: r.p_k,
        effectivePk: mit ? r.p_k * r.mitigation_p_factor : r.p_k,
        evidence: `Rule ${r.id} triggered (${r.condition})`,
        explanation: r.explanation,
        mitigation: r.mitigation,
        mitigationName: r.mitigation_name,
        mitigationCostInr: r.mitigation_cost_inr,
        mitigationPFactor: r.mitigation_p_factor,
        mitigated: mit,
      });
    }
  }

  const surv = flaws.reduce(
    (acc, f) => acc * (1 - Math.min(Math.max(f.effectivePk, 0), 1)),
    1,
  );
  return { flaws, surv };
}

export function normalizeWeights(
  wWeight: number,
  wCost: number,
  wRepair: number,
): [number, number, number] {
  const a = Math.max(wWeight, 0);
  const b = Math.max(wCost, 0);
  const c = Math.max(wRepair, 0);
  const sum = a + b + c;
  if (sum <= 0) return [1 / 3, 1 / 3, 1 / 3];
  return [a / sum, b / sum, c / sum];
}

export function minMaxLowerBetter(values: number[]): number[] {
  if (values.length === 0) return [];
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  if (hi - lo <= 1e-12) return values.map(() => 1);
  return values.map((v) => (hi - v) / (hi - lo));
}

const PLACEHOLDER_CTE_PER_K: Record<string, number> = {
  "mild steel": 12e-6,
  "high-strength steel": 12e-6,
  "aluminium 5052": 23.8e-6,
  "6061-T6": 23.6e-6,
  "7075-T6": 23.4e-6,
  "magnesium AZ31": 26e-6,
  "titanium Ti-6Al-4V": 8.6e-6,
  CFRP: 2.0e-6,
};
const THERMAL_DELTA_T_K = 80;

export interface CandidateEvaluation {
  material: Material;
  thicknessMm: number;
  massKg: number;
  ashbyIndex: number;
  sigmaAppliedMPa: number;
  deflectionMm: number;
  thermalExpansionMm: number;
  factorOfSafety: number;
  cost: CostBreakdown;
  reliability: ReliabilityResult;
  flaws: TriggeredFlaw[];
  surv: number;
  nMass: number;
  nCost: number;
  nRepair: number;
  utility: number;
  score: number;
  pBest: number;
  rejected: boolean;
  rejectionReasons: string[];
  appliedMitigations: string[];
  mainRisk: string;
  verdict: "Recommended" | "Runner-up" | "Rejected";
  isPareto: boolean;
}

export function evaluateAllCandidates(
  materials: Material[],
  joinedTo: Material,
  rules: CriticRule[],
  spec: PartSpec,
  mitMap: Map<string, Set<string>>,
  useCritic: boolean,
  nMcSamples = 2000,
  seed = DEFAULT_RANDOM_SEED,
): CandidateEvaluation[] {
  const [wW, wC, wR] = normalizeWeights(spec.wWeight, spec.wCost, spec.wRepair);
  const list: CandidateEvaluation[] = materials.map((mat, idx) => {
    const tM = computeThicknessForStiffness(
      spec.stiffnessNM,
      spec.lM,
      spec.bM,
      mat.E_GPa,
    );
    const massKg = computeMass(mat.density_kg_m3, spec.bM, spec.lM, tM);
    const ashbyIndex = computeAshbyIndex(mat.density_kg_m3, mat.E_GPa);
    const sigmaAppliedMPa = computeAppliedStressMPa(
      spec.loadFN,
      spec.lM,
      spec.bM,
      tM,
    );
    const deflectionMm =
      spec.loadFN === 0 ? 0 : (spec.loadFN / spec.stiffnessNM) * 1000;
    const cte = PLACEHOLDER_CTE_PER_K[mat.name] ?? 15e-6;
    const thermalExpansionMm = cte * spec.lM * THERMAL_DELTA_T_K * 1000;
    const muR = mat.yield_MPa * mat.weld_knockdown;
    const factorOfSafety =
      sigmaAppliedMPa > 0 ? muR / sigmaAppliedMPa : Infinity;
    const appliedSet = mitMap.get(mat.name) ?? new Set<string>();
    const { flaws, surv } = evaluateFlaws(mat, joinedTo, rules, appliedSet);
    const extraCost = flaws
      .filter((f) => f.mitigated)
      .reduce((acc, f) => acc + f.mitigationCostInr, 0);
    const cost = computeCostBreakdown(
      mat.name,
      massKg,
      mat.price_inr_per_kg,
      mat.scrap_fraction,
      mat.repair_cost_factor,
      mat.p_damage,
      spec.annualVolume,
      extraCost,
    );
    const reliability = evaluateReliability(
      mat.yield_MPa,
      mat.yield_cov,
      mat.weld_knockdown,
      mat.weld_cov,
      sigmaAppliedMPa,
      nMcSamples,
      seed + idx * 17,
    );
    const rejectionReasons: string[] = [];
    if (massKg > spec.maxMassKg) {
      rejectionReasons.push(
        `Exceeds max mass (${massKg.toFixed(1)} kg > ${spec.maxMassKg.toFixed(1)} kg)`,
      );
    }
    if (cost.totalCostInr > spec.maxCostInr) {
      rejectionReasons.push(
        `Exceeds max cost (INR ${Math.round(cost.totalCostInr).toLocaleString()} > INR ${Math.round(spec.maxCostInr).toLocaleString()})`,
      );
    }
    const unmitigated = flaws.filter((f) => !f.mitigated);
    let mainRisk = "No active flaw triggered";
    if (unmitigated.length > 0) {
      const top = unmitigated.reduce((a, b) =>
        b.effectivePk > a.effectivePk ? b : a,
      );
      mainRisk = `${top.title} (p=${top.effectivePk.toFixed(2)})`;
    } else if (flaws.length > 0) {
      const top = flaws.reduce((a, b) =>
        b.effectivePk > a.effectivePk ? b : a,
      );
      mainRisk = `${top.title} [mitigated] (p=${top.effectivePk.toFixed(2)})`;
    }

    return {
      material: mat,
      thicknessMm: tM * 1000,
      massKg,
      ashbyIndex,
      sigmaAppliedMPa,
      deflectionMm,
      thermalExpansionMm,
      factorOfSafety,
      cost,
      reliability,
      flaws,
      surv: useCritic ? surv : 1.0,
      nMass: 0,
      nCost: 0,
      nRepair: 0,
      utility: 0,
      score: 0,
      pBest: 0,
      rejected: rejectionReasons.length > 0,
      rejectionReasons,
      appliedMitigations: flaws.filter((f) => f.mitigated).map((f) => f.mitigationName),
      mainRisk,
      verdict: "Runner-up",
      isPareto: false,
    };
  });

  const nM = minMaxLowerBetter(list.map((r) => r.massKg));
  const nC = minMaxLowerBetter(list.map((r) => r.cost.totalCostInr));
  const nR = minMaxLowerBetter(list.map((r) => r.material.repair_cost_factor));

  list.forEach((r, i) => {
    r.nMass = nM[i];
    r.nCost = nC[i];
    r.nRepair = nR[i];
    r.utility = wW * r.nMass + wC * r.nCost + wR * r.nRepair;
    r.score = r.reliability.reliability * r.surv * r.utility;
  });

  // Pareto frontier on (massKg, totalCostInr)
  for (let i = 0; i < list.length; i++) {
    let dominated = false;
    for (let j = 0; j < list.length; j++) {
      if (i === j) continue;
      if (
        list[j].massKg <= list[i].massKg &&
        list[j].cost.totalCostInr <= list[i].cost.totalCostInr &&
        (list[j].massKg < list[i].massKg ||
          list[j].cost.totalCostInr < list[i].cost.totalCostInr)
      ) {
        dominated = true;
        break;
      }
    }
    list[i].isPareto = !dominated;
  }

  list.sort((a, b) => {
    if (a.rejected !== b.rejected) return a.rejected ? 1 : -1;
    return b.score - a.score;
  });

  list.forEach((r, idx) => {
    r.verdict = r.rejected ? "Rejected" : idx === 0 ? "Recommended" : "Runner-up";
  });

  return list;
}

export interface BattleMessage {
  roundNum: number;
  speaker: "Proposer" | "Critic" | "Judge";
  targetMaterial: string;
  headline: string;
  message: string;
  evidence: string;
  scoreAfter: number;
  survAfter: number;
  weightScore: number;
  costScore: number;
  riskScore: number;
  mitigationApplied?: string;
}

export interface HistogramBin {
  rangeLabel: string;
  midpoint: number;
  strengthCount: number;
  loadCount: number;
}

export interface SimulationOutput {
  spec: PartSpec;
  useCritic: boolean;
  roundsCompleted: number;
  stopReason: string;
  evaluations: CandidateEvaluation[];
  transcript: BattleMessage[];
  winner: CandidateEvaluation | null;
  allRejectedShare: number;
  nMcRuns: number;
  seed: number;
  histogramBins: HistogramBin[];
  whyNotOthers: Array<{
    material: string;
    verdict: string;
    reason: string;
    mainRisk: string;
  }>;
}

function buildHistogramBins(
  winner: CandidateEvaluation | null,
  seed: number,
  nSamples = 1200,
  numBins = 24,
): HistogramBin[] {
  if (!winner) return [];
  const rng = new SeededRng(seed + 999);
  const strength: number[] = [];
  const load: number[] = [];
  for (let i = 0; i < nSamples; i++) {
    strength.push(rng.gauss(winner.reliability.muR, winner.reliability.sigmaR));
    load.push(
      winner.reliability.muS > 0
        ? rng.gauss(winner.reliability.muS, winner.reliability.sigmaS)
        : 0,
    );
  }
  const all = [...strength, ...load];
  const minVal = Math.max(0, Math.min(...all));
  const maxVal = Math.max(minVal + 1, Math.max(...all));
  const width = (maxVal - minVal) / numBins;
  const bins: HistogramBin[] = Array.from({ length: numBins }, (_, i) => {
    const start = minVal + i * width;
    const mid = start + width / 2;
    return {
      rangeLabel: `${mid.toFixed(0)}`,
      midpoint: mid,
      strengthCount: 0,
      loadCount: 0,
    };
  });
  for (const s of strength) {
    const idx = Math.min(numBins - 1, Math.max(0, Math.floor((s - minVal) / width)));
    bins[idx].strengthCount++;
  }
  for (const l of load) {
    const idx = Math.min(numBins - 1, Math.max(0, Math.floor((l - minVal) / width)));
    bins[idx].loadCount++;
  }
  return bins;
}

function runConfidence(
  evaluations: CandidateEvaluation[],
  spec: PartSpec,
  nRuns: number,
  seed: number,
  useCritic: boolean,
): { pBestMap: Map<string, number>; allRejectedShare: number } {
  const feasibleIdx = evaluations
    .map((e, i) => (e.rejected ? -1 : i))
    .filter((i) => i >= 0);
  const counts = new Map<string, number>();
  evaluations.forEach((e) => counts.set(e.material.name, 0));
  if (feasibleIdx.length === 0) {
    return { pBestMap: counts, allRejectedShare: 1 };
  }

  const [wW, wC, wR] = normalizeWeights(spec.wWeight, spec.wCost, spec.wRepair);
  const alphas = [
    Math.max(wW * DIRICHLET_CONCENTRATION_SCALE, 0.25),
    Math.max(wC * DIRICHLET_CONCENTRATION_SCALE, 0.25),
    Math.max(wR * DIRICHLET_CONCENTRATION_SCALE, 0.25),
  ];
  const rng = new SeededRng(seed);
  const n = evaluations.length;
  const ms = new Array<number>(n);
  const cs = new Array<number>(n);
  const rs = new Array<number>(n);

  for (let run = 0; run < nRuns; run++) {
    const [w0, w1, w2] = rng.dirichlet(alphas);
    let mLo = Infinity;
    let mHi = -Infinity;
    let cLo = Infinity;
    let cHi = -Infinity;
    let rLo = Infinity;
    let rHi = -Infinity;

    for (let i = 0; i < n; i++) {
      const e = evaluations[i];
      const mv = Math.max(0.1, e.massKg * rng.gauss(1, PROPERTY_DENSITY_COV));
      const cv = Math.max(1, e.cost.totalCostInr * rng.gauss(1, PROPERTY_PRICE_COV));
      const rv = Math.max(
        0.1,
        e.material.repair_cost_factor * rng.gauss(1, PROPERTY_REPAIR_COV),
      );
      ms[i] = mv;
      cs[i] = cv;
      rs[i] = rv;
      if (mv < mLo) mLo = mv;
      if (mv > mHi) mHi = mv;
      if (cv < cLo) cLo = cv;
      if (cv > cHi) cHi = cv;
      if (rv < rLo) rLo = rv;
      if (rv > rHi) rHi = rv;
    }

    let bestIdx = -1;
    let bestScore = -1;
    for (const i of feasibleIdx) {
      const e = evaluations[i];
      const nm = mHi - mLo > 1e-12 ? (mHi - ms[i]) / (mHi - mLo) : 1;
      const nc = cHi - cLo > 1e-12 ? (cHi - cs[i]) / (cHi - cLo) : 1;
      const nr = rHi - rLo > 1e-12 ? (rHi - rs[i]) / (rHi - rLo) : 1;
      const muR = Math.max(
        1,
        e.material.yield_MPa * e.material.weld_knockdown * rng.gauss(1, 0.03),
      );
      const comb = Math.hypot(e.material.yield_cov, e.material.weld_cov);
      const sR = Math.max(MIN_STD_PA, muR * comb);
      const muS = e.reliability.muS;
      const rel =
        muS === 0
          ? 1
          : normalCdf((muR - muS) / Math.hypot(sR, LOAD_STRESS_COV * muS));
      const surv = useCritic ? e.surv : 1;
      const sc = rel * surv * (w0 * nm + w1 * nc + w2 * nr);
      if (sc > bestScore) {
        bestScore = sc;
        bestIdx = i;
      }
    }
    if (bestIdx >= 0) {
      const name = evaluations[bestIdx].material.name;
      counts.set(name, (counts.get(name) ?? 0) + 1);
    }
  }

  const pBestMap = new Map<string, number>();
  counts.forEach((v, k) => pBestMap.set(k, v / nRuns));
  return { pBestMap, allRejectedShare: 0 };
}

function buildWhyNotOthers(
  evals: CandidateEvaluation[],
  winner: CandidateEvaluation | null,
) {
  return evals
    .filter((e) => !winner || e.material.name !== winner.material.name)
    .map((e) => ({
      material: e.material.name,
      verdict: e.verdict,
      mainRisk: e.mainRisk,
      reason: e.rejected
        ? e.rejectionReasons.join("; ")
        : winner
          ? `Feasible but scored ${(winner.score - e.score).toFixed(3)} lower than ${winner.material.name} (Score ${e.score.toFixed(3)} vs ${winner.score.toFixed(3)}; primary risk: ${e.mainRisk}).`
          : "No feasible winner found.",
    }));
}

export function runMatDuel(
  materials: Material[],
  rules: CriticRule[],
  spec: PartSpec,
  options: { useCritic?: boolean; nMcRuns?: number; seed?: number } = {},
): SimulationOutput {
  const useCritic = options.useCritic ?? true;
  const nMcRuns = options.nMcRuns ?? DEFAULT_MC_RUNS;
  const seed = options.seed ?? DEFAULT_RANDOM_SEED;
  const joinedTo =
    materials.find((m) => m.name.toLowerCase() === spec.joinedTo.toLowerCase()) ??
    materials[0];

  const mitMap = new Map<string, Set<string>>();
  const transcript: BattleMessage[] = [];
  let evals = evaluateAllCandidates(
    materials,
    joinedTo,
    rules,
    spec,
    mitMap,
    useCritic,
    Math.min(nMcRuns, 2000),
    seed,
  );
  const pickLeader = (arr: CandidateEvaluation[]) =>
    arr.find((e) => !e.rejected) ?? null;

  if (!pickLeader(evals)) {
    transcript.push({
      roundNum: 1,
      speaker: "Judge",
      targetMaterial: "None",
      headline: "All candidates rejected",
      message: `Every candidate violated mass (<= ${spec.maxMassKg.toFixed(1)} kg) or cost (<= INR ${Math.round(spec.maxCostInr).toLocaleString()}) constraints. Relax spec limits and re-run.`,
      evidence: `0 / ${evals.length} feasible candidates`,
      scoreAfter: 0,
      survAfter: 0,
      weightScore: 0,
      costScore: 0,
      riskScore: 0,
    });
    return {
      spec,
      useCritic,
      roundsCompleted: 0,
      stopReason: "All candidates rejected by mass or cost constraints.",
      evaluations: evals,
      transcript,
      winner: null,
      allRejectedShare: 1,
      nMcRuns,
      seed,
      histogramBins: [],
      whyNotOthers: buildWhyNotOthers(evals, null),
    };
  }

  if (!useCritic) {
    const leader = pickLeader(evals)!;
    transcript.push({
      roundNum: 1,
      speaker: "Proposer",
      targetMaterial: leader.material.name,
      headline: `Baseline proposal: ${leader.material.name}`,
      message: `Proposer selects ${leader.material.name} for the ${spec.partType} joined to ${joinedTo.name}. Mass is ${leader.massKg.toFixed(2)} kg (t=${leader.thicknessMm.toFixed(2)} mm), total cost is INR ${Math.round(leader.cost.totalCostInr).toLocaleString()}, beta=${Number.isFinite(leader.reliability.beta) ? leader.reliability.beta.toFixed(2) : "inf"}, and Score=${leader.score.toFixed(3)} (no critic penalty applied).`,
      evidence: `Rel=${leader.reliability.reliability.toFixed(4)}, Ashby=${leader.ashbyIndex.toFixed(1)}, Surv=1.00 (critic disabled)`,
      scoreAfter: leader.score,
      survAfter: 1,
      weightScore: leader.nMass,
      costScore: leader.nCost,
      riskScore: 1,
    });
    const { pBestMap, allRejectedShare } = runConfidence(
      evals,
      spec,
      nMcRuns,
      seed,
      false,
    );
    evals.forEach((e) => (e.pBest = pBestMap.get(e.material.name) ?? 0));
    return {
      spec,
      useCritic: false,
      roundsCompleted: 1,
      stopReason: "Single-agent baseline complete (critic loop disabled).",
      evaluations: evals,
      transcript,
      winner: leader,
      allRejectedShare,
      nMcRuns,
      seed,
      histogramBins: buildHistogramBins(leader, seed),
      whyNotOthers: buildWhyNotOthers(evals, leader),
    };
  }

  // Two-agent loop: Round 1 opens on unpenalized naive winner
  const baselineEvals = evaluateAllCandidates(
    materials,
    joinedTo,
    rules,
    spec,
    new Map(),
    false,
    Math.min(nMcRuns, 2000),
    seed,
  );
  const openingPickName =
    (pickLeader(baselineEvals) ?? pickLeader(evals)!).material.name;

  let roundsCompleted = 0;
  let stopReason = `Reached maximum debate rounds (${MAX_DEBATE_ROUNDS}).`;

  for (let rnd = 1; rnd <= MAX_DEBATE_ROUNDS; rnd++) {
    roundsCompleted = rnd;
    const leader = pickLeader(evals);
    if (!leader) {
      stopReason = "All candidates rejected after mitigation cost updates.";
      break;
    }
    const target =
      rnd === 1
        ? evals.find((e) => e.material.name === openingPickName && !e.rejected) ??
          leader
        : leader;

    if (rnd === 1) {
      const baseT =
        baselineEvals.find((e) => e.material.name === target.material.name) ??
        target;
      transcript.push({
        roundNum: rnd,
        speaker: "Proposer",
        targetMaterial: target.material.name,
        headline: `Opening proposal: ${target.material.name}`,
        message: `Proposer leads with ${target.material.name} for the ${spec.partType} joined to ${joinedTo.name}. Required thickness is ${target.thicknessMm.toFixed(2)} mm, mass ${target.massKg.toFixed(2)} kg, cost INR ${Math.round(target.cost.totalCostInr).toLocaleString()}, analytical beta=${Number.isFinite(target.reliability.beta) ? target.reliability.beta.toFixed(2) : "inf"} (Rel=${target.reliability.reliability.toFixed(4)}), baseline Score=${baseT.score.toFixed(3)} (Surv=${target.surv.toFixed(3)} after rules).`,
        evidence: `BaseScore=${baseT.score.toFixed(3)}, Score=${target.score.toFixed(3)}, Ashby=${target.ashbyIndex.toFixed(1)}, Pf=${target.reliability.pfAnalytical.toExponential(2)}`,
        scoreAfter: target.score,
        survAfter: target.surv,
        weightScore: target.nMass,
        costScore: target.nCost,
        riskScore: target.surv,
      });
    }

    if (target.surv >= SURVIVAL_THRESHOLD) {
      stopReason = `Judge stopped at Round ${rnd}: ${target.material.name} passed survival threshold (Surv ${target.surv.toFixed(3)} >= ${SURVIVAL_THRESHOLD.toFixed(2)}).`;
      transcript.push({
        roundNum: rnd,
        speaker: "Judge",
        targetMaterial: target.material.name,
        headline: `Threshold cleared: ${target.material.name}`,
        message: stopReason,
        evidence: `Surv=${target.surv.toFixed(3)} >= ${SURVIVAL_THRESHOLD.toFixed(2)}, Score=${target.score.toFixed(3)}`,
        scoreAfter: target.score,
        survAfter: target.surv,
        weightScore: target.nMass,
        costScore: target.nCost,
        riskScore: target.surv,
      });
      break;
    }

    const candidates = target.flaws.filter(
      (f) => !f.mitigated && f.effectivePk >= MIN_FLAW_PROB_TO_ATTACK,
    );
    if (candidates.length === 0) {
      stopReason = `Judge stopped at Round ${rnd}: no unmitigated flaws remain on ${target.material.name} (Surv=${target.surv.toFixed(3)}).`;
      transcript.push({
        roundNum: rnd,
        speaker: "Judge",
        targetMaterial: target.material.name,
        headline: `No further flaws on ${target.material.name}`,
        message: stopReason,
        evidence: `Surv=${target.surv.toFixed(3)}, Score=${target.score.toFixed(3)}`,
        scoreAfter: target.score,
        survAfter: target.surv,
        weightScore: target.nMass,
        costScore: target.nCost,
        riskScore: target.surv,
      });
      break;
    }

    const flaw = candidates.reduce((a, b) =>
      b.effectivePk > a.effectivePk ? b : a,
    );
    transcript.push({
      roundNum: rnd,
      speaker: "Critic",
      targetMaterial: target.material.name,
      headline: `Attack: ${flaw.title}`,
      message: `Challenge against ${target.material.name}: ${flaw.title} adds failure probability p_k=${flaw.effectivePk.toFixed(3)}, pulling survival down to Surv=${target.surv.toFixed(3)}. ${flaw.explanation} Evidence: ${flaw.evidence}.`,
      evidence: `Rule=${flaw.id}, p_k=${flaw.effectivePk.toFixed(3)}, ${flaw.evidence}`,
      scoreAfter: target.score,
      survAfter: target.surv,
      weightScore: target.nMass,
      costScore: target.nCost,
      riskScore: target.surv,
    });

    const prevScore = target.score;
    const prevSurv = target.surv;
    const prevCost = target.cost.totalCostInr;
    if (!mitMap.has(target.material.name)) {
      mitMap.set(target.material.name, new Set());
    }
    mitMap.get(target.material.name)!.add(flaw.id);

    evals = evaluateAllCandidates(
      materials,
      joinedTo,
      rules,
      spec,
      mitMap,
      true,
      Math.min(nMcRuns, 2000),
      seed,
    );
    const updated =
      evals.find((e) => e.material.name === target.material.name) ?? target;
    const newLeader = pickLeader(evals);
    const leadChange =
      newLeader && newLeader.material.name !== target.material.name
        ? `Lead shifts to ${newLeader.material.name} (Score ${newLeader.score.toFixed(3)}, Surv ${newLeader.surv.toFixed(3)}).`
        : `${target.material.name} retains the lead.`;
    const newPk = flaw.basePk * flaw.mitigationPFactor;

    transcript.push({
      roundNum: rnd,
      speaker: "Proposer",
      targetMaterial: target.material.name,
      headline: `Mitigation: ${flaw.mitigationName}`,
      message: `Mitigated ${flaw.title} on ${target.material.name} using ${flaw.mitigationName} (+INR ${Math.round(flaw.mitigationCostInr).toLocaleString()}). Penalty drops from p_k=${flaw.effectivePk.toFixed(3)} to ${newPk.toFixed(3)}; Surv rises ${prevSurv.toFixed(3)} -> ${updated.surv.toFixed(3)}, cost INR ${Math.round(prevCost).toLocaleString()} -> INR ${Math.round(updated.cost.totalCostInr).toLocaleString()}, Score ${prevScore.toFixed(3)} -> ${updated.score.toFixed(3)}. ${leadChange}`,
      evidence: `+INR ${Math.round(flaw.mitigationCostInr).toLocaleString()}, p_k ${flaw.effectivePk.toFixed(3)} -> ${newPk.toFixed(3)}`,
      scoreAfter: updated.score,
      survAfter: updated.surv,
      weightScore: updated.nMass,
      costScore: updated.nCost,
      riskScore: updated.surv,
      mitigationApplied: flaw.mitigationName,
    });
  }

  const finalWinner = pickLeader(evals);
  const { pBestMap, allRejectedShare } = runConfidence(
    evals,
    spec,
    nMcRuns,
    seed,
    true,
  );
  evals.forEach((e) => (e.pBest = pBestMap.get(e.material.name) ?? 0));

  return {
    spec,
    useCritic: true,
    roundsCompleted,
    stopReason,
    evaluations: evals,
    transcript,
    winner: finalWinner,
    allRejectedShare,
    nMcRuns,
    seed,
    histogramBins: buildHistogramBins(finalWinner, seed),
    whyNotOthers: buildWhyNotOthers(evals, finalWinner),
  };
}

export interface BenchmarkRow {
  caseId: string;
  description: string;
  expected: string;
  singlePick: string;
  singleOk: boolean;
  duelPick: string;
  duelOk: boolean;
  notes: string;
}

export function runBenchmarkSuite(
  materials: Material[],
  rules: CriticRule[],
  cases: BenchmarkCase[],
  nMcRuns = 800,
  seed = DEFAULT_RANDOM_SEED,
): { rows: BenchmarkRow[]; singleHits: number; duelHits: number } {
  let singleHits = 0;
  let duelHits = 0;
  const rows: BenchmarkRow[] = cases.map((bc) => {
    const outS = runMatDuel(materials, rules, bc.spec, {
      useCritic: false,
      nMcRuns,
      seed,
    });
    const outD = runMatDuel(materials, rules, bc.spec, {
      useCritic: true,
      nMcRuns,
      seed,
    });
    const singlePick = outS.winner?.material.name ?? "None";
    const duelPick = outD.winner?.material.name ?? "None";
    const singleOk = singlePick.toLowerCase() === bc.expectedMaterial.toLowerCase();
    const duelOk = duelPick.toLowerCase() === bc.expectedMaterial.toLowerCase();
    if (singleOk) singleHits++;
    if (duelOk) duelHits++;
    return {
      caseId: bc.caseId,
      description: bc.description,
      expected: bc.expectedMaterial,
      singlePick,
      singleOk,
      duelPick,
      duelOk,
      notes: bc.notes,
    };
  });
  return { rows, singleHits, duelHits };
}
