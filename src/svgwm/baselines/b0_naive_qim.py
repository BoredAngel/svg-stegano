"""B0: Distortion-Matched Optimizer-Unaware QIM baseline.

Uses identical stable anchors, cryptographic payload/ECC, and matched Delta_vb,
WITHOUT precision-aligned cosets (continuous uniform float dither emitting unaligned floats),
WITHOUT rigid Bezier handle shift, and WITHOUT delta-indel hypothesis search.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from lxml import etree

from ..anchors import Anchor, extract_stable_anchors
from ..binding import compute_curve_binding
from ..config import Regime, ResolvedParams, Tier, WatermarkConfig
from ..crypto import derive_continuous_dithers, derive_permutation, derive_subkeys
from ..payload import (
    decode_verify_tier1_slots,
    decode_verify_tier2_slots,
    encode_tier0_slots,
    encode_tier1_slots,
    encode_tier2_slots,
    verify_tier0_slots,
)
from ..qim import qim_embed_continuous, qim_extract_continuous
from ..svg_canonical import SVG_NS, CanonicalSVG, CanonicalSubpath, flatten_transforms, parse_canonical_svg


@dataclass
class BaselineEmbedResult:
    status: str  # "OK" | "UNWATERMARKABLE"
    svg_bytes: Optional[bytes]
    tier: Tier
    n_anchors: int
    embedded_bits: List[int]
    max_2d_shift_vb: float = 0.0


@dataclass
class BaselineVerifyResult:
    verified: bool
    tier: Optional[Tier] = None
    owner_id: Optional[int] = None
    icon_id: Optional[int] = None
    raw_ber: Optional[float] = None


def _fmt_float_unaligned(v: float) -> str:
    s = f"{v:.5f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _serialize_subpath_unaligned(sp: CanonicalSubpath) -> str:
    fc = _fmt_float_unaligned
    parts = [f"M{fc(sp.start.real)} {fc(sp.start.imag)}"]
    for seg in sp.segments:
        if seg.is_implicit_close:
            continue
        if seg.kind == "L":
            parts.append(f"L{fc(seg.end.real)} {fc(seg.end.imag)}")
        elif seg.kind == "C":
            parts.append(
                f"C{fc(seg.c1.real)} {fc(seg.c1.imag)} {fc(seg.c2.real)} {fc(seg.c2.imag)} {fc(seg.end.real)} {fc(seg.end.imag)}"
            )
        elif seg.kind == "Q":
            parts.append(f"Q{fc(seg.c1.real)} {fc(seg.c1.imag)} {fc(seg.end.real)} {fc(seg.end.imag)}")
        elif seg.kind == "A":
            parts.append(
                f"A{fc(seg.rx)} {fc(seg.ry)} {fc(seg.rotation)} {seg.large_arc} {seg.sweep} {fc(seg.end.real)} {fc(seg.end.imag)}"
            )
    if sp.closed:
        parts.append("Z")
    return "".join(parts)


def _serialize_unaligned(
    canonical: CanonicalSVG, anchors: List[Anchor], new_coords: List[Tuple[float, float]]
) -> Tuple[bytes, float]:
    updates_by_elem: Dict[int, Dict[int, List[Tuple[Anchor, complex]]]] = {}
    max_shift = 0.0
    for a, (nx, ny) in zip(anchors, new_coords):
        d = complex(nx - a.x, ny - a.y)
        max_shift = max(max_shift, abs(d))
        updates_by_elem.setdefault(a.element_idx, {}).setdefault(a.subpath_idx, []).append((a, complex(nx, ny)))

    orig_nodes = list(canonical.root.iter())
    root_copy = copy.deepcopy(canonical.root)
    copy_nodes = list(root_copy.iter())
    node_map = {id(o): c for o, c in zip(orig_nodes, copy_nodes)}

    for el in canonical.elements:
        if el.element_idx not in updates_by_elem:
            continue
        sp_copies = copy.deepcopy(el.subpaths)
        for sp_idx, upd_list in updates_by_elem[el.element_idx].items():
            sp = sp_copies[sp_idx]
            for a, new_pt in upd_list:
                # No rigid Bezier handle shift in optimizer-unaware B0
                if a.vertex_idx == 0:
                    sp.start = new_pt
                if a.in_seg_idx is not None:
                    sp.segments[a.in_seg_idx].end = new_pt
                if a.out_seg_idx is not None:
                    sp.segments[a.out_seg_idx].start = new_pt

        d_str = " ".join(_serialize_subpath_unaligned(sp) for sp in sp_copies)
        xml_node = node_map[id(el.xml_elem)]
        if el.tag != "path":
            ns_prefix = f"{{{SVG_NS}}}" if "}" in str(xml_node.tag) else ""
            xml_node.tag = f"{ns_prefix}path"
            for attr in ("x", "y", "width", "height", "rx", "ry", "x1", "y1", "x2", "y2", "points"):
                if attr in xml_node.attrib:
                    del xml_node.attrib[attr]
        xml_node.set("d", d_str)
        if el.has_non_identity_transform and "transform" in xml_node.attrib:
            del xml_node.attrib["transform"]

    return etree.tostring(root_copy, encoding="utf-8", xml_declaration=False), max_shift


def _resolve_b0_params(cfg: WatermarkConfig, scale: float) -> ResolvedParams:
    """Resolve B0 step deterministically from viewBox scale alone (since B0 emits unaligned floats on integer grids)."""
    reg_cfg = WatermarkConfig(
        regime="integer" if scale >= 128.0 else "decimal",
        decimal_precision=cfg.decimal_precision,
        decimal_m=cfg.decimal_m,
        integer_m=cfg.integer_m,
        max_indel=0,
        tier0_alpha=cfg.tier0_alpha,
        use_quadrant_binding=cfg.use_quadrant_binding,
        enable_tier1=cfg.enable_tier1,
    )
    return reg_cfg.resolve(scale, [])


def embed_b0(
    svg_data: bytes | str,
    k_master: bytes,
    owner_id: int,
    icon_id: int = 0,
    config: Optional[WatermarkConfig] = None,
) -> BaselineEmbedResult:
    cfg = config or WatermarkConfig()
    canonical = parse_canonical_svg(flatten_transforms(svg_data))
    params = _resolve_b0_params(cfg, canonical.viewbox.scale)
    ext = extract_stable_anchors(canonical, params, cfg)
    anchors = ext.anchors
    n = len(anchors)
    tier = cfg.tier_for_anchors(n)
    if tier == Tier.BELOW_FLOOR:
        return BaselineEmbedResult("UNWATERMARKABLE", None, Tier.BELOW_FLOOR, n, [])

    binding = compute_curve_binding(canonical, use_quadrant_histogram=cfg.use_quadrant_binding)
    subkeys = derive_subkeys(k_master, binding.icon_bind)

    if tier == Tier.TIER0:
        slot_bits = encode_tier0_slots(subkeys, owner_id, n)
    elif tier == Tier.TIER1:
        slot_bits = encode_tier1_slots(subkeys, owner_id, binding.icon_bind, n)
    else:
        slot_bits = encode_tier2_slots(subkeys, owner_id, icon_id, binding.icon_bind, n)

    perm = derive_permutation(subkeys.k_perm, n)
    dithers = derive_continuous_dithers(subkeys.k_dither, 2 * n, params.delta_vb)
    new_coords = [(a.x, a.y) for a in anchors]
    for slot_a_idx, orig_a_idx in enumerate(perm):
        a = anchors[orig_a_idx]
        sx, sy = 2 * slot_a_idx, 2 * slot_a_idx + 1
        nx = qim_embed_continuous(a.x, slot_bits[sx], dithers[sx], params.delta_vb)
        ny = qim_embed_continuous(a.y, slot_bits[sy], dithers[sy], params.delta_vb)
        new_coords[orig_a_idx] = (nx, ny)

    wm_bytes, max_shift = _serialize_unaligned(canonical, anchors, new_coords)
    return BaselineEmbedResult("OK", wm_bytes, tier, n, slot_bits, max_shift)


def verify_b0(
    svg_data: bytes | str,
    k_master: bytes,
    candidate_owner_ids: Optional[Sequence[int]] = None,
    config: Optional[WatermarkConfig] = None,
    expected_bits: Optional[Sequence[int]] = None,
) -> BaselineVerifyResult:
    cfg = config or WatermarkConfig()
    canonical = parse_canonical_svg(svg_data)
    params = _resolve_b0_params(cfg, canonical.viewbox.scale)
    ext = extract_stable_anchors(canonical, params, cfg)
    anchors = ext.anchors
    n = len(anchors)
    tier = cfg.tier_for_anchors(n)
    if tier == Tier.BELOW_FLOOR:
        return BaselineVerifyResult(False)

    # No indel search; still allow G_curve boundary candidates so B0 isn't penalized by G_curve bin edges
    binding = compute_curve_binding(canonical, use_quadrant_histogram=cfg.use_quadrant_binding)
    last_ber = None
    for cand_bind in binding.candidate_binds:
        subkeys = derive_subkeys(k_master, cand_bind)
        perm = derive_permutation(subkeys.k_perm, n)
        dithers = derive_continuous_dithers(subkeys.k_dither, 2 * n, params.delta_vb)

        margins = [0.0] * (2 * n)
        hard_bits = [0] * (2 * n)
        for slot_a_idx, orig_a_idx in enumerate(perm):
            a = anchors[orig_a_idx]
            sx, sy = 2 * slot_a_idx, 2 * slot_a_idx + 1
            bx, mx = qim_extract_continuous(a.x, dithers[sx], params.delta_vb)
            by, my = qim_extract_continuous(a.y, dithers[sy], params.delta_vb)
            hard_bits[sx], margins[sx] = bx, mx
            hard_bits[sy], margins[sy] = by, my

        raw_ber = None
        if expected_bits is not None and len(expected_bits) == len(hard_bits):
            raw_ber = sum(int(a != b) for a, b in zip(hard_bits, expected_bits)) / len(hard_bits)
            if last_ber is None:
                last_ber = raw_ber

        if tier == Tier.TIER0:
            if not candidate_owner_ids:
                continue
            for oid in candidate_owner_ids:
                ok, _, _ = verify_tier0_slots(
                    margins, set(), subkeys, oid, n, alpha=cfg.tier0_alpha, g_cand=4, max_indel=0
                )
                if ok:
                    return BaselineVerifyResult(True, Tier.TIER0, owner_id=oid, raw_ber=raw_ber)
        elif tier == Tier.TIER1:
            ok, oid, _ = decode_verify_tier1_slots(margins, set(), subkeys, cand_bind)
            if ok:
                return BaselineVerifyResult(True, Tier.TIER1, owner_id=oid, raw_ber=raw_ber)
        else:
            ok, oid, iid, _ = decode_verify_tier2_slots(margins, set(), subkeys, cand_bind)
            if ok:
                return BaselineVerifyResult(True, Tier.TIER2, owner_id=oid, icon_id=iid, raw_ber=raw_ber)

    return BaselineVerifyResult(False, tier, raw_ber=last_ber)
