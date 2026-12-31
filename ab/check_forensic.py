#!/usr/bin/env python3
"""Run checked-in Bend fixtures that lock forensic-audit behavior.

Prints one line per driver. Does not dump a Run front and does not
invent IGD, HV, or Wilcoxon numbers. Requires `bend` on PATH.
"""

from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CHECKER_PREFIXES = (
    "All terms check",
    "- ",
)

# (driver, expected stdout lines after the Bend checker banner)
CASES: list[tuple[Path, list[str]]] = [
    (
        ROOT / "src" / "trn_seed682.bend",
        [
            "ok rn682",
            "ok rn682_dist",
            "ok rn682_nocoin",
            "ok pymoo682",
            "ok niche_beats_dist",
            "ok rank_beats_dist",
            "ok coin_picks_farther",
        ],
    ),
    (
        ROOT / "src" / "g12_key.bend",
        [
            "g12 1,0.5,1.2346e-8",
            "raw 1.234567e-8",
        ],
    ),
    (
        ROOT / "src" / "nds_unequal.bend",
        [
            "cmp_short_long 0",
            "cmp_long_short 0",
            "cmp_dom 1",
            "cmp_rev 2",
            "nfront_uneq 1",
            "front0_uneq 0,1",
            "nfront_dom 2",
            "front0_dom 0",
            "front1_dom 1",
        ],
    ),
    (
        ROOT / "src" / "cd_contract.bend",
        [
            "ok empty_g_feasible",
            "ok nonpos_feasible",
            "ok pos_parts",
            "ok feas_dominates",
            "ok infeas_loses",
            "ok feas_front",
            "ok equal_cv_mutual",
            "ok equal_cv_one_front",
            "ok smaller_cv",
            "ok smaller_cv_front",
            "ok finite_beats_nan_cv",
            "ok nan_cv_mutual",
            "ok nan_cv_fronts",
            "ok pymoo_feas",
            "ok rn_feas",
            "ok pymoo_equal_cv_coin",
            "ok rn_equal_cv_rank",
            "ok rn_smaller_cv",
            "ok pymoo_unlinked_coins",
            "ok mixed_prep_no_infeas_niche",
            "ok unpicked_rejected",
            "ok mates_would_accept",
            "ok fresh_accepted",
            "ok even_0",
            "ok even_2",
            "ok even_4",
            "ok even_6",
            "ok next_pair_even",
            "ok next_pair_odd",
            "ok odd_0",
            "ok odd_2",
            "ok odd_last",
            "ok odd_6",
            "ok odd_n1",
            "ok dup_cap",
            "ok dup_fallback_fills",
        ],
    ),
    (
        ROOT / "src" / "custom_smoke.bend",
        [
            "ok custom_run_with_pop8",
            "ok custom_run_with_feas_front",
        ],
    ),
    (
        ROOT / "src" / "big_n_smoke.bend",
        [
            "ok big_n_pad_pow2",
            "ok big_n_gate_small_off",
            "ok big_n_gate_large_on",
            "ok big_n_gate_overflow_safe",
            "ok big_n_gate_modes",
            "ok big_n_auto_matches_default",
            "ok big_n_force_gpu_matches_default",
        ],
    ),
]


def f32_bits(x: float) -> float:
    return struct.unpack("f", struct.pack("f", x))[0]


def g12_formats_differ() -> str | None:
    """C# G12 is 12 significant digits. Bend's locked key is 12 dp."""
    sig = format(f32_bits(1.234567e-8), ".12g")
    bend_key = "1.2346e-8"
    if sig == bend_key:
        return f"FAIL g12 divergence: .12g {sig!r} collapsed to the 12-dp key"
    return None


def program_lines(text: str) -> list[str]:
    lines: list[str] = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s:
            continue
        if any(s.startswith(p) for p in CHECKER_PREFIXES):
            continue
        lines.append(s)
    return lines


def run_bend(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bend", str(path)],
        check=False,
        capture_output=True,
        text=True,
    )


def check_one(path: Path, expected: list[str]) -> str:
    rel = path.relative_to(ROOT)
    if not path.is_file():
        return f"FAIL {rel}: missing driver"
    proc = run_bend(path)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "bend failed").strip()
        return f"FAIL {rel}: bend exit {proc.returncode}: {err}"
    got = program_lines(proc.stdout)
    if got != expected:
        return f"FAIL {rel}: got {got!r} expected {expected!r}"
    return f"ok {rel} ({len(expected)} lines)"


def main() -> int:
    fails = 0
    split = g12_formats_differ()
    if split is not None:
        print(split)
        fails += 1
    else:
        print("ok g12 .12g diverges from 12-dp key")
    for path, expected in CASES:
        line = check_one(path, expected)
        print(line)
        if not line.startswith("ok "):
            fails += 1
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
