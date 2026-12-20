# Revision Notes: `IMPLEMENTATION_PLAN.md` (v1 → v2 → v3)

**Date:** 2026-12-05 (Updated with v2 → v3 review fixes; v1 and v2 archived)

---

## v2 → v3 Notes (2026-12-05)

### (a) New v3 Decisions & Thresholds to Confirm
1. **`icon_bind` Collision Branching Rule (§4.2, Phase 1):** Set the Phase 1 upgrade trigger at **distinct values $< 90\%$ of 315 OR max bin occupancy $\ge 3$** → upgrade `G_curve` with a coarse $2\times 2$ normalized arc-length quadrant histogram (3 independent bins, width $g_h = 0.08$, preserving $G_{\text{cand}} \le 4$ by checking only the $\le 2$ scalars closest to a bin edge). If collisions remain non-trivial, keep exact measured collision stats and weaken C3 accordingly.
2. **Symmetric Strict Filter & Embed-Time Prune Budget (§4.3 Step B/C):** Both embedder and extractor now enforce the identical strict thresholds ($L \ge L_{\min} + \delta L$, $\theta \in [20^\circ + \delta\theta_i, 160^\circ - \delta\theta_i]$) and flag near-threshold vertices $F$ for priority indel search. Embed-time pruning removes flipping anchors (`|A|` strictly decreases) and rejects (`UNSTABLE_GEOMETRY`) if cumulative prunes exceed $\delta$ (or $|A| < 10$).
3. **Regime B & Logo Numeric Go/No-Go Criteria (Phase 1, Dec 7):** Added explicit numeric gates under the strict guarded filter: **Regime B (`Material Symbols`)** requires $\ge 70\%$ at $N \ge 10$ and $\ge 40\%$ at $N \ge 30$ (else evaluate Font Awesome `512×512` or apply Pivot B to Regime B); **Logos** require $\ge 80\%$ ($\ge 12/15$) at Tier 2 ($N \ge 64$).
4. **Tier 1/2 FPR Scaling Checkpoints (§6.3):** Validated via empirical RS random-word acceptance rate (`p_RS`) over $10^5$–$10^6$ random words plus a $10^6$-trial truncated-tag scaling test at $t = 12$ bits (with $t = 8, 16$-bit checkpoints), while $10^6$-trial full-tag MC FPR is scoped strictly to Tier 0. Tier 2 union bound fixed to **$2^{-50}$** ($2^{14} \cdot 2^{-64}$).
5. **Phase 2 Lean Scope & Dec 7 Topic Registration (§7):** Thin `cli.py` (`embed`/`verify` only), $\delta = 1$ implemented first in Phase 2 ($\delta = 2$ added in Phase 3 only if $>1$-indel losses appear), paper Sections 1–2 started during Phase 3 (Dec 10–11), and topic registered by **Dec 7** under the Pivot-B-robust title.

### (b) New `[VERIFY]` Items Introduced in v3
1. **`tdewolff/minify` SVG precision & path-transform semantics (`[VERIFY precision semantics]`):** Marked `[VERIFY]` in §1, §2, §6.2, §7, and §9. Must be verified directly from installed `tdewolff/minify` CLI/Go source in Phase 0 (confirming whether `--svg-precision` rounds significant digits vs. decimal places, default behavior when unset, and which path simplifications it performs).

### (c) Guardrail Check Against `novelty_verdict.md` (v3)
- **Conflicts with the 7 Do-Not-Claim Guardrails (`novelty_verdict.md` §3): NONE.** Weakening C3 if `icon_bind` collides and framing OXVG 0.0.x as experimental/SVGO-correlated further reduce overclaiming risk.
- **Abstract Wording Reminder (`novelty_verdict.md` §2):** When drafting the abstract, align optimizer phrasing to *"SVGO and Scour (plus `tdewolff/minify` and experimental OXVG)"* and dataset count to the finalized core libraries.

---

## v1 → v2 History (2026-12-05)

### (a) Decisions — ALL CONFIRMED (2026-12-05)

1. **[CONFIRMED] Per-Icon Binding Mechanism (`G_curve` Hybrid Default):** 6-feature coarse arc-length curve descriptor (`W/H`, `μ_u`, `μ_v`, `σ_u`, `σ_v`, `L_tot / S`) sampled at $M = 256$ points → 128-bit `icon_bind` (0 bits in Tier 0/1; `16-bit owner_id || 16-bit icon_id || 64-bit HMAC` in Tier 2), boundary-neighborhood cap $G_{\text{cand}} \le 4$.
2. **[CONFIRMED] Tier 0 Uniform False-Accept Budget & Indel Search Cap:** $\alpha_{\text{T0}} = 10^{-4}$ per candidate owner with $\delta = 1$ indel search for Tier 0; $\delta = 2$ (capped at $H_{\text{indel}} \le 2{,}048$) for Tier 1/2.
3. **[CONFIRMED] Core 3 Icon Libraries Selection:** Bootstrap Icons (`16×16`), Heroicons (`24×24`), Material Symbols (`960×960`) × 100 each + 15 logos (315 core SVGs); Feather, Tabler, and Font Awesome deferred to *if time permits*.
4. **[CONFIRMED] Third Production Optimizer Fallback:** **`@oxvg/napi`** selected (verified below: `resvg-py` exposes raster rendering only, and `@oxvg/napi@0.0.10` runs natively on Windows via Node.js).
5. **[CONFIRMED] Core Schedule & Go/No-Go Threshold:** Dec 7 Go/No-Go threshold set at $\ge 50\%$ of decimal icons having $N \ge 30$; below that, pivot to Tier 0 (icons) + Tier 2 (logos).
6. **[CONFIRMED] Optimizer-Unaware Baseline (`B0`) Parameters:** Fixed unaligned $\Delta_{\text{norm}} = 0.002$, continuous float dither, no rigid handle shift, no indel search.

