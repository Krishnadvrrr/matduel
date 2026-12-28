"""Simplified structural plate mechanics for MatDuel.

Formulas & assumptions:
1. Thickness for bending stiffness:
   Models the panel as a simply supported rectangular wide-beam plate under a
   central load. Deflection delta = F * L^3 / (48 * E * I) with I = b * t^3 / 12
   gives stiffness S = F / delta = 4 * E * b * t^3 / L^3.
   Solving for thickness:
       t = (S * L^3 / (4 * E * b)) ** (1 / 3)
   Assumes isotropic linear elastic small-deflection bending and uniform flat
   thickness (ignores ribs, flanges, and orthotropic CFRP layups).

2. Panel mass:
       m = rho * b * L * t

3. Ashby bending-stiffness performance index (minimize for lightest stiff plate):
       M_ashby = rho / (E_GPa ** (1 / 3))

4. Applied bending stress (simply supported plate, central load):
       sigma_applied = 3 * F * L / (2 * b * t^2)
"""

from __future__ import annotations

from dataclasses import dataclass

import config


@dataclass(frozen=True)
class PhysicsResult:
    """Deterministic geometry, mass, stress, and Ashby index outputs."""

    thickness_m: float
    mass_kg: float
    ashby_index: float
    sigma_applied_MPa: float


def compute_thickness_for_stiffness(
    stiffness_N_m: float,
    length_m: float,
    width_m: float,
    E_GPa: float,
) -> float:
    """Solve required panel thickness ``t`` (m) for bending stiffness ``S``.

    Formula:
        t = (S * L^3 / (4 * E * b)) ** (1/3)
    with E in Pa.
    """
    if stiffness_N_m <= 0:
        raise ValueError("Required stiffness S must be positive.")
    if length_m <= 0 or width_m <= 0:
        raise ValueError("Panel dimensions L and b must be positive.")
    if E_GPa <= 0:
        raise ValueError("Young's modulus E_GPa must be positive.")

    E_Pa = E_GPa * 1e9
    t_cubed = (stiffness_N_m * (length_m**3)) / (
        config.STIFFNESS_GEOMETRY_FACTOR * E_Pa * width_m
    )
    return max(t_cubed ** (1.0 / 3.0), config.MIN_THICKNESS_M)


def compute_mass(
    density_kg_m3: float,
    width_m: float,
    length_m: float,
    thickness_m: float,
) -> float:
    """Compute flat panel mass ``m = rho * b * L * t`` (kg)."""
    if density_kg_m3 <= 0:
        raise ValueError("Density must be positive.")
    if width_m <= 0 or length_m <= 0 or thickness_m <= 0:
        raise ValueError("Geometry dimensions must be positive.")
    return density_kg_m3 * width_m * length_m * thickness_m


def compute_ashby_index(density_kg_m3: float, E_GPa: float) -> float:
    """Compute the bending-stiffness Ashby index ``rho / E^(1/3)``.

    Lower values indicate lighter panels for a given bending stiffness target.
    Units: kg / (m^3 * GPa^(1/3)).
    """
    if density_kg_m3 <= 0 or E_GPa <= 0:
        raise ValueError("Density and Young's modulus must be positive.")
    return density_kg_m3 / (E_GPa ** (1.0 / 3.0))


def compute_applied_stress_MPa(
    load_F_N: float,
    length_m: float,
    width_m: float,
    thickness_m: float,
) -> float:
    """Compute nominal bending stress ``sigma = 3*F*L / (2*b*t^2)`` (MPa).

    Assumes simply supported boundary conditions with a central load F.
    Zero load cleanly returns 0.0 MPa.
    """
    if load_F_N < 0:
        raise ValueError("Applied load F cannot be negative.")
    if width_m <= 0 or length_m <= 0 or thickness_m <= 0:
        raise ValueError("Geometry dimensions must be positive.")
    if load_F_N == 0.0:
        return 0.0
    sigma_Pa = (config.STRESS_GEOMETRY_FACTOR * load_F_N * length_m) / (
        width_m * (thickness_m**2)
    )
    return sigma_Pa / 1e6


def evaluate_physics(
    density_kg_m3: float,
    E_GPa: float,
    width_m: float,
    length_m: float,
    stiffness_N_m: float,
    load_F_N: float,
) -> PhysicsResult:
    """Run the full deterministic mechanics stage for one candidate."""
    thickness_m = compute_thickness_for_stiffness(
        stiffness_N_m=stiffness_N_m,
        length_m=length_m,
        width_m=width_m,
        E_GPa=E_GPa,
    )
    mass_kg = compute_mass(
        density_kg_m3=density_kg_m3,
        width_m=width_m,
        length_m=length_m,
        thickness_m=thickness_m,
    )
    ashby_index = compute_ashby_index(density_kg_m3=density_kg_m3, E_GPa=E_GPa)
    sigma_applied_MPa = compute_applied_stress_MPa(
        load_F_N=load_F_N,
        length_m=length_m,
        width_m=width_m,
        thickness_m=thickness_m,
    )
    return PhysicsResult(
        thickness_m=thickness_m,
        mass_kg=mass_kg,
        ashby_index=ashby_index,
        sigma_applied_MPa=sigma_applied_MPa,
    )
