"""Phase 3 Ablation Suite:
1. Precision rounding sweep: round_std_p{0..4} & svgo_p{0..4} (svgwm vs B0)
2. Distortion-matched Delta sweep: Regime A {0.02, 0.04, 0.06, 0.08} & Regime B {2, 4, 6, 8}
3. delta=0 (no indel search) ablation across 7 optimizer pipelines
4. Spatial-ordering chaining ablation (none & iso_dom_shuffle)
"""

from __future__ import annotations

import csv
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

import numpy as np

from experiments.optimizers import NodeOptimizerWorker, apply_transform
from svgwm.anchors import extract_stable_anchors
from svgwm.baselines import embed_b0, verify_b0
from svgwm.codec import embed_svg, verify_svg
from svgwm.config import Regime, WatermarkConfig
from svgwm.svg_canonical import parse_canonical_svg

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "datasets" / "manifest.json"
RESULTS_DIR = ROOT / "results"

MASTER_KEY = bytes.fromhex("0123456789abcdef" * 4)
OWNER_ID = 42


def _write_csv(path: Path, rows: List[Dict]) -> None:
    if not rows:
        return
    keys = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def run_ablations() -> Dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    items = manifest["items"]
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    prec_rows: List[Dict] = []
    delta_rows: List[Dict] = []
    d0_rows: List[Dict] = []
    spatial_rows: List[Dict] = []

    cfg_default = WatermarkConfig(use_quadrant_binding=True, max_indel=1)
    cfg_d0 = WatermarkConfig(use_quadrant_binding=True, max_indel=0)
    cfg_spatial = WatermarkConfig(use_quadrant_binding=True, max_indel=1, ordering_mode="spatial")

    prec_transforms = [f"round_std_p{p}" for p in range(5)] + [f"svgo_p{p}" for p in range(5)]
    d0_transforms = ["svgo_p3", "svgo_aggressive", "scour_p5", "scour_p4", "minify_default", "minify_prec", "oxvg_default"]
    delta_transforms = ["svgo_p3", "svgo_aggressive", "scour_p3_agg", "iso_abs_rel_uncomp"]

    with NodeOptimizerWorker() as nw:
        # 1 & 3: Precision sweep + delta=0 ablation (reuse default svgwm & B0 embeddings!)
        print("[Ablation 1/3] Running precision sweep & delta=0 ablation...", flush=True)
        for idx, item in enumerate(items):
            raw_bytes = (ROOT / item["rel_path"]).read_bytes()
            lib = item["library"]

            r_wm = embed_svg(raw_bytes, MASTER_KEY, OWNER_ID, icon_id=idx, config=cfg_default)
            r_b0 = embed_b0(raw_bytes, MASTER_KEY, OWNER_ID, icon_id=idx, config=cfg_default)
            is_int = (r_wm.regime == Regime.INTEGER) if r_wm.regime else (item["expected_regime"] == "integer")
            reg_key = "integer" if is_int else "decimal"

            # Precision sweep
            for scheme, ok_flag, wm_b in [("svgwm", r_wm.status == "OK", r_wm.svg_bytes), ("B0", r_b0.status == "OK", r_b0.svg_bytes)]:
                if not ok_flag or wm_b is None:
                    continue
                wm_s = wm_b.decode("utf-8")
                for t_id in prec_transforms:
                    try:
                        opt_s = apply_transform(wm_s, t_id, nw, is_integer_regime=is_int)
                        if scheme == "svgwm":
                            v = verify_svg(opt_s, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg_default)
                        else:
                            v = verify_b0(opt_s, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg_default)
                        ok = int(bool(v.verified and v.owner_id == OWNER_ID))
                    except Exception:
                        ok = 0
                    prec_rows.append(
                        {"id": item["id"], "library": lib, "regime": reg_key, "scheme": scheme, "transform": t_id, "verified": ok}
                    )

            # delta=0 ablation on svgwm
            if r_wm.status == "OK" and r_wm.svg_bytes is not None:
                wm_s = r_wm.svg_bytes.decode("utf-8")
                for t_id in d0_transforms:
                    try:
                        opt_s = apply_transform(wm_s, t_id, nw, is_integer_regime=is_int)
                        v0 = verify_svg(opt_s, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg_d0)
                        v1 = verify_svg(opt_s, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg_default)
                        ok0 = int(bool(v0.verified and v0.owner_id == OWNER_ID))
                        ok1 = int(bool(v1.verified and v1.owner_id == OWNER_ID))
                    except Exception:
                        ok0 = ok1 = 0
                    d0_rows.append(
                        {
                            "id": item["id"],
                            "library": lib,
                            "regime": reg_key,
                            "transform": t_id,
                            "verified_d0": ok0,
                            "verified_d1": ok1,
                        }
                    )

            # Spatial ordering chaining ablation
            try:
                canon = parse_canonical_svg(raw_bytes)
                params = cfg_spatial.resolve(canon.viewbox.scale, canon.all_carrier_coords())
                ext_sp = extract_stable_anchors(canon, params, cfg_spatial)
                r_sp = embed_svg(raw_bytes, MASTER_KEY, OWNER_ID, icon_id=idx, config=cfg_spatial)
                for t_id in ("none", "iso_dom_shuffle"):
                    if r_sp.status == "OK" and r_sp.svg_bytes is not None:
                        opt_s = apply_transform(r_sp.svg_bytes.decode("utf-8"), t_id, nw, is_integer_regime=is_int, seed=42 + idx)
                        v_sp = verify_svg(opt_s, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg_spatial)
                        ok_sp = int(bool(v_sp.verified and v_sp.owner_id == OWNER_ID))
                    else:
                        ok_sp = -1
                    spatial_rows.append(
                        {
                            "id": item["id"],
                            "library": lib,
                            "regime": reg_key,
                            "n_anchors": len(ext_sp.anchors),
                            "chained": int(ext_sp.spatial_chained),
                            "max_cluster_span_vb": round(ext_sp.spatial_max_cluster_span, 4),
                            "transform": t_id,
                            "verified_spatial": ok_sp,
                        }
                    )
            except Exception:
                pass

        # 2. Distortion-matched Delta sweep: m in {1, 2, 3, 4} -> Regime A {0.02, 0.04, 0.06, 0.08}, Regime B {2, 4, 6, 8}
        print("[Ablation 2/3] Running distortion-matched Delta sweep (svgwm vs B0)...", flush=True)
        for m_val in (1, 2, 3, 4):
            cfg_m = WatermarkConfig(
                use_quadrant_binding=True, max_indel=1, decimal_precision=2, decimal_m=m_val, integer_m=m_val
            )
            for idx, item in enumerate(items):
                raw_bytes = (ROOT / item["rel_path"]).read_bytes()
                lib = item["library"]
                r_wm = embed_svg(raw_bytes, MASTER_KEY, OWNER_ID, icon_id=idx, config=cfg_m)
                r_b0 = embed_b0(raw_bytes, MASTER_KEY, OWNER_ID, icon_id=idx, config=cfg_m)
                is_int = (r_wm.regime == Regime.INTEGER) if r_wm.regime else (item["expected_regime"] == "integer")
                reg_key = "integer" if is_int else "decimal"
                delta_vb = float(2 * m_val) if is_int else round(2 * m_val * 0.01, 3)

                for scheme, ok_flag, wm_b in [("svgwm", r_wm.status == "OK", r_wm.svg_bytes), ("B0", r_b0.status == "OK", r_b0.svg_bytes)]:
                    if not ok_flag or wm_b is None:
                        continue
                    wm_s = wm_b.decode("utf-8")
                    for t_id in delta_transforms:
                        try:
                            opt_s = apply_transform(wm_s, t_id, nw, is_integer_regime=is_int)
                            if scheme == "svgwm":
                                v = verify_svg(opt_s, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg_m)
                            else:
                                v = verify_b0(opt_s, MASTER_KEY, candidate_owner_ids=[OWNER_ID], config=cfg_m)
                            ok = int(bool(v.verified and v.owner_id == OWNER_ID))
                        except Exception:
                            ok = 0
                        delta_rows.append(
                            {
                                "id": item["id"],
                                "library": lib,
                                "regime": reg_key,
                                "m": m_val,
                                "delta_vb": delta_vb,
                                "scheme": scheme,
                                "transform": t_id,
                                "verified": ok,
                            }
                        )

    _write_csv(RESULTS_DIR / "ablation_precision.csv", prec_rows)
    _write_csv(RESULTS_DIR / "ablation_delta_sweep.csv", delta_rows)
    _write_csv(RESULTS_DIR / "ablation_delta0.csv", d0_rows)
    _write_csv(RESULTS_DIR / "ablation_spatial.csv", spatial_rows)

    # Summarize ablations
    d0_sum = {}
    for t_id in d0_transforms:
        sub = [r for r in d0_rows if r["transform"] == t_id]
        d0_sum[t_id] = {
            "d0_pct": round(100.0 * float(np.mean([r["verified_d0"] for r in sub])), 2) if sub else 0.0,
            "d1_pct": round(100.0 * float(np.mean([r["verified_d1"] for r in sub])), 2) if sub else 0.0,
        }

    sp_none = [r for r in spatial_rows if r["transform"] == "none" and r["n_anchors"] >= 10]
    sp_shuf = [r for r in spatial_rows if r["transform"] == "iso_dom_shuffle" and r["verified_spatial"] >= 0]
    sp_sum = {
        "eligible_icons": len(sp_none),
        "chaining_rate_pct": round(100.0 * float(np.mean([r["chained"] for r in sp_none])), 2) if sp_none else 0.0,
        "spatial_none_recovery_pct": round(
            100.0 * float(np.mean([r["verified_spatial"] for r in sp_none if r["verified_spatial"] >= 0])), 2
        )
        if sp_none
        else 0.0,
        "spatial_dom_shuffle_recovery_pct": round(
            100.0 * float(np.mean([r["verified_spatial"] for r in sp_shuf])), 2
        )
        if sp_shuf
        else 0.0,
    }

    summary = {
        "elapsed_sec": round(time.perf_counter() - t0, 1),
        "delta0_vs_delta1": d0_sum,
        "spatial_ablation": sp_sum,
    }
    (RESULTS_DIR / "ablation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return summary


if __name__ == "__main__":
    run_ablations()
