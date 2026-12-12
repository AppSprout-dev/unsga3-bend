# Opt-in 0.3 Big-N Metal gate + run_big_n smoke driver.
# Registered in ab/check_forensic.py. Checks break-even math (including
# U32-overflow-safe large factors) and bit-identical front parity between
# default CPU `Lib.run`, `Lib.run_big_n(Auto)`, and `Lib.run_big_n(ForceGpu)`.

import Base
import ./individual.bend as Ind
import ./problems.bend as Prob
import ./algorithm.bend as Algo
import ./util.bend as Util
import ./lib.bend as Lib

def check_line(+tag: String, ok: Bool) -> IO(Unit):
  match ok:
    case True{}:
      IO.print("ok " ++ tag)
    case False{}:
      IO.print("FAIL " ++ tag)

def inds_objs_eq(a: List<&2, Ind.Individual>, b: List<&2, Ind.Individual>) -> Bool:
  match a b:
    case Nil{} Nil{}:
      True{}
    case ia <> as ib <> bs:
      Bool.and(Util.f32s_eq(Ind.objectives(ia), Ind.objectives(ib)), inds_objs_eq(as, bs))
    case _ _:
      False{}

def main() -> IO(Unit):
  +prob = Prob.zdt1(30n)
  +cfg = Algo.smoke_zdt1()
  +f_def = Lib.run(prob, cfg)
  +f_auto = Lib.run_big_n(Lib.big_n_auto(), prob, cfg)
  +f_gpu = Lib.run_big_n(Lib.big_n_force_gpu(), prob, cfg)
  do IO<Unit>:
    check_line("big_n_pad_pow2", Bool.and(Nat.is_eq(Lib.pad_pow2(0n), 1n), Bool.and(Nat.is_eq(Lib.pad_pow2(184n), 256n), Nat.is_eq(Lib.pad_pow2(32000n), 32768n))))
    check_line("big_n_gate_small_off", Bool.not(Lib.use_gpu_associate(Lib.big_n_auto(), 184n, 91n, 3n, 1n)))
    check_line("big_n_gate_large_on", Lib.use_gpu_associate(Lib.big_n_auto(), 32000n, 3003n, 3n, 1n))
    check_line("big_n_gate_overflow_safe", Lib.use_gpu_associate(Lib.big_n_auto(), 65536n, 5005n, 10n, 64n))
    check_line("big_n_gate_modes", Bool.and(Bool.not(Lib.use_gpu_associate(Lib.big_n_force_cpu(), 32000n, 3003n, 3n, 1n)), Lib.use_gpu_associate(Lib.big_n_force_gpu(), 8n, 5n, 2n, 1n)))
    check_line("big_n_auto_matches_default", inds_objs_eq(f_auto, f_def))
    check_line("big_n_force_gpu_matches_default", inds_objs_eq(f_gpu, f_def))
    return Unit{}
