---
name: verify-unsga3-bend
description: Re-prove unsga3-bend (Bend 2 rewrite of U-NSGA-III) on a checkout. Covers the LAWS/PROOF wall, the Bend smoke drivers (including custom run_with), native vs interpreter builds, the ab/ Python gates, the Layer-1 fixture vs C# Unsga3, the ZDT1/ZDT2/DTLZ2 IGD yardstick vs docs/ORACLE-MULTISEED.md, and the DTLZ2 scaling gate. Use it before a PR, after a Bend toolchain update, or for periodic verification upkeep.
---

# Verify unsga3-bend

This is a library plus CLI drivers. Nothing runs as a server. The user surface is `bend <file.bend>` (check, then run `main`), `bend <file.bend> -o <bin>` (native build), and the `ab/*.py` scripts that dump fronts and score them. "Launch" means getting the toolchain ready. Each drive is a separate short process.

Feature map: [features/README.md](features/README.md). Read it before claiming any feature is verified.

CI runs the verify half of this skill on every PR to main and every push to main: the `verify` job in [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml) installs current Bend, runs `doctor.sh`, `gates.sh` (all gates), the Layer-1 fixture, and the seed-1 IGD yardstick with Bend, C# (Unsga3 at a pinned SHA) and pymoo, with no `--allow-skip`. Evidence is uploaded as the `verify-evidence` artifact. The `scaling` job is separate and not required. It runs `bench/test_scale_gate.py` and `bench/scale_gate.py --run`. See [features/scaling-gate.md](features/scaling-gate.md).

## Launch

Work in a disposable worktree on the ref you are proving. Don't use someone's working branch:

```bash
git -C <clone> fetch origin
git -C <clone> worktree add --detach /tmp/unsga3-bend-verify/tree origin/main
cd /tmp/unsga3-bend-verify/tree
export PATH="$HOME/.bend/bin:$PATH" BEND_NO_TELEMETRY=1
bend update            # current Bend. Never pin a version.
export EVIDENCE=/tmp/unsga3-bend-verify/evidence-$(date +%Y%m%dT%H%M%S)
```

Native builds need **clang 14+** on PATH. Prefer the system package (`apt install clang`, or `https://apt.llvm.org/llvm.sh`). If you can't install a package (no mirror, no sudo), use zig's bundled clang. This is verification scaffolding, so never commit it:

```bash
eval "$(.cursor/skills/verify-unsga3-bend/scripts/zig_clang_shim.sh /tmp/unsga3-bend-verify/toolchain)"
```

Optional oracles. Without them, those cells print `skip:` and stay unverified:

- pymoo (IGD yardstick and the pymoo NSGA-III column): `python3 -m venv /tmp/unsga3-bend-verify/venv && /tmp/unsga3-bend-verify/venv/bin/pip install -r ab/requirements-oracle.txt`, then put that venv's `bin` first on PATH. That file pins `pymoo==0.6.2` and `numpy==1.26.4`, the versions that reproduced the seed-1 pymoo cells in docs/ORACLE-MULTISEED.md. Python 3.12 has wheels for numpy 1.26.4.
- C# column and the Layer-1 fixture: `export PATH="$HOME/.dotnet:$PATH" DOTNET_ROOT="$HOME/.dotnet"` and `UNSGA3_CS_ROOT=<Unsga3 checkout outside this repo>`. A `git archive <sha> | tar -x -C /tmp/unsga3-cs` export of AppSprout-dev/Unsga3 works. Never clone Unsga3 into this tree (AGENTS.md product lock).

Ready means `doctor.sh` exits 0.

## Doctor

Read-only. Run it first, and again whenever something looks off:

```bash
.cursor/skills/verify-unsga3-bend/scripts/doctor.sh
```

