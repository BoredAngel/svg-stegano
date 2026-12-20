"""Thin CLI for svgwm: `svgwm embed` and `svgwm verify`."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .codec import embed_svg, verify_svg
from .config import WatermarkConfig


def _parse_key(key_str: str) -> bytes:
    if len(key_str) == 64:
        try:
            return bytes.fromhex(key_str)
        except ValueError:
            pass
    return hashlib.sha256(key_str.encode("utf-8")).digest()


def main(argv: list[str] | None = None) -> int:
    try:
        return _run(argv)
    except ValueError as exc:
        print(f"svgwm: {exc}", file=sys.stderr)
        return 1


def _run(argv: list[str] | None) -> int:
    parser = argparse.ArgumentParser(prog="svgwm", description="Optimizer-aware authenticated SVG watermarking")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_emb = sub.add_parser("embed", help="Embed an authenticated watermark into an SVG")
    p_emb.add_argument("input", type=Path)
    p_emb.add_argument("output", type=Path)
    p_emb.add_argument("--key", required=True, help="Hex 32-byte key or passphrase")
    p_emb.add_argument("--owner-id", type=int, required=True)
    p_emb.add_argument("--icon-id", type=int, default=0)
    p_emb.add_argument("--precision", type=int, default=2)
    p_emb.add_argument("--max-indel", type=int, default=1)
    p_emb.add_argument("--quadrant-bind", action="store_true")

    p_ver = sub.add_parser("verify", help="Verify an SVG watermark")
    p_ver.add_argument("input", type=Path)
    p_ver.add_argument("--key", required=True, help="Hex 32-byte key or passphrase")
    p_ver.add_argument("--owner-id", type=int, default=None, help="Candidate owner ID (needed for Tier 0)")
    p_ver.add_argument("--precision", type=int, default=2)
    p_ver.add_argument("--max-indel", type=int, default=1)
    p_ver.add_argument("--quadrant-bind", action="store_true")

    args = parser.parse_args(argv)
    key = _parse_key(args.key)
    cfg = WatermarkConfig(
        decimal_precision=args.precision,
        max_indel=args.max_indel,
        use_quadrant_binding=args.quadrant_bind,
    )

    if args.cmd == "embed":
        res = embed_svg(args.input.read_bytes(), key, args.owner_id, args.icon_id, cfg)
        out = {
            "status": res.status,
            "tier": res.tier.value,
            "regime": res.regime.value if res.regime else None,
            "anchors_initial": res.n_anchors_initial,
            "anchors_final": res.n_anchors_final,
            "pruned": res.pruned_count,
            "icon_bind": res.icon_bind.hex(),
        }
        if res.status == "OK" and res.svg_bytes is not None:
            args.output.write_bytes(res.svg_bytes)
            print(json.dumps(out, indent=2))
            return 0
        print(json.dumps(out, indent=2), file=sys.stderr)
        return 1

    owners = [args.owner_id] if args.owner_id is not None else None
    vres = verify_svg(args.input.read_bytes(), key, candidate_owner_ids=owners, config=cfg)
    out = {
        "verified": vres.verified,
        "tier": vres.tier.value if vres.tier else None,
        "owner_id": vres.owner_id,
        "icon_id": vres.icon_id,
        "regime": vres.regime.value if vres.regime else None,
        "anchors_extracted": vres.n_anchors_extracted,
        "indel_used": vres.indel_used,
        "hypotheses_tested": vres.hypotheses_tested,
    }
    print(json.dumps(out, indent=2))
    return 0 if vres.verified else 2


if __name__ == "__main__":
    raise SystemExit(main())
