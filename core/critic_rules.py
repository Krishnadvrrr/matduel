"""Critic flaw rule engine, safe AST expression evaluator, and galvanic penalty."""

from __future__ import annotations

import ast
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

import config
from core.materials import Material, classify_material_family


@dataclass(frozen=True)
class CriticRule:
    """Flaw rule loaded from data/critic_rules.json."""

    id: str
    name: str
    condition: str
    p_k: float
    explanation: str
    mitigation: str
    mitigation_cost_inr: float
    mitigation_p_reduction: float
    mitigation_join_method: str


@dataclass(frozen=True)
class TriggeredFlaw:
    """Evaluated flaw instance applied to a specific material candidate."""

    rule_id: str
    name: str
    base_p_k: float
    effective_p_k: float
    explanation: str
    mitigation: str
    mitigation_cost_inr: float
    mitigation_p_reduction: float
    mitigation_join_method: str
    mitigated: bool = False
    is_galvanic: bool = False


@dataclass(frozen=True)
class CriticEvaluation:
    """Summary of all flaws and survival factor for a material candidate."""

    galvanic_diff_V: float
    p_galvanic: float
    flaws: List[TriggeredFlaw]
    survival: float

    @property
    def worst_flaw(self) -> Optional[TriggeredFlaw]:
        """Return the highest-probability unmitigated flaw, if any."""
        unmitigated = [f for f in self.flaws if not f.mitigated]
        if not unmitigated:
            return None
        return max(unmitigated, key=lambda f: f.effective_p_k)

    @property
    def main_risk(self) -> str:
        """Short label of the largest active flaw probability."""
        if not self.flaws:
            return "None"
        top = max(self.flaws, key=lambda f: f.effective_p_k)
        tag = " (mitigated)" if top.mitigated else ""
        return f"{top.name} (p={top.effective_p_k:.2f}){tag}"


def load_critic_rules(json_path: Optional[Path] = None) -> List[CriticRule]:
    """Load flaw definitions from data/critic_rules.json."""
    path = Path(json_path) if json_path is not None else config.CRITIC_RULES_JSON
    if not path.exists():
        raise FileNotFoundError(f"Critic rules JSON not found: {path}")

    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    raw_rules = payload.get("rules", [])
    rules: List[CriticRule] = []
    for item in raw_rules:
        p_k = float(item["p_k"])
        if not (0.0 <= p_k <= 1.0):
            raise ValueError(f"Rule '{item['id']}' has invalid p_k={p_k}")
        rules.append(
            CriticRule(
                id=str(item["id"]),
                name=str(item.get("name", item["id"])),
                condition=str(item["condition"]),
                p_k=p_k,
                explanation=str(item["explanation"]),
                mitigation=str(item["mitigation"]),
                mitigation_cost_inr=float(item.get("mitigation_cost_inr", 600.0)),
                mitigation_p_reduction=float(item.get("mitigation_p_reduction", 0.60)),
                mitigation_join_method=str(
                    item.get("mitigation_join_method", "Modified joining process")
                ),
            )
        )
    return rules


def galvanic_flaw_probability(
    potential_a_V: float,
    potential_b_V: float,
    a: float = config.GALVANIC_LOGISTIC_A,
    dE0: float = config.GALVANIC_LOGISTIC_DE0,
) -> float:
    """Compute galvanic corrosion flaw probability using the logistic model.

    Formula:
        p_gal = 1 / (1 + exp(-a * (|dE| - dE0)))
    where dE = potential_a_V - potential_b_V.

    Numerical safety:
        Clamps the exponent argument to [-60, 60] to avoid overflow.
    """
    dE = abs(potential_a_V - potential_b_V)
    z = max(-60.0, min(60.0, a * (dE - dE0)))
    return float(1.0 / (1.0 + math.exp(-z)))


def compute_survival(flaw_probabilities: List[float]) -> float:
    """Compute critic survival factor across all flaw probabilities.

    Formula:
        Surv = prod_k (1 - p_k)
    """
    surv = 1.0
    for p_k in flaw_probabilities:
        clamped = max(config.MIN_FLAW_PROBABILITY, min(config.MAX_FLAW_PROBABILITY, float(p_k)))
        surv *= 1.0 - clamped
    return float(surv)


