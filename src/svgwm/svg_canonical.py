"""SVG XML parsing, viewBox normalization, visibility/transform flattening, and canonical paths."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from lxml import etree
from svgelements import (
    Arc,
    Circle,
    Close,
    CubicBezier,
    Ellipse,
    Line,
    Matrix,
    Move,
    Path,
    Polygon,
    Polyline,
    QuadraticBezier,
    Rect,
    SimpleLine,
)

SVG_NS = "http://www.w3.org/2000/svg"
SKIP_CONTAINER_TAGS = frozenset(
    {"defs", "clippath", "mask", "pattern", "symbol", "marker", "title", "desc", "metadata", "style", "script"}
)
SHAPE_CARRIER_TAGS = frozenset({"path", "rect", "line", "polygon", "polyline"})
NON_CARRIER_SHAPE_TAGS = frozenset({"circle", "ellipse"})


def _local_tag(elem: etree._Element) -> str:
    tag = elem.tag
    if not isinstance(tag, str):
        return ""
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _parse_float_attr(val: Optional[str], default: float = 0.0) -> float:
    if val is None:
        return default
    m = re.match(r"^\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)", val)
    if not m:
        return default
    return float(m.group(1))


def _parse_style_dict(style_str: Optional[str]) -> Dict[str, str]:
    res: Dict[str, str] = {}
    if not style_str:
        return res
    for part in style_str.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            res[k.strip().lower()] = v.strip()
    return res


@dataclass(frozen=True)
class ViewBox:
    x0: float
    y0: float
    width: float
    height: float

    @property
    def scale(self) -> float:
        return max(self.width, self.height)

    def normalize(self, pt: complex) -> Tuple[float, float]:
        s = self.scale
        return ((pt.real - self.x0) / s, (pt.imag - self.y0) / s)


@dataclass
class CanonicalSegment:
    kind: str  # "L" | "C" | "Q" | "A"
    start: complex
    end: complex
    c1: Optional[complex] = None
    c2: Optional[complex] = None
    rx: float = 0.0
    ry: float = 0.0
    rotation: float = 0.0
    large_arc: int = 0
    sweep: int = 0
    is_implicit_close: bool = False

    @property
    def chord_length(self) -> float:
        return abs(self.end - self.start)

    def to_svgelements(self):
        if self.kind == "L":
            return Line(self.start, self.end)
        if self.kind == "C":
            return CubicBezier(self.start, self.c1, self.c2, self.end)
        if self.kind == "Q":
            return QuadraticBezier(self.start, self.c1, self.end)
        if self.kind == "A":
            p = Path(
                f"M{self.start.real:.8f},{self.start.imag:.8f} "
                f"A{self.rx:.8f},{self.ry:.8f} {self.rotation:.8f} "
                f"{self.large_arc} {self.sweep} {self.end.real:.8f},{self.end.imag:.8f}"
            )
            for seg in p:
                if isinstance(seg, Arc):
                    return seg
            return Line(self.start, self.end)
        raise ValueError(f"Unknown segment kind: {self.kind}")

    def tangent_start(self) -> Optional[Tuple[float, float]]:
        if self.kind == "L":
            v = self.end - self.start
        elif self.kind == "C":
            v = (self.c1 - self.start) if self.c1 is not None else (self.end - self.start)
            if abs(v) < 1e-9 and self.c2 is not None:
                v = self.c2 - self.start
            if abs(v) < 1e-9:
                v = self.end - self.start
        elif self.kind == "Q":
            v = (self.c1 - self.start) if self.c1 is not None else (self.end - self.start)
            if abs(v) < 1e-9:
                v = self.end - self.start
        elif self.kind == "A":
            arc = self.to_svgelements()
            p0 = arc.point(0.0)
            p1 = arc.point(1e-3)
            if p0 is None or p1 is None:
                v = self.end - self.start
            else:
                v = complex(p1.x - p0.x, p1.y - p0.y)
        else:
            return None
        mag = abs(v)
        if mag < 1e-12:
            return None
        return (v.real / mag, v.imag / mag)

    def tangent_end(self) -> Optional[Tuple[float, float]]:
        if self.kind == "L":
            v = self.end - self.start
        elif self.kind == "C":
            v = (self.end - self.c2) if self.c2 is not None else (self.end - self.start)
            if abs(v) < 1e-9 and self.c1 is not None:
                v = self.end - self.c1
            if abs(v) < 1e-9:
                v = self.end - self.start
        elif self.kind == "Q":
            v = (self.end - self.c1) if self.c1 is not None else (self.end - self.start)
            if abs(v) < 1e-9:
                v = self.end - self.start
        elif self.kind == "A":
            arc = self.to_svgelements()
            p0 = arc.point(1.0 - 1e-3)
            p1 = arc.point(1.0)
            if p0 is None or p1 is None:
                v = self.end - self.start
            else:
                v = complex(p1.x - p0.x, p1.y - p0.y)
        else:
            return None
        mag = abs(v)
        if mag < 1e-12:
            return None
        return (v.real / mag, v.imag / mag)

    def sample_points(self, n_curve_steps: int = 16) -> List[complex]:
        """Return polyline approximation points (including start and end)."""
        if self.kind == "L":
            return [self.start, self.end]
        if self.kind == "C":
            p0, c1, c2, p3 = self.start, self.c1, self.c2, self.end
            pts = []
            for k in range(n_curve_steps + 1):
                t = k / n_curve_steps
                mt = 1.0 - t
                pt = (mt ** 3) * p0 + 3 * (mt ** 2) * t * c1 + 3 * mt * (t ** 2) * c2 + (t ** 3) * p3
                pts.append(pt)
            return pts
        if self.kind == "Q":
            p0, c1, p2 = self.start, self.c1, self.end
            pts = []
            for k in range(n_curve_steps + 1):
                t = k / n_curve_steps
                mt = 1.0 - t
                pt = (mt ** 2) * p0 + 2 * mt * t * c1 + (t ** 2) * p2
                pts.append(pt)
            return pts
        if self.kind == "A":
            arc = self.to_svgelements()
            pts = []
            for k in range(n_curve_steps + 1):
                p = arc.point(k / n_curve_steps)
                if p is not None:
                    pts.append(complex(p.x, p.y))
            return pts if len(pts) >= 2 else [self.start, self.end]
        return [self.start, self.end]


@dataclass
class CanonicalSubpath:
    element_idx: int
    subpath_idx: int
    start: complex
    segments: List[CanonicalSegment] = field(default_factory=list)
    closed: bool = False


@dataclass
class CanonicalElement:
    element_idx: int
    tag: str
    xml_elem: etree._Element
    world_matrix: Matrix
    has_non_identity_transform: bool
    is_carrier: bool
    subpaths: List[CanonicalSubpath] = field(default_factory=list)
    outline_subpaths: List[CanonicalSubpath] = field(default_factory=list)


@dataclass
class CanonicalSVG:
    root: etree._Element
    viewbox: ViewBox
    elements: List[CanonicalElement]

    def all_carrier_coords(self) -> List[float]:
        coords: List[float] = []
        for el in self.elements:
            if not el.is_carrier:
                continue
            for sp in el.subpaths:
                coords.append(sp.start.real)
                coords.append(sp.start.imag)
                for seg in sp.segments:
                    coords.append(seg.end.real)
                    coords.append(seg.end.imag)
        return coords


def _parse_viewbox(root: etree._Element) -> ViewBox:
    vb = root.get("viewBox") or root.get("viewbox")
    if vb:
        parts = [float(x) for x in re.findall(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", vb)]
        if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
            return ViewBox(parts[0], parts[1], parts[2], parts[3])
    w = _parse_float_attr(root.get("width"), 0.0)
    h = _parse_float_attr(root.get("height"), 0.0)
    if w > 0 and h > 0:
        return ViewBox(0.0, 0.0, w, h)
    raise ValueError("SVG lacks a valid viewBox or numeric width/height")


def _is_identity_matrix(m: Matrix) -> bool:
    return (
        abs(m.a - 1.0) < 1e-9
        and abs(m.b) < 1e-9
        and abs(m.c) < 1e-9
        and abs(m.d - 1.0) < 1e-9
        and abs(m.e) < 1e-9
        and abs(m.f) < 1e-9
    )


def _is_uniform_or_identity(m: Matrix) -> bool:
    if _is_identity_matrix(m):
        return True
    sx = math.hypot(m.a, m.b)
    sy = math.hypot(m.c, m.d)
    det = m.a * m.d - m.b * m.c
    if abs(det) < 1e-9:
        return False
    return abs(sx - sy) <= 1e-4 * max(sx, sy, 1.0)


def _svgelements_path_to_subpaths(
    path: Path, element_idx: int, scale: float
) -> List[CanonicalSubpath]:
    zero_tol = 1e-6 * scale
    subpaths: List[CanonicalSubpath] = []
    cur_sp: Optional[CanonicalSubpath] = None
    sp_idx = 0

    for seg in path:
        if isinstance(seg, Move):
            if cur_sp is not None and cur_sp.segments:
                subpaths.append(cur_sp)
                sp_idx += 1
            if seg.end is None:
                cur_sp = None
                continue
            cur_sp = CanonicalSubpath(
                element_idx=element_idx,
                subpath_idx=sp_idx,
                start=complex(seg.end.x, seg.end.y),
            )
        elif isinstance(seg, Close):
            if cur_sp is None:
                continue
            cur_sp.closed = True
            if seg.start is not None and seg.end is not None:
                p0 = complex(seg.start.x, seg.start.y)
                p1 = complex(seg.end.x, seg.end.y)
                if abs(p1 - p0) > zero_tol:
                    cur_sp.segments.append(
                        CanonicalSegment(kind="L", start=p0, end=p1, is_implicit_close=True)
                    )
        elif isinstance(seg, Line):
            if cur_sp is None or seg.start is None or seg.end is None:
                continue
            p0 = complex(seg.start.x, seg.start.y)
            p1 = complex(seg.end.x, seg.end.y)
            if abs(p1 - p0) > zero_tol:
                cur_sp.segments.append(CanonicalSegment(kind="L", start=p0, end=p1))
        elif isinstance(seg, CubicBezier):
            if cur_sp is None or seg.start is None or seg.end is None:
                continue
            p0 = complex(seg.start.x, seg.start.y)
            p1 = complex(seg.end.x, seg.end.y)
            c1 = complex(seg.control1.x, seg.control1.y)
            c2 = complex(seg.control2.x, seg.control2.y)
            if abs(p1 - p0) > zero_tol or abs(c1 - p0) > zero_tol or abs(c2 - p0) > zero_tol:
                cur_sp.segments.append(CanonicalSegment(kind="C", start=p0, end=p1, c1=c1, c2=c2))
        elif isinstance(seg, QuadraticBezier):
            if cur_sp is None or seg.start is None or seg.end is None:
                continue
            p0 = complex(seg.start.x, seg.start.y)
            p1 = complex(seg.end.x, seg.end.y)
            c1 = complex(seg.control.x, seg.control.y)
            if abs(p1 - p0) > zero_tol or abs(c1 - p0) > zero_tol:
                cur_sp.segments.append(CanonicalSegment(kind="Q", start=p0, end=p1, c1=c1))
        elif isinstance(seg, Arc):
            if cur_sp is None or seg.start is None or seg.end is None:
                continue
            p0 = complex(seg.start.x, seg.start.y)
            p1 = complex(seg.end.x, seg.end.y)
            if abs(p1 - p0) > zero_tol:
                cur_sp.segments.append(
                    CanonicalSegment(
                        kind="A",
                        start=p0,
                        end=p1,
                        rx=float(abs(seg.rx)),
                        ry=float(abs(seg.ry)),
                        rotation=float(seg.get_rotation().as_degrees),
                        large_arc=1 if abs(float(seg.delta)) > 180.0 else 0,
                        sweep=1 if float(seg.sweep) >= 0.0 else 0,
                    )
                )

    if cur_sp is not None and cur_sp.segments:
        subpaths.append(cur_sp)

    # Normalize explicit-close detection (if last segment ends at start within tol)
    for sp in subpaths:
        if not sp.closed and sp.segments and abs(sp.segments[-1].end - sp.start) <= zero_tol:
            sp.closed = True
    return subpaths


def _element_to_path(elem: etree._Element, tag: str) -> Tuple[Optional[Path], bool]:
    """Convert an SVG shape/path element to (svgelements.Path, eligible_carrier_shape)."""
    if tag == "path":
        d = elem.get("d")
        if not d or not d.strip():
            return None, False
        return Path(d), True

    if tag == "rect":
        x = _parse_float_attr(elem.get("x"), 0.0)
        y = _parse_float_attr(elem.get("y"), 0.0)
        w = _parse_float_attr(elem.get("width"), 0.0)
        h = _parse_float_attr(elem.get("height"), 0.0)
        if w <= 0 or h <= 0:
            return None, False
        rx = _parse_float_attr(elem.get("rx"), 0.0)
        ry = _parse_float_attr(elem.get("ry"), 0.0)
        is_rounded = (rx > 1e-9) or (ry > 1e-9)
        shape = Rect(x=x, y=y, width=w, height=h, rx=rx, ry=ry)
        return Path(shape), (not is_rounded)

    if tag == "line":
        x1 = _parse_float_attr(elem.get("x1"), 0.0)
        y1 = _parse_float_attr(elem.get("y1"), 0.0)
        x2 = _parse_float_attr(elem.get("x2"), 0.0)
        y2 = _parse_float_attr(elem.get("y2"), 0.0)
        if math.hypot(x2 - x1, y2 - y1) <= 1e-9:
            return None, False
        return Path(SimpleLine(x1=x1, y1=y1, x2=x2, y2=y2)), True

    if tag in ("polygon", "polyline"):
        pts = elem.get("points")
        if not pts or not pts.strip():
            return None, False
        nums = [float(x) for x in re.findall(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", pts)]
        if len(nums) < 4:
            return None, False
        pairs = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
        shape = Polygon(*pairs) if tag == "polygon" else Polyline(*pairs)
        return Path(shape), True

    if tag == "circle":
        cx = _parse_float_attr(elem.get("cx"), 0.0)
        cy = _parse_float_attr(elem.get("cy"), 0.0)
        r = _parse_float_attr(elem.get("r"), 0.0)
        if r <= 0:
            return None, False
        return Path(Circle(cx=cx, cy=cy, r=r)), False

    if tag == "ellipse":
        cx = _parse_float_attr(elem.get("cx"), 0.0)
        cy = _parse_float_attr(elem.get("cy"), 0.0)
        rx = _parse_float_attr(elem.get("rx"), 0.0)
        ry = _parse_float_attr(elem.get("ry"), 0.0)
        if rx <= 0 or ry <= 0:
            return None, False
        return Path(Ellipse(cx=cx, cy=cy, rx=rx, ry=ry)), False

    return None, False


def _collect_use_refs(root: etree._Element) -> set[str]:
    refs: set[str] = set()
    for elem in root.iter():
        if _local_tag(elem) == "use":
            href = elem.get("href") or elem.get("{http://www.w3.org/1999/xlink}href")
            if href and href.startswith("#"):
                refs.add(href[1:])
    return refs


def parse_canonical_svg(svg_data: bytes | str) -> CanonicalSVG:
    """Parse an SVG document into world-coordinate canonical paths and shape outlines."""
    raw = svg_data.encode("utf-8") if isinstance(svg_data, str) else svg_data
    parser = etree.XMLParser(remove_comments=False, recover=True, huge_tree=True)
    root = etree.fromstring(raw, parser=parser)
    if root is None or _local_tag(root) != "svg":
        raise ValueError("Document root is not <svg>")

    viewbox = _parse_viewbox(root)
    use_refs = _collect_use_refs(root)
    elements: List[CanonicalElement] = []

    def traverse(
        node: etree._Element,
        parent_matrix: Matrix,
        inh_fill: str,
        inh_stroke: str,
        inh_opacity: float,
        inh_display: str,
        inh_visibility: str,
        has_clip: bool,
    ) -> None:
        tag = _local_tag(node)
        if not tag or tag in SKIP_CONTAINER_TAGS:
            return

        style = _parse_style_dict(node.get("style"))
        display = style.get("display", node.get("display", inh_display)).lower()
        visibility = style.get("visibility", node.get("visibility", inh_visibility)).lower()
        if display == "none":
            return

        op_str = style.get("opacity", node.get("opacity"))
        opacity = inh_opacity * _parse_float_attr(op_str, 1.0) if op_str is not None else inh_opacity
        if opacity <= 0.0:
            return

        fill = style.get("fill", node.get("fill", inh_fill)).strip().lower()
        stroke = style.get("stroke", node.get("stroke", inh_stroke)).strip().lower()
        node_clip = has_clip or bool(node.get("clip-path") or style.get("clip-path"))

        t_attr = node.get("transform")
        if t_attr:
            local_m = Matrix(t_attr)
            world_m = local_m * parent_matrix
        else:
            world_m = Matrix(parent_matrix)

        if tag in SHAPE_CARRIER_TAGS or tag in NON_CARRIER_SHAPE_TAGS:
            if visibility == "hidden":
                return
            if fill == "none" and stroke == "none":
                return

            path_obj, shape_carrier_ok = _element_to_path(node, tag)
            if path_obj is None:
                return

            non_id = not _is_identity_matrix(world_m)
            # abs() reifies the matrix; without it segments keep their local coordinates
            world_path = abs(path_obj * world_m) if non_id else path_obj
            elem_idx = len(elements)
            subpaths = _svgelements_path_to_subpaths(world_path, elem_idx, viewbox.scale)
            if not subpaths:
                return

            elem_id = node.get("id")
            referenced = bool(elem_id and elem_id in use_refs)
            # Baking transform is safe if identity or uniform scale and not referenced/clipped
            transform_safe = (not non_id) or (_is_uniform_or_identity(world_m) and not referenced and not node_clip)
            is_carrier = shape_carrier_ok and transform_safe and (not referenced)

            elements.append(
                CanonicalElement(
                    element_idx=elem_idx,
                    tag=tag,
                    xml_elem=node,
                    world_matrix=world_m,
                    has_non_identity_transform=non_id,
                    is_carrier=is_carrier,
                    subpaths=subpaths if is_carrier else [],
                    outline_subpaths=subpaths,
                )
            )
            return

        for child in node:
            traverse(child, world_m, fill, stroke, opacity, display, visibility, node_clip)

    traverse(
        root,
        Matrix(),
        inh_fill="black",
        inh_stroke="none",
        inh_opacity=1.0,
        inh_display="inline",
        inh_visibility="visible",
        has_clip=False,
    )
    return CanonicalSVG(root=root, viewbox=viewbox, elements=elements)


class UnsupportedTransform(ValueError):
    """A transform cannot be baked into the geometry without changing how the SVG renders."""


_SHAPE_ATTRS = ("x", "y", "width", "height", "rx", "ry", "x1", "y1", "x2", "y2", "points", "cx", "cy", "r", "d")
_EFFECT_PROPS = ("clip-path", "mask", "filter", "marker", "marker-start", "marker-mid", "marker-end")


def _num(v: float) -> str:
    return f"{v:.10g}"


def _bake_shape(node: etree._Element, tag: str, m: Matrix) -> None:
    """Rewrite one shape's geometry into world coordinates (m is a similarity)."""
    if any("%" in node.get(a, "") for a in _SHAPE_ATTRS):
        raise UnsupportedTransform("percentage geometry under a transform")
    scale = math.hypot(m.a, m.b)
    axis_aligned = abs(m.b) < 1e-9 and abs(m.c) < 1e-9 and m.a > 0 and m.d > 0

    def point(x: float, y: float) -> Tuple[float, float]:
        return m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f

    def get(name: str) -> float:
        return _parse_float_attr(node.get(name), 0.0)

    if tag == "circle":
        cx, cy = point(get("cx"), get("cy"))
        node.set("cx", _num(cx))
        node.set("cy", _num(cy))
        node.set("r", _num(get("r") * scale))
        return
    rounded = tag == "rect" and (get("rx") > 0 or get("ry") > 0)
    if tag == "ellipse" or rounded:
        if not axis_aligned:
            raise UnsupportedTransform(f"rotated or mirrored {tag}")
        if tag == "ellipse":
            cx, cy = point(get("cx"), get("cy"))
            values = {"cx": cx, "cy": cy, "rx": get("rx") * scale, "ry": get("ry") * scale}
        else:
            x, y = point(get("x"), get("y"))
            rx, ry = get("rx"), get("ry")
            values = {"x": x, "y": y, "width": get("width") * scale, "height": get("height") * scale,
                      "rx": (rx or ry) * scale, "ry": (ry or rx) * scale}
        for name, value in values.items():
            node.set(name, _num(value))
        return

    path_obj, _ = _element_to_path(node, tag)
    if path_obj is None:
        return  # renders nothing
    d = abs(path_obj * m).d()
    for name in _SHAPE_ATTRS:
        node.attrib.pop(name, None)
    node.set("d", d)
    if tag != "path":
        node.tag = node.tag[: node.tag.rfind("}") + 1] + "path"


