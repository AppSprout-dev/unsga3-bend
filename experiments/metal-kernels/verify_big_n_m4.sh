#!/usr/bin/env bash
# Opt-in 0.3 Big-N Metal host check for Apple Silicon (macOS Metal).
# Always checks native compilation and `--gpu off --threads 1` vs default
# output parity on src/big_n_smoke.bend. Pass `--bench` on Darwin (M4)
# to run `assoc_array_tailapp.bend --bang` without fabricating numbers.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"
export BEND_NO_TELEMETRY=1
export PATH="$HOME/.bend/bin:$PATH"

OUT_DIR="${OUT_DIR:-$ROOT/ab/out/big_n_m4}"
mkdir -p "$OUT_DIR"

BIN="$OUT_DIR/big_n_smoke"
bend src/big_n_smoke.bend -o "$BIN"

"$BIN" > "$OUT_DIR/smoke_default.txt"
"$BIN" +RTS --gpu off --threads 1 > "$OUT_DIR/smoke_cpu.txt"
diff -u "$OUT_DIR/smoke_default.txt" "$OUT_DIR/smoke_cpu.txt"
cat "$OUT_DIR/smoke_default.txt"

if [ "${1:-}" = "--bench" ]; then
  if [ "$(uname -s)" != "Darwin" ]; then
    echo "skip: --bench Metal hardware benchmark requires macOS Darwin (Apple Silicon), got $(uname -s)"
    exit 0
  fi
  python3 experiments/metal-kernels/run_array_bench.py \
    --mode binary \
    --src assoc_array_tailapp.bend \
    --bang \
    --out-dir "$OUT_DIR/array_tailapp_metal"
  echo "M4 run complete under $OUT_DIR/array_tailapp_metal — inspect results.json before copying any measurement into docs/PERF_NOTES.md."
fi
