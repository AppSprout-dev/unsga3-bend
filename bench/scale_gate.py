# Scaling gate for the Bend U-NSGA-III core.
#
# Each point is the median of several runs of a fresh process, after one
# discarded warmup. A log-log fit passes when its 95% confidence interval's
# upper bound is at or under the allowed slope and r^2 clears the floor.
# Time and wall at the reference size compare this tree with an unmodified
# reference build from the same job. RSS stays an absolute check against
# bench/baseline.json. Controls must be caught by a named check.

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = Path(__file__).resolve().parent
CONFIG_PATH = BENCH / "gate.config.json"
BASELINE_PATH = BENCH / "baseline.json"
OUT_DIR = BENCH / "out"
DEV_BIN = OUT_DIR / "scale_run-dev"
REF_BIN = OUT_DIR / "scale_run-ref"
REF_TREE = OUT_DIR / "ref-src"
SAME_RUN_CELL = "m3p12n92"
# Pass when candidate median / reference median <= 1 + SAME_RUN_R.
# 16 interleaved A/A blocks on this cloud VM: time ratios 0.9840..1.0212
# (CV 0.00960). The published margin formula on those ratios needs 0.048.
# Hosted within-run time CVs in baseline.json top out at 0.026; 5× that is
# 0.130. R = 0.15 sits above both and still fails a uniform 2× plant
# (2.0 > 1.15) on any VM speed, because both sides run on the same VM.
SAME_RUN_R = 0.15

# Student's t, two-sided 95% (one-sided 97.5%). df = n - 2. df >= 31 uses
# the normal quantile. The df=2 entry is the published 4.302652729911275.
STUDENT_T_975 = {
    1: 12.706204736432095,
    2: 4.302652729911275,
    3: 3.182446305284263,
    4: 2.7764451051977987,
    5: 2.570581836614739,
    6: 2.4469118487916806,
    7: 2.364624251592784,
    8: 2.306004135204166,
    9: 2.262157162798205,
    10: 2.228138851986274,
    11: 2.200985160946347,
    12: 2.178812829663417,
    13: 2.1603686564610127,
    14: 2.144786687916927,
    15: 2.131449545559323,
    16: 2.119905299221252,
    17: 2.1098155778333156,
    18: 2.100922040241038,
    19: 2.093024054408307,
    20: 2.085963447265861,
    21: 2.079613844727662,
    22: 2.0738730679040147,
    23: 2.0686576104190406,
    24: 2.0638985616280206,
    25: 2.059538552753294,
    26: 2.055529438642871,
    27: 2.051830516480284,
    28: 2.048407141795244,
    29: 2.045229642132703,
    30: 2.042272456301238,
}
T_NORMAL = 1.959963984540054

# Point-estimate ceilings from the first gate. Not raised.
LEGACY_CEILINGS = {
    "time_vs_n": 2.5,
    "time_vs_r": 1.5,
    "rss_vs_n": 1.0,
}
LEGACY_EXPONENT_MARGIN = 0.40
LEGACY_RATIO_MARGIN = 1.75
LEGACY_RSS_RATIO_MARGIN = 1.15

