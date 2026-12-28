"""Centralized configuration and constants for MatDuel.

All numerical constants, cost placeholders, reliability defaults, galvanic
model parameters, agent thresholds, and part presets live here so no magic
numbers are scattered across the calculation modules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

DISCLAIMER_TEXT: str = (
    "Pre-screening decision support. Not a safety certification."
)

# Data paths (relative to repository root)
MATERIALS_CSV_PATH: str = "data/materials.csv"
CRITIC_RULES_JSON_PATH: str = "data/critic_rules.json"
BENCHMARK_CASES_CSV_PATH: str = "data/benchmark_cases.csv"

# Simplified bending plate stiffness constant:
# For a simply supported rectangular plate approximated as a wide beam with a
# central load: delta = F * L^3 / (48 * E * I), I = b * t^3 / 12
# => S = F / delta = 4 * E * b * t^3 / L^3
STIFFNESS_GEOMETRY_FACTOR: float = 4.0

# Simply supported central load stress factor: sigma = 3 * F * L / (2 * b * t^2)
STRESS_GEOMETRY_FACTOR: float = 1.5

# Load uncertainty coefficient of variation (15% of applied stress)
LOAD_STRESS_COV: float = 0.15

# Default reliability floor / clamp bounds for numerical stability
MIN_THICKNESS_M: float = 1e-4
MIN_STD_PA: float = 1e-6

# Galvanic corrosion logistic penalty:
# p_gal = 1 / (1 + exp(-a * (|dE| - dE0)))
GALVANIC_STEEPNESS_A: float = 14.0
GALVANIC_MIDPOINT_DE0_V: float = 0.35

# Mitigation defaults for dynamic galvanic rule (dielectric coating + isolator)
GALVANIC_MITIGATION_NAME: str = "E-coat dielectric barrier + isolator washers"
GALVANIC_MITIGATION_COST_INR: float = 1450.0
GALVANIC_MITIGATION_P_FACTOR: float = 0.18

# Placeholder manufacturing, joining, and repair cost model parameters (INR)
# Volume amortization scales fixed tooling/process cost per part:
# C_process = process_base_inr + tooling_inr / max(annual_volume, 1)
DEFAULT_PROCESS_BASE_INR: float = 1200.0
DEFAULT_JOIN_COST_INR: float = 950.0
DEFAULT_REPAIR_BASE_INR: float = 4200.0
DEFAULT_TOOLING_INR: float = 18_000_000.0

MATERIAL_PROCESS_COSTS: Dict[str, Dict[str, float]] = {
    "mild steel": {"process_base_inr": 950.0, "join_cost_inr": 650.0, "tooling_inr": 14_000_000.0},
    "high-strength steel": {"process_base_inr": 1250.0, "join_cost_inr": 800.0, "tooling_inr": 18_000_000.0},
    "aluminium 5052": {"process_base_inr": 1450.0, "join_cost_inr": 1100.0, "tooling_inr": 20_000_000.0},
    "6061-T6": {"process_base_inr": 1600.0, "join_cost_inr": 1250.0, "tooling_inr": 22_000_000.0},
    "7075-T6": {"process_base_inr": 2100.0, "join_cost_inr": 1600.0, "tooling_inr": 26_000_000.0},
    "magnesium AZ31": {"process_base_inr": 2400.0, "join_cost_inr": 1850.0, "tooling_inr": 28_000_000.0},
    "titanium Ti-6Al-4V": {"process_base_inr": 4800.0, "join_cost_inr": 2600.0, "tooling_inr": 32_000_000.0},
    "CFRP": {"process_base_inr": 5200.0, "join_cost_inr": 2900.0, "tooling_inr": 40_000_000.0},
}

# Agent loop parameters
MAX_DEBATE_ROUNDS: int = 3
SURVIVAL_THRESHOLD: float = 0.80
MIN_FLAW_PROB_TO_ATTACK: float = 0.05

# Monte Carlo simulation defaults
DEFAULT_MC_RUNS: int = 10_000
DEFAULT_RANDOM_SEED: int = 42
DIRICHLET_CONCENTRATION_SCALE: float = 12.0
PROPERTY_DENSITY_COV: float = 0.02
PROPERTY_MODULUS_COV: float = 0.04
PROPERTY_PRICE_COV: float = 0.08
PROPERTY_REPAIR_COV: float = 0.08
PROPERTY_WELD_COV_FLOOR: float = 0.05

# Default EV battery tray spec
DEFAULT_PART_TYPE: str = "battery tray"
DEFAULT_JOINED_TO: str = "mild steel"


@dataclass(frozen=True)
class PartPreset:
    """Default engineering specifications for an automotive part type."""

    part_type: str
    b_m: float
    L_m: float
    stiffness_N_m: float
    load_F_N: float
    max_mass_kg: float
    max_cost_inr: float
    annual_volume: int
    joined_to: str
    w_weight: float
    w_cost: float
    w_repair: float


PART_PRESETS: Dict[str, PartPreset] = {
    "battery tray": PartPreset(
        part_type="battery tray",
        b_m=1.2,
        L_m=1.6,
        stiffness_N_m=10_000.0,
        load_F_N=900.0,
        max_mass_kg=55.0,
        max_cost_inr=45_000.0,
        annual_volume=50_000,
        joined_to="mild steel",
        w_weight=0.45,
        w_cost=0.35,
        w_repair=0.20,
    ),
    "door beam": PartPreset(
        part_type="door beam",
        b_m=0.18,
        L_m=1.1,
        stiffness_N_m=25_000.0,
        load_F_N=1_800.0,
        max_mass_kg=10.0,
        max_cost_inr=12_000.0,
        annual_volume=100_000,
        joined_to="mild steel",
        w_weight=0.35,
        w_cost=0.45,
        w_repair=0.20,
    ),
    "bracket": PartPreset(
        part_type="bracket",
        b_m=0.25,
        L_m=0.4,
        stiffness_N_m=18_000.0,
        load_F_N=650.0,
        max_mass_kg=2.5,
        max_cost_inr=3_500.0,
        annual_volume=150_000,
        joined_to="mild steel",
        w_weight=0.25,
        w_cost=0.50,
        w_repair=0.25,
    ),
}

# Material family helper keywords
ALUMINUM_KEYWORDS = ("aluminium", "aluminum", "6061", "7075", "5052")
STEEL_KEYWORDS = ("steel",)
MAGNESIUM_KEYWORDS = ("magnesium", "az31")

# Optional OpenAI-compatible LLM defaults (only rewrites text explanations)
DEFAULT_LLM_BASE_URL: str = "https://api.openai.com/v1"
DEFAULT_LLM_MODEL: str = "gpt-4o-mini"
