# Detailed Implementation Plan: Optimizer-Aware Authenticated Watermarking for SVG Icons (`svgwm`)

**Target Paper Framing (IF4020 Kriptografi ITB):**  
*Design and Implementation of an Optimizer-Aware Authenticated Watermarking Scheme for SVG Icons*  
*(Perancangan dan Implementasi Skema Watermarking Terautentikasi Tahan Optimasi untuk Ikon SVG)*

**Revised:** 2026-12-05 (v2; v1 archived at [`IMPLEMENTATION_PLAN.v1.md`](./IMPLEMENTATION_PLAN.v1.md))  
**Key Deadlines:** Topic Registration **2026-12-15** | First Complete Draft **2026-12-17** | Paper Submission **2026-12-20**  
**Design Inputs:** [`novelty_verdict.md`](../novelty_verdict.md), [`delta_derivation.md`](../delta_derivation.md), [`optimizer_transform_catalog.md`](../optimizer_transform_catalog.md), [`open_questions.md`](../open_questions.md)

---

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

1. **Optimizer-Aware Geometric Watermarking (C2):** Survives real production web SVG pipelines — **SVGO `v4.1.0`**, **Scour `v0.38.2`**, and **`@oxvg/napi v0.0.10`** (Rust SVGO-compatible optimizer via NAPI; `Silk v0.7.1` optional/secondary) — via precision-aligned Quantization Index Modulation (QIM) calibrated to SVGO's `strongRound` error bound, geometry-stable on-curve anchors, and indel-tolerant blind extraction.
2. **Per-Icon Bound Cryptographic Authentication (C3):** Uses **HKDF-SHA256** (RFC 5869) with a per-icon geometric binding digest `icon_bind` so every icon derives independent anchor permutations (`K_perm`), QIM lattice dithers (`K_dither`), and MAC tags (`HMAC-SHA256`, truncated to 32 or 64 bits; explicitly documenting why 512-bit Ed25519 signatures cannot fit in 10–40 anchor icons).
3. **Icon-Scale Two-Regime & Three-Tier Capacity Architecture (C4):**
   - **Two Coordinate Regimes:** Decimal precision-aligned cosets ($\Delta_{\text{vb}} = 2m \cdot 10^{-p}$) for small-grid decimal icons (`16×16`, `24×24`), and integer-aligned cosets ($\Delta_{\text{vb}} = 2m \in 2\mathbb{Z}$) for large-grid integer icons (`960×960` / `512×512`) to preserve zero-decimal stealth.
   - **Three Capacity Tiers:** Below-Floor rejection ($N < 10$), Tier 0 keyed zero-bit verification ($10 \le N < 30$), Tier 1 compact authenticated payload + `reedsolo` $\text{GF}(2^4)$ $\text{RS}(15,11)$ ($30 \le N < 64$), and Tier 2 full authenticated payload + `reedsolo` $\text{GF}(2^8)$ $\text{RS}(16,12)$ + soft repetition ($N \ge 64$).
4. **Honest Comparative & Statistical Validation:** Benchmarks against an **optimizer-unaware QIM baseline (`B0`)**, Coordinate LSB (`B1`), and `data-*` DOM attributes (`B4`), across 315 core SVGs (3 icon libraries + 15 logos), `resvg-py` raster fidelity at $1\times, 4\times, 16\times$, Monte Carlo FPR ($\ge 10^6$ trials), multi-icon residue-constancy security test, and trailing-digit LSD $\chi^2$ steganalysis.

---

## 2. Local Environment & Toolchain Strategy

Observed local runtime on Windows (`2026-12-05`):
- **Python `3.14`** (`C:\Python314\python.exe`):
  - **ECC (`reedsolo==1.7.0`, verified):** Use **`reedsolo`** for **both** Tier 1 ($\text{GF}(2^4)$ via `RSCodec(nsym=4, nsize=15, c_exp=4, prim=0x13)`) and Tier 2 ($\text{GF}(2^8)$ via `RSCodec(nsym=4, nsize=16, c_exp=8)`). Interleaved `c_exp=4` + `c_exp=8` encode/decode, 2-symbol errors, 4-symbol erasures (`erase_pos`), and 2-erasure + 1-error mixed decoding all verified on local Python 3.14 with zero table interference. `BCH(63,45,3)` moved to *if time permits*.
  - **Raster rendering (`resvg-py==0.5.0`, verified):** Prebuilt `resvg_py-0.5.0-cp310-abi3-win_amd64.whl` installs and renders PNGs via `svg_to_bytes()` on Python 3.14 with zero compiler. Confirmed `resvg-py` exposes `svg_to_bytes()` only (no `usvg.Tree.to_string` XML export).
  - **Scour:** Install **`scour==0.38.2`** in `implementation/.venv`.
  - **Core packages:** `lxml`, `svgelements`, `cryptography`, `reedsolo==1.7.0`, `resvg-py==0.5.0`, `numpy`, `scipy`, `Pillow`, `scikit-image`, `matplotlib`, `pytest`, `tqdm`.