def load_config(path=None):
    with open(path or CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def workload_by_id(config, name):
    for w in config["workloads"]:
        if w["id"] == name:
            return w
    raise KeyError(name)


def student_t_975(df):
    if df < 1:
        raise ValueError("df")
    if df >= 31:
        return T_NORMAL
    return STUDENT_T_975[df]


def median(values):
    xs = sorted(values)
    n = len(xs)
    if n == 0:
        raise ValueError("empty")
    if n % 2 == 1:
        return float(xs[n // 2])
    return (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def sample_stdev(values):
    if len(values) < 2:
        return 0.0
    return float(statistics.stdev(values))


def coefficient_of_variation(values):
    mean = statistics.fmean(values)
    if mean == 0.0:
        return 0.0
    return sample_stdev(values) / abs(mean)


def round_up_milli(need):
    """Smallest 0.001 that is >= need. An exact thousandth stays put."""
    scaled = need * 1000.0
    # 1e-9 keeps a value that is already a thousandth from rounding up.
    return math.ceil(scaled - 1e-9) / 1000.0


def margin_need(cv, median_a, median_b):
    """max(5 * CV, 2 * |ratio - 1|). medians are the two sweep medians."""
    if median_b == 0.0:
        raise ValueError("median")
    ratio = median_a / median_b
    return max(5.0 * cv, 2.0 * abs(ratio - 1.0))


def ols(xs, ys):
    """Log-log OLS of ln(y) on ln(x). Returns slope, intercept, r^2, se, low, high."""
    n = len(xs)
    if n != len(ys) or n < 3:
        raise ValueError("need at least 3 points")
    if any(x <= 0 or y <= 0 for x, y in zip(xs, ys)):
        raise ValueError("positive x and y required")
    lx = [math.log(x) for x in xs]
    ly = [math.log(y) for y in ys]
    x_bar = statistics.fmean(lx)
    y_bar = statistics.fmean(ly)
    ss_xx = sum((x - x_bar) ** 2 for x in lx)
    ss_yy = sum((y - y_bar) ** 2 for y in ly)
    ss_xy = sum((x - x_bar) * (y - y_bar) for x, y in zip(lx, ly))
    if ss_xx == 0.0:
        raise ValueError("x does not vary")
    slope = ss_xy / ss_xx
    intercept = y_bar - slope * x_bar
    r2 = 1.0 if ss_yy == 0.0 else (ss_xy * ss_xy) / (ss_xx * ss_yy)
    df = n - 2
    residual = ss_yy - slope * ss_xy
    if residual < 0.0 and residual > -1e-12:
        residual = 0.0
    se = math.sqrt((residual / df) / ss_xx) if df > 0 else 0.0
    half = student_t_975(df) * se
    return {
        "n": n,
        "slope": slope,
        "intercept": intercept,
        "r2": r2,
        "se": se,
        "df": df,
        "low": slope - half,
        "high": slope + half,
    }


def allowed_exponent(workload, config):
    source = workload
    name = workload.get("allowed_from")
    if name:
        source = workload_by_id(config, name)
    override = source.get("max_exponent")
    if override is not None:
        return float(override)
    return float(source["expected_exponent"]) + float(config["slack"])


def growth_ratio(values):
    lo = min(values)
    hi = max(values)
    if lo <= 0.0:
        return float("inf")
    return hi / lo


def classify_fit(fit, workload, config):
    """within / worse / inconclusive / skipped.

    A flat series (growth under the configured ratio) whose upper bound still
    sits at or under the allowed slope is skipped when the workload says
    flat_ok. That is the time-vs-R case: NDS does not read R, so the series
    is supposed to stay flat, and a low r^2 there is not a failed fit.
    """
    allowed = allowed_exponent(workload, config)
    metric = workload["metric"]
    grew = growth_ratio(fit["ys"])
    if metric == "time":
        grew_enough = grew >= float(config["min_time_ratio"])
    else:
        grew_enough = grew >= float(config["memory_min_ratio"])
    if not grew_enough and fit["high"] <= allowed + 1e-12 and workload.get("flat_ok"):
        return "skipped", allowed
    if fit["r2"] + 1e-12 < float(config["min_r_squared"]):
        return "inconclusive", allowed
    if fit["high"] <= allowed + 1e-12:
        return "within", allowed
    if fit["low"] > allowed:
        return "worse", allowed
    return "inconclusive", allowed


def legacy_point_failures(fit, workload, baseline_fit):
    """The first gate's point-estimate checks. Kept, not loosened."""
    ceiling = workload.get("legacy_ceiling")
    out = []
    if ceiling is not None and fit["slope"] > float(ceiling) + 1e-12:
        out.append("ceiling")
    if baseline_fit is None:
        return out
    base_slope = float(baseline_fit["slope"])
    if fit["slope"] > base_slope + LEGACY_EXPONENT_MARGIN + 1e-12:
        out.append("exponent-drift")
    base_ratio = float(baseline_fit["endpoint_ratio"])
    ratio = endpoint_ratio(fit["ys"])
    if base_ratio > 0.0 and ratio / base_ratio > _legacy_ratio_margin(workload) + 1e-12:
        out.append("endpoint-ratio")
    return out


def _legacy_ratio_margin(workload):
    if workload["metric"] == "rss":
        return LEGACY_RSS_RATIO_MARGIN
    return LEGACY_RATIO_MARGIN


def endpoint_ratio(ys):
    if ys[0] <= 0.0:
        return float("inf")
    return ys[-1] / ys[0]


def span_ok(xs, config):
    return max(xs) / min(xs) + 1e-12 >= float(config["min_n_span"])


def machine_info():
    model = "unknown"
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
    return {
        "cpu_model": model,
        "logical_cpus": os.cpu_count() or 0,
        "platform": platform.platform(),
        "machine": platform.machine(),
    }


def parse_kv(text):
    fields = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("# ") or "=" not in line:
            continue
        key, value = line[2:].split("=", 1)
        fields[key.strip()] = value.strip()
    return fields


def _to_int(fields, key):
    if key not in fields:
        raise RuntimeError(f"missing {key}")
    return int(fields[key])


# ru_maxrss on RUSAGE_CHILDREN is a high-water mark for the calling process,
# so each sample runs in its own interpreter. Otherwise a later, smaller
# child would be reported as the earlier peak.
_CHILD = """
import resource, subprocess, sys, time
t0 = time.perf_counter()
proc = subprocess.run(sys.argv[1:], stdout=subprocess.PIPE)
wall = time.perf_counter() - t0
rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
sys.stdout.buffer.write(proc.stdout)
sys.stdout.write("\\n# wall_s=%.9f\\n# rss_kb=%d\\n" % (wall, rss))
sys.exit(proc.returncode)
"""


def run_once(binary, cell, mode, gens, burn, threads=1):
    """Fresh process. Wall time and peak RSS belong to that process only."""
    args = [str(binary), "--threads", str(threads), cell, f"mode={mode}"]
    if gens:
        args.append(f"gens={gens}")
    if burn:
        args.append(f"burn={burn}")
    proc = subprocess.run(
        [sys.executable, "-c", _CHILD, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"{cell} mode={mode} exited {proc.returncode}\n{proc.stderr[-500:]}"
        )
    fields = parse_kv(proc.stdout)
    if fields.get("cell") != cell:
        raise RuntimeError(f"expected cell {cell}, got {fields.get('cell')}")
    if fields.get("variant") != mode:
        raise RuntimeError(f"{cell}: expected variant {mode}, got {fields.get('variant')}")
    return {
        "cell": cell,
        "mode": mode,
        "algo_ms": _to_int(fields, "algo_ms"),
        "run_ms": _to_int(fields, "run_ms"),
        "burn_ms": _to_int(fields, "burn_ms"),
        "wall_s": float(fields["wall_s"]),
        "rss_kb": _to_int(fields, "rss_kb"),
        "pop": _to_int(fields, "pop"),
        "objectives": _to_int(fields, "m"),
        "ref_points": _to_int(fields, "ref_points"),
        "pop_len": _to_int(fields, "pop_len"),
    }


def metric_of(sample, metric):
    if metric == "time":
        return float(sample["algo_ms"])
    if metric == "wall":
        return float(sample["wall_s"]) * 1000.0
    if metric == "rss":
        return float(sample["rss_kb"])
    raise KeyError(metric)


def measure_cell(binary, workload, cell, config, cache):
    mode = workload["mode"]
    gens = int(workload.get("gens") or 0)
    burn = int(workload.get("burn") or 0)
    if mode == "quad":
        burn = int(config["quad_reps"])
    key = (mode, cell, gens, burn)
    if key in cache:
        return cache[key]
    warmup = int(config["warmup_runs"])
    repeats = int(config["measured_runs"])
    for _ in range(warmup):
        run_once(binary, cell, mode, gens, burn)
    samples = [run_once(binary, cell, mode, gens, burn) for _ in range(repeats)]
    cache[key] = samples
    return samples


def series_from_cells(cells, metric, x_key):
    points = []
    for cell, samples in cells:
        xs = [s[x_key] for s in samples]
        if len(set(xs)) != 1:
            raise RuntimeError(f"{cell}: x varies across repeats")
        values = [metric_of(s, metric) for s in samples]
        points.append(
            {
                "cell": cell,
                "x": xs[0],
                "median": median(values),
                "samples": values,
                "cv": coefficient_of_variation(values),
            }
        )
    points.sort(key=lambda p: p["x"])
    return points


def fit_points(points):
    xs = [p["x"] for p in points]
    ys = [p["median"] for p in points]
    fit = ols(xs, ys)
    fit["xs"] = xs
    fit["ys"] = ys
    fit["endpoint_ratio"] = endpoint_ratio(ys)
    return fit


def hash_sources(root=None):
    root = Path(root) if root is not None else ROOT
    bench = root / "bench"
    files = [
        bench / "scale_run.bend",
        bench / "quad_pass.bend",
        bench / "alloc_pass.bend",
        bench / "slow_pass.bend",
    ]
    files.extend(sorted((root / "src").glob("*.bend")))
    digest = hashlib.sha256()
    try:
        ver = subprocess.run([bend_exe(), "version"], capture_output=True, text=True, check=False)
        digest.update(b"bend:")
        digest.update(((ver.stdout or "") + (ver.stderr or "")).strip().encode("utf-8"))
    except OSError:
        pass
    for path in files:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def bend_exe():
    found = shutil.which("bend")
    if found:
        return found
    home = Path.home() / ".bend" / "bin" / "bend"
    if home.exists():
        return str(home)
    return "bend"


def ensure_binary(root=None, dest=None, stamp_name="scale_run.sha"):
    root = Path(root) if root is not None else ROOT
    dest = Path(dest) if dest is not None else DEV_BIN
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = OUT_DIR / stamp_name
    digest = hash_sources(root)
    src = root / "bench" / "scale_run.bend"
    if dest.exists() and stamp.exists() and stamp.read_text(encoding="utf-8").strip() == digest:
        return dest
    proc = subprocess.run(
        [bend_exe(), str(src), "-o", str(dest)],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not dest.exists():
        raise RuntimeError(f"bend -o failed\n{proc.stderr[-800:]}")
    stamp.write_text(digest + "\n", encoding="utf-8")
    return dest


def git_run(args, cwd=None, check=False):
    return subprocess.run(
        ["git", *args],
        cwd=cwd or ROOT,
        capture_output=True,
        text=True,
        check=check,
    )


def resolve_commit(spec):
    if not spec:
        return None
    proc = git_run(["rev-parse", "--verify", f"{spec}^{{commit}}"])
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def fetch_commit(spec):
    git_run(["fetch", "--no-tags", "origin", spec])
    return resolve_commit(spec) or resolve_commit("FETCH_HEAD")


def resolve_reference_sha(explicit=None):
    """Unmodified reference commit for the same-run comparison.

    pull_request: github.event.pull_request.base.sha (CI sets SCALING_REFERENCE_SHA).
    push: HEAD^ (CI sets SCALING_REFERENCE_SHA to that parent).
    Local: --reference-sha, else SCALING_REFERENCE_SHA, else origin/main, else HEAD^.
    """
    if explicit:
        sha = resolve_commit(explicit) or fetch_commit(explicit)
        if not sha:
            raise RuntimeError(f"reference commit not found: {explicit}")
        return sha
    env = (os.environ.get("SCALING_REFERENCE_SHA") or "").strip()
    if env and set(env) != {"0"}:
        sha = resolve_commit(env) or fetch_commit(env)
        if not sha:
            raise RuntimeError(f"SCALING_REFERENCE_SHA not found: {env}")
        return sha
    sha = resolve_commit("origin/main")
    if sha:
        return sha
    sha = resolve_commit("HEAD^")
    if sha:
        return sha
    raise RuntimeError("no reference commit (need origin/main or HEAD^)")


def ensure_reference_tree(sha):
    """One detached worktree of the reference commit. Reused if the SHA matches."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    marker = REF_TREE / ".ref-sha"
    if REF_TREE.exists() and marker.exists() and marker.read_text(encoding="utf-8").strip() == sha:
        return REF_TREE
    git_run(["worktree", "remove", "--force", str(REF_TREE)])
    if REF_TREE.exists():
        shutil.rmtree(REF_TREE)
    git_run(["worktree", "prune"])
    proc = git_run(["worktree", "add", "--detach", str(REF_TREE), sha])
    if proc.returncode != 0:
        raise RuntimeError(f"git worktree add failed for {sha}\n{proc.stderr[-800:]}")
    marker.write_text(sha + "\n", encoding="utf-8")
    return REF_TREE


def ensure_reference_binary(sha):
    tree = ensure_reference_tree(sha)
    return ensure_binary(root=tree, dest=REF_BIN, stamp_name="scale_run-ref.sha")


def measure_same_run_pair(cand_bin, ref_bin, config, cache):
    """Interleave candidate and reference at the gate's N so both see the same VM."""
    fast = workload_by_id(config, "dtlz2-time")
    cell = SAME_RUN_CELL
    gens = int(fast.get("gens") or 0)
    key = ("fast", cell, gens, 0)
    warmup = int(config["warmup_runs"])
    repeats = int(config["measured_runs"])
    for _ in range(warmup):
        run_once(cand_bin, cell, "fast", gens, 0)
        run_once(ref_bin, cell, "fast", gens, 0)
    cand_samples = []
    ref_samples = []
    for _ in range(repeats):
        cand_samples.append(run_once(cand_bin, cell, "fast", gens, 0))
        ref_samples.append(run_once(ref_bin, cell, "fast", gens, 0))
    cache[key] = cand_samples
    return {
        "cell": cell,
        "candidate": cand_samples,
        "reference": ref_samples,
    }


def same_run_limit():
    return 1.0 + SAME_RUN_R


def same_run_ratio(candidate_median, reference_median):
    if reference_median <= 0.0:
        raise ValueError("reference median")
    return float(candidate_median) / float(reference_median)


def same_run_status(candidate_median, reference_median):
    """pass when the ratio is at or under 1+R. fail when it is over."""
    ratio = same_run_ratio(candidate_median, reference_median)
    if ratio > same_run_limit() + 1e-9:
        return "fail", ratio
    return "pass", ratio


def run_workload(binary, workload, config, cache):
    cells = []
    for cell in workload["cells"]:
        samples = measure_cell(binary, workload, cell, config, cache)
        cells.append((cell, samples))
    return {"id": workload["id"], "cells": cells}


def absolute_limit(workload, baseline, machine):
    """Numeric RSS absolute limit, or None if the check cannot run.

    Time and wall no longer use this path. Their pass/fail check is the
    same-run ratio against the reference build. RSS still reads the
    committed row: it does not move with the clock.
    """
    if workload["role"] not in ("measure", "uniform"):
        return None
    if workload.get("metric") != "rss":
        return None
    if not baseline or not baseline.get("recorded"):
        return None
    base_refs = baseline.get("references") or {}
    key = workload.get("baseline_of") or workload["id"]
    if key not in base_refs:
        return None
    base = base_refs[key]
    median = float(base["median"])
    margin = float(base["margin"])
    return median * (1.0 + margin)


def reference_point(measured, cell_id):
    for cell, samples in measured["cells"]:
        if cell == cell_id:
            return cell, samples
    raise KeyError(cell_id)


def summarize_workload(measured, workload, config, baseline, machine, same_run=None):
    """One workload's verdicts. Does not decide the process exit."""
    result = {"id": workload["id"], "role": workload["role"], "metric": workload["metric"]}
    if workload.get("fit", True) and workload["role"] != "record":
        points = series_from_cells(measured["cells"], workload["metric"], workload["x"])
        result["points"] = points
        xs = [p["x"] for p in points]
        result["span"] = max(xs) / min(xs)
        if len(points) < int(config["min_fit_points"]) or not span_ok(xs, config):
            result["fit_status"] = "inconclusive"
            result["fit_reason"] = "span or point count"
        elif any(p["median"] <= 0.0 for p in points):
            result["fit_status"] = "inconclusive"
            result["fit_reason"] = "non-positive median"
        else:
            fit = fit_points(points)
            status, allowed = classify_fit(fit, workload, config)
            result["fit"] = {k: fit[k] for k in ("slope", "low", "high", "r2", "se", "df", "endpoint_ratio")}
            result["fit_status"] = status
            result["allowed"] = allowed
            base_fit = None
            if baseline and baseline.get("recorded"):
                base_fit = (baseline.get("fits") or {}).get(workload["id"])
            result["legacy"] = legacy_point_failures(fit, workload, base_fit)
            result.update(ratio_check_fields(workload, fit, baseline))
    ref = workload.get("reference")
    if ref:
        _, samples = reference_point(measured, ref)
        values = [metric_of(s, workload["metric"]) for s in samples]
        result["reference"] = {
            "cell": ref,
            "median": median(values),
            "samples": values,
            "cv": coefficient_of_variation(values),
        }
        metric = workload.get("metric")
        if metric in ("time", "wall"):
            result["same_run"] = same_run_fields(result["reference"], workload, same_run)
        else:
            result["absolute"] = absolute_status(result["reference"], workload, baseline, machine)
    return result


def same_run_fields(candidate_ref, workload, same_run):
    """Candidate median / same-job reference median at the gate's N."""
    out = {
        "cell": SAME_RUN_CELL,
        "candidate_median": candidate_ref.get("median"),
        "R": SAME_RUN_R,
        "limit": same_run_limit(),
    }
    if not same_run or not same_run.get("reference"):
        out["status"] = "missing-reference"
        return out
    metric = workload.get("metric") or "time"
    ref_values = [metric_of(s, metric) for s in same_run["reference"]]
    ref_median = median(ref_values)
    cand_median = float(candidate_ref["median"])
    status, ratio = same_run_status(cand_median, ref_median)
    out.update(
        {
            "reference_median": ref_median,
            "reference_samples": ref_values,
            "ratio": ratio,
            "status": status,
        }
    )
    return out


def absolute_status(reference, workload, baseline, machine):
    """Compare one RSS reference median.

    Time and wall used to be per CPU model. Those rows stay in
    bench/baseline.json as history; they are not the pass/fail time gate.
    RSS is compared on every model: it does not move with the clock.
    """
    if workload["role"] not in ("measure", "uniform"):
        return "n/a"
    if workload.get("metric") in ("time", "wall"):
        return "n/a"
    if not baseline or not baseline.get("recorded"):
        return "skipped-no-baseline"
    base_refs = baseline.get("references") or {}
    key = workload.get("baseline_of") or workload["id"]
    if key not in base_refs:
        return "skipped-no-baseline"
    reference["cpu"] = machine.get("cpu_model")
    limit = absolute_limit(workload, baseline, machine)
    if limit is None:
        return "skipped-no-baseline"
    reference["limit"] = limit
    if reference["median"] > limit + 1e-9:
        return "fail"
    return "pass"


def ratio_ceiling_of(baseline, key):
    if not baseline or not baseline.get("recorded"):
        return None
    ref = (baseline.get("references") or {}).get(key) or {}
    if "ratio_ceiling" not in ref:
        return None
    return float(ref["ratio_ceiling"])


def ratio_check_fields(workload, fit, baseline):
    """Endpoint-ratio ceiling.

    On the runner the time slope intervals meet: the algorithm's upper bound
    and the N² loop's lower bound both sit on 1.99. The slope check cannot
    both accept the algorithm and reject that loop. The endpoint ratio can.
    The ceiling is the confirmation sweep's ratio times one measured margin.
    """
    catch = workload.get("catch")
    flagged = bool(workload.get("ratio_ceiling")) or catch == "endpoint-ratio"
    if not flagged or fit is None:
        return {}
    key = workload.get("ratio_from") or workload["id"]
    ceiling = ratio_ceiling_of(baseline, key)
    out = {"catch": catch or "measure"}
    if ceiling is None:
        out["ratio_check"] = "skipped-no-baseline"
        return out
    out["ratio_ceiling"] = ceiling
    ratio = float(fit["endpoint_ratio"])
    out["ratio_check"] = "fail" if ratio > ceiling + 1e-9 else "pass"
    return out


def endpoint_ratio_stats(summary):
    points = summary["points"]
    lo, hi = points[0], points[-1]
    return hi["median"] / lo["median"], math.hypot(lo["cv"], hi["cv"])


def ratio_ceiling_from_sweeps(summary_a, summary_b):
    """Same margin formula as the absolute check, applied to the endpoint ratios.

    CV of a ratio is the root-sum-square of the two end-point sample CVs.
    The larger of the two sweeps is kept. The ceiling multiplies the
    confirmation sweep's ratio.
    """
    ratio_a, cv_a = endpoint_ratio_stats(summary_a)
    ratio_b, cv_b = endpoint_ratio_stats(summary_b)
    cv = max(cv_a, cv_b)
    need = margin_need(cv, ratio_a, ratio_b)
    margin = round_up_milli(need)
    return {
        "endpoint_ratio": ratio_b,
        "other_endpoint_ratio": ratio_a,
        "endpoint_cv": cv,
        "ratio_margin_need": need,
        "ratio_margin": margin,
        "ratio_ceiling": ratio_b * (1.0 + margin),
    }


def control_caught(summary):
    """A slope control is caught when its fit is worse.

    The N² time loop is caught when its endpoint ratio clears the ceiling.
    Its slope interval meets the algorithm's, so `worse` is not the check.
    """
    if summary.get("catch") == "endpoint-ratio":
        return summary.get("ratio_check") == "fail"
    return summary.get("fit_status") == "worse"


def uniform_caught(summary):
    """A uniform slowdown must miss the slope and trip the same-run ratio."""
    same = summary.get("same_run") or {}
    return summary.get("fit_status") == "within" and same.get("status") == "fail"


def measure_ok(summary):
    if summary["role"] != "measure":
        return True
    fit_ok = summary.get("fit_status") in (None, "within", "skipped")
    legacy_ok = not summary.get("legacy")
    ratio_ok = summary.get("ratio_check") in (None, "pass", "skipped-no-baseline")
    if summary.get("metric") in ("time", "wall"):
        same = (summary.get("same_run") or {}).get("status")
        speed_ok = same in (None, "pass")
        return fit_ok and legacy_ok and ratio_ok and speed_ok
    absolute = summary.get("absolute")
    abs_ok = absolute in (None, "n/a", "pass")
    return fit_ok and legacy_ok and ratio_ok and abs_ok


def decide(summaries):
    """Exit 0 when every measure passes and every control is caught the intended way.

    Exit 2 when the only miss is a missing baseline (absolute skipped).
    Exit 1 when a measure fails or a control is not caught by its named check.
    """
    missing_baseline = False
    problems = []
    for s in summaries:
        role = s["role"]
        if role == "record":
            continue
        if role == "measure":
            fit_only_ok = s.get("fit_status") in (None, "within", "skipped") and not s.get("legacy") and s.get("ratio_check") in (
                None,
                "pass",
                "skipped-no-baseline",
            )
            same = (s.get("same_run") or {}).get("status")
            if same == "missing-reference":
                problems.append(f"{s['id']}:same-run:missing-reference")
            elif s.get("absolute") == "skipped-no-baseline" and fit_only_ok:
                missing_baseline = True
                problems.append(f"{s['id']}:absolute:skipped-no-baseline")
            elif not measure_ok(s):
                problems.append(f"{s['id']}:fail")
        elif role == "control":
            if s.get("catch") == "endpoint-ratio" and s.get("ratio_check") == "skipped-no-baseline":
                missing_baseline = True
                problems.append(f"{s['id']}:endpoint-ratio:skipped-no-baseline")
            elif not control_caught(s):
                kind = "endpoint-ratio:not-over" if s.get("catch") == "endpoint-ratio" else f"{s['metric']}:not-worse"
                problems.append(f"{s['id']}:{kind}")
        elif role == "uniform":
            if s.get("fit_status") != "within":
                problems.append(f"{s['id']}:time:not-within")
            same = (s.get("same_run") or {}).get("status")
            if same == "missing-reference":
                problems.append(f"{s['id']}:same-run:missing-reference")
            elif same != "fail":
                problems.append(f"{s['id']}:same-run:not-fail")
    real = [p for p in problems if "skipped-no-baseline" not in p]
    if real:
        return 1, problems
    if missing_baseline:
        return 2, problems
    return 0, problems


def margin_from_sweeps(ref_a, ref_b):
    cv = max(ref_a["cv"], ref_b["cv"])
    need = margin_need(cv, ref_a["median"], ref_b["median"])
    return {"cv": cv, "need": need, "margin": round_up_milli(need)}


def mean_ci95(values):
    """Two-sided 95% CI of the mean. df = n - 1. Same t table as the slope fit."""
    n = len(values)
    if n < 2:
        raise ValueError("need at least 2")
    mean = statistics.fmean(values)
    sd = sample_stdev(values)
    df = n - 1
    half = student_t_975(df) * sd / math.sqrt(n)
    return {
        "n": n,
        "df": df,
        "mean": mean,
        "sd": sd,
        "low": mean - half,
        "high": mean + half,
    }


def derive_cpu_row(run_medians, within_cvs, run_ids, logical_cpus):
    """One CPU row from at least five separate VMs.

    Each median is already the median of five fresh processes. The committed
    median is the median of those VM medians. The margin is the published
    formula: the larger within-run sample CV, and the widest pair of VM
    medians. The 95% CI of the mean is recorded beside that margin. It is
    not the limit.
    """
    if len(run_medians) < 5:
        raise ValueError("need at least 5 separate runs")
    if not (len(run_medians) == len(within_cvs) == len(run_ids)):
        raise ValueError("length")
    triples = sorted(
        (
            (str(run_id), float(med), float(cv))
            for run_id, med, cv in zip(run_ids, run_medians, within_cvs)
        ),
        key=lambda item: item[0],
    )
    ids = [item[0] for item in triples]
    medians = [item[1] for item in triples]
    cvs = [item[2] for item in triples]
    cv = max(cvs)
    lo, hi = min(medians), max(medians)
    need = margin_need(cv, lo, hi)
    return {
        "logical_cpus": int(logical_cpus),
        "median": median(medians),
        "samples": medians,
        "cv": coefficient_of_variation(medians),
        "within_cv": cv,
        "runs": ids,
        "run_medians": medians,
        "within_cvs": cvs,
        "ci95": mean_ci95(medians),
        "margin_need": need,
        "margin": round_up_milli(need),
    }


def apply_config_overrides(config, args):
    if args.warmup is not None:
        config["warmup_runs"] = args.warmup
    if args.repeats is not None:
        config["measured_runs"] = args.repeats
    return config


def select_workloads(config, only):
    if not only:
        return config["workloads"]
    wanted = set(only)
    return [w for w in config["workloads"] if w["id"] in wanted]


def run_sweep(binary, workloads, config, cache=None):
    if cache is None:
        cache = {}
    return [run_workload(binary, w, config, cache) for w in workloads]


def tool_versions():
    bend = bend_exe()
    try:
        out = subprocess.run([bend, "version"], capture_output=True, text=True, timeout=30)
        bend_v = (out.stdout or out.stderr).strip().splitlines()
        bend_v = bend_v[-1] if bend_v else "unknown"
    except (OSError, subprocess.TimeoutExpired):
        bend_v = "unknown"
    return {"bend": bend_v, "python": platform.python_version()}


def build_draft(config, sweep_a, sweep_b, machine):
    """Baseline body from two sweeps. The confirmation sweep's medians are stored."""
    references = {}
    fits = {}
    by_id_b = {m["id"]: m for m in sweep_b}
    by_id_a = {m["id"]: m for m in sweep_a}
    for workload in config["workloads"]:
        if workload["role"] != "measure":
            continue
        if "reference" not in workload:
            continue
        summary_a = summarize_workload(by_id_a[workload["id"]], workload, config, None, machine)
        summary_b = summarize_workload(by_id_b[workload["id"]], workload, config, None, machine)
        margin = margin_from_sweeps(summary_a["reference"], summary_b["reference"])
        ref = summary_b["reference"]
        references[workload["id"]] = {
            "cell": ref["cell"],
            "metric": workload["metric"],
            "median": ref["median"],
            "samples": ref["samples"],
            "cv": ref["cv"],
            "other_median": summary_a["reference"]["median"],
            "other_cv": summary_a["reference"]["cv"],
            "margin": margin["margin"],
            "margin_need": margin["need"],
        }
        if "fit" in summary_b:
            fits[workload["id"]] = summary_b["fit"]
        if workload.get("ratio_ceiling"):
            references[workload["id"]].update(ratio_ceiling_from_sweeps(summary_a, summary_b))
    return {
        "schema": 2,
        "recorded": True,
        "machine": machine,
        "references": references,
        "fits": fits,
        "source_hash": hash_sources(),
        "tools": tool_versions(),
    }


def format_report(summaries, code, problems):
    lines = [f"verdict={'pass' if code == 0 else 'fail'}", f"exit={code}"]
    for s in summaries:
        if s["role"] == "record":
            line = f"{s['id']} record"
            if "reference" in s:
                line += f" ref={s['reference']['median']:.4g}"
            lines.append(line)
            continue
        fit = s.get("fit")
        if fit:
            lines.append(
                f"{s['id']} {s['metric']} {s['fit_status']} "
                f"slope={fit['slope']:.4f} low={fit['low']:.4f} high={fit['high']:.4f} "
                f"allowed={s['allowed']:.4f} r2={fit['r2']:.4f} "
                f"ratio={fit['endpoint_ratio']:.4f}"
            )
        elif "fit_status" in s:
            lines.append(f"{s['id']} {s['metric']} {s['fit_status']}")
        if s.get("legacy"):
            lines.append(f"{s['id']} legacy {','.join(s['legacy'])}")
        if s.get("ratio_check"):
            ceiling = s.get("ratio_ceiling")
            extra = f" ceiling={ceiling:.4f}" if ceiling is not None else ""
            lines.append(f"{s['id']} ratio {s['ratio_check']}{extra}")
        if "same_run" in s:
            same = s["same_run"]
            cand = same.get("candidate_median")
            ref_med = same.get("reference_median")
            ratio = same.get("ratio")
            cand_bit = f"{cand:.4g}" if isinstance(cand, (int, float)) else "none"
            ref_bit = f"{ref_med:.4g}" if isinstance(ref_med, (int, float)) else "none"
            ratio_bit = f"{ratio:.4f}" if isinstance(ratio, (int, float)) else "none"
            lines.append(
                f"{s['id']} same-run {same.get('status')} "
                f"candidate={cand_bit} reference={ref_bit} "
                f"ratio={ratio_bit} R={SAME_RUN_R:.2f}"
            )
        if "absolute" in s:
            ref = s.get("reference") or {}
            limit = ref.get("limit")
            limit_bit = f" limit={limit:.4f}" if isinstance(limit, (int, float)) else ""
            cpu = ref.get("cpu") or ""
            cpu_bit = f" cpu={cpu}" if cpu else ""
            lines.append(
                f"{s['id']} absolute {s['absolute']} "
                f"median={ref.get('median', float('nan')):.4g}{limit_bit}{cpu_bit}"
            )
    if problems:
        lines.append("problems: " + "; ".join(problems))
    return "\n".join(lines) + "\n"


def attach_raw(summaries, measured):
    by_id = {m["id"]: m for m in measured}
    for s in summaries:
        raw = by_id.get(s["id"])
        if raw:
            s["cells_raw"] = [
                (
                    cell,
                    [
                        {
                            "algo_ms": sample["algo_ms"],
                            "wall_s": sample["wall_s"],
                            "rss_kb": sample["rss_kb"],
                            "pop": sample["pop"],
                            "ref_points": sample["ref_points"],
                        }
                        for sample in samples
                    ],
                )
                for cell, samples in raw["cells"]
            ]
    return summaries


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--sweeps", type=int, default=1)
    parser.add_argument("--warmup", type=int)
    parser.add_argument("--repeats", type=int)
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--draft", type=Path)
    parser.add_argument("--report", type=Path, default=OUT_DIR / "report.json")
    parser.add_argument("--baseline", type=Path, default=BASELINE_PATH)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--reference-sha")
    args = parser.parse_args(argv)
    if not args.run:
        parser.error("pass --run")
    config = apply_config_overrides(load_config(args.config), args)
    workloads = select_workloads(config, args.only)
    if args.sweeps < 1:
        parser.error("--sweeps must be >= 1")
    binary = ensure_binary()
    ref_sha = resolve_reference_sha(args.reference_sha)
    ref_bin = ensure_reference_binary(ref_sha)
    machine = machine_info()
    baseline = None
    if args.baseline.exists():
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    measure = [w for w in workloads if w["role"] == "measure"]
    cache = {}
    same_run = measure_same_run_pair(binary, ref_bin, config, cache)
    sys.stdout.write(
        f"reference sha={ref_sha} cell={SAME_RUN_CELL} R={SAME_RUN_R:.2f}\n"
    )
    sweep_a = run_sweep(binary, workloads, config, cache)
    sweep_b = run_sweep(binary, measure, config) if args.sweeps >= 2 else None
    by_id = {m["id"]: m for m in sweep_a}
    summaries = [
        summarize_workload(by_id[w["id"]], w, config, baseline, machine, same_run)
        for w in workloads
    ]
    attach_raw(summaries, sweep_a)
    if sweep_b is not None:
        by_b = {m["id"]: m for m in sweep_b}
        for w in measure:
            extra = summarize_workload(by_b[w["id"]], w, config, baseline, machine, same_run)
            extra["sweep"] = "confirm"
            summaries.append(extra)
    code, problems = decide([s for s in summaries if s.get("sweep") != "confirm"])
    # A confirmation sweep that fails its own checks fails the run too.
    if sweep_b is not None:
        code_b, problems_b = decide([s for s in summaries if s.get("sweep") == "confirm"])
        if code_b == 1 or (code_b == 2 and code == 0):
            code = code_b
        problems.extend(f"confirm {p}" for p in problems_b)
    draft = None
    if args.draft and sweep_b is not None:
        draft = build_draft(config, sweep_a, sweep_b, machine)
        args.draft.parent.mkdir(parents=True, exist_ok=True)
        args.draft.write_text(json.dumps(draft, indent=2) + "\n", encoding="utf-8")
    report = {
        "exit": code,
        "problems": problems,
        "machine": machine,
        "tools": tool_versions(),
        "source_hash": hash_sources(),
        "reference_sha": ref_sha,
        "same_run_R": SAME_RUN_R,
        "summaries": summaries,
        "draft_written": str(args.draft) if draft else None,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    sys.stdout.write(format_report(summaries, code, problems))
    return code


if __name__ == "__main__":
    sys.exit(main())
