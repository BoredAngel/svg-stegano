"""Phase 1 QIM-SVGO Spike: verify 0% BER precision-aligned cosets & simulated convergence on 30 real SVGs."""

from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path
from typing import Dict, List

from svgwm.anchors import extract_stable_anchors
from svgwm.config import WatermarkConfig
from svgwm.qim import qim_embed_scalar, qim_extract_scalar, svgo_strong_round_scalar
from svgwm.serializer import serialize_modified_svg
from svgwm.svg_canonical import parse_canonical_svg

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "datasets" / "manifest.json"
SVGO_WORKER = ROOT / "tools" / "svgo" / "run_svgo.mjs"


def _run_svgo_batch(items: List[Dict]) -> Dict[int, str]:
    proc = subprocess.Popen(
        ["node", str(SVGO_WORKER)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    payload = "\n".join(json.dumps(req) for req in items) + "\n"
    out, err = proc.communicate(payload, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"SVGO worker failed: {err}")
    results: Dict[int, str] = {}
    for line in out.splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if not r.get("ok"):
            raise RuntimeError(f"SVGO item {r.get('id')} error: {r.get('error')}")
        results[r["id"]] = r["svg"]
    return results


def run_spike() -> Dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    cfg = WatermarkConfig()
    rng = random.Random(42)

    # Pick up to 10 eligible icons (N >= 10) from each of the 3 icon libraries = 30 icons
    chosen = []
    per_lib = {"bootstrap_icons": 0, "heroicons": 0, "material_symbols": 0}
    for item in manifest["items"]:
        lib = item["library"]
        if lib not in per_lib or per_lib[lib] >= 10:
            continue
        raw = (ROOT / item["rel_path"]).read_bytes()
        try:
            canon = parse_canonical_svg(raw)
            params = cfg.resolve(canon.viewbox.scale, canon.all_carrier_coords())
            ext = extract_stable_anchors(canon, params, cfg)
        except Exception:
            continue
        if len(ext.anchors) >= 10:
            chosen.append((item, raw, canon, params, ext))
            per_lib[lib] += 1

    print(f"Spike selected {len(chosen)} eligible icons: {per_lib}")

    # Embed random bits with precision-aligned QIM and check simulated convergence + real SVGO p3 & aggressive
    reqs = []
    meta = []
    req_id = 0
    sim_converged = 0

    for item, raw, canon, params, ext in chosen:
        anchors = ext.anchors
        n = len(anchors)
        bits = [rng.randint(0, 1) for _ in range(2 * n)]
        dithers = [rng.randint(0, 2 * params.m - 1) for _ in range(2 * n)]

        new_coords = []
        for idx, a in enumerate(anchors):
            nx = qim_embed_scalar(a.x, bits[2 * idx], dithers[2 * idx], params.grid_unit, params.m, params.precision)
            ny = qim_embed_scalar(
                a.y, bits[2 * idx + 1], dithers[2 * idx + 1], params.grid_unit, params.m, params.precision
            )
            new_coords.append((nx, ny))

        wm_bytes, sstats = serialize_modified_svg(canon, anchors, new_coords, params)
        # Simulated strongRound check (verify 0 rounding error on embedded coordinates!)
        max_sr_err = 0.0
        for nx, ny in new_coords:
            max_sr_err = max(
                max_sr_err,
                abs(svgo_strong_round_scalar(nx, params.precision) - nx),
                abs(svgo_strong_round_scalar(ny, params.precision) - ny),
            )

        # Re-extract directly to check anchor-set preservation before SVGO
        canon_wm = parse_canonical_svg(wm_bytes)
        ext_wm = extract_stable_anchors(canon_wm, params, cfg)
        if abs(len(ext_wm.anchors) - n) <= 1:
            sim_converged += 1

        wm_str = wm_bytes.decode("utf-8")
        r_p3 = req_id
        reqs.append({"id": r_p3, "tool": "svgo", "mode": "svgo_p3", "svg": wm_str})
        req_id += 1
        r_agg = req_id
        reqs.append({"id": r_agg, "tool": "svgo", "mode": "svgo_aggressive", "svg": wm_str})
        req_id += 1

        meta.append((item, params, n, bits, dithers, r_p3, r_agg, max_sr_err, len(ext_wm.anchors)))

    svgo_out = _run_svgo_batch(reqs)

    summary = {"total": len(meta), "sim_converged_delta1": sim_converged, "modes": {}}
    for mode_name, idx_pos in [("svgo_p3", 5), ("svgo_aggressive", 6)]:
        exact_n = 0
        within_d1 = 0
        bit_errors = 0
        bit_total = 0
        max_sr = 0.0
        for row in meta:
            item, params, n, bits, dithers, r_p3, r_agg, max_sr_err, _ = row
            max_sr = max(max_sr, max_sr_err)
            opt_svg = svgo_out[row[idx_pos]]
            c_opt = parse_canonical_svg(opt_svg)
            e_opt = extract_stable_anchors(c_opt, params, cfg)
            n_hat = len(e_opt.anchors)
            if abs(n_hat - n) <= 1:
                within_d1 += 1
            if n_hat == n:
                exact_n += 1
                for i, a in enumerate(e_opt.anchors):
                    bx, _ = qim_extract_scalar(a.x, dithers[2 * i], params.grid_unit, params.m)
                    by, _ = qim_extract_scalar(a.y, dithers[2 * i + 1], params.grid_unit, params.m)
                    bit_errors += int(bx != bits[2 * i]) + int(by != bits[2 * i + 1])
                    bit_total += 2
        summary["modes"][mode_name] = {
            "exact_n_match": exact_n,
            "exact_n_pct": round(100.0 * exact_n / max(len(meta), 1), 2),
            "within_delta1_pct": round(100.0 * within_d1 / max(len(meta), 1), 2),
            "surviving_anchor_ber": round(bit_errors / max(bit_total, 1), 6),
            "bits_checked": bit_total,
            "max_sim_stronground_err": max_sr,
        }

    out_path = ROOT / "results" / "spike_qim_svgo.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_spike()
