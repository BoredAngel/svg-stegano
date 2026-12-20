"""Symmetric strict anchor filter, near-threshold flagging, and canonical ordering."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .config import ResolvedParams, WatermarkConfig
from .svg_canonical import CanonicalSegment, CanonicalSVG, CanonicalSubpath


@dataclass
class Anchor:
    """A geometry-stable on-curve vertex selected for QIM watermarking."""

    element_idx: int
    subpath_idx: int
    vertex_idx: int  # 0 == subpath M start; i == segments[i-1].end
    x: float
    y: float
    in_seg_idx: Optional[int]
    out_seg_idx: Optional[int]
    turning_angle_deg: Optional[float]  # None for open subpath endpoints
    angle_margin_deg: float
    min_adj_len: float
    near_threshold: bool  # True if within +/- margin of strict boundaries (priority indel set F)
    is_open_endpoint: bool


@dataclass
class AnchorExtractionResult:
    anchors: List[Anchor]
    total_raw_vertices: int
    flagged_indices: List[int]  # Indices into `anchors` that are near-threshold (priority 1-ins)
    flagged_deletion_gaps: List[int]  # Insertion slots in [0..len(anchors)] adjacent to near-threshold rejections (priority 1-del)
    spatial_max_cluster_span: float = 0.0
    spatial_chained: bool = False


def _turning_angle_deg(t_in: Tuple[float, float], t_out: Tuple[float, float]) -> float:
    dot = max(-1.0, min(1.0, t_in[0] * t_out[0] + t_in[1] * t_out[1]))
    return math.degrees(math.acos(dot))


def _curve_sagitta(seg: CanonicalSegment) -> float:
    """Maximum perpendicular deviation of a curved segment from its chord."""
    if seg.kind == "L":
        return 0.0
    pts = seg.sample_points(n_curve_steps=8)
    p0, p1 = seg.start, seg.end
    chord = abs(p1 - p0)
    if chord < 1e-12:
        return 0.0
    ux, uy = (p1.real - p0.real) / chord, (p1.imag - p0.imag) / chord
    max_d = 0.0
    for p in pts[1:-1]:
        dx, dy = p.real - p0.real, p.imag - p0.imag
        d = abs(dx * uy - dy * ux)
        if d > max_d:
            max_d = d
    return max_d


def _arc_safe(seg: Optional[CanonicalSegment], delta_vb: float) -> bool:
    if seg is None or seg.kind != "A":
        return True
    min_r = min(seg.rx, seg.ry)
    if min_r <= 1e-9:
        return False
    return (seg.chord_length + 2.0 * delta_vb) < (2.0 * min_r * 0.98)


def _extract_raw_subpath_vertices(
    sp: CanonicalSubpath,
) -> List[Tuple[int, complex, Optional[int], Optional[int], bool]]:
    """Return [(vertex_idx, pt, in_seg_idx, out_seg_idx, is_open_endpoint), ...]."""
    segs = sp.segments
    k = len(segs)
    if k == 0:
        return []

    verts: List[Tuple[int, complex, Optional[int], Optional[int], bool]] = []
    if sp.closed:
        # k unique on-curve vertices: V_0 = segs[0].start (== segs[k-1].end), V_i = segs[i-1].end
        for i in range(k):
            pt = sp.start if i == 0 else segs[i - 1].end
            in_idx = (i - 1) % k
            out_idx = i
            verts.append((i, pt, in_idx, out_idx, False))
    else:
        # k + 1 unique vertices; V_0 and V_k are open endpoints
        verts.append((0, sp.start, None, 0, True))
        for i in range(1, k):
            verts.append((i, segs[i - 1].end, i - 1, i, False))
        verts.append((k, segs[k - 1].end, k - 1, None, True))
    return verts


def order_anchors_spatial(
    anchors: List[Anchor], delta_vb: float
) -> Tuple[List[Anchor], float, bool]:
    """Ablation-only gap-clustered single-linkage spatial sort (for iso_dom_shuffle)."""
    if not anchors:
        return [], 0.0, False
    tau_c = 3.0 * delta_vb
    by_x = sorted(anchors, key=lambda a: (a.x, a.y))
    clusters: List[List[Anchor]] = [[by_x[0]]]
    for a in by_x[1:]:
        if a.x - clusters[-1][-1].x <= tau_c:
            clusters[-1].append(a)
        else:
            clusters.append([a])

    max_span = max(c[-1].x - c[0].x for c in clusters)
    chained = max_span > (6.0 * delta_vb)
    ordered: List[Anchor] = []
    for c in clusters:
        c_sorted = sorted(c, key=lambda a: (a.y, a.x))
        ordered.extend(c_sorted)
    return ordered, max_span, chained


def extract_stable_anchors(
    canonical: CanonicalSVG,
    params: ResolvedParams,
    config: WatermarkConfig,
) -> AnchorExtractionResult:
    """Extract geometry-stable anchors using the symmetric strict filter (§4.3 Step B).

    Identical rule is executed by both embedder and extractor.
    """
    scale = canonical.viewbox.scale
    delta_vb = params.delta_vb
    rho_tot = params.rho_tot

    l_min = max(6.0 * delta_vb, 0.015 * scale)
    delta_l = 2.0 * rho_tot
    l_strict = l_min + delta_l
    sag_strict = max(3.0 * params.eps_max + delta_vb, 0.005 * scale)
    coincident_tol = 4.0 * delta_vb

    # First collect ALL raw carrier vertices in structural order to detect multi-subpath collisions
    raw_entries = []  # (element_idx, subpath_idx, v_idx, pt, in_idx, out_idx, is_open, sp)
    for el in canonical.elements:
        if not el.is_carrier:
            continue
        for sp in el.subpaths:
            for v_idx, pt, in_idx, out_idx, is_open in _extract_raw_subpath_vertices(sp):
                raw_entries.append((el.element_idx, sp.subpath_idx, v_idx, pt, in_idx, out_idx, is_open, sp))

    total_raw = len(raw_entries)

    # Identify vertices colliding spatially with another vertex within 4*Delta_vb
    colliding = [False] * total_raw
    for i in range(total_raw):
        pi = raw_entries[i][3]
        for j in range(i + 1, total_raw):
            pj = raw_entries[j][3]
            if abs(pi.real - pj.real) < coincident_tol and abs(pi.imag - pj.imag) < coincident_tol:
                if abs(pi - pj) < coincident_tol:
                    colliding[i] = True
                    colliding[j] = True

    accepted: List[Anchor] = []
    flagged_indices: List[int] = []
    flagged_del_gaps: set[int] = set()

    for idx_raw, (el_idx, sp_idx, v_idx, pt, in_idx, out_idx, is_open, sp) in enumerate(raw_entries):
        if colliding[idx_raw]:
            continue

        seg_in = sp.segments[in_idx] if in_idx is not None else None
        seg_out = sp.segments[out_idx] if out_idx is not None else None

        if not (_arc_safe(seg_in, delta_vb) and _arc_safe(seg_out, delta_vb)):
            continue

        l_in = seg_in.chord_length if seg_in is not None else float("inf")
        l_out = seg_out.chord_length if seg_out is not None else float("inf")
        min_adj_len = min(l_in, l_out)

        if is_open:
            # Open subpath endpoint: check single adjacent segment length
            if min_adj_len < l_strict:
                if min_adj_len >= l_strict - delta_l:
                    flagged_del_gaps.add(len(accepted))
                continue
            near_thresh = min_adj_len < (l_strict + delta_l)
            a = Anchor(
                element_idx=el_idx,
                subpath_idx=sp_idx,
                vertex_idx=v_idx,
                x=pt.real,
                y=pt.imag,
                in_seg_idx=in_idx,
                out_seg_idx=out_idx,
                turning_angle_deg=None,
                angle_margin_deg=config.min_angle_margin_deg,
                min_adj_len=min_adj_len,
                near_threshold=near_thresh,
                is_open_endpoint=True,
            )
            if near_thresh:
                flagged_indices.append(len(accepted))
            accepted.append(a)
            continue

        # Interior or closed-subpath vertex
        if seg_in is None or seg_out is None:
            continue

        len_ok = min_adj_len >= l_strict

        # Line <-> Non-Flat Curve transition (L<->C, L<->Q, L<->A):
        # Optimizers cannot delete the endpoint where a straight line meets a non-flat curve/arc.
        is_line_curve_join = (seg_in.kind == "L") != (seg_out.kind == "L")
        if is_line_curve_join:
            curve_seg = seg_out if seg_in.kind == "L" else seg_in
            sag = _curve_sagitta(curve_seg)
            sag_ok = sag >= sag_strict
            if len_ok and sag_ok:
                near_thresh = (min_adj_len < l_strict + delta_l) or (sag < sag_strict + rho_tot)
                a = Anchor(
                    element_idx=el_idx,
                    subpath_idx=sp_idx,
                    vertex_idx=v_idx,
                    x=pt.real,
                    y=pt.imag,
                    in_seg_idx=in_idx,
                    out_seg_idx=out_idx,
                    turning_angle_deg=0.0,
                    angle_margin_deg=config.min_angle_margin_deg,
                    min_adj_len=min_adj_len,
                    near_threshold=near_thresh,
                    is_open_endpoint=False,
                )
                if near_thresh:
                    flagged_indices.append(len(accepted))
                accepted.append(a)
                continue

        t_in = seg_in.tangent_end()
        t_out = seg_out.tangent_start()
        if t_in is None or t_out is None:
            continue

        theta = _turning_angle_deg(t_in, t_out)

        # Analytic per-vertex angle margin derived from 2*rho_tot / L
        a_in = math.degrees(math.asin(min(1.0, (2.0 * rho_tot) / max(l_in, 1e-12))))
        a_out = math.degrees(math.asin(min(1.0, (2.0 * rho_tot) / max(l_out, 1e-12))))
        d_theta = max(config.min_angle_margin_deg, a_in + a_out)
        if d_theta > config.max_angle_margin_deg:
            continue

        lo_strict = config.min_angle_deg + d_theta
        hi_strict = config.max_angle_deg - d_theta

        ang_ok = lo_strict <= theta <= hi_strict

        if not (len_ok and ang_ok):
            # Track near-threshold rejections as priority deletion-gap positions
            len_near_rej = min_adj_len >= (l_strict - delta_l)
            ang_near_rej = (lo_strict - d_theta) <= theta <= (hi_strict + d_theta)
            if len_near_rej and ang_near_rej:
                flagged_del_gaps.add(len(accepted))
            continue

        near_len = min_adj_len < (l_strict + delta_l)
        near_ang = (theta < lo_strict + d_theta) or (theta > hi_strict - d_theta)
        near_thresh = near_len or near_ang

        a = Anchor(
            element_idx=el_idx,
            subpath_idx=sp_idx,
            vertex_idx=v_idx,
            x=pt.real,
            y=pt.imag,
            in_seg_idx=in_idx,
            out_seg_idx=out_idx,
            turning_angle_deg=theta,
            angle_margin_deg=d_theta,
            min_adj_len=min_adj_len,
            near_threshold=near_thresh,
            is_open_endpoint=False,
        )
        if near_thresh:
            flagged_indices.append(len(accepted))
        accepted.append(a)

    spatial_max_span = 0.0
    spatial_chained = False
    if config.ordering_mode == "spatial":
        accepted, spatial_max_span, spatial_chained = order_anchors_spatial(accepted, delta_vb)
        flagged_indices = [i for i, a in enumerate(accepted) if a.near_threshold]
        flagged_del_gaps = set(range(len(accepted) + 1)) & {i for idx in flagged_indices for i in (idx, idx + 1)}

    return AnchorExtractionResult(
        anchors=accepted,
        total_raw_vertices=total_raw,
        flagged_indices=flagged_indices,
        flagged_deletion_gaps=sorted(flagged_del_gaps),
        spatial_max_cluster_span=spatial_max_span,
        spatial_chained=spatial_chained,
    )
