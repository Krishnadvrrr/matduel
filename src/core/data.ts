import type { PartSpec } from "./config";

export interface Material {
  name: string;
  density_kg_m3: number;
  E_GPa: number;
  yield_MPa: number;
  yield_cov: number;
  price_inr_per_kg: number;
  scrap_fraction: number;
  weld_knockdown: number;
  weld_cov: number;
  galvanic_potential_V: number;
  repair_cost_factor: number;
  p_damage: number;
  source_note: string;
}

export interface CriticRule {
  id: string;
  title: string;
  condition: string;
  p_k: number;
  explanation: string;
  mitigation: string;
  mitigation_cost_inr: number;
  mitigation_p_factor: number;
  mitigation_name: string;
  source_note: string;
}

export interface BenchmarkCase {
  caseId: string;
  description: string;
  spec: PartSpec;
  expectedMaterial: string;
  notes: string;
}

// Mirror of /data/materials.csv (all rows carry textbook PLACEHOLDER source_note)
export const MATERIALS: Material[] = [
  {
    name: "mild steel",
    density_kg_m3: 7850,
    E_GPa: 205,
    yield_MPa: 250,
    yield_cov: 0.08,
    price_inr_per_kg: 72,
    scrap_fraction: 0.12,
    weld_knockdown: 0.9,
    weld_cov: 0.1,
    galvanic_potential_V: -0.6,
    repair_cost_factor: 1.0,
    p_damage: 0.08,
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    name: "high-strength steel",
    density_kg_m3: 7850,
    E_GPa: 210,
    yield_MPa: 550,
    yield_cov: 0.09,
    price_inr_per_kg: 98,
    scrap_fraction: 0.15,
    weld_knockdown: 0.82,
    weld_cov: 0.12,
    galvanic_potential_V: -0.58,
    repair_cost_factor: 1.25,
    p_damage: 0.07,
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    name: "aluminium 5052",
    density_kg_m3: 2680,
    E_GPa: 70,
    yield_MPa: 193,
    yield_cov: 0.07,
    price_inr_per_kg: 260,
    scrap_fraction: 0.14,
    weld_knockdown: 0.82,
    weld_cov: 0.11,
    galvanic_potential_V: -0.92,
    repair_cost_factor: 1.5,
    p_damage: 0.11,
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    name: "6061-T6",
    density_kg_m3: 2700,
    E_GPa: 69,
    yield_MPa: 276,
    yield_cov: 0.08,
    price_inr_per_kg: 295,
    scrap_fraction: 0.15,
    weld_knockdown: 0.65,
    weld_cov: 0.14,
    galvanic_potential_V: -0.9,
    repair_cost_factor: 1.65,
    p_damage: 0.12,
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    name: "7075-T6",
    density_kg_m3: 2810,
    E_GPa: 71.7,
    yield_MPa: 503,
    yield_cov: 0.09,
    price_inr_per_kg: 540,
    scrap_fraction: 0.18,
    weld_knockdown: 0.52,
    weld_cov: 0.18,
    galvanic_potential_V: -0.88,
    repair_cost_factor: 2.4,
    p_damage: 0.15,
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    name: "magnesium AZ31",
    density_kg_m3: 1770,
    E_GPa: 45,
    yield_MPa: 200,
    yield_cov: 0.1,
    price_inr_per_kg: 420,
    scrap_fraction: 0.22,
    weld_knockdown: 0.7,
    weld_cov: 0.15,
    galvanic_potential_V: -1.55,
    repair_cost_factor: 2.3,
    p_damage: 0.18,
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    name: "titanium Ti-6Al-4V",
    density_kg_m3: 4430,
    E_GPa: 114,
    yield_MPa: 880,
    yield_cov: 0.07,
    price_inr_per_kg: 3200,
    scrap_fraction: 0.25,
    weld_knockdown: 0.88,
    weld_cov: 0.1,
    galvanic_potential_V: -0.15,
    repair_cost_factor: 3.2,
    p_damage: 0.09,
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    name: "CFRP",
    density_kg_m3: 1600,
    E_GPa: 135,
    yield_MPa: 600,
    yield_cov: 0.12,
    price_inr_per_kg: 2400,
    scrap_fraction: 0.28,
    weld_knockdown: 0.75,
    weld_cov: 0.16,
    galvanic_potential_V: 0.25,
    repair_cost_factor: 3.8,
    p_damage: 0.22,
    source_note: "PLACEHOLDER - replace with cited value",
  },
];

