"""Three-tier payload framing, union-bounded Tier 0 thresholds, and soft-decision combining."""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Set, Tuple

from .crypto import (
    Subkeys,
    compute_tier0_bits,
    compute_tier1_mac,
    compute_tier2_mac,
    constant_time_int_eq,
)
from .ecc import RS15_11_GF16, RS16_12_GF256

_RS16 = RS15_11_GF16()
_RS256 = RS16_12_GF256()


def int_to_bits(val: int, width: int) -> List[int]:
    return [(val >> shift) & 1 for shift in range(width - 1, -1, -1)]


def bits_to_int(bits: Sequence[int]) -> int:
    v = 0
    for b in bits:
        v = (v << 1) | (b & 1)
    return v


def tier0_threshold(
    n_anchors: int,
    alpha: float = 1e-4,
    g_cand: int = 4,
    n_owners: int = 1,
    max_indel: int = 1,
) -> Tuple[int, float]:
    """Compute smallest Hamming agreement threshold tau_H satisfying union-bounded FPR <= alpha.

    H_tot = g_cand * H_indel * n_owners, where H_indel = 2*N + 2 for delta=1 (1 for delta=0).
    """
    n_bits = 2 * n_anchors
    h_indel = (2 * n_anchors + 2) if max_indel >= 1 else 1
    h_tot = g_cand * h_indel * max(1, n_owners)
    denom = float(1 << n_bits)

    cum_tail = 0.0
    best_tau = n_bits
    best_bound = h_tot / denom
    for k in range(n_bits, -1, -1):
        p_k = math.comb(n_bits, k) / denom
        if h_tot * (cum_tail + p_k) <= alpha:
            cum_tail += p_k
            best_tau = k
            best_bound = h_tot * cum_tail
        else:
            break
    return best_tau, best_bound


def repeat_bits(cw_bits: Sequence[int], n_slots: int) -> List[int]:
    cw_len = len(cw_bits)
    return [cw_bits[i % cw_len] for i in range(n_slots)]