def flatten_transforms(svg_data: bytes | str) -> bytes:
    """Bake every transform into shape geometry so the document renders the same without them.

    Returns the input unchanged when there is nothing to bake. Raises UnsupportedTransform
    instead of producing a document that would render differently.
    """
    raw = svg_data.encode("utf-8") if isinstance(svg_data, str) else svg_data
    root = etree.fromstring(raw, etree.XMLParser(remove_comments=False, recover=True, huge_tree=True))
    if root is None or _local_tag(root) != "svg":
        return raw  # parse_canonical_svg reports the error
    nodes = [n for n in root.iter() if isinstance(n.tag, str)]
    styles = [_parse_style_dict(n.get("style")) for n in nodes]
    if not any(n.get("transform") is not None or "transform" in s for n, s in zip(nodes, styles)):
        return raw
    if any("transform" in s for s in styles) or any(n.get("transform-origin") for n in nodes):
        raise UnsupportedTransform("CSS transform or transform-origin")
    if any(_local_tag(n) in ("style", "animate", "animatetransform", "animatemotion", "set") for n in nodes):
        raise UnsupportedTransform("<style> or animation together with transforms")
    use_refs = _collect_use_refs(root)

    def walk(node: etree._Element, parent_m: Matrix, stroke: str, effects: bool, referenced: bool) -> None:
        tag = _local_tag(node)
        if not tag or tag in SKIP_CONTAINER_TAGS:
            return
        if node is not root and node.tag.startswith("{") and not node.tag.startswith("{" + SVG_NS + "}"):
            return  # editor metadata in a foreign namespace
        style = _parse_style_dict(node.get("style"))
        m = Matrix(node.get("transform")) * parent_m if node.get("transform") else Matrix(parent_m)
        stroke = style.get("stroke", node.get("stroke", stroke)).strip().lower()
        paint = (style.get("fill", node.get("fill", "")), stroke)
        effects = effects or any("url(" in v for v in paint) or any(
            style.get(k, node.get(k, "none")).strip().lower() != "none" for k in _EFFECT_PROPS
        )
        referenced = referenced or node.get("id") in use_refs
        is_shape = tag in SHAPE_CARRIER_TAGS or tag in NON_CARRIER_SHAPE_TAGS

        if not _is_identity_matrix(m):
            if not is_shape and tag not in ("svg", "g", "a"):
                raise UnsupportedTransform(f"<{tag}> under a transform")
            if effects:
                raise UnsupportedTransform("gradient, pattern, clip, mask, filter or marker under a transform")
            if referenced:
                raise UnsupportedTransform("transformed content referenced by <use>")
            sx, sy = math.hypot(m.a, m.b), math.hypot(m.c, m.d)
            tol = 1e-6 * max(sx, sy, 1.0)
            if min(sx, sy) < 1e-9 or abs(sx - sy) > tol or abs(m.a * m.c + m.b * m.d) > tol * max(sx, sy):
                raise UnsupportedTransform("non-uniform scale or skew")
            if is_shape:
                if stroke != "none" and abs(sx - 1.0) > 1e-6:
                    raise UnsupportedTransform("scaled stroke")
                _bake_shape(node, tag, m)
        if not is_shape:
            for child in node:
                if isinstance(child.tag, str):
                    walk(child, m, stroke, effects, referenced)

    walk(root, Matrix(), "none", False, False)
    for n in nodes:
        n.attrib.pop("transform", None)
    return etree.tostring(root, encoding="utf-8", xml_declaration=False)
