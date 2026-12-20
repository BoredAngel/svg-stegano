"""B4: Plaintext DOM data-* attribute control baseline (StegoToolkit-style, Guardrail #4)."""

from __future__ import annotations

import base64
import struct
from typing import Optional, Sequence

from lxml import etree

from ..config import Tier, WatermarkConfig
from ..crypto import compute_tier2_mac, constant_time_int_eq, derive_subkeys
from .b0_naive_qim import BaselineEmbedResult, BaselineVerifyResult

_ATTR_NAME = "data-wm"
_STATIC_BIND = b"b4-data-attr-000"


def embed_b4(
    svg_data: bytes | str,
    k_master: bytes,
    owner_id: int,
    icon_id: int = 0,
    config: Optional[WatermarkConfig] = None,
) -> BaselineEmbedResult:
    raw = svg_data.encode("utf-8") if isinstance(svg_data, str) else svg_data
    root = etree.fromstring(raw, parser=etree.XMLParser(recover=True))
    subkeys = derive_subkeys(k_master, _STATIC_BIND)
    mac = compute_tier2_mac(subkeys.k_mac, owner_id, icon_id, _STATIC_BIND, tag_bits=64)
    blob = struct.pack(">HHQ", owner_id & 0xFFFF, icon_id & 0xFFFF, mac)
    root.set(_ATTR_NAME, base64.urlsafe_b64encode(blob).decode("ascii"))
    return BaselineEmbedResult(
        "OK", etree.tostring(root, encoding="utf-8", xml_declaration=False), Tier.TIER2, 0, [], 0.0
    )


def verify_b4(
    svg_data: bytes | str,
    k_master: bytes,
    candidate_owner_ids: Optional[Sequence[int]] = None,
    config: Optional[WatermarkConfig] = None,
    expected_bits: Optional[Sequence[int]] = None,
) -> BaselineVerifyResult:
    raw = svg_data.encode("utf-8") if isinstance(svg_data, str) else svg_data
    root = etree.fromstring(raw, parser=etree.XMLParser(recover=True))
    val = root.get(_ATTR_NAME)
    if not val:
        return BaselineVerifyResult(False, Tier.TIER2, raw_ber=1.0)
    try:
        blob = base64.urlsafe_b64decode(val.encode("ascii"))
        if len(blob) != 12:
            return BaselineVerifyResult(False, Tier.TIER2, raw_ber=1.0)
        owner_id, icon_id, rx_mac = struct.unpack(">HHQ", blob)
    except Exception:
        return BaselineVerifyResult(False, Tier.TIER2, raw_ber=1.0)
    subkeys = derive_subkeys(k_master, _STATIC_BIND)
    exp_mac = compute_tier2_mac(subkeys.k_mac, owner_id, icon_id, _STATIC_BIND, tag_bits=64)
    ok = constant_time_int_eq(rx_mac, exp_mac, n_bytes=8)
    return BaselineVerifyResult(
        ok, Tier.TIER2, owner_id=owner_id if ok else None, icon_id=icon_id if ok else None, raw_ber=0.0 if ok else 1.0
    )
