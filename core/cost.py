"""Total lifecycle manufacturing and repair cost model for MatDuel.

Formula:
    C_total = m * c_mat * (1 + scrap) + C_process + C_join + p_dmg * C_repair

where:
    - ``m`` is panel mass (kg)
    - ``c_mat`` is raw material price (INR/kg)
    - ``scrap`` is manufacturing scrap fraction
    - ``C_process = process_base_inr + tooling_inr / max(annual_volume, 1)``
    - ``C_join = join_cost_inr + extra_mitigation_cost_inr``
    - ``C_repair = DEFAULT_REPAIR_BASE_INR * repair_cost_factor``
    - ``p_dmg`` is annual/lifecycle probability of service damage requiring repair

All placeholder cost parameters live in ``config.py``.
"""

from __future__ import annotations

from dataclasses import dataclass

import config


@dataclass(frozen=True)
class CostBreakdown:
    """Itemized per-part cost breakdown in INR."""

    material_cost_inr: float
    process_cost_inr: float
    join_cost_inr: float
    expected_repair_cost_inr: float
    mitigation_cost_inr: float
    total_cost_inr: float


def compute_cost_breakdown(
    material_name: str,
    mass_kg: float,
    price_inr_per_kg: float,
    scrap_fraction: float,
    repair_cost_factor: float,
    p_damage: float,
    annual_volume: int,
    extra_mitigation_cost_inr: float = 0.0,
) -> CostBreakdown:
    """Calculate total per-part cost and itemized components in INR."""
    if mass_kg < 0 or price_inr_per_kg < 0:
        raise ValueError("Mass and material price cannot be negative.")
    if scrap_fraction < 0:
        raise ValueError("Scrap fraction cannot be negative.")
    if not (0.0 <= p_damage <= 1.0):
        raise ValueError("Damage probability p_damage must be in [0, 1].")
    if annual_volume <= 0:
        raise ValueError("Annual volume must be a positive integer.")

    overrides = config.MATERIAL_PROCESS_COSTS.get(material_name, {})
    process_base = overrides.get("process_base_inr", config.DEFAULT_PROCESS_BASE_INR)
    join_base = overrides.get("join_cost_inr", config.DEFAULT_JOIN_COST_INR)
    tooling_total = overrides.get("tooling_inr", config.DEFAULT_TOOLING_INR)

    material_cost = mass_kg * price_inr_per_kg * (1.0 + scrap_fraction)
    process_cost = process_base + (tooling_total / float(annual_volume))
    join_cost = join_base
    c_repair = config.DEFAULT_REPAIR_BASE_INR * repair_cost_factor
    expected_repair_cost = p_damage * c_repair
    total_cost = (
        material_cost
        + process_cost
        + join_cost
        + expected_repair_cost
        + extra_mitigation_cost_inr
    )

    return CostBreakdown(
        material_cost_inr=material_cost,
        process_cost_inr=process_cost,
        join_cost_inr=join_cost,
        expected_repair_cost_inr=expected_repair_cost,
        mitigation_cost_inr=extra_mitigation_cost_inr,
        total_cost_inr=total_cost,
    )