// Mirror of /data/critic_rules.json
export const CRITIC_RULES: CriticRule[] = [
  {
    id: "brittle_intermetallic_joint",
    title: "Brittle Intermetallic Joint",
    condition: "is_aluminum and joined_is_steel",
    p_k: 0.24,
    explanation:
      "Direct fusion welding of aluminium to steel produces hard, brittle Fe-Al intermetallic layers (FeAl3, Fe2Al5) that drastically reduce peel and fatigue life.",
    mitigation:
      "Switch from fusion welding to adhesive bonding combined with self-piercing rivets (SPR) or friction stir / bimetallic transition strips.",
    mitigation_cost_inr: 2600,
    mitigation_p_factor: 0.2,
    mitigation_name: "SPR + structural adhesive hybrid joint",
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    id: "high_repair_cost",
    title: "High Field Repair Cost",
    condition: "repair_cost_factor >= 2.2",
    p_k: 0.18,
    explanation:
      "Post-crash or field servicing requires specialized tooling, bonding fixtures, or full module replacement (repair_cost_factor >= 2.2).",
    mitigation:
      "Introduce bolted replaceable perimeter flanges and modular crash-zone sub-assemblies to lower depot repair cost.",
    mitigation_cost_inr: 1900,
    mitigation_p_factor: 0.35,
    mitigation_name: "Modular bolted service flange design",
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    id: "supply_price_volatility",
    title: "Supply & Price Volatility",
    condition: "price_inr_per_kg >= 500",
    p_k: 0.15,
    explanation:
      "Raw material unit price exceeds INR 500/kg, exposing high-volume automotive production to feedstock volatility and constrained regional supply.",
    mitigation:
      "Lock in dual-source rolling contracts and incorporate closed-loop scrap return to hedge material price swings.",
    mitigation_cost_inr: 1100,
    mitigation_p_factor: 0.45,
    mitigation_name: "Dual-source contract & closed-loop scrap rebate",
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    id: "high_carbon_footprint",
    title: "High Embodied Carbon Footprint",
    condition: "density_kg_m3 < 5000 and price_inr_per_kg >= 250",
    p_k: 0.12,
    explanation:
      "Primary refining energy for lightweight high-cost alloys or composites creates elevated cradle-to-gate CO2e unless secondary content is specified.",
    mitigation:
      "Specify high-recycled-content secondary ingot or renewable-power feedstock certification with supplier EPDs.",
    mitigation_cost_inr: 950,
    mitigation_p_factor: 0.35,
    mitigation_name: "Secondary recycled feedstock specification",
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    id: "low_weldability",
    title: "Low Weldability & HAZ Softening",
    condition: "weld_knockdown <= 0.72",
    p_k: 0.19,
    explanation:
      "Severe heat-affected zone (HAZ) softening or weld cracking risk lowers effective joint yield strength to <= 72% of parent material.",
    mitigation:
      "Use cold-joining (adhesive + mechanical fasteners) or friction stir welding (FSW) to minimize heat input and recover joint strength.",
    mitigation_cost_inr: 1750,
    mitigation_p_factor: 0.25,
    mitigation_name: "Cold-joining / low-heat FSW process",
    source_note: "PLACEHOLDER - replace with cited value",
  },
  {
    id: "thermal_distortion",
    title: "Thermal Expansion Mismatch",
    condition: "is_light_alloy and joined_is_steel",
    p_k: 0.14,
    explanation:
      "Large CTE mismatch between light alloy (~23e-6 /K for Al, ~26e-6 /K for Mg) and steel frame (~12e-6 /K) causes e-coat oven distortion and cyclic shear stress.",
    mitigation:
      "Apply flexible structural adhesive bondlines with slotted compliance holes to absorb differential thermal expansion during paint bake.",
    mitigation_cost_inr: 1200,
    mitigation_p_factor: 0.25,
    mitigation_name: "Compliant flexible adhesive + slotted mounts",
    source_note: "PLACEHOLDER - replace with cited value",
  },
];

