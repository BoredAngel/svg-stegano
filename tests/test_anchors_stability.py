"""Tests for symmetric strict anchor filter, negative viewBox, shape-outline G_curve, and indel recovery."""

from __future__ import annotations

import math

from svgwm.anchors import extract_stable_anchors, order_anchors_spatial
from svgwm.binding import compute_curve_binding
from svgwm.codec import embed_svg, verify_svg
from svgwm.config import Regime, Tier, WatermarkConfig
from svgwm.svg_canonical import parse_canonical_svg


def _make_star_svg(n_points: int, vb: str = "0 0 24 24", scale: float = 24.0, y0: float = 0.0) -> bytes:
    """Create a sawtooth/gear polygon with 2*n_points corners well inside [35, 130] turning angles."""
    cx = scale * 0.5
    cy = y0 + scale * 0.5
    r_out = scale * 0.44
    r_in = scale * 0.34
    pts = []
    for i in range(2 * n_points):
        r = r_out if i % 2 == 0 else r_in
        ang = 2.0 * math.pi * i / (2 * n_points)
        x = round(cx + r * math.cos(ang), 2 if scale < 128 else 0)
        y = round(cy + r * math.sin(ang), 2 if scale < 128 else 0)
        if scale >= 128:
            pts.append(f"{int(x)} {int(y)}")
        else:
            pts.append(f"{x} {y}")
    d = "M" + pts[0] + "".join(f"L{p}" for p in pts[1:]) + "Z"
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}"><path d="{d}" fill="#000"/></svg>'.encode()


def test_negative_viewbox_material_symbols_regime_b():
    svg = _make_star_svg(18, vb="0 -960 960 960", scale=960.0, y0=-960.0)
    key = b"\x44" * 32
    cfg = WatermarkConfig()
    res = embed_svg(svg, key, owner_id=123, config=cfg)
    assert res.status == "OK"
    assert res.regime == Regime.INTEGER
    assert res.tier == Tier.TIER1
    assert res.n_anchors_final == 36
    # Verify serialized coordinates are strictly integers (no decimals!)
    text = res.svg_bytes.decode("utf-8")
    assert "." not in text.split('d="', 1)[1].split('"', 1)[0]

    ver = verify_svg(res.svg_bytes, key, config=cfg)
    assert ver.verified is True
    assert ver.tier == Tier.TIER1
    assert ver.owner_id == 123
    assert ver.indel_used == 0


def test_g_curve_invariant_to_shape_to_path():
    svg_rect = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8" fill="#000"/><rect x="2" y="2" width="4" height="4" fill="#000"/></svg>'
    svg_path = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8" fill="#000"/><path d="M2 2L6 2L6 6L2 6Z" fill="#000"/></svg>'
    b1 = compute_curve_binding(parse_canonical_svg(svg_rect))
    b2 = compute_curve_binding(parse_canonical_svg(svg_path))
    assert b1.icon_bind == b2.icon_bind


def test_single_deletion_and_single_insertion_recovery():
    """Verify delta=1 indel search recovers Tier 1 watermark after dropping 1 vertex or inserting 1 corner."""
    svg = _make_star_svg(18, vb="0 0 24 24", scale=24.0)  # 36 anchors -> Tier 1
    key = b"\x55" * 32
    cfg = WatermarkConfig(max_indel=1)
    res = embed_svg(svg, key, owner_id=321, config=cfg)
    assert res.status == "OK" and res.tier == Tier.TIER1

    # Simulate 1-deletion: remove 1 vertex from the embedded path
    from lxml import etree

    root = etree.fromstring(res.svg_bytes)
    path_el = root.find(".//{http://www.w3.org/2000/svg}path")
    d = path_el.get("d")
    tokens = d.replace("Z", "").split("L")
    # Drop the 5th L-vertex (simulating optimizer deleting 1 anchor)
    d_del = tokens[0] + "L" + "L".join(tokens[1:5] + tokens[6:]) + "Z"
    path_el.set("d", d_del)
    svg_del = etree.tostring(root)

    # delta=0 must FAIL; delta=1 must RECOVER via erasure-injected hypothesis search!
    ver0 = verify_svg(svg_del, key, config=WatermarkConfig(max_indel=0))
    assert ver0.verified is False

    ver1 = verify_svg(svg_del, key, config=WatermarkConfig(max_indel=1))
    assert ver1.verified is True
    assert ver1.owner_id == 321
    assert ver1.indel_used == 1

    # Simulate 1-insertion: add a small corner notch on one edge (adds 1 anchor without shifting G_curve)
    root2 = etree.fromstring(res.svg_bytes)
    p2 = root2.find(".//{http://www.w3.org/2000/svg}path")
    t2 = p2.get("d").replace("Z", "").split("L")
    # Parse endpoints of segment 3->4 and offset midpoint slightly outward by 0.65 vb
    x3, y3 = [float(v) for v in t2[3].strip().split()]
    x4, y4 = [float(v) for v in t2[4].strip().split()]
    mx, my = (x3 + x4) * 0.5, (y3 + y4) * 0.5
    vx, vy = mx - 12.0, my - 12.0
    vm = math.hypot(vx, vy)
    nx, ny = round(mx + 0.65 * vx / vm, 2), round(my + 0.65 * vy / vm, 2)
    d_ins = t2[0] + "L" + "L".join(t2[1:4] + [f"{nx} {ny}"] + t2[4:]) + "Z"
    p2.set("d", d_ins)
    svg_ins = etree.tostring(root2)
    ver_ins = verify_svg(svg_ins, key, config=WatermarkConfig(max_indel=1))
    assert ver_ins.verified is True
    assert ver_ins.owner_id == 321
    assert ver_ins.indel_used == -1
