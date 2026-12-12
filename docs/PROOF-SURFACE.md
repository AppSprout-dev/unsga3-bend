# Proof surface

Public copy in this repo names the surface that backs a sentence. Three surfaces:

```text
proof_surface ∈ { Lean Comparator pass, Bend PROOF, human RLE }
```

| Surface | What it is |
|---------|------------|
| `Lean Comparator pass` | A named statement whose Comparator challenge config is green (openai/math-style). This tree does not vendor that stack. |
| `Bend PROOF` | `bend PROOF.bend` closes a named `Laws.*` in this repo. |
| `human RLE` | Reviewed lab evidence: an A/B table, a dump, or a measured script. Kernel-unchecked. |

One claim has one surface. A doc page, a yaml catalog, and a challenge file are different layers. Do not collapse them into a fraction of U-NSGA-III “formalized.” The packaged challenge fixtures are `Laws.niche_count_sum` ([challenges/NicheCountSum.SCOPE.md](../challenges/NicheCountSum.SCOPE.md)) and `Laws.das_dennis_comp_sum` ([challenges/DasDennisSum.SCOPE.md](../challenges/DasDennisSum.SCOPE.md)). Other closed laws stay on the wall without a fixture here.

`BendTT recheck` is not a value of this enum until that tooling is what a sentence cites.

## Verb gate

| Public verb | Allowed only if | Else write |
|-------------|-----------------|------------|
| proves / proof / theorem / QED | `Bend PROOF` for a named `Laws.*`, or `Lean Comparator pass` for that named statement | claims / implements / matches oracle on … |
| resolved / settles / solves | Same as proves, **and** a scope doc names the selected statement. Never a family blurb. | the selected-statement sentence, or drop the verb |
| verified / machine-checked | `Bend PROOF` or `Lean Comparator pass` | tested / A/B’d / measured |
| equivalent / matches pymoo / IGD | `human RLE` plus a cited table or script. Never “proved equivalent.” | measured IGD / dump agrees on the fixture |

`closed wall` / `0 ?TODO` means the 40 listed laws. `bend PROOF.bend` and `bend src/lib.bend` both exit 0 with `ALL PROOFS CHECK` and **0 `@unsafe`** ([CONTRIBUTING.md](../CONTRIBUTING.md) "Proof wall"). `nth_comp` in `src/reference_directions.bend` is structurally fuel-bounded, not an unsafe block. It does not mean the algorithm is correct. What that wall buys is empty-input totality, literal defaults, Nat dimensions, list-length locks, irreflexivity and antisymmetry (`Laws.verdict_antisym`) of the coded dominance verdict, constrained split count preservation (`Laws.split_partition_count`), a bit-zero copy when crossover or mutation probability is the `0.0` word, conservation of a niche histogram (`Laws.niche_count_sum`), and exact Das–Dennis composition length and coordinate sum (`Laws.das_dennis_comp_len`, `Laws.das_dennis_comp_sum`). Das–Dennis length laws `Laws.das_dennis_m1_len` and `Laws.das_dennis_len` (closed through `comps_all_len` and `das_ge2_len`) stay `proof_surface: Bend PROOF` for those length claims only. The wall does not buy F32 division simplex exactness, nondominated-front identity, ASF or intercept values, SBX or polynomial-mutation algebra, tournament order, or IGD.

Changing which verbs a doc may use is docs-only. Adding, weakening, or rewriting `LAWS.bend` / `PROOF.bend`, or adding Jev Choice/Score fields, is the schema-change gate in [AGENTS.md](../AGENTS.md).

## Copy

The Bend proof wall closes `Laws.niche_count_sum` (mid-split niche histogram conservation) and `Laws.das_dennis_comp_sum` (integer Das–Dennis composition sum to `p`) (`proof_surface: Bend PROOF`). [NicheCountSum.SCOPE.md](../challenges/NicheCountSum.SCOPE.md) and [DasDennisSum.SCOPE.md](../challenges/DasDennisSum.SCOPE.md) name those equalities. Niche-tie policy, ASF geometry, F32 division rounding, IGD, Run-front identity, and algorithm correctness sit outside them.

Refuse the family blurb: “unsga3-bend proves U-NSGA-III”, “niching is resolved”, “formally equivalent to pymoo.”

IGD and pymoo dumps stay `human RLE` and cite the table: [EQUIVALENCE.md](EQUIVALENCE.md), [ORACLE-MULTISEED.md](ORACLE-MULTISEED.md), [ORACLE-CATALOG.md](ORACLE-CATALOG.md).
