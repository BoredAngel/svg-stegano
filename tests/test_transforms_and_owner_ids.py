"""Regression tests: transforms must not change the rendering; owner IDs must never be truncated."""

from __future__ import annotations

import io
import math

import numpy as np
import pytest
import resvg_py
from PIL import Image

from svgwm.cli import main as cli_main
from svgwm.codec import embed_svg, verify_svg
from svgwm.svg_canonical import flatten_transforms

KEY = b"\x11" * 32


def _star(n: int, cx: float, cy: float, r_out: float, r_in: float) -> str:
    pts = []
    for i in range(2 * n):
        r = r_out if i % 2 == 0 else r_in
        pts.append(f"{round(cx + r * math.cos(math.pi * i / n), 2)} {round(cy + r * math.sin(math.pi * i / n), 2)}")
    return "M" + "L".join(pts) + "Z"


def _svg(body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'


def _render(svg: str) -> np.ndarray:
    png = bytes(resvg_py.svg_to_bytes(svg_string=svg, width=240, height=240))
    return np.array(Image.open(io.BytesIO(png)).convert("RGBA"), dtype=float)


def _changed_pct(a: str, b: str) -> float:
    return float(100.0 * (np.abs(_render(a) - _render(b)).max(axis=2) > 128).mean())


S = _star(18, 6, 6, 5, 4)
BIG = _star(18, 12, 12, 10, 8)
# Cubic corners and an elliptical arc, to exercise curve and arc baking
MIX = "M2 2L20 2C22 6 22 8 20 12A5 3 20 0 1 12 18L8 14Q4 16 2 12L6 9L2 6L5 4Z"

BAKEABLE = {
    "translate": f'<path transform="translate(12 12)" d="{S}"/>',
    "scale": f'<path transform="scale(2)" d="{S}"/>',
    "rotate": f'<path transform="rotate(30 12 12)" d="{BIG}"/>',
    "mirror": f'<path transform="matrix(-1 0 0 1 24 0)" d="{BIG}"/>',
    "nested": f'<g transform="translate(2 2)"><g transform="scale(1.5)"><path d="{S}"/></g></g>',
    "siblings": f'<g transform="translate(12 12)"><path d="{S}"/><circle cx="-2" cy="-2" r="1.5"/>'
    f'<ellipse cx="6" cy="1" rx="2" ry="1"/><rect x="-6" y="4" width="4" height="3" rx="1"/></g>',
    "translated stroke": f'<path transform="translate(12 12)" fill="none" stroke="black" d="{S}"/>',
    "shapes": f'<g transform="rotate(20 12 12)"><path d="{BIG}" fill="none" stroke="black"/>'
    f'<rect x="9" y="9" width="6" height="6"/><polygon points="3,3 6,3 4,6"/><line x1="1" y1="20" x2="8" y2="22" stroke="black"/></g>',
    "arc mirrored": f'<g transform="matrix(-1 0 0 1 24 0)"><path d="{MIX}"/><path d="{BIG}" fill="none" stroke="red"/></g>',
}

UNSUPPORTED = {
    "skew": f'<path transform="skewX(10)" d="{S}"/>',
    "non-uniform scale": f'<path transform="scale(2 1)" d="{S}"/>',
    "scaled stroke": f'<path transform="scale(2)" stroke="black" d="{S}"/>',
    "gradient": f'<defs><linearGradient id="g"><stop stop-color="red"/></linearGradient></defs>'
    f'<path transform="translate(12 12)" fill="url(#g)" d="{S}"/>',
    "clip": f'<g clip-path="url(#c)"><path transform="translate(12 12)" d="{S}"/></g>',
    "text": f'<g transform="translate(1 1)"><path d="{BIG}"/><text>a</text></g>',
    "style element": f'<style>path{{fill:red}}</style><path transform="translate(12 12)" d="{S}"/>',
}


@pytest.mark.parametrize("name", sorted(BAKEABLE))
def test_transformed_input_renders_the_same_and_verifies(name):
    original = _svg(BAKEABLE[name])
    res = embed_svg(original, KEY, owner_id=42)
    assert res.status == "OK", res.status
    out = res.svg_bytes.decode()
    assert "transform=" not in out
    flat = flatten_transforms(original).decode()
    assert _changed_pct(original, flat) < 0.05  # baking alone must be invisible
    assert _changed_pct(flat, out) < 1.0  # watermark displacement, sub-pixel at 24px
    ver = verify_svg(out, KEY, candidate_owner_ids=[42])
    assert ver.verified and ver.owner_id == 42


@pytest.mark.parametrize("name", sorted(UNSUPPORTED))
def test_unbakeable_transform_is_refused(name):
    res = embed_svg(_svg(UNSUPPORTED[name]), KEY, owner_id=42)
    assert res.status == "UNSUPPORTED_TRANSFORM"
    assert res.svg_bytes is None


def test_tier1_refuses_ids_above_12_bits():
    svg = _svg(f'<path d="{BIG}"/>')
    ok = embed_svg(svg, KEY, owner_id=4095)
    assert ok.status == "OK" and verify_svg(ok.svg_bytes, KEY, [4095]).owner_id == 4095
    for owner in (4096, 4138, 65535):
        res = embed_svg(svg, KEY, owner_id=owner)
        assert res.status == "OWNER_ID_OUT_OF_RANGE" and res.svg_bytes is None


@pytest.mark.parametrize("owner", [-1, 65536, 65578])
def test_ids_outside_16_bits_are_rejected(owner):
    svg = _svg(f'<path d="{_star(8, 12, 12, 10, 8)}"/>')
    with pytest.raises(ValueError):
        embed_svg(svg, KEY, owner_id=owner)
    with pytest.raises(ValueError):
        verify_svg(svg, KEY, candidate_owner_ids=[owner])


def test_verify_respects_requested_owner(tmp_path):
    res = embed_svg(_svg(f'<path d="{BIG}"/>'), KEY, owner_id=42)
    assert not verify_svg(res.svg_bytes, KEY, candidate_owner_ids=[7]).verified
    assert verify_svg(res.svg_bytes, KEY).owner_id == 42  # no candidate: report who it is
    path = tmp_path / "a.svg"
    path.write_bytes(res.svg_bytes)
    assert cli_main(["verify", str(path), "--key", "k", "--owner-id", "70000"]) == 1
