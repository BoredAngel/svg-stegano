"""Configuration, regime detection, precision/delta formulas, and tier definitions."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Optional


class Regime(str, Enum):
    DECIMAL = "decimal"
    INTEGER = "integer"


class Tier(str, Enum):
    BELOW_FLOOR = "below_floor"
    TIER0 = "tier0"
    TIER1 = "tier1"
    TIER2 = "tier2"


def svgo_epsilon(precision: int) -> float:
    """Worst-case single-coordinate rounding error of SVGO v4.1.0 convertPathData.

    Verified from SVGO v4.1.0 plugins/convertPathData.js lines 139-144 & 1099-1125:
    - p == 0: Math.round -> epsilon = 0.5
    - 0 < p < 20: strongRound with error = 10^-p -> epsilon = 1.0 * 10^-p
    """
    if precision <= 0:
        return 0.5
    return 10.0 ** (-precision)


def svgo_delta_min(precision: int) -> float:
    """Minimum QIM step Delta_vb strictly exceeding 4 * epsilon_SVGO(p)."""
    return 4.0 * svgo_epsilon(precision)


def detect_regime(scale: float, coords: Iterable[float]) -> Regime:
    """Auto-detect Regime A (decimal small-grid) vs Regime B (integer large-grid).

    Regime B is selected when viewBox scale S >= 128 and >= 95% of extracted
    coordinates lie on the integer/half-integer grid (e.g., Material Symbols 960x960
    which uses integers with occasional .5 midpoints, and Font Awesome 512x512).
    """
    vals = list(coords)
    if scale >= 128.0 and vals:
        coarse_frac = sum(1 for c in vals if abs(2.0 * c - round(2.0 * c)) <= 1e-6) / len(vals)
        if coarse_frac >= 0.95:
            return Regime.INTEGER
    return Regime.DECIMAL


def select_tier(n_anchors: int) -> Tier:
    """Deterministic tier mapping from stable anchor count N."""
    if n_anchors < 10:
        return Tier.BELOW_FLOOR
    if n_anchors < 30:
        return Tier.TIER0
    if n_anchors < 64:
        return Tier.TIER1
    return Tier.TIER2


@dataclass(frozen=True)
class ResolvedParams:
    regime: Regime
    precision: int
    grid_unit: float
    m: int
    delta_vb: float
    eps_max: float
    rho_tot: float


@dataclass
class WatermarkConfig:
    regime: str = "auto"  # "auto" | "decimal" | "integer"
    decimal_precision: int = 2
    decimal_m: int = 3  # Delta_vb = 2 * m * 10^-p (= 0.06 at p=2, m=3)
    integer_m: int = 2  # Delta_vb = 2 * m (= 4 at p=0, m=2)
    max_indel: int = 1  # Phase 2 default delta=1; supports 0, 1, 2
    max_indel_hypotheses: int = 2048  # Cap for delta=2
    tier0_alpha: float = 1e-4
    max_prune_iters: int = 5
    use_quadrant_binding: bool = False
    binding_edge_frac: float = 0.12
    binding_max_edge_scalars: int = 2
    ordering_mode: str = "structural"  # "structural" | "spatial"
    min_angle_deg: float = 20.0
    max_angle_deg: float = 160.0
    min_angle_margin_deg: float = 3.0
    max_angle_margin_deg: float = 25.0
    enable_tier1: bool = True  # Set False if Pivot B triggered

    def resolve(self, scale: float, coords: Iterable[float]) -> ResolvedParams:
        if self.regime == "decimal":
            reg = Regime.DECIMAL
        elif self.regime == "integer":
            reg = Regime.INTEGER
        else:
            reg = detect_regime(scale, coords)

        if reg == Regime.INTEGER:
            p = 0
            u = 1.0
            m = self.integer_m
            delta_vb = float(2 * m)
            eps_max = svgo_epsilon(0)
        else:
            p = self.decimal_precision
            u = 10.0 ** (-p)
            m = self.decimal_m
            delta_vb = round(2 * m * u, p + 4)
            eps_max = svgo_epsilon(p)

        rho_tot = (delta_vb / math.sqrt(2.0)) + math.sqrt(2.0) * eps_max
        return ResolvedParams(
            regime=reg,
            precision=p,
            grid_unit=u,
            m=m,
            delta_vb=delta_vb,
            eps_max=eps_max,
            rho_tot=rho_tot,
        )

    def tier_for_anchors(self, n_anchors: int) -> Tier:
        t = select_tier(n_anchors)
        if not self.enable_tier1 and t == Tier.TIER1:
            return Tier.TIER0
        return t
