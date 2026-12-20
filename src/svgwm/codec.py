"""High-level embed() with flipper-pruning loop and priority indel-tolerant verify()."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Sequence, Set, Tuple

from .anchors import Anchor, AnchorExtractionResult, extract_stable_anchors
from .binding import CurveBindingResult, compute_curve_binding
from .config import Regime, ResolvedParams, Tier, WatermarkConfig
from .crypto import Subkeys, derive_dithers, derive_permutation, derive_subkeys
from .payload import (
    decode_verify_tier1_slots,
    decode_verify_tier2_slots,
    encode_tier0_slots,
    encode_tier1_slots,
    encode_tier2_slots,
    verify_tier0_slots,
)
from .qim import qim_embed_scalar, qim_extract_scalar, svgo_strong_round_scalar
from .serializer import SerializationStats, serialize_modified_svg
from .svg_canonical import CanonicalSVG, UnsupportedTransform, flatten_transforms, parse_canonical_svg


@dataclass
class EmbedResult:
    status: str  # "OK" | "UNWATERMARKABLE" | "UNSTABLE_GEOMETRY" | "UNSUPPORTED_TRANSFORM" | "OWNER_ID_OUT_OF_RANGE"
    svg_bytes: Optional[bytes]
    tier: Tier
    regime: Optional[Regime] = None
    params: Optional[ResolvedParams] = None
    n_anchors_initial: int = 0
    n_anchors_final: int = 0
    pruned_count: int = 0
    prune_iters: int = 0
    icon_bind: bytes = b""
    embedded_bits: List[int] = field(default_factory=list)
    embedded_anchors: List[Anchor] = field(default_factory=list)
    serialization_stats: Optional[SerializationStats] = None


@dataclass
class VerifyResult:
    verified: bool
    tier: Optional[Tier] = None
    owner_id: Optional[int] = None
    icon_id: Optional[int] = None
    regime: Optional[Regime] = None
    n_anchors_extracted: int = 0
    n_anchors_matched: int = 0
    indel_used: int = 0  # 0, +1 (1-del), -1 (1-ins), +2, -2
    hypotheses_tested: int = 0
    icon_bind_matched: bytes = b""
    tier0_matches: int = 0
    tier0_threshold: int = 0


def _check_owner_ids(owner_ids: Sequence[int]) -> None:
    for oid in owner_ids:
        if not 0 <= oid <= 0xFFFF:
            raise ValueError(f"owner_id must be between 0 and 65535, got {oid}")


def _anchor_key(a: Anchor) -> Tuple[int, int, int]:
    return (a.element_idx, a.subpath_idx, a.vertex_idx)


def _simulate_svgo_rounding(svg_bytes: bytes, params: ResolvedParams) -> bytes:
    """Apply mathematical strongRound(p) simulation only (NO real evaluation optimizers!)."""
    canon = parse_canonical_svg(svg_bytes)
    p = params.precision
    # Round all carrier anchors via exact SVGO strongRound model to simulate worst-case rounding
    all_anchors: List[Anchor] = []
    rounded_coords: List[Tuple[float, float]] = []
    for el in canon.elements:
        if not el.is_carrier:
            continue
        for sp in el.subpaths:
            from .anchors import _extract_raw_subpath_vertices

            for v_idx, pt, in_idx, out_idx, is_open in _extract_raw_subpath_vertices(sp):
                rx = svgo_strong_round_scalar(pt.real, p)
                ry = svgo_strong_round_scalar(pt.imag, p)
                if rx != pt.real or ry != pt.imag:
                    all_anchors.append(
                        Anchor(
                            element_idx=el.element_idx,
                            subpath_idx=sp.subpath_idx,
                            vertex_idx=v_idx,
                            x=pt.real,
                            y=pt.imag,
                            in_seg_idx=in_idx,
                            out_seg_idx=out_idx,
                            turning_angle_deg=None,
                            angle_margin_deg=0.0,
                            min_adj_len=0.0,
                            near_threshold=False,
                            is_open_endpoint=is_open,
                        )
                    )
                    rounded_coords.append((rx, ry))
    if not all_anchors:
        return svg_bytes
    sim_bytes, _ = serialize_modified_svg(canon, all_anchors, rounded_coords, params, rigid_handle_shift=False)
    return sim_bytes


def _embed_on_anchor_subset(
    canonical: CanonicalSVG,
    anchors: List[Anchor],
    params: ResolvedParams,
    subkeys: Subkeys,
    icon_bind: bytes,
    owner_id: int,
    icon_id: int,
    config: WatermarkConfig,
    tag_bits_override: Optional[int] = None,
) -> Tuple[bytes, Tier, List[int], SerializationStats]:
    n = len(anchors)
    tier = config.tier_for_anchors(n)
    if tier == Tier.BELOW_FLOOR:
        raise ValueError("Cannot embed below anchor floor")

    if tier == Tier.TIER0:
        slot_bits = encode_tier0_slots(subkeys, owner_id, n)
    elif tier == Tier.TIER1:
        tb = tag_bits_override if tag_bits_override is not None else 32
        slot_bits = encode_tier1_slots(subkeys, owner_id, icon_bind, n, tag_bits=tb)
    else:
        tb = tag_bits_override if tag_bits_override is not None else 64
        slot_bits = encode_tier2_slots(subkeys, owner_id, icon_id, icon_bind, n, tag_bits=tb)

    perm = derive_permutation(subkeys.k_perm, n)
    dithers = derive_dithers(subkeys.k_dither, 2 * n, 2 * params.m)

    # perm[slot_anchor_idx] = index into `anchors`
    new_coords: List[Tuple[float, float]] = [(a.x, a.y) for a in anchors]
    for slot_a_idx, orig_a_idx in enumerate(perm):
        a = anchors[orig_a_idx]
        sx = 2 * slot_a_idx
        sy = 2 * slot_a_idx + 1
        nx = qim_embed_scalar(a.x, slot_bits[sx], dithers[sx], params.grid_unit, params.m, params.precision)
        ny = qim_embed_scalar(a.y, slot_bits[sy], dithers[sy], params.grid_unit, params.m, params.precision)
        new_coords[orig_a_idx] = (nx, ny)

    wm_bytes, stats = serialize_modified_svg(canonical, anchors, new_coords, params, rigid_handle_shift=True)
    return wm_bytes, tier, slot_bits, stats


def embed_svg(
    svg_data: bytes | str,
    k_master: bytes,
    owner_id: int,
    icon_id: int = 0,
    config: Optional[WatermarkConfig] = None,
    tag_bits_override: Optional[int] = None,
) -> EmbedResult:
    """Embed an authenticated watermark with §4.3 Step C simulated flipper-pruning loop."""
    cfg = config or WatermarkConfig()
    _check_owner_ids([owner_id])
    try:
        svg_data = flatten_transforms(svg_data)
    except UnsupportedTransform:
        return EmbedResult(status="UNSUPPORTED_TRANSFORM", svg_bytes=None, tier=Tier.BELOW_FLOOR)
    canonical = parse_canonical_svg(svg_data)
    params = cfg.resolve(canonical.viewbox.scale, canonical.all_carrier_coords())
    ext0 = extract_stable_anchors(canonical, params, cfg)
    a0 = list(ext0.anchors)
    n0 = len(a0)

    if n0 < 10:
        return EmbedResult(
            status="UNWATERMARKABLE",
            svg_bytes=None,
            tier=Tier.BELOW_FLOOR,
            regime=params.regime,
            params=params,
            n_anchors_initial=n0,
            n_anchors_final=n0,
        )

    binding0 = compute_curve_binding(
        canonical,
        use_quadrant_histogram=cfg.use_quadrant_binding,
        edge_frac=cfg.binding_edge_frac,
        max_edge_scalars=cfg.binding_max_edge_scalars,
    )
    icon_bind = binding0.icon_bind
    subkeys = derive_subkeys(k_master, icon_bind)

    active = list(a0)
    delta_budget = cfg.max_indel
    max_iters = max(1, min(cfg.max_prune_iters, delta_budget + 2))

    for it in range(max_iters):
        if len(active) < 10:
            break
        pruned_cum = n0 - len(active)
        if pruned_cum > delta_budget:
            break

        if cfg.tier_for_anchors(len(active)) == Tier.TIER1 and owner_id > 0x0FFF:
            # Tier 1 carries a 12-bit owner_id; refuse rather than truncate it
            return EmbedResult(
                status="OWNER_ID_OUT_OF_RANGE",
                svg_bytes=None,
                tier=Tier.TIER1,
                regime=params.regime,
                params=params,
                n_anchors_initial=n0,
                n_anchors_final=len(active),
            )

        wm_bytes, tier, slot_bits, sstats = _embed_on_anchor_subset(
            canonical=canonical,
            anchors=active,
            params=params,
            subkeys=subkeys,
            icon_bind=icon_bind,
            owner_id=owner_id,
            icon_id=icon_id,
            config=cfg,
            tag_bits_override=tag_bits_override,
        )

        # Mathematical rounding simulation ONLY (never run evaluation optimizers here!)
        sim_bytes = _simulate_svgo_rounding(wm_bytes, params)
        sim_ver = verify_svg(
            sim_bytes,
            k_master=k_master,
            candidate_owner_ids=[owner_id] if tier == Tier.TIER0 else None,
            config=cfg,
            tag_bits_override=tag_bits_override,
        )

        # v3.1 Acceptance criterion: simulated verify() with delta-indel passes AND pruned_cum <= delta
        if sim_ver.verified and pruned_cum <= delta_budget:
            ok_owner = sim_ver.owner_id == owner_id
            if ok_owner:
                return EmbedResult(
                    status="OK",
                    svg_bytes=wm_bytes,
                    tier=tier,
                    regime=params.regime,
                    params=params,
                    n_anchors_initial=n0,
                    n_anchors_final=len(active),
                    pruned_count=pruned_cum,
                    prune_iters=it + 1,
                    icon_bind=icon_bind,
                    embedded_bits=slot_bits,
                    embedded_anchors=active,
                    serialization_stats=sstats,
                )

        # Identify active flippers in `active` vs simulated extraction
        sim_canon = parse_canonical_svg(sim_bytes)
        sim_ext = extract_stable_anchors(sim_canon, params, cfg)
        sim_keys = {_anchor_key(a) for a in sim_ext.anchors}
        active_keys = {_anchor_key(a) for a in active}

        # Flippers: active anchors that dropped out, OR if none dropped, active anchors adjacent to unexpected promotions
        flippers = [a for a in active if _anchor_key(a) not in sim_keys]
        if not flippers:
            # Find near-threshold active anchors most likely causing neighbor promotion
            near_active = [a for a in active if a.near_threshold]
            if near_active:
                flippers = [near_active[0]]
            else:
                break

        flip_keys = {_anchor_key(a) for a in flippers}
        next_active = [a for a in active if _anchor_key(a) not in flip_keys]
        if len(next_active) >= len(active):
            break
        active = next_active

    return EmbedResult(
        status="UNSTABLE_GEOMETRY",
        svg_bytes=None,
        tier=cfg.tier_for_anchors(len(active)),
        regime=params.regime,
        params=params,
        n_anchors_initial=n0,
        n_anchors_final=len(active),
        pruned_count=n0 - len(active),
        prune_iters=max_iters,
        icon_bind=icon_bind,
    )


def _iter_indel_hypotheses(
    n_hat: int,
    flagged_ins: Sequence[int],
    flagged_del_gaps: Sequence[int],
    max_indel: int,
    cap: int,
    allow_delta2: bool,
) -> Iterator[Tuple[int, int, Tuple[int, ...], Tuple[int, ...]]]:
    """Yield (n_hyp, indel_delta, del_positions_in_hyp, ins_positions_to_drop_from_hat).

    Priority near-threshold positions are yielded first!
    """
    yielded = 0

    # Stage 0: exact match (0-indel)
    yield (n_hat, 0, (), ())
    yielded += 1
    if max_indel <= 0 or yielded >= cap:
        return

    # Stage 1 (delta = 1): priority flagged positions first, then remaining
    seen_ins: Set[int] = set()
    seen_del: Set[int] = set()

    # Priority 1-insertions (drop flagged anchor i from hat)
    for i in flagged_ins:
        if 0 <= i < n_hat and i not in seen_ins:
            seen_ins.add(i)
            yield (n_hat - 1, -1, (), (i,))
            yielded += 1
            if yielded >= cap:
                return

    # Priority 1-deletions (insert erasure sentinel at flagged gap g in [0..n_hat])
    for g in flagged_del_gaps:
        if 0 <= g <= n_hat and g not in seen_del:
            seen_del.add(g)
            yield (n_hat + 1, +1, (g,), ())
            yielded += 1
            if yielded >= cap:
                return

    # Remaining 1-insertions
    for i in range(n_hat):
        if i not in seen_ins:
            yield (n_hat - 1, -1, (), (i,))
            yielded += 1
            if yielded >= cap:
                return

    # Remaining 1-deletions
    for g in range(n_hat + 1):
        if g not in seen_del:
            yield (n_hat + 1, +1, (g,), ())
            yielded += 1
            if yielded >= cap:
                return

    if max_indel < 2 or not allow_delta2 or yielded >= cap:
        return

    # Stage 2 (delta = 2): priority pairs touching flagged positions first, capped at `cap`
    flag_ins_set = set(flagged_ins)
    flag_del_set = set(flagged_del_gaps)

    # 2-insertions (drop 2 from hat)
    if n_hat >= 12:
        prio_2ins = []
        rest_2ins = []
        for i, j in itertools.combinations(range(n_hat), 2):
            if i in flag_ins_set or j in flag_ins_set:
                prio_2ins.append((i, j))
            else:
                rest_2ins.append((i, j))
        for pair in itertools.chain(prio_2ins, rest_2ins):
            yield (n_hat - 2, -2, (), pair)
            yielded += 1
            if yielded >= cap:
                return

    # 2-deletions (insert 2 erasure sentinels into hyp of length n_hat + 2)
    prio_2del = []
    rest_2del = []
    for i, j in itertools.combinations(range(n_hat + 2), 2):
        if i in flag_del_set or (j - 1) in flag_del_set:
            prio_2del.append((i, j))
        else:
            rest_2del.append((i, j))
    for pair in itertools.chain(prio_2del, rest_2del):
        yield (n_hat + 2, +2, pair, ())
        yielded += 1
        if yielded >= cap:
            return


def _build_aligned_margins(
    anchors: Sequence[Anchor],
    n_hyp: int,
    del_positions: Tuple[int, ...],
    ins_positions: Tuple[int, ...],
    perm: Sequence[int],
    dithers: Sequence[int],
    params: ResolvedParams,
) -> Tuple[List[float], Set[int]]:
    """Build per-slot soft margins and erased slot set for a given indel hypothesis."""
    ins_set = set(ins_positions)
    filtered = [a for idx, a in enumerate(anchors) if idx not in ins_set]

    aligned: List[Optional[Anchor]] = []
    del_set = set(del_positions)
    f_iter = iter(filtered)
    for pos in range(n_hyp):
        if pos in del_set:
            aligned.append(None)
        else:
            aligned.append(next(f_iter))

    margins = [0.0] * (2 * n_hyp)
    erased_slots: Set[int] = set()
    for slot_a_idx, orig_a_idx in enumerate(perm):
        a = aligned[orig_a_idx]
        sx = 2 * slot_a_idx
        sy = 2 * slot_a_idx + 1
        if a is None:
            erased_slots.add(sx)
            erased_slots.add(sy)
        else:
            _, mx = qim_extract_scalar(a.x, dithers[sx], params.grid_unit, params.m)
            _, my = qim_extract_scalar(a.y, dithers[sy], params.grid_unit, params.m)
            margins[sx] = mx
            margins[sy] = my
    return margins, erased_slots


def verify_svg(
    svg_data: bytes | str,
    k_master: bytes,
    candidate_owner_ids: Optional[Sequence[int]] = None,
    config: Optional[WatermarkConfig] = None,
    tag_bits_override: Optional[int] = None,
) -> VerifyResult:
    """Blind indel-tolerant watermark extraction and cryptographic authentication."""
    cfg = config or WatermarkConfig()
    if candidate_owner_ids:
        _check_owner_ids(candidate_owner_ids)
    canonical = parse_canonical_svg(svg_data)
    params = cfg.resolve(canonical.viewbox.scale, canonical.all_carrier_coords())
    ext = extract_stable_anchors(canonical, params, cfg)
    anchors = ext.anchors
    n_hat = len(anchors)

    if n_hat + cfg.max_indel < 10:
        return VerifyResult(verified=False, regime=params.regime, n_anchors_extracted=n_hat)

    binding_res = compute_curve_binding(
        canonical,
        use_quadrant_histogram=cfg.use_quadrant_binding,
        edge_frac=cfg.binding_edge_frac,
        max_edge_scalars=cfg.binding_max_edge_scalars,
    )

    allow_d2 = cfg.max_indel >= 2 and (n_hat + 2 >= 30)
    hyp_count = 0
    g_cand_max = 1 << cfg.binding_max_edge_scalars  # 4
    n_owners = len(candidate_owner_ids) if candidate_owner_ids else 1

    # Cache permutations and dithers per (icon_bind, n_hyp) across hypotheses
    for cand_bind in binding_res.candidate_binds:
        subkeys = derive_subkeys(k_master, cand_bind)
        perm_cache: Dict[int, List[int]] = {}
        dither_cache: Dict[int, List[int]] = {}

        for n_hyp, indel_delta, del_pos, ins_pos in _iter_indel_hypotheses(
            n_hat=n_hat,
            flagged_ins=ext.flagged_indices,
            flagged_del_gaps=ext.flagged_deletion_gaps,
            max_indel=cfg.max_indel,
            cap=cfg.max_indel_hypotheses,
            allow_delta2=allow_d2,
        ):
            if n_hyp < 10:
                continue

            tier = cfg.tier_for_anchors(n_hyp)
            # Tier 0 strictly limits indel search to delta <= 1 to preserve FPR budget
            if tier == Tier.TIER0 and abs(indel_delta) > 1:
                continue

            if n_hyp not in perm_cache:
                perm_cache[n_hyp] = derive_permutation(subkeys.k_perm, n_hyp)
                dither_cache[n_hyp] = derive_dithers(subkeys.k_dither, 2 * n_hyp, 2 * params.m)

            margins, erased_slots = _build_aligned_margins(
                anchors=anchors,
                n_hyp=n_hyp,
                del_positions=del_pos,
                ins_positions=ins_pos,
                perm=perm_cache[n_hyp],
                dithers=dither_cache[n_hyp],
                params=params,
            )

            hyp_count += 1

            # Determine tiers to check (primary + boundary fallback when within +/- delta of 30 or 64)
            tiers_to_try = [tier]
            if cfg.enable_tier1 and tier == Tier.TIER0 and n_hyp >= 30 - cfg.max_indel and len(margins) >= 60:
                tiers_to_try.append(Tier.TIER1)
            elif tier == Tier.TIER1 and n_hyp >= 64 - cfg.max_indel and len(margins) >= 128:
                tiers_to_try.append(Tier.TIER2)

            for t_try in tiers_to_try:
                if t_try == Tier.TIER0:
                    if not candidate_owner_ids:
                        continue
                    for oid in candidate_owner_ids:
                        ok, matches, tau = verify_tier0_slots(
                            slot_margins=margins,
                            erased_slots=erased_slots,
                            subkeys=subkeys,
                            owner_id=oid,
                            n_anchors=n_hyp,
                            alpha=cfg.tier0_alpha,
                            g_cand=g_cand_max,
                            n_owners=n_owners,
                            max_indel=min(cfg.max_indel, 1),
                        )
                        if ok:
                            return VerifyResult(
                                verified=True,
                                tier=Tier.TIER0,
                                owner_id=oid,
                                regime=params.regime,
                                n_anchors_extracted=n_hat,
                                n_anchors_matched=n_hyp,
                                indel_used=indel_delta,
                                hypotheses_tested=hyp_count,
                                icon_bind_matched=cand_bind,
                                tier0_matches=matches,
                                tier0_threshold=tau,
                            )
                elif t_try == Tier.TIER1:
                    tb = tag_bits_override if tag_bits_override is not None else 32
                    ok, oid, _ = decode_verify_tier1_slots(
                        slot_margins=margins,
                        erased_slots=erased_slots,
                        subkeys=subkeys,
                        icon_bind=cand_bind,
                        tag_bits=tb,
                    )
                    if ok and (not candidate_owner_ids or oid in candidate_owner_ids):
                        return VerifyResult(
                            verified=True,
                            tier=Tier.TIER1,
                            owner_id=oid,
                            regime=params.regime,
                            n_anchors_extracted=n_hat,
                            n_anchors_matched=n_hyp,
                            indel_used=indel_delta,
                            hypotheses_tested=hyp_count,
                            icon_bind_matched=cand_bind,
                        )
                elif t_try == Tier.TIER2:
                    tb = tag_bits_override if tag_bits_override is not None else 64
                    ok, oid, iid, _ = decode_verify_tier2_slots(
                        slot_margins=margins,
                        erased_slots=erased_slots,
                        subkeys=subkeys,
                        icon_bind=cand_bind,
                        tag_bits=tb,
                    )
                    if ok and (not candidate_owner_ids or oid in candidate_owner_ids):
                        return VerifyResult(
                            verified=True,
                            tier=Tier.TIER2,
                            owner_id=oid,
                            icon_id=iid,
                            regime=params.regime,
                            n_anchors_extracted=n_hat,
                            n_anchors_matched=n_hyp,
                            indel_used=indel_delta,
                            hypotheses_tested=hyp_count,
                            icon_bind_matched=cand_bind,
                        )

    return VerifyResult(
        verified=False,
        regime=params.regime,
        n_anchors_extracted=n_hat,
        hypotheses_tested=hyp_count,
    )
