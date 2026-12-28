"""Part manufacturing, joining, repair, and mitigation cost model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

import config
from core.materials import Material


@dataclass(frozen=True)
class CostBreakdown:
    """Itemized per-part cost components in INR."""

    material_cost_inr: float
    process_cost_inr: float
    tooling_amortized_inr: float
    join_cost_inr: float
    expected_repair_cost_inr: float
    repair_cost_full_inr: float
    mitigation_cost_inr: float
    total_cost_inr: float

    @property
    def joining_repair_burden_inr(self) -> float:
        """Combined joining, expected repair, and mitigation cost for scoring."""
        return self.join_cost_inr + self.expected_repair_cost_inr + self.mitigation_cost_inr


def get_process_cost_params(material_name: str, cost_config: Optional[Dict[str, Dict[str, float]]] = None) -> Dict[str, float]:
    """Fetch placeholder process, tooling, and joining cost parameters for a material."""
    cfg = cost_config if cost_config is not None else config.PROCESS_COST_CONFIG
    return cfg.get(material_name, config.DEFAULT_PROCESS_COST)


def compute_total_cost(
    material: Material,
    mass_kg: float,
    annual_volume: int,
    extra_mitigation_cost_inr: float = 0.0,
    cost_config: Optional[Dict[str, Dict[str, float]]] = None,
    base_repair_cost_inr: Optional[float] = None,
) -> CostBreakdown:
    """Compute total per-part cost including scrap, processing, joining, and expected repair.

    Formula:
        C_total = m * c_mat * (1 + scrap) + C_process + C_join + p_dmg * C_repair + C_mitigation
    where:
        C_process = process_unit_inr + tooling_inr / max(annual_volume, 1)
        C_repair  = base_repair_cost_inr * repair_cost_factor

    Assumptions:
        - Straight-line single-year tooling amortization (placeholder model).
        - Process/joining/repair costs are placeholder INR values from config.py.
    """
    if mass_kg < 0:
        raise ValueError("mass_kg must be non-negative.")
    if extra_mitigation_cost_inr < 0:
        raise ValueError("extra_mitigation_cost_inr must be non-negative.")

    params = get_process_cost_params(material.name, cost_config)
    base_repair = config.BASE_REPAIR_COST_INR if base_repair_cost_inr is None else base_repair_cost_inr
    effective_volume = max(int(annual_volume), 1)

    material_cost = float(mass_kg * material.price_inr_per_kg * (1.0 + material.scrap_fraction))
    process_unit = float(params["process_unit_inr"])
    tooling_amortized = float(params["tooling_inr"] / effective_volume)
    process_total = process_unit + tooling_amortized
    join_cost = float(params["join_inr"])
    repair_full = float(base_repair * material.repair_cost_factor)
    expected_repair = float(material.p_damage * repair_full)
    mitigation_cost = float(extra_mitigation_cost_inr)

    total = material_cost + process_total + join_cost + expected_repair + mitigation_cost
    return CostBreakdown(
        material_cost_inr=material_cost,
        process_cost_inr=process_total,
        tooling_amortized_inr=tooling_amortized,
        join_cost_inr=join_cost,
        expected_repair_cost_inr=expected_repair,
        repair_cost_full_inr=repair_full,
        mitigation_cost_inr=mitigation_cost,
        total_cost_inr=float(total),
    )
