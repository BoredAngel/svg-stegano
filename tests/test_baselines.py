"""Unit tests for baselines B0 (distortion-matched naive QIM), B1 (LSB), and B4 (data-* control)."""

from __future__ import annotations

import json
from pathlib import Path

from experiments.optimizers import NodeOptimizerWorker, apply_transform
from svgwm.baselines import embed_b0, embed_b1, embed_b4, verify_b0, verify_b1, verify_b4
from svgwm.config import WatermarkConfig

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "datasets" / "manifest.json"


def _get_sample_svg() -> bytes:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for item in manifest["items"]:
        if item["library"] == "bootstrap_icons":
            raw = (ROOT / item["rel_path"]).read_bytes()
            res = embed_b0(raw, b"\xaa" * 32, owner_id=17)
            if res.status == "OK":
                return raw
    raise RuntimeError("No eligible bootstrap icon found")


def test_baselines_unattacked_and_expected_failures():
    raw = _get_sample_svg()
    key = b"\xaa" * 32
    cfg = WatermarkConfig()

    # B0 unattacked -> pass
    r0 = embed_b0(raw, key, owner_id=17, config=cfg)
    assert r0.status == "OK" and r0.svg_bytes is not None
    v0 = verify_b0(r0.svg_bytes, key, candidate_owner_ids=[17], config=cfg, expected_bits=r0.embedded_bits)
    assert v0.verified is True and v0.raw_ber == 0.0

    # B1 unattacked -> pass; SVGO aggressive (p=2) -> collapses!
    r1 = embed_b1(raw, key, owner_id=17, config=cfg)
    assert r1.status == "OK" and r1.svg_bytes is not None
    v1 = verify_b1(r1.svg_bytes, key, candidate_owner_ids=[17], config=cfg, expected_bits=r1.embedded_bits)
    assert v1.verified is True and v1.raw_ber == 0.0

    # B4 unattacked & svgo_p3 -> pass; svgo_strip_data -> 100% destroyed!
    r4 = embed_b4(raw, key, owner_id=17, icon_id=5, config=cfg)
    assert r4.status == "OK" and r4.svg_bytes is not None
    assert verify_b4(r4.svg_bytes, key).verified is True

    with NodeOptimizerWorker() as nw:
        b1_opt = apply_transform(r1.svg_bytes.decode("utf-8"), "svgo_aggressive", nw)
        v1_opt = verify_b1(b1_opt, key, candidate_owner_ids=[17], config=cfg)
        assert v1_opt.verified is False

        b4_p3 = apply_transform(r4.svg_bytes.decode("utf-8"), "svgo_p3", nw)
        assert verify_b4(b4_p3, key).verified is True

        b4_strip = apply_transform(r4.svg_bytes.decode("utf-8"), "svgo_strip_data", nw)
        assert verify_b4(b4_strip, key).verified is False
