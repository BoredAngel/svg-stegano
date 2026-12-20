"""Unified optimizer & isolated transformation harness for SVGO, Scour, tdewolff/minify, and OXVG."""

from __future__ import annotations

import copy
import json
import random
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from lxml import etree
from scour import scour as scour_mod
from svgelements import Arc, Close, CubicBezier, Line, Move, Path as SvgPath, QuadraticBezier

from svgwm.svg_canonical import SVG_NS, parse_canonical_svg

ROOT = Path(__file__).resolve().parents[1]
SVGO_WORKER = ROOT / "tools" / "svgo" / "run_svgo.mjs"
MINIFY_BIN = ROOT / "tools" / "bin" / "minify.exe"

CORE_TRANSFORMS = [
    "none",
    "svgo_p3",
    "svgo_aggressive",
    "svgo_strip_data",
    "scour_p5",
    "scour_p4",
    "scour_p3_agg",
    "minify_default",
    "minify_prec",
    "oxvg_default",
    "iso_abs_rel_uncomp",
    "iso_merge_paths",
    "iso_transform_wrap",
    "iso_dom_shuffle",
    "iso_decoy_shape",
]

_NUM_RE = re.compile(r"[+-]?(?:\d+\.\d+|\d+|\.\d+)(?:[eE][+-]?\d+)?")


