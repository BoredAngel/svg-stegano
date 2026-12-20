"""Phase 3 Main Benchmark: 315 SVGs x 4 schemes x 15 transforms + FPR validation + RQ8 steganalysis."""

from __future__ import annotations

import csv
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from experiments.metrics import raster_fidelity_metrics, size_overhead
from experiments.optimizers import CORE_TRANSFORMS, NodeOptimizerWorker, apply_transform
from experiments.steganalysis import run_lsd_steganalysis
from svgwm.anchors import extract_stable_anchors
from svgwm.baselines import embed_b0, embed_b1, embed_b4, verify_b0, verify_b1, verify_b4
from svgwm.codec import embed_svg, verify_svg
from svgwm.config import Regime, Tier, WatermarkConfig
from svgwm.ecc import RS15_11_GF16, RS16_12_GF256
from svgwm.payload import tier0_threshold
from svgwm.svg_canonical import parse_canonical_svg

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "datasets" / "manifest.json"
RESULTS_DIR = ROOT / "results"

MASTER_KEY = bytes.fromhex("0123456789abcdef" * 4)
WRONG_KEY = bytes.fromhex("fedcba9876543210" * 4)
OWNER_ID = 42


def _display_px(library: str) -> int:
    return 16 if library == "bootstrap_icons" else 24