def safe_eval_condition(expression: str, context: Mapping[str, Any]) -> bool:
    """Safely evaluate a simple boolean condition expression using Python's AST.

    Supports:
        - Boolean ops: and, or, not
        - Comparisons: ==, !=, <, <=, >, >=, in, not in
        - Arithmetic: +, -, *, /, unary +, unary -
        - Safe helper call: abs(x)
        - Literals: numbers, strings, booleans, None, tuples, lists, sets
        - Variable names present in `context`
    """
    tree = ast.parse(expression, mode="eval")
    return bool(_eval_ast_node(tree.body, context))


def _eval_ast_node(node: ast.AST, context: Mapping[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in context:
            return context[node.id]
        raise KeyError(f"Unknown variable '{node.id}' in rule condition.")
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(_eval_ast_node(v, context) for v in node.values)
        if isinstance(node.op, ast.Or):
            return any(_eval_ast_node(v, context) for v in node.values)
    if isinstance(node, ast.UnaryOp):
        operand = _eval_ast_node(node.operand, context)
        if isinstance(node.op, ast.Not):
            return not operand
        if isinstance(node.op, ast.USub):
            return -operand
        if isinstance(node.op, ast.UAdd):
            return +operand
    if isinstance(node, ast.BinOp):
        left = _eval_ast_node(node.left, context)
        right = _eval_ast_node(node.right, context)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
    if isinstance(node, ast.Compare):
        left = _eval_ast_node(node.left, context)
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval_ast_node(comparator, context)
            if isinstance(op, ast.Eq):
                ok = left == right
            elif isinstance(op, ast.NotEq):
                ok = left != right
            elif isinstance(op, ast.Lt):
                ok = left < right
            elif isinstance(op, ast.LtE):
                ok = left <= right
            elif isinstance(op, ast.Gt):
                ok = left > right
            elif isinstance(op, ast.GtE):
                ok = left >= right
            elif isinstance(op, ast.In):
                ok = left in right
            elif isinstance(op, ast.NotIn):
                ok = left not in right
            else:
                raise ValueError(f"Unsupported comparison operator: {type(op).__name__}")
            if not ok:
                return False
            left = right
        return True
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        vals = [_eval_ast_node(elt, context) for elt in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(vals)
        if isinstance(node, ast.Set):
            return set(vals)
        return vals
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id == "abs" and len(node.args) == 1:
            return abs(_eval_ast_node(node.args[0], context))
        raise ValueError("Only abs() calls are permitted in rule expressions.")
    raise ValueError(f"Unsupported AST node in rule condition: {type(node).__name__}")


def build_rule_context(
    material: Material,
    joined_to_material: Material,
    mass_kg: float = 0.0,
    total_cost_inr: float = 0.0,
    repair_cost_inr: float = 0.0,
) -> Dict[str, Any]:
    """Assemble the variable dictionary available to critic rule conditions and templates."""
    embodied_co2 = config.EMBODIED_CO2_KG_PER_KG.get(
        material.name, config.DEFAULT_EMBODIED_CO2
    )
    galvanic_diff = abs(material.galvanic_potential_V - joined_to_material.galvanic_potential_V)
    return {
        "name": material.name,
        "joined_to": joined_to_material.name,
        "material_family": classify_material_family(material.name),
        "joined_family": classify_material_family(joined_to_material.name),
        "density_kg_m3": material.density_kg_m3,
        "E_GPa": material.E_GPa,
        "yield_MPa": material.yield_MPa,
        "yield_cov": material.yield_cov,
        "price_inr_per_kg": material.price_inr_per_kg,
        "scrap_fraction": material.scrap_fraction,
        "weld_knockdown": material.weld_knockdown,
        "weld_cov": material.weld_cov,
        "galvanic_potential_V": material.galvanic_potential_V,
        "galvanic_diff_V": galvanic_diff,
        "repair_cost_factor": material.repair_cost_factor,
        "p_damage": material.p_damage,
        "embodied_co2_kg_per_kg": embodied_co2,
        "mass_kg": mass_kg,
        "total_cost_inr": total_cost_inr,
        "repair_cost_inr": repair_cost_inr,
    }


def evaluate_critic(
    material: Material,
    joined_to_material: Material,
    rules: List[CriticRule],
    mass_kg: float = 0.0,
    total_cost_inr: float = 0.0,
    repair_cost_inr: float = 0.0,
    applied_mitigations: Optional[set[str]] = None,
    galvanic_a: float = config.GALVANIC_LOGISTIC_A,
    galvanic_dE0: float = config.GALVANIC_LOGISTIC_DE0,
) -> CriticEvaluation:
    """Evaluate galvanic and JSON critic rules for a material candidate.

    Always includes the logistic galvanic flaw in the `Surv = prod(1 - p_k)`
    calculation. Active mitigations reduce the targeted rule's `p_k` by
    `mitigation_p_reduction`.
    """
    mitigated_ids = applied_mitigations if applied_mitigations is not None else set()
    ctx = build_rule_context(
        material=material,
        joined_to_material=joined_to_material,
        mass_kg=mass_kg,
        total_cost_inr=total_cost_inr,
        repair_cost_inr=repair_cost_inr,
    )

    galvanic_diff = ctx["galvanic_diff_V"]
    p_gal_base = galvanic_flaw_probability(
        material.galvanic_potential_V,
        joined_to_material.galvanic_potential_V,
        a=galvanic_a,
        dE0=galvanic_dE0,
    )
    gal_mitigated = config.GALVANIC_MITIGATION["id"] in mitigated_ids
    p_gal_eff = (
        p_gal_base * (1.0 - float(config.GALVANIC_MITIGATION["p_reduction_factor"]))
        if gal_mitigated
        else p_gal_base
    )

    flaws: List[TriggeredFlaw] = []
    all_probs: List[float] = [p_gal_eff]

    if p_gal_base >= config.GALVANIC_FLAG_THRESHOLD:
        flaws.append(
            TriggeredFlaw(
                rule_id=str(config.GALVANIC_MITIGATION["id"]),
                name="Galvanic Corrosion Risk",
                base_p_k=p_gal_base,
                effective_p_k=p_gal_eff,
                explanation=(
                    f"Potential gap |dE| = {galvanic_diff:.2f} V between {material.name} "
                    f"({material.galvanic_potential_V:.2f} V) and {joined_to_material.name} "
                    f"({joined_to_material.galvanic_potential_V:.2f} V) yields logistic "
                    f"p_gal = {p_gal_base:.3f} (a={galvanic_a:.1f}, dE0={galvanic_dE0:.2f} V)."
                ),
                mitigation=str(config.GALVANIC_MITIGATION["mitigation_name"]),
                mitigation_cost_inr=float(config.GALVANIC_MITIGATION["cost_inr"]),
                mitigation_p_reduction=float(config.GALVANIC_MITIGATION["p_reduction_factor"]),
                mitigation_join_method=str(config.GALVANIC_MITIGATION["join_method"]),
                mitigated=gal_mitigated,
                is_galvanic=True,
            )
        )

    for rule in rules:
        if safe_eval_condition(rule.condition, ctx):
            is_mitigated = rule.id in mitigated_ids
            p_eff = (
                rule.p_k * (1.0 - rule.mitigation_p_reduction)
                if is_mitigated
                else rule.p_k
            )
            all_probs.append(p_eff)
            flaws.append(
                TriggeredFlaw(
                    rule_id=rule.id,
                    name=rule.name,
                    base_p_k=rule.p_k,
                    effective_p_k=p_eff,
                    explanation=rule.explanation.format(**ctx),
                    mitigation=rule.mitigation,
                    mitigation_cost_inr=rule.mitigation_cost_inr,
                    mitigation_p_reduction=rule.mitigation_p_reduction,
                    mitigation_join_method=rule.mitigation_join_method,
                    mitigated=is_mitigated,
                    is_galvanic=False,
                )
            )

    flaws.sort(key=lambda f: f.effective_p_k, reverse=True)
    survival = compute_survival(all_probs)
    return CriticEvaluation(
        galvanic_diff_V=galvanic_diff,
        p_galvanic=p_gal_eff,
        flaws=flaws,
        survival=survival,
    )
