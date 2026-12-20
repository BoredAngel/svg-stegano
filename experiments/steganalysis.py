"""RQ8 Lightweight Native SVG Steganalysis: Trailing-digit (LSD) chi-square test."""

from __future__ import annotations

import re
from typing import Dict, List, Sequence

import numpy as np
from lxml import etree
from scipy.stats import chi2_contingency, chisquare

_NUM_RE = re.compile(r"[+-]?(?:\d+\.\d+|\d+|\.\d+)(?:[eE][+-]?\d+)?")


def extract_lsd_digits(svg_list: Sequence[str], integer_regime: bool) -> List[int]:
    """Extract least-significant digits (0..9) from <path d> numbers.

    - For integer_regime=True: last integer digit of each integer coordinate (and count fractional leakage).
    - For integer_regime=False: last printed digit of fractional numbers (or all path numbers).
    """
    digits: List[int] = []
    for svg_str in svg_list:
        try:
            root = etree.fromstring(svg_str.encode("utf-8"), parser=etree.XMLParser(recover=True))
        except Exception:
            continue
        for elem in root.iter():
            tag = elem.tag.split("}", 1)[-1].lower() if isinstance(elem.tag, str) else ""
            if tag != "path" or not elem.get("d"):
                continue
            for m in _NUM_RE.finditer(elem.get("d")):
                tok = m.group(0)
                if integer_regime:
                    # Take last digit of integer part (if fractional leaked, take last digit after dot)
                    clean = tok.lstrip("+-")
                    if "e" in clean.lower():
                        continue
                    ch = clean[-1]
                    if ch.isdigit():
                        digits.append(int(ch))
                else:
                    clean = tok.lstrip("+-")
                    if "." in clean and "e" not in clean.lower():
                        frac = clean.split(".", 1)[1].rstrip("0")
                        if frac and frac[-1].isdigit():
                            digits.append(int(frac[-1]))
    return digits


def count_fractional_coords(svg_list: Sequence[str]) -> Dict[str, float]:
    total = 0
    frac = 0
    for svg_str in svg_list:
        try:
            root = etree.fromstring(svg_str.encode("utf-8"), parser=etree.XMLParser(recover=True))
        except Exception:
            continue
        for elem in root.iter():
            tag = elem.tag.split("}", 1)[-1].lower() if isinstance(elem.tag, str) else ""
            if tag != "path" or not elem.get("d"):
                continue
            for m in _NUM_RE.finditer(elem.get("d")):
                total += 1
                if "." in m.group(0):
                    frac += 1
    return {
        "total_coords": total,
        "fractional_coords": frac,
        "pct_fractional": round(100.0 * frac / max(total, 1), 3),
    }


def run_lsd_steganalysis(
    clean_svgs: Sequence[str], wm_svgs: Sequence[str], integer_regime: bool
) -> Dict:
    """Compare clean vs watermarked trailing-digit distributions via Pearson chi-square test."""
    c_digits = extract_lsd_digits(clean_svgs, integer_regime=integer_regime)
    w_digits = extract_lsd_digits(wm_svgs, integer_regime=integer_regime)

    bins = list(range(10)) if integer_regime else list(range(1, 10))  # trimmed decimals end in 1..9
    c_hist = [c_digits.count(d) for d in bins]
    w_hist = [w_digits.count(d) for d in bins]

    # Uniformity chi-square on watermarked digits
    if sum(w_hist) > 0:
        u_stat, u_p = chisquare(w_hist)
    else:
        u_stat, u_p = float("nan"), float("nan")

    # Two-sample homogeneity chi-square: clean vs watermarked
    table = np.array([c_hist, w_hist], dtype=np.float64)
    valid_cols = np.sum(table, axis=0) > 0
    if np.sum(valid_cols) >= 2 and np.sum(c_hist) > 0 and np.sum(w_hist) > 0:
        ts_stat, ts_p, _, _ = chi2_contingency(table[:, valid_cols])
    else:
        ts_stat, ts_p = float("nan"), float("nan")

    return {
        "regime": "integer" if integer_regime else "decimal",
        "bins": bins,
        "clean_n_digits": len(c_digits),
        "wm_n_digits": len(w_digits),
        "clean_hist": c_hist,
        "wm_hist": w_hist,
        "wm_uniformity_chi2": float(u_stat),
        "wm_uniformity_p": float(u_p),
        "clean_vs_wm_chi2": float(ts_stat),
        "clean_vs_wm_p": float(ts_p),
        "clean_fractional": count_fractional_coords(clean_svgs),
        "wm_fractional": count_fractional_coords(wm_svgs),
    }
