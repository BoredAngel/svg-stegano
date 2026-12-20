"""Unit & security tests for HKDF, truncated MAC, and colliding vs. non-colliding residue constancy."""

from __future__ import annotations

import math
from collections import Counter

from scipy.stats import chisquare

from svgwm.binding import compute_curve_binding
from svgwm.codec import embed_svg, verify_svg
from svgwm.config import WatermarkConfig
from svgwm.crypto import (
    compute_tier0_bits,
    compute_tier1_mac,
    compute_tier2_mac,
    derive_dithers,
    derive_permutation,
    derive_subkeys,
)
from svgwm.svg_canonical import parse_canonical_svg


def _make_gear_svg(n_teeth: int, r_out: float, r_in: float, cx: float = 12.0, cy: float = 12.0, rot_deg: float = 0.0, fill: str = "#000") -> bytes:
    """Create a zig-zag / gear polygon with 2*n_teeth corners having ~75-115 deg turning angles."""
    pts = []
    for i in range(2 * n_teeth):
        r = r_out if i % 2 == 0 else r_in
        ang = math.radians(rot_deg + (360.0 * i / (2 * n_teeth)))
        x = round(cx + r * math.cos(ang), 2)
        y = round(cy + r * math.sin(ang), 2)
        pts.append(f"{x} {y}")
    d = "M" + pts[0] + "".join(f"L{p}" for p in pts[1:]) + "Z"
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{d}" fill="{fill}"/></svg>'.encode()


def test_hkdf_and_mac_domain_separation():
    key = b"\x11" * 32
    b1 = b"\xaa" * 16
    b2 = b"\xbb" * 16
    sk1 = derive_subkeys(key, b1)
    sk2 = derive_subkeys(key, b2)

    assert sk1.k_perm != sk2.k_perm
    assert sk1.k_dither != sk2.k_dither
    assert sk1.k_zero != sk2.k_zero
    assert sk1.k_mac == sk2.k_mac  # MAC key is master-derived; icon_bind enters MAC message

    # MAC binds to icon_bind and owner_id
    m1 = compute_tier1_mac(sk1.k_mac, 42, b1)
    m2 = compute_tier1_mac(sk1.k_mac, 42, b2)
    m3 = compute_tier1_mac(sk1.k_mac, 43, b1)
    assert m1 != m2
    assert m1 != m3

    # Tier 2 binds to icon_id too
    t2_a = compute_tier2_mac(sk1.k_mac, 42, 1, b1)
    t2_b = compute_tier2_mac(sk1.k_mac, 42, 2, b1)
    assert t2_a != t2_b


def test_permutation_and_dither_determinism():
    sk = derive_subkeys(b"\x22" * 32, b"\x01" * 16)
    p1 = derive_permutation(sk.k_perm, 35)
    p2 = derive_permutation(sk.k_perm, 35)
    assert p1 == p2
    assert sorted(p1) == list(range(35))
    assert p1 != list(range(35))

    d = derive_dithers(sk.k_dither, 100, 6)
    assert all(0 <= x < 6 for x in d)
    assert len(set(d)) == 6


def test_residue_constancy_non_colliding_vs_colliding_icons():
    """Security test (§6.3):
    (a) Distinct non-colliding icons of the same owner produce near-uniform per-slot residues mod 2m.
    (b) Colliding icons sharing the same icon_bind bin leak 100% constant per-slot residues mod 2m
        (matching the documented §4.6 keyless-binding limitation).
    """
    key = b"\x33" * 32
    cfg = WatermarkConfig(decimal_precision=2, decimal_m=3, max_indel=1)
    mod_2m = 2 * cfg.decimal_m  # 6
    owner_id = 77

    # (a) 24 geometrically distinct non-colliding icons (deduplicated by icon_bind)
    seen_binds = set()
    slot_residues_distinct = []
    for idx in range(40):
        r_out = 4.5 + 0.18 * idx
        r_in = r_out * (0.55 + 0.01 * (idx % 12))
        cx = 7.0 + (idx % 7) * 1.6
        cy = 7.0 + ((idx // 7) % 6) * 1.8
        svg = _make_gear_svg(7 + (idx % 4), r_out=r_out, r_in=r_in, cx=cx, cy=cy, rot_deg=idx * 11.0)
        res = embed_svg(svg, key, owner_id=owner_id, config=cfg)
        if res.status != "OK" or res.svg_bytes is None or res.icon_bind in seen_binds:
            continue
        seen_binds.add(res.icon_bind)

        c_wm = parse_canonical_svg(res.svg_bytes)
        from svgwm.anchors import extract_stable_anchors

        ext = extract_stable_anchors(c_wm, res.params, cfg)
        residues = [int(round(a.x / res.params.grid_unit)) % mod_2m for a in ext.anchors[:10]]
        slot_residues_distinct.append(residues)
        if len(slot_residues_distinct) >= 20:
            break

    assert len(seen_binds) >= 20

    # Across distinct icons, slot-0 residues must NOT be constant; distribution across all slots ~ uniform
    all_distinct_res = [r for row in slot_residues_distinct for r in row]
    counts = [all_distinct_res.count(v) for v in range(mod_2m)]
    chi2_stat, p_val = chisquare(counts)
    assert len(set(row[0] for row in slot_residues_distinct)) >= 3
    assert p_val > 0.01, f"Non-colliding residues unexpectedly non-uniform: counts={counts}, p={p_val}"

    # (b) Explicitly colliding icons (identical geometry / same icon_bind bin, differing only in fill color)
    colliding_residues = []
    colliding_binds = set()
    for fill in ("#000", "#111", "#222", "#333"):
        svg = _make_gear_svg(7, r_out=8.5, r_in=5.8, cx=12.0, cy=12.0, fill=fill)
        res = embed_svg(svg, key, owner_id=owner_id, config=cfg)
        assert res.status == "OK" and res.svg_bytes is not None
        colliding_binds.add(res.icon_bind)
        c_wm = parse_canonical_svg(res.svg_bytes)
        from svgwm.anchors import extract_stable_anchors

        ext = extract_stable_anchors(c_wm, res.params, cfg)
        residues = [int(round(a.x / res.params.grid_unit)) % mod_2m for a in ext.anchors[:10]]
        colliding_residues.append(residues)

    # All 4 icons collide in the exact same icon_bind bin -> 100% identical residues mod 2m!
    assert len(colliding_binds) == 1
    assert all(r == colliding_residues[0] for r in colliding_residues[1:])
