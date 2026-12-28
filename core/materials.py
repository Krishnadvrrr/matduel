"""Material data model and CSV loader for MatDuel.

Loads candidate automotive materials from ``data/materials.csv`` into typed
immutable dataclasses and provides safe lookup helpers.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import List

import config


@dataclass(frozen=True)
class Material:
    """Mechanical, economic, joining, and corrosion properties for a material."""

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

    @property
    def E_Pa(self) -> float:
        """Young's modulus in Pascals."""
        return self.E_GPa * 1e9

    @property
    def yield_Pa(self) -> float:
        """Nominal yield strength in Pascals."""
        return self.yield_MPa * 1e6


def is_aluminum(name: str) -> bool:
    """Return True if the material name corresponds to an aluminium alloy."""
    low = name.lower()
    return any(tok in low for tok in config.ALUMINUM_KEYWORDS)


def is_steel(name: str) -> bool:
    """Return True if the material name corresponds to a steel grade."""
    low = name.lower()
    return any(tok in low for tok in config.STEEL_KEYWORDS)


def is_magnesium(name: str) -> bool:
    """Return True if the material name corresponds to a magnesium alloy."""
    low = name.lower()
    return any(tok in low for tok in config.MAGNESIUM_KEYWORDS)


def is_light_alloy(name: str) -> bool:
    """Return True for aluminium or magnesium alloys."""
    return is_aluminum(name) or is_magnesium(name)


def load_materials(path: str | Path | None = None) -> List[Material]:
    """Load candidate materials from CSV.

    Raises:
        FileNotFoundError: if the CSV file does not exist.
        ValueError: if required columns are missing or numeric values are invalid.
    """
    csv_path = Path(path) if path is not None else Path(config.MATERIALS_CSV_PATH)
    if not csv_path.exists():
        raise FileNotFoundError(f"Materials CSV not found: {csv_path}")

    required = {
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
    }

    materials: List[Material] = []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            missing = required - set(reader.fieldnames or [])
            raise ValueError(f"Missing required columns in {csv_path}: {sorted(missing)}")

        for row in reader:
            materials.append(
                Material(
                    name=row["name"].strip(),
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
                    source_note=row["source_note"].strip(),
                )
            )

    return materials


def get_material_by_name(materials: List[Material], name: str) -> Material:
    """Case-insensitive lookup of a material by name."""
    target = name.strip().lower()
    for mat in materials:
        if mat.name.lower() == target:
            return mat
    raise KeyError(f"Material not found: {name!r}")
