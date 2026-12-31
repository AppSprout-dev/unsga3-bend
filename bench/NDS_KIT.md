# NDS bench-kit v1.1

Shared non-dominated-sort fixtures from
[AppSprout-dev/unsga3-bench-kit](https://github.com/AppSprout-dev/unsga3-bench-kit).
The pin is [`bench-kit.lock`](../bench-kit.lock): annotated tag `bench-kit-v1.1`
(`0c254c9b2277511f79f639b8d47d5f7cbf3ada2b`) must peel to commit
`677b15b9d50d5a083277a5178518d5e4d932a285`.

This is Seada & Deb U-NSGA-III non-dominated sorting, timed and checked against
the kit protocol. It is not the required `verify` job.

## Local run

```bash
git clone https://github.com/AppSprout-dev/unsga3-bench-kit.git /tmp/unsga3-bench-kit
git -C /tmp/unsga3-bench-kit checkout bench-kit-v1.1
python3 bench/nds_kit.py --kit /tmp/unsga3-bench-kit --out bench/out/nds_kit_results.json
```

The driver fails closed unless `git rev-parse bench-kit-v1.1` matches the locked
tag object, `git rev-parse bench-kit-v1.1^{commit}` matches the locked commit,
`MANIFEST.sha256` matches the pinned hash, and `sha256sum -c MANIFEST.sha256`
succeeds. It then native-builds `bench/nds_kit.bend`, sorts all 148 cases, times
the three `nds/v1/bench/` inputs (3 warmups, 12 timed runs), and writes the kit
results JSON.

`tools/kit_check.py` checks the manifest, fixtures, goldens, and results schema.
It does not compare fronts. Parity follows the kit `PARITY.md` in
`bench/nds_kit.py`. Bend uses set-front comparison: within-front order is not
part of the claim. Declared Bend exceptions are the named case ids in
`DECLARED_EXCEPTIONS`; today that list is only `nan_objectives`. A mismatch on
any other case is unexpected and fails the job. Fixture point values do not
declare an exception. Constraint domination is not an exception.

```bash
python3 bench/test_nds_kit.py
```

Reference timing machine: `DESKTOP-ELN7SGD`. Numbers from any other host are
smoke only and say so in the results `machine` and `toolchain` strings.