class NodeOptimizerWorker:
    """Persistent Node.js worker for SVGO v4.1.0 and experimental @oxvg/napi v0.0.10."""

    def __init__(self) -> None:
        self._proc: Optional[subprocess.Popen] = None
        self._next_id = 1

    def _ensure_started(self) -> None:
        if self._proc is None or self._proc.poll() is not None:
            self._proc = subprocess.Popen(
                ["node", str(SVGO_WORKER)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            )

    def run(self, svg_str: str, mode: str) -> str:
        self._ensure_started()
        assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
        req_id = self._next_id
        self._next_id += 1
        tool = "oxvg" if mode == "oxvg_default" else "svgo"
        req = json.dumps({"id": req_id, "tool": tool, "mode": mode, "svg": svg_str})
        self._proc.stdin.write(req + "\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line:
            err = self._proc.stderr.read() if self._proc.stderr else ""
            raise RuntimeError(f"Node worker exited unexpectedly: {err}")
        resp = json.loads(line)
        if not resp.get("ok"):
            raise RuntimeError(f"Node worker error ({mode}): {resp.get('error')}")
        return resp["svg"]

    def close(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                self._proc.wait(timeout=5)
            except Exception:
                self._proc.kill()
        self._proc = None

    def __enter__(self) -> "NodeOptimizerWorker":
        self._ensure_started()
        return self

    def __exit__(self, *args) -> None:
        self.close()


def run_scour(svg_str: str, digits: int = 5, aggressive: bool = False) -> str:
    """Run Scour v0.38.2 in-process (digits = significant digits, matching CLI -p)."""
    opts = scour_mod.generateDefaultOptions()
    opts.digits = digits
    opts.cdigits = digits
    opts.quiet = True
    opts.show_progress = False
    if aggressive:
        opts.strip_ids = True
        opts.shorten_ids = True
        opts.strip_comments = True
        opts.strip_xml_prolog = True
        opts.remove_metadata = True
        opts.remove_descriptive_elements = True
    out = scour_mod.scourString(svg_str, opts)
    if isinstance(out, bytes):
        return out.decode("utf-8")
    return out


def run_minify(svg_str: str, precision: int = 0) -> str:
    """Run tdewolff/minify v2.25.0 (--svg-precision = significant digits; 0 = exact)."""
    cmd = [str(MINIFY_BIN), "--type", "image/svg+xml", f"--svg-precision={precision}"]
    res = subprocess.run(
        cmd,
        input=svg_str.encode("utf-8"),
        capture_output=True,
        timeout=15,
    )
    if res.returncode != 0:
        raise RuntimeError(f"minify failed: {res.stderr.decode('utf-8', errors='replace')}")
    return res.stdout.decode("utf-8")


def round_std_svg(svg_str: str, precision: int) -> str:
    """Standard decimal rounding of all numeric values inside <path d> attributes."""
    root = etree.fromstring(svg_str.encode("utf-8"), parser=etree.XMLParser(recover=True))

    def _fmt(m: re.Match) -> str:
        val = float(m.group(0))
        if precision <= 0:
            return str(int(round(val)))
        s = f"{round(val, precision):.{precision}f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s

    for elem in root.iter():
        tag = elem.tag.split("}", 1)[-1].lower() if isinstance(elem.tag, str) else ""
        if tag == "path" and elem.get("d"):
            elem.set("d", _NUM_RE.sub(_fmt, elem.get("d")))
    return etree.tostring(root, encoding="utf-8", xml_declaration=False).decode("utf-8")


def _fmt_p(val: float, p: int) -> str:
    if p <= 0:
        return str(int(round(val)))
    s = f"{round(val, p):.{p}f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def iso_abs_rel_uncomp(svg_str: str, precision: int) -> str:
    """Uncompensated abs -> rel path conversion rounded independently per segment delta.

    Directly validates the precision-aligned coset theorem: grid-aligned coordinates have
    exact differences on 10^-p Z (0 drift), whereas unaligned floats accumulate random-walk drift!
    """
    root = etree.fromstring(svg_str.encode("utf-8"), parser=etree.XMLParser(recover=True))
    for elem in root.iter():
        tag = elem.tag.split("}", 1)[-1].lower() if isinstance(elem.tag, str) else ""
        if tag != "path" or not elem.get("d"):
            continue
        path = SvgPath(elem.get("d"))
        parts: List[str] = []
        cur = 0j
        sub_start = 0j
        for seg in path:
            if isinstance(seg, Move) and seg.end is not None:
                end = complex(seg.end.x, seg.end.y)
                if not parts:
                    parts.append(f"M{_fmt_p(end.real, precision)} {_fmt_p(end.imag, precision)}")
                else:
                    dx, dy = end.real - cur.real, end.imag - cur.imag
                    parts.append(f"m{_fmt_p(dx, precision)} {_fmt_p(dy, precision)}")
                cur = end
                sub_start = end
            elif isinstance(seg, Line) and seg.end is not None:
                end = complex(seg.end.x, seg.end.y)
                dx, dy = end.real - cur.real, end.imag - cur.imag
                parts.append(f"l{_fmt_p(dx, precision)} {_fmt_p(dy, precision)}")
                cur = end
            elif isinstance(seg, CubicBezier) and seg.end is not None:
                c1 = complex(seg.control1.x, seg.control1.y)
                c2 = complex(seg.control2.x, seg.control2.y)
                end = complex(seg.end.x, seg.end.y)
                parts.append(
                    f"c{_fmt_p(c1.real - cur.real, precision)} {_fmt_p(c1.imag - cur.imag, precision)} "
                    f"{_fmt_p(c2.real - cur.real, precision)} {_fmt_p(c2.imag - cur.imag, precision)} "
                    f"{_fmt_p(end.real - cur.real, precision)} {_fmt_p(end.imag - cur.imag, precision)}"
                )
                cur = end
            elif isinstance(seg, QuadraticBezier) and seg.end is not None:
                c1 = complex(seg.control.x, seg.control.y)
                end = complex(seg.end.x, seg.end.y)
                parts.append(
                    f"q{_fmt_p(c1.real - cur.real, precision)} {_fmt_p(c1.imag - cur.imag, precision)} "
                    f"{_fmt_p(end.real - cur.real, precision)} {_fmt_p(end.imag - cur.imag, precision)}"
                )
                cur = end
            elif isinstance(seg, Arc) and seg.end is not None:
                end = complex(seg.end.x, seg.end.y)
                rot = float(seg.get_rotation().as_degrees)
                la = 1 if abs(float(seg.delta)) > 180.0 else 0
                sw = 1 if float(seg.sweep) >= 0.0 else 0
                parts.append(
                    f"a{_fmt_p(abs(seg.rx), precision)} {_fmt_p(abs(seg.ry), precision)} {_fmt_p(rot, precision)} "
                    f"{la} {sw} {_fmt_p(end.real - cur.real, precision)} {_fmt_p(end.imag - cur.imag, precision)}"
                )
                cur = end
            elif isinstance(seg, Close):
                parts.append("z")
                cur = sub_start
        if parts:
            elem.set("d", "".join(parts))
    return etree.tostring(root, encoding="utf-8", xml_declaration=False).decode("utf-8")


def iso_transform_wrap(svg_str: str, node_worker: NodeOptimizerWorker, is_integer_regime: bool) -> str:
    """Wrap SVG children in a translated <g> and bake via SVGO p3 (preserving viewBox shift cleanly)."""
    # Use a zero-net-displacement translate(+tx,+ty) nested inside translate(-tx,-ty) so world coords stay identical
    # while forcing SVGO's applyTransforms & collapseGroups to rewrite every coordinate!
    tx, ty = (15, -5) if is_integer_regime else (1.5, -0.5)
    root = etree.fromstring(svg_str.encode("utf-8"), parser=etree.XMLParser(recover=True))
    ns = f"{{{SVG_NS}}}" if "}" in str(root.tag) else ""
    children = list(root)
    g_outer = etree.Element(f"{ns}g", attrib={"transform": f"translate({-tx},{-ty})"})
    g_inner = etree.Element(f"{ns}g", attrib={"transform": f"translate({tx},{ty})"})
    for ch in children:
        root.remove(ch)
        g_inner.append(ch)
    g_outer.append(g_inner)
    root.append(g_outer)
    wrapped = etree.tostring(root, encoding="utf-8", xml_declaration=False).decode("utf-8")
    return node_worker.run(wrapped, "svgo_p3")


def iso_dom_shuffle(svg_str: str, seed: int = 42) -> str:
    """Randomly reorder sibling <path> elements or subpaths within a single <path>."""
    root = etree.fromstring(svg_str.encode("utf-8"), parser=etree.XMLParser(recover=True))
    rng = random.Random(seed)
    paths = [el for el in list(root) if isinstance(el.tag, str) and el.tag.split("}", 1)[-1].lower() == "path"]
    if len(paths) >= 2:
        orig_order = list(paths)
        shuffled = list(paths)
        rng.shuffle(shuffled)
        if shuffled == orig_order:
            shuffled = shuffled[1:] + shuffled[:1]
        for p in paths:
            root.remove(p)
        for p in shuffled:
            root.append(p)
    else:
        # Single-path SVG: shuffle subpaths if multiple M commands exist
        for el in root.iter():
            tag = el.tag.split("}", 1)[-1].lower() if isinstance(el.tag, str) else ""
            if tag == "path" and el.get("d"):
                d = el.get("d")
                parts = re.split(r"(?=[M])", d.strip())
                parts = [p for p in parts if p.strip()]
                if len(parts) >= 2:
                    shuf = list(parts)
                    rng.shuffle(shuf)
                    if shuf == parts:
                        shuf = shuf[1:] + shuf[:1]
                    el.set("d", " ".join(shuf))
                    break
    return etree.tostring(root, encoding="utf-8", xml_declaration=False).decode("utf-8")


def iso_decoy_shape(svg_str: str) -> str:
    """Append a visible decoy shape (10% of viewBox size) to test G_curve icon_bind DoS sensitivity."""
    canon = parse_canonical_svg(svg_str)
    vb = canon.viewbox
    s = vb.scale
    x = vb.x0 + 0.05 * s
    y = vb.y0 + 0.05 * s
    w = 0.12 * s
    h = 0.12 * s
    root = copy.deepcopy(canon.root)
    ns = f"{{{SVG_NS}}}" if "}" in str(root.tag) else ""
    decoy = etree.Element(
        f"{ns}rect",
        attrib={"x": f"{x:.2f}", "y": f"{y:.2f}", "width": f"{w:.2f}", "height": f"{h:.2f}", "fill": "#000"},
    )
    root.append(decoy)
    return etree.tostring(root, encoding="utf-8", xml_declaration=False).decode("utf-8")


def apply_transform(
    svg_str: str,
    transform_id: str,
    node_worker: NodeOptimizerWorker,
    is_integer_regime: bool = False,
    seed: int = 42,
) -> str:
    if transform_id == "none":
        return svg_str
    if transform_id in (
        "svgo_p0",
        "svgo_p1",
        "svgo_p2",
        "svgo_p3",
        "svgo_p4",
        "svgo_aggressive",
        "svgo_strip_data",
        "iso_merge_paths",
        "oxvg_default",
    ):
        return node_worker.run(svg_str, transform_id)
    if transform_id == "scour_p5":
        return run_scour(svg_str, digits=5, aggressive=False)
    if transform_id == "scour_p4":
        return run_scour(svg_str, digits=4, aggressive=False)
    if transform_id == "scour_p3_agg":
        return run_scour(svg_str, digits=3, aggressive=True)
    if transform_id == "minify_default":
        return run_minify(svg_str, precision=0)
    if transform_id == "minify_prec":
        return run_minify(svg_str, precision=4)
    if transform_id.startswith("round_std_p"):
        p = int(transform_id.replace("round_std_p", ""))
        return round_std_svg(svg_str, p)
    if transform_id == "iso_abs_rel_uncomp":
        return iso_abs_rel_uncomp(svg_str, precision=0 if is_integer_regime else 2)
    if transform_id == "iso_transform_wrap":
        return iso_transform_wrap(svg_str, node_worker, is_integer_regime=is_integer_regime)
    if transform_id == "iso_dom_shuffle":
        return iso_dom_shuffle(svg_str, seed=seed)
    if transform_id == "iso_decoy_shape":
        return iso_decoy_shape(svg_str)
    raise ValueError(f"Unknown transform_id: {transform_id}")
