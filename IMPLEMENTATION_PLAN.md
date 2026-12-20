# Detailed Implementation Plan: Optimizer-Aware Authenticated Watermarking for SVG Icons (`svgwm`)

**Target Paper Framing (IF4020 Kriptografi ITB):**  
*Design and Implementation of an Optimizer-Aware Authenticated Watermarking Scheme for SVG Icons*  
*(Perancangan dan Implementasi Skema Watermarking Terautentikasi Tahan Optimasi untuk Ikon SVG)*

**Revised:** 2026-12-05 (v3.1; archived: [`v1`](./IMPLEMENTATION_PLAN.v1.md), [`v2`](./IMPLEMENTATION_PLAN.v2.md))  
**Key Deadlines:** Topic Registration Target **2026-12-07** *(hard deadline 2026-12-15)* | First Complete Draft **2026-12-17** | Paper Submission **2026-12-20**  
**Design Inputs:** [`novelty_verdict.md`](../novelty_verdict.md), [`delta_derivation.md`](../delta_derivation.md), [`optimizer_transform_catalog.md`](../optimizer_transform_catalog.md), [`open_questions.md`](../open_questions.md)

---

## Changelog (v3 → v3.1)

1. **§4.3 Step C acceptance & empirical convergence (Patch 1):** Redefined embed-time acceptance as simulated `verify()` with $\delta$-indel search passing and cumulative pruned $\le \delta$ (explicitly noting pruned vertices that still pass the strict rule are expected extractor insertions); removed "guarantee" wording and added empirical convergence rate to the Phase 1 Go/No-Go gate.
2. **Distortion-matched `B0` & C2 reframing (Patch 2):** Made `B0` distortion-matched by sweeping $\Delta$ for both `svgwm` and `B0` to report robustness vs. max-shift curves, and reframed C2 honestly around expected `B0` behavior (ties under SVGO `p ≥ 2`, differentiates under coarse integer rounding, cumulative uncompensated `abs→rel` drift, and anchor indels).
3. **Truncated-tag scaling & `p_RS` note (Patch 3):** Updated §6.3 truncated-tag test to $t \in \{16, 20, 24\}$, compared empirical FPR against $1 - (1 - 2^{-t})^{H_{\text{tot}}}$, and noted analytical $p_{\text{RS}} \approx 0.36$ for $\text{RS}(15,11)$ (rising up to $1.0$ with erasures).
4. **Phase 1/Phase 2 module boundary (Patch 4):** Moved `svg_canonical.py`, `anchors.py`, `binding.py`, `qim.py`, and minimal `serializer.py` into Phase 1 deliverables; scoped Phase 2 to `crypto.py`, `ecc.py`, `payload.py`, `codec.py`, thin `cli.py`, and tests.
5. **Pinned `tdewolff/minify` & explicit-precision config (Patch 5):** Pinned `tdewolff/minify` to `v2.25.0` `[VERIFY tag/install]` in §2 and added `minify_prec` (`--svg-precision=4` `[VERIFY semantics]`) alongside `minify_default` in §6.2.
6. **`G_curve` shape outline sampling (Patch 6):** Extended §4.2 `G_curve` arc-length sampling to cover visible basic shape outlines (`<circle>`, `<ellipse>`, rounded/unrounded `<rect>`, `<line>`, `<polygon>`, `<polyline>`) in addition to `<path>` elements.
7. **H/V edge slant & pixel-aligned SSIM analysis (Patch 7):** Added explicit discussion of H/V edge slant and pixel-aligned stem fidelity in §4.7 and §6.3 SSIM analysis.

## Changelog (v2 → v3)

1. **`icon_bind` entropy, collision profiling & decoy shape (Fix 1):** Added Phase 1 corpus measurement of `icon_bind` distinct-value count and max bin occupancy across all 315 SVGs, documented its low effective entropy and keyless nature with an explicit upgrade path (coarse $2\times 2$ arc-length quadrant histogram) vs. C3 claim weakening, retargeted the residue-constancy security test to colliding icons, and added a decoy-shape-insertion limitation (§4.6) plus `iso_decoy_shape` test (§6.2).
2. **Symmetric strict anchor filter & priority indel positions (Fix 2):** Fixed embed/extract filter mismatch by enforcing the identical strict rule on both sides, revised the embed-time loop to prune flipping anchors (`|A|` strictly decreases) while flagging near-threshold vertices as priority indel-hypothesis positions, and recomputed $H_{\text{indel}}$ and per-tier union bounds.
3. **MC FPR methodology & Tier 2 bound correction (Fix 3):** Scoped $10^6$-trial MC FPR to Tier 0 only; replaced Tier 1/2 MC FPR with empirical RS random-word acceptance rate (`p_RS`) plus a truncated-tag (12-bit) scaling test; corrected Tier 2 union bound to $2^{-50}$.
4. **$\delta = 0$ ablation (Fix 4):** Added an explicit `svgwm (δ=0)` no-indel-search ablation across optimizer pipelines in `run_ablation.py` and updated run-count accounting.
5. **Reworded C2 optimizer positioning (Fix 5):** Framed **SVGO `v4.1.0`** and **Scour `v0.38.2`** as the main production pipelines, demoted **`@oxvg/napi v0.0.10`** to experimental (0.0.x) and SVGO-correlated, and added **`tdewolff/minify`** for evaluation as an independent third optimizer `[VERIFY precision semantics]`.
6. **Tightened schedule & earlier milestones (Fix 6):** Shrunk Phase 2 (`cli.py` thin; implement $\delta=1$ first), began paper drafting during Phase 3 (Dec 10–11), and moved topic registration target to **Dec 7** (post Go/No-Go) using a Pivot-B-robust title.
7. **Guarded-filter profiling & Regime B Go/No-Go criteria (Fix 7):** Mandated using the strict guarded filter in Phase 1 corpus profiling and added numeric Go/No-Go criteria for Regime B (`Material Symbols`) and logos alongside Regime A.
8. **DOM/subpath reordering limitation (Fix 8):** Explicitly added DOM/subpath reordering to §4.6 limitations.

## Changelog (v1 → v2)

1. **Per-icon cryptographic binding & threat model (Fix 1):** Added candidate comparison and adopted a hybrid per-icon binding (`icon_bind` from coarse arc-length curve moments across all tiers + `16-bit icon_id` in Tier 2) into HKDF key derivation (`K_perm`, `K_dither`, `K_zero`) and MAC inputs, added §4.6 Threat Model & Limitations, and added a multi-icon residue-constancy security test.
2. **Indel-tolerant verification & exact match gates (Fix 2):** Added bounded $\delta$-indel hypothesis search (`N̂ ± δ`, single-deletion erasure injection and single-insertion dropping) with explicit per-tier union-bounded false-accept rates, and split Phase 2 acceptance gates into exact anchor-set/order match rate vs. soft retention rate.
3. **Filter circularity, structural canonical order & leak-free self-check (Fix 3):** Added analytic per-vertex hysteresis margins ($\delta\theta_i \approx 2\rho_{\text{tot}}/L$) with a bounded iterative exclusion loop ($T_{\max}=5$), promoted structural order (`document → subpath → vertex`) to primary canonical order (moving gap-clustered spatial sort to `iso_dom_shuffle` ablation with chaining risk tracking), and restricted embed-time self-check strictly to mathematical rounding simulation (no evaluation optimizers inside embedding).
4. **Optimizer semantics & ECC/tooling corrections (Fix 4):** Corrected Scour `-p` significant-digit behavior per coordinate scale (labeling `scour_p3_agg` an expected failure on Regime A), demoted `Silk` to optional/secondary (`-precision` flag verified), replaced nonexistent Windows `usvg.exe` with `resvg-py` (`cp314` wheels) plus Phase 0 verification of `usvg` XML export / `@oxvg/napi` / `tdewolff/minify` fallback, replaced hand-written GF(16) RS with `reedsolo` (`c_exp=4, nsize=15, prim=0x13`), moved BCH to "if time permits", and explained SVGO's `p=0` (`Math.round`, $\Delta_{\min}=2.0$) vs. `p≥1` (`strongRound`, $\Delta_{\min}=4\cdot 10^{-p}$) discrepancy.
5. **Risk-ordered schedule & scoped deliverables (Fix 5):** Reordered roadmap to run environment check + RQ7 anchor-count profiling + minimal QIM–SVGO spike first (Dec 5–7) with a hard Dec 7 Go/No-Go checkpoint, reserved 7 full days (Dec 14–20) for paper writing (first draft Dec 17), and scoped core benchmark to 3 icon libraries + 15 logos, `B0`/`B1`/`B4` baselines, and LSD $\chi^2$ steganalysis (marking cuts as "if time permits / future work").
6. **Statistics, deduplicated matrix, `B0` baseline & pixel-aligned fidelity (Fix 6):** Replaced naive 620-icon FPR claim with $\ge 10^6$-trial Monte Carlo + union bounds + Rule-of-Three clean-icon sanity bound, justified monotone Tier 0 error tolerance at fixed $\alpha_{\text{T0}}=10^{-4}$, deduplicated `svgo_default`/`svgo_p3` with exact run counts, switched aggregate CIs to library-cluster bootstrap + per-library CIs, added optimizer-unaware QIM baseline `B0` + related-work comparator note, and stated explicit display sizes and Bootstrap `16×16` pixel-alignment effects.

---

## 1. Objectives & Design Guardrails

