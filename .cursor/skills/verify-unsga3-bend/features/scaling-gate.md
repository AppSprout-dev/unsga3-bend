# Scaling gate

`bench/scale_gate.py --run` times a native DTLZ2 run and the negative controls, then checks the log-log slope, the endpoint ratio, a same-run candidate/reference time ratio, and the absolute RSS median. CI runs it as the `scaling` job. It is not part of the required `verify` job and not part of `gates.sh`.

## Sub-features

- `scale-fit`: `python3 bench/test_scale_gate.py` checks the fitter, the margin rounding, the same-run ratio, and the control rules. No Bend process.
- `scale-run`: `python3 bench/scale_gate.py --run` builds `bench/scale_run.bend` for this tree and one unmodified reference commit, then measures the workloads in `bench/gate.config.json`. Exit 0 means every measure workload passed and every control was caught by the check named in `bench/README.md`.
- `scale-same-run`: time and wall at `m3p12n92` pass when candidate median / reference median is at most `1.15`. The reference commit is the PR base SHA on `pull_request`, `HEAD^` on `push`, and `origin/main` (else `HEAD^`) locally. RSS absolutes still compare on every model against `bench/baseline.json`.

## How to get to it (user POV)

- `python3 bench/test_scale_gate.py` (CONTRIBUTING.md "Scaling gate").
- `python3 bench/scale_gate.py --run`.

## Driving it with bend + ab scripts

Preconditions: doctor passes, including clang 14+ and current Bend (`bend update`, never pinned). The reference commit must be reachable (`origin/main` or `--reference-sha`). Exit 0 on `--run` does not need a CPU row in `bench/baseline.json` for the time check. RSS still reads that file.

- **Fitter.** `python3 bench/test_scale_gate.py`. The log ends with `OK`.
- **Gate.** From the repo root:

  ```bash
  mkdir -p "$EVIDENCE/scaling"
  python3 bench/scale_gate.py --run --report "$EVIDENCE/scaling/report.json"
  ```

  Pass is exit 0. The report's `exit` field is 0 and `problems` is empty. The log prints `reference sha=…`, then `same-run` lines with candidate median, reference median, ratio, and `R=0.15`. The uniform control is a fixed 2× spin of the same DTLZ2 work; see `bench/README.md`.
- **Unlisted CPU.** Time and wall no longer fail `skipped-machine`. The same-run ratio runs on every VM. RSS absolutes still compare. The N² time loop is still caught by its endpoint ratio, and the N² allocation is still `worse`. Do not edit `bench/baseline.json`, a ceiling, `max_exponent`, `R`, or a margin.

## Gotchas

- Each point is the median of 5 fresh processes after one warmup. Samples use `--threads 1`. Candidate and reference runs at `m3p12n92` are interleaved. CI allows 20 minutes. The report belongs under `$EVIDENCE`. `bench/out/` is worktree scratch and goes away with cleanup.
- Do not raise a ceiling, `max_exponent`, `R`, or a margin to make a control pass. Do not size a control from a limit. Do not record a baseline from a dev VM.
- A missing reference commit fails the run. RSS is compared on every model against `bench/baseline.json`.
- This gate does not measure IGD.