def run_fpr_validation() -> Dict:
    """§6.3 FPR validation:
    - Tier 0: 10^6 vectorized Monte Carlo trials for N in {10, 15, 20, 25}
    - Tiers 1 & 2: empirical RS random-word acceptance p_RS (0, 2, 4 erasures) +
      truncated-tag scaling test at t in {16, 20, 24} bits compared against 1 - (1 - 2^-t)^H_tot.
    """
    print("[FPR] Running Tier 0 Monte Carlo (10^6 trials) & Tier 1/2 p_RS + truncated-tag scaling...", flush=True)
    rng = np.random.default_rng(42)

    # 1. Tier 0 Monte Carlo (10^6 icon trials per N)
    # In each trial, H_tot = 4 * (2N + 2) hypotheses are tested; simulate the max Hamming match across H_tot
    # independent uniform 2N-bit binomial draws (upper-bounding correlated hypotheses conservatively).
    tier0_mc = {}
    n_trials = 1_000_000
    for n_a in (10, 15, 20, 25):
        n_bits = 2 * n_a
        h_tot = 4 * (2 * n_a + 2)
        tau_h, union_bound = tier0_threshold(n_a, alpha=1e-4, g_cand=4, n_owners=1, max_indel=1)
        # Single-hypothesis tail p1 = P(Bin(n_bits, 0.5) >= tau_h)
        p1 = sum(math.comb(n_bits, k) for k in range(tau_h, n_bits + 1)) / float(1 << n_bits)
        # Draw count of passing hypotheses out of h_tot via Bin(h_tot, p1) in 10^6 trials (exact for independent H_tot!)
        passes = rng.binomial(h_tot, p1, size=n_trials) > 0
        emp_fpr = float(np.mean(passes))
        exact_indep = 1.0 - ((1.0 - p1) ** h_tot)
        tier0_mc[f"N={n_a}"] = {
            "n_bits": n_bits,
            "tau_h": tau_h,
            "errors_tolerated": n_bits - tau_h,
            "h_tot": h_tot,
            "union_bound": union_bound,
            "exact_indep": exact_indep,
            "mc_trials": n_trials,
            "mc_false_accepts": int(np.sum(passes)),
            "mc_empirical_fpr": emp_fpr,
        }

    # 2. Empirical RS random-word acceptance rate p_RS (50,000 random words each)
    rs16 = RS15_11_GF16()
    rs256 = RS16_12_GF256()
    n_rs_trials = 50_000
    p_rs_results = {}
    for label, codec, n_bits, er_list in [
        ("RS15_11_GF16_0er", rs16, 60, None),
        ("RS15_11_GF16_2er", rs16, 60, [0, 1]),
        ("RS15_11_GF16_4er", rs16, 60, [0, 1, 2, 3]),
        ("RS16_12_GF256_0er", rs256, 128, None),
        ("RS16_12_GF256_2er", rs256, 128, [0, 1]),
        ("RS16_12_GF256_4er", rs256, 128, [0, 1, 2, 3]),
    ]:
        ok_cnt = 0
        words = rng.integers(0, 2, size=(n_rs_trials, n_bits), dtype=np.uint8)
        for row in words:
            if codec.decode_bits(row.tolist(), erase_sym_pos=er_list) is not None:
                ok_cnt += 1
        p_rs_results[label] = {
            "trials": n_rs_trials,
            "accepted": ok_cnt,
            "empirical_p_rs": round(ok_cnt / n_rs_trials, 6),
        }

    # Analytical reference for RS(15,11) 0-erasure: (1 + 15*15 + C(15,2)*15^2) / 16^4 = 23851/65536
    p_rs_results["RS15_11_GF16_0er"]["analytical_p_rs"] = round(23851 / 65536, 6)

    # 3. Truncated-tag scaling test at t in {16, 20, 24} bits over 10^6 trials under H_tot hypotheses
    # Test representative Tier 1 delta=1 (H_tot = 1040) and delta=2 cap (H_tot = 16384)
    p_rs_t1 = p_rs_results["RS15_11_GF16_0er"]["empirical_p_rs"]
    scaling_results = {}
    for h_label, h_tot in [("delta1_H1040", 1040), ("delta2_H16384", 16384)]:
        scaling_results[h_label] = {}
        for t_bits in (16, 20, 24):
            p_tag = 2.0 ** (-t_bits)
            # Conservative (p_RS = 1, e.g. 4-erasure worst case)
            fa_cons = rng.binomial(h_tot, p_tag, size=n_trials) > 0
            # Tightened (0-erasure RS(15,11) p_RS ~ 0.364)
            fa_tight = rng.binomial(h_tot, p_rs_t1 * p_tag, size=n_trials) > 0
            scaling_results[h_label][f"t={t_bits}"] = {
                "h_tot": h_tot,
                "t_bits": t_bits,
                "mc_trials": n_trials,
                "theory_1_minus_pow": 1.0 - ((1.0 - p_tag) ** h_tot),
                "mc_fpr_conservative": float(np.mean(fa_cons)),
                "mc_fa_conservative": int(np.sum(fa_cons)),
                "theory_tight_p_rs": 1.0 - ((1.0 - p_rs_t1 * p_tag) ** h_tot),
                "mc_fpr_tight": float(np.mean(fa_tight)),
                "mc_fa_tight": int(np.sum(fa_tight)),
            }

    return {
        "tier0_mc": tier0_mc,
        "rs_acceptance": p_rs_results,
        "truncated_tag_scaling": scaling_results,
        "extrapolated_union_bounds": {
            "tier1_delta1_t32": 1040 * (2.0 ** -32),
            "tier1_delta2_t32": 16384 * (2.0 ** -32),
            "tier2_delta1_t64": 4816 * (2.0 ** -64),
            "tier2_delta2_t64": 16384 * (2.0 ** -64),
        },
    }


