"""Deterministic critic penalty model and safe rule evaluator.

Computes:
1. Galvanic corrosion probability (logistic function of potential difference):
       p_gal = 1 / (1 + exp(-a * (|dE| - dE0)))
   Note: When comparing a material to itself (|dE| == 0), p_gal is forced to 0.0
   to represent zero galvanic driving force in identical-material joints.

2. Domain flaw rules loaded from ``data/critic_rules.json``, evaluated via a
   restricted AST evaluator (never raw ``eval``).

3. Survival factor:
       Surv = prod_k (1 - p_k)
"""

from __future__ import annotations

import ast
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

import config
from core.materials import Material, is_aluminum, is_light_alloy, is_magnesium, is_steel


@dataclass(frozen=True)
class CriticRule:
    """A single critic flaw rule loaded from JSON."""

    id: str
    title: str
    condition: str
    p_k: float
    explanation: str
    mitigation: str
    mitigation_cost_inr: float
    mitigation_p_factor: float
    mitigation_name: str
    source_note: str


@dataclass(frozen=True)
class TriggeredFlaw:
    """A flaw evaluated against a specific candidate material."""

    id: str
    title: str
    base_p_k: float
    effective_p_k: float
    evidence: str
    explanation: str
    mitigation: str
    mitigation_name: str
    mitigation_cost_inr: float
    mitigation_p_factor: float
    mitigated: bool
    source_note: str


def load_critic_rules(path: str | Path | None = None) -> List[CriticRule]:
    """Load critic flaw rules from JSON file."""
    json_path = Path(path) if path is not None else Path(config.CRITIC_RULES_JSON_PATH)
    if not json_path.exists():
        raise FileNotFoundError(f"Critic rules JSON not found: {json_path}")

    with json_path.open("r", encoding="utf-8") as fh:
        raw_rules = json.load(fh)

    rules: List[CriticRule] = []
    for item in raw_rules:
        rules.append(
            CriticRule(
                id=str(item["id"]),
                title=str(item.get("title", item["id"])),
                condition=str(item["condition"]),
                p_k=float(item["p_k"]),
                explanation=str(item["explanation"]),
                mitigation=str(item["mitigation"]),
                mitigation_cost_inr=float(item.get("mitigation_cost_inr", 1500.0)),
                mitigation_p_factor=float(item.get("mitigation_p_factor", 0.30)),
                mitigation_name=str(item.get("mitigation_name", "Design mitigation")),
                source_note=str(item.get("source_note", "PLACEHOLDER - replace with cited value")),
            )
        )
    return rules


def compute_galvanic_probability(
    potential_a_V: float,
    potential_b_V: float,
    steepness_a: float | None = None,
    midpoint_dE0: float | None = None,
) -> float:
    """Compute galvanic corrosion flaw probability via logistic curve.

    Formula:
        p_gal = 1 / (1 + exp(-a * (|dE| - dE0)))
    For identical materials (|dE| == 0), returns 0.0 exactly.
    """
    dE_abs = abs(potential_a_V - potential_b_V)
    if dE_abs == 0.0:
        return 0.0
    a = config.GALVANIC_STEEPNESS_A if steepness_a is None else steepness_a
    dE0 = config.GALVANIC_MIDPOINT_DE0_V if midpoint_dE0 is None else midpoint_dE0
    exponent = -a * (dE_abs - dE0)
    # Guard math.exp overflow
    if exponent > 700:
        return 0.0
    if exponent < -700:
        return 1.0
    return 1.0 / (1.0 + math.exp(exponent))


def _safe_eval_node(node: ast.AST, context: Dict[str, Any]) -> Any:
    """Evaluate a strictly restricted boolean/comparison AST node."""
    if isinstance(node, ast.Expression):
        return _safe_eval_node(node.body, context)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in context:
            raise ValueError(f"Unknown variable in critic rule expression: {node.id}")
        return context[node.id]
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(_safe_eval_node(v, context) for v in node.values)
        if isinstance(node.op, ast.Or):
            return any(_safe_eval_node(v, context) for v in node.values)
    if isinstance(node, ast.UnaryOp):
        if isinstance(node.op, ast.Not):
            return not _safe_eval_node(node.operand, context)
        if isinstance(node.op, ast.USub):
            return -_safe_eval_node(node.operand, context)
    if isinstance(node, ast.Compare):
        left = _safe_eval_node(node.left, context)
        for op, comparator in zip(node.ops, node.comparators):
            right = _safe_eval_node(comparator, context)
            if isinstance(op, ast.Lt):
                ok = left < right
            elif isinstance(op, ast.LtE):
                ok = left <= right
            elif isinstance(op, ast.Gt):
                ok = left > right
            elif isinstance(op, ast.GtE):
                ok = left >= right
            elif isinstance(op, ast.Eq):
                ok = left == right
            elif isinstance(op, ast.NotEq):
                ok = left != right
            else:
                raise ValueError(f"Disallowed comparison operator: {type(op).__name__}")
            if not ok:
                return False
            left = right
        return True
    raise ValueError(f"Disallowed AST node in critic rule expression: {type(node).__name__}")


