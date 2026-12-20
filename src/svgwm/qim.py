"""Two-regime precision-aligned binary dithered QIM and SVGO strongRound model."""

from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP
from typing import Tuple


def _js_to_fixed(val: float, precision: int) -> float:
    """Emulate SVGO's toFixed(num, precision): Math.round(num * 10^p) / 10^p."""
    if precision <= 0:
        return float(math.floor(val + 0.5))
    factor = 10 ** precision
    # JS Math.round rounds half toward +infinity
    scaled = val * factor
    rounded = math.floor(scaled + 0.5)
    return rounded / factor


def svgo_strong_round_scalar(val: float, precision: int) -> float:
    """Exact Python port of SVGO v4.1.0 plugins/convertPathData.js strongRound/round.

    Verified from convertPathData.js lines 139-144 and 1099-1125:
    - p == 0: Math.round(val)
    - 0 < p < 20: if toFixed(val, p) != val, snap to p-1 decimals whenever
      toFixed(|toFixed(val, p-1) - val|, p+1) < 10^-p.
    """
    if precision <= 0 or precision >= 20:
        return float(math.floor(val + 0.5))

    error = float(f"{10.0 ** (-precision):.{precision}f}")
    fixed = _js_to_fixed(val, precision)
    if fixed != val:
        rounded = _js_to_fixed(val, precision - 1)
        diff = _js_to_fixed(abs(rounded - val), precision + 1)
        return rounded if diff < error else fixed
    return val


def quantize_to_precision(val: float, precision: int) -> float:
    """Snap a float cleanly to 10^-precision grid (or int if precision == 0)."""
    if precision <= 0:
        return float(int(round(val)))
    d = Decimal(str(val)).quantize(Decimal(10) ** (-precision), rounding=ROUND_HALF_UP)
    res = float(d)
    return 0.0 if res == 0.0 else res


def qim_embed_scalar(c: float, bit: int, r_k: int, grid_unit: float, m: int, precision: int) -> float:
    """Embed bit in {0, 1} using precision-aligned binary dithered QIM.

    All reconstruction points lie strictly on grid_unit * Z:
      Delta_vb = 2 * m * grid_unit
      offset = (r_k + bit * m) mod (2 * m)
      c_tilde = c / grid_unit
      q = round((c_tilde - offset) / (2 * m))
      c_w = (2 * m * q + offset) * grid_unit
    """
    if bit not in (0, 1):
        raise ValueError(f"bit must be 0 or 1, got {bit}")
    step_int = 2 * m
    offset = (r_k + bit * m) % step_int
    c_tilde = c / grid_unit
    q = round((c_tilde - offset) / step_int)
    c_w_int = step_int * q + offset
    if precision <= 0:
        return float(int(c_w_int))
    val = round(c_w_int * grid_unit, precision)
    return 0.0 if val == 0.0 else val


def qim_extract_scalar(c_hat: float, r_k: int, grid_unit: float, m: int) -> Tuple[int, float]:
    """Blind minimum-distance QIM extraction with signed soft reliability margin.

    Returns:
      (hard_bit, soft_margin)
    where soft_margin = e1 - e0 in [-Delta_vb/2, +Delta_vb/2]:
      soft_margin >= 0 favors bit 0; soft_margin < 0 favors bit 1.
    """
    step_int = 2 * m
    c_tilde = c_hat / grid_unit

    off0 = r_k % step_int
    q0 = round((c_tilde - off0) / step_int)
    rec0 = (step_int * q0 + off0) * grid_unit

    off1 = (r_k + m) % step_int
    q1 = round((c_tilde - off1) / step_int)
    rec1 = (step_int * q1 + off1) * grid_unit

    e0 = abs(c_hat - rec0)
    e1 = abs(c_hat - rec1)
    soft_margin = e1 - e0
    hard_bit = 0 if e0 <= e1 else 1
    return hard_bit, soft_margin


def qim_embed_continuous(c: float, bit: int, dither: float, delta_vb: float) -> float:
    """Unaligned continuous dithered QIM (used by optimizer-unaware baseline B0)."""
    shift = dither + (bit * delta_vb / 2.0)
    q = round((c - shift) / delta_vb)
    return delta_vb * q + shift


def qim_extract_continuous(c_hat: float, dither: float, delta_vb: float) -> Tuple[int, float]:
    """Unaligned continuous dithered QIM extraction (used by baseline B0)."""
    rec0 = qim_embed_continuous(c_hat, 0, dither, delta_vb)
    rec1 = qim_embed_continuous(c_hat, 1, dither, delta_vb)
    e0 = abs(c_hat - rec0)
    e1 = abs(c_hat - rec1)
    return (0 if e0 <= e1 else 1), (e1 - e0)