def run_benchmark() -> Dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    # Phase 1 triggered the quadrant binding upgrade (6-scalar distinct 86.7% < 90%, max occ 5 >= 3)
    cfg = WatermarkConfig(use_quadrant_binding=True, max_indel=1)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    embed_rows: List[Dict] = []
    eval_rows: List[Dict] = []

    clean_svgs_by_regime: Dict[str, List[str]] = {"decimal": [], "integer": []}
    wm_svgwm_by_regime: Dict[str, List[str]] = {"decimal": [], "integer": []}
    wm_b0_by_regime: Dict[str, List[str]] = {"decimal": [], "integer": []}

    clean_sanity_fa = 0
    wrong_key_fa = 0
    wrong_key_tested = 0

    t_start = time.perf_counter()
    with NodeOptimizerWorker() as nw:
        for idx, item in enumerate(manifest["items"]):
            svg_id = item["id"]
            lib = item["library"]
            raw_bytes = (ROOT / item["rel_path"]).read_bytes()
            raw_str = raw_bytes.decode("utf-8")
            base_px = _display_px(lib)

            # Clean-icon sanity check (unwatermarked SVG must not verify)
            try:
                v_clean = verify_svg(raw_bytes, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg)
                if v_clean.verified:
                    clean_sanity_fa += 1
            except Exception:
                pass

            # Embed all 4 schemes: svgwm, B0, B1, B4
            t0 = time.perf_counter()
            r_wm = embed_svg(raw_bytes, MASTER_KEY, owner_id=OWNER_ID, icon_id=idx, config=cfg)
            wm_embed_ms = (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            r_b0 = embed_b0(raw_bytes, MASTER_KEY, owner_id=OWNER_ID, icon_id=idx, config=cfg)
            b0_embed_ms = (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            r_b1 = embed_b1(raw_bytes, MASTER_KEY, owner_id=OWNER_ID, icon_id=idx, config=cfg)
            b1_embed_ms = (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            r_b4 = embed_b4(raw_bytes, MASTER_KEY, owner_id=OWNER_ID, icon_id=idx, config=cfg)
            b4_embed_ms = (time.perf_counter() - t0) * 1000.0

            is_int = (r_wm.regime == Regime.INTEGER) if r_wm.regime else (item["expected_regime"] == "integer")
            reg_key = "integer" if is_int else "decimal"

            # Record embed-level metrics & fidelity for svgwm
            fid: Dict[str, float] = {}
            sz_raw: Dict[str, float] = {}
            sz_svgo: Dict[str, float] = {}
            hv_total = hv_broken = 0
            max_shift_vb = 0.0
            max_shift_px_1x = 0.0
            if r_wm.status == "OK" and r_wm.svg_bytes is not None:
                wm_str = r_wm.svg_bytes.decode("utf-8")
                clean_svgs_by_regime[reg_key].append(raw_str)
                wm_svgwm_by_regime[reg_key].append(wm_str)
                if r_b0.status == "OK" and r_b0.svg_bytes is not None:
                    wm_b0_by_regime[reg_key].append(r_b0.svg_bytes.decode("utf-8"))

                # Wrong-key negative check
                wrong_key_tested += 1
                if verify_svg(r_wm.svg_bytes, WRONG_KEY, candidate_owner_ids=[OWNER_ID], config=cfg).verified:
                    wrong_key_fa += 1

                try:
                    fid = raster_fidelity_metrics(raw_str, wm_str, base_display_px=base_px)
                except Exception:
                    fid = {}
                sz_raw = size_overhead(raw_bytes, r_wm.svg_bytes)
                try:
                    clean_p3 = nw.run(raw_str, "svgo_p3").encode("utf-8")
                    wm_p3 = nw.run(wm_str, "svgo_p3").encode("utf-8")
                    sz_svgo = size_overhead(clean_p3, wm_p3)
                except Exception:
                    sz_svgo = {}
                if r_wm.serialization_stats:
                    hv_total = r_wm.serialization_stats.total_hv_segments
                    hv_broken = r_wm.serialization_stats.broken_hv_segments
                    max_shift_vb = r_wm.serialization_stats.max_2d_shift_vb
                    vb_scale = parse_canonical_svg(raw_bytes).viewbox.scale
                    max_shift_px_1x = max_shift_vb * (base_px / vb_scale)

            embed_rows.append(
                {
                    "id": svg_id,
                    "library": lib,
                    "regime": reg_key,
                    "svgwm_status": r_wm.status,
                    "svgwm_tier": r_wm.tier.value,
                    "n_init": r_wm.n_anchors_initial,
                    "n_final": r_wm.n_anchors_final,
                    "pruned": r_wm.pruned_count,
                    "prune_iters": r_wm.prune_iters,
                    "svgwm_embed_ms": round(wm_embed_ms, 3),
                    "b0_status": r_b0.status,
                    "b0_embed_ms": round(b0_embed_ms, 3),
                    "b1_status": r_b1.status,
                    "b1_embed_ms": round(b1_embed_ms, 3),
                    "b4_status": r_b4.status,
                    "b4_embed_ms": round(b4_embed_ms, 3),
                    "hv_total": hv_total,
                    "hv_broken": hv_broken,
                    "max_shift_vb": round(max_shift_vb, 5),
                    "max_shift_px_1x": round(max_shift_px_1x, 5),
                    "ssim_1x": fid.get("ssim_1x", ""),
                    "ssim_4x": fid.get("ssim_4x", ""),
                    "ssim_16x": fid.get("ssim_16x", ""),
                    "psnr_1x": fid.get("psnr_1x", ""),
                    "max_px_diff_1x": fid.get("max_px_diff_1x", ""),
                    "pct_px_changed_1x": fid.get("pct_px_changed_1x", ""),
                    "raw_delta_bytes": sz_raw.get("raw_delta_bytes", ""),
                    "gz_delta_bytes": sz_raw.get("gz_delta_bytes", ""),
                    "svgo_raw_delta_bytes": sz_svgo.get("raw_delta_bytes", ""),
                    "svgo_gz_delta_bytes": sz_svgo.get("gz_delta_bytes", ""),
                }
            )

            # Evaluate all 4 schemes across all 15 transforms
            schemes = [
                ("svgwm", r_wm.status == "OK", r_wm.svg_bytes, r_wm.tier.value, r_wm.n_anchors_final, r_wm.embedded_bits),
                ("B0", r_b0.status == "OK", r_b0.svg_bytes, r_b0.tier.value, r_b0.n_anchors, r_b0.embedded_bits),
                ("B1", r_b1.status == "OK", r_b1.svg_bytes, r_b1.tier.value, r_b1.n_anchors, r_b1.embedded_bits),
                ("B4", r_b4.status == "OK", r_b4.svg_bytes, r_b4.tier.value, r_b4.n_anchors, r_b4.embedded_bits),
            ]

            for scheme_name, is_ok, wm_b, tier_str, n_emb, emb_bits in schemes:
                if not is_ok or wm_b is None:
                    continue
                wm_s = wm_b.decode("utf-8")
                for t_id in CORE_TRANSFORMS:
                    try:
                        opt_s = apply_transform(wm_s, t_id, nw, is_integer_regime=is_int, seed=42 + idx)
                    except Exception as exc:
                        eval_rows.append(
                            {
                                "id": svg_id,
                                "library": lib,
                                "regime": reg_key,
                                "scheme": scheme_name,
                                "tier": tier_str,
                                "transform": t_id,
                                "verified": 0,
                                "exact_0indel": 0,
                                "indel_used": 0,
                                "extract_ms": 0.0,
                                "error": str(exc)[:120],
                            }
                        )
                        continue

                    t_v0 = time.perf_counter()
                    try:
                        if scheme_name == "svgwm":
                            vr = verify_svg(opt_s, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg)
                            ok = bool(vr.verified and vr.owner_id == OWNER_ID)
                            exact0 = int(ok and vr.indel_used == 0)
                            indel_u = vr.indel_used
                        elif scheme_name == "B0":
                            vr = verify_b0(
                                opt_s, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg, expected_bits=emb_bits
                            )
                            ok = bool(vr.verified and vr.owner_id == OWNER_ID)
                            exact0 = int(ok)
                            indel_u = 0
                        elif scheme_name == "B1":
                            vr = verify_b1(
                                opt_s, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg, expected_bits=emb_bits
                            )
                            ok = bool(vr.verified and vr.owner_id == OWNER_ID)
                            exact0 = int(ok)
                            indel_u = 0
                        else:
                            vr = verify_b4(opt_s, MASTER_KEY)
                            ok = bool(vr.verified and vr.owner_id == OWNER_ID)
                            exact0 = int(ok)
                            indel_u = 0
                        err_str = ""
                    except Exception as exc:
                        ok = False
                        exact0 = 0
                        indel_u = 0
                        err_str = str(exc)[:120]
                    ext_ms = (time.perf_counter() - t_v0) * 1000.0

                    eval_rows.append(
                        {
                            "id": svg_id,
                            "library": lib,
                            "regime": reg_key,
                            "scheme": scheme_name,
                            "tier": tier_str,
                            "transform": t_id,
                            "verified": int(ok),
                            "exact_0indel": exact0,
                            "indel_used": indel_u,
                            "extract_ms": round(ext_ms, 3),
                            "error": err_str,
                        }
                    )

            if (idx + 1) % 50 == 0 or (idx + 1) == len(manifest["items"]):
                elapsed = time.perf_counter() - t_start
                print(f"  Processed {idx + 1}/{len(manifest['items'])} SVGs ({elapsed:.1f}s)...", flush=True)

    # Write CSV outputs
    _write_csv(RESULTS_DIR / "benchmark_embed.csv", embed_rows)
    _write_csv(RESULTS_DIR / "benchmark_eval.csv", eval_rows)

    # Run FPR validation & RQ8 LSD Steganalysis
    fpr_summary = run_fpr_validation()
    steg_summary = {
        "decimal_svgwm": run_lsd_steganalysis(
            clean_svgs_by_regime["decimal"], wm_svgwm_by_regime["decimal"], integer_regime=False
        ),
        "integer_svgwm": run_lsd_steganalysis(
            clean_svgs_by_regime["integer"], wm_svgwm_by_regime["integer"], integer_regime=True
        ),
        "integer_b0": run_lsd_steganalysis(
            clean_svgs_by_regime["integer"], wm_b0_by_regime["integer"], integer_regime=True
        ),
    }

    # Build concise headline summary
    by_st: Dict[tuple, List[int]] = defaultdict(list)
    for r in eval_rows:
        by_st[(r["scheme"], r["transform"])].append(r["verified"])

    headline: Dict = {
        "total_svgs": len(manifest["items"]),
        "total_eval_rows": len(eval_rows),
        "clean_sanity_check": {
            "n_clean": len(manifest["items"]),
            "false_accepts": clean_sanity_fa,
            "rule_of_three_upper_95pct": round(3.0 / max(len(manifest["items"]), 1), 5),
        },
        "wrong_key_check": {
            "n_tested": wrong_key_tested,
            "false_accepts": wrong_key_fa,
            "rule_of_three_upper_95pct": round(3.0 / max(wrong_key_tested, 1), 5),
        },
        "recovery_pct": {
            scheme: {
                t_id: round(100.0 * float(np.mean(by_st[(scheme, t_id)])), 2) if by_st[(scheme, t_id)] else 0.0
                for t_id in CORE_TRANSFORMS
            }
            for scheme in ("svgwm", "B0", "B1", "B4")
        },
        "fpr_validation": fpr_summary,
        "steganalysis_rq8": steg_summary,
    }

    (RESULTS_DIR / "benchmark_summary.json").write_text(json.dumps(headline, indent=2), encoding="utf-8")
    print("Saved benchmark_summary.json! Recovery summary (svgwm vs B0 vs B1 vs B4):")
    for t_id in CORE_TRANSFORMS:
        print(
            f"  {t_id:18s} | svgwm={headline['recovery_pct']['svgwm'][t_id]:6.2f}% "
            f"| B0={headline['recovery_pct']['B0'][t_id]:6.2f}% "
            f"| B1={headline['recovery_pct']['B1'][t_id]:6.2f}% "
            f"| B4={headline['recovery_pct']['B4'][t_id]:6.2f}%"
        )
    return headline


def _write_csv(path: Path, rows: List[Dict]) -> None:
    if not rows:
        return
    keys = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    run_benchmark()
