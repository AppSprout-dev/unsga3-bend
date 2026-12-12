# Bend 2 performance notes (unsga3-bend)

Measured warm-native phase audit. **Not** an IGD claim and **not** unfinished WIP.

**Protocol:** quality A/B defaults are in [`ab/protocol.py`](../ab/protocol.py) — ZDT2 **gens=250**, ZDT1 100, DTLZ2 150. Any ZDT2 **gens=100** table below is the **early-stress snapshot** (PR #16); see [ZDT2_COLLAPSE.md](ZDT2_COLLAPSE.md). Reproduce: [EQUIVALENCE.md](EQUIVALENCE.md).

Toolchain used for this note: **`bend` 2.0.13** (`bend --version`).
Language text: `bend guide` (621 lines, same as `~/.bend/guide/GUIDE.md`).
Extra: `bend guide shaders`, `bend guide effects`, https://bend-lang.com, https://github.com/bendlang/bend README.

There is **no Bend 2 sampling profiler**. The official README limitations list:

> Error messages are terse; no debugger, profiler, formatter, REPL or LSP.

Phase numbers below are **warm-cache native** wall clocks from `ab/profile_bend_run.py` (`IO.now()` milliseconds; native `io_tick()/1000000` in `~/.bend/bend2/effs/now.c`). Compile time is reported separately as `compile_s` and is **not** part of `run_s`.

`--threads` is a **binary** flag (`./bin --threads N`), not a `bend` compile flag. GPU bangs (`f!(x)`) are unused on this Run path; `--gpu off` is only relevant if a `!` call exists. There is no `-O` switch in `bend --help` / the Tooling section.

## Guide citations (what we checked)

### Parallel form

`bend guide` § Parallelism:

> Bend's parallelism primitive is the parallel call notation:
> `a b = pow2(p) pow2(p) # parallel call`
>
> A parallel call promises the compiler two things: (1) The calls are independent. (2) They run in roughly the same time.
>
> Bend's current scheduler is a contention-free, binary fork-join machine: every task is handed to a core exactly once and never moved afterwards. […] you must keep the workload balanced.
>
> A `!` after a function name marks a parallel call: `pow2!(20n)` hands that call, and every parallel call inside it, to the GPU. When compiled to a native executable, `pow2(20n)` runs in parallel on the CPU, while `pow2!(20n)` runs on the GPU.
>
> The JavaScript target ignores all that and just runs sequentially.

So `a b = f(lo) f(hi)` mid-split is the **documented** (and only) parallel form. It is not “one of several APIs”; there are no threads/locks/kernels to write. Our `Util.map_halves` / `filter_halves` and the association / NDS split walks already use that shape. Removing them without measuring would fight the guide.

`bend guide shaders` (cost model):

> Host: one parallel let per def (a second costs an iteration […]); a 0.3 ms job loses to the pool wake-up; a heavy branch serializes a 16-ring chunk […]: split it.

Independent maps with one fork per def match that. Nested extra parallel lets in one def are what the shader note warns against.

### Native flags

`bend guide` § Tooling:

```
bend file.bend -o file    # compile to a native binary (clang 14+; 19+ with `!`)
./file --threads 8        # run a native binary on 8 CPU threads
./file --gpu off          # run ! calls on the CPU (the GPU is on by default)
./file --gpu 4GB          # cap the GPU's heap at 4GB
```

> A `main` that returns `IO` runs compiled; one that returns a value is normalized by the checker (slow for big work) and printed.

Oracle dumps must use `bend … -o` + the binary. `bend file.bend` on a value-`main` is the checker (slow). Our drivers return `IO(Unit)`, so `bend file.bend` still compiles the IO, but the native `-o` path is the intended warm-cache measurement.

No `-O`, no `HVM_THREADS` (that is Bend 1 / HVM). `--profile-json` from older HVM PRs is **not** in Bend 2.0.13.

### Lists vs arrays

`bend guide` § Arrays: `Array<T>` is a `Type` (one owner), in-place `a[i] <- v`, slot count is a power of two. `a[i]` sugar is `Array<U32>` only.

`bend guide` § Recursion: tail calls compile to loops; the shrinking argument must come first.

`bend guide shaders` § Data / Any scene:

> The list is the one shape a flat loop walks with no stack.
> An `Array` has one owner, so it cannot go down a fork tree: build lists.
>
> A per-ray tree walk fails three ways: a fold over a tree is a non-tail recursion (a frame per node), the lanes of a SIMD group diverge, and a `+` tree pays an atomic per node per pixel.

Official README limitations:

> Strings are linked lists of characters, so text processing is slow.
> Parallelism requires balanced calls.

`List.get` / `List.set` / `List.take` / `List.drop` in Base are cons walks. NDS `dominates_idx` uses `List.get` per compare; mid-split pays `take`/`drop` at each fork. That is the documented list layout, and it is also the layout that can be forked. Arrays would be O(1) index but cannot be shared down the fork tree without cloning.

### Things the docs call slow / unsupported that we do or avoid

| Pattern | Doc | Our tree |
|---------|-----|----------|
| Mid-split `a b = f(lo) f(hi)` | required parallel form | used on eval / associate / NDS candidate split / maps |
| `f!(x)` GPU bang | native CPU vs GPU | unused (divergent NDS/niching is a bad GPU fit per shaders: “divergent work like n-queens stays faster on the CPU”) |
| Checker-normalize a value `main` | “slow for big work” | Run drivers are `IO` |
| `List.get` in a hot index loop | cons walk (Base) | NDS peel walks `Row` cons (no `Individual` get); tournament still indexes |
| `take`/`drop` at every fork | O(n) spine copy | `map_halves` / `split_walk` |
| Generic `Bool.pick` on words | shaders: boxes words | used for F32/Nat picks (not the shader U32 path) |
| Non-tail recursion | shaders: frame per call | NDS `is_dominated` is a sequential OR (intentional: first hit skips); peel is fuel-bounded |
| Mutual recursion | forbidden | avoided |
| `@unsafe` | skips termination | only Das–Dennis index walk in proofs |
| JS target | sequential | not used for A/B |
| String-as-list | “text processing is slow” | CSV emit only |

### Missed Bend 2 features (not used, on purpose or not yet)

1. **`!` GPU** — documented; skipped because NDS/niching is divergent (guide: GPU for uniform numeric work).
2. **`Array`** — documented for in-place numeric tables; cannot ride a fork tree. A host-side array rebuild of the population each generation would be a later experiment, not a silent rewrite.
3. **`~` templates** — `List.map` in Base is a template; our maps are closed top-level `~f` already (`map_halves`).
4. **`IO.now` probes** — shaders “Measuring” uses `IO.now()` between host and bang. That is the path we copied. No other profiler exists.
5. **`--threads N`** — we pass it on the binary; default is CPU count.

## Phase labels

`ab/profile_run.bend` clocks the same public calls as `src/algorithm.bend` `one_gen` / `select_st.big` / `Tour.prepare` (same RNG order → same front).

| Bucket | What is timed |
|--------|----------------|
| `init_pop` | `Algo.init_pop` (once) |
| `evaluate` | `Prob.evaluate_all` (init + each offspring batch) |
| `nds_select` | `NDS.sort` inside survival (`select_st`) |
| `nds_prepare` | `NDS.sort` inside `Tour.prepare` (every generation, including gen 0) |
| `nds_final` | `Algo.nd_front` after the last gen |
| `nds` | sum of the three peels |
| `normalize_*` | `Norm.normalize_nd` on the select pool vs the surviving pop |
| `associate_*` | `Surv.associate` (+ stamp_ranks/stamp_asgs on prepare) |
| `niche` | `fill.wrap.rng` + `size_lock` + `gather` |
| `tournament` | `Tour.select_parents` |
| `offspring_sbx_pm_g12` | `Algo.create_offspring` (SBX, polynomial mutation, and G12 dup-key `try_add` are **interleaved per pair**, so they are one bucket) |

Two NDS peels per generation is real Run behavior (`select_st` then `prepare`), not profiler overhead.

## Measured warm native (this machine)

Host: 4-core Xeon (KVM), clang 18.1.3, Bend **2.0.13**, `--threads 4` (CPU count). Seed=1, `PymooCompatible`. `compile_s` is the first `bend … -o` of that hashed driver; tables below are the **second** invocation (`compile_s` omitted, cache hit). `pct` is of `profile_sum_ms` (`IO.now` buckets), not of Python `run_s`. Do not treat interpreter `bend file.bend` milliseconds as native `run_s`. No IGD / HV is claimed here.

Calibration first (DTLZ2 pop=92 gens=5) so the full oracle sizes were not a blind wait: cold `compile_s=7.818`, warm `run_s=2.391`, `nds=90%`. Linear scale said ~70 s for 150 gens; the full DTLZ2 warm run was 55.948 s.

### DTLZ2 M=3 k=10, partitions=12, pop=92, gens=150, seed=1

- cold: `compile_s=8.470`, first-binary `run_s=63.580` (92 front rows)
- warm: `compile_s` omitted, `run_s=55.948`, `profile_sum_ms=55708`, `profile_wall_ms=55943` (92 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 0 | 0.000 | 0 |
| evaluate | 36 | 0.036 | 0 |
| nds_select | 34529 | 34.529 | 61 |
| nds_prepare | 4662 | 4.662 | 8 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **39191** | **39.191** | **70** |
| normalize_select | 408 | 0.408 | 0 |
| normalize_prepare | 328 | 0.328 | 0 |
| normalize | 736 | 0.736 | 1 |
| associate_select | 891 | 0.891 | 1 |
| associate_prepare | 602 | 0.602 | 1 |
| associate | 1493 | 1.493 | 2 |
| niche | 9536 | 9.536 | 17 |
| tournament | 79 | 0.079 | 0 |
| offspring_sbx_pm_g12 | 4637 | 4.637 | 8 |
| unaccounted | 235 | 0.235 | |

### ZDT1 n=30, partitions=12, pop=52, gens=100, seed=1

- cold: `compile_s=8.053`, first-binary `run_s=11.125` (52 front rows)
- warm: `compile_s` omitted, `run_s=10.964`, `profile_sum_ms=10901`, `profile_wall_ms=10961` (52 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 1 | 0.001 | 0 |
| evaluate | 15 | 0.015 | 0 |
| nds_select | 7444 | 7.444 | 68 |
| nds_prepare | 838 | 0.838 | 7 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **8282** | **8.282** | **75** |
| normalize_select | 81 | 0.081 | 0 |
| normalize_prepare | 69 | 0.069 | 0 |
| normalize | 150 | 0.150 | 1 |
| associate_select | 85 | 0.085 | 0 |
| associate_prepare | 70 | 0.070 | 0 |
| associate | 155 | 0.155 | 1 |
| niche | 371 | 0.371 | 3 |
| tournament | 22 | 0.022 | 0 |
| offspring_sbx_pm_g12 | 1905 | 1.905 | 17 |
| unaccounted | 60 | 0.060 | |

Checked-in smoke (ZDT1 pop=8 gens=3 partitions=4) warm `run_s=0.023`; most buckets are 0–2 ms, so `%` there is quantization, not a ranking.

### Findings (top bottlenecks)

**Hypothesis: NDS rank peel dominates DTLZ2 — confirmed**, not discarded.

1. **`nds` (rank peel)** is the top bucket on both oracles: **70%** DTLZ2, **75%** ZDT1. Almost all of that is `nds_select` (survival on the combined parent+offspring pool: ~184 on DTLZ2, ~104 on ZDT1). `nds_prepare` is the second peel on the surviving pop (`Tour.prepare`): 8% / 7%. `nds_final` is one `nd_front` after the last gen and rounds to 0 ms. Two peels per generation is real `Run` behavior.
2. **DTLZ2 #2 = `niche` (17%)**. Last-front fill grows with gens: calibration gens=5 had niche at 1%; gens=150 is 17%. **DTLZ2 #3 = `offspring_sbx_pm_g12` (8%)**.
3. **ZDT1 #2 = `offspring_sbx_pm_g12` (17%)**; niche is only 3% (2-obj last front is cheaper than 3-obj DTLZ2 crowding). **ZDT1 #3 = `nds_prepare` (7%)** if you split the NDS sum, else niche.

`evaluate` is ~0% — analytic ZDT1 / DTLZ2. `normalize` + `associate` together stay ~3%. `tournament` is a sequential pair walk and is still cheap next to the peels.

Why the peel was expensive on main @ a6ebf2d (guide-backed): `NDS.sort` = `peel` of remaining **indices**; each peel `split_walk`s every leftover candidate; `is_dominated` is a sequential OR so a first hit skips; each compare was `List.get` of a fat `Individual` on a cons list (Base). Mid-split `a b = f(lo) f(hi)` parallelizes candidates, but each fork still paid `take`/`drop` and `List.get` into the shared pop. `bend guide shaders`: an `Array` cannot ride a fork tree.

## After NDS row peel

Same dominance definition. Same mid-split front/leftover **index order**. One sequential pass builds `Row{index, objectives}`; leftover peels reuse those rows. `is_dominated` walks the row list (no `List.get` of `Individual`). Arrays still unused (cannot ride a fork tree). Nested dominate-parallel still unused.

Host for these rows: 4-core Xeon (KVM), clang 18.1.3, Bend **2.0.15**, `--threads 4`, seed=1, `PymooCompatible`. Warm-cache native `ab/profile_bend_run.py` (second invocation; `compile_s` omitted). Fronts vs main @ a6ebf2d seed=1 are **byte-identical** (checked-in smoke, core fixture, oracle ZDT1, oracle DTLZ2). No IGD / HV claimed — the dumps matched, so pymoo was not needed (and is not installed here).

### Headline before (PERF_NOTES main) vs after (this tree)

`pct` is of that run’s `profile_sum_ms`. Niche / offspring **absolute** ms stay in the same band; their % rose because the peel shrank.

| run | | run_s | nds ms (%) | niche ms (%) | offspring ms (%) |
|-----|--|------:|-----------:|-------------:|-----------------:|
| DTLZ2 92×150 | before | 55.948 | 39191 (70%) | 9536 (17%) | 4637 (8%) |
| DTLZ2 92×150 | after | 15.736 | 901 (5%) | 8987 (57%) | 3876 (24%) |
| ZDT1 52×100 | before | 10.964 | 8282 (75%) | 371 (3%) | 1905 (17%) |
| ZDT1 52×100 | after | 2.920 | 270 (9%) | 376 (13%) | 1898 (66%) |

NDS wall ms dropped ~43× on DTLZ2 and ~31× on ZDT1. Warm `run_s` dropped ~3.6× / ~3.8×. New DTLZ2 #1 is `niche`; new ZDT1 #1 is `offspring_sbx_pm_g12`.

### DTLZ2 M=3 k=10, partitions=12, pop=92, gens=150, seed=1 (after)

- warm: `compile_s` omitted, `run_s=15.736`, `profile_sum_ms=15574`, `profile_wall_ms=15732` (92 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 0 | 0.000 | 0 |
| evaluate | 31 | 0.031 | 0 |
| nds_select | 699 | 0.699 | 4 |
| nds_prepare | 202 | 0.202 | 1 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **901** | **0.901** | **5** |
| normalize_select | 298 | 0.298 | 1 |
| normalize_prepare | 205 | 0.205 | 1 |
| normalize | 503 | 0.503 | 3 |
| associate_select | 720 | 0.720 | 4 |
| associate_prepare | 465 | 0.465 | 2 |
| associate | 1185 | 1.185 | 7 |
| niche | 8987 | 8.987 | 57 |
| tournament | 91 | 0.091 | 0 |
| offspring_sbx_pm_g12 | 3876 | 3.876 | 24 |
| unaccounted | 158 | 0.158 | |

### ZDT1 n=30, partitions=12, pop=52, gens=100, seed=1 (after)

- warm: `compile_s` omitted, `run_s=2.920`, `profile_sum_ms=2855`, `profile_wall_ms=2917` (52 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 0 | 0.000 | 0 |
| evaluate | 17 | 0.017 | 0 |
| nds_select | 216 | 0.216 | 7 |
| nds_prepare | 54 | 0.054 | 1 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **270** | **0.270** | **9** |
| normalize_select | 67 | 0.067 | 2 |
| normalize_prepare | 53 | 0.053 | 1 |
| normalize | 120 | 0.120 | 4 |
| associate_select | 81 | 0.081 | 2 |
| associate_prepare | 72 | 0.072 | 2 |
| associate | 153 | 0.153 | 5 |
| niche | 376 | 0.376 | 13 |
| tournament | 21 | 0.021 | 0 |
| offspring_sbx_pm_g12 | 1898 | 1.898 | 66 |
| unaccounted | 62 | 0.062 | |

## After niching / offspring walks

Same pick rules. Same SBX / PM / G12 RNG order. Last-front fill builds `NRow{index, ref, dist}` once and walks that list (no `List.get` of `Assignment` per remaining candidate per pick). SBX and polynomial mutation peel variable lists with the box intervals (no per-index `List.get` / `set_var_at`). G12 is a sequential tail walk; `try_add` hashes once. Tournament / `niche_loop.rng` stay sequential. Arrays still unused (cannot ride a fork tree).

Host for these rows: 4-core Xeon (KVM), clang 18.1.3, Bend **2.0.15**, `--threads 4`, seed=1, `PymooCompatible`. Warm-cache native `ab/profile_bend_run.py` (second invocation; `compile_s` omitted). Fronts vs main @ dc2eccb (#15) seed=1 are **byte-identical** (checked-in smoke, core fixture, oracle ZDT1, oracle DTLZ2, and the profile fronts). Oracle IGD vs C# (seeds 1–15) is recorded in [Oracle A/B vs C#](#oracle-ab-vs-c-this-tree--pr-16) below.

### Headline before (#15 / main @ dc2eccb) vs after (this tree)

`pct` is of that run’s `profile_sum_ms`. NDS **absolute** ms stay in the same band.

| run | | run_s | nds ms (%) | niche ms (%) | offspring ms (%) |
|-----|--|------:|-----------:|-------------:|-----------------:|
| DTLZ2 92×150 | before | 15.736 | 901 (5%) | 8987 (57%) | 3876 (24%) |
| DTLZ2 92×150 | after | 6.779 | 883 (13%) | 2829 (42%) | 1097 (16%) |
| ZDT1 52×100 | before | 2.920 | 270 (9%) | 376 (13%) | 1898 (66%) |
| ZDT1 52×100 | after | 1.238 | 285 (23%) | 62 (5%) | 523 (43%) |

DTLZ2 niche wall ms dropped ~3.2×; offspring ~3.5×. ZDT1 offspring wall ms dropped ~3.6×; niche ~6× (small absolute). Warm `run_s` dropped ~2.3× / ~2.4×. NDS stayed ~0.9 s / ~0.3 s.

### DTLZ2 M=3 k=10, partitions=12, pop=92, gens=150, seed=1 (after niching / offspring)

- warm: `compile_s` omitted, `run_s=6.779`, `profile_sum_ms=6645`, `profile_wall_ms=6776` (92 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 0 | 0.000 | 0 |
| evaluate | 64 | 0.064 | 0 |
| nds_select | 692 | 0.692 | 10 |
| nds_prepare | 191 | 0.191 | 2 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **883** | **0.883** | **13** |
| normalize_select | 301 | 0.301 | 4 |
| normalize_prepare | 172 | 0.172 | 2 |
| normalize | 473 | 0.473 | 7 |
| associate_select | 731 | 0.731 | 11 |
| associate_prepare | 476 | 0.476 | 7 |
| associate | 1207 | 1.207 | 18 |
| niche | 2829 | 2.829 | 42 |
| tournament | 92 | 0.092 | 1 |
| offspring_sbx_pm_g12 | 1097 | 1.097 | 16 |
| unaccounted | 131 | 0.131 | |

### ZDT1 n=30, partitions=12, pop=52, gens=100, seed=1 (after niching / offspring)

- warm: `compile_s` omitted, `run_s=1.238`, `profile_sum_ms=1196`, `profile_wall_ms=1235` (52 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 1 | 0.001 | 0 |
| evaluate | 33 | 0.033 | 2 |
| nds_select | 225 | 0.225 | 18 |
| nds_prepare | 60 | 0.060 | 5 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **285** | **0.285** | **23** |
| normalize_select | 64 | 0.064 | 5 |
| normalize_prepare | 47 | 0.047 | 3 |
| normalize | 111 | 0.111 | 9 |
| associate_select | 89 | 0.089 | 7 |
| associate_prepare | 74 | 0.074 | 6 |
| associate | 163 | 0.163 | 13 |
| niche | 62 | 0.062 | 5 |
| tournament | 18 | 0.018 | 1 |
| offspring_sbx_pm_g12 | 523 | 0.523 | 43 |
| unaccounted | 39 | 0.039 | |

## How to reproduce

```bash
export PATH="$HOME/.bend/bin:$PATH"
export BEND_NO_TELEMETRY=1

# smoke (checked-in driver)
python3 ab/profile_bend_run.py
python3 ab/profile_bend_run.py   # second call is warm (compile_s omitted)

# oracle-sized (generated driver; hash-cached)
python3 ab/profile_bend_run.py --problem dtlz2 --partitions 12 --pop 92 --gens 150 --seed 1 --threads 4
python3 ab/profile_bend_run.py --problem dtlz2 --partitions 12 --pop 92 --gens 150 --seed 1 --threads 4
python3 ab/profile_bend_run.py --problem zdt1 --partitions 12 --pop 52 --gens 100 --seed 1 --threads 4
python3 ab/profile_bend_run.py --problem zdt1 --partitions 12 --pop 52 --gens 100 --seed 1 --threads 4
```

---

## Threads (no-flag vs `--threads N`)

This section is the `--threads` verification + bend2.dev citations. It does **not** replace the phase tables above. Those DTLZ2-150 / ZDT1-100 numbers were warm `--threads 4` runs of `ab/profile_bend_run.py`. This section only re-ran already-built binaries (smoke, a `/tmp` `pow2(26n)`, ZDT1 pop=20 gens=5, and the cached DTLZ2 pop=92 gens=5 calibration binary). No second 150-gen DTLZ2 compile.

Host for these rows: **4-core Xeon (KVM)**, `nproc=4`, `getconf _NPROCESSORS_ONLN=4`, affinity `0-3`, no cgroup `cpu.max` quota. Bend **2.0.13**. The binary does **not** print the chosen worker count on a normal run; `--help` and `/proc/<pid>/status` `Threads:` are the observables.

### What the docs say (Bend 2, not HVM2)

`bend guide` § Tooling (also `~/.bend/guide/GUIDE.md`):

```
./file --threads 8        # run a native binary on 8 CPU threads
./file --gpu off          # run ! calls on the CPU (the GPU is on by default)
./file --gpu 4GB          # cap the GPU's heap at 4GB
```

https://bend2.dev/learn/parallelism/ (updated 2026-09-17, compiler `e6676b0`):

> The native fork/join scheduler assigns these calls to CPU threads. Keep their workloads roughly equal: the scheduler does not move a slow branch to idle workers.

> Bend's native compilation example uses `bend file.bend -o file`, followed by running the executable. Run `./file --threads 8` to use eight CPU threads. […] Use `pow2!(12n)` and `./file --gpu 1GB` to send that call and its nested parallel calls to the GPU.

https://bend2.dev/learn/measuring-speedup/ (same date / revision):

> Measure Bend speedup by running the same native program on one CPU thread and several threads, checking that both produce the same result. Divide the one-thread time by the parallel time […]

```
bend main.bend -o main
./main --threads 1 --gpu off
./main --threads 16 --gpu off
```

https://bend2.dev/learn/gpu/: `./pow2 --gpu 1GB` after `bend pow2.bend -o pow2`; bangs (`f!(x)`) are unused on this Run path. https://bend2.dev/learn/concurrency/: `IO.fork` / `IO.join` is the event-loop path; “Parallel pure calls use the separate fork notation shown in parallelism.” There is no HVM2 `--profile-json` on Bend 2.0.13 (`bend --help` / native `--help`).

The native binary’s own `--help` (emitted C, Bend 2.0.13):

```
--threads N       worker threads, 1 to 128 (default: the CPU count)
```

That default is real. `bend file.bend -o file.c` shows `thr` starting at `0`, then:

```
Corpus H = corpus_setup(dev, thr > 0 ? thr : cpu_count(), mem);
```

`cpu_count()` is `sysconf(_SC_NPROCESSORS_ONLN)`, then `sched_getaffinity` `CPU_COUNT`, then a cgroup quota ceiling (`/sys/fs/cgroup/cpu.max` or the v1 `cfs_quota_us` / `cfs_period_us` pair). `pool_size` is clamped to `[1, CUBE_T]` with `CUBE_T = 128`. Omitting `--threads` is therefore **not** “one thread” and **not** a Python `nproc()` inject — it is Bend’s `cpu_count()`. On this host that equals `nproc` (4). `--threads 4` and `--threads $(nproc)` are the same request here.

`ab/dump_bend_run.py --threads` defaults to `None` and **omits** the flag, which is the correct way to get that Bend default. The previous help line (“Bend default: CPU count”) was right about the binary and easy to misread as “the Python flag defaults to `nproc` and we pass it.” The help now says omit-means-`cpu_count()`.

### `/proc` thread count (max `Threads:` while the child lived)

`/proc` counts the main thread plus worker pthreads. `--threads 1` takes the solo `work_loop` path and stays at 1. When the pool opens, observed max is **1 + N**.

| `--threads` | smoke ZDT1 (pop=8 gens=3) | `pow2(26n)` | ZDT1 pop=20 gens=5 | DTLZ2 pop=92 gens=5 |
|-------------|--------------------------:|------------:|-------------------:|--------------------:|
| omit (Bend default) | 1 (exits before the pool is visible) | **5** | **5** | **5** |
| `1` | 1 | **1** | **1** | **1** |
| `2` | 3 | **3** | **3** | **3** |
| `4` (`$(nproc)`) | 1 (too short) | **5** | **5** | **5** |

omit ≡ `--threads 4` ≡ `--threads $(nproc)` on this machine whenever the fork/join pool actually starts.

### Warm `run_s` (quiet host; median of 3 after one discarded warm)

`pow2(26n)` is the balanced tree the guide / bend2.dev page use. Same checksum (`2^26 = 67108864`) at every thread count.

| `--threads` | `pow2(26n)` median `run_s` | vs `--threads 1` | ZDT1 smoke median `run_s` | ZDT1 pop=20 gens=5 | DTLZ2 pop=92 gens=5 median `profile_wall_ms` |
|-------------|---------------------------:|-----------------:|--------------------------:|-------------------:|---------------------------------------------:|
| omit | 0.061 | 3.7× | 0.006 | 0.032 | 2412 |
| `1` | 0.226 | 1.0× | 0.004 | 0.030 | **1726** |
| `2` | 0.124 | 1.8× | 0.005 | 0.033 | 2917 |
| `4` | 0.061 | 3.7× | 0.005 | 0.032 | 4299 (spread 2978 / 4323 / 4299) |

`pow2` scales almost linearly to four cores, matching https://bend2.dev/learn/measuring-speedup/ (“divide the one-thread time by the parallel time”). Smoke and the 20×5 ZDT1 Run are too small: all ~4–33 ms, `--threads 1` is equal or slightly faster (guide shaders: “a 0.3 ms job loses to the pool wake-up”).

The cached DTLZ2 gens=5 binary is NDS-heavy (sibling calibration: `nds=90%`). On a quiet host, **`--threads 1` was faster than omit / 4** (1.73 s vs 2.41 s vs a noisy 3.0–4.3 s). That is not a claim about the 150-gen oracle table above, which was measured at `--threads 4` and was not re-run here. It is consistent with the guide: the scheduler does not steal; inner `is_dominated` is a sequential OR; each mid-split still pays `take`/`drop` + `List.get`. More workers are not automatically better for this peel.

GPU: no `!` on the Run path, so `./file --gpu 1GB` does not move Unsga3 work. `--gpu off` only matters if a bang exists.

---

## Oracle A/B vs C# (this tree / PR #16)

Honest dumps on this host. **No invented IGD.** Every cell is `ab/dump_bend_run.py --native` + `ab/dump_csharp_run.py` + `ab/igd_vs_pymoo.py` on the written CSVs.

| Knob | Value |
|------|--------|
| Protocol | [ab/README.md](../ab/README.md) / C# `docs/EQUIVALENCE.md` |
| Tournament | `PymooCompatible` |
| ZDT1 | n=30, partitions=12, pop=52, gens=100 |
| ZDT2 (this #16 table) | n=30, partitions=12, pop=52, **gens=100** early-stress snapshot |
| DTLZ2 | M=3 k=10, partitions=12, pop=92, gens=150 |
| Seeds | 1–15 |
| Bend | 2.0.15, this tree `29cff2d`, `--threads` omitted (`cpu_count()` = 4) |
| C# | [AppSprout-dev/Unsga3](https://github.com/AppSprout-dev/Unsga3) `f99fdac`, `OracleCompare` Release / net10.0 |
| IGD | pymoo **0.6.2** `IGD`; ZDT analytic PF `--pf-points 500`; DTLZ2 `pf_source=pymoo-das-dennis` `--partitions 12` (`pf_rows=91`) |
| Host | 4-core Xeon (KVM), clang 18.1.3 |

`compile_s` (cold once, first ZDT1 seed=1 native miss): **5.098**. Each later seed rewrites the generated driver (seed is in the source hash) so those compiles are not `run_s`. Bend **`run_s`** is the native binary only. **C# wall_s** is the prebuilt `OracleCompare` binary (same flags). `dump_csharp_run.py` / `dotnet run` wall is ~1.4–1.9 s and is mostly host startup; it is not used as C# wall below.

Seed=1 objective rows vs main @ **dc2eccb** (worktree dumps, same `dump_bend_run.py --native` path) are **byte-identical**: ZDT1 52/52, ZDT2 33/33, DTLZ2 92/92.

C# DTLZ2 IGD on seeds 1–5 matches the published C# `docs/ORACLE-RESULTS.md` PymooCompatible table (0.00403 / 0.00567 / 0.00513 / 0.00478 / 0.00466). That is a yardstick check, not a copied Bend number.

**Collapse** (ZDT only, observational): `front_rows ≤ 10` and `IGD ≥ 0.3`. DTLZ2 had none.

### Summary

| Problem | n | median Bend IGD | median C# IGD | Bend ≤ C# IGD | Bend collapses | C# collapses | median Bend `run_s` | median C# wall_s |
|---------|--:|----------------:|--------------:|--------------:|---------------:|-------------:|--------------------:|-----------------:|
| ZDT1 | 5 | 0.083329 | 0.101950 | 4/5 | 0 | 0 | 0.759 | 0.234 |
| ZDT1 | 15 | 0.071475 | 0.082152 | 9/15 | 0 | 0 | 0.761 | 0.235 |
| ZDT2 | 5 | 0.549664 | 0.543600 | 2/5 | 3 | 3 | 1.087 | 0.222 |
| ZDT2 | 15 | 0.528767 | 0.472835 | 5/15 | 10 | 8 | 1.099 | 0.222 |
| DTLZ2 | 5 | 0.004250 | 0.004777 | 4/5 | 0 | 0 | 5.605 | 0.660 |
| DTLZ2 | 15 | 0.004243 | 0.004512 | 10/15 | 0 | 0 | 5.592 | 0.646 |

Overall Bend ≤ C# IGD: **24/45**. ZDT2 collapses on **both** sides (known remaining RNG / last-front issue; not a #16 regression — seed=1 matches main). DTLZ2 stays in the published C# band (~0.0036–0.0057). ZDT1 is stable (48–52 ND points).

### ZDT1 (p=12, pop=52, gens=100)

| seed | Bend IGD | C# IGD | Bend run_s | C# wall_s | Bend n | C# n |
|-----:|---------:|-------:|-----------:|----------:|-------:|-----:|
| 1 | 0.061603 | 0.097733 | 0.764 | 0.240 | 52 | 52 |
| 2 | 0.062526 | 0.156085 | 0.793 | 0.229 | 52 | 52 |
| 3 | 0.114314 | 0.074783 | 0.759 | 0.234 | 52 | 52 |
| 4 | 0.084756 | 0.130272 | 0.756 | 0.232 | 52 | 41 |
| 5 | 0.083329 | 0.101950 | 0.752 | 0.241 | 52 | 52 |
| 6 | 0.045916 | 0.082152 | 0.756 | 0.235 | 52 | 52 |
| 7 | 0.060659 | 0.060123 | 0.757 | 0.234 | 52 | 52 |
| 8 | 0.082262 | 0.112883 | 0.756 | 0.234 | 52 | 52 |
| 9 | 0.061749 | 0.072583 | 0.761 | 0.241 | 52 | 52 |
| 10 | 0.084640 | 0.072246 | 0.762 | 0.245 | 52 | 52 |
| 11 | 0.151236 | 0.066878 | 0.755 | 0.234 | 48 | 51 |
| 12 | 0.126977 | 0.067323 | 0.791 | 0.240 | 52 | 52 |
| 13 | 0.061183 | 0.051285 | 0.765 | 0.243 | 52 | 52 |
| 14 | 0.069462 | 0.103394 | 0.772 | 0.232 | 52 | 51 |
| 15 | 0.071475 | 0.112429 | 0.764 | 0.239 | 52 | 52 |

ZDT2 collapse on **both** stacks (not a #16 regression): investigation note [ZDT2_COLLAPSE.md](ZDT2_COLLAPSE.md). **This gens=100 table is an early-stress snapshot.** This tree’s A/B / oracle default for ZDT2 is now **gens=250** (still PymooCompatible, p=12, pop=52) — 15-seed confirmation there is Bend 0/15 and C# 0/15 collapse. RankNicheDistance is optional, not the new default.

### ZDT2 (p=12, pop=52, gens=100)

| seed | Bend IGD | C# IGD | Bend run_s | C# wall_s | Bend n | C# n | collapse |
|-----:|---------:|-------:|-----------:|----------:|-------:|-----:|----------|
| 1 | 0.147170 | 0.111885 | 0.868 | 0.225 | 33 | 41 | |
| 2 | 0.592805 | 0.101012 | 1.488 | 0.239 | 3 | 52 | Bend |
| 3 | 0.549664 | 0.543600 | 1.343 | 0.222 | 8 | 7 | both |
| 4 | 0.150038 | 0.661220 | 0.849 | 0.219 | 31 | 2 | C# |
| 5 | 0.641379 | 0.655763 | 1.087 | 0.218 | 4 | 2 | both |
| 6 | 0.455388 | 0.645855 | 1.077 | 0.217 | 8 | 5 | both |
| 7 | 0.515859 | 0.472835 | 1.168 | 0.230 | 3 | 10 | both |
| 8 | 0.680160 | 0.695668 | 1.088 | 0.220 | 4 | 2 | both |
| 9 | 0.305638 | 0.243734 | 1.099 | 0.233 | 26 | 35 | |
| 10 | 0.528767 | 0.160180 | 1.177 | 0.232 | 7 | 41 | Bend |
| 11 | 0.699747 | 0.646897 | 1.081 | 0.217 | 3 | 2 | both |
| 12 | 0.550622 | 0.143003 | 1.425 | 0.234 | 7 | 25 | Bend |
| 13 | 0.085241 | 0.652186 | 0.850 | 0.219 | 46 | 2 | C# |
| 14 | 0.432479 | 0.351300 | 1.388 | 0.222 | 12 | 23 | |
| 15 | 0.540660 | 0.256799 | 1.267 | 0.252 | 5 | 31 | Bend |

### DTLZ2 (p=12, pop=92, gens=150)

| seed | Bend IGD | C# IGD | Bend run_s | C# wall_s | Bend n | C# n |
|-----:|---------:|-------:|-----------:|----------:|-------:|-----:|
| 1 | 0.003914 | 0.004032 | 5.522 | 0.660 | 92 | 92 |
| 2 | 0.004250 | 0.005666 | 5.605 | 0.708 | 92 | 92 |
| 3 | 0.003777 | 0.005130 | 5.580 | 0.654 | 92 | 92 |
| 4 | 0.004369 | 0.004777 | 5.654 | 0.674 | 92 | 92 |
| 5 | 0.004848 | 0.004663 | 5.622 | 0.543 | 92 | 92 |
| 6 | 0.004026 | 0.005460 | 5.678 | 0.566 | 92 | 92 |
| 7 | 0.003603 | 0.003610 | 5.702 | 0.557 | 92 | 92 |
| 8 | 0.004243 | 0.005111 | 5.563 | 0.540 | 92 | 92 |
| 9 | 0.004004 | 0.004670 | 5.575 | 0.682 | 92 | 92 |
| 10 | 0.004882 | 0.003816 | 5.721 | 0.551 | 92 | 92 |
| 11 | 0.003727 | 0.003974 | 5.533 | 0.552 | 92 | 92 |
| 12 | 0.004901 | 0.004512 | 5.592 | 0.585 | 92 | 92 |
| 13 | 0.004502 | 0.003984 | 5.540 | 0.649 | 92 | 92 |
| 14 | 0.004066 | 0.004172 | 5.547 | 0.670 | 92 | 92 |
| 15 | 0.004357 | 0.003627 | 5.597 | 0.646 | 92 | 92 |

Reproduce (one cell):

```bash
export PATH="$HOME/.bend/bin:$PATH"
export BEND_NO_TELEMETRY=1
export UNSGA3_CS_ROOT=/path/to/Unsga3   # optional; dump_csharp_run.py skips without it

python3 ab/dump_bend_run.py --native --problem dtlz2 --partitions 12 --pop 92 --gens 150 --seed 1 \
  --out ab/out/bend_dtlz2_F.csv
python3 ab/dump_csharp_run.py --problem dtlz2 --partitions 12 --pop 92 --gens 150 --seed 1 \
  --out ab/out/csharp_dtlz2_F.csv
python3 ab/igd_vs_pymoo.py --front ab/out/bend_dtlz2_F.csv --problem dtlz2 --partitions 12
python3 ab/igd_vs_pymoo.py --front ab/out/csharp_dtlz2_F.csv --problem dtlz2 --partitions 12
```

---

## 0.2.x before line (tip 0.2.1)

CPU baseline only. No algorithm change. Tree under test is tip **0.2.1** (`4e81b32`). These cells are the before line for the 0.2.x speed lane. No IGD / HV / Wilcoxon.

**Host:** 4-core Intel Xeon (KVM), `nproc=4`, `getconf _NPROCESSORS_ONLN=4`, affinity `0-3`. Ubuntu clang **18.1.3**.

**Bend:** `bend version` prints `bend 2.0.34`. `bend --version` is not a flag in this build (`unknown option --version`; help lists `bend version`). Installed with the current `https://bend-lang.com/install.sh` (it downloaded the 2.0.34 linux-x64 tarball). Not pinned in this repo.

**Protocol:** `ab/profile_bend_run.py`, seed=1, `PymooCompatible`. Each config was invoked twice. Tables below are the **second** invocation (`compile_s` omitted, cache hit). `pct` is the integer the profiler printed, of that run’s `profile_sum_ms`. `--threads` omitted is the Bend binary default (CPU count). This host has 4 online CPUs; these runs did not sample `/proc` `Threads:`.

Cold `bend … -o` once per driver (threads is a runtime flag, so the default-thread runs reused the same binary):

| driver | cold `compile_s` | first-binary `run_s` (not the before line) |
|--------|-----------------:|-------------------------------------------:|
| ZDT1 52×100 | 8.967 | 0.768 (`--threads 1`, 52 front rows) |
| DTLZ2 92×150 | 8.466 | 5.491 (`--threads 1`, 92 front rows) |

### Headline (warm second run)

| run | threads | run_s | nds ms (%) | niche ms (%) | associate ms (%) | offspring ms (%) |
|-----|---------|------:|-----------:|-------------:|-----------------:|-----------------:|
| ZDT1 52×100 | 1 | 0.761 | 177 (23%) | 33 (4%) | 92 (12%) | 369 (49%) |
| ZDT1 52×100 | default | 1.101 | 328 (30%) | 48 (4%) | 142 (13%) | 379 (35%) |
| DTLZ2 92×150 | 1 | 5.492 | 737 (13%) | 2001 (36%) | 1692 (31%) | 739 (13%) |
| DTLZ2 92×150 | default | 6.033 | 1155 (19%) | 2135 (36%) | 1276 (21%) | 763 (12%) |

On this host the Bend default is slower than `--threads 1` for both oracles (ZDT1 1.101 s vs 0.761 s; DTLZ2 6.033 s vs 5.492 s).

### ZDT1 n=30, partitions=12, pop=52, gens=100, seed=1, `--threads 1`

- warm: `compile_s` omitted, `run_s=0.761`, `profile_sum_ms=741`, `profile_wall_ms=760` (52 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 1 | 0.001 | 0 |
| evaluate | 12 | 0.012 | 1 |
| nds_select | 152 | 0.152 | 20 |
| nds_prepare | 25 | 0.025 | 3 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **177** | **0.177** | **23** |
| normalize_select | 28 | 0.028 | 3 |
| normalize_prepare | 19 | 0.019 | 2 |
| normalize | 47 | 0.047 | 6 |
| associate_select | 57 | 0.057 | 7 |
| associate_prepare | 35 | 0.035 | 4 |
| associate | 92 | 0.092 | 12 |
| niche | 33 | 0.033 | 4 |
| tournament | 10 | 0.010 | 1 |
| offspring_sbx_pm_g12 | 369 | 0.369 | 49 |
| unaccounted | 19 | 0.019 | |

### ZDT1 n=30, partitions=12, pop=52, gens=100, seed=1, `--threads` omitted

- warm: `compile_s` omitted, `run_s=1.101`, `profile_sum_ms=1061`, `profile_wall_ms=1098` (52 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 1 | 0.001 | 0 |
| evaluate | 33 | 0.033 | 3 |
| nds_select | 268 | 0.268 | 25 |
| nds_prepare | 60 | 0.060 | 5 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **328** | **0.328** | **30** |
| normalize_select | 60 | 0.060 | 5 |
| normalize_prepare | 47 | 0.047 | 4 |
| normalize | 107 | 0.107 | 10 |
| associate_select | 78 | 0.078 | 7 |
| associate_prepare | 64 | 0.064 | 6 |
| associate | 142 | 0.142 | 13 |
| niche | 48 | 0.048 | 4 |
| tournament | 23 | 0.023 | 2 |
| offspring_sbx_pm_g12 | 379 | 0.379 | 35 |
| unaccounted | 37 | 0.037 | |

### DTLZ2 M=3 k=10, partitions=12, pop=92, gens=150, seed=1, `--threads 1`

- warm: `compile_s` omitted, `run_s=5.492`, `profile_sum_ms=5453`, `profile_wall_ms=5490` (92 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 0 | 0.000 | 0 |
| evaluate | 13 | 0.013 | 0 |
| nds_select | 596 | 0.596 | 10 |
| nds_prepare | 141 | 0.141 | 2 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **737** | **0.737** | **13** |
| normalize_select | 143 | 0.143 | 2 |
| normalize_prepare | 64 | 0.064 | 1 |
| normalize | 207 | 0.207 | 3 |
| associate_select | 1107 | 1.107 | 20 |
| associate_prepare | 585 | 0.585 | 10 |
| associate | 1692 | 1.692 | 31 |
| niche | 2001 | 2.001 | 36 |
| tournament | 64 | 0.064 | 1 |
| offspring_sbx_pm_g12 | 739 | 0.739 | 13 |
| unaccounted | 37 | 0.037 | |

### DTLZ2 M=3 k=10, partitions=12, pop=92, gens=150, seed=1, `--threads` omitted

- warm: `compile_s` omitted, `run_s=6.033`, `profile_sum_ms=5901`, `profile_wall_ms=6030` (92 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 0 | 0.000 | 0 |
| evaluate | 65 | 0.065 | 1 |
| nds_select | 912 | 0.912 | 15 |
| nds_prepare | 243 | 0.243 | 4 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **1155** | **1.155** | **19** |
| normalize_select | 262 | 0.262 | 4 |
| normalize_prepare | 176 | 0.176 | 2 |
| normalize | 438 | 0.438 | 7 |
| associate_select | 789 | 0.789 | 13 |
| associate_prepare | 487 | 0.487 | 8 |
| associate | 1276 | 1.276 | 21 |
| niche | 2135 | 2.135 | 36 |
| tournament | 69 | 0.069 | 1 |
| offspring_sbx_pm_g12 | 763 | 0.763 | 12 |
| unaccounted | 129 | 0.129 | |

Largest warm bucket on DTLZ2 is `niche` (36% at both thread settings; 2001 ms at `--threads 1`, 2135 ms at the default). Next on DTLZ2 is `associate` (31% / 1692 ms at `--threads 1`; 21% / 1276 ms at the default). On ZDT1 the largest bucket is `offspring_sbx_pm_g12` (49% / 369 ms at `--threads 1`; 35% / 379 ms at the default). `evaluate` stays at or under 3%.

## After per-ref niche bags (Phase B)

Hypothesis: the rng last-front fill was re-walking every remaining row and `List.get` on the counts spine (one bin per Das–Dennis ray) on every pick. Group the rows into per-ref bags once, keep the niche count on the bag, and re-sort bags by the earliest remaining row so the min-count ref list stays first-seen order. Same pick rules. Same RNG draws. Deterministic `niche_loop` (no rng) is unchanged.

Host and Bend are the 0.2.x before-line machine (`bend version` = `bend 2.0.34`, 4-core Xeon, clang 18.1.3). Yardstick is the warm second `--threads 1` run. Default threads were not remeasured for this hypothesis. Seed=1 oracle dumps are byte-identical to the before line: checked-in smoke, ZDT1 52×100, DTLZ2 92×150. No IGD.

| run | | run_s | niche ms (%) | associate ms (%) | offspring ms (%) |
|-----|--|------:|-------------:|-----------------:|-----------------:|
| DTLZ2 92×150 | before | 5.492 | 2001 (36%) | 1692 (31%) | 739 (13%) |
| DTLZ2 92×150 | after | 4.119 | 602 (14%) | 1702 (41%) | 746 (18%) |
| ZDT1 52×100 | before | 0.761 | 33 (4%) | 92 (12%) | 369 (49%) |
| ZDT1 52×100 | after | 0.750 | 23 (3%) | 95 (12%) | 370 (50%) |

DTLZ2 niche 2001 → 602 ms. Warm `run_s` 5.492 → 4.119. Associate did not move (1692 → 1702) and is now the largest DTLZ2 bucket. ZDT1 wall is flat (niche was already 33 ms).

### DTLZ2 `--threads 1` after bags

- warm: `compile_s` omitted, `run_s=4.119`, `profile_sum_ms=4074`, `profile_wall_ms=4118` (92 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 1 | 0.001 | 0 |
| evaluate | 12 | 0.012 | 0 |
| nds_select | 602 | 0.602 | 14 |
| nds_prepare | 143 | 0.143 | 3 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **745** | **0.745** | **18** |
| normalize_select | 146 | 0.146 | 3 |
| normalize_prepare | 62 | 0.062 | 1 |
| normalize | 208 | 0.208 | 5 |
| associate_select | 1113 | 1.113 | 27 |
| associate_prepare | 589 | 0.589 | 14 |
| associate | 1702 | 1.702 | 41 |
| niche | 602 | 0.602 | 14 |
| tournament | 58 | 0.058 | 1 |
| offspring_sbx_pm_g12 | 746 | 0.746 | 18 |
| unaccounted | 44 | 0.044 | |

### ZDT1 `--threads 1` after bags

- warm: `compile_s` omitted, `run_s=0.750`, `profile_sum_ms=734`, `profile_wall_ms=749` (52 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 0 | 0.000 | 0 |
| evaluate | 12 | 0.012 | 1 |
| nds_select | 153 | 0.153 | 20 |
| nds_prepare | 24 | 0.024 | 3 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **177** | **0.177** | **24** |
| normalize_select | 24 | 0.024 | 3 |
| normalize_prepare | 14 | 0.014 | 1 |
| normalize | 38 | 0.038 | 5 |
| associate_select | 60 | 0.060 | 8 |
| associate_prepare | 35 | 0.035 | 4 |
| associate | 95 | 0.095 | 12 |
| niche | 23 | 0.023 | 3 |
| tournament | 19 | 0.019 | 2 |
| offspring_sbx_pm_g12 | 370 | 0.370 | 50 |
| unaccounted | 15 | 0.015 | |

```bash
export PATH="$HOME/.bend/bin:$PATH"
export BEND_NO_TELEMETRY=1

python3 ab/profile_bend_run.py --problem zdt1 --partitions 12 --pop 52 --gens 100 --seed 1 --threads 1
python3 ab/profile_bend_run.py --problem zdt1 --partitions 12 --pop 52 --gens 100 --seed 1 --threads 1
python3 ab/profile_bend_run.py --problem zdt1 --partitions 12 --pop 52 --gens 100 --seed 1
python3 ab/profile_bend_run.py --problem zdt1 --partitions 12 --pop 52 --gens 100 --seed 1
python3 ab/profile_bend_run.py --problem dtlz2 --partitions 12 --pop 92 --gens 150 --seed 1 --threads 1
python3 ab/profile_bend_run.py --problem dtlz2 --partitions 12 --pop 92 --gens 150 --seed 1 --threads 1
python3 ab/profile_bend_run.py --problem dtlz2 --partitions 12 --pop 92 --gens 150 --seed 1
python3 ab/profile_bend_run.py --problem dtlz2 --partitions 12 --pop 92 --gens 150 --seed 1
```

## After residual square (Phase B associate)

Hypothesis: `perp.big` built a scaled vector and a residual vector on every direction (`vec_scale`, then `vec_sub`, then `vec_sqnorm`). `resid_sq` squares `f_i - t*w_i` left to right, the same F32 steps, and does not allocate those spines. `||w||^2` is still computed per individual. Take/drop on the population stays: `assoc_raw_len` and `niche_count_sum` unfold that shape, so a one-pass split would be a proof edit.

Host and Bend are the 0.2.x before-line machine (`bend version` = `bend 2.0.34`, 4-core Xeon, clang 18.1.3). Seed=1 dumps are byte-identical to the before line (and to the post-bag dumps): checked-in smoke, ZDT1 52×100, DTLZ2 92×150. No IGD.

The recorded `--threads 1` line is a quiet warm cache hit (the second of a back-to-back pair). An earlier warm hit on a busy host was slower in every bucket (DTLZ2 `run_s` 4.101, associate 1438 ms); that sample is not the table. One quiet default-thread run is noted under the table and is not a paired before/after (the bag commit did not remeasure default).

| run | | run_s | niche ms (%) | associate ms (%) | offspring ms (%) |
|-----|--|------:|-------------:|-----------------:|-----------------:|
| DTLZ2 92×150 | before (after bags) | 4.119 | 602 (14%) | 1702 (41%) | 746 (18%) |
| DTLZ2 92×150 | after | 3.783 | 615 (16%) | 1334 (35%) | 753 (20%) |
| ZDT1 52×100 | before (after bags) | 0.750 | 23 (3%) | 95 (12%) | 370 (50%) |
| ZDT1 52×100 | after | 0.738 | 17 (2%) | 80 (11%) | 376 (52%) |

DTLZ2 associate 1702 → 1334 ms. Warm `run_s` 4.119 → 3.783. The other DTLZ2 buckets stayed in the noise of the bag table (niche 602 → 615, offspring 746 → 753, nds 745 → 757). ZDT1 associate 95 → 80 ms; the wall moves 0.750 → 0.738. Offspring is still about half of ZDT1.

Quiet default-thread sample (one warm run, same binaries): DTLZ2 `run_s=4.500`, associate 1210 ms, niche 680 ms, offspring 770 ms. ZDT1 `run_s=1.087`, associate 136 ms, offspring 382 ms. Default is still slower than `--threads 1` on this host.

### DTLZ2 `--threads 1` after residual square

- warm: `compile_s` omitted, `run_s=3.783`, `profile_sum_ms=3747`, `profile_wall_ms=3782` (92 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 1 | 0.001 | 0 |
| evaluate | 11 | 0.011 | 0 |
| nds_select | 613 | 0.613 | 16 |
| nds_prepare | 144 | 0.144 | 3 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **757** | **0.757** | **20** |
| normalize_select | 152 | 0.152 | 4 |
| normalize_prepare | 68 | 0.068 | 1 |
| normalize | 220 | 0.220 | 5 |
| associate_select | 870 | 0.870 | 23 |
| associate_prepare | 464 | 0.464 | 12 |
| associate | 1334 | 1.334 | 35 |
| niche | 615 | 0.615 | 16 |
| tournament | 56 | 0.056 | 1 |
| offspring_sbx_pm_g12 | 753 | 0.753 | 20 |
| unaccounted | 35 | 0.035 | |

### ZDT1 `--threads 1` after residual square

- warm: `compile_s` omitted, `run_s=0.738`, `profile_sum_ms=717`, `profile_wall_ms=736` (52 front rows)

| phase | ms | s | pct |
|-------|---:|---:|----:|
| init_pop | 0 | 0.000 | 0 |
| evaluate | 6 | 0.006 | 0 |
| nds_select | 155 | 0.155 | 21 |
| nds_prepare | 26 | 0.026 | 3 |
| nds_final | 0 | 0.000 | 0 |
| **nds** | **181** | **0.181** | **25** |
| normalize_select | 24 | 0.024 | 3 |
| normalize_prepare | 19 | 0.019 | 2 |
| normalize | 43 | 0.043 | 5 |
| associate_select | 52 | 0.052 | 7 |
| associate_prepare | 28 | 0.028 | 3 |
| associate | 80 | 0.080 | 11 |
| niche | 17 | 0.017 | 2 |
| tournament | 14 | 0.014 | 1 |
| offspring_sbx_pm_g12 | 376 | 0.376 | 52 |
| unaccounted | 19 | 0.019 | |

## Offspring peek discarded (Phase B)

Hypothesis: SBX `close_heads` and polynomial-mutation `tiny_head` were why the remaining variable spine and the box-interval spine were marked `+` on every variable. Nested patterns read the next head and rebuild that one cons, so the tail is not cloned. Same RNG draws. Same operators.

Seed=1 fronts matched the before line (smoke, ZDT1 52×100, DTLZ2 92×150) before the revert. Warm `--threads 1` did not move the offspring bucket past noise, so the edit was reverted and is not in the tree.

| run | | run_s | offspring ms (%) | associate ms | niche ms |
|-----|--|------:|-----------------:|-------------:|---------:|
| ZDT1 52×100 | before (after residual) | 0.738 | 376 (52%) | 80 | 17 |
| ZDT1 52×100 | peek, then reverted | 0.727 | 372 (52%) | 86 | 15 |
| DTLZ2 92×150 | before (after residual) | 3.783 | 753 (20%) | 1334 | 615 |
| DTLZ2 92×150 | peek, then reverted | 3.700 | 733 (20%) | 1307 | 598 |

The kept line is the residual-square table above. Offspring is still the SBX / polynomial-mutation / G12 work, interleaved, sequential for the RNG.

## Associate direction Array discarded (Phase C)

Hypothesis: the sequential nearest-ref walk was still cons-peeling every Das–Dennis row and recomputing `||w||^2`. Packing that individual's directions into one `Array<F32>` (components, then `||w||^2`, stride `M+1`) would turn those reads into flat loads. The table was built inside `nearest_one`, once per individual, because `associate_raw.go` still mid-splits on lists (`assoc_raw_len` unfolds that take/drop) and an `Array` cannot ride the fork. F32 association matches `vec_dot` / `resid_sq` (left-to-right `add`, last step `add(_, 0.0)`). Strict `<` tie-break unchanged.

Seed=1 fronts matched the residual-square line before the revert: checked-in smoke, ZDT1 52×100, DTLZ2 92×150 (`--threads 1`). `bend PROOF.bend --check-only` stayed the same 14 unsafe Das–Dennis names. The edit was reverted. It is not in the tree.

Host and Bend are the 0.2.x before-line machine (`bend version` = `bend 2.0.34`, 4-core Xeon, clang 18.1.3). The table is the second warm `--threads 1` hit. The first hit of that same binary was slower across buckets (DTLZ2 `run_s` 3.869, associate 1342 ms; ZDT1 `run_s` 0.734, associate 75 ms). 1334 → 1297 ms sits inside that spread, and nds / niche / offspring moved by a similar few percent, so this is not an associate win.

| run | | run_s | associate ms (%) | nds ms | niche ms | offspring ms |
|-----|--|------:|-----------------:|-------:|---------:|-------------:|
| ZDT1 52×100 | before (after residual) | 0.738 | 80 (11%) | 181 | 17 | 376 |
| ZDT1 52×100 | direction Array, then reverted | 0.736 | 92 (12%) | 177 | 28 | 367 |
| DTLZ2 92×150 | before (after residual) | 3.783 | 1334 (35%) | 757 | 615 | 753 |
| DTLZ2 92×150 | direction Array, then reverted | 3.687 | 1297 (35%) | 730 | 593 | 738 |

DTLZ2 second-hit detail: `profile_sum_ms=3648`, `profile_wall_ms=3685`, associate_select 843 ms, associate_prepare 454 ms. The kept line is the residual-square table above.

NDS objective Array, niche count Array, and offspring decision-var Array were not built. The dominate walk is M objectives (2 or 3), niche bags already removed the full-front scan, and offspring stays sequential so the RNG order does not move. The Phase C host has no Metal path. The Mac measurement is the next section.

## 0.2.x Phase D — Mac Metal

Measured miss. No `!` shipped on the Run associate / normalize path. This is not an algorithm change.

Host: JMac-mini.local, Apple M4, 10-core GPU, Metal 4, 16 GB unified. `bend version` = `bend 2.0.34` darwin-arm64 (via `install.sh`, not pinned). Apple clang 21.0.0. Each cell is the median of 5 runs after 1 warm. CPU is `./bin --threads 1 --gpu off`. Metal is `./bin --threads 1` (GPU on). `cpu_t10` is `--threads 10` where that column is shown. No IGD.

### `pow2!` checksums

Every depth printed matching CPU and Metal outputs (`2^d`).

| depth | cpu_t1 median_s | metal median_s | cpu_t10 |
|------:|----------------:|---------------:|--------:|
| 20 | 0.0057 | 0.0814 | 0.0037 |
| 24 | 0.0357 | 0.0875 | 0.0098 |
| 26 | 0.1316 | 0.1045 | 0.0269 |
| 28 | 0.5101 | 0.1404 | 0.1028 |

Small bangs lose to wake-up. Depth 28 Metal beats cpu_t1 by about 3.6× (0.5101 / 0.1404) and still loses to cpu_t10 (0.1028 s).

### Associate-shaped uniform map

Fork tree of U32 LCG leaves. Checksum matched CPU ↔ Metal.

Oracle-sized: k=7 → 128 lanes × 91 iters. cpu_t1 **0.0028 s**, metal **0.077 s** (about 27× slower). A heavier leaf is the same story (about 0.0028 s vs about 0.078 s).

Crossover sweep. The Metal column stays near a 0.08 s floor.

| k (lanes) | r iters | cpu_t1 | metal | cpu/metal |
|----------:|--------:|-------:|------:|----------:|
| 10 (1024) | 8192 | 0.011 | 0.083 | 0.13× |
| 12 (4096) | 8192 | 0.033 | 0.082 | 0.41× |
| 14 (16384) | 8192 | 0.125 | 0.082 | **1.52×** |
| 16 (65536) | 2048 | 0.123 | 0.083 | **1.49×** |
| 16 (65536) | 8192 | 0.490 | 0.085 | **5.74×** |

Banging associate, or a similar pop×refs map at oracle N≈52–184, would add the ~80 ms Metal wake-up on top of a CPU map that already finishes in a few milliseconds. That increases wall clock. The Run path stays CPU. Deeper repeats and go-big kernels are the next two sections.

## 0.2.x Phase D — deep oracle-shaped (still no-ship)

Same Mac mini (Apple M4, Metal 4, bend 2.0.34) as the section above. Repeating the bang amortizes the ~80 ms wake. On the associate-shaped 128×91 map, 100 repeats land at about 1.3 ms/iter. Metal is still about 5–10× slower than `--gpu off` on the associate, niche, offspring, and fold stand-ins. Those sizes have no break-even. The fastest light path is `--gpu off --threads 1`.

| stand-in | Metal vs `--gpu off` | break-even at oracle size |
|----------|----------------------|---------------------------|
| associate, niche, offspring, fold | ~5–10× slower | none |
| fastest light path | `--gpu off --threads 1` | |

| map | repeats | wake | after amortize |
|-----|--------:|------|----------------|
| assoc 128×91 | 100 | ~80 ms | ~1.3 ms/iter |

No `!` on the Run path.

## 0.2.x Phase D — go-big (capability only)

Same host. These kernels are far above oracle unsga3 pop×refs. They show Metal can win. They do not change the Run decision. Checksums match on the amortized U32 winner. No IGD.

| kernel | shape | result |
|--------|-------|--------|
| `u32_k24_i4096` | 16.7M lanes × 4k U32 LCG | best single-shot **69.3×** (Metal ~130 ms vs CPU ~9000 ms) |
| same kernel, 20 bangs | checksums match | best amortized **158×** |
| `f32mad_k20_i16384` | F32 mad | best **40.9×** |
| `nested_o6_i14_w4096` | nested bang | best **5.8×** |

Break-even rule of thumb: ≳10⁹ uniform ops per bang. U32 at k=14 wins from inner ≥ 65536. F32 mad wins from inner ≥ 16384. `--gpu 4GB` is slower than the default cap on the winners.

The Run path stays CPU at oracle sizes. Go-big is capability evidence only.

### AMD gate (parked)

RX 5700 XT Option A (WSL ROCm) hard-stopped: Windows 10 + gfx1010 unsupported, and HSA reported no adapters. Parked. No HIP metrics. The associate/niche-shaped break-even is the next section. The go-big ≳10⁹-ops rule is for those uniform LCG / F32-mad kernels, not for the residual maps below.

## 0.2.x Phase D — break-even (associate / niche shaped)

Synthetic F32 maps that mimic `resid_sq` / distance-to-ref walks. Not a product `Run`. No bendlang#979. No HIP. No IGD.

**Metal is worth it in a long-lived process when roughly `pad(N)×M×(3+inflate) ≳ 3×10⁸` (for example N ≳ 8k–16k, M ≳ 1k–3k, inflate ≳ 16–64). Oracle-sized light maps stay slower: 128×91×inflate=1 is about 0.1× even after G=100, and baseline residual-only associate (inflate=1) never wins (max 0.42×).**

Host: JMac-mini.local, Apple M4, Metal 4, 16 GB. Bend 2.0.34 (`/Users/jkb/.bend/bin/bend`). Date 2026-10-01. Harness and full JSON: `/Users/jkb/Projects/bend-gpu-smoke/break-even/` (`results/raw_break_even.json`). A box copy lived under `phase-d-deep` during the dig. Prior uniform-kernel peaks are the go-big section above (~69× single-shot / ~158× amortized).

### Method

| Item | Choice |
|------|--------|
| Families | **associate**: per lane, `n_ref` refs, M=3 residual sum of squares plus `(inflate−1)` F32 MAD rounds. **niche**: distance-to-ref, running min, same inflate |
| `n_pop` | 128, 512, 2k, 8k, 16k, 32k, 65k (padded to the next power of two for the fork tree) |
| `n_ref` | 91, 276, 1050, 3003, 5000 |
| `inflate` | associate 1, 4, 16, 64, 256, 1024; niche 1, 16, 64, 256 (1024 skipped for wall-clock) |
| Timing | warm median of 3 process launches; Metal default vs `./bin --gpu off`; hang/timeout 180 s |
| Amortized | one process, 20–100 in-kernel bangs; per-iter Metal vs CPU |
| Ops | `approx_ops ≈ pad × n_ref × (3 + max(inflate,1))` |
| Checksums | Metal stdout matched `--gpu off` on all 341 single-shot cells with both outputs, and on 16/16 amortized OK runs |

`inflate` stands in for heavier objectives, or many generations of arithmetic batched into one map. A light per-gen product associate still looks like inflate≈1. Metal shows a ~76–82 ms per-process wake floor. Coverage: associate 202 cells, niche 139, amortized 16 curated OK runs. Skipped for wall-clock: niche inflate=1024, associate 65k×5000×1024, niche 65k×5000×256.

### Thresholds (single-shot warm: `cpu_warm / metal_warm`)

Associate-shaped. Smallest measured cell at each bar.

| Threshold | `(N, M, inflate)` | `approx_ops` | speedup | metal_warm | cpu_warm |
|-----------|-------------------|-------------:|--------:|-----------:|---------:|
| **≥1×** | **16000 × 276 × 64** | ~3.0×10⁸ | **1.31×** | 78.0 ms | 101.9 ms |
| **≥3×** | **8000 × 91 × 1024** | ~7.7×10⁸ | **3.00×** | 88.7 ms | 266.5 ms |
| **≥10×** | **8000 × 5000 × 64** | ~2.7×10⁹ | **10.08×** | 87.4 ms | 880.7 ms |
| peak | 32000 × 3003 × 1024 | — | **64.2×** | 540 ms | 34658 ms |

inflate=1 (baseline residual only): Metal never wins. Max **0.42×** at 65k×5000 (metal ~82 ms floor, cpu ~35 ms).

| inflate | smallest ≥1× `(N, M)` | speedup |
|--------:|-----------------------|--------:|
| 1 | *(none)* | — |
| 4 | 65000 × 1050 | 1.01× |
| 16 | 16000 × 1050 | 1.19× |
| 64 | 16000 × 276 | 1.31× |
| 256 | 16000 × 91 | 1.66× |
| 1024 | 512 × 1050 | 1.28× |

Niche-shaped.

| Threshold | `(N, M, inflate)` | `approx_ops` | speedup | metal_warm | cpu_warm |
|-----------|-------------------|-------------:|--------:|-----------:|---------:|
| **≥1×** | **16000 × 91 × 256** | ~3.9×10⁸ | **1.33×** | 82.8 ms | 110.0 ms |
| **≥3×** | **16000 × 276 × 256** | ~1.2×10⁹ | **3.88×** | 86.4 ms | 334.8 ms |
| **≥10×** | **16000 × 1050 × 256** | ~4.5×10⁹ | **11.81×** | 104.1 ms | 1228.8 ms |
| peak | 65000 × 3003 × 256 | — | **44.6×** | 315 ms | 14066 ms |

inflate=1: one cell ≥1×, **65000 × 5000 at 1.46×**. No ≥3× at inflate=1.

| inflate | smallest ≥1× `(N, M)` | speedup |
|--------:|-----------------------|--------:|
| 1 | 65000 × 5000 | 1.46× |
| 16 | 65000 × 1050 | 1.01× |
| 64 | 8000 × 1050 | 1.08× |
| 256 | 16000 × 91 | 1.33× |

### Heatmaps (single-shot speedup)

Associate, inflate=1. GPU loses every cell.

```
pop\ref      91    276   1050   3003   5000
128        0.04   0.04   0.05   0.05   0.04
512        0.04   0.05   0.05   0.05   0.05
2000       0.05   0.05   0.06   0.06   0.06
8000       0.05   0.05   0.06   0.09   0.10
16000      0.05   0.05   0.08   0.11   0.14
32000      0.05   0.06   0.10   0.17   0.24
65000      0.05   0.08   0.13   0.28   0.42
```

Associate, inflate=64. The break-even band shows up.

```
pop\ref      91    276   1050   3003   5000
128        0.04   0.06   0.09   0.14   0.23
512        0.06   0.10   0.20   0.46   0.69
2000       0.10   0.21   0.64   1.68   2.64
8000       0.25   0.66   2.38   6.32  10.08
16000      0.45   1.31   4.54  12.55  19.68
32000      0.84   2.44   9.06  22.79  34.35
65000      1.60   4.78  17.03  42.73  60.62
```

Niche, inflate=256.

```
pop\ref      91    276   1050   3003   5000
128        0.06   0.08   0.14   0.23   0.31
512        0.10   0.16   0.42   0.88   1.12
2000       0.22   0.49   1.60   3.30   4.26
8000       0.71   1.95   6.31  13.09  16.82
16000      1.33   3.88  11.81  25.55  32.41
32000      2.63   7.06  20.49  35.50  41.60
65000      4.92  12.15  30.03  44.64      —
```

The other inflate grids (associate 4/16/256/1024, niche 1/16/64) are in `raw_break_even.json`.

### Multi-generation residency

One process, G bangs. Speedup is `(cpu_total/G) / (metal_total/G)`. Batching generations does not rescue the oracle. It does flip a borderline cell, and it multiplies wins that are already past ~1× single-shot, because Metal stays near the wake floor while CPU scales with G. Every amortized OK run matched checksums.

| Family | N | M | inflate | G | single-shot | amortized /iter | Flip? |
|--------|--:|--:|--------:|--:|------------:|----------------:|-------|
| associate | 128 | 91 | 1 | 100 | 0.045× | **0.11×** | No |
| niche | 128 | 91 | 1 | 100 | 0.042× | **0.12×** | No |
| niche | 16000 | 3003 | 16 | 20 | **0.73×** | **9.28×** | Yes |
| associate | 16000 | 276 | 64 | 50 | 1.31× | **27.7×** | Amplifies |
| associate | 8000 | 1050 | 64 | 50 | 2.38× | **32.9×** | Amplifies |
| associate | 8000 | 5000 | 64 | 20 | 10.1× | **70.4×** | Amplifies |
| associate | 32000 | 3003 | 64 | 20 | 22.8× | **135×** | Amplifies |
| associate | 65000 | 5000 | 64 | 20 | 60.6× | **166×** | Amplifies |
| niche | 8000 | 1050 | 64 | 50 | 1.08× | **22.5×** | Amplifies |
| niche | 32000 | 3003 | 64 | 20 | 10.2× | **60.7×** | Amplifies |
| niche | 16000 | 5000 | 256 | 20 | 32.4× | **55.4×** | Amplifies |

### Product translation

| Product situation | Closest harness | Prefer GPU? |
|-------------------|-----------------|-------------|
| Oracle DTLZ2 / small demo: N≈100–200, M≈91, light associate/niche per gen | `128×91×inflate=1`, even G=100 | No (~0.1× amortized) |
| Mid size: N≈500–2k, M≈91–276, light per-gen maps | inflate=1 grids | No (≪1×) |
| Large pop + dense refs, still light residual | 32k–65k × 3k–5k × inflate=1 | Associate: no. Niche: ~1.5× only at 65k×5k |
| Heavy per-ref work, or batch G gens into one bang | inflate ≳ 16–64, N ≳ 8k, M ≳ 1k | Yes — threshold tables above |
| Long-lived `Run`, G=50–200, already past single-shot break-even | amortized rows | Yes (often 20–160× /iter) |
| Need ≥10× on associate-shaped | ≈ 8k×5k×64 or 16k×3k×64 single-shot | Yes; amortization goes higher |

Rule of thumb for a full Run that prefers Metal:

1. Keep the Bend process warm across generations (a fresh process re-pays ~80 ms).
2. Target ≳ 3×10⁸ associate/niche-shaped F32 ops per bang, or batch generations until that lands.
3. Prefer GPU when single-shot warm is ≥~1×, or when a borderline cell (~0.7–1×) is amortized at G≳20.
4. Shipping default oracle sizes stay on CPU (`--gpu off --threads 1`).

GO_BIG showed Metal can win hard on uniform LCG / F32 mad. These residual walks are less intense: large N×M and inflated work (or gen batching) are both required before associate/niche leave the ~80 ms floor.

## Big-N Metal product path (sketch)

Bend **0.3** lane in [ROADMAP.md](ROADMAP.md) (`## 0.3 — Big-N Metal`). Not C# Unsga3 feature 0.3. Not started; needs Jason's go before code. The measured break-even above is the gate. Default shipping `Run` stays **`--gpu off --threads 1`** at oracle and demo sizes.

If a later product path chases GPU for real U-NSGA-III, it looks like this:

1. **Gate.** Explicit opt-in (env or flag) only when N×M×intensity is past the break-even rule. Small runs stay on CPU. No silent GPU.
2. **Kernel candidates.** Uniform F32 associate residual and niche distance maps first (the families measured here). Divergent NDS stays on CPU.
3. **Process residency.** Keep the Bend process warm across generations. When per-gen intensity is light, batch generations into fewer bangs. Per-gen process restart re-pays the ~80 ms wake.
4. **Correctness.** Same checksum and seed=1 front-identity protocol as the CPU dig, before any merge.
5. **A/B.** IGD vs C# / pymoo stays on the existing protocol. A GPU path keeps the same fronts unless it is explicitly versioned.
6. **Non-goals for v0 of that path.** Rewriting all of `Run` on GPU. The Array host-rebuild (Phase C, discarded as noise). HIP on the RX 5700 XT (parked: Win10 + gfx1010 unsupported, HSA reported no adapters; bendlang#979 stays on the shelf). CUDA only if someone asks later. First host remains the Mac mini M4 / Metal.

Not started. The open checkboxes live under Bend 0.3 in [ROADMAP.md](ROADMAP.md). Needs Jason's go before code.

## Experimental hand-written Metal associate kernel (2026-11-10)

Isolated experiment under [`experiments/metal-kernels/`](../experiments/metal-kernels/). **No product `Run` change.** No `!` on the default algorithm. No IGD claim (the shipping IGD path is untouched). Raw logs and the clean table: [`experiments/metal-kernels/results/TABLES.md`](../experiments/metal-kernels/results/TABLES.md).

### Chosen hot spot

Fresh warm-native `ab/profile_bend_run.py` on the shared Linux box (8 cores, `bend 2.0.40`, `--threads 1`, seed=1). Host load was high (~6.3–6.7), so `nds` moved between runs; `associate` and `niche` were stable.

**DTLZ2 M=3, p=12, pop=92, gens=150** (oracle):

| run | run_s | nds | niche | associate | normalize | offspring |
|-----|------:|----:|------:|----------:|----------:|----------:|
| warm 1 | 2.544 | 566 ms (23%) | 680 ms (27%) | 448 ms (18%) | 379 ms (15%) | 290 ms (11%) |
| warm 2 | 2.833 | 734 ms (27%) | 680 ms (25%) | 435 ms (16%) | 462 ms (17%) | 303 ms (11%) |

**DTLZ2 M=3, p=23, pop=512, gens=20** (larger `Run`, first binary after compile_s=9.862): `run_s=8.879`. `nds` 4314 ms (**50%**), `niche` 1524 ms (17%), `offspring` 1144 ms (13%), `associate` 695 ms (8%). NDS grows roughly with N²; it is divergent (guide: work like n-queens stays on CPU) and is not a first kernel target. Last-front `niche` fill is sequential and RNG-ordered, so a kernel that changed pick order would change fronts.

The kernel target is **association**: perpendicular distance of each normalized point to each reference direction, strict-`<` argmin (ties keep the lower index), plus the O(N) niche-count histogram. That is the largest *uniform* numeric map at oracle size (16–18% of wall) and the Phase D family that had a measured 64× Metal win on inflated 32k × 3003 stand-ins.

### Verdict

A hand-written Metal kernel **beats the current Bend CPU associate map** at every size measured, including the realistic DTLZ2 combined pool, and **beats Bend's own `!` Metal backend** at the only size where that backend completed. Bend `!` is slower than Bend CPU at 184 × 91 (same story as Phase D) and **stack-overflows** at 2048 × 276 and 32k × 3003. A negative result for Bend's GPU bang on this map, and a real win for a flat MSL kernel against the cons-list CPU path, especially at big-N (277× at 32k × 3003).

The kernel does **not** beat a flat Swift CPU reference end-to-end at 184 × 91: dispatch plus transfer (~0.25 ms) dominate a 0.116 ms kernel that is tied with the 0.108 ms Swift walk. That e2e crossing vs a C-like CPU is between 512 × 276 and 1024 × 276.

### Method

- Host: JMac-mini.local, Apple M4, Metal 4, 16 GB. `bend 2.0.40`. 2026-11-10 00:48–00:52 America/New_York. Load 2.20 2.23 2.12 at start.
- Algorithm matches `src/survival.bend` `resid_sq` / `perp` / `nearest_go` (right-fold F32 dots and residuals, `ww < 1e-16` uses `||f||`, argmin on strict `<`).
- Hand MSL: warmup then 5–7 timed reps; median and min–max. E2e includes buffer rewrite, dispatch, wait, readback touch. Kernel-only uses command-buffer GPU timestamps. Metal `fastMathEnabled = false`.
- Bend: `IO.now()` (integer ms) around in-process repeats; per-rep = total / reps. `+RTS --threads 1`. GPU on vs `--gpu off` for the `!` binary.
- Forced work: each Bend repeat folds argmin indices into `sum_idx_acc`, which must equal `reps * sum_idx`. Without that, unused repeats were dropped and wall time stopped scaling with `reps`.
- Did it happen: MSL outputs matched the Swift CPU ref (0 index mismatches, counts equal, max abs distance ≤ 5.6e-8). Bend `sum_idx` matched MSL at every size that completed. Small fixture `n=8 r=5` also matched `ref_associate.py` on the box (max abs 5.4e-9).

### Primary numbers

| N × R × M | hand MSL e2e (median, range) | hand MSL kernel | Bend product (current path) | Bend Metal (`!`) | Bend `!` / `--gpu off` |
|-----------|-----------------------------:|----------------:|----------------------------:|-----------------:|-----------------------:|
| 184 × 91 × 3 (DTLZ2 pool) | **0.365 ms** (0.335–0.369), n=7 | **0.116 ms** (0.111–0.116) | **0.550 ms/rep** (44 ms / 80; acc=80×8819) | **6.55 ms/rep** (131 ms / 20; acc=20×8819) | 0.500 ms/rep (10 ms / 20) |
| 2048 × 276 × 3 | **0.392 ms** (0.384–0.433), n=7 | **0.216 ms** (0.216–0.216) | **19.8 ms/rep** (198 ms / 10; acc=10×279827) | crash (stack overflow) | 18.6 ms/rep (149 ms / 8) |
| 32000 × 3003 × 3 | **7.934 ms** (7.928–10.577), n=5 | **7.675 ms** (7.665–10.229) | **2195 ms/rep** (6586 ms / 3; acc=3×47882676) | crash (stack overflow) | 2236 ms/rep (4471 ms / 2) |

MSL e2e vs Bend product: **1.51×**, **50.5×**, **277×**. MSL e2e vs Bend Metal: **17.9×** at 184 × 91; no Bend Metal number at the larger sizes.

Limiter: at 184 × 91 the MSL e2e is dispatch-bound (e2e 0.365 ms vs kernel 0.116 ms vs Swift CPU 0.108 ms). At 32k × 3003, e2e ≈ kernel (7.93 vs 7.67 ms). That kernel is one thread per point walking all R refs (~96 million pairwise residuals, about 1.4e9 FLOP in 7.67 ms ≈ 180 GFLOP/s). A tiled layout could go faster; this prototype does not. Bend product at 32k is a sequential cons-list `nearest_go` on one CPU thread (~2.2 s/call), which is why 277× is plausible and still well under a “removed 100% of the 2.2 s” ceiling.

`IO.now()` is 1 ms resolution, so the 184 × 91 Bend product 44 ms / 80 has about ±0.013 ms/rep quantization. That does not change the 1.51× call versus the 0.365 ms MSL median.

### Break-even

- **Vs current Bend CPU associate:** already ahead at the realistic DTLZ2 combined pool (184 × 91, 1.51× e2e). The gap widens with N×R.
- **Vs Bend `!` Metal:** ahead at 184 × 91 (17.9×). Bend `!` does not currently run this fork-tree at 2048 × 276 or above (`memory fault (machine stack overflow?)`).
- **Vs a flat Swift CPU walk of the same math:** MSL e2e is slower at 184 × 91 and 512 × 276, and faster from **1024 × 276** (1.54×) upward (17× at 8k × 1050, 61× at 32k × 3003). Extra MSL-only sizes are in `results/TABLES.md`.

This is a different crossing than Phase D's Bend-`!` vs `--gpu off` rule (`pad(N)×M×(3+inflate) ≳ 3×10⁸`). A hand kernel has no ~80 ms process-wake tax and no cons-list fork tree, so it can win on residual-only (inflate=1) work that Bend `!` lost.

### Correctness and IGD

Product `src/` is unchanged, so the ZDT/DTLZ IGD yardstick is unchanged by construction (the `verify` job still runs seed-1 `oracle_multiseed.py` + `compare_yardstick.py`). Isolated map checks:

- Box: Python `ref_associate.py` vs Bend product dump, n=8 r=5 seed=1: 0 index mismatches, counts match, max abs dist 5.4e-9.
- Mac: same fixture vs hand MSL: 0 index mismatches, counts match, max abs dist 3.0e-8.
- Every completed bench size: MSL `sum_idx` equals Bend `sum_idx`. Distance tolerance abs 1e-6 / rel 1e-5; observed max abs ≤ 5.6e-8.

### CUDA

`experiments/metal-kernels/associate.cu` is the same algorithm. `nvcc` is not on the box; a CUDA toolkit is not a cheap install (multi-GB), so the file was not compile-checked. No CUDA timings are claimed.

## Product Array<F32> tail-loop associate integration (Bend 2.0.41, 2026-12-12)

Integrated the `@unsafe`-free `Array<F32>` tail-loop association kernel directly into [`src/survival.bend`](../src/survival.bend) while keeping seed=1 fronts byte-identical and `PROOF.bend` closed (`0 ?TODO`, `0 @unsafe`, `Laws.associate_len` proven).

### What changed

- When `dirs` is non-empty and uniform dimension `m > 0` (`dirs_uniform`), `associate_raw` packs `dirs` once per call into a flat `Array<F32>` (`arr_pack_dirs`) and evaluates `arr_sqnorm_tail`, `arr_dot_tail`, and `arr_resid_tail` inside `nearest_arr_asg` (reversing each objective point once via `List.reverse` so right-nested `x0*y0 + (x1*y1 + ... + 0.0)` F32 parenthesization matches `Util.vec_dot` / `resid_sq` bit-for-bit).
- `map_arr.go` splits at chunk threshold `32n` with `Array.clone` (and zero-taint `arr_consume` at `seq_pop_arr` `Nil{}` leaves via tuple-free `seq_pop_arr` + `Util.list_take_pad`).
- The `associate` bucket in `ab/profile_bend_run.py` measures total `Surv.associate = associate_raw + count_asg + with_counts`.

### Measured warm-native Bend 2.0.41 timings (Linux devbox, seed=1)

Parent baseline commit `de64ff3` vs candidate on unloaded warm binaries (`--threads 1` and default threads):

| Workload | Threads | Before `associate` | After `associate` | Before `run_s` (profile) | After `run_s` (profile) | Uninstrumented `oracle` `run_s` (before -> after) |
|---|---|---:|---:|---:|---:|---:|
| ZDT1 (`p=12, pop=52, gens=100`) | `--threads 1` | 94 ms (14%) | 92 ms (13%) | 0.674 s | 0.678 s | 0.565 s -> 0.568 s |
| ZDT1 (`p=12, pop=52, gens=100`) | default | 122 ms (18%) | 93 ms (13%) | 0.662 s | 0.684 s | — |
| ZDT2 (`p=12, pop=52, gens=250`) | `--threads 1` | 267 ms (15%) | 222 ms (12%) | 1.730 s | 1.729 s | 2.162 s -> 1.384 s |
| ZDT2 (`p=12, pop=52, gens=250`) | default | 266 ms (15%) | 231 ms (13%) | 1.698 s | 1.701 s | — |
| DTLZ2 (`p=12, pop=92, gens=150`) | `--threads 1` | 757 ms (24%) | 660 ms (21%) | 3.140 s | 3.108 s | 3.369 s -> 2.710 s |
| DTLZ2 (`p=12, pop=92, gens=150`) | default | 748 ms (24%) | 642 ms (21%) | 3.124 s | 3.021 s | — |
| DTLZ2 (`p=23, pop=300, gens=20`) | `--threads 1` | 884 ms (25%) | 736 ms (22%) | 3.491 s | 3.306 s | — |
| DTLZ2 (`p=23, pop=300, gens=20`) | default | 879 ms (25%) | 743 ms (22%) | 3.459 s | 3.396 s | — |

### Seed=1 oracle CSV SHA-256 parity (`de64ff3` vs candidate)

- `bend_zdt1_p12_pop52_g100_s1_pymoo_F.csv`: `bbbb95c43918f3098723a493b31243927d23a03bb1546ac48fad67e132ea3316` (`CMP_OK`)
- `bend_zdt2_p12_pop52_g250_s1_pymoo_F.csv`: `727c91178e494e028881663b68f7439cfec369289878a5d0c9ee1d6b896ebe7d` (`CMP_OK`)
- `bend_dtlz2_p12_pop92_g150_s1_pymoo_F.csv`: `bc65189bf871db6b0463fb27a0b5ef915f8b4781729bb704f1b2a02bb255eabd` (`CMP_OK`)
- `compare_yardstick.py`: `cells_compared=9 matched=9 drifted=0 skipped=0`, `yardstick=pass`.

