# Das–Dennis composition sum conservation

Selected statement: `Laws.das_dennis_comp_sum` in [`LAWS.bend`](../LAWS.bend), closed by `def Laws.das_dennis_comp_sum` in [`PROOF.bend`](../PROOF.bend).

`proof_surface: Bend PROOF`.

## What this statement asserts

For every objective count offset `m` (`M = 1 + m`), partition count `p`, and composition index `k`:

```text
nats_sum(Refs.nth_comp(1n + m, p, k)) == p
```

`Refs.nth_comp` in [`src/reference_directions.bend`](../src/reference_directions.bend) returns a length-`M` composition of `p` in `C# ReferenceDirections.DasDennis` DFS order under explicit fuel termination (`0 @unsafe`). `das_dennis_comp_sum` proves that the emitted integer grid coordinates sum to `p` for all inputs (alongside `Laws.das_dennis_comp_len` which proves length `m`).

The challenge file restates that proposition and leaves it open. The closure is the named def in `PROOF.bend`. Running `bend` on the challenge file reports one `?TODO`. That hole is the fixture. It is not a second proof.

## Outside this statement

- Floating-point division `F32.from_nat(i) / F32.from_nat(p)` rounding (`to_dir`) and unit-L1 `F32` exactness.
- Combinatorial enumeration bijection across `k ∈ [0, count(M, p))` or exact DFS order equality against C#.
- Niche association, perpendicular distances, hyperplanes, IGD, or Run-front identity.

## Where it is checked

| Result | Surface | Role |
|--------|---------|------|
| Das–Dennis composition sum | [`DasDennisSum.challenge.bend`](DasDennisSum.challenge.bend) | Trusted statement. Hole (`?TODO`). |
| `Laws.das_dennis_comp_sum` | [`PROOF.bend`](../PROOF.bend) | Closure. |
| Machine index | [`DasDennisSum.json`](DasDennisSum.json) | Points the statement at the named theorem and at `bend PROOF.bend`. |

Gate: `bend PROOF.bend`. These files do not replace the wall.