It prints the HEAD SHA and date, the Bend version, clang (needs 14+), python3, numpy and pymoo versions, dotnet, and whether `UNSGA3_CS_ROOT` is valid. It exits 1 if bend, clang 14+, python3, or numpy is missing, if numpy or an installed pymoo does not match `ab/requirements-oracle.txt`, or if `UNSGA3_CS_ROOT` points inside this repo. A missing pymoo still prints `absent` and leaves the IGD column unverified.

## Drive

1. Gates (about 1 minute):

   ```bash
   .cursor/skills/verify-unsga3-bend/scripts/gates.sh
   ```

   This runs the proof wall (`scripts/check_proof_wall.py`, which itself runs `bend PROOF.bend` and `bend src/lib.bend`) and its self-test, the CONTRIBUTING.md "Check the tree" Bend drivers (`op_smoke`, `run_smoke`, `catalog_smoke`; `custom_smoke` is inside `ab/check_forensic.py`), the `ab/test_*.py` suites (catalog, dump defaults, GD+, constrained smoke and budget), `ab/check_forensic.py`, `dump_bend_front.py` (writing to `$EVIDENCE`), and the ZDT1 smoke dump twice (native and interpreter). The two dumps must be byte-identical. A final `tracked_clean` gate fails if any gate changed a tracked file. It writes one line per gate to `$EVIDENCE/gates/summary.txt` and exits 0 only when every gate passes. It does not run `bend guide`.

2. Layer-1 fixture (needs dotnet and `UNSGA3_CS_ROOT`, a few seconds):

   ```bash
   python3 ab/fixture_check.py --out-dir "$EVIDENCE/fixture" | tee "$EVIDENCE/fixture_check.log"
   ```

   Pass is three indented `verdict=pass` lines (`core_2obj`, `core_3obj`, `collapsed_span_2obj`), each with `row_set_equal=True`. The default run is all three fixtures.

