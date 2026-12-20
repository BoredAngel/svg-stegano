# Detailed Implementation Plan: Optimizer-Aware Authenticated Watermarking for SVG Icons (`svgwm`)

**Target Paper Framing (IF4020 Kriptografi ITB):**  
*Design and Implementation of an Optimizer-Aware Authenticated Watermarking Scheme for SVG Icons*  
*(Perancangan dan Implementasi Skema Watermarking Terautentikasi Tahan Optimasi untuk Ikon SVG)*

**Prepared:** 2026-12-04  
**Key Deadlines:** Topic Registration **15 Dec 2026** | Paper Submission **20 Dec 2026**  
**Design Inputs:** [`novelty_verdict.md`](../novelty_verdict.md), [`delta_derivation.md`](../delta_derivation.md), [`optimizer_transform_catalog.md`](../optimizer_transform_catalog.md), [`open_questions.md`](../open_questions.md)

---

## 1. Objectives & Design Guardrails

This implementation builds **`svgwm`**, a reproducible Python library, CLI, and experimental benchmark suite that validates Claims **C2**, **C3**, and **C4** (while respecting every guardrail in `novelty_verdict.md`):

1. **Optimizer-Aware Geometric Watermarking (C2):** Survives real web SVG optimizer pipelines — **SVGO `v4.1.0`**, **Scour `v0.38.2`**, **Silk `v0.7.1`**, and **`usvg v0.50.0`** — using precision-aligned Quantization Index Modulation (QIM) calibrated to SVGO's `strongRound` error bound and geometry-stable on-curve anchors.
2. **Cryptographically Authenticated Payload & Keyed Embedding (C3):** Uses **HKDF-SHA256** (RFC 5869) for domain-separated key derivation (anchor permutation, per-coordinate QIM dither, MAC key, Tier-0 key) and **truncated HMAC-SHA256** for payload authentication (explicitly justifying why 512-bit Ed25519 signatures cannot fit in 10–40 anchor icons).
3. **Icon-Scale Two-Regime & Three-Tier Capacity Architecture (C4):**
   - **Two Coordinate Regimes:** Decimal precision-aligned cosets ($\Delta_{\text{vb}} = 2m \cdot 10^{-p}$) for small-grid decimal icons (`16×16`, `20×20`, `24×24`), and integer-aligned cosets ($\Delta_{\text{vb}} = 2m \in 2\mathbb{Z}$) for large-grid integer icons (`512×512`, `960×960`) to preserve zero-decimal stealth.
   - **Three Capacity Tiers:** Below-Floor rejection ($N < 10$), Tier 0 keyed zero-bit verification ($10 \le N < 30$), Tier 1 compact authenticated payload + short-block ECC ($30 \le N < 64$), and Tier 2 full authenticated payload + byte-level Reed–Solomon + soft repetition ($N \ge 64$).
4. **Honest Comparative & Security Validation:** Benchmarks against 4 baselines (Coordinate LSB, Cubic Bézier Subdivision, Reversible Difference Expansion, and `data-*` DOM attributes), 600 real icons across 6 open-source icon sets + 20 openly licensed logos, raster render fidelity (`resvg` SSIM/pixel diff at $1\times, 4\times, 16\times$), and native SVG steganalysis (trailing-digit $\chi^2$ test & SVGO byte-shrinkage residual).

---

## 2. Local Environment & Toolchain Strategy

Observed local runtime environment on Windows (`2026-12-04`):
- **Python:** `3.14` (`C:\Python314\python.exe`) — **important compatibility note:** because Python 3.14 is very new, C-extension ECC packages like `bchlib` may lack prebuilt Windows wheels. Therefore, short-block **$\text{GF}(2^4)$ Reed–Solomon $\text{RS}(15,11)$** and **binary $\text{BCH}(63,45,3)$** will be implemented cleanly in pure Python (compact, deterministic, auditable, zero C-compiler dependency, verified by exhaustive unit tests), while `reedsolo` (pure-Python $\text{GF}(2^8)$ RS) handles Tier 2.
- **Node.js:** `v24.18.0` (`npm` available) — used to install pinned **`svgo@4.1.0`** locally inside `implementation/tools/svgo/`.
- **Go:** `go1.27.3` — used to build pinned **`silk@v0.7.1`** (`go install github.com/Gheop/silk/cmd/silk@v0.7.1`) into `implementation/tools/bin/`.
- **Rust / `cargo`:** Not installed locally — download official prebuilt Windows x64 release binaries for **`resvg` / `usvg v0.50.0`** from Linebender's GitHub releases into `implementation/tools/bin/` (and verify `resvg-py` wheel availability as an optional in-process fast path for rendering).
- **Scour:** Install **`scour==0.38.2`** in the project's Python virtual environment (`implementation/.venv`).
- **Core Python Dependencies:** `lxml`, `svgelements` (or `svgpathtools` + custom affine matrix flattener), `cryptography`, `reedsolo`, `numpy`, `scipy`, `Pillow`, `scikit-image`, `matplotlib`, `pytest`, `tqdm`.

---

## 3. Repository & Directory Structure

All code, tests, tools, datasets (gitignored raw clones, tracked manifests & licenses), and experiment outputs live under `implementation/`:

