"""Per-icon geometric binding (G_curve -> icon_bind) with boundary-candidate support."""

from __future__ import annotations

import hashlib
import itertools
import math
import struct
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np

from .svg_canonical import CanonicalSVG

# Baseline 6 invariants: (W/H, mu_u, mu_v, sigma_u, sigma_v, L_tot/S)
BASE_BIN_WIDTHS = (0.05, 0.05, 0.05, 0.05, 0.05, 0.25)
# Optional 3 independent 2x2 quadrant histogram bins: (h00, h01, h10)
QUAD_BIN_WIDTHS = (0.08, 0.08, 0.08)


@dataclass(frozen=True)
class CurveBindingResult:
    raw_features: Tuple[float, ...]
    bin_widths: Tuple[float, ...]
    quantized_bins: Tuple[int, ...]
    icon_bind: bytes  # 16-byte SHA-256 prefix
    candidate_binds: List[bytes]  # Primary first, up to 4 candidates (G_cand <= 4)
    n_edge_features: int  # How many scalars fell within edge_frac * g_j of a bin boundary


def _sample_outline_points(canonical: CanonicalSVG, n_samples: int = 256) -> Tuple[np.ndarray, float]:
    """Sample M=256 arc-length-equidistant points across ALL visible outlines (paths + shapes)."""
    polylines: List[np.ndarray] = []
    seg_lengths: List[np.ndarray] = []
    total_len = 0.0

    vb = canonical.viewbox
    s = vb.scale

    for el in canonical.elements:
        for sp in el.outline_subpaths:
            for seg in sp.segments:
                pts = seg.sample_points(n_curve_steps=16)
                arr = np.array([[(p.real - vb.x0) / s, (p.imag - vb.y0) / s] for p in pts], dtype=np.float64)
                diffs = np.diff(arr, axis=0)
                lens = np.hypot(diffs[:, 0], diffs[:, 1])
                seg_sum = float(np.sum(lens))
                if seg_sum > 1e-12:
                    polylines.append(arr)
                    seg_lengths.append(lens)
                    total_len += seg_sum

    if total_len <= 1e-12 or not polylines:
        return np.zeros((n_samples, 2), dtype=np.float64), 0.0

    # Flatten into a single cumulative-length table for fast vectorized interpolation
    starts_list = []
    ends_list = []
    lens_list = []
    for arr, lens in zip(polylines, seg_lengths):
        mask = lens > 1e-12
        if np.any(mask):
            starts_list.append(arr[:-1][mask])
            ends_list.append(arr[1:][mask])
            lens_list.append(lens[mask])

    starts = np.vstack(starts_list)
    ends = np.vstack(ends_list)
    lens = np.concatenate(lens_list)
    cum = np.cumsum(lens)
    total_len = float(cum[-1])

    # Midpoint sampling across [0, total_len] so endpoints don't double-weight
    targets = (np.arange(n_samples, dtype=np.float64) + 0.5) * (total_len / n_samples)
    idx = np.searchsorted(cum, targets, side="right")
    idx = np.clip(idx, 0, len(lens) - 1)
    prev_cum = np.where(idx > 0, cum[idx - 1], 0.0)
    local_t = np.clip((targets - prev_cum) / lens[idx], 0.0, 1.0)[:, None]
    sampled = starts[idx] + local_t * (ends[idx] - starts[idx])
    return sampled, total_len


def _hash_bins(bins: Tuple[int, ...]) -> bytes:
    fmt = f">{len(bins)}i"
    payload = b"svgwm-v1|bind|" + struct.pack(fmt, *bins)
    return hashlib.sha256(payload).digest()[:16]


def compute_curve_binding(
    canonical: CanonicalSVG,
    use_quadrant_histogram: bool = False,
    edge_frac: float = 0.12,
    max_edge_scalars: int = 2,
    n_samples: int = 256,
) -> CurveBindingResult:
    """Compute G_curve -> icon_bind and up to 2^max_edge_scalars boundary candidates."""
    pts, norm_total_len = _sample_outline_points(canonical, n_samples=n_samples)
    vb = canonical.viewbox
    aspect = vb.width / vb.height if vb.height > 0 else 1.0

    mu_u = float(np.mean(pts[:, 0]))
    mu_v = float(np.mean(pts[:, 1]))
    sig_u = float(np.std(pts[:, 0]))
    sig_v = float(np.std(pts[:, 1]))

    features: List[float] = [aspect, mu_u, mu_v, sig_u, sig_v, norm_total_len]
    widths: List[float] = list(BASE_BIN_WIDTHS)

    if use_quadrant_histogram:
        # Smooth bilinear 2x2 quadrant weights around (0.5, 0.5) with transition band 0.10
        # Prevents discontinuous jumps when horizontal/vertical icon stems lie right on u=0.5 or v=0.5!
        w_left = np.clip((0.55 - pts[:, 0]) / 0.10, 0.0, 1.0)
        w_top = np.clip((0.55 - pts[:, 1]) / 0.10, 0.0, 1.0)
        q00 = float(np.mean(w_left * w_top))
        q01 = float(np.mean((1.0 - w_left) * w_top))
        q10 = float(np.mean(w_left * (1.0 - w_top)))
        features.extend([q00, q01, q10])
        widths.extend(QUAD_BIN_WIDTHS)

    # Quantize to nearest integer bin q_j = floor(f_j / g_j + 0.5)
    q_bins: List[int] = []
    edge_candidates: List[Tuple[float, int, int]] = []  # (dist_to_edge_in_bins, idx, alt_bin)
    for j, (f, g) in enumerate(zip(features, widths)):
        scaled = f / g
        q = int(math.floor(scaled + 0.5))
        q_bins.append(q)
        # Half-integer boundaries sit at q - 0.5 and q + 0.5
        frac = scaled - q  # in [-0.5, +0.5)
        dist_to_edge = 0.5 - abs(frac)
        if dist_to_edge <= edge_frac:
            alt_q = q + 1 if frac >= 0.0 else q - 1
            edge_candidates.append((dist_to_edge, j, alt_q))

    primary_tuple = tuple(q_bins)
    primary_bind = _hash_bins(primary_tuple)

    # Sort boundary-close features by closeness and cap at max_edge_scalars (default 2 -> G_cand <= 4)
    edge_candidates.sort(key=lambda t: t[0])
    chosen = edge_candidates[:max_edge_scalars]

    candidates: List[bytes] = [primary_bind]
    if chosen:
        for r in range(1, len(chosen) + 1):
            for combo in itertools.combinations(chosen, r):
                alt = list(q_bins)
                for _, j, alt_q in combo:
                    alt[j] = alt_q
                h = _hash_bins(tuple(alt))
                if h not in candidates:
                    candidates.append(h)

    return CurveBindingResult(
        raw_features=tuple(features),
        bin_widths=tuple(widths),
        quantized_bins=primary_tuple,
        icon_bind=primary_bind,
        candidate_binds=candidates,
        n_edge_features=len(edge_candidates),
    )