def combine_soft_margins(
    slot_margins: Sequence[float],
    cw_len: int,
    erased_slots: Set[int],
    bits_per_sym: int,
) -> Tuple[List[int], List[int]]:
    """Combine cyclic soft margins into codeword bits and truly-erased symbol positions.

    Positive margin favors 0, negative favors 1. A codeword bit is only marked erased
    if ALL slots repeating that bit position were erased.
    """
    sums = [0.0] * cw_len
    valid_counts = [0] * cw_len

    for slot_idx, margin in enumerate(slot_margins):
        bit_pos = slot_idx % cw_len
        if slot_idx in erased_slots:
            continue
        sums[bit_pos] += margin
        valid_counts[bit_pos] += 1

    cw_bits = [0 if sums[i] >= 0.0 else 1 for i in range(cw_len)]
    erased_syms = sorted(
        {i // bits_per_sym for i in range(cw_len) if valid_counts[i] == 0}
    )
    return cw_bits, erased_syms


def encode_tier0_slots(subkeys: Subkeys, owner_id: int, n_anchors: int) -> List[int]:
    return compute_tier0_bits(subkeys.k_zero, owner_id, 2 * n_anchors)


def verify_tier0_slots(
    slot_margins: Sequence[float],
    erased_slots: Set[int],
    subkeys: Subkeys,
    owner_id: int,
    n_anchors: int,
    alpha: float = 1e-4,
    g_cand: int = 4,
    n_owners: int = 1,
    max_indel: int = 1,
) -> Tuple[bool, int, int]:
    """Verify Tier 0 zero-bit ownership sequence. Returns (ok, matches, threshold)."""
    n_bits = 2 * n_anchors
    expected = compute_tier0_bits(subkeys.k_zero, owner_id, n_bits)
    tau_h, _ = tier0_threshold(n_anchors, alpha=alpha, g_cand=g_cand, n_owners=n_owners, max_indel=max_indel)
    matches = 0
    for i in range(n_bits):
        if i in erased_slots:
            continue
        obs = 0 if slot_margins[i] >= 0.0 else 1
        if obs == expected[i]:
            matches += 1
    return (matches >= tau_h), matches, tau_h


def encode_tier1_slots(
    subkeys: Subkeys, owner_id: int, icon_bind: bytes, n_anchors: int, tag_bits: int = 32
) -> List[int]:
    """Encode Tier 1: 12-bit owner_id || 32-bit HMAC -> RS(15,11) (60 bits) -> repeated to 2N."""
    mac = compute_tier1_mac(subkeys.k_mac, owner_id, icon_bind, tag_bits=tag_bits)
    if tag_bits < 32:
        mac = mac << (32 - tag_bits)
    data_bits = int_to_bits(owner_id & 0x0FFF, 12) + int_to_bits(mac, 32)
    cw_bits = _RS16.encode_bits(data_bits)
    return repeat_bits(cw_bits, 2 * n_anchors)


def decode_verify_tier1_slots(
    slot_margins: Sequence[float],
    erased_slots: Set[int],
    subkeys: Subkeys,
    icon_bind: bytes,
    tag_bits: int = 32,
) -> Tuple[bool, Optional[int], bool]:
    """Decode Tier 1 RS(15,11) and verify truncated HMAC. Returns (verified, owner_id, rs_ok)."""
    cw_bits, erased_syms = combine_soft_margins(
        slot_margins, RS15_11_GF16.CW_BITS, erased_slots, RS15_11_GF16.BITS_PER_SYM
    )
    dec_bits = _RS16.decode_bits(cw_bits, erase_sym_pos=erased_syms if erased_syms else None)
    if dec_bits is None:
        return False, None, False
    owner_id = bits_to_int(dec_bits[:12])
    rx_mac_full = bits_to_int(dec_bits[12:44])
    rx_mac = rx_mac_full >> (32 - tag_bits)
    exp_mac = compute_tier1_mac(subkeys.k_mac, owner_id, icon_bind, tag_bits=tag_bits)
    ok = constant_time_int_eq(rx_mac, exp_mac, n_bytes=4)
    return ok, owner_id, True


def encode_tier2_slots(
    subkeys: Subkeys,
    owner_id: int,
    icon_id: int,
    icon_bind: bytes,
    n_anchors: int,
    tag_bits: int = 64,
) -> List[int]:
    """Encode Tier 2: 16-bit owner_id || 16-bit icon_id || 64-bit HMAC -> RS(16,12) (128 bits)."""
    mac = compute_tier2_mac(subkeys.k_mac, owner_id, icon_id, icon_bind, tag_bits=tag_bits)
    if tag_bits < 64:
        mac = mac << (64 - tag_bits)
    data_bits = (
        int_to_bits(owner_id & 0xFFFF, 16)
        + int_to_bits(icon_id & 0xFFFF, 16)
        + int_to_bits(mac, 64)
    )
    cw_bits = _RS256.encode_bits(data_bits)
    return repeat_bits(cw_bits, 2 * n_anchors)


def decode_verify_tier2_slots(
    slot_margins: Sequence[float],
    erased_slots: Set[int],
    subkeys: Subkeys,
    icon_bind: bytes,
    tag_bits: int = 64,
) -> Tuple[bool, Optional[int], Optional[int], bool]:
    """Decode Tier 2 RS(16,12) and verify HMAC. Returns (verified, owner_id, icon_id, rs_ok)."""
    cw_bits, erased_syms = combine_soft_margins(
        slot_margins, RS16_12_GF256.CW_BITS, erased_slots, RS16_12_GF256.BITS_PER_SYM
    )
    dec_bits = _RS256.decode_bits(cw_bits, erase_sym_pos=erased_syms if erased_syms else None)
    if dec_bits is None:
        return False, None, None, False
    owner_id = bits_to_int(dec_bits[:16])
    icon_id = bits_to_int(dec_bits[16:32])
    rx_mac_full = bits_to_int(dec_bits[32:96])
    rx_mac = rx_mac_full >> (64 - tag_bits)
    exp_mac = compute_tier2_mac(subkeys.k_mac, owner_id, icon_id, icon_bind, tag_bits=tag_bits)
    ok = constant_time_int_eq(rx_mac, exp_mac, n_bytes=8)
    return ok, owner_id, icon_id, True