This implementation builds **`svgwm`**, a reproducible Python library, CLI, and experimental benchmark suite validating Claims **C2**, **C3**, and **C4** while honoring every guardrail in [`novelty_verdict.md`](../novelty_verdict.md):

1. **Optimizer-Aware Geometric Watermarking (C2):** Survives real production web SVG pipelines — primarily **SVGO `v4.1.0`** and **Scour `v0.38.2`** (Inkscape Optimized SVG backend), evaluated alongside **`tdewolff/minify v2.25.0`** `[VERIFY tag/install & precision semantics]` as an independent Go third optimizer and **`@oxvg/napi v0.0.10`** as an experimental (0.0.x), SVGO-correlated Rust port (`Silk v0.7.1` optional/secondary) — via precision-aligned Quantization Index Modulation (QIM) calibrated to SVGO's `strongRound` error bound, geometry-stable on-curve anchors, and indel-tolerant blind extraction. Against a distortion-matched optimizer-unaware QIM baseline (`B0`), `svgwm` is expected to tie under SVGO `p ≥ 2` at matched $\Delta$, while differentiating itself under **coarse integer rounding** (zero-decimal integer cosets), **cumulative uncompensated `abs→rel` drift**, and **anchor indels**.
2. **Per-Icon Bound Cryptographic Authentication (C3):** Uses **HKDF-SHA256** (RFC 5869) with a per-icon geometric binding digest `icon_bind` so geometrically distinct icons derive independent anchor permutations (`K_perm`), QIM lattice dithers (`K_dither`), and MAC tags (`HMAC-SHA256`, truncated to 32 or 64 bits; explicitly documenting why 512-bit Ed25519 signatures cannot fit in 10–40 anchor icons, and quantifying `icon_bind` collision rates honestly in Phase 1).
3. **Icon-Scale Two-Regime & Three-Tier Capacity Architecture (C4):**
   - **Two Coordinate Regimes:** Decimal precision-aligned cosets ($\Delta_{\text{vb}} = 2m \cdot 10^{-p}$) for small-grid decimal icons (`16×16`, `24×24`), and integer-aligned cosets ($\Delta_{\text{vb}} = 2m \in 2\mathbb{Z}$) for large-grid integer icons (`960×960` / `512×512`) to preserve zero-decimal stealth.
   - **Three Capacity Tiers:** Below-Floor rejection ($N < 10$), Tier 0 keyed zero-bit verification ($10 \le N < 30$), Tier 1 compact authenticated payload + `reedsolo` $\text{GF}(2^4)$ $\text{RS}(15,11)$ ($30 \le N < 64$), and Tier 2 full authenticated payload + `reedsolo` $\text{GF}(2^8)$ $\text{RS}(16,12)$ + soft repetition ($N \ge 64$).
4. **Honest Comparative & Statistical Validation:** Benchmarks against an **optimizer-unaware QIM baseline (`B0`)**, Coordinate LSB (`B1`), and `data-*` DOM attributes (`B4`), across 315 core SVGs (3 icon libraries + 15 logos), `resvg-py` raster fidelity at $1\times, 4\times, 16\times$, Tier 0 Monte Carlo FPR ($10^6$ trials) + Tier 1/2 RS acceptance & truncated-tag scaling tests, colliding-icon residue-constancy security test, and trailing-digit LSD $\chi^2$ steganalysis.

---

## 2. Local Environment & Toolchain Strategy

Observed local runtime on Windows (`2026-12-05`):
- **Python `3.14`** (`C:\Python314\python.exe`):
  - **ECC (`reedsolo==1.7.0`, verified):** Use **`reedsolo`** for **both** Tier 1 ($\text{GF}(2^4)$ via `RSCodec(nsym=4, nsize=15, c_exp=4, prim=0x13)`) and Tier 2 ($\text{GF}(2^8)$ via `RSCodec(nsym=4, nsize=16, c_exp=8)`). Interleaved `c_exp=4` + `c_exp=8` encode/decode, 2-symbol errors, 4-symbol erasures (`erase_pos`), and 2-erasure + 1-error mixed decoding all verified on local Python 3.14 with zero table interference. `BCH(63,45,3)` moved to *if time permits*.
  - **Raster rendering (`resvg-py==0.5.0`, verified):** Prebuilt `resvg_py-0.5.0-cp310-abi3-win_amd64.whl` installs and renders PNGs via `svg_to_bytes()` on Python 3.14 with zero compiler. Confirmed `resvg-py` exposes `svg_to_bytes()` only (no `usvg.Tree.to_string` XML export).
  - **Scour:** Install **`scour==0.38.2`** in `implementation/.venv`.
  - **Core packages:** `lxml`, `svgelements`, `cryptography`, `reedsolo==1.7.0`, `resvg-py==0.5.0`, `numpy`, `scipy`, `Pillow`, `scikit-image`, `matplotlib`, `pytest`, `tqdm`.
