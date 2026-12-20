"""Visual-preserving SVG serializer with rigid Bezier handle shift and H/V slant tracking."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Dict, List, Tuple

from lxml import etree

from .anchors import Anchor
from .config import ResolvedParams
from .qim import quantize_to_precision
from .svg_canonical import SVG_NS, CanonicalElement, CanonicalSVG, CanonicalSubpath


def format_coord(val: float, precision: int) -> str:
    """Format coordinate cleanly: exact int for p=0, trimmed decimals for p>=1."""
    if precision <= 0:
        iv = int(round(val))
        return str(0 if iv == 0 else iv)
    q = quantize_to_precision(val, precision)
    if q == 0.0:
        return "0"
    s = f"{q:.{precision}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


@dataclass
class SerializationStats:
    total_hv_segments: int
    broken_hv_segments: int
    max_2d_shift_vb: float


def _serialize_subpath(sp: CanonicalSubpath, precision: int) -> str:
    fc = lambda v: format_coord(v, precision)
    parts: List[str] = [f"M{fc(sp.start.real)} {fc(sp.start.imag)}"]
    for seg in sp.segments:
        if seg.is_implicit_close:
            continue
        if seg.kind == "L":
            parts.append(f"L{fc(seg.end.real)} {fc(seg.end.imag)}")
        elif seg.kind == "C":
            parts.append(
                f"C{fc(seg.c1.real)} {fc(seg.c1.imag)} "
                f"{fc(seg.c2.real)} {fc(seg.c2.imag)} "
                f"{fc(seg.end.real)} {fc(seg.end.imag)}"
            )
        elif seg.kind == "Q":
            parts.append(
                f"Q{fc(seg.c1.real)} {fc(seg.c1.imag)} "
                f"{fc(seg.end.real)} {fc(seg.end.imag)}"
            )
        elif seg.kind == "A":
            parts.append(
                f"A{fc(seg.rx)} {fc(seg.ry)} {fc(seg.rotation)} "
                f"{seg.large_arc} {seg.sweep} "
                f"{fc(seg.end.real)} {fc(seg.end.imag)}"
            )
    if sp.closed:
        parts.append("Z")
    return "".join(parts)


def serialize_modified_svg(
    canonical: CanonicalSVG,
    anchors: List[Anchor],
    new_coords: List[Tuple[float, float]],
    params: ResolvedParams,
    rigid_handle_shift: bool = True,
) -> Tuple[bytes, SerializationStats]:
    """Apply updated world coordinates for anchors and emit a clean SVG byte string.

    Does NOT mutate `canonical` in place (works on deep copies of XML & subpaths).
    """
    if len(anchors) != len(new_coords):
        raise ValueError("anchors and new_coords length mismatch")

    p = params.precision
    # Group updates by (element_idx, subpath_idx)
    updates_by_elem: Dict[int, Dict[int, List[Tuple[Anchor, complex]]]] = {}
    max_shift = 0.0
    for a, (nx, ny) in zip(anchors, new_coords):
        delta = complex(nx - a.x, ny - a.y)
        shift_len = abs(delta)
        if shift_len > max_shift:
            max_shift = shift_len
        updates_by_elem.setdefault(a.element_idx, {}).setdefault(a.subpath_idx, []).append((a, complex(nx, ny)))

    # Deep-copy the XML tree and map old xml_elem -> copied xml_elem via tree traversal order
    orig_nodes = list(canonical.root.iter())
    root_copy = copy.deepcopy(canonical.root)
    copy_nodes = list(root_copy.iter())
    node_map = {id(o): c for o, c in zip(orig_nodes, copy_nodes)}

    total_hv = 0
    broken_hv = 0

    for el in canonical.elements:
        if el.element_idx not in updates_by_elem:
            continue
        sp_copies = copy.deepcopy(el.subpaths)
        elem_updates = updates_by_elem[el.element_idx]

        # Track original H/V line segments on modified elements before applying shifts
        hv_flags: Dict[Tuple[int, int], Tuple[bool, bool]] = {}
        for sp in sp_copies:
            for s_idx, seg in enumerate(sp.segments):
                if seg.kind == "L":
                    is_h = abs(seg.start.imag - seg.end.imag) <= 1e-6
                    is_v = abs(seg.start.real - seg.end.real) <= 1e-6
                    if is_h or is_v:
                        total_hv += 1
                        hv_flags[(sp.subpath_idx, s_idx)] = (is_h, is_v)

        for sp_idx, upd_list in elem_updates.items():
            sp = sp_copies[sp_idx]
            for a, new_pt in upd_list:
                old_pt = complex(a.x, a.y)
                delta = new_pt - old_pt

                if a.vertex_idx == 0:
                    sp.start = new_pt
                if a.in_seg_idx is not None:
                    seg_in = sp.segments[a.in_seg_idx]
                    seg_in.end = new_pt
                    if rigid_handle_shift:
                        if seg_in.kind == "C" and seg_in.c2 is not None:
                            seg_in.c2 = complex(
                                quantize_to_precision(seg_in.c2.real + delta.real, p),
                                quantize_to_precision(seg_in.c2.imag + delta.imag, p),
                            )
                        elif seg_in.kind == "Q" and seg_in.c1 is not None:
                            seg_in.c1 = complex(
                                quantize_to_precision(seg_in.c1.real + delta.real, p),
                                quantize_to_precision(seg_in.c1.imag + delta.imag, p),
                            )
                if a.out_seg_idx is not None:
                    seg_out = sp.segments[a.out_seg_idx]
                    seg_out.start = new_pt
                    if rigid_handle_shift:
                        if seg_out.kind == "C" and seg_out.c1 is not None:
                            seg_out.c1 = complex(
                                quantize_to_precision(seg_out.c1.real + delta.real, p),
                                quantize_to_precision(seg_out.c1.imag + delta.imag, p),
                            )
                        elif seg_out.kind == "Q" and seg_out.c1 is not None:
                            seg_out.c1 = complex(
                                quantize_to_precision(seg_out.c1.real + delta.real, p),
                                quantize_to_precision(seg_out.c1.imag + delta.imag, p),
                            )

        # Count broken H/V edges after coordinate updates
        for (sp_idx, s_idx), (was_h, was_v) in hv_flags.items():
            seg = sp_copies[sp_idx].segments[s_idx]
            now_h = abs(seg.start.imag - seg.end.imag) <= 1e-6
            now_v = abs(seg.start.real - seg.end.real) <= 1e-6
            if (was_h and not now_h) or (was_v and not now_v):
                broken_hv += 1

        d_str = " ".join(_serialize_subpath(sp, p) for sp in sp_copies)
        xml_node = node_map[id(el.xml_elem)]

        # If element was a basic shape (<rect>, <line>, <polygon>, <polyline>), rewrite to <path>
        if el.tag != "path":
            ns_prefix = f"{{{SVG_NS}}}" if "}" in str(xml_node.tag) else ""
            xml_node.tag = f"{ns_prefix}path"
            for attr in ("x", "y", "width", "height", "rx", "ry", "x1", "y1", "x2", "y2", "points"):
                if attr in xml_node.attrib:
                    del xml_node.attrib[attr]

        xml_node.set("d", d_str)

        if el.has_non_identity_transform:
            raise ValueError("serializer needs a transform-free document; run flatten_transforms first")

    svg_bytes = etree.tostring(root_copy, encoding="utf-8", xml_declaration=False)
    stats = SerializationStats(
        total_hv_segments=total_hv,
        broken_hv_segments=broken_hv,
        max_2d_shift_vb=max_shift,
    )
    return svg_bytes, stats
