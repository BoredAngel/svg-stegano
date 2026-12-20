"""Fetch core SVG datasets (3 icon libraries × 100 + 15 complex logos), saving commit SHAs & LICENSEs."""

from __future__ import annotations

import json
import random
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "datasets" / "raw"
LIC_DIR = ROOT / "datasets" / "licenses"
MANIFEST_PATH = ROOT / "datasets" / "manifest.json"
SEED = 42


def _run(cmd: List[str], cwd: Path | None = None) -> str:
    res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {cmd}\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
    return res.stdout.strip()


def _clone_treeless(name: str, url: str) -> tuple[Path, str]:
    dest = RAW_DIR / name
    if dest.exists() and (dest / ".git").exists():
        sha = _run(["git", "rev-parse", "HEAD"], cwd=dest)
        return dest, sha
    if dest.exists():
        shutil.rmtree(dest)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    _run(["git", "clone", "--depth", "1", "--filter=blob:none", "--no-checkout", url, str(dest)])
    sha = _run(["git", "rev-parse", "HEAD"], cwd=dest)
    return dest, sha


def _list_repo_files(repo: Path) -> List[str]:
    out = _run(["git", "ls-tree", "-r", "--name-only", "HEAD"], cwd=repo)
    return [line.strip() for line in out.splitlines() if line.strip()]


def _checkout_files(repo: Path, rel_paths: List[str]) -> None:
    if not rel_paths:
        return
    # Use sparse-checkout --no-cone so Git fetches all needed blobs in a single batch packfile
    _run(["git", "sparse-checkout", "init", "--no-cone"], cwd=repo)
    patterns = "\n".join(f"/{p}" for p in sorted(set(rel_paths))) + "\n"
    proc = subprocess.run(
        ["git", "sparse-checkout", "set", "--no-cone", "--stdin"],
        cwd=repo,
        input=patterns,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"sparse-checkout failed: {proc.stderr}")
    _run(["git", "checkout", "-f", "HEAD"], cwd=repo)


def _find_license(files: List[str]) -> str:
    lic_candidates = [f for f in files if f.lower() in ("license", "license.md", "license.txt", "copying")]
    if not lic_candidates:
        lic_candidates = [f for f in files if "license" in Path(f).name.lower() and "/" not in f]
    return lic_candidates[0] if lic_candidates else ""


def _copy_license(repo: Path, lib_name: str, lic_rel: str) -> str:
    if not lic_rel:
        return ""
    LIC_DIR.mkdir(parents=True, exist_ok=True)
    dst = LIC_DIR / f"{lib_name}_{Path(lic_rel).name}"
    shutil.copy2(repo / lic_rel, dst)
    return str(dst.relative_to(ROOT)).replace("\\", "/")


