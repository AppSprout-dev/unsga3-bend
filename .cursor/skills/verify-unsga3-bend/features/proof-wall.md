# Proof wall

`LAWS.bend` holds 36 human-owned claims, and `PROOF.bend` closes each one with a `def Laws.<name>`. The gate is `bend PROOF.bend`. It must exit 0, show 0 `?TODO`, and report 0 `@unsafe` taint. `nth_comp` in `src/reference_directions.bend` is fuel-bounded, so the Das–Dennis length laws are not an unsafe block.

## Sub-features

- `wall-closed`: every `law X` has exactly one `def Laws.X`, and PROOF.bend has 0 `?TODO`.
- `wall-unsafe-set`: `bend PROOF.bend` and `bend src/lib.bend` both exit 0 with an empty `@unsafe` set.
- `wall-laws-open`: `bend LAWS.bend --check-only` reports one TODO per law.
- `wall-challenge`: `challenges/NicheCountSum.challenge.bend` still has exactly one hole.

## How to get to it (user POV)

- `bend PROOF.bend` (AGENTS.md: run it before committing).
- `bend src/lib.bend` (module graph).
- `bend LAWS.bend --check-only` and `bend challenges/NicheCountSum.challenge.bend`.

## Driving it with bend + ab scripts

Preconditions: `bend` is on PATH. Nothing else is needed.

- **Wall verdict.** Run `python3 .cursor/skills/verify-unsga3-bend/scripts/check_proof_wall.py --evidence "$EVIDENCE/gates"`. The last line is `proof_wall=pass`. The summary line counts laws from `LAWS.bend` (one `def Laws.X` each). On this tree it reads `laws=36 proofs=36 proof_todo=0 proof_unsafe=0 lib_unsafe=0 laws_open=36 challenge_todo=1`.
- **Raw output.** `$EVIDENCE/gates/proofwall_proof.log` and `proofwall_lib.log` each show `rc=0` and `ALL PROOFS CHECK`, with no `TODO found` line and no taint header. `proofwall_laws.log` shows `rc=1` and `36 TODOs found`. `proofwall_challenge.log` shows `rc=1` and `1 TODO found`.
- **Checker self-test.** Run `python3 .cursor/skills/verify-unsga3-bend/scripts/check_proof_wall.py --self-test`. Verdict lines start with `ok`, and the last line is `self_test=pass`. Planted failures also print indented `FAIL` detail; that detail is expected, and no line starts with `BAD`. The cases cover a clean 2.0.40 banner, a clean 2.0.34 banner, a taint list in either historical shape, a type error next to an intact banner, `Error: <msg>`, `- expected` lines, a wrong header count, and temp-dir copies with a planted `?TODO` and a planted type error in `Laws.niche_count_sum`. Those must fail while the clean copy passes.
- **Kernel recheck (optional).** `bend PROOF.bend --verdict` gives the same output and the same empty unsafe list.

## Gotchas

- A type error prints a bare `Error:` followed by `- expected :` / `- observed :` / `Context:` / `Location:` lines. The checker treats any of those lines as a failure.
- A closed wall exits 0 with `ALL PROOFS CHECK`. Exit 1 with `SOME PROOFS FAIL` means taint, a TODO, or a type error. `bend LAWS.bend --check-only` exits 1 on purpose (one TODO per law). Never report "PROOF fails" from that exit code, and never report "PROOF passes" from a missing taint list alone.
- The checker still parses both historical taint layouts. Bend 2.0.34 lists names one per line (`- name`). 2.0.39 lists them comma-separated after `defs that depend on @unsafe:`. Any non-empty set fails the wall. `EXPECTED_PROOF_UNSAFE` and `EXPECTED_LIB_UNSAFE` are empty. Changing them needs the same reviewed reason as a CONTRIBUTING.md "Proof wall" change.
- What the wall buys, and what it doesn't (no simplex membership, front identity, or IGD), is in CONTRIBUTING.md "Proof wall". Public verbs are in docs/PROOF-SURFACE.md. Don't widen them past that.
