#!/usr/bin/env python3
"""Run Bend NDS over unsga3-bench-kit v1 and write the kit results JSON.

Pin lives in bench-kit.lock. The kit checker validates the results schema;
it does not compare fronts. This driver applies PARITY.md:

- full golden_csharp/<stem>.json: exact C# Sort order by default; fronts
  may also be compared as sets (declared Bend exception) when membership
  matches and within-front order differs
- else golden_from_csharp_tests/<stem>.json: every listed check must hold;
  a partial pass is pending, not a match
- else pending

Declared exceptions are written only when observed. Constraint domination
is not an exception. Unexpected mismatches fail the process.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK_PATH = ROOT / "bench-kit.lock"
HARNESS = ROOT / "bench" / "nds_kit.bend"
BIN_PATH = ROOT / "bench" / "out" / "nds_kit"
DEFAULT_OUT = ROOT / "bench" / "out" / "nds_kit_results.json"

REF_HOST = "DESKTOP-ELN7SGD"

NAN_REASON = "IEEE NaN comparisons; C# orders NaN worse than finite"
SET_REASON = "within-front index order differs; fronts compared as sets"
NEAR_TIE_REASON = "F32 near-tie collapsed two fixture values that binary64 keeps distinct"


def load_lock(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    required = ("KIT_REPO", "KIT_TAG", "KIT_COMMIT", "KIT_MANIFEST_SHA256")
    missing = [key for key in required if not values.get(key)]
    if missing:
        raise SystemExit(f"{path}: missing {', '.join(missing)}")
    return values


def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, check=check, text=True, capture_output=True)


def sha256_file(path: Path) -> str:
    proc = run(["sha256sum", str(path)])
    return proc.stdout.split()[0]


def verify_kit(kit: Path, lock: dict[str, str]) -> None:
    if not kit.is_dir():
        raise SystemExit(f"kit checkout missing: {kit}")
    tag = lock["KIT_TAG"]
    peeled = run(["git", "rev-parse", f"{tag}^{{commit}}"], cwd=kit).stdout.strip()
    if peeled != lock["KIT_COMMIT"]:
        raise SystemExit(f"{tag}^{{commit}} is {peeled}, expected {lock['KIT_COMMIT']}")
    manifest = kit / "MANIFEST.sha256"
    actual = sha256_file(manifest)
    if actual != lock["KIT_MANIFEST_SHA256"]:
        raise SystemExit(f"MANIFEST.sha256 hash {actual} != pinned {lock['KIT_MANIFEST_SHA256']}")
    check = subprocess.run(["sha256sum", "-c", "MANIFEST.sha256"], cwd=kit, text=True)
    if check.returncode != 0:
        raise SystemExit("sha256sum -c MANIFEST.sha256 failed")
    verify = subprocess.run([sys.executable, "tools/kit_check.py", "verify"], cwd=kit, text=True)
    if verify.returncode != 0:
        raise SystemExit("kit_check.py verify failed")


def parse_fixture_meta(path: Path) -> tuple[int, int, list[list[str]]]:
    data: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        data.append(stripped)
    n = int(data[0].split()[1], 10)
    m = int(data[1].split()[1], 10)
    points = [line.split() for line in data[2:]]
    return n, m, points


def fixture_has_nan(points: list[list[str]]) -> bool:
    for row in points:
        for tok in row:
            if tok.lower() in {"nan", "+nan", "-nan"}:
                return True
            try:
                if math.isnan(float(tok)):
                    return True
            except ValueError:
                continue
    return False


def f32_collapses_near_ties(points: list[list[str]]) -> bool:
    """True when two distinct binary64 tokens become the same IEEE-754 binary32."""
    import struct

    seen: dict[bytes, str] = {}
    for row in points:
        for tok in row:
            try:
                value = float(tok)
            except ValueError:
                continue
            if math.isnan(value) or math.isinf(value):
                continue
            packed = struct.pack("f", value)
            prev = seen.get(packed)
            if prev is not None and prev != tok and float(prev) != value:
                return True
            seen.setdefault(packed, tok)
    return False


def fronts_cover(fronts: object, n: int) -> str | None:
    if not isinstance(fronts, list):
        return "sort output is not a JSON array"
    seen: set[int] = set()
    for i, front in enumerate(fronts):
        if not isinstance(front, list):
            return f"front {i} is not an array"
        for index in front:
            if not isinstance(index, int) or index < 0 or index >= n:
                return f"front {i} has invalid index {index!r}"
            if index in seen:
                return f"index {index} appears more than once"
            seen.add(index)
    if n == 0:
        if fronts:
            return "empty population produced non-empty fronts"
        return None
    if len(seen) != n:
        return f"fronts cover {len(seen)} indices, expected {n}"
    return None


def compare_full(got: list[list[int]], golden: list[list[int]]) -> tuple[str, str | None]:
    if got == golden:
        return "match", None
    got_sets = [frozenset(front) for front in got]
    gold_sets = [frozenset(front) for front in golden]
    if got_sets == gold_sets:
        return "mismatch", SET_REASON
    return "mismatch", None


def apply_partial(got: list[list[int]], checks: list[dict]) -> tuple[bool, str | None]:
    order_diff = False
    for check in checks:
        if "front_count" in check:
            if len(got) != check["front_count"]:
                return False, None
            continue
        front_i = check["front"]
        if front_i >= len(got):
            return False, None
        front = got[front_i]
        if "count" in check and len(front) != check["count"]:
            return False, None
        if "indices" in check:
            expected = check["indices"]
            if front == expected:
                continue
            if set(front) == set(expected) and len(front) == len(expected):
                order_diff = True
                continue
            return False, None
    if order_diff:
        return True, SET_REASON
    return True, None


def build_harness() -> Path:
    BIN_PATH.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["bend", str(HARNESS), "-o", str(BIN_PATH)],
        cwd=ROOT,
        text=True,
    )
    if proc.returncode != 0 or not BIN_PATH.is_file():
        raise SystemExit("native build of bench/nds_kit.bend failed")
    return BIN_PATH


def sort_case(binary: Path, fixture: Path) -> list[list[int]]:
    proc = run([str(binary), "sort", str(fixture)])
    if proc.returncode != 0:
        raise SystemExit(f"sort failed for {fixture.name}: {proc.stdout}{proc.stderr}")
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"sort output for {fixture.name} is not JSON: {proc.stdout!r}") from exc
    if not isinstance(payload, list):
        raise SystemExit(f"sort output for {fixture.name} is not an array")
    return payload


def time_case(binary: Path, fixture: Path) -> list[int]:
    proc = run([str(binary), "time", str(fixture)])
    if proc.returncode != 0:
        raise SystemExit(f"time failed for {fixture.name}: {proc.stdout}{proc.stderr}")
    samples: list[int] = []
    for line in proc.stdout.splitlines():
        if not line or line.startswith("#"):
            continue
        samples.append(int(line, 10))
    if len(samples) < 12:
        raise SystemExit(f"{fixture.name}: expected >=12 timed runs, got {len(samples)}")
    return samples


def percentile_pair(samples: list[int]) -> tuple[float, float]:
    qs = statistics.quantiles(samples, n=4, method="inclusive")
    return qs[0], qs[2]


def cell_from_samples(stem: str, samples: list[int]) -> dict:
    p25, p75 = percentile_pair(samples)
    return {
        "fixture": stem,
        "runs": len(samples),
        "median_ns": statistics.median(samples),
        "min_ns": min(samples),
        "max_ns": max(samples),
        "p25_ns": p25,
        "p75_ns": p75,
        "limiter": "native Bend NDS.sort after fixture load; CLOCK_MONOTONIC ns",
    }


def cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def ram_label() -> str:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return f"{kb / (1024 * 1024):.1f} GiB"
    except (OSError, ValueError, IndexError):
        pass
    return "unknown"


def host_name() -> str:
    return platform.node() or "unknown"


def is_reference_machine() -> bool:
    host = host_name()
    return host == REF_HOST or host.upper() == REF_HOST


def machine_block() -> dict:
    cpu = cpu_model()
    host = host_name()
    if is_reference_machine():
        label = f"{cpu} ({host})"
        os_label = f"{platform.system()} {platform.release()} ({host})"
    else:
        label = f"{cpu} (SMOKE ONLY on {host}; not {REF_HOST})"
        os_label = (
            f"{platform.system()} {platform.release()} "
            f"(SMOKE ONLY on {host}; authoritative timing is {REF_HOST})"
        )
    cores = os.cpu_count() or "unknown"
    return {"cpu": label, "cores": cores, "ram": ram_label(), "os": os_label}


def toolchain_block() -> dict[str, str]:
    bend = run(["bend", "version"]).stdout.strip() or "unknown"
    clang = "unknown"
    try:
        clang = run(["clang", "--version"]).stdout.splitlines()[0]
    except (subprocess.CalledProcessError, FileNotFoundError, IndexError):
        pass
    timing = (
        f"authoritative candidate on {REF_HOST}"
        if is_reference_machine()
        else f"SMOKE ONLY on {host_name()}; not the {REF_HOST} reference machine"
    )
    return {
        "bend": bend,
        "clang": clang,
        "backend": "native bend -o bench/out/nds_kit",
        "python": platform.python_version(),
        "timing_source": timing,
    }


def port_sha() -> str:
    sha = run(["git", "rev-parse", "HEAD"], cwd=ROOT).stdout.strip()
    if len(sha) != 40:
        raise SystemExit(f"port_sha is not a 40-char hex SHA: {sha}")
    return sha


def evaluate_parity(kit: Path, binary: Path) -> dict:
    cases_dir = kit / "nds" / "v1" / "cases"
    gold_full = kit / "nds" / "v1" / "golden_csharp"
    gold_part = kit / "nds" / "v1" / "golden_from_csharp_tests"
    cases = sorted(cases_dir.glob("*.nds"))
    match = mismatch = pending = 0
    exceptions: list[dict[str, str]] = []
    unexpected: list[str] = []
    partial_pass = 0
    partial_fail = 0

    for path in cases:
        stem = path.stem
        n, _m, points = parse_fixture_meta(path)
        got = sort_case(binary, path)
        cover = fronts_cover(got, n)
        if cover:
            mismatch += 1
            unexpected.append(f"{stem}: {cover}")
            continue

        full_path = gold_full / f"{stem}.json"
        part_path = gold_part / f"{stem}.json"
        if full_path.is_file():
            golden = json.loads(full_path.read_text(encoding="utf-8"))
            status, observed = compare_full(got, golden)
            if status == "match":
                match += 1
                continue
            mismatch += 1
            if observed == SET_REASON:
                exceptions.append({"case": stem, "reason": SET_REASON})
            elif fixture_has_nan(points) or stem in {"nan_objectives", "nan_cv"}:
                exceptions.append({"case": stem, "reason": NAN_REASON})
            elif f32_collapses_near_ties(points):
                exceptions.append({"case": stem, "reason": NEAR_TIE_REASON})
            else:
                unexpected.append(f"{stem}: full golden mismatch got={got} golden={golden}")
            continue

        if part_path.is_file():
            payload = json.loads(part_path.read_text(encoding="utf-8"))
            ok, observed = apply_partial(got, payload["checks"])
            if ok:
                partial_pass += 1
                pending += 1
                if observed:
                    exceptions.append({"case": stem, "reason": observed})
                continue
            partial_fail += 1
            mismatch += 1
            if fixture_has_nan(points) or stem in {"nan_objectives", "nan_cv"}:
                exceptions.append({"case": stem, "reason": NAN_REASON})
            elif f32_collapses_near_ties(points):
                exceptions.append({"case": stem, "reason": NEAR_TIE_REASON})
            else:
                unexpected.append(
                    f"{stem}: partial golden failed checks={payload['checks']} got={got}"
                )
            continue

        pending += 1

    return {
        "cases": len(cases),
        "match": match,
        "mismatch": mismatch,
        "pending": pending,
        "exceptions": exceptions,
        "partial_pass": partial_pass,
        "partial_fail": partial_fail,
        "unexpected": unexpected,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Bend NDS bench-kit v1 driver")
    parser.add_argument("--kit", type=Path, required=True, help="checkout of unsga3-bench-kit")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--skip-verify", action="store_true")
    args = parser.parse_args()

    lock = load_lock(LOCK_PATH)
    kit = args.kit.resolve()
    if not args.skip_verify:
        verify_kit(kit, lock)

    binary = build_harness()
    parity = evaluate_parity(kit, binary)

    cells = []
    bench_dir = kit / "nds" / "v1" / "bench"
    for name in ("bench_m3_n100.nds", "bench_m3_n1000.nds", "bench_m3_n5000.nds"):
        samples = time_case(binary, bench_dir / name)
        cells.append(cell_from_samples(Path(name).stem, samples))

    results = {
        "port": "unsga3-bend",
        "port_sha": port_sha(),
        "kit_tag": lock["KIT_TAG"],
        "machine": machine_block(),
        "toolchain": toolchain_block(),
        "cells": cells,
        "parity": {
            "cases": parity["cases"],
            "match": parity["match"],
            "mismatch": parity["mismatch"],
            "pending": parity["pending"],
            "exceptions": parity["exceptions"],
        },
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    check = subprocess.run(
        [sys.executable, str(kit / "tools" / "kit_check.py"), "results", str(args.out)],
        text=True,
    )
    if check.returncode != 0:
        raise SystemExit("kit_check.py results failed")

    print(
        "parity: "
        f"cases={parity['cases']} match={parity['match']} "
        f"mismatch={parity['mismatch']} pending={parity['pending']} "
        f"partial_pass={parity['partial_pass']} partial_fail={parity['partial_fail']} "
        f"exceptions={len(parity['exceptions'])} unexpected={len(parity['unexpected'])}"
    )
    for item in parity["exceptions"]:
        print(f"exception: {item['case']}: {item['reason']}")
    for line in parity["unexpected"]:
        print(f"unexpected: {line}", file=sys.stderr)
    print(f"wrote {args.out}")
    if parity["unexpected"]:
        return 1
    if parity["cases"] != 148:
        print(f"expected 148 cases, got {parity['cases']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
