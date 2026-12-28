"""Central configuration for MatDuel.

All physical constants, default inputs, cost placeholders, logistic penalty
parameters, uncertainty assumptions, and agent thresholds live here so no
magic numbers are hard-coded inside core modules.

NOTE: Economic, galvanic, embodied-carbon, and mitigation values marked
PLACEHOLDER are illustrative hackathon defaults and must be replaced with
cited supplier/OEM engineering data before production use.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
MATERIALS_CSV = DATA_DIR / "materials.csv"
CRITIC_RULES_JSON = DATA_DIR / "critic_rules.json"
BENCHMARK_CSV = DATA_DIR / "benchmark_cases.csv"

DISCLAIMER_TEXT = "Pre-screening decision support. Not a safety certification."

# ---------------------------------------------------------------------------
# Reproducibility & Monte Carlo defaults
# ---------------------------------------------------------------------------
DEFAULT_SEED = 42
DEFAULT_MC_RUNS = 10_000
MIN_MC_RUNS = 500
MAX_MC_RUNS = 50_000

# Applied load stress uncertainty: sigma_S = LOAD_COV * sigma_applied
LOAD_COV = 0.15

# Dirichlet concentration controlling how tightly sampled weights cluster
# around the user's chosen weight vector (higher = tighter).
DIRICHLET_CONCENTRATION = 18.0
DIRICHLET_ALPHA_FLOOR = 0.25

# Additional material property COVs for Monte Carlo ranking robustness
# (yield_cov and weld_cov are read directly from data/materials.csv).
PROPERTY_MC_COVS: Dict[str, float] = {
    "density_kg_m3": 0.02,   # PLACEHOLDER
    "E_GPa": 0.03,           # PLACEHOLDER
    "price_inr_per_kg": 0.08 # PLACEHOLDER
}

# ---------------------------------------------------------------------------
# Galvanic corrosion logistic curve parameters:
#   p_gal = 1 / (1 + exp(-a * (|dE| - dE0)))
# ---------------------------------------------------------------------------
GALVANIC_LOGISTIC_A = 10.0     # PLACEHOLDER: steepness (1/V)
GALVANIC_LOGISTIC_DE0 = 0.50   # PLACEHOLDER: midpoint potential diff (V)
GALVANIC_FLAG_THRESHOLD = 0.05 # Min p_gal to highlight as an active flaw challenge

# ---------------------------------------------------------------------------
# Judge & agent loop settings
# ---------------------------------------------------------------------------
MAX_BATTLE_ROUNDS = 3
SURVIVAL_THRESHOLD = 0.80
# Minimum probability floor for clamping individual flaw penalties
MAX_FLAW_PROBABILITY = 0.99
MIN_FLAW_PROBABILITY = 0.0

# Default scoring weights (weight, cost, joining/repair); normalized to sum to 1
DEFAULT_WEIGHTS: Dict[str, float] = {
    "weight": 0.45,
    "cost": 0.35,
    "joining_repair": 0.20,
}

# ---------------------------------------------------------------------------
# Material family classification (maps material name substrings -> family)
# Used by critic rules and cost lookups.
# ---------------------------------------------------------------------------
MATERIAL_FAMILY_KEYWORDS: Dict[str, tuple[str, ...]] = {
    "steel": ("steel",),
    "aluminium": ("aluminium", "aluminum", "5052", "6061", "7075"),
    "magnesium": ("magnesium", "az31"),
    "titanium": ("titanium", "ti-6al-4v"),
    "carbon_composite": ("cfrp", "carbon"),
}

# ---------------------------------------------------------------------------
# Cost model placeholders (INR per part unless stated otherwise)
# C_total = m*c_mat*(1+scrap) + C_process + C_join + p_dmg*C_repair
# C_process = process_unit_inr + tooling_inr / max(annual_volume, 1)
# C_repair = BASE_REPAIR_COST_INR * repair_cost_factor
# ---------------------------------------------------------------------------
BASE_REPAIR_COST_INR = 4_000.0  # PLACEHOLDER

PROCESS_COST_CONFIG: Dict[str, Dict[str, float]] = {
    # PLACEHOLDER values for automotive panel manufacturing in INR
    "Mild Steel": {"process_unit_inr": 1_100.0, "tooling_inr": 30_000_000.0, "join_inr": 900.0},
    "High-Strength Steel": {"process_unit_inr": 1_400.0, "tooling_inr": 36_000_000.0, "join_inr": 1_100.0},
    "Aluminium 5052": {"process_unit_inr": 1_900.0, "tooling_inr": 42_000_000.0, "join_inr": 1_500.0},
    "Aluminium 6061-T6": {"process_unit_inr": 2_200.0, "tooling_inr": 45_000_000.0, "join_inr": 1_800.0},
    "Aluminium 7075-T6": {"process_unit_inr": 2_900.0, "tooling_inr": 50_000_000.0, "join_inr": 2_400.0},
    "Magnesium AZ31": {"process_unit_inr": 3_600.0, "tooling_inr": 55_000_000.0, "join_inr": 2_500.0},
    "Titanium Ti-6Al-4V": {"process_unit_inr": 9_500.0, "tooling_inr": 65_000_000.0, "join_inr": 5_500.0},
    "CFRP": {"process_unit_inr": 7_200.0, "tooling_inr": 40_000_000.0, "join_inr": 3_200.0},
}

DEFAULT_PROCESS_COST: Dict[str, float] = {
    "process_unit_inr": 2_500.0,
    "tooling_inr": 40_000_000.0,
    "join_inr": 2_000.0,
}

# Placeholder embodied carbon (kg CO2e / kg material) for environmental critic rule
EMBODIED_CO2_KG_PER_KG: Dict[str, float] = {
    "Mild Steel": 2.1,           # PLACEHOLDER
    "High-Strength Steel": 2.4,  # PLACEHOLDER
    "Aluminium 5052": 10.5,      # PLACEHOLDER
    "Aluminium 6061-T6": 11.2,   # PLACEHOLDER
    "Aluminium 7075-T6": 12.6,   # PLACEHOLDER
    "Magnesium AZ31": 24.0,      # PLACEHOLDER
    "Titanium Ti-6Al-4V": 36.0,  # PLACEHOLDER
    "CFRP": 28.0,                # PLACEHOLDER
}
DEFAULT_EMBODIED_CO2 = 8.0

# ---------------------------------------------------------------------------
# Part specification presets (default demo: EV Battery Tray joined to Mild Steel)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PartPreset:
    name: str
    description: str
    width_m: float
    length_m: float
    stiffness_n_per_m: float
    load_n: float
    max_mass_kg: float
    max_cost_inr: float
    annual_volume: int
    joined_to: str


PART_PRESETS: Dict[str, PartPreset] = {
    "Battery Tray": PartPreset(
        name="Battery Tray",
        description="EV battery enclosure lower tray panel joined to steel chassis frame.",
        width_m=1.20,
        length_m=1.60,
        stiffness_n_per_m=20_000.0,
        load_n=2_500.0,
        max_mass_kg=55.0,
        max_cost_inr=25_000.0,
        annual_volume=100_000,
        joined_to="Mild Steel",
    ),
    "Door Beam": PartPreset(
        name="Door Beam",
        description="Side-impact intrusion beam strip joined to door inner frame.",
        width_m=0.14,
        length_m=1.10,
        stiffness_n_per_m=80_000.0,
        load_n=6_000.0,
        max_mass_kg=6.0,
        max_cost_inr=6_000.0,
        annual_volume=250_000,
        joined_to="Mild Steel",
    ),
    "Bracket": PartPreset(
        name="Bracket",
        description="Powertrain/inverter mounting bracket plate bolted to steel subframe.",
        width_m=0.22,
        length_m=0.32,
        stiffness_n_per_m=150_000.0,
        load_n=3_500.0,
        max_mass_kg=2.5,
        max_cost_inr=4_500.0,
        annual_volume=200_000,
        joined_to="Mild Steel",
    ),
}

# ---------------------------------------------------------------------------
# Galvanic flaw default mitigation (used when Critic challenges galvanic risk)
# ---------------------------------------------------------------------------
GALVANIC_MITIGATION = {
    "id": "galvanic_corrosion",
    "mitigation_name": "Dielectric e-coat + structural sealant + isolation washers",
    "cost_inr": 650.0,         # PLACEHOLDER
    "p_reduction_factor": 0.78, # Reduces p_gal by 78%
    "join_method": "Adhesive-bonded + isolated fasteners",
}

# ---------------------------------------------------------------------------
# Optional LLM mode defaults (Gemini API round-robin pool + OpenAI-compatible)
# ---------------------------------------------------------------------------
ENV_FILE_PATH = PROJECT_ROOT / ".env"
GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_KEY_ENV_VARS: tuple[str, ...] = (
    "GEMINI_API_KEY_1",
    "GEMINI_API_KEY_2",
    "GEMINI_API_KEY_3",
    "GEMINI_API_KEY_4",
)
GEMINI_KEYS_LIST_ENV_VAR = "GEMINI_API_KEYS"
GEMINI_SINGLE_KEY_ENV_VAR = "GEMINI_API_KEY"
GEMINI_MODEL_ENV_VAR = "GEMINI_MODEL"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
AVAILABLE_GEMINI_MODELS: tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-flash-latest",
    "gemini-3-flash-preview",
    "gemini-3.1-flash-lite",
)
# Cooldown durations (seconds) when a key hits rate limits or temporary errors
GEMINI_RATE_LIMIT_COOLDOWN_S = 60.0
GEMINI_TRANSIENT_COOLDOWN_S = 15.0

DEFAULT_LLM_ENV_VAR = "OPENAI_API_KEY"
DEFAULT_LLM_BASE_URL_ENV_VAR = "OPENAI_BASE_URL"
DEFAULT_LLM_MODEL = DEFAULT_GEMINI_MODEL
DEFAULT_LLM_TIMEOUT_S = 20.0

# ---------------------------------------------------------------------------
# Numerical safety tolerances
# ---------------------------------------------------------------------------
EPSILON = 1e-12
DEFAULT_JOIN_METHOD = "Fusion weld / standard bolted joint"
