"""Cryptographic primitives: HKDF-SHA256 hierarchy, rejection-sampled PRF/permutation, truncated HMAC."""

from __future__ import annotations

import hashlib
import hmac
import struct
from dataclasses import dataclass
from typing import List

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

PROTOCOL_SALT = b"svgwm-v1-salt"


@dataclass(frozen=True)
class Subkeys:
    k_perm: bytes
    k_dither: bytes
    k_mac: bytes
    k_zero: bytes


def _hkdf_expand(k_master: bytes, info: bytes, length: int = 32) -> bytes:
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=length,
        salt=PROTOCOL_SALT,
        info=info,
    )
    return hkdf.derive(k_master)


def derive_subkeys(k_master: bytes, icon_bind: bytes) -> Subkeys:
    """Derive domain-separated per-icon subkeys via HKDF-SHA256 (§4.5)."""
    return Subkeys(
        k_perm=_hkdf_expand(k_master, b"svgwm-v1|perm|" + icon_bind, 32),
        k_dither=_hkdf_expand(k_master, b"svgwm-v1|dither|" + icon_bind, 32),
        k_mac=_hkdf_expand(k_master, b"svgwm-v1|mac", 32),
        k_zero=_hkdf_expand(k_master, b"svgwm-v1|tier0|" + icon_bind, 32),
    )


class _HmacDrbg:
    """Deterministic counter-mode HMAC-SHA256 byte stream for unbiased sampling."""

    def __init__(self, key: bytes, domain: bytes = b"") -> None:
        self._key = key
        self._domain = domain
        self._counter = 0
        self._buf = b""
        self._pos = 0

    def next_u32(self) -> int:
        if self._pos + 4 > len(self._buf):
            block = hmac.new(
                self._key, self._domain + struct.pack(">I", self._counter), hashlib.sha256
            ).digest()
            self._counter += 1
            self._buf = block
            self._pos = 0
        val = struct.unpack(">I", self._buf[self._pos : self._pos + 4])[0]
        self._pos += 4
        return val

    def randbelow(self, upper: int) -> int:
        """Unbiased rejection sampling in [0, upper)."""
        if upper <= 1:
            return 0
        limit = (1 << 32) - ((1 << 32) % upper)
        while True:
            x = self.next_u32()
            if x < limit:
                return x % upper


def derive_permutation(k_perm: bytes, n: int) -> List[int]:
    """Deterministic rejection-sampled Fisher-Yates permutation of [0..n-1]."""
    perm = list(range(n))
    drbg = _HmacDrbg(k_perm, domain=struct.pack(">I", n))
    for i in range(n - 1, 0, -1):
        j = drbg.randbelow(i + 1)
        perm[i], perm[j] = perm[j], perm[i]
    return perm


def derive_dithers(k_dither: bytes, n_slots: int, mod_2m: int) -> List[int]:
    """Derive uniform per-slot integer dithers r_k in {0, ..., 2m - 1}."""
    if mod_2m <= 1:
        return [0] * n_slots
    limit = (1 << 32) - ((1 << 32) % mod_2m)
    out: List[int] = []
    for k in range(n_slots):
        attempt = 0
        while True:
            digest = hmac.new(k_dither, struct.pack(">II", k, attempt), hashlib.sha256).digest()
            val = struct.unpack(">I", digest[:4])[0]
            if val < limit:
                out.append(val % mod_2m)
                break
            attempt += 1
    return out


def derive_continuous_dithers(k_dither: bytes, n_slots: int, delta_vb: float) -> List[float]:
    """Continuous uniform float dithers in [-Delta_vb/2, Delta_vb/2) for baseline B0."""
    out: List[float] = []
    for k in range(n_slots):
        digest = hmac.new(k_dither, struct.pack(">II", k, 0), hashlib.sha256).digest()
        u = struct.unpack(">I", digest[:4])[0] / float(1 << 32)  # in [0, 1)
        out.append((u - 0.5) * delta_vb)
    return out


def compute_tier0_bits(k_zero: bytes, owner_id: int, n_bits: int) -> List[int]:
    """Generate keyed zero-bit ownership sequence w of length n_bits."""
    bits: List[int] = []
    block_idx = 0
    prefix = b"t0|" + struct.pack(">HH", owner_id & 0xFFFF, n_bits)
    while len(bits) < n_bits:
        digest = hmac.new(k_zero, prefix + struct.pack(">I", block_idx), hashlib.sha256).digest()
        block_idx += 1
        for byte in digest:
            for shift in range(7, -1, -1):
                bits.append((byte >> shift) & 1)
                if len(bits) == n_bits:
                    return bits
    return bits


def compute_tier1_mac(k_mac: bytes, owner_id: int, icon_bind: bytes, tag_bits: int = 32) -> int:
    """Truncated HMAC-SHA256 for Tier 1: 't1|' || owner_id (12-bit) || '|' || icon_bind."""
    msg = b"t1|" + struct.pack(">H", owner_id & 0x0FFF) + b"|" + icon_bind
    digest = hmac.new(k_mac, msg, hashlib.sha256).digest()
    full_u64 = struct.unpack(">Q", digest[:8])[0]
    return full_u64 >> (64 - tag_bits)


def compute_tier2_mac(
    k_mac: bytes, owner_id: int, icon_id: int, icon_bind: bytes, tag_bits: int = 64
) -> int:
    """Truncated HMAC-SHA256 for Tier 2: 't2|' || owner_id (16b) || icon_id (16b) || '|' || icon_bind."""
    msg = b"t2|" + struct.pack(">HH", owner_id & 0xFFFF, icon_id & 0xFFFF) + b"|" + icon_bind
    digest = hmac.new(k_mac, msg, hashlib.sha256).digest()
    full_u64 = struct.unpack(">Q", digest[:8])[0]
    return full_u64 >> (64 - tag_bits)


def constant_time_int_eq(a: int, b: int, n_bytes: int = 8) -> bool:
    return hmac.compare_digest(a.to_bytes(n_bytes, "big"), b.to_bytes(n_bytes, "big"))