- **Node.js `v24.18.0` (`svgo@4.1.0` & `@oxvg/napi@0.0.10`, verified):** Local `implementation/tools/svgo/` project pins **`svgo@4.1.0`** and **`@oxvg/napi@0.0.10`** (confirmed third production optimizer since Linebender `resvg v0.50.0` ships no Windows `usvg.exe` and `resvg-py` exposes raster rendering only), driven via a batched JSON-lines Node worker (`run_svgo.mjs`) to eliminate per-icon spawn overhead.
- **Go `go1.27.3`:** Available if adding optional/secondary **`silk@v0.7.1`** (demoted from core pipeline claim; verified from `cmd/silk/main.go` lines 21–23: CLI flag is `-precision`, defaulting to `3` decimal places with multipass enabled, while `0` keeps exact values).

---

## 3. Repository & Directory Structure

```text
implementation/
├── IMPLEMENTATION_PLAN.md          # Active v2 plan
├── IMPLEMENTATION_PLAN.v1.md       # Archived v1 plan
├── REVISION_NOTES.md               # Review decisions, unverified items, guardrail check
├── pyproject.toml                  # Dependencies & CLI entrypoints
├── .gitignore                      # Ignore .venv, raw clones, node_modules, bin/
├── tools/
│   ├── svgo/
│   │   ├── package.json            # Pinned svgo@4.1.0 (and optional @oxvg/napi)
│   │   └── run_svgo.mjs            # Persistent/batched Node worker for SVGO configs
│   └── bin/                        # Optional fallback binaries (resvg.exe, minify.exe, silk.exe)
├── src/
│   └── svgwm/
│       ├── __init__.py
│       ├── config.py               # Regimes, tiers, precision/delta formulas, hysteresis params
│       ├── binding.py              # Per-icon arc-length curve descriptor (G_curve) & icon_bind
│       ├── crypto.py               # HKDF-SHA256 hierarchy, HMAC-DRBG perm, dither, truncated HMAC
│       ├── ecc.py                  # reedsolo wrappers: GF(2^4) RS(15,11) & GF(2^8) RS(16,12)
│       ├── payload.py              # Tier 0/1/2 framing, soft-decision voting, union-bound thresholds
│       ├── svg_canonical.py        # XML parse, viewBox norm, transform bake, shape->path
│       ├── anchors.py              # Hysteresis stability filter + structural order (+ spatial ablation)
│       ├── qim.py                  # Precision-aligned & integer-aligned QIM + soft margins
│       ├── serializer.py           # Exact coordinate update, rigid Bézier shift, closepath sync
│       ├── codec.py                # embed() with simulated stabilization loop & indel-tolerant verify()
│       ├── cli.py                  # CLI: `svgwm embed`, `svgwm verify`, `svgwm inspect`
│       └── baselines/
│           ├── __init__.py
│           ├── b0_naive_qim.py     # B0: Optimizer-unaware QIM (isolates optimizer-aware gain)
│           ├── b1_lsb.py           # B1: Last-digit coordinate parity (`svgsteg`-style)
│           └── b4_data_attr.py     # B4: `data-wm` DOM attribute (`StegoToolkit`-style control)
├── experiments/
│   ├── fetch_datasets.py           # Clones core 3 icon sets + 15 logos, saves SHAs & LICENSEs
│   ├── spike_qim_svgo.py           # Phase 1 minimal QIM+SVGO validation spike (20 icons)
│   ├── optimizers.py               # Unified wrapper: SVGO, Scour, usvg/oxvg/minify + isolated attacks
│   ├── metrics.py                  # BER, exact/soft anchor match, resvg-py SSIM/PSNR, gzip delta
│   ├── steganalysis.py             # RQ8: Trailing-digit LSD chi-square test
│   ├── run_corpus_profile.py       # Phase 1 RQ7: Anchor-count, precision & tier-eligibility profile
│   ├── run_benchmark.py            # Main matrix (315 SVGs × 4 schemes × 12 transforms) + MC FPR
│   ├── run_ablation.py             # Precision p=0..4 sweep, spatial ordering chaining ablation
│   └── generate_paper_assets.py    # Per-library & library-cluster bootstrap CIs, Typst tables, plots
├── datasets/
│   ├── manifest.json               # Fixed-seed (42) stratified list + commit SHAs
│   └── licenses/                   # Copied LICENSE files from all used icon & logo repos
├── results/                        # Raw CSVs, JSON summaries, Typst tables (.typ), SVG/PDF plots
└── tests/
    ├── test_crypto_binding.py      # HKDF, MAC, and >=3-icon residue-constancy security test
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

#### Specification of Selected Default (`G_curve` → `icon_bind`)
1. Sample $M = 256$ arc-length-equidistant points $\{(\hat{u}_j, \hat{v}_j)\}$ along all visible canonical paths in normalized `viewBox` coordinates $[0, 1]^2$. Because sampling depends on continuous curve geometry rather than discrete vertex count, **it is invariant to single-anchor deletion/insertion, `mergePaths`, `makeArcs`, and arc-to-cubic lowering**.
2. Compute 6 continuous global invariants:
   - Normalized aspect ratio $f_0 = W / H$ (bin width $g_0 = 0.05$)
   - Curve centroid $\mu_u, \mu_v$ ($g_1 = g_2 = 0.05$)
   - Curve standard deviations $\sigma_u, \sigma_v$ ($g_3 = g_4 = 0.05$)
   - Normalized total path arc length $L_{\text{tot}} / S$ ($g_5 = 0.25$)
3. Quantize each $f_j$ to $q_j = \lfloor f_j / g_j + 0.5 \rfloor$. Define `icon_bind = SHA256(b"svgwm-v1|bind|" + pack(">6i", q0..q5))[:16]` (128-bit digest).
4. **Boundary-margin tolerance at verification:** Under QIM ($\Delta_{\text{vb}}/2$) + optimizer rounding ($\epsilon_{\max}$), $(\mu_u, \mu_v, \sigma_u, \sigma_v)$ shift by $\le 0.002$ ($\ll 0.05$) and $L_{\text{tot}}/S$ shifts by $\le 0.01$ ($\ll 0.25$). At extraction, if any scalar $f_j$ falls within $\tau_{\text{edge}} = 0.12\,g_j$ of a bin half-integer boundary, include the adjacent bin in the verifier's candidate set, capped at the 2 closest boundary scalars ($G_{\text{cand}} \le 2^2 = 4$; typically $G_{\text{cand}} = 1$). Accounted for explicitly in the union bound (§4.4).

---

### 4.3 Geometry-Stable Anchor Selection, Hysteresis & Canonical Ordering (`anchors.py`)

#### Step A: Candidate Extraction & Primary Structural Canonical Ordering
- **Primary Canonical Order — Structural Order (`document order → subpath order → vertex order`):** Traverse visible elements in SVG DOM order, subpaths in `d`-string order, and on-curve vertices in segment order. Verified in `optimizer_transform_catalog.md` to be preserved by SVGO (`mergePaths`, `convertShapeToPath`, `convertPathData`), Scour, `usvg`, and Silk, with **zero single-linkage chaining risk** and **zero coordinate-swap risk** on symmetric icons.
- **Ablation / Fallback Only — Gap-Clustered Spatial Ordering:** Implemented separately and evaluated solely under `iso_dom_shuffle` (DOM reordering ablation), where we measure and report the single-linkage chaining rate (% of icons/logos with a cluster spanning $> 6\Delta_{\text{vb}}$ in $x$).
- Deduplicate explicit closing endpoints within $2\epsilon_{\max}$ of subpath start `M`, and ignore zero-length segments ($< 10^{-6} S$).

#### Step B: Filter Rules with Analytic Guard Bands (Resolving Circularity)
Let worst-case 2D Euclidean vertex displacement from embedding + optimization be:
$$\rho_{\text{tot}} = \frac{\Delta_{\text{vb}}}{\sqrt{2}} + \sqrt{2}\,\epsilon_{\max}.$$
Both embedder and extractor apply the **same** nominal acceptance thresholds so rejected near-boundary vertices cannot spuriously appear as insertions at extraction:
1. **Minimum segment length:** $L_{\min} = \max(6\Delta_{\text{vb}}, 0.015 S)$ on both incoming and outgoing segments.
   - Analytic length margin: $\delta L = 2\rho_{\text{tot}}$.
2. **Turning angle (non-collinear, non-$G^1$-smooth):** $\theta_i = \arccos(\operatorname{clip}(\mathbf{t}_{\text{in}} \cdot \mathbf{t}_{\text{out}}, -1, 1)) \in [20^\circ, 160^\circ]$ (open subpath endpoints always pass if adjacent segment $\ge L_{\min}$).
   - Analytic per-vertex angle margin derived from $\Delta / L$:
     $$\delta\theta_i = \arcsin\!\left(\min\!\left(1, \frac{2\rho_{\text{tot}}}{L_{\text{in}}}\right)\right) + \arcsin\!\left(\min\!\left(1, \frac{2\rho_{\text{tot}}}{L_{\text{out}}}\right)\right)$$
     (converted to degrees; floor $3^\circ$).
3. **Arc safety & overlapping junctions:** Exclude arc endpoints whose chord $+ 2\Delta_{\text{vb}}$ would exceed $2r$, and exclude multi-subpath coincident vertices within $4\Delta_{\text{vb}}$ to prevent visual seam cracking.

#### Step C: Embed-Time Iterative Stabilization Loop (Simulation Only — No Optimizer Leakage)
To prevent a perturbed anchor from pushing itself or a neighbor across a filter boundary without leaking evaluation optimizers into embedding:
1. Initialize active anchor set $A^{(0)}$ using nominal thresholds ($L \ge L_{\min}$, $\theta_i \in [20^\circ, 160^\circ]$). Mark any vertex violating the inward guard band ($L < L_{\min} + \delta L$ or $\theta_i \notin [20^\circ + \delta\theta_i,\; 160^\circ - \delta\theta_i]$) as **margin-fragile** and exclude it from $A^{(0)}$ (leaving its coordinates unmodified).
2. For iteration $t = 0, 1, \dots, T_{\max} - 1$ ($T_{\max} = 5$):
   - Embed QIM coordinates on $A^{(t)}$ and serialize.
   - Apply **ONLY** the mathematical rounding simulation from `delta_derivation.md` (`strongRound(p)` + worst-case $\pm \epsilon_{\max}$ coordinate perturbation; **never** run `svgo`, `scour`, `usvg`, or `silk` inside embedding to avoid test-set oracle leakage).
   - Re-extract $\hat{A}^{(t)}$ using nominal extractor thresholds.
   - If $\hat{A}^{(t)} == A^{(t)}$ (exact set and structural order) and simulated `verify()` passes with 0 BER $\to$ **CONVERGED, ACCEPT**.
   - Otherwise, compute unstable set $U^{(t)} = A^{(t)} \triangle \hat{A}^{(t)}$ (vertices lost or spuriously gained). Remove $U^{(t)}$ (and freeze any neighbor in $A^{(t)}$ whose shift caused a spurious vertex in $\hat{A}^{(t)} \setminus A^{(t)}$), setting $A^{(t+1)} = A^{(t)} \setminus U_{\text{freeze}}^{(t)}$. If $|A^{(t+1)}| < 10$, **REJECT (`UNSTABLE_GEOMETRY`)**.
3. **Convergence guarantee:** $|A^{(t+1)}| < |A^{(t)}|$ strictly decreases on a finite set bounded by $T_{\max} = 5$, guaranteeing termination in $\le 5$ iterations. Log mean iterations and `UNSTABLE_GEOMETRY` rejection rate in experiments.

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
| **Tier 1** *(Icons)* | $30 \le N < 64$ | $60\text{–}126$ | `12-bit owner_id` $\|$ `32-bit HMAC-SHA256(K_mac, "t1" \|\| owner_id \|\| icon_bind)` (**44 bits**) | `RSCodec(4, nsize=15, c_exp=4, prim=0x13)` (**60 bits**; corrects 2 nibble errors or 4 erasures) + soft cyclic repetition | $2^{-32}$ | $\le H_{\text{tot}} \cdot 2^{-32} \le 2^{-22}$ ($\delta=1$) / $2^{-18}$ ($\delta=2$, $H_{\text{indel}}\le 2048$) |
| **Tier 2** *(Logos)* | $N \ge 64$ | $\ge 128$ | `16-bit owner_id` $\|$ `16-bit icon_id` $\|$ `64-bit HMAC-SHA256(K_mac, "t2" \|\| owner_id \|\| icon_id \|\| icon_bind)` (**96 bits**) | `RSCodec(4, nsize=16, c_exp=8)` (**128 bits**; corrects 2 byte errors or 4 erasures) + soft cyclic repetition | $2^{-64}$ | $\le H_{\text{tot}} \cdot 2^{-64} \le 2^{-48}$ ($\delta=2$) |

- **Note on Tier 0 Bit-Error Tolerance (Intentional Monotonicity):** Fixing a uniform per-icon false-accept budget $\alpha_{\text{T0}} = 10^{-4}$ under the union bound $H_{\text{tot}}(N) \cdot \sum_{k=\tau_H}^{2N}\binom{2N}{k}2^{-2N} \le \alpha_{\text{T0}}$ (for $|O| = 1$ candidate owner, scaling as $\alpha_{\text{T0}}/|O|$ when querying $|O|$ owners) intentionally yields increasing error tolerance with $N$: at $\delta=1$ ($H_{\text{tot}} \le 4(2N+2)$), $N=10$ ($L=20$) permits **0 bit errors** ($\tau_H=20$, bound $8.4\times 10^{-5}$), $N=15$ ($L=30$) permits **2 bit errors** ($\tau_H=28$, $5.6\times 10^{-5}$), $N=20$ ($L=40$) permits **4 bit errors** ($\tau_H=36$, $1.6\times 10^{-5}$), and $N=25$ ($L=50$) permits **7 bit errors** ($\tau_H=43$, $2.2\times 10^{-5}$). This reflects the exact information-theoretic capacity floor of 20-bit icons.

#### Indel-Tolerant Blind Verification (`codec.py`)
Because Fisher–Yates over `[0..N-1]` desynchronizes if an optimizer drops or adds an anchor, verification executes a structured hypothesis search over `(G_cand, T_cand, indel_hypotheses)`:
1. **Geometry-boundary candidates:** $G_{\text{cand}} \le 4$ (§4.2).
2. **Tier-boundary fallback:** $T_{\text{cand}} = 2$ only if $\hat{N}$ is within $\pm \delta$ of boundary $30$ or $64$; else $1$.
3. **Indel hypotheses over $\hat{N} \pm \delta$:**
   - **0-indel ($N = \hat{N}$):** 1 hypothesis (tested first; fast path succeeds immediately when anchors match!).
   - **1-deletion ($N = \hat{N} + 1$):** $\hat{N} + 1$ hypotheses. Insert a zero-margin erasure sentinel (`s = 0.0` for both $x, y$) at missing index $i \in \{0, \dots, \hat{N}\}$, apply `K_perm(N)`, and pass the mapped symbol indices as **`erase_pos`** to `reedsolo.decode()` (a single lost anchor becomes 2 known erasures, deterministically recoverable by `nsym=4`!).
   - **1-insertion ($N = \hat{N} - 1$):** $\hat{N}$ hypotheses. Drop spurious anchor $i \in \{0, \dots, \hat{N}-1\}$ and decode at $N = \hat{N} - 1$.
   - **2-indel ($\delta = 2$, Tier 1 & Tier 2 only; default $\delta = 1$ for Tier 0 to protect 20-bit FPR):** If $\delta = 1$ fails, test 2-deletion ($\binom{\hat{N}+2}{2}$, up to 4 erasures — still within `nsym=4` capacity!) and 2-insertion ($\binom{\hat{N}}{2}$) hypotheses, capped at $H_{\text{indel}} \le 2{,}048$ (full 2-indel coverage for all $\hat{N} \le 45$, prioritizing adjacent/low-angle candidates above $45$).
   - **Total hypothesis counts & union bounds:** $H_{\text{tot}} = G_{\text{cand}} \cdot T_{\text{cand}} \cdot H_{\text{indel}}(\hat{N}, \delta)$:
     - $\delta = 1$: $H_{\text{indel}} = 2\hat{N} + 2$ ($\le 128$ in Tier 1 $\implies H_{\text{tot}} \le 1{,}024 \implies P_{\text{fa}}^{\text{(T1)}} \le 2^{-22}$).
     - $\delta = 2$ (capped): $H_{\text{indel}} \le 2{,}048 \implies H_{\text{tot}} \le 16{,}384 \implies P_{\text{fa}}^{\text{(T1)}} \le 2^{-18}$, $P_{\text{fa}}^{\text{(T2)}} \le 2^{-48}$.

---

### 4.6 Threat Model & Limitations

- **Adversary / Pipeline Model:**
  1. **Benign Web Asset Pipelines (Primary Threat):** Lossy SVG optimizers (`SVGO`, `Scour`, `usvg`/canonicalizers) applying coordinate precision rounding, `strongRound`, abs$\leftrightarrow$rel conversion, shape-to-path lowering, path merging, curve-to-arc/line simplification, and metadata/attribute stripping.
  2. **Opportunistic Forgery / Multi-Icon Estimation Adversary (Cryptographic Threat):** An attacker who collects $\ge 3$ watermarked icons from the same owner (without `K_master`) and attempts to (a) infer per-slot QIM lattice offsets $r_k \bmod 2m$ to strip or overwrite watermarks, (b) forge a valid `(owner_id, MAC)` for a new icon, or (c) transplant an extracted watermark codeword from Icon A onto Icon B.
  - **How `svgwm` mitigates (2):** Per-icon `icon_bind` randomizes `K_perm`, `K_dither`, and `K_zero` independently per icon (defeating multi-icon residue estimation) and binds the truncated HMAC to each icon's curve geometry (defeating cross-icon transplant).
- **Explicit Out-of-Scope Attacks & Limitations:**
  - **Geometric/RST & Destructive Attacks:** Arbitrary rotation, non-uniform scaling, mirroring/flipping, manual redrawing/re-tracing, rasterization-and-revectorization, and heavy geometric simplification (e.g., aggressive Douglas–Peucker decimation or $p=0$ rounding on `24×24` icons) are **out of scope**.
  - **Symmetric Verification Only:** HMAC-SHA256 requires the verifier to hold `K_master` (no public/asymmetric verifiability; 512-bit Ed25519 is infeasible at 10–40 anchors).
  - **Identical-Geometry Collision (Tier 0/1):** Two icons from the same owner with identical path geometry (differing only in `fill`/`stroke` color) share `icon_bind` in Tier 0/1 (mitigated in Tier 2 via `icon_id`).
  - **Dedicated Adaptive Removal:** A knowledgeable adversary willing to add random coordinate noise $> \Delta_{\text{vb}}/4$ to every vertex can destroy the mark (at the cost of degrading visual quality, especially on pixel-aligned `16×16` icons).

---

### 4.7 SVG Serializer (`serializer.py`)

Unchanged core mechanics from v1: rigid off-curve Bézier handle translation ($C_2^{\text{prev}}, C_1^{\text{next}}$ shifted by $+\delta$ and rounded to $p$ decimals to preserve $G^1$/$C^1$ smoothness), closed-subpath `M`/closing-endpoint synchronization, minimal clean numeric formatting (Regime A up to $p$ decimals without trailing zeros; Regime B exact integers), integrated with the §4.3 Step C simulated stabilization loop.

---

## 5. Baselines & Related-Work Comparator Scope (`src/svgwm/baselines/`)

Core benchmark implements **3 baselines** (all sharing a common `embed`/`extract` interface):
1. **`B0` — Optimizer-Unaware QIM (`b0_naive_qim.py`):** Uses the exact same stable anchors and cryptographic payload/ECC as `svgwm`, **without** precision-aligned cosets (uses fixed continuous $\Delta_{\text{norm}} = 0.002$ and continuous float dither — producing unaligned floats on both decimal and integer grids!), without rigid handle shift, and without $\delta$-indel hypothesis search. Directly isolates our optimizer-aware contribution.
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

### 6.2 Deduplicated Core Transformation Matrix (`optimizers.py`) — **12 Distinct Transforms**

| # | Attack ID | Configuration & Exact Semantics | Regime A (`p=2`) Expectation | Regime B (`Δ=4`) Expectation |
|---|---|---|---|---|
| 1 | `none` | Unmodified watermarked SVG | Pass | Pass |
| 2 | `svgo_p3` | SVGO `v4.1.0` `preset-default` (`floatPrecision: 3`) *(no duplicate `svgo_default`)* | Pass | Pass |
| 3 | `svgo_aggressive` | SVGO `v4.1.0` `multipass: true`, `p=2`, `mergePaths: {force: true}`, `convertShapeToPath: {convertArcs: true}` | Pass | Pass |
| 4 | `svgo_strip_data` | SVGO `v4.1.0` `preset-default` + `removeAttrs: {attrs: 'data-.*'}` | Pass (`B4` fails) | Pass (`B4` fails) |
| 5 | `scour_p5` | Scour `v0.38.2` default (`-p 5` **sig digits**: 3 dec for $c\in[10,24]$, $\epsilon\le 5\times 10^{-4}$; 2 dec on `960×960`, $\epsilon\le 5\times 10^{-3}$) | Pass | Pass |
| 6 | `scour_p4` | Scour `v0.38.2` `-p 4` **sig digits** (2 dec for $c\in[10,24]$, $\epsilon\le 5\times 10^{-3} < 0.015$; matched to Regime A envelope) | Pass | Pass |
| 7 | `scour_p3_agg` | Scour `v0.38.2` `-p 3` **sig digits** + ID/comment/metadata stripping (1 dec for $c\in[10,24]$, $\epsilon\le 0.05 > 0.015$; integer on `960×960`, $\epsilon\le 0.5 < 1.0$) | **Expected Failure** *(out-of-envelope stress test)* | Pass |
| 8 | `oxvg_default` | `@oxvg/napi v0.0.10` (`optimise(svg)` Rust optimizer default) | Pass | Pass |
| 9 | `iso_abs_rel_uncomp` | Uncompensated abs$\to$rel conversion rounded to $p=2$ (Regime A) / $p=0$ (Regime B) | Pass (`B0` fails) | Pass (`B0` fails) |
| 10 | `iso_merge_paths` | SVGO `mergePaths: {force: true}` only | Pass | Pass |
| 11 | `iso_transform_wrap` | Wrap children in `<g transform="translate(1.5,-0.5)">` + bake via SVGO `p=3` | Pass | Pass |
| 12 | `iso_dom_shuffle` | Random sibling `<path>` reorder *(tests structural order failure vs. spatial-order ablation)* | Ablation check | Ablation check |

- **Exact Run-Count Accounting:**
  - **Core Benchmark (`run_benchmark.py`):** $315\text{ SVGs} \times 4\text{ schemes} \times 12\text{ transforms} = \mathbf{15{,}120}$ evaluate runs (+ $1{,}260$ embed runs).
  - **Precision-Sweep Ablation (`run_ablation.py`):** $315\text{ SVGs} \times 2\text{ QIM schemes (svgwm, B0)} \times 9\text{ additional rounding points}$ (`round_std_p{0..4}` + `svgo_p{0,1,2,4}`; `svgo_p3` reused) $= \mathbf{5{,}670}$ runs.
  - **Spatial-Ordering Chaining Ablation (`run_ablation.py`):** $315\text{ SVGs} \times 2\text{ transforms}$ (`none`, `iso_dom_shuffle`) $= \mathbf{630}$ runs.
  - **Total Core Experiment Evaluations:** **21,420 runs** (~3–5 min using batched Node SVGO worker + Python `ProcessPoolExecutor`).
- **Deferred Optimizers ("If Time Permits"):** `Silk v0.7.1` (`silk -precision 2` / default) and manual Inkscape/Figma export spot-checks.

### 6.3 Metrics, Statistical Protocol & Security Tests (`metrics.py`, `steganalysis.py`, `generate_paper_assets.py`)

1. **Robustness & Diagnostics:**
   - **Exact Anchor-Set & Order Match Rate** vs. **Soft Anchor Retention Rate** (reported separately!).
   - Raw BER (pre-ECC), Post-ECC BER, Exact Payload Recovery Rate (%), Authentication TPR (%).
   - Stabilization loop iterations & `UNSTABLE_GEOMETRY` rejection rate (%).
2. **FPR & Security Validation (Replacing Naive Clean-Icon FPR Claim):**
   - **Monte Carlo FPR ($\ge 10^6$ trials):** Draw $\ge 10^6$ random bitstreams / wrong keys against empirical soft-margin distributions per tier to validate empirical FPR against theoretical union bounds (§4.5).
   - **Clean-Icon Sanity Check ($N = 315$ unwatermarked SVGs):** Explicitly report the **Rule-of-Three** upper 95% confidence bound ($\text{FPR} \le 3/315 \approx 0.95\%$, or $0.48\%$ if expanded to 620) as a real-data sanity check against systematic bias, *not* proof of $2^{-32}$.
   - **Multi-Icon Residue-Constancy Test (`test_crypto_binding.py`):** On $\ge 3$ (e.g., 10) distinct watermarked icons of the same owner, verify that v1-style unbound keystreams yield constant per-slot residues mod $2m$ (100% leak), whereas v2 `icon_bind` yields uniform residues ($\chi^2$ $p > 0.05$, pairwise collision $\approx 1/(2m)$).
3. **Perceptual Fidelity & Pixel-Aligned Icon Analysis:**
   - Max 2D geometric shift (viewBox units & rendered px with explicit display sizes: `16 px` for `16×16`, `24 px` for `24×24` and `960×960` at $1\times$; $4\times$ and $16\times$ multiples).
   - Raster fidelity via `resvg-py` at $1\times, 4\times, 16\times$: **SSIM**, **PSNR**, max pixel diff, % changed pixels.
   - **Pixel-Aligned Fidelity Discussion (Bootstrap `16×16`):** Explicitly analyze sub-pixel anti-aliasing sensitivity on `16×16` pixel-aligned stems at $1\times$ (`16×16 px`) vs. $4\times$ (`64×64 px`), reporting per-library SSIM separately rather than masking `16×16` inside a pooled average.
   - File-size delta: raw bytes and gzip bytes (before and after `svgo_p3`).
4. **RQ8 Steganalysis (Core):** Trailing-digit **LSD Pearson $\chi^2$ test** ($p$-value, clean vs. watermarked, separated by Regime A decimal vs. Regime B integer). *(SVGO byte-shrinkage residual deferred to "if time permits".)*
5. **Cluster Bootstrap & Per-Library CIs:**
   - Report **per-library** means/medians with icon-level bootstrap 95% CIs ($B = 2000$, seed `42`).
   - Report **aggregate** statistics via **library-cluster bootstrap** (accounting for within-library correlation) alongside macro-averages across libraries.

---

## 7. Risk-Ordered Schedule (Dec 5 → Dec 20, 7 Days Reserved for Paper Writing)

| Phase | Dates | Scope & Deliverables | Hard Acceptance / Go-No-Go Gate |
|---|---|---|---|
| **Phase 0: Env & Tool Verification** | **Dec 5** (Day 1) | Finish `.venv` setup (already verified: `reedsolo==1.7.0` GF(16)+GF(256) coexistence, `resvg-py==0.5.0` `cp310-abi3` wheel, `svgo@4.1.0`, `@oxvg/napi@0.0.10`); install remaining Python deps (`scour==0.38.2`, `cryptography`, `lxml`, `svgelements`, `numpy`, `scipy`, `scikit-image`, `matplotlib`, `pytest`); write batched `tools/svgo/run_svgo.mjs`. | All 3 production optimizers (`svgo@4.1.0`, `scour==0.38.2`, `@oxvg/napi@0.0.10`) + `resvg-py==0.5.0` + `reedsolo==1.7.0` pass smoke test with exact pinned versions logged. |
| **Phase 1: Corpus Profile (RQ7) + QIM–SVGO Spike *(Highest Risk First)*** | **Dec 6–7** (Days 2–3) | Run `fetch_datasets.py` (Bootstrap, Heroicons, Material Symbols × 100 + 15 logos; save SHAs & LICENSEs); run `run_corpus_profile.py` to get empirical $N$, native precision & tier breakdown; run minimal `spike_qim_svgo.py` on 20 icons (Regime A + B) against `svgo_p3` & `svgo_aggressive`. | **GO / NO-GO CHECKPOINT (End of Dec 7):** Confirm precision-aligned cosets yield ~0% BER on surviving anchors in spike. If $< 50\%$ of decimal icons reach $N \ge 30$, **immediately shrink scope** to Tier 0 (icons) + Tier 2 (logos) per `novelty_verdict.md` Pivot B. |
| **Phase 2: Core Codec, Binding, Indel Search & Tests** | **Dec 8–9** (Days 4–5) | Implement `config.py`, `binding.py` (`G_curve`), `crypto.py`, `ecc.py`, `payload.py`, `svg_canonical.py`, `anchors.py` (structural order + hysteresis loop), `qim.py`, `serializer.py`, `codec.py` ($\delta$-indel search), `cli.py`. Run all unit & roundtrip tests. | All pytest suites pass (including $\ge 3$-icon residue-constancy test & `strongRound` 0.0-error test); on 30 real icons across `svgo_p3`/`scour_p5`/3rd optimizer: **exact anchor-set & order match rate $\ge 90\%$**, **soft retention $\ge 97\%$**, and **post-search verified recovery $\ge 95\%$**. |
| **Phase 3: Baselines & Full Benchmark** | **Dec 10–11** (Days 6–7) | Implement `B0` (`b0_naive_qim.py`), `B1` (`b1_lsb.py`), `B4` (`b4_data_attr.py`), `optimizers.py`, `metrics.py`, `steganalysis.py`. Execute `run_benchmark.py` (15,120 runs + $10^6$-trial MC FPR + clean sanity check) and `run_ablation.py` (6,300 runs). | Zero unhandled parser crashes; CSV/JSON outputs complete; `B0` vs. `svgwm` isolates optimizer-aware gain; `scour_p3_agg` fails Regime A & passes Regime B as predicted; MC FPR confirms union bounds. |
| **Phase 4: Statistics & Paper Assets** | **Dec 12–13** (Days 8–9) | Run `generate_paper_assets.py` (per-library CIs, library-cluster bootstrap, Typst `.typ` tables, vector `.svg`/`.pdf` plots); write `implementation/README.md` with CLI docs; freeze code/results. *(Only if ahead of schedule: add optional items from §8.)* | All Typst tables and figures compile cleanly inside `makalah/main.typ`. |
| **Phase 5: Paper Writing & Submission *(7 Full Days Reserved)*** | **Dec 14–20** (Days 10–16) | **Dec 14–15:** Register topic (**deadline Dec 15**); write Sections 1–3 (`01-pendahuluan`–`03-implementasi`). **Dec 16–17:** Write Sections 4–5 + abstract + references → **First Complete Draft (Dec 17)**. **Dec 18–20:** Verify citations/DOIs, tighten IEEE 2-column layout, proofread, submit (**deadline Dec 20**). | Camera-ready 6–10 page IEEE Typst PDF submitted on or before Dec 20. |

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
| **Most icons in Bootstrap/Heroicons have $N < 30$** | High | High | Tested **first** in Phase 1 (Dec 6–7) with a hard Dec 7 Go/No-Go checkpoint to pivot cleanly to Tier 0 (icons) + Tier 2 (logos). |
| **Multi-icon lattice-offset leakage or identical-geometry collision** | Medium | High | `G_curve` arc-length binding randomizes `K_perm`/`K_dither` per icon; verified by $\ge 3$-icon residue-constancy test; identical-geometry limitation documented in §4.6. |
| **Single anchor lost/gained desynchronizes permutation** | Medium | High | Bounded $\delta$-indel hypothesis search with `reedsolo` `erase_pos` decoding + explicit per-tier union bounds. |
| **Filter circularity on near-boundary angles/lengths** | Medium | High | Analytic per-vertex margins ($\delta\theta_i \approx 2\rho_{\text{tot}}/L$) + bounded iterative exclusion loop ($T_{\max}=5$) using simulated rounding only. |
| **No standalone `usvg.exe` on Windows & `resvg-py` has no XML export** | Resolved | Low | Confirmed in local verification: `resvg-py==0.5.0` (`cp310-abi3` wheel) handles PNG rendering, and **`@oxvg/napi@0.0.10`** serves as the third production Rust optimizer via Node.js (zero Rust compiler needed). |
| **Negative `viewBox` origins** (Material Symbols `0 -960 960 960`) | High | Medium | Explicit $(x - x_0)/S, (y - y_0)/S$ normalization tested in Phase 1 spike and Phase 2 unit tests. |
| **Pixel-aligned distortion on `16×16` Bootstrap icons** | Medium | Low | Reported per-library at $1\times/4\times/16\times$ via `resvg-py` SSIM + explicit sub-pixel anti-aliasing discussion. |
| **`reedsolo` global table collision (`c_exp=4` vs `c_exp=8`)** | Resolved | Low | Verified on Python 3.14 (`reedsolo==1.7.0`): interleaved `c_exp=4` and `c_exp=8` encode/decode, 2-symbol errors, 4-symbol erasures, and mixed 2-erasure + 1-error decoding all pass cleanly. |
