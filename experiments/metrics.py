"""Evaluation metrics: resvg-py raster SSIM/PSNR/pixel diff, file size & gzip delta, bootstrap CIs."""

from __future__ import annotations

import gzip
import io
import math
from typing import Dict, List, Sequence, Tuple

import numpy as np
import resvg_py
from PIL import Image
from skimage.metrics import peak_signal_noise_ratio, structural_similarity


def render_svg_rgba(svg_str: str, size_px: int) -> np.ndarray:
    """Render SVG to RGBA numpy array (size_px x size_px x 4) via resvg-py."""
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg_str, width=size_px, height=size_px)
    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    if img.size != (size_px, size_px):
        img = img.resize((size_px, size_px), Image.Resampling.BILINEAR)
    # Composite onto white background so transparent RGB channels don't skew SSIM
    bg = Image.new("RGBA", (size_px, size_px), (255, 255, 255, 255))
    comp = Image.alpha_composite(bg, img).convert("RGB")
    return np.asarray(comp, dtype=np.uint8)


def raster_fidelity_metrics(clean_svg: str, wm_svg: str, base_display_px: int) -> Dict[str, float]:
    """Compute SSIM, PSNR, max pixel diff, and % changed pixels at 1x, 4x, and 16x."""
    out: Dict[str, float] = {}
    for mult in (1, 4, 16):
        sz = base_display_px * mult
        a = render_svg_rgba(clean_svg, sz)
        b = render_svg_rgba(wm_svg, sz)
        diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
        max_diff = int(np.max(diff))
        pct_changed = float(100.0 * np.mean(np.any(diff > 0, axis=-1)))
        win = min(7, sz if sz % 2 == 1 else sz - 1)
        if max_diff == 0:
            ssim_val = 1.0
            psnr_val = 100.0
        else:
            ssim_val = float(structural_similarity(a, b, channel_axis=-1, data_range=255, win_size=win))
            mse = float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))
            psnr_val = 100.0 if mse <= 1e-12 else float(10.0 * math.log10((255.0 ** 2) / mse))
        out[f"ssim_{mult}x"] = ssim_val
        out[f"psnr_{mult}x"] = psnr_val
        out[f"max_px_diff_{mult}x"] = float(max_diff)
        out[f"pct_px_changed_{mult}x"] = pct_changed
    return out


def size_overhead(clean_bytes: bytes, wm_bytes: bytes) -> Dict[str, float]:
    gz_clean = len(gzip.compress(clean_bytes, compresslevel=9))
    gz_wm = len(gzip.compress(wm_bytes, compresslevel=9))
    return {
        "raw_clean": float(len(clean_bytes)),
        "raw_wm": float(len(wm_bytes)),
        "raw_delta_bytes": float(len(wm_bytes) - len(clean_bytes)),
        "raw_delta_pct": float(100.0 * (len(wm_bytes) - len(clean_bytes)) / max(len(clean_bytes), 1)),
        "gz_clean": float(gz_clean),
        "gz_wm": float(gz_wm),
        "gz_delta_bytes": float(gz_wm - gz_clean),
        "gz_delta_pct": float(100.0 * (gz_wm - gz_clean) / max(gz_clean, 1)),
    }


def bootstrap_ci(
    values: Sequence[float], n_boot: int = 2000, seed: int = 42, alpha: float = 0.05
) -> Tuple[float, float, float]:
    """Return (mean, ci_low, ci_high) via percentile bootstrap."""
    arr = np.asarray(values, dtype=np.float64)
    if len(arr) == 0:
        return (float("nan"), float("nan"), float("nan"))
    mean_val = float(np.mean(arr))
    if len(arr) == 1:
        return (mean_val, mean_val, mean_val)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    means = np.mean(arr[idx], axis=1)
    lo = float(np.percentile(means, 100.0 * alpha / 2.0))
    hi = float(np.percentile(means, 100.0 * (1.0 - alpha / 2.0)))
    return (mean_val, lo, hi)


def cluster_bootstrap_ci(
    values_by_cluster: Dict[str, Sequence[float]],
    n_boot: int = 2000,
    seed: int = 42,
    alpha: float = 0.05,
) -> Dict[str, float]:
    """Library-stratified & cluster bootstrap CI accounting for within-library correlation."""
    clusters = {k: np.asarray(v, dtype=np.float64) for k, v in values_by_cluster.items() if len(v) > 0}
    if not clusters:
        return {"macro_mean": float("nan"), "ci_low": float("nan"), "ci_high": float("nan")}
    keys = sorted(clusters.keys())
    cluster_means = np.array([float(np.mean(clusters[k])) for k in keys], dtype=np.float64)
    macro_mean = float(np.mean(cluster_means))

    # Stratified bootstrap: resample within each library, computing both
    # (1) weighted pooled mean CI (matching the pooled point estimate) and
    # (2) unweighted macro mean CI across libraries.
    rng = np.random.default_rng(seed)
    boot_macro = np.zeros(n_boot, dtype=np.float64)
    boot_pooled = np.zeros(n_boot, dtype=np.float64)
    total_n = sum(len(clusters[k]) for k in keys)
    for k in keys:
        arr = clusters[k]
        idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
        lib_means = np.mean(arr[idx], axis=1)
        boot_macro += lib_means
        boot_pooled += lib_means * (len(arr) / float(total_n))
    boot_macro /= len(keys)

    return {
        "macro_mean": macro_mean,
        "stratified_ci_low": float(np.percentile(boot_macro, 100.0 * alpha / 2.0)),
        "stratified_ci_high": float(np.percentile(boot_macro, 100.0 * (1.0 - alpha / 2.0))),
        "pooled_ci_low": float(np.percentile(boot_pooled, 100.0 * alpha / 2.0)),
        "pooled_ci_high": float(np.percentile(boot_pooled, 100.0 * (1.0 - alpha / 2.0))),
    }