```text
implementation/
├── IMPLEMENTATION_PLAN.md          # This plan
├── pyproject.toml                  # Project metadata, dependencies, CLI entrypoints
├── .gitignore                      # Ignore .venv, raw dataset clones, node_modules, bin/
├── tools/
│   ├── svgo/
│   │   ├── package.json            # Pinned svgo@4.1.0
│   │   └── run_svgo.mjs            # Deterministic Node wrapper for default/aggressive/precision sweeps
│   └── bin/                        # silk.exe (v0.7.1), usvg.exe & resvg.exe (v0.50.0)
├── src/
│   └── svgwm/
│       ├── __init__.py
│       ├── config.py               # Parameters, regimes, tiers, precision/delta formulas
│       ├── crypto.py               # HKDF-SHA256 hierarchy, HMAC-DRBG permutation, dither, truncated HMAC
│       ├── ecc.py                  # Pure-Python GF(2^4) RS(15,11), BCH(63,45,3), reedsolo GF(2^8) RS(16,12)
│       ├── payload.py              # Tier 0/1/2 framing, encoding, soft-decision voting, verification
│       ├── svg_canonical.py        # XML parsing, viewBox normalization, transform baking, shape->path
│       ├── anchors.py              # Geometry-stable anchor filter + gap-clustered canonical ordering
│       ├── qim.py                  # Precision-aligned & integer-aligned binary dithered QIM + soft margins
│       ├── serializer.py           # Exact coordinate update, rigid Bézier handle shift, closepath sync
│       ├── codec.py                # High-level embed() & extract()/verify() + embed-time self-check
│       ├── cli.py                  # CLI: `svgwm embed`, `svgwm verify`, `svgwm inspect`
│       └── baselines/
│           ├── __init__.py
│           ├── b1_lsb.py           # B1: Last-digit coordinate parity (`svgsteg`-style)
│           ├── b2_bezier_split.py  # B2: Cubic Bézier de Casteljau splitting (Blinova & Urbanovich)
│           ├── b3_diff_exp.py      # B3: Reversible difference expansion (Wu & Wang)
│           └── b4_data_attr.py     # B4: `data-wm` DOM attribute (`StegoToolkit`-style control)
├── experiments/
│   ├── fetch_datasets.py           # Clones 6 icon repos + logos, saves commit SHAs & LICENSEs, stratified sample
│   ├── optimizers.py               # Unified wrapper for SVGO, Scour, Silk, usvg + isolated transform attacks
│   ├── metrics.py                  # BER, recovery, TPR/FPR, Hausdorff/2D shift, resvg SSIM/PSNR, gzip delta
│   ├── steganalysis.py             # RQ8: Trailing-digit chi-square test & SVGO byte-shrinkage residual
│   ├── run_corpus_profile.py       # RQ7: Anchor-count, precision, and tier-eligibility profiling (N=620)
│   ├── run_benchmark.py            # Main experiment matrix: proposed vs baselines across all pipelines
│   ├── run_ablation.py             # Ablations: p=0..4 sweep, delta sweep, RS vs BCH, filter on/off, uncomp rel
│   └── generate_paper_assets.py    # Bootstrap 95% CIs, Typst tables (.typ), publication SVG/PDF figures
├── datasets/
│   ├── manifest.json               # Fixed-seed (42) stratified list of 600 icons + 20 logos + commit SHAs
│   ├── licenses/                   # Copied LICENSE files from all 6 icon libraries + logo sources
│   └── manual_exports/             # Optional Inkscape/Figma spot-check exports
├── results/                        # Raw CSVs, JSON summaries, Typst table snippets, plots
└── tests/
    ├── test_crypto.py
    ├── test_ecc.py
    ├── test_qim_stronground.py     # Direct Python port of SVGO strongRound verifying 0.0 error
    ├── test_anchors_invariance.py  # Ordering stability under QIM shifts, mergePaths, DOM shuffle
    ├── test_codec_roundtrip.py     # End-to-end embed -> real optimizers -> verify on synthetic & real SVGs
    └── test_baselines.py
```

---

## 4. Detailed Algorithm & Module Specifications

### 4.1 Coordinate Normalization & Canonical Geometry (`svg_canonical.py`)

To ensure **embed** and **extract** observe identical geometry regardless of optimizer rewriting:

1. **ViewBox Extraction:**
   - Read `viewBox="x0 y0 W H"`. If missing, fall back to numeric `width`/`height` attributes (`0 0 W H`). Reject SVGs lacking deterministic coordinate bounds.
   - Characteristic scale $S = \max(W, H)$.
