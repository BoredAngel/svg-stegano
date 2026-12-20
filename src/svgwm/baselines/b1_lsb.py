"""B1: Coordinate Last-Digit / LSB baseline (svgsteg-style)."""

from __future__ import annotations

import copy
import re
from typing import List, Optional, Sequence

from lxml import etree

from ..config import Tier, WatermarkConfig
from ..crypto import derive_subkeys
from ..payload import (
    decode_verify_tier1_slots,
    decode_verify_tier2_slots,
    encode_tier0_slots,
    encode_tier1_slots,
    encode_tier2_slots,
    verify_tier0_slots,
)
from .b0_naive_qim import BaselineEmbedResult, BaselineVerifyResult

_NUM_RE = re.compile(r"[+-]?(?:\d+\.\d+|\d+|\.\d+)(?:[eE][+-]?\d+)?")
_STATIC_BIND = b"b1-lsb-static-00"


def _extract_path_numbers(root: etree._Element) -> List[tuple]:
    """Return [(elem, attr, matches_list), ...] across <path d> elements."""
    entries = []
    for elem in root.iter():
        tag = elem.tag.split("}", 1)[-1].lower() if isinstance(elem.tag, str) else ""
        if tag == "path" and elem.get("d"):
            d = elem.get("d")
            matches = list(_NUM_RE.finditer(d))
            if matches:
                entries.append((elem, d, matches))
    return entries


def _embed_last_digit(val_str: str, bit: int, dec_places: int = 3) -> str:
    val = float(val_str)
    scaled = int(round(val * (10 ** dec_places)))
    if (abs(scaled) % 2) != bit:
        scaled += 1 if scaled >= 0 else -1
    return f"{scaled / (10 ** dec_places):.{dec_places}f}"


def _extract_last_digit_bit(val_str: str, dec_places: int = 3) -> int:
    val = float(val_str)
    scaled = int(round(val * (10 ** dec_places)))
    return abs(scaled) % 2


def embed_b1(
    svg_data: bytes | str,
    k_master: bytes,
    owner_id: int,
    icon_id: int = 0,
    config: Optional[WatermarkConfig] = None,
) -> BaselineEmbedResult:
    cfg = config or WatermarkConfig()
    raw = svg_data.encode("utf-8") if isinstance(svg_data, str) else svg_data
    root = etree.fromstring(raw, parser=etree.XMLParser(recover=True))
    entries = _extract_path_numbers(root)
    total_nums = sum(len(m) for _, _, m in entries)
    n_equiv = total_nums // 2
    tier = cfg.tier_for_anchors(n_equiv)
    if tier == Tier.BELOW_FLOOR:
        return BaselineEmbedResult("UNWATERMARKABLE", None, Tier.BELOW_FLOOR, n_equiv, [])

    subkeys = derive_subkeys(k_master, _STATIC_BIND)
    if tier == Tier.TIER0:
        bits = encode_tier0_slots(subkeys, owner_id, n_equiv)
    elif tier == Tier.TIER1:
        bits = encode_tier1_slots(subkeys, owner_id, _STATIC_BIND, n_equiv)
    else:
        bits = encode_tier2_slots(subkeys, owner_id, icon_id, _STATIC_BIND, n_equiv)

    bit_idx = 0
    for elem, d, matches in entries:
        out_parts = []
        last_end = 0
        for m in matches:
            out_parts.append(d[last_end : m.start()])
            if bit_idx < len(bits):
                out_parts.append(_embed_last_digit(m.group(0), bits[bit_idx], dec_places=3))
                bit_idx += 1
            else:
                out_parts.append(m.group(0))
            last_end = m.end()
        out_parts.append(d[last_end:])
        elem.set("d", "".join(out_parts))

    return BaselineEmbedResult(
        "OK", etree.tostring(root, encoding="utf-8", xml_declaration=False), tier, n_equiv, bits, 0.001
    )


def verify_b1(
    svg_data: bytes | str,
    k_master: bytes,
    candidate_owner_ids: Optional[Sequence[int]] = None,
    config: Optional[WatermarkConfig] = None,
    expected_bits: Optional[Sequence[int]] = None,
) -> BaselineVerifyResult:
    cfg = config or WatermarkConfig()
    raw = svg_data.encode("utf-8") if isinstance(svg_data, str) else svg_data
    root = etree.fromstring(raw, parser=etree.XMLParser(recover=True))
    entries = _extract_path_numbers(root)
    obs_bits: List[int] = []
    for _, _, matches in entries:
        for m in matches:
            obs_bits.append(_extract_last_digit_bit(m.group(0), dec_places=3))

    n_equiv = len(obs_bits) // 2
    tier = cfg.tier_for_anchors(n_equiv)
    if tier == Tier.BELOW_FLOOR:
        return BaselineVerifyResult(False)

    obs_bits = obs_bits[: 2 * n_equiv]
    raw_ber = None
    if expected_bits is not None and len(expected_bits) == len(obs_bits):
        raw_ber = sum(int(a != b) for a, b in zip(obs_bits, expected_bits)) / len(obs_bits)

    margins = [1.0 if b == 0 else -1.0 for b in obs_bits]
    subkeys = derive_subkeys(k_master, _STATIC_BIND)

    if tier == Tier.TIER0:
        if not candidate_owner_ids:
            return BaselineVerifyResult(False, Tier.TIER0, raw_ber=raw_ber)
        for oid in candidate_owner_ids:
            ok, _, _ = verify_tier0_slots(margins, set(), subkeys, oid, n_equiv, g_cand=1, max_indel=0)
            if ok:
                return BaselineVerifyResult(True, Tier.TIER0, owner_id=oid, raw_ber=raw_ber)
        return BaselineVerifyResult(False, Tier.TIER0, raw_ber=raw_ber)

    if tier == Tier.TIER1:
        ok, oid, _ = decode_verify_tier1_slots(margins, set(), subkeys, _STATIC_BIND)
        return BaselineVerifyResult(ok, Tier.TIER1, owner_id=oid if ok else None, raw_ber=raw_ber)

    ok, oid, iid, _ = decode_verify_tier2_slots(margins, set(), subkeys, _STATIC_BIND)
    return BaselineVerifyResult(
        ok, Tier.TIER2, owner_id=oid if ok else None, icon_id=iid if ok else None, raw_ber=raw_ber
    )
