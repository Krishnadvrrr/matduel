"""Simplified plate bending physics, mass, Ashby index, and applied stress."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.materials import Material, PartSpec


@dataclass(frozen=True)
class PhysicsResult:
    """Computed geometric and structural response for one material candidate."""

    thickness_m: float
    mass_kg: float
    ashby_index: float
    sigma_applied_MPa: float


def thickness_for_stiffness(
    stiffness_n_per_m: float,
    length_m: float,
    width_m: float,
    E_GPa: float,
) -> float:
    """Solve required uniform thickness for a simply supported plate in bending.

    Formula (simplified wide-beam strip approximation, central load):
        delta = F * L^3 / (48 * E * I),  with I = b * t^3 / 12
        => S = F / delta = 4 * E * b * t^3 / L^3
        => t = (S * L^3 / (4 * E * b))^(1/3)

    Assumptions:
        - Uniform isotropic flat panel of width b and span L.
        - Simply supported at two opposite ends with central line load F.
        - Neglected Poisson's ratio factor (1 - nu^2) and 2D edge stiffening.
        - Valid for linear-elastic, small-deflection pre-screening only.
    """
    if stiffness_n_per_m <= 0:
        raise ValueError("stiffness_n_per_m must be strictly positive.")
    if length_m <= 0 or width_m <= 0:
        raise ValueError("length_m and width_m must be strictly positive.")
    if E_GPa <= 0:
        raise ValueError("E_GPa must be strictly positive.")

    E_Pa = E_GPa * 1e9
    return float((stiffness_n_per_m * (length_m**3) / (4.0 * E_Pa * width_m)) ** (1.0 / 3.0))


def compute_mass(density_kg_m3: float, width_m: float, length_m: float, thickness_m: float) -> float:
    """Compute uniform panel mass.

    Formula:
        m = rho * b * L * t
    """
    if density_kg_m3 < 0 or width_m < 0 or length_m < 0 or thickness_m < 0:
        raise ValueError("Mass inputs must be non-negative.")
    return float(density_kg_m3 * width_m * length_m * thickness_m)


def ashby_index_bending_plate(density_kg_m3: float, E_GPa: float) -> float:
    """Compute the Ashby minimum-mass index for stiffness-limited plate bending.

    Formula (lower is better for minimum mass):
        M_inv = rho / E^(1/3)

    Units:
        Uses rho in kg/m^3 and E in GPa so values are compact and comparable
        across candidate tables.
    """
    if density_kg_m3 <= 0 or E_GPa <= 0:
        raise ValueError("density_kg_m3 and E_GPa must be strictly positive.")
    return float(density_kg_m3 / (E_GPa ** (1.0 / 3.0)))


def applied_bending_stress_MPa(
    load_n: float,
    length_m: float,
    width_m: float,
    thickness_m: float,
) -> float:
    """Compute peak outer-fiber bending stress for a simply supported central load.

    Formula:
        M_max = F * L / 4
        Z = b * t^2 / 6
        sigma_applied = M_max / Z = 3 * F * L / (2 * b * t^2)   [Pa]

    Returns:
        Peak bending stress in MPa. Returns 0.0 when load_n == 0.
    """
    if load_n < 0:
        raise ValueError("load_n must be non-negative.")
    if length_m <= 0 or width_m <= 0 or thickness_m <= 0:
        raise ValueError("length_m, width_m, and thickness_m must be strictly positive.")
    if load_n == 0.0:
        return 0.0

    sigma_Pa = (3.0 * load_n * length_m) / (2.0 * width_m * (thickness_m**2))
    return float(sigma_Pa / 1e6)


def evaluate_physics(material: Material, spec: PartSpec) -> PhysicsResult:
    """Run the full physics step for a material candidate and part specification."""
    t_m = thickness_for_stiffness(
        stiffness_n_per_m=spec.stiffness_n_per_m,
        length_m=spec.length_m,
        width_m=spec.width_m,
        E_GPa=material.E_GPa,
    )
    mass_kg = compute_mass(material.density_kg_m3, spec.width_m, spec.length_m, t_m)
    ashby = ashby_index_bending_plate(material.density_kg_m3, material.E_GPa)
    sigma_MPa = applied_bending_stress_MPa(spec.load_n, spec.length_m, spec.width_m, t_m)
    return PhysicsResult(
        thickness_m=t_m,
        mass_kg=mass_kg,
        ashby_index=ashby,
        sigma_applied_MPa=sigma_MPa,
    )


def vectorized_physics(
    density_kg_m3: np.ndarray,
    E_GPa: np.ndarray,
    spec: PartSpec,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized thickness, mass, and applied stress for Monte Carlo arrays."""
    E_Pa = np.maximum(E_GPa, 1e-6) * 1e9
    t_m = (spec.stiffness_n_per_m * (spec.length_m**3) / (4.0 * E_Pa * spec.width_m)) ** (1.0 / 3.0)
    mass_kg = np.maximum(density_kg_m3, 1e-6) * spec.width_m * spec.length_m * t_m
    if spec.load_n == 0.0:
        sigma_MPa = np.zeros_like(t_m)
    else:
        sigma_MPa = (3.0 * spec.load_n * spec.length_m) / (2.0 * spec.width_m * (t_m**2)) / 1e6
    return t_m, mass_kg, sigma_MPa
