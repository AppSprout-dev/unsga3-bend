# NDS bench-kit v1

Shared non-dominated-sort fixtures from
[AppSprout-dev/unsga3-bench-kit](https://github.com/AppSprout-dev/unsga3-bench-kit).
The pin is [`bench-kit.lock`](../bench-kit.lock): tag `bench-kit-v1` must peel
to commit `e1d54a770483606444bb3991fe0a2aa533bad1a6`.

This is Seada & Deb U-NSGA-III non-dominated sorting, timed and checked against
the kit protocol. It is not the required `verify` job.

## Local run

```bash
git clone https://github.com/AppSprout-dev/unsga3-bench-kit.git /tmp/unsga3-bench-kit
git -C /tmp/unsga3-bench-kit checkout bench-kit-v1
python3 bench/nds_kit.py --kit /tmp/unsga3-bench-kit --out bench/out/nds_kit_results.json
```

The driver fails closed unless `git rev-parse bench-kit-v1^{commit}` matches the
lock, `MANIFEST.sha256` matches the pinned hash, and `sha256sum -c MANIFEST.sha256`
succeeds. It then native-builds `bench/nds_kit.bend`, sorts all 148 cases, times
the three `nds/v1/bench/` inputs (3 warmups, 12 timed runs), and writes the kit
results JSON.

`tools/kit_check.py` in v1 checks the manifest, fixtures, and results schema.
It does not compare fronts. Parity follows the kit `PARITY.md` in
`bench/nds_kit.py`. Full C# goldens are pending in v1. Partial goldens from C#
tests are not a full match.

Reference timing machine: `DESKTOP-ELN7SGD`. Numbers from any other host are
smoke only and say so in the results `machine` and `toolchain` strings.