// Mirror of /data/benchmark_cases.csv
export const BENCHMARK_CASES: BenchmarkCase[] = [
  {
    caseId: "BC-01",
    description: "EV battery tray standard joined to steel frame",
    spec: {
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
    expectedMaterial: "aluminium 5052",
    notes: "PLACEHOLDER - expected answer documented for benchmark demo",
  },
  {
    caseId: "BC-02",
    description: "Budget EV battery tray tight cost cap",
    spec: {
      partType: "battery tray",
      bM: 1.2,
      lM: 1.6,
      stiffnessNM: 10000,
      loadFN: 900,
      maxMassKg: 60,
      maxCostInr: 12000,
      annualVolume: 120000,
      joinedTo: "mild steel",
      wWeight: 0.2,
      wCost: 0.65,
      wRepair: 0.15,
    },
    expectedMaterial: "mild steel",
    notes: "PLACEHOLDER - tight cost cap eliminates light alloys",
  },
  {
    caseId: "BC-03",
    description: "High-load battery tray joined to steel frame",
    spec: {
      partType: "battery tray",
      bM: 1.2,
      lM: 1.6,
      stiffnessNM: 12000,
      loadFN: 1450,
      maxMassKg: 60,
      maxCostInr: 40000,
      annualVolume: 40000,
      joinedTo: "mild steel",
      wWeight: 0.35,
      wCost: 0.4,
      wRepair: 0.25,
    },
    expectedMaterial: "high-strength steel",
    notes: "PLACEHOLDER - high load stress favors HSS yield",
  },
  {
    caseId: "BC-04",
    description: "Ultra-light aluminum chassis battery tray",
    spec: {
      partType: "battery tray",
      bM: 1.2,
      lM: 1.6,
      stiffnessNM: 10000,
      loadFN: 900,
      maxMassKg: 32,
      maxCostInr: 45000,
      annualVolume: 25000,
      joinedTo: "6061-T6",
      wWeight: 0.55,
      wCost: 0.25,
      wRepair: 0.2,
    },
    expectedMaterial: "6061-T6",
    notes: "PLACEHOLDER - matching Al frame removes galvanic & IMC penalty",
  },
  {
    caseId: "BC-05",
    description: "Side door intrusion beam steel frame",
    spec: {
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
    expectedMaterial: "high-strength steel",
    notes: "PLACEHOLDER - narrow high-load beam favors HSS",
  },
  {
    caseId: "BC-06",
    description: "Lightweight motorsport door beam",
    spec: {
      partType: "door beam",
      bM: 0.18,
      lM: 1.1,
      stiffnessNM: 25000,
      loadFN: 1800,
      maxMassKg: 4.5,
      maxCostInr: 35000,
      annualVolume: 2000,
      joinedTo: "mild steel",
      wWeight: 0.75,
      wCost: 0.1,
      wRepair: 0.15,
    },
    expectedMaterial: "CFRP",
    notes: "PLACEHOLDER - ultra-low mass target with high budget",
  },
  {
    caseId: "BC-07",
    description: "Serviceable fleet bracket low cost priority",
    spec: {
      partType: "bracket",
      bM: 0.25,
      lM: 0.4,
      stiffnessNM: 18000,
      loadFN: 650,
      maxMassKg: 2.5,
      maxCostInr: 3500,
      annualVolume: 150000,
      joinedTo: "mild steel",
      wWeight: 0.15,
      wCost: 0.5,
      wRepair: 0.35,
    },
    expectedMaterial: "mild steel",
    notes: "PLACEHOLDER - high volume repair-first favors mild steel",
  },
  {
    caseId: "BC-08",
    description: "Corrosion-matched marine EV battery tray Al frame",
    spec: {
      partType: "battery tray",
      bM: 1.2,
      lM: 1.6,
      stiffnessNM: 10000,
      loadFN: 900,
      maxMassKg: 30,
      maxCostInr: 45000,
      annualVolume: 30000,
      joinedTo: "aluminium 5052",
      wWeight: 0.45,
      wCost: 0.3,
      wRepair: 0.25,
    },
    expectedMaterial: "aluminium 5052",
    notes: "PLACEHOLDER - Al 5052 joined to itself eliminates galvanic risk",
  },
  {
    caseId: "BC-09",
    description: "High stiffness-to-weight magnesium-compatible housing",
    spec: {
      partType: "battery tray",
      bM: 1.0,
      lM: 1.2,
      stiffnessNM: 12000,
      loadFN: 700,
      maxMassKg: 18,
      maxCostInr: 40000,
      annualVolume: 10000,
      joinedTo: "magnesium AZ31",
      wWeight: 0.7,
      wCost: 0.15,
      wRepair: 0.15,
    },
    expectedMaterial: "magnesium AZ31",
    notes: "PLACEHOLDER - matched Mg frame removes galvanic penalty",
  },
  {
    caseId: "BC-10",
    description: "Balanced mid-volume EV bracket aluminum frame",
    spec: {
      partType: "bracket",
      bM: 0.3,
      lM: 0.5,
      stiffnessNM: 15000,
      loadFN: 750,
      maxMassKg: 3.0,
      maxCostInr: 6000,
      annualVolume: 40000,
      joinedTo: "6061-T6",
      wWeight: 0.5,
      wCost: 0.25,
      wRepair: 0.25,
    },
    expectedMaterial: "6061-T6",
    notes: "PLACEHOLDER - balanced Al bracket joined to 6061-T6",
  },
];
