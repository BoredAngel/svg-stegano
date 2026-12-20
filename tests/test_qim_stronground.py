"""Verify precision-aligned QIM cosets incur 0.0 SVGO strongRound error and 0% BER inside noise margin."""

from __future__ import annotations

import random

from svgwm.qim import qim_embed_scalar, qim_extract_scalar, svgo_strong_round_scalar


def test_stronground_known_snapping_behavior():
    # At p=2, error=0.01: 0.0094 has toFixed(|0.0 - 0.0094|, 3) = 0.009 < 0.01 -> snaps to 0.0
    assert svgo_strong_round_scalar(0.0094, 2) == 0.0
    # At p=0, plain Math.round
    assert svgo_strong_round_scalar(12.4, 0) == 12.0
    assert svgo_strong_round_scalar(12.5, 0) == 13.0


def test_precision_aligned_cosets_zero_stronground_error_and_zero_rel_drift():
    rng = random.Random(42)
    for p, m in [(2, 3), (3, 3), (0, 2)]:
        u = 10.0 ** (-p) if p > 0 else 1.0
        delta_vb = 2 * m * u
        prev_w = 0.0
        for _ in range(500):
            c = rng.uniform(-960.0, 960.0) if p == 0 else rng.uniform(0.0, 24.0)
            bit = rng.randint(0, 1)
            r_k = rng.randint(0, 2 * m - 1)
            c_w = qim_embed_scalar(c, bit, r_k, u, m, p)

            # Max 1D distortion <= Delta_vb / 2
            assert abs(c_w - c) <= (delta_vb / 2.0) + 1e-9

            # Exact 0.0 error under SVGO strongRound
            sr = svgo_strong_round_scalar(c_w, p)
            assert abs(sr - c_w) <= 1e-12, f"Non-zero strongRound error at p={p}: {c_w} -> {sr}"

            # Relative difference between consecutive grid-aligned coords ALSO has 0.0 strongRound error!
            rel = c_w - prev_w
            sr_rel = svgo_strong_round_scalar(rel, p)
            assert abs(sr_rel - rel) <= 1e-11, f"Rel drift at p={p}: {rel} -> {sr_rel}"
            prev_w = c_w

            # Deterministic recovery under worst-case noise < Delta_vb / 4
            noise = rng.uniform(-0.95 * delta_vb / 4.0, 0.95 * delta_vb / 4.0)
            b_hat, margin = qim_extract_scalar(c_w + noise, r_k, u, m)
            assert b_hat == bit
            assert (margin >= 0) == (bit == 0)