def fetch_all() -> Dict:
    rng = random.Random(SEED)
    manifest: Dict = {
        "seed": SEED,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "libraries": {},
        "items": [],
    }

    # 1. Bootstrap Icons (16x16 decimal, MIT)
    print("[1/4] Fetching Bootstrap Icons (twbs/icons)...")
    bs_repo, bs_sha = _clone_treeless("bootstrap-icons", "https://github.com/twbs/icons.git")
    bs_files = _list_repo_files(bs_repo)
    bs_lic_rel = _find_license(bs_files)
    bs_svgs = sorted(f for f in bs_files if f.startswith("icons/") and f.endswith(".svg"))
    bs_sample = sorted(rng.sample(bs_svgs, min(100, len(bs_svgs))))
    _checkout_files(bs_repo, bs_sample + ([bs_lic_rel] if bs_lic_rel else []))
    bs_lic = _copy_license(bs_repo, "bootstrap_icons", bs_lic_rel)
    manifest["libraries"]["bootstrap_icons"] = {
        "repo": "https://github.com/twbs/icons",
        "license": "MIT",
        "license_file": bs_lic,
        "commit_sha": bs_sha,
        "total_available": len(bs_svgs),
        "sampled": len(bs_sample),
        "expected_regime": "decimal",
    }
    for rel in bs_sample:
        manifest["items"].append(
            {
                "id": f"bootstrap/{Path(rel).stem}",
                "library": "bootstrap_icons",
                "rel_path": f"datasets/raw/bootstrap-icons/{rel}",
                "expected_regime": "decimal",
            }
        )

    # 2. Heroicons (24x24 decimal, MIT) — stratified 50 solid + 50 outline
    print("[2/4] Fetching Heroicons (tailwindlabs/heroicons)...")
    hi_repo, hi_sha = _clone_treeless("heroicons", "https://github.com/tailwindlabs/heroicons.git")
    hi_files = _list_repo_files(hi_repo)
    hi_lic_rel = _find_license(hi_files)
    hi_outline = sorted(f for f in hi_files if f.startswith("optimized/24/outline/") and f.endswith(".svg"))
    hi_solid = sorted(f for f in hi_files if f.startswith("optimized/24/solid/") and f.endswith(".svg"))
    if not hi_outline:
        hi_outline = sorted(f for f in hi_files if f.startswith("src/24/outline/") and f.endswith(".svg"))
    if not hi_solid:
        hi_solid = sorted(f for f in hi_files if f.startswith("src/24/solid/") and f.endswith(".svg"))
    hi_sample = sorted(rng.sample(hi_outline, min(50, len(hi_outline)))) + sorted(
        rng.sample(hi_solid, min(50, len(hi_solid)))
    )
    _checkout_files(hi_repo, hi_sample + ([hi_lic_rel] if hi_lic_rel else []))
    hi_lic = _copy_license(hi_repo, "heroicons", hi_lic_rel)
    manifest["libraries"]["heroicons"] = {
        "repo": "https://github.com/tailwindlabs/heroicons",
        "license": "MIT",
        "license_file": hi_lic,
        "commit_sha": hi_sha,
        "total_available": len(hi_outline) + len(hi_solid),
        "sampled": len(hi_sample),
        "expected_regime": "decimal",
    }
    for rel in hi_sample:
        variant = "outline" if "/outline/" in rel else "solid"
        manifest["items"].append(
            {
                "id": f"heroicons/{variant}/{Path(rel).stem}",
                "library": "heroicons",
                "rel_path": f"datasets/raw/heroicons/{rel}",
                "expected_regime": "decimal",
            }
        )

    # 3. Material Symbols (0 -960 960 960 integer, Apache 2.0)
    print("[3/4] Fetching Material Symbols (google/material-design-icons)...")
    ms_repo, ms_sha = _clone_treeless("material-symbols", "https://github.com/google/material-design-icons.git")
    ms_files = _list_repo_files(ms_repo)
    ms_lic_rel = _find_license(ms_files)
    # Match default outlined 24px symbols (symbols/web/<name>/materialsymbolsoutlined/<name>_24px.svg)
    ms_svgs = sorted(
        f
        for f in ms_files
        if f.startswith("symbols/web/")
        and "/materialsymbolsoutlined/" in f
        and f.endswith("_24px.svg")
        and "_fill1_" not in f
        and "_wght" not in f
        and "_grad" not in f
    )
    ms_sample = sorted(rng.sample(ms_svgs, min(100, len(ms_svgs))))
    _checkout_files(ms_repo, ms_sample + ([ms_lic_rel] if ms_lic_rel else []))
    ms_lic = _copy_license(ms_repo, "material_symbols", ms_lic_rel)
    manifest["libraries"]["material_symbols"] = {
        "repo": "https://github.com/google/material-design-icons",
        "license": "Apache-2.0",
        "license_file": ms_lic,
        "commit_sha": ms_sha,
        "total_available": len(ms_svgs),
        "sampled": len(ms_sample),
        "expected_regime": "integer",
    }
    for rel in ms_sample:
        manifest["items"].append(
            {
                "id": f"material/{Path(rel).stem}",
                "library": "material_symbols",
                "rel_path": f"datasets/raw/material-symbols/{rel}",
                "expected_regime": "integer",
            }
        )

    # 4. Openly Licensed Complex Logos (simple-icons/simple-icons, CC0 1.0)
    # Checkout a fixed-seed pool of 150 icons in one sparse-checkout batch, then select 15 complex logos (>= 2000 B)
    print("[4/4] Fetching 15 Complex Logos (simple-icons/simple-icons, CC0-1.0)...", flush=True)
    si_repo, si_sha = _clone_treeless("simple-icons", "https://github.com/simple-icons/simple-icons.git")
    si_files = _list_repo_files(si_repo)
    si_lic_rel = _find_license(si_files)
    all_si_svgs = sorted(f for f in si_files if f.startswith("icons/") and f.endswith(".svg"))
    pool_rel = sorted(rng.sample(all_si_svgs, min(150, len(all_si_svgs))))
    _checkout_files(si_repo, pool_rel + ([si_lic_rel] if si_lic_rel else []))
    si_lic = _copy_license(si_repo, "simple_icons", si_lic_rel)
    sized = sorted(
        ((f, (si_repo / f).stat().st_size) for f in pool_rel if (si_repo / f).exists()),
        key=lambda t: t[1],
        reverse=True,
    )
    complex_pool = [f for f, sz in sized if sz >= 2000]
    if len(complex_pool) < 15:
        complex_pool = [f for f, _ in sized[:30]]
    si_sample = sorted(rng.sample(complex_pool, min(15, len(complex_pool))))
    manifest["libraries"]["logos_simple_icons"] = {
        "repo": "https://github.com/simple-icons/simple-icons",
        "license": "CC0-1.0",
        "license_file": si_lic,
        "commit_sha": si_sha,
        "total_available_pool": len(pool_rel),
        "complex_candidates_ge_2kb": len(complex_pool),
        "sampled": len(si_sample),
        "expected_regime": "decimal",
    }
    for rel in si_sample:
        manifest["items"].append(
            {
                "id": f"logo/{Path(rel).stem}",
                "library": "logos_simple_icons",
                "rel_path": f"datasets/raw/simple-icons/{rel}",
                "expected_regime": "decimal",
            }
        )

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved manifest with {len(manifest['items'])} SVGs -> {MANIFEST_PATH}")
    return manifest


if __name__ == "__main__":
    fetch_all()
