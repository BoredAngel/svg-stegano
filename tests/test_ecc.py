"""Unit tests for reedsolo GF(16) RS(15,11) and GF(256) RS(16,12) coexistence, errors, and erasures."""

from __future__ import annotations

import random

from svgwm.ecc import RS15_11_GF16, RS16_12_GF256


def test_gf16_and_gf256_interleaved_errors_and_erasures():
    rng = random.Random(1234)
    rs16 = RS15_11_GF16()
    rs256 = RS16_12_GF256()

    for _ in range(30):
        msg16 = [rng.randint(0, 1) for _ in range(44)]
        msg256 = [rng.randint(0, 1) for _ in range(96)]

        cw16 = rs16.encode_bits(msg16)
        cw256 = rs256.encode_bits(msg256)
        assert len(cw16) == 60
        assert len(cw256) == 128

        # 2 nibble errors on GF(16) after GF(256) encode
        corrupt16 = list(cw16)
        for sym in rng.sample(range(15), 2):
            corrupt16[sym * 4] ^= 1
            corrupt16[sym * 4 + 3] ^= 1
        assert rs16.decode_bits(corrupt16) == msg16

        # 2 byte errors on GF(256) after GF(16) decode
        corrupt256 = list(cw256)
        for sym in rng.sample(range(16), 2):
            corrupt256[sym * 8 + 1] ^= 1
            corrupt256[sym * 8 + 6] ^= 1
        assert rs256.decode_bits(corrupt256) == msg256

        # 4 symbol erasures on GF(16)
        er16_pos = sorted(rng.sample(range(15), 4))
        er16 = list(cw16)
        for sym in er16_pos:
            for b in range(4):
                er16[sym * 4 + b] = 0
        assert rs16.decode_bits(er16, erase_sym_pos=er16_pos) == msg16

        # 2 erasures + 1 random error on GF(16)
        er_mix = sorted(rng.sample(range(15), 3))
        er_pos, err_sym = er_mix[:2], er_mix[2]
        mix16 = list(cw16)
        for sym in er_pos:
            for b in range(4):
                mix16[sym * 4 + b] = 0
        mix16[err_sym * 4 + 2] ^= 1
        assert rs16.decode_bits(mix16, erase_sym_pos=er_pos) == msg16

        # 4 symbol erasures on GF(256)
        er256_pos = sorted(rng.sample(range(16), 4))
        er256 = list(cw256)
        for sym in er256_pos:
            for b in range(8):
                er256[sym * 8 + b] = 0
        assert rs256.decode_bits(er256, erase_sym_pos=er256_pos) == msg256
