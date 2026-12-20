"""Reed-Solomon ECC wrappers over GF(2^4) RS(15,11) and GF(2^8) RS(16,12) via reedsolo."""

from __future__ import annotations

from typing import List, Optional, Sequence

from reedsolo import RSCodec, ReedSolomonError


def bits_to_symbols(bits: Sequence[int], bits_per_sym: int) -> List[int]:
    if len(bits) % bits_per_sym != 0:
        raise ValueError(f"bit length {len(bits)} not divisible by {bits_per_sym}")
    syms: List[int] = []
    for i in range(0, len(bits), bits_per_sym):
        val = 0
        for b in bits[i : i + bits_per_sym]:
            val = (val << 1) | (b & 1)
        syms.append(val)
    return syms


def symbols_to_bits(syms: Sequence[int], bits_per_sym: int) -> List[int]:
    bits: List[int] = []
    for s in syms:
        for shift in range(bits_per_sym - 1, -1, -1):
            bits.append((int(s) >> shift) & 1)
    return bits


class RS15_11_GF16:
    """Nibble-level RS(15, 11) over GF(2^4), prim=0x13 (44 data bits -> 60 codeword bits)."""

    DATA_BITS = 44
    CW_BITS = 60
    BITS_PER_SYM = 4
    NSYM = 4
    NSIZE = 15

    def __init__(self) -> None:
        self._codec = RSCodec(nsym=self.NSYM, nsize=self.NSIZE, c_exp=4, prim=0x13)

    def encode_bits(self, data_bits: Sequence[int]) -> List[int]:
        if len(data_bits) != self.DATA_BITS:
            raise ValueError(f"Expected {self.DATA_BITS} data bits, got {len(data_bits)}")
        data_syms = bits_to_symbols(data_bits, self.BITS_PER_SYM)
        cw = self._codec.encode(data_syms)
        return symbols_to_bits(list(cw), self.BITS_PER_SYM)

    def decode_bits(
        self, cw_bits: Sequence[int], erase_sym_pos: Optional[Sequence[int]] = None
    ) -> Optional[List[int]]:
        if len(cw_bits) != self.CW_BITS:
            raise ValueError(f"Expected {self.CW_BITS} codeword bits, got {len(cw_bits)}")
        cw_syms = bytearray(bits_to_symbols(cw_bits, self.BITS_PER_SYM))
        try:
            if erase_sym_pos and len(erase_sym_pos) <= self.NSYM:
                dec = self._codec.decode(cw_syms, erase_pos=list(erase_sym_pos))[0]
            else:
                dec = self._codec.decode(cw_syms)[0]
        except (ReedSolomonError, ZeroDivisionError, IndexError, ValueError):
            return None
        return symbols_to_bits(list(dec), self.BITS_PER_SYM)


class RS16_12_GF256:
    """Byte-level RS(16, 12) over GF(2^8) (96 data bits -> 128 codeword bits)."""

    DATA_BITS = 96
    CW_BITS = 128
    BITS_PER_SYM = 8
    NSYM = 4
    NSIZE = 16

    def __init__(self) -> None:
        self._codec = RSCodec(nsym=self.NSYM, nsize=self.NSIZE, c_exp=8)

    def encode_bits(self, data_bits: Sequence[int]) -> List[int]:
        if len(data_bits) != self.DATA_BITS:
            raise ValueError(f"Expected {self.DATA_BITS} data bits, got {len(data_bits)}")
        data_bytes = bytes(bits_to_symbols(data_bits, self.BITS_PER_SYM))
        cw = self._codec.encode(data_bytes)
        return symbols_to_bits(list(cw), self.BITS_PER_SYM)

    def decode_bits(
        self, cw_bits: Sequence[int], erase_sym_pos: Optional[Sequence[int]] = None
    ) -> Optional[List[int]]:
        if len(cw_bits) != self.CW_BITS:
            raise ValueError(f"Expected {self.CW_BITS} codeword bits, got {len(cw_bits)}")
        cw_bytes = bytearray(bits_to_symbols(cw_bits, self.BITS_PER_SYM))
        try:
            if erase_sym_pos and len(erase_sym_pos) <= self.NSYM:
                dec = self._codec.decode(cw_bytes, erase_pos=list(erase_sym_pos))[0]
            else:
                dec = self._codec.decode(cw_bytes)[0]
        except (ReedSolomonError, ZeroDivisionError, IndexError, ValueError):
            return None
        return symbols_to_bits(list(dec), self.BITS_PER_SYM)
