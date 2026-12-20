"""Phase 4 Paper Assets Generator:
Computes per-library & library-cluster bootstrap 95% CIs, exports Typst tables (.typ),
and produces publication-quality vector figures (.svg & .pdf) for `makalah/`.
"""

from __future__ import annotations

import csv
import json
import os
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from experiments.metrics import bootstrap_ci, cluster_bootstrap_ci
from experiments.optimizers import CORE_TRANSFORMS

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
TABLES_DIR = RESULTS_DIR / "tables"
FIGS_DIR = RESULTS_DIR / "figures"

LIB_LABELS = {
    "bootstrap_icons": "Bootstrap Icons (16x16)",
    "heroicons": "Heroicons (24x24)",
    "material_symbols": "Material Symbols (960x960)",
    "logos_simple_icons": "Simple Icons Logos (24x24)",
}


def _read_csv(path: Path) -> List[Dict]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _fmt_ci(mean: float, lo: float, hi: float, pct: bool = True, dec: int = 1) -> str:
    if np.isnan(mean):
        return "--"
    if pct:
        return f"{mean:.{dec}f}% [{lo:.{dec}f}, {hi:.{dec}f}]"
    return f"{mean:.{dec}f} [{lo:.{dec}f}, {hi:.{dec}f}]"


def generate_all() -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIGS_DIR.mkdir(parents=True, exist_ok=True)

    corpus = json.loads((RESULTS_DIR / "corpus_profile_summary.json").read_text(encoding="utf-8"))
    bench_sum = json.loads((RESULTS_DIR / "benchmark_summary.json").read_text(encoding="utf-8"))
    abl_sum = json.loads((RESULTS_DIR / "ablation_summary.json").read_text(encoding="utf-8"))

    embed_rows = _read_csv(RESULTS_DIR / "benchmark_embed.csv")
    eval_rows = _read_csv(RESULTS_DIR / "benchmark_eval.csv")
    prec_rows = _read_csv(RESULTS_DIR / "ablation_precision.csv")
    delta_rows = _read_csv(RESULTS_DIR / "ablation_delta_sweep.csv")
    d0_rows = _read_csv(RESULTS_DIR / "ablation_delta0.csv")
    corpus_rows = _read_csv(RESULTS_DIR / "corpus_profile.csv")

    # ------------------------------------------------------------------
    # Table 1: RQ7 Corpus Profiling & Tier Distribution
    # ------------------------------------------------------------------
    t1_lines = [
        "#figure(",
        "  table(",
        "    columns: (2.2fr, 0.7fr, 1.1fr, 1.1fr, 0.8fr, 0.8fr, 0.8fr, 0.8fr),",
        "    align: (left, center, center, center, center, center, center, center),",
        "    table.header([*Library*], [*N*], [*Raw Vert. (Med)*], [*Stable N (Med, IQR)*], [*Floor*], [*Tier 0*], [*Tier 1*], [*Tier 2*]),",
    ]
    def _fmt_num(x: float) -> str:
        return f"{x:.0f}" if abs(x - round(x)) < 1e-6 else f"{x:.1f}"

    for lib_key, label in LIB_LABELS.items():
        s = corpus["libraries"][lib_key]
        iqr = s["stable_iqr"]
        t = s["tiers"]
        t1_lines.append(
            f"    [{label}], [{s['count']}], [{s['raw_vertices_mean']:.1f} ({_fmt_num(s['raw_vertices_median'])})], "
            f"[{s['stable_mean']:.1f} ({_fmt_num(s['stable_median'])}, {_fmt_num(iqr[0])}--{_fmt_num(iqr[1])})], "
            f"[{t['below_floor']}], [{t['tier0']}], [{t['tier1']}], [{t['tier2']}],"
        )
    t1_lines += [
        "  ),",
        "  caption: [Empirical RQ7 Corpus Profile Under Symmetric Strict Anchor Filter (Seed 42, $N = 315$ SVGs).],",
        ") <tab:corpus-rq7>",
    ]
    (TABLES_DIR / "tab_corpus_rq7.typ").write_text("\n".join(t1_lines) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # Table 2: Main Robustness Matrix (with Library-Stratified 95% CIs)
    # ------------------------------------------------------------------
    by_st_lib: Dict[tuple, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
    for r in eval_rows:
        by_st_lib[(r["scheme"], r["transform"])][r["library"]].append(100.0 * float(r["verified"]))

    d0_by_t_lib: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
    for r in d0_rows:
        d0_by_t_lib[r["transform"]][r["library"]].append(100.0 * float(r["verified_d0"]))

    t2_lines = [
        "#figure(",
        "  table(",
        "    columns: (1.5fr, 1.4fr, 1.0fr, 1.3fr, 0.9fr, 0.9fr),",
        "    align: (left, center, center, center, center, center),",
        "    table.header([*Transform*], [*svgwm (δ=1, CI)*], [*svgwm (δ=0)*], [*B0 Naive QIM (CI)*], [*B1 LSB*], [*B4 data-\\**]),",
    ]
    for t_id in CORE_TRANSFORMS:
        cb_wm = cluster_bootstrap_ci(by_st_lib[("svgwm", t_id)])
        cb_b0 = cluster_bootstrap_ci(by_st_lib[("B0", t_id)])
        wm_pooled = bench_sum["recovery_pct"]["svgwm"][t_id]
        b0_pooled = bench_sum["recovery_pct"]["B0"][t_id]
        b1_pooled = bench_sum["recovery_pct"]["B1"][t_id]
        b4_pooled = bench_sum["recovery_pct"]["B4"][t_id]
        d0_cell = (
            f"{abl_sum['delta0_vs_delta1'][t_id]['d0_pct']:.1f}%"
            if t_id in abl_sum["delta0_vs_delta1"]
            else "--"
        )
        t_clean = t_id.replace("_", "\\_")
        t2_lines.append(
            f"    [`{t_id}`], [{wm_pooled:.1f}% ({cb_wm['pooled_ci_low']:.1f}--{cb_wm['pooled_ci_high']:.1f})], "
            f"[{d0_cell}], [{b0_pooled:.1f}% ({cb_b0['pooled_ci_low']:.1f}--{cb_b0['pooled_ci_high']:.1f})], "
            f"[{b1_pooled:.1f}%], [{b4_pooled:.1f}%],"
        )
    t2_lines += [
        "  ),",
        "  caption: [Blind Verification Recovery Rate Across 15 Pipeline & Adversarial Transforms (Pooled % and Library-Stratified 95% Bootstrap CI).],",
        ") <tab:main-robustness>",
    ]
    (TABLES_DIR / "tab_main_robustness.typ").write_text("\n".join(t2_lines) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # Table 3: Per-Library Perceptual Fidelity, H/V Slant, Size & Runtime
    # ------------------------------------------------------------------
    t3_lines = [
        "#figure(",
        "  table(",
        "    columns: (1.7fr, 1.0fr, 1.0fr, 0.9fr, 0.9fr, 0.9fr, 0.9fr),",
        "    align: (left, center, center, center, center, center, center),",
        "    table.header([*Library*], [*SSIM 1x*], [*SSIM 4x*], [*Max Shift 1x (px)*], [*H/V Slant %*], [*SVGO Gzip ΔB*], [*Embed (ms)*]),",
    ]
    stats_export: Dict = {"per_library_fidelity": {}}
    for lib_key, label in LIB_LABELS.items():
        ok_rows = [r for r in embed_rows if r["library"] == lib_key and r["svgwm_status"] == "OK" and r["ssim_1x"]]
        if not ok_rows:
            continue
        s1 = bootstrap_ci([float(r["ssim_1x"]) for r in ok_rows])
        s4 = bootstrap_ci([float(r["ssim_4x"]) for r in ok_rows])
        sh = bootstrap_ci([float(r["max_shift_px_1x"]) for r in ok_rows])
        hv_tot = sum(int(r["hv_total"]) for r in ok_rows)
        hv_brk = sum(int(r["hv_broken"]) for r in ok_rows)
        hv_pct = 100.0 * hv_brk / max(hv_tot, 1)
        gz_vals = [float(r["svgo_gz_delta_bytes"]) for r in ok_rows if r["svgo_gz_delta_bytes"]]
        gz = bootstrap_ci(gz_vals) if gz_vals else (float("nan"), float("nan"), float("nan"))
        rt = bootstrap_ci([float(r["svgwm_embed_ms"]) for r in ok_rows])
        stats_export["per_library_fidelity"][lib_key] = {
            "n_ok": len(ok_rows),
            "ssim_1x": s1,
            "ssim_4x": s4,
            "max_shift_px_1x": sh,
            "hv_slant_pct": hv_pct,
            "svgo_gz_delta_bytes": gz,
            "embed_ms": rt,
        }
        t3_lines.append(
            f"    [{label}], [{s1[0]:.4f}], [{s4[0]:.4f}], [{sh[0]:.3f}], [{hv_pct:.1f}%], [{gz[0]:+.1f} B], [{rt[0]:.1f}],"
        )
    t3_lines += [
        "  ),",
        "  caption: [Per-Library Perceptual Fidelity (resvg SSIM), H/V Edge Slant Rate, Post-SVGO Gzip Delta, and Runtime.],",
        ") <tab:fidelity-overhead>",
    ]
    (TABLES_DIR / "tab_fidelity_overhead.typ").write_text("\n".join(t3_lines) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # Table 4: Security, FPR Validation & RQ8 Steganalysis
    # ------------------------------------------------------------------
    fpr = bench_sum["fpr_validation"]
    st = bench_sum["steganalysis_rq8"]
    t4_lines = [
        "#figure(",
        "  table(",
        "    columns: (2.0fr, 1.2fr, 1.2fr, 1.4fr),",
        "    align: (left, center, center, center),",
        "    table.header([*Security / Steganalysis Check*], [*Theoretical / Target*], [*Observed*], [*Notes*]),",
        f"    [Clean icons ($N=315$)], [Rule-of-3 $<= 0.95%$], [{bench_sum['clean_sanity_check']['false_accepts']}/315], [Bias sanity check],",
        f"    [Wrong-key icons], [Rule-of-3 $<= {100*bench_sum['wrong_key_check']['rule_of_three_upper_95pct']:.2f}%$], [{bench_sum['wrong_key_check']['false_accepts']}/{bench_sum['wrong_key_check']['n_tested']}], [Random wrong key],",
        f"    [Tier 0 MC ($N=10, 10^6$ trials)], [$<= 8.4 times 10^(-5)$], [{fpr['tier0_mc']['N=10']['mc_empirical_fpr']:.2e}], [0 bit errors ($tau_H=20$)],",
        f"    [Tier 0 MC ($N=20, 10^6$ trials)], [$<= 1.6 times 10^(-5)$], [{fpr['tier0_mc']['N=20']['mc_empirical_fpr']:.2e}], [4 bit errors ($tau_H=36$)],",
        f"    [RS(15,11) random $p_\"RS\"$ (0 er / 4 er)], [0.364 / 1.000], [{fpr['rs_acceptance']['RS15_11_GF16_0er']['empirical_p_rs']:.3f} / {fpr['rs_acceptance']['RS15_11_GF16_4er']['empirical_p_rs']:.3f}], [50k random words],",
        f"    [Truncated tag $t=20$ ($H=1040$)], [{fpr['truncated_tag_scaling']['delta1_H1040']['t=20']['theory_1_minus_pow']:.2e}], [{fpr['truncated_tag_scaling']['delta1_H1040']['t=20']['mc_fpr_conservative']:.2e}], [$10^6$ MC trials],",
        f"    [RQ8 LSD $chi^2$ (Regime A, decimal)], [Clean vs. svgwm], [$p={st['decimal_svgwm']['clean_vs_wm_p']:.2e}$], [Decimal grid],",
        f"    [RQ8 LSD $chi^2$ (Regime B, integer)], [0% fractional], [{st['integer_svgwm']['wm_fractional']['pct_fractional']:.1f}% vs. {st['integer_b0']['wm_fractional']['pct_fractional']:.1f}% (B0)], [$p={st['integer_svgwm']['clean_vs_wm_p']:.3g}$],",
        "  ),",
        "  caption: [FPR Validation, Truncated-Tag Scaling, and RQ8 Trailing-Digit Steganalysis Summary.],",
        ") <tab:security-steganalysis>",
    ]
    (TABLES_DIR / "tab_security_steganalysis.typ").write_text("\n".join(t4_lines) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # Figures (Publication-Quality Vector SVG + PDF)
    # ------------------------------------------------------------------
    plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": 0.3})

    # Fig 1: Stable Anchor Count Distribution per Library
    fig, ax = plt.subplots(figsize=(6.8, 3.4))
    bins = np.arange(0, 75, 4)
    for lib_key, color in [
        ("bootstrap_icons", "#1f77b4"),
        ("heroicons", "#ff7f0e"),
        ("material_symbols", "#2ca02c"),
        ("logos_simple_icons", "#d62728"),
    ]:
        vals = [min(int(r["stable_anchors"]), 72) for r in corpus_rows if r["library"] == lib_key and r["stable_anchors"]]
        ax.hist(vals, bins=bins, alpha=0.55, label=LIB_LABELS[lib_key], color=color)
    ax.axvline(10, color="k", linestyle="--", linewidth=1.2, label="Tier 0 Floor (N=10)")
    ax.axvline(30, color="navy", linestyle="-.", linewidth=1.2, label="Tier 1 Cutoff (N=30)")
    ax.axvline(64, color="darkred", linestyle=":", linewidth=1.2, label="Tier 2 Cutoff (N=64)")
    ax.set_xlabel("Stable Anchors per SVG (capped at 72 for display)")
    ax.set_ylabel("Icon Count")
    ax.set_title("RQ7 Empirical Stable-Anchor Distribution Under Guarded Filter")
    ax.legend(fontsize=7.5, ncol=2)
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig_anchor_dist.svg")
    fig.savefig(FIGS_DIR / "fig_anchor_dist.pdf")
    plt.close(fig)

    # Fig 2: Optimizer Survival Comparison Bar Chart (svgwm vs B0 vs B1 vs B4)
    key_t = [
        "none", "svgo_p3", "svgo_aggressive", "svgo_strip_data",
        "scour_p5", "scour_p4", "scour_p3_agg", "minify_default",
        "minify_prec", "oxvg_default", "iso_abs_rel_uncomp", "iso_transform_wrap",
    ]
    fig, ax = plt.subplots(figsize=(7.4, 3.8))
    x = np.arange(len(key_t))
    w = 0.2
    for offset, scheme, color in [
        (-1.5 * w, "svgwm", "#1b9e77"),
        (-0.5 * w, "B0", "#7570b3"),
        (0.5 * w, "B1", "#d95f02"),
        (1.5 * w, "B4", "#e7298a"),
    ]:
        ys = [bench_sum["recovery_pct"][scheme][t] for t in key_t]
        ax.bar(x + offset, ys, width=w, label=scheme, color=color)
    ax.set_xticks(x)
    ax.set_xticklabels(key_t, rotation=32, ha="right", fontsize=7.5)
    ax.set_ylabel("Verified Recovery Rate (%)")
    ax.set_ylim(0, 108)
    ax.set_title("Blind Verification Recovery Across Production Optimizers & Isolated Transforms")
    ax.legend(ncol=4, fontsize=8, loc="upper right")
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig_robustness_comparison.svg")
    fig.savefig(FIGS_DIR / "fig_robustness_comparison.pdf")
    plt.close(fig)

    # Fig 3: Distortion-Matched Delta Curves (svgwm vs B0) for Regime A & Regime B
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.3), sharey=True)
    for ax, reg_name, title, x_label in [
        (axes[0], "decimal", "Regime A (Decimal 16x16 / 24x24)", "Quantization Step Δ_vb (viewBox units)"),
        (axes[1], "integer", "Regime B (Integer 960x960)", "Quantization Step Δ_vb (viewBox units)"),
    ]:
        for t_id, ls in [("svgo_aggressive", "-"), ("iso_abs_rel_uncomp", "--"), ("scour_p3_agg", ":")]:
            for scheme, marker, col in [("svgwm", "o", "#1b9e77"), ("B0", "s", "#7570b3")]:
                pts = defaultdict(list)
                for r in delta_rows:
                    if r["regime"] == reg_name and r["scheme"] == scheme and r["transform"] == t_id:
                        pts[float(r["delta_vb"])].append(100.0 * float(r["verified"]))
                if pts:
                    xs = sorted(pts.keys())
                    ys = [float(np.mean(pts[xv])) for xv in xs]
                    ax.plot(xs, ys, linestyle=ls, marker=marker, color=col, linewidth=1.3, markersize=4, label=f"{scheme} ({t_id})")
        ax.set_title(title, fontsize=9)
        ax.set_xlabel(x_label, fontsize=8)
        ax.set_ylim(-5, 105)
    axes[0].set_ylabel("Verified Recovery Rate (%)")
    axes[1].legend(fontsize=6.5, loc="lower right")
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig_delta_curves.svg")
    fig.savefig(FIGS_DIR / "fig_delta_curves.pdf")
    plt.close(fig)

    # Fig 4: Precision Rounding Sweep (p = 0..4, Standard vs SVGO)
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.2), sharey=True)
    ps = [0, 1, 2, 3, 4]
    for ax, reg_name, title in [
        (axes[0], "decimal", "Regime A (Decimal, target p=2)"),
        (axes[1], "integer", "Regime B (Integer, target p=0)"),
    ]:
        for prefix, label_p, ls in [("round_std_p", "Std Round", "--"), ("svgo_p", "SVGO", "-")]:
            for scheme, col, mk in [("svgwm", "#1b9e77", "o"), ("B0", "#7570b3", "s")]:
                ys = []
                for p_val in ps:
                    sub = [
                        100.0 * float(r["verified"])
                        for r in prec_rows
                        if r["regime"] == reg_name and r["scheme"] == scheme and r["transform"] == f"{prefix}{p_val}"
                    ]
                    ys.append(float(np.mean(sub)) if sub else float("nan"))
                ax.plot(ps, ys, linestyle=ls, marker=mk, color=col, label=f"{scheme} {label_p}")
        ax.set_xticks(ps)
        ax.set_xlabel("Decimal Precision p")
        ax.set_title(title, fontsize=9)
        ax.set_ylim(-5, 105)
    axes[0].set_ylabel("Verified Recovery Rate (%)")
    axes[0].legend(fontsize=7.5)
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig_precision_sweep.svg")
    fig.savefig(FIGS_DIR / "fig_precision_sweep.pdf")
    plt.close(fig)

    # Fig 5: RQ8 Trailing-Digit (LSD) Steganalysis Histograms
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.1))
    for ax, key_s, title in [
        (axes[0], "decimal_svgwm", "Regime A (Decimal) Trailing Digit Distribution"),
        (axes[1], "integer_svgwm", "Regime B (Integer) Last Digit Distribution"),
    ]:
        d = st[key_s]
        b = np.array(d["bins"])
        c_h = np.array(d["clean_hist"], dtype=float)
        w_h = np.array(d["wm_hist"], dtype=float)
        c_h = 100.0 * c_h / max(c_h.sum(), 1.0)
        w_h = 100.0 * w_h / max(w_h.sum(), 1.0)
        ax.bar(b - 0.18, c_h, width=0.35, label="Clean", color="#4c72b0")
        ax.bar(b + 0.18, w_h, width=0.35, label="svgwm", color="#1b9e77")
        ax.set_xticks(b)
        ax.set_xlabel("Least-Significant Digit")
        ax.set_ylabel("Frequency (%)")
        ax.set_title(title, fontsize=8.5)
        ax.legend(fontsize=7.5)
    fig.tight_layout()
    fig.savefig(FIGS_DIR / "fig_lsd_steganalysis.svg")
    fig.savefig(FIGS_DIR / "fig_lsd_steganalysis.pdf")
    plt.close(fig)

    (RESULTS_DIR / "paper_stats_export.json").write_text(json.dumps(stats_export, indent=2), encoding="utf-8")
    print(f"Generated 4 Typst tables in {TABLES_DIR} and 5 vector figures in {FIGS_DIR}!")


if __name__ == "__main__":
    generate_all()
