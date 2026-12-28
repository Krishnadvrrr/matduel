export const DISCLAIMER_TEXT =
  "Pre-screening decision support. Not a safety certification.";

export const STIFFNESS_GEOMETRY_FACTOR = 4.0;
export const STRESS_GEOMETRY_FACTOR = 1.5;
export const LOAD_STRESS_COV = 0.15;
export const MIN_THICKNESS_M = 1e-4;
export const MIN_STD_PA = 1e-6;

export const GALVANIC_STEEPNESS_A = 14.0;
export const GALVANIC_MIDPOINT_DE0_V = 0.35;
export const GALVANIC_MITIGATION_NAME = "E-coat dielectric barrier + isolator washers";
export const GALVANIC_MITIGATION_COST_INR = 1450.0;
export const GALVANIC_MITIGATION_P_FACTOR = 0.18;

export const DEFAULT_PROCESS_BASE_INR = 1200.0;
export const DEFAULT_JOIN_COST_INR = 950.0;
export const DEFAULT_REPAIR_BASE_INR = 4200.0;
export const DEFAULT_TOOLING_INR = 18_000_000.0;

export const MATERIAL_PROCESS_COSTS: Record<
  string,
  { processBaseInr: number; joinCostInr: number; toolingInr: number }
> = {
  "mild steel": { processBaseInr: 950, joinCostInr: 650, toolingInr: 14_000_000 },
  "high-strength steel": { processBaseInr: 1250, joinCostInr: 800, toolingInr: 18_000_000 },
  "aluminium 5052": { processBaseInr: 1450, joinCostInr: 1100, toolingInr: 20_000_000 },
  "6061-T6": { processBaseInr: 1600, joinCostInr: 1250, toolingInr: 22_000_000 },
  "7075-T6": { processBaseInr: 2100, joinCostInr: 1600, toolingInr: 26_000_000 },
  "magnesium AZ31": { processBaseInr: 2400, joinCostInr: 1850, toolingInr: 28_000_000 },
  "titanium Ti-6Al-4V": { processBaseInr: 4800, joinCostInr: 2600, toolingInr: 32_000_000 },
  CFRP: { processBaseInr: 5200, joinCostInr: 2900, toolingInr: 40_000_000 },
};

export const MAX_DEBATE_ROUNDS = 3;
export const SURVIVAL_THRESHOLD = 0.8;
export const MIN_FLAW_PROB_TO_ATTACK = 0.05;

export const DEFAULT_MC_RUNS = 10_000;
export const DEFAULT_RANDOM_SEED = 42;
export const DIRICHLET_CONCENTRATION_SCALE = 12.0;
export const PROPERTY_DENSITY_COV = 0.02;
export const PROPERTY_PRICE_COV = 0.08;
export const PROPERTY_REPAIR_COV = 0.08;

export interface PartSpec {
  partType: string;
  bM: number;
  lM: number;
  stiffnessNM: number;
  loadFN: number;
  maxMassKg: number;
  maxCostInr: number;
  annualVolume: number;
  joinedTo: string;
  wWeight: number;
  wCost: number;
  wRepair: number;
}

export const PART_PRESETS: Record<string, PartSpec> = {
  "battery tray": {
    partType: "battery tray",
    bM: 1.2,
    lM: 1.6,
    stiffnessNM: 10000,
    loadFN: 900,
    maxMassKg: 55,
    maxCostInr: 45000,
    annualVolume: 50000,
    joinedTo: "mild steel",
    wWeight: 0.45,
    wCost: 0.35,
    wRepair: 0.2,
  },
  "door beam": {
    partType: "door beam",
    bM: 0.18,
    lM: 1.1,
    stiffnessNM: 25000,
    loadFN: 1800,
    maxMassKg: 10,
    maxCostInr: 12000,
    annualVolume: 100000,
    joinedTo: "mild steel",
    wWeight: 0.35,
    wCost: 0.45,
    wRepair: 0.2,
  },
  bracket: {
    partType: "bracket",
    bM: 0.25,
    lM: 0.4,
    stiffnessNM: 18000,
    loadFN: 650,
    maxMassKg: 2.5,
    maxCostInr: 3500,
    annualVolume: 150000,
    joinedTo: "mild steel",
    wWeight: 0.25,
    wCost: 0.5,
    wRepair: 0.25,
  },
};
