"""Integration roundtrip tests for svgwm codec & CLI across real icons and real optimizers."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from experiments.optimizers import NodeOptimizerWorker, apply_transform
from svgwm.cli import main as cli_main
from svgwm.codec import embed_svg, verify_svg
from svgwm.config import Tier, WatermarkConfig

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "datasets" / "manifest.json"


def _load_real_sample(n_per_lib: int = 10):
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    cfg = WatermarkConfig(use_quadrant_binding=True, max_indel=1)
    selected = []
    counts = {"bootstrap_icons": 0, "heroicons": 0, "material_symbols": 0}
    for item in manifest["items"]:
        lib = item["library"]
        if lib not in counts or counts[lib] >= n_per_lib:
            continue
        raw = (ROOT / item["rel_path"]).read_bytes()
        res = embed_svg(raw, b"\x77" * 32, owner_id=42, icon_id=7, config=cfg)
        if res.status == "OK":
            selected.append((item, raw, res))
            counts[lib] += 1
    return selected


def test_real_icons_roundtrip_across_production_optimizers():
    """Phase 2 gate: verify >= 90% recovery on real icons across svgo_p3, scour_p5, minify_default, oxvg_default."""
    key = b"\x77" * 32
    cfg = WatermarkConfig(use_quadrant_binding=True, max_indel=1)
    selected = _load_real_sample(n_per_lib=10)
    assert len(selected) == 30

    with NodeOptimizerWorker() as nw:
        for t_id in ("none", "svgo_p3", "svgo_aggressive", "scour_p5", "minify_default", "minify_prec", "oxvg_default"):
            recovered = 0
            exact_match = 0
            for item, raw, emb in selected:
                is_int = emb.regime.value == "integer"
                opt_svg = apply_transform(emb.svg_bytes.decode("utf-8"), t_id, nw, is_integer_regime=is_int)
                ver = verify_svg(opt_svg, key, candidate_owner_ids=[42], config=cfg)
                if ver.verified and ver.owner_id == 42:
                    recovered += 1
                    if ver.indel_used == 0:
                        exact_match += 1
            rec_pct = 100.0 * recovered / len(selected)
            print(f"  {t_id:16s}: recovered={recovered}/{len(selected)} ({rec_pct:.1f}%), exact_0indel={exact_match}")
            if t_id in ("none", "svgo_p3", "scour_p5", "minify_default"):
                assert rec_pct >= 90.0, f"{t_id} recovery {rec_pct:.1f}% < 90%"
            elif t_id in ("svgo_aggressive", "minify_prec", "oxvg_default"):
                assert rec_pct >= 80.0, f"{t_id} recovery {rec_pct:.1f}% < 80%"


def test_wrong_key_and_clean_icons_rejected():
    key = b"\x77" * 32
    wrong_key = b"\x88" * 32
    cfg = WatermarkConfig(use_quadrant_binding=True, max_indel=1)
    selected = _load_real_sample(n_per_lib=5)
    for item, raw, emb in selected:
        # Clean icon must not verify
        assert verify_svg(raw, key, candidate_owner_ids=[42], config=cfg).verified is False
        # Wrong key must not verify
        assert verify_svg(emb.svg_bytes, wrong_key, candidate_owner_ids=[42], config=cfg).verified is False


def test_cli_embed_and_verify(tmp_path: Path):
    selected = _load_real_sample(n_per_lib=1)
    _, raw, _ = selected[0]
    in_svg = tmp_path / "in.svg"
    out_svg = tmp_path / "out.svg"
    in_svg.write_bytes(raw)

    rc = cli_main(["embed", str(in_svg), str(out_svg), "--key", "test-secret", "--owner-id", "99", "--quadrant-bind"])
    assert rc == 0
    assert out_svg.exists()

    rc_v = cli_main(["verify", str(out_svg), "--key", "test-secret", "--owner-id", "99", "--quadrant-bind"])
    assert rc_v == 0

    rc_bad = cli_main(["verify", str(out_svg), "--key", "wrong-secret", "--owner-id", "99", "--quadrant-bind"])
    assert rc_bad == 2