def evaluate_condition(expression: str, context: Dict[str, Any]) -> bool:
    """Safely evaluate a rule condition string against material context."""
    parsed = ast.parse(expression, mode="eval")
    return bool(_safe_eval_node(parsed, context))


def build_rule_context(material: Material, joined_to: Material) -> Dict[str, Any]:
    """Build the allowed variable dictionary for evaluating critic rules."""
    dE_abs = abs(material.galvanic_potential_V - joined_to.galvanic_potential_V)
    return {
        "name": material.name,
        "joined_to": joined_to.name,
        "density_kg_m3": material.density_kg_m3,
        "E_GPa": material.E_GPa,
        "yield_MPa": material.yield_MPa,
        "yield_cov": material.yield_cov,
        "price_inr_per_kg": material.price_inr_per_kg,
        "scrap_fraction": material.scrap_fraction,
        "weld_knockdown": material.weld_knockdown,
        "weld_cov": material.weld_cov,
        "galvanic_potential_V": material.galvanic_potential_V,
        "repair_cost_factor": material.repair_cost_factor,
        "p_damage": material.p_damage,
        "dE_abs": dE_abs,
        "is_aluminum": is_aluminum(material.name),
        "is_steel": is_steel(material.name),
        "is_magnesium": is_magnesium(material.name),
        "is_light_alloy": is_light_alloy(material.name),
        "joined_is_steel": is_steel(joined_to.name),
        "joined_is_aluminum": is_aluminum(joined_to.name),
        "identical_material": material.name.lower() == joined_to.name.lower(),
    }


def evaluate_flaws(
    material: Material,
    joined_to: Material,
    rules: List[CriticRule],
    applied_mitigations: set[str] | None = None,
) -> tuple[List[TriggeredFlaw], float]:
    """Evaluate galvanic and JSON flaws for one material pair.

    Returns:
        (triggered_flaws, survival_factor)
    """
    mitigated_ids = applied_mitigations or set()
    flaws: List[TriggeredFlaw] = []

    # 1. Dynamic galvanic corrosion rule
    dE_abs = abs(material.galvanic_potential_V - joined_to.galvanic_potential_V)
    p_gal = compute_galvanic_probability(
        material.galvanic_potential_V,
        joined_to.galvanic_potential_V,
    )
    if p_gal >= config.MIN_FLAW_PROB_TO_ATTACK:
        gal_mitigated = "galvanic_corrosion" in mitigated_ids
        eff_p = p_gal * (config.GALVANIC_MITIGATION_P_FACTOR if gal_mitigated else 1.0)
        flaws.append(
            TriggeredFlaw(
                id="galvanic_corrosion",
                title="Galvanic Corrosion Couple",
                base_p_k=p_gal,
                effective_p_k=eff_p,
                evidence=(
                    f"|dE| = |({material.galvanic_potential_V:+.2f} V) - "
                    f"({joined_to.galvanic_potential_V:+.2f} V)| = {dE_abs:.2f} V"
                ),
                explanation=(
                    f"Potential difference of {dE_abs:.2f} V against {joined_to.name} "
                    f"drives accelerated galvanic corrosion in wet road-salt exposure."
                ),
                mitigation=(
                    f"Apply {config.GALVANIC_MITIGATION_NAME} to break electrical "
                    f"continuity across the fastener and flange interface."
                ),
                mitigation_name=config.GALVANIC_MITIGATION_NAME,
                mitigation_cost_inr=config.GALVANIC_MITIGATION_COST_INR,
                mitigation_p_factor=config.GALVANIC_MITIGATION_P_FACTOR,
                mitigated=gal_mitigated,
                source_note="PLACEHOLDER - replace with cited value",
            )
        )

    # 2. JSON domain flaw rules
    context = build_rule_context(material, joined_to)
    for rule in rules:
        if evaluate_condition(rule.condition, context):
            is_mit = rule.id in mitigated_ids
            eff_p = rule.p_k * (rule.mitigation_p_factor if is_mit else 1.0)
            evidence = f"Rule `{rule.id}` triggered ({rule.condition})"
            flaws.append(
                TriggeredFlaw(
                    id=rule.id,
                    title=rule.title,
                    base_p_k=rule.p_k,
                    effective_p_k=eff_p,
                    evidence=evidence,
                    explanation=rule.explanation,
                    mitigation=rule.mitigation,
                    mitigation_name=rule.mitigation_name,
                    mitigation_cost_inr=rule.mitigation_cost_inr,
                    mitigation_p_factor=rule.mitigation_p_factor,
                    mitigated=is_mit,
                    source_note=rule.source_note,
                )
            )

    surv = compute_survival(flaws)
    return flaws, surv


def compute_survival(flaws: List[TriggeredFlaw]) -> float:
    """Compute survival multiplier ``Surv = prod_k (1 - p_k)``."""
    surv = 1.0
    for flaw in flaws:
        clamped = min(max(flaw.effective_p_k, 0.0), 1.0)
        surv *= 1.0 - clamped
    return surv