2. **Element Traversal & Filtering:**
   - Traverse visible geometric elements in `<svg>`, skipping `<defs>`, `<clipPath>`, `<mask>`, `<pattern>`, `<symbol>`, `<marker>`, and hidden elements (`display="none"`, `visibility="hidden"`, `opacity="0"`, or `fill="none"` with `stroke="none"`).
   - Accumulate the exact 2D affine transformation matrix $M \in \mathbb{R}^{3\times 3}$ from root `<svg>` through all ancestor `<g>` elements down to each leaf element.
   - **Transform Handling Rule:**
     - During **extraction**, always transform all path endpoints into world `viewBox` coordinates via $M$.
     - During **embedding**, if a modified `<path>` has a non-identity ancestor/local `transform` (and is not referenced by `<use>` or clipped by a local `clip-path`), bake $M$ directly into the `<path d="...">` coordinates and remove the local `transform` (matching SVGO's `applyTransforms`), so precision-aligned coordinates lie **directly** on the $10^{-p}\mathbb{Z}$ serialized grid. If baking is unsafe (e.g., non-uniform stroke scaling or `clip-path` dependency), skip that element as an embedding carrier.
3. **Shape-to-Path Canonicalization:**
   - Unrounded `<rect>` (`rx == 0, ry == 0`), `<line>`, `<polygon>`, and `<polyline>` are converted to canonical absolute path commands (`M`, `L`, `Z`) using the exact same geometric rules as SVGO `convertShapeToPath` and `usvg`.
   - When embedding into a basic shape element, emit the equivalent `<path d="...">` preserving all styling attributes (`fill`, `stroke`, `stroke-width`, `stroke-linecap`, `stroke-linejoin`, `class`, etc.) so SVGO/Silk/`usvg` produce zero structural delta on that element.
   - Leave `<circle>`, `<ellipse>`, and rounded `<rect rx/ry>` **untouched as non-carriers** by default (because SVGO keeps them as shapes while `usvg` lowers them to 4-cubic paths with different anchor sets). Record this explicitly so `usvg` and SVGO share the exact same carrier anchor set!
4. **Path Command Expansion:**
   - Expand all relative commands (`m`, `l`, `h`, `v`, `c`, `s`, `q`, `t`, `a`, `z`) and shorthands (`H`, `V`, `S`, `T`) into explicit absolute primitives: `Move(P0)`, `Line(P0, P1)`, `Cubic(P0, C1, C2, P1)`, `Quad(P0, C1, P1)`, `Arc(P0, rx, ry, rot, large, sweep, P1)`, `Close(P0 -> subpath_start)`.

---

### 4.2 Geometry-Stable Anchor Selection & Canonical Ordering (`anchors.py`)

This is the single most important module for surviving all 4 optimizers without desynchronization.

#### Step A: Candidate Anchor Extraction
For every subpath $s$:
- Collect on-curve vertices $V_0, V_1, \dots, V_{m-1}$ where $V_0$ is the subpath `M` start point and each subsequent $V_i$ is the endpoint of segment $i$.
- **Deduplicate closing endpoint:** If the subpath is closed (`Z` or $\|V_{m-1} - V_0\|_2 \le 2\epsilon_{\max}$), merge $V_{m-1}$ with $V_0$ (do not emit a duplicate anchor; mark `has_explicit_closing_vertex = True` so serializer updates both if $V_0$ moves).
- **Deduplicate zero-length segments:** Ignore any segment with chord length $< 10^{-6} S$.

#### Step B: Stability Filter Rules (Preventing Optimizer Deletion)
Retain vertex $V_i$ as a **stable anchor** if and only if **ALL** conditions hold:
1. **Minimum Adjacent Segment Length:** Both incoming and outgoing segment chord lengths satisfy $L_{\text{in}}, L_{\text{out}} \ge \max(4\Delta_{\text{vb}}, 0.01 \cdot S)$ (prevents `removeUseless`, `convertToZ`, and segment collapse).
2. **Non-Collinearity & Non-Smooth-Join Turning Angle:**
   - Compute unit incoming tangent $\mathbf{t}_{\text{in}}$ and outgoing tangent $\mathbf{t}_{\text{out}}$ at $V_i$ (for open subpath endpoints $V_0$ and $V_{m-1}$, treat as open endpoints — always retained if adjacent segment length $\ge 4\Delta_{\text{vb}}$!).
   - Turning angle $\theta_i = \arccos(\operatorname{clip}(\mathbf{t}_{\text{in}} \cdot \mathbf{t}_{\text{out}}, -1, 1)) \in [0^\circ, 180^\circ]$.
   - Require $\theta_i \in [20^\circ, 160^\circ]$ (corners & sharp cusps!).
   - **Why $[20^\circ, 160^\circ]$ solves multiple optimizer threats at once:**
     - Excludes collinear line vertices ($\theta \approx 0^\circ$) that `silk` and SVGO `collapseRepeated` fold away.
     - Excludes smooth $G^1$ curve-to-curve joins ($\theta \approx 0^\circ$) that SVGO `makeArcs` fuses into circular arcs or `usvg` splits when converting arcs to cubics!
     - Excludes hairpin reversals ($\theta \approx 180^\circ$) that may collapse under rounding.
3. **Arc-Endpoint Safety Guard:**
   - If $V_i$ is an endpoint of an elliptical arc (`A`/`a`), verify that increasing chord distance by $2\Delta_{\text{vb}}$ does not force radius rescaling (or exclude interior arc-to-arc joins where `usvg` splits arcs into multiple cubics). Note: if an icon has `A` segments and we test `usvg`, `usvg` converts each `A` into 1–4 cubics whose *interior* split points are $G^1$-smooth ($\theta = 0^\circ$, automatically filtered out by Rule 2!), while the original arc endpoints remain sharp corners ($\theta \in [20^\circ, 160^\circ]$)! **Rule 2 therefore makes anchor selection naturally invariant to `usvg` arc-to-cubic lowering and SVGO `makeArcs`!**
4. **Spatial Separation Guard (Preventing Canonical Order Swaps):**
   - If two distinct candidate anchors $V_a, V_b$ lie within Euclidean distance $\|V_a - V_b\|_2 < 4\Delta_{\text{vb}}$, exclude both (or keep only the single shared vertex if they are exact duplicates at distance $\le \epsilon_{\max}$).
   - **Shared-vertex policy:** If two subpaths meet at the exact same corner coordinate (common in stroked icons), either link them into one shared anchor (moving both together) or exclude overlapping multi-subpath vertices so modifying one doesn't split a visual junction. *Default: exclude multi-subpath overlapping vertices within $4\Delta_{\text{vb}}$ to guarantee zero visual seam cracking and zero ambiguity.*

#### Step C: Perturbation-Invariant Canonical Spatial Ordering
Naive sorting by `(x, y)` or fixed grid buckets `floor(x / B)` **fails** when two corners share the same $x$-coordinate (e.g., left edge of a square) or sit on a bucket boundary, because a $\pm \Delta_{\text{vb}}/2$ QIM shift can swap their order.

**Gap-Clustered Canonical Ordering Algorithm:**
1. Let clustering tolerance be $\tau_c = 3\Delta_{\text{vb}}$.
2. Sort anchors by $x$. Group consecutive anchors into **column clusters** wherever $x_{j+1} - x_j \le \tau_c$ (single-linkage 1D clustering).
   - All corners on a vertical edge (e.g., $x = 4.00 \pm 0.03$) fall into the exact same cluster even after QIM perturbation + optimizer rounding.
3. Within each column cluster, sort anchors by $y$ (since Rule 4 guarantees Euclidean separation $\ge 4\Delta_{\text{vb}} > \tau_c$, anchors in the same $x$-cluster are separated in $y$ by at least $\sqrt{(4\Delta_{\text{vb}})^2 - \tau_c^2} > 2.6\Delta_{\text{vb}}$, so their $y$-order is strictly invariant to $\pm \Delta_{\text{vb}}/2 + \epsilon_{\max}$ shifts!).
4. Order column clusters by cluster mean $\bar{x}$.
5. **Embed-Time Margin Verification (Closed-Loop Self-Check):**
   - At embed time, if any two adjacent column clusters have gap $g \in (\tau_c, \tau_c + 2\Delta_{\text{vb}} + 4\epsilon_{\max})$ (i.e., dangerously close to merging/splitting after QIM + optimization), apply a deterministic tie-safe exclusion or verify post-embed ordering under simulated $\pm \epsilon_{\max}$ jitter before accepting the watermarked SVG.

---

### 4.3 Two-Regime Precision-Aligned QIM (`qim.py`)

#### Regime Detection (`config.py`)
Given an SVG with `viewBox` scale $S = \max(W, H)$ and extracted anchor coordinates:
- **Regime A — Decimal Small-Grid** (default when $S < 128$ or $> 5\%$ of coordinates are non-integer):
  - Target precision $p \in \{2, 3\}$ (default **$p = 2$** for maximum optimizer robustness including SVGO aggressive `p=2`; also evaluated at **$p = 3$** for ultra-low distortion under SVGO default `p=3`).
  - Grid unit $u = 10^{-p}$.
  - Step multiplier $m = 3$ (satisfies $\Delta_{\text{vb}} = 2m \cdot 10^{-p} = 6 \cdot 10^{-p} = 1.5 \cdot \Delta_{\min,\text{SVGO}}(p)$).
  - For `24×24`: $p=2 \implies \Delta_{\text{vb}} = 0.06$ (max 2D shift $0.042\text{ px}$ at $1\times$, $0.170\text{ px}$ at $4\times$); $p=3 \implies \Delta_{\text{vb}} = 0.006$ (max 2D shift $0.068\text{ px}$ even at $16\times$).
- **Regime B — Integer Large-Grid** (auto-selected when $S \ge 128$ and $\ge 95\%$ of coordinates are integers, e.g., Font Awesome `512×512`, Material Symbols `960×960`):
  - Target precision $p = 0$, grid unit $u = 1$.
  - Step multiplier $m = 2 \implies \Delta_{\text{vb}} = 4$ (strictly exceeds $\Delta_{\min,\text{SVGO}}(0) = 2.0$, survives even aggressive integer rounding & Scour `-p 3`, max 2D shift $0.071\text{ px}$ at $1\times$ on `960×960`, and **emits strictly integer coordinates** for zero trailing-digit steganalysis leakage!).
  - *(Also benchmark $m = 1 \implies \Delta_{\text{vb}} = 2$ in ablation for ultra-low distortion on lossless/SVGO-default integer grids.)*

#### Exact Precision-Aligned Binary Dithered QIM Equations
For coordinate slot $k \in \{0, \dots, 2N - 1\}$ with grid unit $u = 10^{-p}$, integer half-step $m \ge 1$, step $\Delta_{\text{vb}} = 2m \cdot u$, and HKDF-derived secret integer dither $r_k \in \{0, 1, \dots, 2m - 1\}$ (so $d_k = r_k \cdot u$):

- **Integer grid projection:** Work in exact integer/Decimal arithmetic on scaled coordinates $\tilde{c} = c / u$ to eliminate IEEE-754 rounding boundary glitches!
- **Embed bit $b_k \in \{0, 1\}$:**
  $$\text{offset}_k(b_k) = (r_k + b_k \cdot m) \bmod (2m)$$
  $$q_k = \operatorname{round}\!\left(\frac{\tilde{c} - \text{offset}_k(b_k)}{2m}\right), \qquad \tilde{c}_w = 2m \cdot q_k + \text{offset}_k(b_k), \qquad c_w = \tilde{c}_w \cdot u.$$
  Every $c_w$ lies **exactly** on $10^{-p}\mathbb{Z}$ (or $\mathbb{Z}$ for Regime B).
- **Extract bit + soft reliability margin** from observed $\hat{c}$ ($\hat{\tilde{c}} = \hat{c} / u$):
  Compute nearest reconstruction points $\hat{c}_0 = Q_0(\hat{c})$ and $\hat{c}_1 = Q_1(\hat{c})$:
  $$e_0 = |\hat{c} - \hat{c}_0|, \qquad e_1 = |\hat{c} - \hat{c}_1|, \qquad \hat{b}_k = \begin{cases} 0 & \text{if } e_0 \le e_1, \\ 1 & \text{otherwise.} \end{cases}$$
  Soft signed log-likelihood proxy (positive $\to 0$, negative $\to 1$, bounded in $[-\Delta_{\text{vb}}/2, +\Delta_{\text{vb}}/2]$):
  $$s_k = e_1 - e_0.$$
  When a codeword bit is repeated across multiple coordinate slots $j \in \mathcal{J}$, combine via **soft-decision sum** $S = \sum_{j \in \mathcal{J}} s_j$ ($\hat{b} = 0$ if $S \ge 0$ else $1$).

---

### 4.4 Cryptographic Key Hierarchy, ECC & Three-Tier Payload (`crypto.py`, `ecc.py`, `payload.py`)

#### Key Derivation (`HKDF-SHA256`, RFC 5869 via `cryptography`)
From 256-bit master key $K_{\text{master}}$ and protocol salt `b"svgwm-v1-salt"`:
- `K_perm   = HKDF(K_master, info=b"svgwm-v1|perm",   length=32)`
- `K_dither = HKDF(K_master, info=b"svgwm-v1|dither", length=32)`
- `K_mac    = HKDF(K_master, info=b"svgwm-v1|mac",    length=32)`
- `K_zero   = HKDF(K_master, info=b"svgwm-v1|tier0",  length=32)`

Deterministic PRF streams:
- **Anchor Permutation:** Fisher–Yates shuffle of `[0..N-1]` driven by `HMAC-SHA256(K_perm, counter_be32)` (rejection-sampled to eliminate modulo bias).
- **Per-Slot Dither:** For slot $k \in \{0, \dots, 2N-1\}$, derive $r_k \in \{0, \dots, 2m-1\}$ from `HMAC-SHA256(K_dither, k_be32)` with rejection sampling.

#### Three-Tier Capacity Architecture

| Tier | Anchor Range $N$ | Raw Bits ($2N$) | Payload Format | ECC Code | Forgery / False-Accept Bound |
|---|---|---|---|---|---|
| **Below Floor** | $N < 10$ | $< 20$ | Reject (`UNWATERMARKABLE`) | None | N/A |
| **Tier 0** *(Zero-Bit Auth)* | $10 \le N < 30$ | $20\text{–}58$ | Keyed bitstring $w = \text{PRF}(K_{\text{zero}}, \text{"tier0"} \,\|\, \text{owner\_id} \,\|\, 2N)$ | Native Hamming tolerance $\tau_H(2N)$ | Exact binomial tail $P_{\text{fa}} \le 10^{-4}$ (at $N=10$: $\tau_H=19/20 \implies 2.0\times 10^{-5}$; at $N=20$: $\tau_H=34/40 \implies 4.1\times 10^{-6}$) |
| **Tier 1** *(Icon Auth)* | $30 \le N < 64$ | $60\text{–}126$ | `12-bit owner_id` $\|$ `32-bit HMAC-SHA256(K_mac, "t1" \|\| owner_id)` = **44 bits** | **$\text{RS}(15, 11)$ over $\text{GF}(2^4)$** (60 bits; corrects up to 2 nibbles / 8 clustered bits) + soft cyclic repetition *(ablation: $\text{BCH}(63, 45, 3)$ for $N \ge 32$)* | $2^{-32}$ online forgery per query |
| **Tier 2** *(Logo Auth)* | $N \ge 64$ | $\ge 128$ | `32-bit owner_id` $\|$ `64-bit HMAC-SHA256(K_mac, "t2" \|\| owner_id)` = **96 bits** | **$\text{RS}(16, 12)$ over $\text{GF}(2^8)$** via `reedsolo` (128 bits; corrects up to 2 bytes / 16 clustered bits) + soft cyclic repetition across all $2N$ slots | $2^{-64}$ online forgery per query |

#### Pure-Python Short-Block ECC (`ecc.py`)
- **`GF16ReedSolomon(n=15, k=11)`:** Primitive polynomial $x^4 + x + 1$ (`0x13`), generator $g(x) = \prod_{i=1}^{4}(x - \alpha^i)$, systematic encoder, Berlekamp–Massey / Peterson–Gorenstein–Zierler (for $t=2$ errors, closed-form quadratic locator over $\text{GF}(16)$ is ~40 lines, exact, and $O(1)$ microseconds!) + Chien search + Forney formula.
- **`BCH63_45_3`:** Narrow-sense primitive binary $\text{BCH}(63, 45, 3)$ over $\text{GF}(2^6)$ ($x^6 + x + 1$) with $g(x)$ of degree 18, systematic encoding, syndrome + Berlekamp–Massey + Chien search correcting up to $t = 3$ bit errors (used for Tier-1 ECC ablation).
- **`GF256ReedSolomon(n=16, k=12)`:** Thin wrapper over `reedsolo.RSCodec(nsym=4)`.

#### Boundary-Safe Blind Verification (`codec.py`)
- Given an input SVG and secret key $K_{\text{master}}$ (plus candidate `owner_id` if checking Tier 0):
  1. Extract $\hat{N}$ stable anchors in canonical order and compute soft QIM observations for all $2\hat{N}$ slots.
  2. Determine primary tier from $\hat{N}$ and attempt decode + constant-time `hmac.compare_digest` verification.
  3. **Tier-boundary fallback:** If primary tier verification fails and $\hat{N}$ lies within $\pm 2$ of a tier boundary (e.g., $\hat{N} \in \{28, 29, 30, 31, 62, 63, 64, 65\}$), try the adjacent tier decoder (still requires full cryptographic MAC/PRF pass; increases $P_{\text{fa}}$ by at most $2\times$, negligible).

---

### 4.5 SVG Serializer & Visual-Preservation Rules (`serializer.py`)

When writing modified anchor coordinates $(x'_k, y'_k)$ back to the SVG DOM:
1. **Rigid Off-Curve Handle Translation:** If anchor $V_k$ moves by $\delta = (x'_k - x_k, y'_k - y_k)$, shift the immediately attached incoming cubic/quadratic control point ($C_2^{\text{prev}}$ or $Q_1^{\text{prev}}$) and outgoing control point ($C_1^{\text{next}}$ or $Q_1^{\text{next}}$) by $+\delta$, then round those shifted handles to $p$ decimal places. This preserves tangent directions ($G^1$/$C^1$ smoothness) and avoids visual kinks.
2. **Closed Subpath Synchronization:** If $V_0$ (the `M` start point) moves and the subpath ends with an explicit closing coordinate equal to $V_0$, update both `M` and the closing endpoint to $(x'_0, y'_0)$ before `Z`.
3. **Clean Numeric Formatting:** Format Regime A coordinates with up to $p$ decimals (stripping trailing zeros cleanly, e.g., `12.30` $\to$ `12.3`, `12.00` $\to$ `12`) and Regime B coordinates as exact integers (`int(round(c))`) — zero extraneous `.0` or high-precision bloat.
4. **Embed-Time Self-Check:** Immediately re-parse the serialized SVG with the extractor's own `extract()` function and assert:
   - Exact anchor count match ($\hat{N} == N$),
   - Exact canonical ordering match,
   - Zero BER (`BER == 0.0`) and `verified == True`.
   - Also run a fast in-memory SVGO `strongRound(p)` simulation check on all embedded coordinates.

---

## 5. Baselines to Implement (`src/svgwm/baselines/`)

All baselines expose a common interface (`embed(svg_bytes, payload_bits, key) -> svg_bytes`, `extract(svg_bytes, key, n_bits) -> bits`) so the benchmark harness evaluates them identically:

1. **B1 — Coordinate Last-Digit / LSB (`b1_lsb.py`, `svgsteg`-style):**
   - Encodes bits into the parity (even/odd) of the least-significant decimal digit of path coordinates (padding to 3 decimals if integer).
   - *Expected behavior:* 0% BER unattacked; ~50% BER (total failure) under SVGO/Scour/Silk rounding.
2. **B2 — Cubic Bézier Subdivision (`b2_bezier_split.py`, Blinova & Urbanovich 2021 style):**
   - Applies de Casteljau subdivision to existing cubic Bézier segments (`C`/`S`) at ratio $s_0 = 0.4$ (bit 0) or $s_1 = 0.6$ (bit 1), replacing one cubic with two cubics; extracts by checking split ratio of consecutive smooth cubics.
   - *Expected behavior:* Fails on icons without cubic curves (low applicability) and collapses under `makeArcs`, `straightCurves`, `convertToQ`, and precision rounding.
3. **B3 — Reversible Difference Expansion (`b3_diff_exp.py`, Wu & Wang 2009 style):**
   - Pairs adjacent path coordinates $(a, b)$ scaled to integer precision $10^p$, embeds bit $w$ via Tian's expansion $d' = 2d + w$, $a' = \ell + \lfloor (d'+1)/2 \rfloor$, $b' = \ell - \lfloor d'/2 \rfloor$ (with location map / threshold to bound distortion).
   - *Expected behavior:* Fragile to any optimizer rounding, abs$\leftrightarrow$rel drift, or segment removal.
