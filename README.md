# `svgwm`: Optimizer-Aware Authenticated Watermarking for SVG Icons

Implementation and reproducible experimental benchmark for the IF4020 Kriptografi (ITB) paper:  
**"Design and Implementation of an Optimizer-Aware Authenticated Watermarking Scheme for SVG Icons."**

## Architecture Overview
- **Canonical Geometry & Symmetric Strict Anchor Filter (`svg_canonical.py`, `anchors.py`):** Normalizes `viewBox` coordinates (including negative origins such as Material Symbols `0 -960 960 960`), bakes transforms into coordinates before embedding (and refuses, with `UNSUPPORTED_TRANSFORM`, those that cannot be baked without changing the rendering: skew, non-uniform scale, scaled strokes, gradients/clips/masks/filters, `<style>`), preserves `<circle>`/`<ellipse>`/rounded `<rect>` as non-carriers, retains sharp corners ($\theta \in [20^\circ + \delta\theta_i, 160^\circ - \delta\theta_i]$) and line↔non-flat-curve transitions, and flags near-threshold vertices $F$ for priority indel search.
- **Per-Icon Geometric Binding (`binding.py`):** Computes a coarse arc-length curve descriptor `G_curve` over all visible paths and shape outlines ($M=256$ equidistant samples; upgraded to 9-scalar $2\times 2$ quadrant histogram per Phase 1 collision gate) to derive 128-bit `icon_bind` with up to $G_{\text{cand}} \le 4$ boundary candidates.
- **Two-Regime Precision-Aligned QIM (`qim.py`):**
  - **Regime A (Decimal small-grid, `16×16`/`24×24`):** $\Delta_{\text{vb}} = 2m \cdot 10^{-p}$ (default $p=2, m=3 \implies \Delta_{\text{vb}} = 0.06$), strictly on $10^{-p}\mathbb{Z}$ for `0.0` SVGO `strongRound` error.
  - **Regime B (Integer large-grid, `960×960`):** $\Delta_{\text{vb}} = 2m$ (default $m=2 \implies \Delta_{\text{vb}} = 4$), strictly integer cosets preserving zero fractional decimals.
- **Owner IDs:** 0–65535; files that land in Tier 1 carry 12 bits, so IDs above 4095 are refused there.
- **Cryptographic Hierarchy & Three-Tier Payload (`crypto.py`, `ecc.py`, `payload.py`, `codec.py`):**
  - `HKDF-SHA256` derives domain-separated `K_perm`, `K_dither`, `K_mac`, and `K_zero`.
  - **Tier 0 ($10 \le N < 30$):** Keyed zero-bit ownership verification with union-bounded $\alpha_{\text{T0}} = 10^{-4}$.
  - **Tier 1 ($30 \le N < 64$):** `12-bit owner_id || 32-bit HMAC-SHA256` protected by `reedsolo` $\text{GF}(2^4)$ $\text{RS}(15,11)$ + soft cyclic repetition.
  - **Tier 2 ($N \ge 64$):** `16-bit owner_id || 16-bit icon_id || 64-bit HMAC-SHA256` protected by `reedsolo` $\text{GF}(2^8)$ $\text{RS}(16,12)$ + soft cyclic repetition.
  - Priority-ordered $\delta$-indel blind verification using `reedsolo` erasure injection (`erase_pos`).

## Pinned Toolchain
- Python `3.14` (`.venv`): `reedsolo==1.7.0`, `resvg-py==0.5.0`, `scour==0.38.2`, `cryptography`, `lxml`, `svgelements`, `numpy`, `scipy`, `scikit-image`, `matplotlib`, `pytest`
- Node.js `v24.18.0` (`tools/svgo`): `svgo@4.1.0`, `@oxvg/napi@0.0.10` (experimental)
- Go `go1.27.3` (`tools/bin`): `tdewolff/minify@v2.25.0`

## Setup
Run everything from the repository root (Windows, PowerShell).
```powershell
py -3.14 -m venv .venv
.venv\Scripts\pip.exe install -e ".[dev]"
npm ci --prefix tools\svgo
$env:GOBIN = "$PWD\tools\bin"
go install github.com/tdewolff/minify/v2/cmd/minify@v2.25.0
```
The last two lines build `tools\bin\minify.exe`, which is not stored in the repository.

## CLI Usage
```powershell
# Embed watermark
.venv\Scripts\python.exe -m svgwm.cli embed input.svg output.svg --key "my-secret" --owner-id 42 --quadrant-bind

# Blind verify watermark
.venv\Scripts\python.exe -m svgwm.cli verify output.svg --key "my-secret" --owner-id 42 --quadrant-bind
```

## Reproducing Tests & Experiments
```powershell
# 1. Unit & integration tests (includes residue-constancy & SVGO/Scour/minify/OXVG roundtrips)
.venv\Scripts\pytest.exe -v tests

# 2. Fetch core 315-SVG dataset (3 icon libraries x 100 + 15 logos)
.venv\Scripts\python.exe experiments\fetch_datasets.py

# 3. Phase 1 RQ7 corpus profile & QIM-SVGO spike
.venv\Scripts\python.exe experiments\run_corpus_profile.py
.venv\Scripts\python.exe experiments\spike_qim_svgo.py

# 4. Full benchmark (315 SVGs x 4 schemes x 15 transforms + FPR validation + RQ8 LSD steganalysis)
.venv\Scripts\python.exe experiments\run_benchmark.py

# 5. Ablations (precision sweep, distortion-matched Delta curves, delta=0, spatial chaining)
.venv\Scripts\python.exe experiments\run_ablation.py

# 6. Generate Typst tables & publication vector plots (results/tables/*.typ, results/figures/*.svg)
.venv\Scripts\python.exe experiments\generate_paper_assets.py
```