---

### (b) Live Local Verification Results — ALL VERIFIED (2026-12-05)

All 4 previously unverified items were directly installed/fetched and empirically verified on this machine (`Python 3.14`, `Node.js v24.18.0`, Windows x64):

1. **[VERIFIED] `reedsolo==1.7.0` `c_exp=4` + `c_exp=8` runtime coexistence on Python 3.14:**
   - Installed `reedsolo-1.7.0-py3-none-any.whl` in `implementation/.venv`.
   - Instantiated `RSCodec(4, nsize=15, c_exp=4, prim=0x13)` and `RSCodec(4, nsize=16, c_exp=8)` simultaneously and ran interleaved encode/decode tests:
     - `GF(16)` 2-symbol error decode after `GF(256)` encode: **PASS**
     - `GF(256)` 2-symbol error decode after `GF(16)` decode: **PASS**
     - `GF(16)` re-encode after `GF(256)` decode: **PASS**
     - `GF(16)` 4-symbol erasure (`erase_pos`): **PASS**
     - `GF(256)` 4-symbol erasure (`erase_pos`): **PASS**
     - `GF(16)` 2-erasure + 1-error mixed decode: **PASS**
   - Result: Hand-written `GF(16)` decoder is safely dropped.
2. **[VERIFIED] `resvg-py==0.5.0` wheel & `usvg.Tree.to_string` exposure + `@oxvg/napi@0.0.10`:**
   - Installed prebuilt `resvg_py-0.5.0-cp310-abi3-win_amd64.whl` in `implementation/.venv` (zero compiler required; `cp310-abi3` wheel runs cleanly on Python 3.14).
   - `dir(resvg_py)` returns `['resvg_py', 'svg_to_bytes']` only — **no `usvg.Tree.to_string` XML export is exposed**. `svg_to_bytes()` verified rendering a `24×24` SVG to valid PNG bytes (`111` bytes).
   - Installed **`@oxvg/napi@0.0.10`** alongside `svgo@4.1.0` in `implementation/tools/svgo/` and verified `oxvg.optimise(svg)` runs natively on Windows Node.js v24.18.0 (`<rect>` → `<path d="M2 2h20v20H2Z"/>`). Confirmed **`@oxvg/napi@0.0.10`** as the third production optimizer (note: like SVGO `preset-default`, default `oxvg.optimise` preserves `data-*` attributes).
3. **[VERIFIED] `silk@v0.7.1` CLI default precision (`github.com/Gheop/silk/v0.7.1/cmd/silk/main.go`):**
   - Directly inspected `cmd/silk/main.go` lines 21–23:
     - `precision := fs.Int("precision", 3, "decimal places kept for coordinates; 0 keeps exact values")`
     - `transformPrecision := fs.Int("transform-precision", 0, ...)`
     - `singlePass := fs.Bool("single-pass", false, ...)`
   - Result: While Go's zero-value `silk.Options{}` keeps exact values (`0`), the **`silk` CLI defaults to `-precision 3`** (3 decimal places, multipass enabled). `Silk` remains optional/secondary.
4. **[VERIFIED] `svgo@4.1.0` `plugins/convertPathData.js` `strongRound` vs. `Math.round`:**
   - Directly inspected installed `implementation/tools/svgo/node_modules/svgo/plugins/convertPathData.js`:
     - Lines 139–144: `error = precision !== false ? +Math.pow(0.1, precision).toFixed(precision) : 1e-2;` and `roundData = precision && precision > 0 && precision < 20 ? strongRound : round;`
     - Lines 1099–1114: `strongRound` (for `0 < precision < 20`, error bound $10^{-p} \implies \Delta_{\min,\text{SVGO}}(p) = 4\cdot 10^{-p}$).
     - Lines 1120–1125: `round` calls `Math.round(data[i])` (for `precision === 0`, error bound $0.5 \implies \Delta_{\min,\text{SVGO}}(0) = 2.0$).

---

### (c) Guardrail Check Against `novelty_verdict.md` (v2)

- **Conflicts with the 7 Do-Not-Claim Guardrails (`novelty_verdict.md` §3): NONE.**
- **Wording Alignment Note (`novelty_verdict.md` §2 Abstract-Ready Contribution Statement):** When drafting the paper abstract (Dec 16–17), update *"six open-source icon sets ... after SVGO, Scour, and Silk optimization"* to *"three open-source icon sets and logo SVGs ... after SVGO, Scour, and OXVG optimization"* (unless optional expansions are completed beforehand). `novelty_verdict.md` was left unmodified.
