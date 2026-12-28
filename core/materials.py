"""Material data model, CSV loader, and family classification helpers."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

import config

REQUIRED_COLUMNS: tuple[str, ...] = (
    "name",
    "density_kg_m3",
    "E_GPa",
    "yield_MPa",
    "yield_cov",
    "price_inr_per_kg",
    "scrap_fraction",
    "weld_knockdown",
    "weld_cov",
    "galvanic_potential_V",
    "repair_cost_factor",
    "p_damage",
    "source_note",
)


@dataclass(frozen=True)
class Material:
    """Immutable material candidate record loaded from data/materials.csv.

    Attributes:
        name: Human-readable material grade name.
        density_kg_m3: Bulk density in kg/m^3.
        E_GPa: Young's modulus in GPa.
        yield_MPa: Nominal yield/design strength in MPa.
        yield_cov: Coefficient of variation of yield strength (dimensionless).
        price_inr_per_kg: Raw feedstock price in INR/kg.
        scrap_fraction: Manufacturing scrap allowance (e.g., 0.12 = 12%).
        weld_knockdown: Strength retention factor in welded/joined zone (0..1].
        weld_cov: Coefficient of variation of weld knockdown factor.
        galvanic_potential_V: Standard/seawater galvanic potential in volts.
        repair_cost_factor: Multiplier applied to base repair cost.
        p_damage: In-service damage probability per part lifecycle.
        source_note: Citation or placeholder marker.
    """

    name: str
    density_kg_m3: float
    E_GPa: float
    yield_MPa: float
    yield_cov: float
    price_inr_per_kg: float
    scrap_fraction: float
    weld_knockdown: float
    weld_cov: float
    galvanic_potential_V: float
    repair_cost_factor: float
    p_damage: float
    source_note: str

    def with_overrides(self, **kwargs: object) -> "Material":
        """Return a copy of this material with selected fields replaced."""
        return replace(self, **kwargs)


@dataclass(frozen=True)
class PartSpec:
    """Automotive part geometry, load, constraint, and volume specification."""

    part_type: str
    width_m: float
    length_m: float
    stiffness_n_per_m: float
    load_n: float
    max_mass_kg: float
    max_cost_inr: float
    annual_volume: int
    joined_to: str = "Mild Steel"


def classify_material_family(name: str) -> str:
    """Classify a material name into a canonical family for rule evaluation."""
    lowered = name.strip().lower()
    for family, keywords in config.MATERIAL_FAMILY_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return family
    return "other"


def load_materials(csv_path: Optional[Path] = None) -> List[Material]:
    """Load and validate candidate materials from CSV.

    Raises:
        FileNotFoundError: If the CSV path does not exist.
        ValueError: If required columns are missing or numeric ranges are invalid.
    """
    path = Path(csv_path) if csv_path is not None else config.MATERIALS_CSV
    if not path.exists():
        raise FileNotFoundError(f"Materials CSV not found: {path}")

    df = pd.read_csv(path)
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Materials CSV is missing required columns: {missing}")

    materials: List[Material] = []
    for row in df.to_dict(orient="records"):
        mat = Material(
            name=str(row["name"]).strip(),
            density_kg_m3=float(row["density_kg_m3"]),
            E_GPa=float(row["E_GPa"]),
            yield_MPa=float(row["yield_MPa"]),
            yield_cov=float(row["yield_cov"]),
            price_inr_per_kg=float(row["price_inr_per_kg"]),
            scrap_fraction=float(row["scrap_fraction"]),
            weld_knockdown=float(row["weld_knockdown"]),
            weld_cov=float(row["weld_cov"]),
            galvanic_potential_V=float(row["galvanic_potential_V"]),
            repair_cost_factor=float(row["repair_cost_factor"]),
            p_damage=float(row["p_damage"]),
            source_note=str(row["source_note"]).strip(),
        )
        _validate_material(mat)
        materials.append(mat)
    return materials


def _validate_material(mat: Material) -> None:
    """Validate physical bounds on a Material record."""
    if not mat.name:
        raise ValueError("Material name cannot be empty.")
    if mat.density_kg_m3 <= 0 or mat.E_GPa <= 0 or mat.yield_MPa <= 0:
        raise ValueError(f"Material '{mat.name}' must have positive density, E, and yield.")
    if mat.yield_cov < 0 or mat.weld_cov < 0:
        raise ValueError(f"Material '{mat.name}' COVs must be non-negative.")
    if not (0.0 < mat.weld_knockdown <= 1.0):
        raise ValueError(f"Material '{mat.name}' weld_knockdown must be in (0, 1].")
    if mat.scrap_fraction < 0 or mat.price_inr_per_kg < 0:
        raise ValueError(f"Material '{mat.name}' price and scrap_fraction must be non-negative.")
    if not (0.0 <= mat.p_damage <= 1.0):
        raise ValueError(f"Material '{mat.name}' p_damage must be in [0, 1].")
    if mat.repair_cost_factor < 0:
        raise ValueError(f"Material '{mat.name}' repair_cost_factor must be non-negative.")


def get_material_by_name(materials: List[Material], name: str) -> Material:
    """Look up a material by exact name (case-insensitive fallback)."""
    for mat in materials:
        if mat.name == name:
            return mat
    lowered = name.strip().lower()
    for mat in materials:
        if mat.name.lower() == lowered:
            return mat
    raise KeyError(f"Material '{name}' not found. Available: {[m.name for m in materials]}")


def materials_to_dict(materials: List[Material]) -> Dict[str, Material]:
    """Return a dict keyed by material name."""
    return {mat.name: mat for mat in materials}
