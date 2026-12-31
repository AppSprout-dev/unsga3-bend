# Scaling gate

`bench/scale_gate.py --run` times a native DTLZ2 run and the negative controls, then checks the log-log slope, the endpoint ratio, and a one-sided absolute median. CI runs it as the `scaling` job. It is not part of the required `verify` job and not part of `gates.sh`.

## Sub-features

- `scale-fit`: `python3 bench/test_scale_gate.py` checks the fitter, the margin rounding, and the control rules. No Bend process.
- `scale-run`: `python3 bench/scale_gate.py --run` builds `bench/scale_run.bend` and measures the workloads in `bench/gate.config.json`. Exit 0 means every measure workload passed and every control was caught by the check named in `bench/README.md`.
- `scale-machine`: time and wall absolutes use the `by_cpu` row whose model equals `/proc/cpuinfo` `model name` and whose `logical_cpus` equals this machine. An unlisted model is `skipped-machine` and the process exits 1. RSS absolutes still compare on every model.

## How to get to it (user POV)

- `python3 bench/test_scale_gate.py` (CONTRIBUTING.md "Scaling gate").
- `python3 bench/scale_gate.py --run`.

## Driving it with bend + ab scripts

Preconditions: doctor passes, including clang 14+ and current Bend (`bend update`, never pinned). Exit 0 on `--run` also needs a CPU model that has a row in `bench/baseline.json`. The rows are the six models named in `bench/README.md` (EPYC 7763, EPYC 9V74, EPYC 9V45, Xeon 6975P-C, Xeon 6973P-C, Xeon Platinum 8573C), each stored with `logical_cpus` 4.

- **Fitter.** `python3 bench/test_scale_gate.py`. The log ends with `OK`.
- **Gate.** From the repo root:

  ```bash
  mkdir -p "$EVIDENCE/scaling"
  python3 bench/scale_gate.py --run --report "$EVIDENCE/scaling/report.json"
  ```

  Pass is exit 0. The report's `exit` field is 0 and `problems` is empty. The uniform control's spin is sized from this runner's DTLZ2 reference and the absolute limit for this CPU; see `bench/README.md`.
- **Unlisted CPU.** Exit 1. `problems` names `dtlz2-time:absolute:skipped-machine`, `dtlz2-wall:absolute:skipped-machine`, `dtlz2-r:absolute:skipped-machine`, and `control-uniform:absolute:not-fail`. The uniform spin is only caught when that absolute check runs and fails. The N² time loop is still caught by its endpoint ratio, and the N² allocation is still `worse`. That is the documented failure. Do not edit `bench/baseline.json`, a ceiling, `max_exponent`, or a margin.

## Gotchas

- Each point is the median of 5 fresh processes after one warmup. Samples use `--threads 1`. CI allows 20 minutes. The report belongs under `$EVIDENCE`. `bench/out/` is worktree scratch and goes away with cleanup.
- Do not raise a ceiling, `max_exponent`, or a margin to make a control pass. Do not record a baseline from a dev VM.
- A time or wall `skipped-machine` fails the run even when the slope fits. RSS is compared on every model.
- This gate does not measure IGD.