3. IGD yardstick (15 seeds × ZDT1/ZDT2/DTLZ2 × Bend/C#/pymoo, about 11 minutes on 8 cores):

   ```bash
   python3 ab/oracle_multiseed.py --out-dir "$EVIDENCE/multiseed" --markdown "$EVIDENCE/multiseed/tables.md" \
     > "$EVIDENCE/oracle_multiseed.log" 2>&1
   python3 .cursor/skills/verify-unsga3-bend/scripts/compare_yardstick.py "$EVIDENCE/multiseed/summary.jsonl"
   ```

   Pass is `yardstick=pass`: at least one cell compared, `drifted=0`, and `skipped=0`. Every fresh `igd=` cell and front size must match the published per-seed table to 6 decimals. Zero compared cells always fails, because a run with no oracles proves nothing. Any `skip:` row fails unless you pass `--allow-skip`, and then you report those columns as unverified. For a quick check, use `--seeds 1` and list the seeds you actually ran.

4. Scaling gate (not the `verify` job). The fitter needs no Bend run. `--run` needs clang and a reachable reference commit (`origin/main` or `--reference-sha`). Time and wall use a same-run candidate/reference ratio. RSS still reads `bench/baseline.json`. See [features/scaling-gate.md](features/scaling-gate.md).

   ```bash
   python3 bench/test_scale_gate.py
   mkdir -p "$EVIDENCE/scaling"
   python3 bench/scale_gate.py --run --report "$EVIDENCE/scaling/report.json"
   ```

## Evidence

- Everything goes under `$EVIDENCE`, outside the worktree: `gates/*.log`, `gates/summary.txt`, `gates/env.txt` (HEAD, bend, clang), `fixture/`, `multiseed/summary.jsonl` plus the CSV fronts, and `scaling/report.json` when you run the scaling gate.
- A proof states the main SHA, the date, `bend version`, the clang used (system or the zig shim), and every command run.
- Drive the real user path: `bend <file>`, `bend -o` plus the binary, and the `ab/` scripts. Don't call internals.
- A `skip:` line is a missing oracle, not a pass. Report it as unverified. Never invent IGD, HV, or Wilcoxon numbers.
- Never edit `LAWS.bend` or `PROOF.bend` to make a gate pass. A wall change goes through the AGENTS.md schema-change gate (`level:schema`).
- Never run `bend --publish` or `bend link` during verification. Both write to the public hub.

## Cleanup

```bash
git -C <clone> worktree remove --force /tmp/unsga3-bend-verify/tree
rm -rf /tmp/unsga3-bend-verify/toolchain /tmp/unsga3-bend-verify/venv /tmp/unsga3-cs
```

`ab/out/` (run caches, generated drivers) lives inside the worktree, so it goes with it. Keep `$EVIDENCE`. Kill only PIDs you started; never kill by process name.

## Helpers

| Script | Run | Exit 0 means |
|---|---|---|
| `scripts/doctor.sh` | `scripts/doctor.sh` | required toolchain present |
| `scripts/gates.sh` | `EVIDENCE=… scripts/gates.sh` | every gate passed |
| `scripts/check_proof_wall.py` | `scripts/check_proof_wall.py [--evidence DIR] [--root DIR]` | wall matches CONTRIBUTING.md "Proof wall" |
| `scripts/check_proof_wall.py --self-test` | `scripts/check_proof_wall.py --self-test` | the checker passes the clean wall and fails synthetic bad output plus planted `?TODO` / type-error copies (temp dir; checkout untouched) |
| `scripts/compare_yardstick.py` | `scripts/compare_yardstick.py SUMMARY.jsonl [--allow-skip]` | ≥1 cell compared, all equal the published ones, no skips (unless `--allow-skip`) |
| `scripts/zig_clang_shim.sh` | `eval "$(scripts/zig_clang_shim.sh DIR)"` | prints a PATH export for a zig-backed `clang` |

All paths are relative to `.cursor/skills/verify-unsga3-bend/`. Run them from anywhere inside the checkout.

## Gotchas

- A closed wall **exits 0** with `ALL PROOFS CHECK` and **0 `@unsafe`** names, on both `bend PROOF.bend` and `bend src/lib.bend` (CONTRIBUTING.md "Proof wall"). `nth_comp` is fuel-bounded, not an unsafe block. Use `check_proof_wall.py`. It requires that empty set, 0 `?TODO`, and a strict parse: a taint header, a TODO report, or a type error's `Error:` / `- expected :` block fails the wall. The checker still accepts the older taint layouts (one name per line, or a comma-separated `defs that depend on @unsafe:` line) so a regression that brings taint back is visible. Any non-empty set is a finding. If you change the parser, rerun `--self-test`.
- `bend LAWS.bend --check-only` reports one TODO per law (36 on this tree) and exits 1. Laws are open claims and `PROOF.bend` closes them. `bend challenges/NicheCountSum.challenge.bend` must report exactly `1 TODO found`. Filling that hole would be a second proof, so don't.
- `ab/dump_bend_run.py --native` silently falls back to the interpreter when `bend -o` fails (for example, no clang). Look for `native: compile_s=` or `native: cache hit` on stderr. `gates.sh` checks this.
- The published tables are the 2026-11-26 host in docs/ORACLE-MULTISEED.md: Bend 2.0.40, clang 18.1.3, C# `b350a88`, pymoo 0.6.2. Install the pymoo column from `ab/requirements-oracle.txt` (`pymoo==0.6.2`, `numpy==1.26.4`). If a cell drifts, rerun that one seed first. Then report whether the Bend, C#, or pymoo column moved before calling it a product bug. C# moves with `UNSGA3_CS_ROOT`. The pymoo column also moves when numpy changes the stream behind `minimize(..., seed=)`, at the same pymoo version. A pymoo-only drift is an oracle move. Do not edit the published table to absorb it.
- ZDT2's A/B default is gens=250. gens=100 is early stress and collapses on both stacks (docs/ZDT2_COLLAPSE.md). That's not a regression.