- **Node.js `v24.18.0` (`svgo@4.1.0` & experimental `@oxvg/napi@0.0.10`, verified):** Local `implementation/tools/svgo/` project pins **`svgo@4.1.0`** (main production pipeline) and **`@oxvg/napi@0.0.10`** (evaluated as an **experimental 0.0.x, SVGO-correlated** Rust port — not claimed as an independent architecture), driven via a batched JSON-lines Node worker (`run_svgo.mjs`).
- **Go `go1.27.3` (`tdewolff/minify v2.25.0` & optional `silk@v0.7.1`):**
  - Install pinned **`tdewolff/minify@v2.25.0`** (`go install github.com/tdewolff/minify/v2/cmd/minify@v2.25.0` `[VERIFY tag/install]`) into `implementation/tools/bin/` and evaluate as an **independent third production optimizer** (powers Hugo's asset pipeline) under both default and explicit `--svg-precision` configs — `[VERIFY precision semantics]` in Phase 0 (confirming from CLI/source whether `--svg-precision` rounds significant digits vs. decimal places, default behavior when unset, and which path transformations it applies).
  - Optional/secondary **`silk@v0.7.1`** remains demoted from core pipeline claims (verified from `cmd/silk/main.go` lines 21–23: CLI `-precision` defaults to `3` decimal places with multipass enabled; `0` keeps exact values).

---

## 3. Repository & Directory Structure

```text
implementation/
├── IMPLEMENTATION_PLAN.md          # Active v3.1 plan
├── IMPLEMENTATION_PLAN.v1.md       # Archived v1 plan
├── IMPLEMENTATION_PLAN.v2.md       # Archived v2 plan
├── REVISION_NOTES.md               # Review decisions, unverified items, guardrail check
├── pyproject.toml                  # Dependencies & CLI entrypoints
├── .gitignore                      # Ignore .venv, raw clones, node_modules, bin/
├── tools/
│   ├── svgo/
│   │   ├── package.json            # Pinned svgo@4.1.0 & experimental @oxvg/napi@0.0.10
│   │   └── run_svgo.mjs            # Persistent/batched Node worker for SVGO & OXVG
│   └── bin/                        # minify.exe (tdewolff/minify) & optional silk.exe
├── src/
│   └── svgwm/
│       ├── __init__.py
│       ├── config.py               # Regimes, tiers, precision/delta formulas, hysteresis params
│       ├── binding.py              # Per-icon arc-length curve descriptor (G_curve) & icon_bind
│       ├── crypto.py               # HKDF-SHA256 hierarchy, HMAC-DRBG perm, dither, truncated HMAC
│       ├── ecc.py                  # reedsolo wrappers: GF(2^4) RS(15,11) & GF(2^8) RS(16,12)
│       ├── payload.py              # Tier 0/1/2 framing, soft-decision voting, union-bound thresholds
│       ├── svg_canonical.py        # XML parse, viewBox norm, transform bake, shape->path
│       ├── anchors.py              # Symmetric strict filter, near-threshold flags & structural order
│       ├── qim.py                  # Precision-aligned & integer-aligned QIM + soft margins
│       ├── serializer.py           # Exact coordinate update, rigid Bézier shift, closepath sync
│       ├── codec.py                # embed() flipper-pruning loop & priority indel verify()
│       ├── cli.py                  # Thin CLI: `svgwm embed`, `svgwm verify`
│       └── baselines/
│           ├── __init__.py
│           ├── b0_naive_qim.py     # B0: Optimizer-unaware QIM (isolates optimizer-aware gain)
│           ├── b1_lsb.py           # B1: Last-digit coordinate parity (`svgsteg`-style)
│           └── b4_data_attr.py     # B4: `data-wm` DOM attribute (`StegoToolkit`-style control)
├── experiments/
│   ├── fetch_datasets.py           # Clones core 3 icon sets + 15 logos, saves SHAs & LICENSEs
│   ├── spike_qim_svgo.py           # Phase 1 minimal QIM+SVGO validation spike (20 icons)
│   ├── optimizers.py               # Unified wrapper: SVGO, Scour, minify, experimental OXVG + isolated attacks
│   ├── metrics.py                  # BER, exact/soft anchor match, resvg-py SSIM/PSNR, gzip delta
│   ├── steganalysis.py             # RQ8: Trailing-digit LSD chi-square test
│   ├── run_corpus_profile.py       # Phase 1 RQ7: Guarded-filter N, tier eligibility & icon_bind collisions
│   ├── run_benchmark.py            # Main matrix (315 SVGs × 4 schemes × 15 transforms) + FPR validation
│   ├── run_ablation.py             # Precision p=0..4, distortion-matched Δ sweep, δ=0 & spatial ablations
│   └── generate_paper_assets.py    # Per-library & library-cluster bootstrap CIs, Typst tables, plots
├── datasets/
│   ├── manifest.json               # Fixed-seed (42) stratified list + commit SHAs
│   └── licenses/                   # Copied LICENSE files from all used icon & logo repos
├── results/                        # Raw CSVs, JSON summaries, Typst tables (.typ), SVG/PDF plots
└── tests/
    ├── test_crypto_binding.py      # HKDF, MAC, colliding vs. non-colliding icon residue-constancy test
    ├── test_ecc.py                 # reedsolo GF(16) & GF(256) coexistence, error + erasure decoding
    ├── test_qim_stronground.py     # Direct Python port of SVGO strongRound verifying 0.0 error
    ├── test_anchors_stability.py   # Hysteresis convergence, structural order, indel hypothesis search
    ├── test_codec_roundtrip.py     # End-to-end embed -> real optimizers -> verify
    └── test_baselines.py
```

---

## 4. Detailed Algorithm & Module Specifications

### 4.1 Coordinate Normalization & Canonical Geometry (`svg_canonical.py`)

1. **ViewBox Extraction:** Parse `viewBox="x0 y0 W H"` (falling back to numeric `width`/`height` as `0 0 W H`; reject SVGs without deterministic bounds). Scale $S = \max(W, H)$. Explicitly handle non-zero/negative origins (e.g., Material Symbols `0 -960 960 960`) via $u = (x - x_0)/S,\; v = (y - y_0)/S$.
2. **Visible Geometry Traversal & Transform Baking:**
   - Skip `<defs>`, `<clipPath>`, `<mask>`, `<pattern>`, `<symbol>`, `<marker>`, and hidden elements (`display="none"`, `visibility="hidden"`, `opacity="0"`, or `fill="none"` with `stroke="none"`).
   - Accumulate 2D affine matrix $M \in \mathbb{R}^{3\times 3}$ from root `<svg>` to each leaf element.
   - At extraction, always map coordinates to world `viewBox` space via $M$. At embedding, bake non-identity $M$ directly into `<path d>` and drop `transform` (skipping elements with non-uniform stroke scaling, `<use>` targets, or local `clip-path`).
3. **Shape-to-Path Canonicalization:**
   - Convert unrounded `<rect>` (`rx==0, ry==0`), `<line>`, `<polygon>`, `<polyline>` to canonical absolute `<path>` (`M`, `L`, `Z`), preserving styling attributes.
   - Leave `<circle>`, `<ellipse>`, and rounded `<rect rx/ry>` untouched as non-carriers so SVGO and `usvg`/canonicalizers share identical carrier anchor sets.
4. **Command Expansion:** Expand all relative/shorthand commands (`m, l, h, v, c, s, q, t, a, z, H, V, S, T`) into explicit absolute primitives (`Move`, `Line`, `Cubic`, `Quad`, `Arc`, `Close`).

---

### 4.2 Per-Icon Geometric Binding (`binding.py`)

To defeat multi-icon lattice-offset recovery and cross-icon payload transplant attacks, key derivation (`K_perm`, `K_dither`, `K_zero`) and MAC tags must be bound to each icon.

#### Candidate Comparison

| Candidate | Stability Under QIM + Indels | Capacity Cost | Multi-Icon & Copy-Attack Resistance |
|---|---|---|---|
| **A. Coarse Anchor-Average Hash** | Medium — shifts by $\sim 1/N$ if 1 anchor is deleted (breaks Fix 2 indel search) | 0 bits | High across distinct icons; collides on identical geometry |
| **B. Short `icon_id` / Nonce in Payload** | High once decoded; **chicken-and-egg** for blind `K_dither`/`K_perm` (requires unkeyed header or $2^r$ brute-force search inflating FPR) | 8–16 bits (squeezes Tier 1's 44-bit budget) | High for multi-icon; **does not bind MAC to geometry** (vulnerable to cross-icon transplant) |
| **C. Hybrid: Coarse Arc-Length Curve Descriptor (`G_curve`) + Tier 2 `icon_id` (Selected Default)** | **High** — arc-length sampling is invariant to anchor indels, collinear folding, `makeArcs`, `mergePaths`; max QIM/SVGO drift $\le 0.005$ vs. coarse bin widths | **0 bits** in Tier 0 & Tier 1; 16 bits in Tier 2 (fits within 96-bit budget) | **High** — distinct icons yield independent `K_perm`, `K_dither`, and geometry-bound MACs; Tier 2 also separates identical-geometry recolored logos via `icon_id` |

#### Specification of Selected Default (`G_curve` → `icon_bind`) & Entropy/Collision Policy
1. Sample $M = 256$ arc-length-equidistant points $\{(\hat{u}_j, \hat{v}_j)\}$ along **all visible geometric outlines** — converting both `<path>` elements **and** visible basic shape outlines (`<circle>`, `<ellipse>`, rounded and unrounded `<rect>`, `<line>`, `<polygon>`, `<polyline>`) into canonical curve outlines in normalized `viewBox` coordinates $[0, 1]^2$ (even though `<circle>`, `<ellipse>`, and rounded `<rect rx/ry>` remain non-carriers for QIM embedding in §4.1). Because sampling integrates over continuous outlines of all visible shapes and paths, **it is invariant to `convertShapeToPath`, single-anchor deletion/insertion, `mergePaths`, `makeArcs`, and arc-to-cubic lowering**.
2. Compute 6 baseline continuous global invariants:
   - Normalized aspect ratio $f_0 = W / H$ (bin width $g_0 = 0.05$)
   - Curve centroid $\mu_u, \mu_v$ ($g_1 = g_2 = 0.05$)
   - Curve standard deviations $\sigma_u, \sigma_v$ ($g_3 = g_4 = 0.05$)
   - Normalized total path arc length $L_{\text{tot}} / S$ ($g_5 = 0.25$)
3. Quantize each $f_j$ to $q_j = \lfloor f_j / g_j + 0.5 \rfloor$. Define `icon_bind = SHA256(b"svgwm-v1|bind|" + pack(">6i", q0..q5))[:16]` (128-bit digest format, **not** 128 bits of min-entropy).
4. **Honest Entropy & Keyless Caveat + Phase 1 Collision Gate:**
   - The 6-scalar descriptor has **far fewer than 128 effective bits of entropy** (especially across centered square icons) and is **keyless** (computable by any adversary from the public SVG); any icons falling into the same quantized bin share `icon_bind` and thus share `K_perm` and `K_dither`.
   - **Mandatory Phase 1 Measurement (`run_corpus_profile.py`):** Compute and log the **distinct-value count**, **max bin occupancy**, and **pairwise collision rate** of `icon_bind` across the full 315-SVG corpus.
   - **Branching Policy Based on Phase 1 Measurement:**
     - *If distinct values $< 90\%$ of 315 OR max bin occupancy $\ge 3$:* Upgrade `G_curve` by appending a **coarse $2\times 2$ normalized arc-length quadrant histogram** $(h_{00}, h_{01}, h_{10})$ (3 independent fractions of the $M=256$ samples, bin width $g_h = 0.08$), re-measuring distinct-value count, max bin occupancy, and the fraction of icons having $> 2$ boundary-close features under the candidate cap $G_{\text{cand}} \le 2^2 = 4$ (testing only the $\le 2$ scalars nearest a bin edge, keeping union bounds unchanged).
     - *If non-trivial collisions persist even after augmentation (or if keeping the 6-scalar baseline):* Report the exact measured distinct-value count, max bin occupancy, and collision rate in the paper and **weaken C3 explicitly** to *"reduces keystream reuse across geometrically distinct icons (measured collision rate X%), without guaranteeing cryptographic uniqueness for colliding bins."*
5. **Boundary-margin tolerance at verification:** Under QIM ($\Delta_{\text{vb}}/2$) + optimizer rounding ($\epsilon_{\max}$), $(\mu_u, \mu_v, \sigma_u, \sigma_v)$ shift by $\le 0.002$ ($\ll 0.05$) and $L_{\text{tot}}/S$ shifts by $\le 0.01$ ($\ll 0.25$). At extraction, if any scalar $f_j$ falls within $\tau_{\text{edge}} = 0.12\,g_j$ of a bin half-integer boundary, include the adjacent bin in the verifier's candidate set, capped at the 2 closest boundary scalars ($G_{\text{cand}} \le 2^2 = 4$; typically $G_{\text{cand}} = 1$). Accounted for explicitly in the union bound (§4.5).

---

### 4.3 Geometry-Stable Anchor Selection, Hysteresis & Canonical Ordering (`anchors.py`)

#### Step A: Candidate Extraction & Primary Structural Canonical Ordering
- **Primary Canonical Order — Structural Order (`document order → subpath order → vertex order`):** Traverse visible elements in SVG DOM order, subpaths in `d`-string order, and on-curve vertices in segment order. Verified in `optimizer_transform_catalog.md` to be preserved by SVGO (`mergePaths`, `convertShapeToPath`, `convertPathData`), Scour, `usvg`, and Silk, with **zero single-linkage chaining risk** and **zero coordinate-swap risk** on symmetric icons.
- **Ablation / Fallback Only — Gap-Clustered Spatial Ordering:** Implemented separately and evaluated solely under `iso_dom_shuffle` (DOM reordering ablation), where we measure and report the single-linkage chaining rate (% of icons/logos with a cluster spanning $> 6\Delta_{\text{vb}}$ in $x$).
- Deduplicate explicit closing endpoints within $2\epsilon_{\max}$ of subpath start `M`, and ignore zero-length segments ($< 10^{-6} S$).

#### Step B: Symmetric Strict Filter Rules & Near-Threshold Flagging (Resolving Circularity)
Let worst-case 2D Euclidean vertex displacement from embedding + optimization be:
$$\rho_{\text{tot}} = \frac{\Delta_{\text{vb}}}{\sqrt{2}} + \sqrt{2}\,\epsilon_{\max}.$$
To eliminate embed/extract filter mismatch, **both embedder and extractor apply the exact same strict acceptance rule**:
1. **Strict minimum segment length:** Both incoming and outgoing segments must satisfy
   $$L_{\text{in}}, L_{\text{out}} \ge L_{\text{strict}} = L_{\min} + \delta L, \qquad L_{\min} = \max(6\Delta_{\text{vb}}, 0.015 S), \qquad \delta L = 2\rho_{\text{tot}}.$$
2. **Strict turning angle (non-collinear, non-$G^1$-smooth):**
   $$\theta_i = \arccos(\operatorname{clip}(\mathbf{t}_{\text{in}} \cdot \mathbf{t}_{\text{out}}, -1, 1)) \in [20^\circ + \delta\theta_i,\; 160^\circ - \delta\theta_i]$$
   (open subpath endpoints pass if their adjacent segment $\ge L_{\text{strict}}$), where the analytic per-vertex margin is:
   $$\delta\theta_i = \arcsin\!\left(\min\!\left(1, \frac{2\rho_{\text{tot}}}{L_{\text{in}}}\right)\right) + \arcsin\!\left(\min\!\left(1, \frac{2\rho_{\text{tot}}}{L_{\text{out}}}\right)\right)$$
   (converted to degrees; floor $3^\circ$; vertices with $\delta\theta_i > 25^\circ$ rejected).
3. **Arc safety & overlapping junctions:** Exclude arc endpoints whose chord $+ 2\Delta_{\text{vb}}$ would exceed $2r$, and exclude multi-subpath coincident vertices within $4\Delta_{\text{vb}}$ to prevent visual seam cracking.
4. **Near-Threshold Flagging ($F$):** Both embedder and extractor flag any candidate vertex lying within $\pm \delta L$ of $L_{\text{strict}}$ or within $\pm \delta\theta_i$ of the strict angle boundaries ($20^\circ + \delta\theta_i$ or $160^\circ - \delta\theta_i$) as a **near-threshold vertex** ($v \in F$). Flagged positions become **priority indel-hypothesis positions** during blind verification (§4.5).

#### Step C: Embed-Time Flipper-Pruning Loop (Simulation Only — No Optimizer Leakage)
1. Initialize active anchor set $A^{(0)}$ using the **strict rule** (Step B) — identical to what the extractor runs.
2. For iteration $t = 0, 1, \dots, T_{\max} - 1$ ($T_{\max} = 5$):
   - Embed QIM coordinates on $A^{(t)}$ and serialize (non-members remain untouched).
   - Apply **ONLY** the mathematical rounding simulation from `delta_derivation.md` (`strongRound(p)` + worst-case $\pm \epsilon_{\max}$ coordinate perturbation; **never** run `svgo`, `scour`, `minify`, `oxvg`, or `silk` inside embedding).
   - Re-extract $\hat{A}^{(t)}$ using the **same strict rule**.
   - **Acceptance criterion:** Run simulated `verify()` **with $\delta$-indel search** on the simulated-rounded SVG. Accept (`CONVERGED`) iff simulated `verify()` passes (valid MAC/Tier-0 check) **and** total cumulative pruned anchors $|A^{(0)} \setminus A^{(t)}| \le \delta$. *(Note: once a flipping vertex is pruned and restored to its original coordinate, it typically still passes the strict rule and therefore appears as an expected extractor insertion inside flagged set $F$; requiring exact $\hat{A}^{(t)} == A^{(t)}$ with zero insertions after pruning would falsely reject valid icons.)*
   - Otherwise, identify active flippers $U_{\text{flip}}^{(t)}$ (anchors in $A^{(t)}$ that dropped out or whose shift promoted an unflagged neighbor), prune them ($A^{(t+1)} = A^{(t)} \setminus U_{\text{flip}}^{(t)}$), and restore their original coordinates. If cumulative pruned count $> \delta$ or $|A^{(t+1)}| < 10$, **REJECT (`UNSTABLE_GEOMETRY`)**.
3. **Termination & empirical convergence:** Because every non-convergent iteration removes at least one flipper ($|A^{(t+1)}| \le |A^{(t)}| - 1$) and stops once cumulative prunes exceed $\delta$ or $t = T_{\max}$, the loop terminates in at most $\min(T_{\max}, \delta + 1)$ iterations. Convergence without rejection is an empirical property — log iteration counts, cumulative prune counts, and `UNSTABLE_GEOMETRY` rejection rates, and gate empirical convergence rate in Phase 1.

---

### 4.4 Two-Regime Precision-Aligned QIM (`qim.py`)

- **SVGO Rounding Discrepancy Explanation (verified directly in installed `svgo@4.1.0` `plugins/convertPathData.js` lines 139–144 & 1099–1125):** At $p = 0$, `roundData` dispatches to `round` (`Math.round`, $\epsilon_{\text{SVGO}}(0) = 0.5 \implies \Delta_{\min,\text{SVGO}}(0) = 4 \cdot 0.5 = 2.0$), whereas for $0 < p < 20$ it dispatches to `strongRound` with `error = 10^{-p}` ($\epsilon_{\text{SVGO}}(p) = 1.0 \cdot 10^{-p} \implies \Delta_{\min,\text{SVGO}}(p) = 4 \cdot 10^{-p}$, twice standard rounding).
- **Regime A — Decimal Small-Grid** ($S < 128$ or $>5\%$ non-integer coordinates; e.g., Bootstrap `16×16`, Heroicons `24×24`):
  - Target precision $p = 2$ default (also evaluated at $p = 3$), grid unit $u = 10^{-p}$, multiplier $m = 3 \implies \Delta_{\text{vb}} = 6 \cdot 10^{-p}$ (`0.06` at $p=2$, `0.006` at $p=3$).
  - Rendered 2D displacement: at $p=2$ ($\Delta_{\text{vb}} = 0.06$), max 2D shift is **0.0424 px** at $1\times$ ($16\text{ px}$ for `16×16`, $24\text{ px}$ for `24×24`) and **0.170 px** at $4\times$ ($64\text{ px}$ / $96\text{ px}$).
- **Regime B — Integer Large-Grid** ($S \ge 128$ and $\ge 95\%$ integer coordinates; e.g., Material Symbols `960×960`, Font Awesome `512×512`):
  - Precision $p = 0$, grid unit $u = 1$, multiplier $m = 2 \implies \Delta_{\text{vb}} = 4$ (strictly $> \Delta_{\min,\text{SVGO}}(0) = 2.0$, survives Scour `-p 3` where $\epsilon \le 0.5 < 1.0$, and emits exact integers for zero trailing-decimal leakage).
  - Rendered 2D displacement (explicit display-size basis): when a `960×960` icon is displayed at **$24\text{ px}$** ($1\times$, $\alpha = 24/960 = 0.025\text{ px/vb}$), $\Delta_{\text{vb}} = 4$ yields **0.0707 px** at $1\times$ ($24\text{ px}$), **0.283 px** at $4\times$ ($96\text{ px}$), and **1.13 px** at $16\times$ ($384\text{ px}$). For `512×512` displayed at $24\text{ px}$, **0.133 px** at $1\times$.
- **Exact Grid Arithmetic & Soft Reliability Margin:** Compute in integer grid units $\tilde{c} = c / u$ with secret per-slot dither $r_k \in \{0, \dots, 2m-1\}$:
  $$\text{offset}_k(b) = (r_k + b \cdot m) \bmod 2m, \qquad \tilde{c}_w = 2m \cdot \operatorname{round}\!\left(\frac{\tilde{c} - \text{offset}_k(b)}{2m}\right) + \text{offset}_k(b), \qquad c_w = \tilde{c}_w \cdot u.$$
  At extraction, compute $e_b = |\hat{c} - Q_b(\hat{c})|$ and signed soft margin $s_k = e_1 - e_0$ (summed across cyclic repetitions; hard bit $\hat{b} = 0$ iff $\sum s_k \ge 0$).

---

### 4.5 Cryptographic Hierarchy, Three-Tier Payloads & Indel-Tolerant Verification (`crypto.py`, `ecc.py`, `payload.py`, `codec.py`)

#### Per-Icon Bound HKDF-SHA256 Hierarchy
Given 256-bit `K_master`, fixed salt `b"svgwm-v1-salt"`, and 128-bit `icon_bind` (§4.2):
- `K_perm   = HKDF(K_master, info=b"svgwm-v1|perm|"   + icon_bind, length=32)` → rejection-sampled Fisher–Yates permutation over `[0..N-1]` via `HMAC-SHA256(K_perm, counter_be32)`.
- `K_dither = HKDF(K_master, info=b"svgwm-v1|dither|" + icon_bind, length=32)` → per-slot $r_k \in \{0, \dots, 2m-1\}$ via `HMAC-SHA256(K_dither, k_be32)`.
- `K_mac    = HKDF(K_master, info=b"svgwm-v1|mac",                length=32)` → payload authentication key.
- `K_zero   = HKDF(K_master, info=b"svgwm-v1|tier0|"  + icon_bind, length=32)` → Tier 0 keyed bitstring PRF.

#### Three-Tier Capacity & Payload Budgets

| Tier | Anchor Range $N$ | Raw Bits ($2N$) | Authenticated Payload | ECC (`reedsolo`) | Single-Hypothesis $P_{\text{fa}}$ | Union-Bounded $P_{\text{fa}}$ (with search) |
|---|---|---|---|---|---|---|
| **Below Floor** | $N < 10$ | $< 20$ | Reject (`UNWATERMARKABLE`) | None | N/A | N/A |
| **Tier 0** *(Zero-Bit)* | $10 \le N < 30$ | $20\text{–}58$ | $w = \text{PRF}(K_{\text{zero}}, \text{"t0"} \,\|\, \text{owner\_id}_{16} \,\|\, 2N)$ | Binomial Hamming threshold $\tau_H(2N)$ | Chosen dynamically per $N$ | **$\le \alpha_{\text{T0}} = 10^{-4}$** per checked `owner_id` ($\delta = 1$) |
| **Tier 1** *(Icons)* | $30 \le N < 64$ | $60\text{–}126$ | `12-bit owner_id` $\|$ `32-bit HMAC-SHA256(K_mac, "t1" \|\| owner_id \|\| icon_bind)` (**44 bits**) | `RSCodec(4, nsize=15, c_exp=4, prim=0x13)` (**60 bits**; corrects 2 nibble errors or 4 erasures) + soft cyclic repetition | $2^{-32}$ | $\le 2^{-21.9}$ ($\delta=1$, $H_{\text{tot}}\le 1{,}040$) / $\le 2^{-18}$ ($\delta=2$, $H_{\text{tot}}\le 2^{14}$) |
| **Tier 2** *(Logos)* | $N \ge 64$ | $\ge 128$ | `16-bit owner_id` $\|$ `16-bit icon_id` $\|$ `64-bit HMAC-SHA256(K_mac, "t2" \|\| owner_id \|\| icon_id \|\| icon_bind)` (**96 bits**) | `RSCodec(4, nsize=16, c_exp=8)` (**128 bits**; corrects 2 byte errors or 4 erasures) + soft cyclic repetition | $2^{-64}$ | $\le 2^{-51.7}$ ($\delta=1$, $\hat{N}\le 300$) / **$\le 2^{-50}$** ($\delta=2$, $H_{\text{tot}}\le 2^{14}$) |

- **Note on Tier 0 Bit-Error Tolerance (Intentional Monotonicity):** Fixing a uniform per-icon false-accept budget $\alpha_{\text{T0}} = 10^{-4}$ under the union bound $H_{\text{tot}}(N) \cdot \sum_{k=\tau_H}^{2N}\binom{2N}{k}2^{-2N} \le \alpha_{\text{T0}}$ (for $|O| = 1$ candidate owner, scaling as $\alpha_{\text{T0}}/|O|$ when querying $|O|$ owners; $T_{\text{cand}}=1$ within Tier 0) intentionally yields increasing error tolerance with $N$: at $\delta=1$ ($H_{\text{tot}} \le 4(2N+2)$), $N=10$ ($L=20$) permits **0 bit errors** ($\tau_H=20$, bound $8.4\times 10^{-5}$), $N=15$ ($L=30$) permits **2 bit errors** ($\tau_H=28$, $5.6\times 10^{-5}$), $N=20$ ($L=40$) permits **4 bit errors** ($\tau_H=36$, $1.6\times 10^{-5}$), and $N=25$ ($L=50$) permits **7 bit errors** ($\tau_H=43$, $2.2\times 10^{-5}$). This reflects the exact information-theoretic capacity floor of 20-bit icons.

#### Indel-Tolerant Blind Verification (`codec.py`)
Because Fisher–Yates over `[0..N-1]` desynchronizes if an optimizer drops or adds an anchor, verification executes a priority-ordered hypothesis search over `(G_cand, T_cand, indel_hypotheses)` (with **$\delta = 1$ implemented first in Phase 2**; $\delta = 2$ extension added in Phase 3 if needed):
1. **Geometry-boundary candidates:** $G_{\text{cand}} \le 4$ (§4.2).
2. **Tier-boundary fallback:** $T_{\text{cand}} = 2$ only if $\hat{N}$ is within $\pm \delta$ of boundary $30$ or $64$; else $1$.
3. **Indel hypotheses over $\hat{N} \pm \delta$ (Near-Threshold Set $F$ Tested First):**
   - **0-indel ($N = \hat{N}$):** 1 hypothesis (fast path succeeds immediately when anchors match).
   - **Priority stage (flagged near-threshold set $F$, size $f = |F|$):** Test 1-insertion at indices $i \in F$ and 1-deletion at slots immediately adjacent to $F$ first ($H_{\text{prio}}(\delta=1) \le 2f + 2$, typically $\le 12$ hypotheses — instant early exit for boundary flips and embed-pruned flippers!).
   - **Full $\delta = 1$ fallback:** If priority stage fails, test all remaining 1-deletion slots ($N = \hat{N} + 1$, $\hat{N} + 1$ total; inserting zero-margin erasure sentinel `s = 0.0` passed via `erase_pos` to `reedsolo.decode()`) and 1-insertion slots ($N = \hat{N} - 1$, $\hat{N}$ total).
     - Exact count: $H_{\text{indel}}(\hat{N}, \delta=1) = 1 + (\hat{N} + 1) + \hat{N} = 2\hat{N} + 2$.
   - **Extended $\delta = 2$ stage (Tier 1 & Tier 2 only; default $\delta = 1$ for Tier 0 to protect 20-bit FPR):** Prioritize 2-indel pairs touching $F$, then remaining 2-deletion ($\binom{\hat{N}+2}{2}$, up to 4 erasures within `nsym=4`) and 2-insertion ($\binom{\hat{N}}{2}$) pairs, **capped at $H_{\text{indel}} \le 2{,}048$ total** (including $\delta = 0, 1$).
   - **Recomputed Total Hypothesis Counts & Union Bounds** ($H_{\text{tot}} = G_{\text{cand}} \cdot T_{\text{cand}} \cdot H_{\text{indel}}(\hat{N}, \delta)$):
     - **Priority-only speed bound** (average-case latency, not worst-case FPR): $H_{\text{prio}} \le 2f + 2$.
     - **Worst-case $\delta = 1$:**
       - Tier 0 ($N \le 29, T_{\text{cand}}=1$): $H_{\text{tot}} \le 4(2\hat{N}+2) \le 248 \implies$ dynamic $\tau_H(2N)$ enforces $P_{\text{fa}}^{\text{(T0)}} \le 10^{-4}$.
       - Tier 1 ($\hat{N} \le 64$): $H_{\text{indel}} \le 130 \implies H_{\text{tot}} \le 4 \cdot 2 \cdot 130 = 1{,}040 \implies P_{\text{fa}}^{\text{(T1, }\delta=1)} \le 1{,}040 \cdot 2^{-32} \approx 2.42 \times 10^{-7} < 2^{-21.9}$.
       - Tier 2 ($\hat{N} \le 300$): $H_{\text{indel}} \le 602 \implies H_{\text{tot}} \le 4 \cdot 2 \cdot 602 = 4{,}816 \implies P_{\text{fa}}^{\text{(T2, }\delta=1)} \le 4{,}816 \cdot 2^{-64} \approx 2.61 \times 10^{-16} < 2^{-51.7}$.
     - **Worst-case $\delta = 2$ (capped at $H_{\text{indel}} \le 2{,}048$):** $H_{\text{tot}} \le 4 \cdot 2 \cdot 2{,}048 = 16{,}384 = 2^{14}$:
       - Tier 1: $P_{\text{fa}}^{\text{(T1, }\delta=2)} \le 2^{14} \cdot 2^{-32} = \mathbf{2^{-18}} \approx 3.81 \times 10^{-6}$.
       - Tier 2: $P_{\text{fa}}^{\text{(T2, }\delta=2)} \le 2^{14} \cdot 2^{-64} = \mathbf{2^{-50}} \approx 8.88 \times 10^{-16}$.

---

### 4.6 Threat Model & Limitations

- **Adversary / Pipeline Model:**
  1. **Benign Web Asset Pipelines (Primary Threat):** Lossy SVG optimizers (primarily `SVGO` and `Scour`, plus `tdewolff/minify` and experimental `OXVG`) applying coordinate precision rounding, `strongRound`, abs$\leftrightarrow$rel conversion, shape-to-path lowering, path merging, curve-to-arc/line simplification, and metadata/attribute stripping.
  2. **Opportunistic Forgery / Multi-Icon Estimation Adversary (Cryptographic Threat):** An attacker who collects $\ge 3$ watermarked icons from the same owner (without `K_master`) and attempts to (a) infer per-slot QIM lattice offsets $r_k \bmod 2m$ to strip or overwrite watermarks, (b) forge a valid `(owner_id, MAC)` for a new icon, or (c) transplant an extracted watermark codeword from Icon A onto Icon B.
  - **How `svgwm` mitigates (2):** Per-icon `icon_bind` randomizes `K_perm`, `K_dither`, and `K_zero` across geometrically distinct icons and binds the truncated HMAC to each icon's curve geometry (defeating cross-icon transplant across non-colliding bins; colliding bins remain a documented limitation).
- **Explicit Out-of-Scope Attacks & Limitations:**
  - **Geometric/RST & Destructive Attacks:** Arbitrary rotation, non-uniform scaling, mirroring/flipping, manual redrawing/re-tracing, rasterization-and-revectorization, and heavy geometric simplification (e.g., aggressive Douglas–Peucker decimation or $p=0$ rounding on `24×24` icons) are **out of scope**.
  - **DOM / Subpath Reordering:** Because primary canonical ordering is structural (`document → subpath → vertex`), arbitrary reordering of sibling `<path>` elements or subpaths breaks slot synchronization (evaluated via `iso_dom_shuffle`; only the optional gap-clustered spatial ordering ablation tolerates DOM shuffling, at the cost of single-linkage chaining risk on dense geometry).
  - **Decoy-Shape Insertion (DoS on `icon_bind`):** Because `G_curve` integrates over all visible paths, an adversary who appends a visible decoy shape (even a small unobtrusive dot or background rectangle) perturbs $L_{\text{tot}}/S$ and curve moments, shifting `icon_bind` and causing blind verification failure (evaluated via `iso_decoy_shape`).
  - **Keyless Low-Entropy `icon_bind` Collisions (Tier 0/1):** Icons from the same owner that fall into the same quantized `G_curve` bin (including identical-geometry recolored icons or visually distinct centered icons colliding in coarse bins) share `K_perm`/`K_dither`, allowing residue-constancy leakage across colliding icons (measured empirically in Phase 1; partially mitigated in Tier 2 via `icon_id`).
  - **Symmetric Verification Only:** HMAC-SHA256 requires the verifier to hold `K_master` (no public/asymmetric verifiability; 512-bit Ed25519 is infeasible at 10–40 anchors).
  - **Dedicated Adaptive Removal:** A knowledgeable adversary willing to add random coordinate noise $> \Delta_{\text{vb}}/4$ to every vertex can destroy the mark (at the cost of degrading visual quality, especially on pixel-aligned `16×16` icons).

---

### 4.7 SVG Serializer (`serializer.py`)

Unchanged core mechanics from v1: rigid off-curve Bézier handle translation ($C_2^{\text{prev}}, C_1^{\text{next}}$ shifted by $+\delta$ and rounded to $p$ decimals to preserve $G^1$/$C^1$ smoothness), closed-subpath `M`/closing-endpoint synchronization, minimal clean numeric formatting (Regime A up to $p$ decimals without trailing zeros; Regime B exact integers), integrated with the §4.3 Step C simulated pruning loop.

- **H/V Edge Slant Trade-Off:** Perturbing individual endpoints of axis-aligned horizontal (`H`) or vertical (`V`) segments by up to $\pm \Delta_{\text{vb}}/2$ introduces slight **H/V edge slant** (breaking exact axis alignment, preventing SVGO `lineShorthands` `h`/`v` compression on affected segments, and introducing subtle sub-pixel anti-aliasing along crisp stems). This effect is evaluated explicitly in the §6.3 SSIM & file-size analysis.

---

## 5. Baselines & Related-Work Comparator Scope (`src/svgwm/baselines/`)

Core benchmark implements **3 baselines** (all sharing a common `embed`/`extract` interface):
1. **`B0` — Distortion-Matched Optimizer-Unaware QIM (`b0_naive_qim.py`):** Uses the exact same stable anchors, cryptographic payload/ECC, and **matched distortion budget** (same step $\Delta_{\text{vb}}$ / max-shift $\Delta_{\text{vb}}/2$ across a $\Delta$ sweep for both `svgwm` and `B0`: $\Delta_{\text{vb}} \in \{0.02, 0.04, 0.06, 0.08\}$ in Regime A and $\{2, 4, 6, 8\}$ in Regime B, preserving $\Delta_{\text{vb}} = 2m$ with integer $m \ge 1$ for Regime B integer cosets), **without** precision-aligned cosets (continuous uniform float dither $d_k \in [-\Delta_{\text{vb}}/2, \Delta_{\text{vb}}/2)$ — yielding unaligned floats on both decimal and integer grids), without rigid handle shift, and without $\delta$-indel hypothesis search.
   - **Expected Comparative Behavior (Honest C2 Framing):** At matched $\Delta_{\text{vb}} > 4\epsilon_{\text{SVGO}}(p)$, `svgwm` and `B0` are expected to **tie** on standard SVGO `p ≥ 2` when anchors remain intact; `svgwm` differentiates itself on **robustness vs. max-shift curves** under **coarse integer rounding** (Regime B integer cosets avoid snapping & preserve zero-decimal stealth), **cumulative uncompensated `abs→rel` drift** (`iso_abs_rel_uncomp`), and **anchor indels** ($\delta$-indel search).
2. **`B1` — Coordinate Last-Digit / LSB (`b1_lsb.py`, `svgsteg`-style):** Encodes payload bits into parity of the last decimal digit (padded to 3 decimals). Expected: 0% BER unattacked, ~50% BER under optimizer rounding.
3. **`B4` — Plaintext `data-*` DOM Attribute (`b4_data_attr.py`, `StegoToolkit`-style control):** Stores payload in `<svg data-wm="...">`. Expected: survives SVGO `preset-default`, 100% destroyed by `svgo_strip_data`, `usvg`/strict scrubbers, and `scour_p3_agg` — validating Guardrail #4.

- **Related-Work Comparator Scope Note:** Prior robust vector-map watermarking methods (e.g., DFT/Fourier-descriptor schemes such as Doncel et al. 2007, DWT/V-system frequency-domain schemes such as Chen et al. 2024, and GIS-map QIM such as Wang et al. 2023 / Wu et al. 2025) require $\ge 150\text{–}300$ vertices per polyline and double-precision GIS coordinates, making them structurally inapplicable to 10–40 anchor icons; `B0` therefore serves as the icon-adapted QIM comparator alongside SVG-native baselines `B1` and `B4`.
- **Deferred ("If Time Permits / Future Work"):** `B2` (Cubic Bézier Subdivision, Blinova & Urbanovich 2021) and `B3` (Reversible Difference Expansion, Wu & Wang 2009).

---

## 6. Dataset, Deduplicated Benchmark Matrix & Statistical Rigor (`experiments/`)

### 6.1 Scoped Core Dataset (`fetch_datasets.py`)
- **Core Dataset (315 SVGs — fixed seed `42`, stratified, exact commit SHAs & `LICENSE` files saved):**
  1. **Bootstrap Icons** (`twbs/icons`, MIT, `16×16` decimal, pixel-aligned) — **100 icons** (Regime A)
  2. **Heroicons** (`tailwindlabs/heroicons`, MIT, `24×24` decimal) — **100 icons** (Regime A)
  3. **Material Symbols** (`google/material-design-icons`, Apache 2.0, `0 -960 960 960` integer) — **100 icons** (Regime B)
  4. **Openly Licensed Logos** (`simple-icons/simple-icons` CC0 1.0 / Wikimedia PD, 50–300 anchors) — **15 logos** (Tier 2 validation)
- **Deferred ("If Time Permits / Future Work"):** Feather Icons (`24×24`), Tabler Icons (`24×24`), and Font Awesome Free (`512×512`) — expanding from 315 to 620 SVGs.

### 6.2 Deduplicated Core Transformation Matrix (`optimizers.py`) — **15 Distinct Transforms**

| # | Attack ID | Configuration & Exact Semantics | Regime A (`p=2`) Expectation | Regime B (`Δ=4`) Expectation |
|---|---|---|---|---|
| 1 | `none` | Unmodified watermarked SVG | Pass | Pass |
| 2 | `svgo_p3` | **Main pipeline:** SVGO `v4.1.0` `preset-default` (`floatPrecision: 3`) | Pass *(ties `B0` at matched $\Delta$)* | Pass |
| 3 | `svgo_aggressive` | **Main pipeline:** SVGO `v4.1.0` `multipass: true`, `p=2`, `mergePaths: {force: true}`, `convertShapeToPath: {convertArcs: true}` | Pass *(ties `B0` at $\Delta\ge 0.06$)* | Pass |
| 4 | `svgo_strip_data` | SVGO `v4.1.0` `preset-default` + `removeAttrs: {attrs: 'data-.*'}` | Pass (`B4` fails) | Pass (`B4` fails) |
| 5 | `scour_p5` | **Main pipeline:** Scour `v0.38.2` default (`-p 5` **sig digits**: 3 dec for $c\in[10,24]$, $\epsilon\le 5\times 10^{-4}$; 2 dec on `960×960`, $\epsilon\le 5\times 10^{-3}$) | Pass | Pass |
| 6 | `scour_p4` | **Main pipeline:** Scour `v0.38.2` `-p 4` **sig digits** (2 dec for $c\in[10,24]$, $\epsilon\le 5\times 10^{-3} < 0.015$; matched to Regime A envelope) | Pass | Pass |
| 7 | `scour_p3_agg` | Scour `v0.38.2` `-p 3` **sig digits** + ID/comment/metadata stripping (1 dec for $c\in[10,24]$, $\epsilon\le 0.05 > 0.015$; integer on `960×960`, $\epsilon\le 0.5 < 1.0$) | **Expected Failure** *(out-of-envelope stress test)* | Pass *(differentiates vs. `B0`)* |
| 8 | `minify_default` | **Independent 3rd optimizer:** `tdewolff/minify v2.25.0` default (`--svg-precision` unset `[VERIFY semantics]`) | Pass `[VERIFY]` | Pass `[VERIFY]` |
| 9 | `minify_prec` | **Independent 3rd optimizer (explicit precision):** `tdewolff/minify v2.25.0 --svg-precision=4` `[VERIFY semantics: sig-digits vs. decimal places]` | Pass `[VERIFY]` | Pass `[VERIFY]` |
| 10 | `oxvg_default` | **Experimental (0.0.x, SVGO-correlated):** `@oxvg/napi v0.0.10` (`optimise(svg)`) | Pass | Pass |
| 11 | `iso_abs_rel_uncomp` | Uncompensated abs$\to$rel conversion rounded to $p=2$ (Regime A) / $p=0$ (Regime B) | Pass (`B0` degrades under drift) | Pass (`B0` degrades under drift) |
| 12 | `iso_merge_paths` | SVGO `mergePaths: {force: true}` only | Pass | Pass |
| 13 | `iso_transform_wrap` | Wrap children in `<g transform="translate(1.5,-0.5)">` + bake via SVGO `p=3` | Pass | Pass |
| 14 | `iso_dom_shuffle` | Random sibling `<path>` reorder *(tests structural order failure vs. spatial-order ablation)* | **Expected Failure** *(structural)* / Ablation check | **Expected Failure** *(structural)* / Ablation check |
| 15 | `iso_decoy_shape` | Append tiny visible decoy `<rect>`/`<path>` *(tests `G_curve` `icon_bind` sensitivity to decoy insertion)* | **Expected Failure** *(adversarial stress test)* | **Expected Failure** *(adversarial stress test)* |

- **Exact Run-Count Accounting:**
  - **Core Benchmark (`run_benchmark.py`):** $315\text{ SVGs} \times 4\text{ schemes} \times 15\text{ transforms} = \mathbf{18{,}900}$ evaluate runs (+ $1{,}260$ embed runs).
  - **Precision-Sweep Ablation (`run_ablation.py`):** $315\text{ SVGs} \times 2\text{ QIM schemes (svgwm, B0)} \times 9\text{ additional rounding points}$ (`round_std_p{0..4}` + `svgo_p{0,1,2,4}`; `svgo_p3` reused) $= \mathbf{5{,}670}$ runs.
  - **Distortion-Matched $\Delta$ Sweep (`run_ablation.py`):** $315\text{ SVGs} \times 2\text{ QIM schemes (svgwm, B0)} \times 3\text{ extra }\Delta\text{ values} \times 4\text{ key transforms}$ (`svgo_p3`, `svgo_aggressive`, `scour_p3_agg`, `iso_abs_rel_uncomp`; default $\Delta$ reused) $= \mathbf{7{,}560}$ runs *(produces **robustness vs. max-shift** curves)*.
  - **$\delta = 0$ (No Indel Search) Ablation (`run_ablation.py`):** $315\text{ SVGs} \times 1\text{ scheme (svgwm }\delta=0\text{)} \times 7\text{ optimizer pipelines}$ (`svgo_p3`, `svgo_aggressive`, `scour_p5`, `scour_p4`, `minify_default`, `minify_prec`, `oxvg_default`) $= \mathbf{2{,}205}$ runs *(isolates recovery gain from $\delta$-indel search)*.
  - **Spatial-Ordering Chaining Ablation (`run_ablation.py`):** $315\text{ SVGs} \times 2\text{ transforms}$ (`none`, `iso_dom_shuffle`) $= \mathbf{630}$ runs.
  - **Total Core Experiment Evaluations:** **34,965 runs** (~5–8 min using batched Node SVGO worker + Python `ProcessPoolExecutor`).
- **Deferred Optimizers ("If Time Permits"):** `Silk v0.7.1` (`silk -precision 2` / default) and manual Inkscape/Figma export spot-checks.

### 6.3 Metrics, Statistical Protocol & Security Tests (`metrics.py`, `steganalysis.py`, `generate_paper_assets.py`)

1. **Robustness & Diagnostics:**
   - **Exact Anchor-Set & Order Match Rate** vs. **Soft Anchor Retention Rate** (reported separately!).
   - Raw BER (pre-ECC), Post-ECC BER, Exact Payload Recovery Rate (%), Authentication TPR (%).
   - **Robustness vs. Max-Shift Curves:** Plot recovery rate & BER against matched max 2D displacement ($\Delta_{\text{vb}}/\sqrt{2}$) comparing `svgwm` vs. distortion-matched `B0` across SVGO `p≥2`, coarse integer rounding, and `iso_abs_rel_uncomp`.
   - Flipper-pruning loop iterations, cumulative prune count & `UNSTABLE_GEOMETRY` rejection rate (%).
   - `icon_bind` corpus distinct-value count, max bin occupancy, and pairwise collision rate.
2. **FPR & Security Validation:**
   - **Tier 0 Monte Carlo FPR ($10^6$ trials):** Run $10^6$ trials on random soft-QIM observations / wrong keys for Tier 0 only (where $\alpha_{\text{T0}} = 10^{-4}$ expects $\sim 100$ false accepts, giving tight statistical power against the binomial union bound).
   - **Tiers 1 & 2 FPR Validation (RS Acceptance Rate + Truncated-Tag Scaling):** Because $P_{\text{fa}} \le 2^{-18}$ (Tier 1) and $\le 2^{-50}$ (Tier 2) cannot be empirically resolved at $10^6$ trials, validate the two multiplicative factors independently:
     1. Measure the empirical **RS random-word acceptance rate (`p_RS`)** over $10^5$–$10^6$ random/wrong-key soft words for $\text{RS}(15,11)$ and $\text{RS}(16,12)$ (with and without `erase_pos`). Note analytically that for $\text{RS}(15,11)$ over $\text{GF}(16)$ with 0 erasures, $p_{\text{RS}} = (1 + 15\cdot 15 + \binom{15}{2}15^2)/16^4 \approx \mathbf{0.364}$ ($\approx 0.36$), and **increases with erasures** (reaching $p_{\text{RS}} = 1.0$ when 4 erasures are passed via `erase_pos`, since a 4-erasure MDS decoder uniquely maps every input word to a valid codeword).
     2. Run a **truncated-tag scaling test** at **$t \in \{16, 20, 24\}$ bits** over $10^6$ trials under full hypothesis search, comparing empirical false-accept rates directly against the exact independence bound **$1 - (1 - 2^{-t})^{H_{\text{tot}}}$** (and the erasure-free tightened curve $1 - (1 - p_{\text{RS}}\cdot 2^{-t})^{H_{\text{tot}}}$) before extrapolating to $t = 32$ ($P_{\text{fa}} \le 2^{-18}$) and $t = 64$ ($P_{\text{fa}} \le 2^{-50}$).
   - **Clean-Icon Sanity Check ($N = 315$ unwatermarked SVGs):** Report the **Rule-of-Three** upper 95% confidence bound ($\text{FPR} \le 3/315 \approx 0.95\%$, or $0.48\%$ if expanded to 620) strictly as a real-data bias sanity check, *not* proof of $2^{-32}$/$2^{-50}$.
   - **Colliding-Icon Residue-Constancy Test (`test_crypto_binding.py`):** Test **both** (a) distinct non-colliding icons of the same owner (confirming uniform per-slot residues mod $2m$, $\chi^2$ $p > 0.05$, pairwise collision $\approx 1/(2m)$) and (b) **colliding icons sharing the same `icon_bind` bin** (sourced from Phase 1 collisions or synthetic bin-colliding icons, demonstrating honestly that colliding icons leak constant per-slot residues mod $2m$, matching the documented §4.6 keyless-binding limitation).
3. **Perceptual Fidelity, H/V Edge Slant & Pixel-Aligned Icon Analysis:**
   - Max 2D geometric shift (viewBox units & rendered px with explicit display sizes: `16 px` for `16×16`, `24 px` for `24×24` and `960×960` at $1\times$; $4\times$ and $16\times$ multiples).
   - Raster fidelity via `resvg-py` at $1\times, 4\times, 16\times$: **SSIM**, **PSNR**, max pixel diff, % changed pixels.
   - **H/V Edge Slant & Pixel-Aligned Fidelity Analysis:** Explicitly evaluate how perturbing endpoints of horizontal/vertical stems introduces slight **H/V edge slant** (breaking exact axis alignment and causing sub-pixel stair-stepping / anti-aliasing diffs on crisp pixel-aligned icons like **Bootstrap `16×16`** at $1\times = 16\text{ px}$ vs. $4\times = 64\text{ px}$). Report per-library SSIM, max pixel diff, and fraction of broken `H`/`V` segments separately rather than masking `16×16` inside a pooled average.
   - File-size delta: raw bytes and gzip bytes (before and after `svgo_p3`).
4. **RQ8 Steganalysis (Core):** Trailing-digit **LSD Pearson $\chi^2$ test** ($p$-value, clean vs. watermarked, separated by Regime A decimal vs. Regime B integer). *(SVGO byte-shrinkage residual deferred to "if time permits".)*
5. **Cluster Bootstrap & Per-Library CIs:**
   - Report **per-library** means/medians with icon-level bootstrap 95% CIs ($B = 2000$, seed `42`).
   - Report **aggregate** statistics via **library-cluster bootstrap** (accounting for within-library correlation) alongside macro-averages across libraries.

---

## 7. Risk-Ordered Schedule (Dec 5 → Dec 20, Early Topic Registration & Overlapped Writing)

| Phase | Dates | Scope & Deliverables | Hard Acceptance / Go-No-Go Gate |
|---|---|---|---|
| **Phase 0: Env & Tool Verification** | **Dec 5** (Day 1) | Finish `.venv` setup (already verified: `reedsolo==1.7.0`, `resvg-py==0.5.0`, `svgo@4.1.0`, `@oxvg/napi@0.0.10`); install remaining Python deps (`scour==0.38.2`, `cryptography`, `lxml`, `svgelements`, `numpy`, `scipy`, `scikit-image`, `matplotlib`, `pytest`); install pinned `tdewolff/minify@v2.25.0` via Go `[VERIFY tag/install & precision semantics]`; write batched `tools/svgo/run_svgo.mjs`. | Main pipelines (`svgo@4.1.0`, `scour==0.38.2`), `tdewolff/minify@v2.25.0`, experimental `@oxvg/napi@0.0.10`, `resvg-py==0.5.0`, and `reedsolo==1.7.0` pass smoke test with pinned versions logged. |
| **Phase 1: Geometry Core, Guarded Corpus Profile (RQ7) + QIM–SVGO Spike + Topic Registration *(Highest Risk First)*** | **Dec 6–7** (Days 2–3) | Implement `config.py`, `svg_canonical.py`, `anchors.py` (symmetric strict filter + near-threshold flagging), `binding.py` (`G_curve` over paths & shape outlines), `qim.py`, and minimal `serializer.py`. Run `fetch_datasets.py` (315 SVGs, save SHAs & LICENSEs), `run_corpus_profile.py` (strict guarded filter $N$, tier breakdown, `icon_bind` distinct-value count & max bin occupancy), and `spike_qim_svgo.py` (20+ icons across Regime A + B testing SVGO survival & simulated flipper-pruning convergence). **Register topic by Dec 7** using Pivot-B-robust title. | **GO / NO-GO CHECKPOINT (End of Dec 7):** (1) Spike BER $\le 1\%$ on surviving anchors in both regimes & **empirical flipper-pruning convergence rate $\ge 90\%$** (cumulative prunes $\le \delta$ without `UNSTABLE_GEOMETRY`); (2) **Regime A:** keep Tier 1 iff $\ge 50\%$ reach $N \ge 30$ (min viability $\ge 60\%$ at $N \ge 10$), else pivot immediately to Tier 0 (icons) + Tier 2 (logos) per Pivot B; (3) **Regime B (`Material Symbols`):** require $\ge 70\%$ at $N \ge 10$ and $\ge 40\%$ at $N \ge 30$ under guarded filter (else evaluate Font Awesome `512×512` or apply Pivot B to Regime B); (4) **Logos:** $\ge 80\%$ ($\ge 12/15$) reach Tier 2 ($N \ge 64$); (5) **`icon_bind`:** upgrade to $2\times 2$ quadrant histogram if distinct values $< 90\%$ or max bin occupancy $\ge 3$ (or weaken C3 wording). |
| **Phase 2: Crypto, ECC, Payload, Codec ($\delta=1$) & Tests** | **Dec 8–9** (Days 4–5) | Implement `crypto.py`, `ecc.py`, `payload.py`, full `codec.py` (flipper-pruning loop + **$\delta=1$ priority + fallback search first**; $\delta=2$ deferred to Phase 3 if needed), and a **thin `cli.py`** (`embed`/`verify` only). Run all pytest suites (`test_crypto_binding.py`, `test_ecc.py`, `test_qim_stronground.py`, `test_anchors_stability.py`, `test_codec_roundtrip.py`). | All unit tests pass (including colliding & non-colliding residue-constancy test & `strongRound` 0.0-error test); on 30 real icons across `svgo_p3`/`scour_p5`/`minify_default`: **exact anchor-set & order match rate $\ge 90\%$**, **soft retention $\ge 97\%$**, and **post-$\delta=1$ verified recovery $\ge 95\%$**. |
| **Phase 3: Baselines, Full Benchmark & Early Paper Drafting** | **Dec 10–11** (Days 6–7) | Implement distortion-matched `B0`, `B1`, `B4`, `optimizers.py`, `metrics.py`, `steganalysis.py` (+ $\delta=2$ if Phase 2/3 shows $>1$-indel losses). Execute `run_benchmark.py` (18,900 runs + Tier 0 $10^6$ MC FPR + Tier 1/2 `p_RS` & $t\in\{16,20,24\}$ tag scaling + clean sanity check) and `run_ablation.py` (16,065 runs: precision sweep, distortion-matched $\Delta$ sweep, $\delta=0$ ablation, spatial chaining). **Start paper drafting in parallel:** outline & draft Sections 1–2 (`01-pendahuluan.typ`, `02-landasan-teori.typ`). | Zero unhandled parser crashes; CSV/JSON outputs complete; robustness vs. max-shift curves (`B0` vs. `svgwm`) confirm tie on SVGO `p≥2` & differentiation on integer rounding / `abs→rel` drift; $\delta=0$ vs. $\delta\ge 1$ quantifies indel gain; `scour_p3_agg` fails Regime A & passes Regime B; Sections 1–2 drafted. |
| **Phase 4: Statistics, Paper Assets & Section 3 Draft** | **Dec 12–13** (Days 8–9) | Run `generate_paper_assets.py` (per-library CIs, library-cluster bootstrap, Typst `.typ` tables, vector `.svg`/`.pdf` plots); write `implementation/README.md`; freeze code/results; draft Section 3 (`03-implementasi.typ`). *(Only if ahead of schedule: add optional items from §8.)* | All Typst tables and figures compile cleanly inside `makalah/main.typ`; Sections 1–3 complete. |
| **Phase 5: Paper Completion & Submission *(7 Full Days Reserved)*** | **Dec 14–20** (Days 10–16) | **Dec 14–17:** Draft Sections 4–5 (`04-hasil-analisis.typ`, `05-kesimpulan-saran.typ`) + abstract + references → **First Complete Draft (Dec 17)** *(topic registration hard deadline Dec 15 already met on Dec 7)*. **Dec 18–20:** Verify citations/DOIs, tighten IEEE 2-column layout, proofread, submit (**deadline Dec 20**). | Camera-ready 6–10 page IEEE Typst PDF submitted on or before Dec 20. |

---

## 8. Deferred Scope ("If Time Permits / Future Work")

Items explicitly deferred to protect the Dec 14–20 paper writing window (retained in the plan so they can be added on Dec 13 if ahead of schedule, or cited transparently as future work in §5 of the paper):
- Expanding icon corpus from 3 libraries (300 icons) to all 6 libraries (600 icons: adding Feather, Tabler, Font Awesome Free).
- `BCH(63,45,3)` vs. `RS(15,11)` ECC ablation in Tier 1.
- Additional baselines `B2` (Cubic Bézier Subdivision, Blinova & Urbanovich 2021) and `B3` (Reversible Difference Expansion, Wu & Wang 2009).
- Secondary steganalysis metric (SVGO byte-shrinkage residual; LSD $\chi^2$ remains core).
- Secondary/hobby optimizer `Silk v0.7.1` and manual Inkscape/Figma import–re-export spot-checks.

---

## 9. Key Risks & Concrete Mitigations

| Risk | Likelihood | Impact | Mitigation Built Into Plan |
|---|---|---|---|
| **Most icons in Regime A or B have low $N$ under guarded filter** | High | High | Tested **first** in Phase 1 (Dec 6–7) with numeric Go/No-Go criteria for both Regime A and Regime B + Pivot-B-robust title registered on Dec 7. |
| **Keyless `icon_bind` bin collisions or decoy-shape DoS** | Medium | High | Measured empirically across all 315 SVGs in Phase 1 (upgrade to $2\times 2$ quadrant histogram if max bin occupancy $\ge 3$ or weaken C3); colliding-icon residue test & `iso_decoy_shape` quantify exact boundaries. |
| **Single anchor lost/gained desynchronizes permutation** | Medium | High | Priority near-threshold + bounded $\delta$-indel hypothesis search (`δ=1` first; `δ=2` cap $2{,}048$) with `reedsolo` `erase_pos` decoding and recomputed union bounds ($2^{-18}$ T1, $2^{-50}$ T2). |
| **Filter circularity on near-boundary angles/lengths** | Medium | High | Identical strict filter on embedder & extractor + strictly decreasing flipper-pruning loop (simulation only) + flagged near-threshold priority indel positions. |
| **`tdewolff/minify@v2.25.0` install & SVG precision semantics `[VERIFY]`** | Low | Medium | Verified from CLI/source in Phase 0; main C2 claim rests on `svgo@4.1.0` and `scour==0.38.2` (`@oxvg/napi@0.0.10` labeled experimental/SVGO-correlated). |
| **Negative `viewBox` origins** (Material Symbols `0 -960 960 960`) | High | Medium | Explicit $(x - x_0)/S, (y - y_0)/S$ normalization tested in Phase 1 spike and Phase 2 unit tests. |
| **H/V edge slant & pixel-aligned distortion (`16×16` Bootstrap)** | Medium | Low | Reported per-library at $1\times/4\times/16\times$ via `resvg-py` SSIM + explicit H/V edge slant & sub-pixel anti-aliasing analysis. |
| **`reedsolo` global table collision (`c_exp=4` vs `c_exp=8`)** | Resolved | Low | Verified on Python 3.14 (`reedsolo==1.7.0`): interleaved `c_exp=4` and `c_exp=8` encode/decode, 2-symbol errors, 4-symbol erasures, and mixed 2-erasure + 1-error decoding all pass cleanly. |
