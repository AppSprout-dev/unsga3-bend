# Contributing

This repository is **standalone public OSS**. It is **not** a NuGet package and **not** PackageId `Unsga3`. The C# library ([AppSprout-dev/Unsga3](https://github.com/AppSprout-dev/Unsga3)) stays the NuGet / GitHub Packages stack. Current Bend hub version is **0.2.3** (content hash `0x8ec67f2e1f7c722e8add8e3e607a1ca3`; `import 0x8ec67f2e1f7c722e8add8e3e607a1ca3/lib.bend as Unsga3`). Previous hub publish was **0.2.2** (`0xd1de66b5d9157913a654c39186289f3d`). Earlier hub publishes were **0.2.1** (`0x2bc7fb472c80bd6a0e04725c117edb2a`), **0.2.0** (`0xa2f9d6ef8c474468bf1de15ebe70c512`), **0.1.2** (`0x527a2a4fa91b05a0250d7be0e11d232a`), and **0.1.0** (`0xcd07e24a626a62e74603d48f436cd679`). `unified-nsga-iii@0.2.0.0` still names the 0.2.0 hash. `import unified-nsga-iii@0.2.2.0/lib.bend as Unsga3` resolves to `0xd1de66b5d9157913a654c39186289f3d` (Bend 2.0.40). Once this commit is main's tip: `bend link unified-nsga-iii@0.2.3.0 0x8ec67f2e1f7c722e8add8e3e607a1ca3`.

Read [AGENTS.md](AGENTS.md) for language + product locks. Protocol: [docs/EQUIVALENCE.md](docs/EQUIVALENCE.md). License: [LICENSE](LICENSE) (MIT).

## Check the tree

Bend is **not** assumed to be on `PATH`. Install from the official script, then:

```bash
curl -fsSL https://bend-lang.com/install.sh | sh
export PATH="$HOME/.bend/bin:$PATH"
export BEND_NO_TELEMETRY=1

bend guide
bend src/lib.bend       # module graph (exit 0, 0 @unsafe)
bend src/op_smoke.bend  # SBX + polynomial mutation
bend src/run_smoke.bend # short ZDT1 Run (pop=8, gens=3) — not oracle
bend src/custom_smoke.bend # custom evaluator via Lib.run_with
bend src/catalog_smoke.bend # catalog evaluate + pop=4 gens=1 Run — not oracle, no IGD
bend PROOF.bend         # exit 0, 0 ?TODO, 0 @unsafe
python3 ab/check_forensic.py  # audit locks (no IGD)
python3 ab/test_dump_defaults.py  # omitted DTLZ2 pop/gens = 92/150; catalog omissions stay smoke
python3 ab/test_catalog_smoke.py  # catalog dims / Evaluate(x=0.5) / short Run

python3 ab/dump_bend_front.py
python3 ab/dump_bend_run.py --native
```

Native dumps need clang 14+. `ab/dump_bend_run.py --native` prefers `bend … -o` and falls back to `bend file.bend` if the build fails.

## Scaling gate

Not part of the list above, and not part of the required `verify` job. CI runs it as the `scaling` job. Protocol, ceilings, and the measured baseline are in [bench/README.md](bench/README.md).

```bash
python3 bench/test_scale_gate.py
python3 bench/scale_gate.py --run
```

`--run` exits 0 only when the measure workloads pass and the N² time loop, the N² allocation, and the fixed uniform 2× spin each trip the check named in [bench/README.md](bench/README.md). Time and wall at `m3p12n92` compare this tree with one unmodified reference build from the same job (PR base SHA, or `HEAD^` on push). RSS still uses the absolute rows in `bench/baseline.json`. Do not raise a ceiling, `max_exponent`, `R`, or a margin to make a control pass. Do not size a control from a limit. Do not pin a Bend version; CI installs current Bend the same way as `verify`.

## A/B

See [ab/README.md](ab/README.md) and [`ab/protocol.py`](ab/protocol.py).

- ZDT2 **quality** = gens=**250**. gens=**100** is early-stress ([docs/ZDT2_COLLAPSE.md](docs/ZDT2_COLLAPSE.md)).
- C# compare is optional: set `UNSGA3_CS_ROOT` to a checkout **outside** this repo. Do **not** clone Unsga3 into this tree.
- Scripts print `skip: …` when an oracle is missing. **Do not invent IGD / HV / Wilcoxon numbers.**
- Multi-seed IGD + Layer-1 fixture check: `python3 ab/oracle_multiseed.py`, `python3 ab/fixture_check.py` — [docs/ORACLE-MULTISEED.md](docs/ORACLE-MULTISEED.md).
- Catalog IGD (ZDT3/4/6, DTLZ1/3/4/7, short Sphere/Ackley/Rosenbrock): `python3 ab/oracle_catalog.py` — [docs/ORACLE-CATALOG.md](docs/ORACLE-CATALOG.md). ZDT1 / ZDT2 / DTLZ2 budgets stay in `oracle_knobs`. OSY / TNK / C1-DTLZ1 use `constrained_knobs` and [docs/CONSTRAINED-SURFACES.md](docs/CONSTRAINED-SURFACES.md), not the catalog table.

## Hub version cut

The last commit of a shipping PR carries the version bump, the CHANGELOG section, and the content hash printed by `bend src/lib.bend --publish`. Merge that once. Then `bend link unified-nsga-iii@<version> <hash>`, tag `vX.Y.Z`, and the GitHub Release. 0.2.2 is the cleanup cut for the speed dig (#34), which reached main before that commit. 0.2.3 is the same shape: #36–#49 reached main before the version commit.

## Do not

- Mention private product repos or internal application names.
- Silently weaken, delete, or “pass” a law in `LAWS.bend` by changing the claim to match a stub.
- Invent IGD / HV / Wilcoxon numbers.

## Proof wall

`bend PROOF.bend` and `bend src/lib.bend` both exit `0` with **0 `?TODO`** and **0 `@unsafe`** taint (`nth_comp.go` in `src/reference_directions.bend` is structurally fuel-bounded). What the closed proof wall buys is empty-input totality, literal defaults, Nat dimensions, list-length locks, irreflexivity of the coded dominance predicate, a bit-zero copy when crossover or mutation probability is the `0.0` word, and conservation of a niche histogram. It does not buy simplex membership, nondominated-front identity, ASF or intercept values, SBX or polynomial-mutation algebra, tournament order, or IGD.

Laws stay human-owned. Edits that add, weaken, delete, or rewrite `LAWS.bend` or `PROOF.bend` use the schema-change gate in [AGENTS.md](AGENTS.md) (`level:schema` plus a paired `bend PROOF.bend` bench). This tree does not write those files from a loop.

Public “proves” / “resolved” verbs follow [docs/PROOF-SURFACE.md](docs/PROOF-SURFACE.md); the `Laws.niche_count_sum` fixture in [challenges/](challenges/README.md) does not replace `bend PROOF.bend`.
