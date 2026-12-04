# Problem catalog and constraints

Named problems live in `src/problems.bend`. The catalog smoke covers ZDT3, ZDT4, ZDT6, DTLZ1, DTLZ3, DTLZ4, DTLZ7, Sphere, Ackley, and Rosenbrock. ZDT1, ZDT2, and DTLZ2 stay on the oracle knobs (the IGD yardstick). OSY, TNK, and C1-DTLZ1 use Deb constraint-domination. The smoke drivers check dimensions, box ends, `Evaluate(x=0.5)`, a DTLZ3 axis clamp, and short seeded Runs. None of this measures IGD.

## Sub-features

- `cat-smoke`: `bend src/catalog_smoke.bend` prints an `axis dtlz3 …` line, then `eval …`, `box …`, and `run … len=4 nd=…` for each of the ten catalog names above. It does not run ZDT1, ZDT2, or DTLZ2.
- `cat-tests`: `ab/test_catalog_smoke.py` and `ab/test_catalog_protocol.py` pass.
- `cons-smoke`: `ab/test_constrained_smoke.py` (native `src/constrained_smoke.bend`) checks formulas, survival ideal / CV / `lnk`, and short Runs.
- `cons-budget`: `ab/test_constrained_budget.py` passes.
- `dump-defaults`: `ab/test_dump_defaults.py` confirms omitted DTLZ2 pop/gens are 92/150 and catalog omissions stay smoke.
- `gd-plus`: `ab/test_gd_plus.py` hand-checks GD, GD+, and IGD+ in `ab/indicators.py`. No Bend run and no measured IGD.

## How to get to it (user POV)

- `bend src/catalog_smoke.bend`.
- `python3 ab/dump_bend_run.py --native --problem <name> …` (ab/README.md "Scripts").

## Driving it with bend + ab scripts

Preconditions: doctor passes. The constrained tests build natively, so they need clang.

- **Gates.** Run `scripts/gates.sh`. Rows `catalog_smoke`, `catalog_smoke_t`, `catalog_proto_t`, `gd_plus_t`, `constrained_t`, `constr_budget_t`, and `dump_defaults` all read `pass`. Python logs end in `OK`. `catalog_smoke` starts with `axis dtlz3 …` and ends with `run rosenbrock …`.
- **Catalog IGD (optional, long).** `python3 ab/oracle_catalog.py` and `python3 ab/oracle_constrained.py` print `igd=` or `skip:` per cell. Compare them by hand with docs/ORACLE-CATALOG.md and docs/CONSTRAINED-SURFACES.md. No helper does that comparison yet.

## Gotchas

- The constrained tests take about 10 s each because they compile natively.
- Catalog budgets (`catalog_knobs`) and constrained budgets (`constrained_knobs`) are separate from the ZDT1/ZDT2/DTLZ2 protocol. Don't compare them with ORACLE-MULTISEED cells.
