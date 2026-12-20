"""Phase 1 RQ7 Corpus Profiler: guarded-filter anchor counts, tiers, and icon_bind collision stats."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

import numpy as np

from svgwm.anchors import extract_stable_anchors
from svgwm.binding import compute_curve_binding
from svgwm.config import Tier, WatermarkConfig
from svgwm.svg_canonical import parse_canonical_svg

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "datasets" / "manifest.json"
RESULTS_DIR = ROOT / "results"


def _native_decimal_precision(coords: List[float]) -> int:
    max_dec = 0
    for c in coords:
        s = f"{c:.6f}".rstrip("0").rstrip(".")
        if "." in s:
            max_dec = max(max_dec, len(s.split(".", 1)[1]))
    return max_dec


def profile_corpus() -> Dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    cfg = WatermarkConfig()

    rows = []
    bind6_counts: Counter[str] = Counter()
    bind9_counts: Counter[str] = Counter()
    edge6_gt2 = 0
    edge9_gt2 = 0
    parse_errors = 0

    for item in manifest["items"]:
        svg_path = ROOT / item["rel_path"]
        raw = svg_path.read_bytes()
        try:
            canon = parse_canonical_svg(raw)
            coords = canon.all_carrier_coords()
            params = cfg.resolve(canon.viewbox.scale, coords)
            ext = extract_stable_anchors(canon, params, cfg)
            b6 = compute_curve_binding(canon, use_quadrant_histogram=False)
            b9 = compute_curve_binding(canon, use_quadrant_histogram=True)
        except Exception as exc:
            parse_errors += 1
            rows.append(
                {
                    "id": item["id"],
                    "library": item["library"],
                    "error": str(exc),
                }
            )
            continue

        n_stable = len(ext.anchors)
        tier = cfg.tier_for_anchors(n_stable)
        b6_hex = b6.icon_bind.hex()
        b9_hex = b9.icon_bind.hex()
        bind6_counts[b6_hex] += 1
        bind9_counts[b9_hex] += 1
        if b6.n_edge_features > 2:
            edge6_gt2 += 1
        if b9.n_edge_features > 2:
            edge9_gt2 += 1

        rows.append(
            {
                "id": item["id"],
                "library": item["library"],
                "bytes": len(raw),
                "viewbox_scale": canon.viewbox.scale,
                "regime": params.regime.value,
                "native_max_dec": _native_decimal_precision(coords),
                "raw_vertices": ext.total_raw_vertices,
                "stable_anchors": n_stable,
                "flagged_near_thresh": len(ext.flagged_indices),
                "tier": tier.value,
                "bind6_hex": b6_hex,
                "bind6_n_edge": b6.n_edge_features,
                "bind9_hex": b9_hex,
                "bind9_n_edge": b9.n_edge_features,
                "error": "",
            }
        )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = RESULTS_DIR / "corpus_profile.csv"
    fieldnames = [
        "id", "library", "bytes", "viewbox_scale", "regime", "native_max_dec",
        "raw_vertices", "stable_anchors", "flagged_near_thresh", "tier",
        "bind6_hex", "bind6_n_edge", "bind9_hex", "bind9_n_edge", "error",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})

    # Aggregate summary per library
    by_lib: Dict[str, List[Dict]] = defaultdict(list)
    valid_rows = [r for r in rows if not r.get("error")]
    for r in valid_rows:
        by_lib[r["library"]].append(r)

    summary: Dict = {
        "total_items": len(rows),
        "valid_items": len(valid_rows),
        "parse_errors": parse_errors,
        "libraries": {},
        "icon_bind_6scalar": _collision_stats(bind6_counts, len(valid_rows), edge6_gt2),
        "icon_bind_9scalar_quad": _collision_stats(bind9_counts, len(valid_rows), edge9_gt2),
    }

    for lib, lrows in by_lib.items():
        ns = np.array([r["stable_anchors"] for r in lrows], dtype=float)
        raws = np.array([r["raw_vertices"] for r in lrows], dtype=float)
        t_counts = Counter(r["tier"] for r in lrows)
        n_tot = len(lrows)
        summary["libraries"][lib] = {
            "count": n_tot,
            "regime_counts": dict(Counter(r["regime"] for r in lrows)),
            "raw_vertices_mean": float(np.mean(raws)),
            "raw_vertices_median": float(np.median(raws)),
            "stable_mean": float(np.mean(ns)),
            "stable_median": float(np.median(ns)),
            "stable_iqr": [float(np.percentile(ns, 25)), float(np.percentile(ns, 75))],
            "pct_n_ge_10": float(100.0 * np.mean(ns >= 10)),
            "pct_n_ge_30": float(100.0 * np.mean(ns >= 30)),
            "pct_n_ge_64": float(100.0 * np.mean(ns >= 64)),
            "tiers": {t.value: t_counts.get(t.value, 0) for t in Tier},
        }

    # Go/No-Go Check Evaluation
    reg_a = [r for r in valid_rows if r["library"] in ("bootstrap_icons", "heroicons")]
    reg_b = [r for r in valid_rows if r["library"] == "material_symbols"]
    logos = [r for r in valid_rows if r["library"] == "logos_simple_icons"]

    reg_a_ge10 = 100.0 * np.mean([r["stable_anchors"] >= 10 for r in reg_a]) if reg_a else 0.0
    reg_a_ge30 = 100.0 * np.mean([r["stable_anchors"] >= 30 for r in reg_a]) if reg_a else 0.0
    reg_b_ge10 = 100.0 * np.mean([r["stable_anchors"] >= 10 for r in reg_b]) if reg_b else 0.0
    reg_b_ge30 = 100.0 * np.mean([r["stable_anchors"] >= 30 for r in reg_b]) if reg_b else 0.0
    logo_ge64 = 100.0 * np.mean([r["stable_anchors"] >= 64 for r in logos]) if logos else 0.0

    b6_s = summary["icon_bind_6scalar"]
    upgrade_quad = (b6_s["distinct_pct"] < 90.0) or (b6_s["max_bin_occupancy"] >= 3)

    summary["go_no_go"] = {
        "regime_a_pct_ge_10": float(reg_a_ge10),
        "regime_a_pct_ge_30": float(reg_a_ge30),
        "regime_a_keep_tier1": bool(reg_a_ge30 >= 50.0),
        "regime_a_viable": bool(reg_a_ge10 >= 60.0),
        "regime_b_pct_ge_10": float(reg_b_ge10),
        "regime_b_pct_ge_30": float(reg_b_ge30),
        "regime_b_pass": bool(reg_b_ge10 >= 70.0 and reg_b_ge30 >= 40.0),
        "logos_pct_ge_64": float(logo_ge64),
        "logos_pass": bool(logo_ge64 >= 80.0),
        "upgrade_icon_bind_to_quadrant": bool(upgrade_quad),
    }

    json_path = RESULTS_DIR / "corpus_profile_summary.json"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


def _collision_stats(counts: Counter[str], n_total: int, n_edge_gt2: int) -> Dict:
    distinct = len(counts)
    max_occ = max(counts.values()) if counts else 0
    total_pairs = n_total * (n_total - 1) // 2
    colliding_pairs = sum(c * (c - 1) // 2 for c in counts.values())
    bins_ge2 = sum(1 for c in counts.values() if c >= 2)
    items_in_colliding_bins = sum(c for c in counts.values() if c >= 2)
    return {
        "distinct_values": distinct,
        "distinct_pct": round(100.0 * distinct / max(n_total, 1), 2),
        "max_bin_occupancy": max_occ,
        "bins_with_collision": bins_ge2,
        "items_in_colliding_bins": items_in_colliding_bins,
        "pairwise_collision_rate": round(colliding_pairs / max(total_pairs, 1), 6),
        "pct_edge_features_gt2": round(100.0 * n_edge_gt2 / max(n_total, 1), 2),
    }


if __name__ == "__main__":
    profile_corpus()