4. **B4 — Plaintext DOM `data-*` Attribute (`b4_data_attr.py`, `StegoToolkit`-style control):**
   - Stores base64/hex payload in `<svg data-wm="...">`.
   - *Expected behavior:* Survives SVGO `v4.1.0` `preset-default` (honestly demonstrating Guardrail #4), **100% destroyed** by `usvg v0.50.0`, Scour aggressive/strict scrubbers, and SVGO `removeAttrs` (`data-*`).

---

## 6. Dataset Acquisition & Benchmark Matrix (`experiments/`)

### 6.1 Dataset Construction (`fetch_datasets.py`)
- Clone exact commits (shallow `--depth 1`, record exact commit SHA + URL + download date in `datasets/manifest.json`, copy each repo's `LICENSE` file into `datasets/licenses/`):
  1. **Material Symbols** (`google/material-design-icons`, Apache 2.0, `960×960` integer)
  2. **Bootstrap Icons** (`twbs/icons`, MIT, `16×16` decimal)
  3. **Feather Icons** (`feathericons/feather`, MIT, `24×24` decimal stroke primitives)
  4. **Heroicons** (`tailwindlabs/heroicons`, MIT, `24×24` decimal)
  5. **Tabler Icons** (`tabler/tabler-icons`, MIT, `24×24` decimal)
  6. **Font Awesome Free** (`FortAwesome/Font-Awesome`, CC BY 4.0 SVGs, `512×512`/`640×512` integer)
  7. **20 Openly Licensed Logos** (e.g., `simple-icons/simple-icons` CC0 1.0 brand icons or Wikimedia public-domain complex multi-path SVG logos with 50–300 anchors — verify CC0/PD license and anchor counts).
- **Stratified Random Sampling:** Using fixed seed `42`, sample **100 icons per icon library** ($N = 600$ icons) + **20 logos** = **620 SVGs total**. Zero cherry-picking.

### 6.2 Pipeline Transformation Suite (`optimizers.py`)

| Attack ID | Category | Exact Command / Configuration |
|---|---|---|
| `none` | Sanity | Unmodified watermarked SVG |
| `round_std_p{0,1,2,3,4}` | Rounding | Standard decimal rounding to $p \in \{0,1,2,3,4\}$ |
| `svgo_p{0,1,2,3,4}` | Rounding | SVGO `v4.1.0` `preset-default` with `floatPrecision: p` |
| `svgo_default` | Optimizer | SVGO `v4.1.0` `preset-default` (`p=3`) |
| `svgo_aggressive` | Optimizer | SVGO `v4.1.0` `multipass: true`, `p=2`, `mergePaths: { force: true }`, `convertShapeToPath: { convertArcs: true }` |
| `svgo_strip_data` | Optimizer | SVGO `v4.1.0` `preset-default` + `removeAttrs: { attrs: 'data-.*' }` |
| `scour_default` | Optimizer | Scour `v0.38.2` default (`-p 5`, Inkscape Optimized SVG baseline) |
| `scour_aggressive` | Optimizer | Scour `v0.38.2` `-p 3 --enable-id-stripping --enable-comment-stripping --shorten-ids --strip-xml-prolog --remove-metadata` |
| `silk_default` | Optimizer | Silk `v0.7.1` default (lossless collinear folding, path merging, shape->path) |
| `silk_p2` | Optimizer | Silk `v0.7.1 --precision 2` |
| `usvg_default` | Optimizer | `usvg v0.50.0` (all shapes->paths, arcs->cubics, flatten transforms, strip `data-*`) |
| `iso_abs_rel_uncomp` | Isolated | Uncompensated absolute $\to$ relative conversion rounded to $p=2$ (tests precision-aligned coset theorem!) |
| `iso_dom_shuffle` | Isolated | Random permutation of sibling `<path>` elements in DOM (tests canonical spatial ordering!) |
| `iso_merge_paths` | Isolated | SVGO `mergePaths: { force: true }` only |
| `iso_transform_wrap` | Isolated | Wrap `<svg>` children in `<g transform="translate(1.5,-0.5) scale(1.0)">` then bake via SVGO |

### 6.3 Metrics & Statistical Reporting (`metrics.py`, `steganalysis.py`, `generate_paper_assets.py`)
1. **Corpus Profiling (RQ7):** Per-library total anchors, surviving stable anchors $N$ (mean, median, IQR), native decimal precision, and % of icons in Below-Floor / Tier 0 / Tier 1 / Tier 2.
2. **Robustness:**
   - Anchor retention rate & canonical-order exact-match rate (%)
   - Raw BER (pre-ECC) & Post-ECC BER
   - Exact payload recovery rate (%)
   - Cryptographic Verification: **TPR** (valid key, watermarked icons), **FPR-Clean** (valid key on 620 unwatermarked icons), **FPR-WrongKey** (random wrong key on watermarked icons), and **Tamper Rejection Rate** (flipped bit in payload).
3. **Perceptual Fidelity & File Overhead:**
   - Max 2D geometric vertex displacement (viewBox units & rendered px at $1\times, 4\times, 16\times$)
   - Raster rendering via `resvg` at $1\times, 4\times, 16\times$: **SSIM**, **PSNR**, max per-channel pixel diff, % changed pixels
   - File-size delta: raw bytes ($\Delta B$, %) and gzip bytes ($\Delta B_{\text{gz}}$, %), measured both immediately after embedding and *after* SVGO optimization
4. **Performance:** Mean & 95% CI embed/extract latency (ms/icon).
5. **RQ8 Lightweight Native SVG Steganalysis:**
   - Last-Significant-Digit (LSD) frequency histogram & Pearson $\chi^2$ goodness-of-fit / two-sample test ($p$-value, clean vs. watermarked), evaluated separately for Regime A (decimal) and Regime B (integer)!
   - SVGO byte-shrinkage residual (`len(clean_svgo) - len(wm_svgo)`) distribution.
6. **Statistical Rigor:** Report $N$, mean, and **95% bootstrap confidence intervals** ($B = 2000$, seed `42`) across all eligible icons. Export directly to:
   - `results/tables/*.typ` (ready to `#include` in `makalah/sections/04-hasil-analisis.typ`)
   - `results/figures/*.svg` & `*.pdf` (vector charts for Typst: anchor distribution histograms, BER vs. precision $p$ curves, optimizer survival heatmap, SSIM/distortion vs. $\Delta$, LSD steganalysis bar charts).

---

## 7. Phased Execution Roadmap & Acceptance Gates

| Phase | Target Window | Scope & Deliverables | Verification / Done Gate |
|---|---|---|---|
| **Phase 0: Environment & Toolchain Setup** | Day 1 (Dec 4–5) | Create `implementation/.venv`, install Python deps + `scour==0.38.2`; init `tools/svgo` (`svgo@4.1.0`); build `silk@v0.7.1` via Go; download `usvg`/`resvg v0.50.0` Windows binaries; create `pyproject.toml`. | Smoke-test script runs `svgo`, `scour`, `silk`, `usvg`, `resvg` on a sample `24×24` SVG and confirms exact versions (`4.1.0`, `0.38.2`, `0.7.1`, `0.50.0`). |
| **Phase 1: Crypto, ECC & Precision-Aligned QIM** | Day 2 (Dec 5–6) | Implement `config.py`, `crypto.py`, `ecc.py` ($\text{GF}(2^4)$ $\text{RS}(15,11)$, $\text{BCH}(63,45,3)$, `reedsolo` $\text{RS}(16,12)$), `payload.py`, `qim.py`. | `pytest tests/test_crypto.py tests/test_ecc.py tests/test_qim_stronground.py` passes 100%: RS corrects all 1–2 nibble errors, BCH corrects all 1–3 bit errors, Python port of SVGO `strongRound` produces **0.0** error on all $10^{-p}\mathbb{Z}$ cosets and **0% BER** under synthetic noise $|\epsilon| < \Delta_{\text{vb}}/4$. |
| **Phase 2: SVG Canonicalization, Stable Anchors & Serializer** | Day 3–4 (Dec 6–8) | Implement `svg_canonical.py`, `anchors.py` (stability filter + gap-clustered canonical sort), `serializer.py` (rigid handle shift, closepath sync), `codec.py` + `cli.py`. | `tests/test_anchors_invariance.py` & `tests/test_codec_roundtrip.py` pass on synthetic shapes + real sample icons from all 6 sets across `svgo_default`, `svgo_aggressive`, `scour_default`, `silk_default`, `silk_p2`, and `usvg_default` with **>95% anchor retention** and **0% post-ECC BER**. |
| **Phase 3: Dataset Acquisition & RQ7 Profiling** | Day 5 (Dec 8–9) | Run `fetch_datasets.py` (600 stratified icons + 20 logos, save SHAs & LICENSEs); run `run_corpus_profile.py` to measure empirical anchor counts, precisions, and Tier 0/1/2 coverage across all 6 libraries. | `datasets/manifest.json` + `licenses/` complete; empirical RQ7 table confirms Tier distribution and catches any library-specific edge cases (e.g., Feather strokes, Material negative `viewBox` `0 -960 960 960`!) early so anchor rules can be tuned before full benchmarking. |
| **Phase 4: Baselines & Optimizer Attack Harness** | Day 6 (Dec 9–10) | Implement `b1_lsb.py`, `b2_bezier_split.py`, `b3_diff_exp.py`, `b4_data_attr.py`, `optimizers.py`, `metrics.py`, `steganalysis.py`. | `tests/test_baselines.py` passes; every baseline succeeds unattacked (0% BER) and reproduces expected failure profiles under SVGO/`usvg`; `resvg` renders clean/watermarked PNGs and computes SSIM cleanly. |
| **Phase 5: Full Benchmark & Ablation Execution** | Day 7–8 (Dec 10–12) | Run `run_benchmark.py` (620 SVGs × 5 schemes × 15 pipeline transforms + clean/wrong-key negative tests) and `run_ablation.py` ($p=0..4$, $\Delta$ sensitivity, RS vs BCH, filter ablation, Regime B integer vs decimal steganalysis). | Complete raw CSV/JSON outputs saved in `results/`; zero unhandled parser crashes; check FPR = 0% on clean/wrong-key runs and verify theoretical predictions from `delta_derivation.md`. |
| **Phase 6: Statistical Analysis & Paper Assets** | Day 9 (Dec 12–13) | Run `generate_paper_assets.py` to compute bootstrap 95% CIs, generate Typst tables (`results/tables/*.typ`) and vector plots (`results/figures/*.svg`), plus optional manual Inkscape/Figma spot-check (5–10 icons). | All tables and plots compile cleanly inside `makalah/main.typ`; ready ahead of **Dec 15 topic registration** and **Dec 20 submission**. |

---

## 8. Key Risks & Concrete Mitigations

| Risk | Likelihood | Impact | Mitigation Built Into Plan |
|---|---|---|---|
| **Negative `viewBox` coordinates** (e.g., Material Symbols `0 -960 960 960`) | High | Medium | Normalize explicitly with $(x - x_0)/S$ and $(y - y_0)/S$; test negative coordinates explicitly in Phase 2 unit tests. |
| **Canonical anchor ordering swap on symmetric icons** (e.g., identical $x$ on left/right edges) | High | High | Gap-clustered single-linkage sort ($\tau_c = 3\Delta_{\text{vb}}$) + spatial separation guard ($4\Delta_{\text{vb}}$) + embed-time closed-loop self-check. |
| **Low stable anchor count on minimalist stroke icons** (Feather / Tabler) | High | Medium | Honest three-tier architecture (Below-Floor / Tier 0 / Tier 1 / Tier 2); measure & report exact empirical percentages in Phase 3 (RQ7). |
| **SVGO `makeArcs` or `usvg` arc-to-cubic changing interior curve vertices** | Medium | High | Turning-angle filter $\theta \in [20^\circ, 160^\circ]$ excludes smooth $G^1$ curve joins; excluding `<circle>`/`<ellipse>` keeps carrier sets identical across SVGO and `usvg`. |
| **Python 3.14 missing C-extension wheels** (`bchlib`, `cairosvg`, `resvg-py`) | Medium | Medium | Pure-Python $\text{GF}(2^4)$ RS + $\text{BCH}(63,45,3)$ + `reedsolo`; prebuilt Windows `resvg.exe`/`usvg.exe` binaries via subprocess (zero C/Rust build needed). |
| **Slow benchmark runtime** (620 SVGs × 15 optimizers × 5 schemes) | Medium | Low | Batch SVGO via persistent Node worker or JSON-lines IPC (`run_svgo.mjs` reads batch manifest instead of spawning Node 10,000 times); parallelize Python workers with `concurrent.futures.ProcessPoolExecutor`. |

---

## 9. Verification Checklist Before Writing the Paper

Before freezing results for `makalah/`:
- [ ] Every optimizer version logged automatically (`svgo@4.1.0`, `scour==0.38.2`, `silk@v0.7.1`, `usvg/resvg@v0.50.0`).
- [ ] All 6 icon library commit SHAs and `LICENSE` files stored in `implementation/datasets/`.
- [ ] Zero-error prediction of `delta_derivation.md` empirically verified on `24×24` ($p=2$, $\Delta=0.06$ and $p=3$, $\Delta=0.006$) and `960×960` ($p=0$, $\Delta=4$).
- [ ] Negative security tests (620 unwatermarked icons + 620 wrong-key tests + payload bit-flip tests) confirm empirical FPR matches theoretical bounds.
- [ ] RQ8 trailing-digit $\chi^2$ and SVGO byte-shrinkage residual reported honestly for both Decimal and Integer regimes.
- [ ] CLI (`svgwm embed` / `svgwm verify` / `svgwm inspect`) runs cleanly and is documented in `implementation/README.md` for GitHub submission link (`#pranala-github`).
