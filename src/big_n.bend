# Opt-in 0.3 Big-N Metal dispatch gate & uniform Array<F32> associate kernel.
#
# Default `Algorithm.run` / `Lib.run` and `Survival.associate` are untouched
# and stay 100% CPU with zero `!` calls. Callers opt in via `BigN.run_big_n`
# or `Lib.run_big_n(mode, prob, cfg)`:
# - Only `pad_pow2(n_pop) * n_dirs * n_obj * (3 + inflate) >= 300_000_000`
#   under `Auto{}` (or `ForceGpu{}`) dispatches `!` tail-loop `Array.clone`
#   associate (`map_arr_tailapp.go!`) with the `#1393` two-tail-loop append.
# - Divergent NDS, normalization, last-front niching, tournament, and SBX/PM
#   all stay on CPU so RNG order and seed=1 fronts stay unchanged.

import Base
import ./individual.bend as Ind
import ./non_dominated_sort.bend as NDS
import ./normalization.bend as Norm
import ./problems.bend as Prob
import ./bounds.bend as Bounds
import ./rng.bend as Rng
import ./survival.bend as Surv
import ./tournament.bend as Tour
import ./algorithm.bend as Algo
import ./util.bend as Util

type BigNMode is Data:
  Auto{}
  ForceCpu{}
  ForceGpu{}

def auto() -> BigNMode:
  Auto{}

def force_cpu() -> BigNMode:
  ForceCpu{}

def force_gpu() -> BigNMode:
  ForceGpu{}

def pad_pow2.go(fuel: Nat, +need: Nat, +cap: Nat, lt: Bool) -> Nat:
  match fuel lt:
    case 0n False{}:
      cap
    case 0n True{}:
      cap
    case 1n+p False{}:
      cap
    case 1n+p True{}:
      +cap2 = Nat.add(cap, cap)
      pad_pow2.go(p, need, cap2, Nat.is_lt(cap2, need))

def pad_pow2(+n: Nat) -> Nat:
  +m = Nat.max(n, 1n)
  pad_pow2.go(32n, m, 1n, Nat.is_lt(1n, m))

def big_n_threshold() -> Nat:
  300000000n

# Ceil(num / max(den, 1)): avoids overflowing products when comparing
# `pad_pow2(n_pop) * n_dirs * n_obj * (3 + inflate) >= 300_000_000`.
def ceil_div(num: Nat, +den: Nat) -> Nat:
  match num:
    case 0n:
      0n
    case 1n+k:
      Nat.add(Nat.div(k, Nat.max(den, 1n)), 1n)

def use_gpu_associate.nonzero(+n_pop: Nat, +n_dirs: Nat, +n_obj: Nat, +inflate: Nat) -> Bool:
  +t1 = ceil_div(big_n_threshold(), Nat.add(3n, inflate))
  +t2 = ceil_div(t1, n_obj)
  +t3 = ceil_div(t2, n_dirs)
  Nat.is_ge(pad_pow2(n_pop), t3)

def use_gpu_associate.auto(+n_pop: Nat, +n_dirs: Nat, +n_obj: Nat, +inflate: Nat, ok: Bool) -> Bool:
  match ok:
    case False{}:
      False{}
    case True{}:
      use_gpu_associate.nonzero(n_pop, n_dirs, n_obj, inflate)

def use_gpu_associate.by(mode: BigNMode, +n_pop: Nat, +n_dirs: Nat, +n_obj: Nat, +inflate: Nat, +ok: Bool) -> Bool:
  match mode:
    case ForceCpu{}:
      False{}
    case ForceGpu{}:
      ok
    case Auto{}:
      use_gpu_associate.auto(n_pop, n_dirs, n_obj, inflate, ok)

def use_gpu_associate(+mode: BigNMode, +n_pop: Nat, +n_dirs: Nat, +n_obj: Nat, +inflate: Nat) -> Bool:
  use_gpu_associate.by(mode, n_pop, n_dirs, n_obj, inflate, Bool.and(Nat.is_gt(n_pop, 0n), Bool.and(Nat.is_gt(n_dirs, 0n), Nat.is_gt(n_obj, 0n))))

# bendlang/bend#1393 workaround: replace non-tail `List.append` inside `!` map
# joins with two tail-recursive reverse loops (`assoc_array_tailapp.bend`).
def tail_append_asg(lo: List<&2, Surv.Assignment>, hi: List<&2, Surv.Assignment>) -> List<&2, Surv.Assignment>:
  List.reverse.go(&2, Surv.Assignment, List.reverse(&2, Surv.Assignment, lo), hi)

def map_arr_tailapp.after_clone(
  rec_lo: Array<F32> -> List<&2, Surv.Assignment>,
  rec_hi: Array<F32> -> List<&2, Surv.Assignment>,
  pair: Array<F32> & Array<F32>
) -> List<&2, Surv.Assignment>:
  (d1, d2) = pair
  lo hi = rec_lo(d1) rec_hi(d2)
  tail_append_asg(lo, hi)

def map_arr_tailapp.go(
  +dirs_list: List<&2, List<&2, F32>>,
  +m: Nat,
  +r: Nat,
  +chunk: Nat,
  +fuel: Nat,
  dirs: Array<F32>,
  +pop: List<&2, Ind.Individual>,
  +F: List<&2, List<&2, F32>>,
  split: Bool
) -> List<&2, Surv.Assignment>:
  match fuel split:
    case 0n True{}:
      Surv.seq_pop_arr(pop, dirs_list, m, r, dirs, F)
    case 0n False{}:
      Surv.seq_pop_arr(pop, dirs_list, m, r, dirs, F)
    case 1n+p False{}:
      Surv.seq_pop_arr(pop, dirs_list, m, r, dirs, F)
    case 1n+p True{}:
      +n = Util.list_len(Ind.Individual, pop)
      +c = Nat.max(chunk, 1n)
      +mid = Nat.div(n, 2n)
      map_arr_tailapp.after_clone(
        (d1 => map_arr_tailapp.go(dirs_list, m, r, chunk, p, d1, List.take(&2, Ind.Individual, pop, mid), List.take(&2, List<&2, F32>, F, mid), Nat.is_gt(mid, c))),
        (d2 => map_arr_tailapp.go(dirs_list, m, r, chunk, p, d2, List.drop(&2, Ind.Individual, pop, mid), List.drop(&2, List<&2, F32>, F, mid), Nat.is_gt(Nat.sub(n, mid), c))),
        Array.clone(F32, dirs)
      )

def associate_arr_bang(+pop: List<&2, Ind.Individual>, +F: List<&2, List<&2, F32>>, +dirs: List<&2, List<&2, F32>>, +m: Nat, +r: Nat) -> List<&2, Surv.Assignment>:
  +n = Util.list_len(Ind.Individual, pop)
  Util.list_take_pad(
    Surv.Assignment,
    Surv.MkAssignment{0n, 0.0, 0n},
    map_arr_tailapp.go!(dirs, m, r, 32n, n, Surv.arr_pack_dirs(dirs), pop, F, Nat.is_gt(n, 32n)),
    n
  )

def associate_raw_big_n.dispatch(
  +pop: List<&2, Ind.Individual>,
  +F: List<&2, List<&2, F32>>,
  +dirs: List<&2, List<&2, F32>>,
  +m: Nat,
  +r: Nat,
  use_bang: Bool
) -> List<&2, Surv.Assignment>:
  match use_bang:
    case True{}:
      associate_arr_bang(pop, F, dirs, m, r)
    case False{}:
      Surv.associate_raw(pop, F, dirs)

def associate_raw_big_n(
  +mode: BigNMode,
  +pop: List<&2, Ind.Individual>,
  +F: List<&2, List<&2, F32>>,
  +dirs: List<&2, List<&2, F32>>,
  +inflate: Nat
) -> List<&2, Surv.Assignment>:
  match pop:
    case Nil{}:
      Nil{}
    case +h <> +t:
      +pop2 = {h <> t : List<&2, Ind.Individual>}
      +n = Util.list_len(Ind.Individual, pop2)
      +r = Util.list_len(List<&2, F32>, dirs)
      +m = Surv.dirs_uniform(dirs)
      +want_gpu = Bool.and(Nat.is_gt(m, 0n), use_gpu_associate(mode, n, r, m, inflate))
      associate_raw_big_n.dispatch(pop2, F, dirs, m, r, want_gpu)

def associate_big_n(
  +mode: BigNMode,
  +pop: List<&2, Ind.Individual>,
  +F: List<&2, List<&2, F32>>,
  +dirs: List<&2, List<&2, F32>>,
  +inflate: Nat
) -> List<&2, Surv.Assignment>:
  +raw = associate_raw_big_n(mode, pop, F, dirs, inflate)
  Surv.with_counts(Surv.count_asg(raw, Util.zeros_nat(Util.list_len(List<&2, F32>, dirs))), raw)

def associate_feas_big_n(
  +mode: BigNMode,
  +pop: List<&2, Ind.Individual>,
  +F: List<&2, List<&2, F32>>,
  +dirs: List<&2, List<&2, F32>>,
  +inflate: Nat
) -> List<&2, Surv.Assignment>:
  +raw = associate_raw_big_n(mode, pop, F, dirs, inflate)
  Surv.with_counts(Surv.count_asg(Surv.keep_feas_asgs(pop, raw), Util.zeros_nat(Util.list_len(List<&2, F32>, dirs))), raw)

def select_st_big_n.with(
  +mode: BigNMode,
  +pop: List<&2, Ind.Individual>,
  +target: Nat,
  +dirs: List<&2, List<&2, F32>>,
  +fronts: List<&2, List<&2, Nat>>,
  pair: Norm.State & List<&2, List<&2, F32>>,
  rng: Rng.State
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  (st, F) = pair
  +n = Util.list_len(Ind.Individual, pop)
  +want = Util.nat_min(target, n)
  Surv.select_st.after(
    st,
    pop,
    Surv.size_lock.rng(want, n, Surv.fill.wrap.rng(fronts, target, associate_big_n(mode, pop, F, dirs, 1n), Util.list_len(List<&2, F32>, dirs), rng))
  )

def select_st_big_n.big(
  +mode: BigNMode,
  +pop: List<&2, Ind.Individual>,
  +target: Nat,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State,
  rng: Rng.State
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  +fronts = NDS.sort(pop)
  select_st_big_n.with(mode, pop, target, dirs, fronts, Norm.normalize_nd(state, pop, Surv.front0(fronts)), rng)

def select_st_big_n.dirs(
  +mode: BigNMode,
  +pop: List<&2, Ind.Individual>,
  +target: Nat,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State,
  rng: Rng.State,
  empty_dirs: Bool
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  match empty_dirs:
    case True{}:
      Surv.select_st.take(pop, target, state, rng)
    case False{}:
      select_st_big_n.big(mode, pop, target, dirs, state, rng)

def feas_keep_big_n.on(
  +mode: BigNMode,
  +feas: List<&2, Ind.Individual>,
  +target: Nat,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State,
  rng: Rng.State,
  fits: Bool
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  match fits:
    case True{}:
      Surv.feas_keep.st.fit(feas, state, rng)
    case False{}:
      select_st_big_n.dirs(mode, feas, target, dirs, state, rng, List.is_empty(&2, List<&2, F32>, dirs))

def feas_keep_big_n(
  +mode: BigNMode,
  +feas: List<&2, Ind.Individual>,
  +target: Nat,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State,
  rng: Rng.State
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  feas_keep_big_n.on(mode, feas, target, dirs, state, rng, Nat.is_le(Util.list_len(Ind.Individual, feas), target))

def select_st_big_n.constrained.feas(
  +mode: BigNMode,
  feas: List<&2, Ind.Individual>,
  +rows: List<&2, Surv.CvRow>,
  +target: Nat,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State,
  rng: Rng.State
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  match feas:
    case Nil{}:
      (state, Surv.take_clear(rows, target), rng)
    case h <> t:
      Surv.select_st.constrained.kept(rows, target, feas_keep_big_n(mode, h <> t, target, dirs, state, rng))

def select_st_big_n.constrained.from(
  +mode: BigNMode,
  +sp: Surv.Split,
  +target: Nat,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State,
  rng: Rng.State
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  select_st_big_n.constrained.feas(mode, Surv.split_feas(sp), Surv.split_rows(sp), target, dirs, state, rng)

def select_st_big_n.constrained(
  +mode: BigNMode,
  +pop: List<&2, Ind.Individual>,
  +target: Nat,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State,
  rng: Rng.State
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  select_st_big_n.constrained.from(mode, Surv.split.go(pop, 0n), target, dirs, state, rng)

def select_st_big_n.large(
  +mode: BigNMode,
  +pop: List<&2, Ind.Individual>,
  +target: Nat,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State,
  rng: Rng.State,
  bad: Bool
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  match bad:
    case False{}:
      select_st_big_n.dirs(mode, pop, target, dirs, state, rng, List.is_empty(&2, List<&2, F32>, dirs))
    case True{}:
      select_st_big_n.constrained(mode, pop, target, dirs, state, rng)

def select_st_big_n.by(
  +mode: BigNMode,
  +pop: List<&2, Ind.Individual>,
  +target: Nat,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State,
  rng: Rng.State,
  small: Bool
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  match small:
    case True{}:
      (state, pop, rng)
    case False{}:
      select_st_big_n.large(mode, pop, target, dirs, state, rng, Surv.any_infeas(pop))

def select_st_big_n(
  +mode: BigNMode,
  +combined: List<&2, Ind.Individual>,
  +target_size: Nat,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State,
  rng: Rng.State
) -> Norm.State & List<&2, Ind.Individual> & Rng.State:
  +n = Util.list_len(Ind.Individual, combined)
  select_st_big_n.by(mode, combined, target_size, dirs, state, rng, Nat.is_le(n, target_size))

def prepare_big_n.assign(
  +mode: BigNMode,
  +dirs: List<&2, List<&2, F32>>,
  +ranked: List<&2, Ind.Individual>,
  +F: List<&2, List<&2, F32>>,
  mixed: Bool
) -> List<&2, Ind.Individual>:
  match mixed:
    case True{}:
      Tour.stamp_asgs_mixed(ranked, associate_feas_big_n(mode, ranked, F, dirs, 1n))
    case False{}:
      Tour.stamp_asgs(ranked, associate_big_n(mode, ranked, F, dirs, 1n))

def prepare_big_n.with(
  +mode: BigNMode,
  +dirs: List<&2, List<&2, F32>>,
  +pop: List<&2, Ind.Individual>,
  +fronts: List<&2, List<&2, Nat>>,
  pair: Norm.State & List<&2, List<&2, F32>>
) -> Norm.State & List<&2, Ind.Individual>:
  (st, F) = pair
  +ranked = Tour.stamp_ranks(fronts, pop, 0n)
  +mixed = Bool.and(Norm.has_infeas(ranked), Norm.has_feas(ranked))
  (st, prepare_big_n.assign(mode, dirs, ranked, F, mixed))

def prepare_big_n(
  +mode: BigNMode,
  +pop: List<&2, Ind.Individual>,
  +dirs: List<&2, List<&2, F32>>,
  state: Norm.State
) -> Norm.State & List<&2, Ind.Individual>:
  +fronts = NDS.sort(pop)
  prepare_big_n.with(mode, dirs, pop, fronts, Norm.normalize_nd_cv(state, pop, Surv.front0(fronts)))

type BigHold is Data:
  BH{
    st: Norm.State
    xs: List<&2, Ind.Individual>
    rng: Rng.State
  }

def big_hold_pop(h: BigHold) -> List<&2, Ind.Individual>:
  match h:
    case BH{st, xs, rng}:
      xs

def one_gen_big_n.prep(+rng: Rng.State, pair: Norm.State & List<&2, Ind.Individual>) -> BigHold:
  (st, xs) = pair
  BH{st, xs, rng}

def one_gen_big_n.s(+mode: BigNMode, +cfg: Algo.Config, trip: Norm.State & List<&2, Ind.Individual> & Rng.State) -> BigHold:
  (st, xs, rng) = trip
  one_gen_big_n.prep(rng, prepare_big_n(mode, xs, Algo.cfg_dirs(cfg), st))

def one_gen_big_n.o(
  +mode: BigNMode,
  +prob: Prob.Problem,
  +cfg: Algo.Config,
  +pop: List<&2, Ind.Individual>,
  +state: Norm.State,
  trip: Rng.State & List<&2, Ind.Individual>
) -> BigHold:
  (rng2, offs) = trip
  one_gen_big_n.s(
    mode,
    cfg,
    select_st_big_n(
      mode,
      List.append(&2, Ind.Individual, pop, Prob.evaluate_all(prob, offs)),
      Algo.cfg_pop(cfg),
      Algo.cfg_dirs(cfg),
      state,
      rng2
    )
  )

def one_gen_big_n.p(
  +mode: BigNMode,
  +prob: Prob.Problem,
  +cfg: Algo.Config,
  +pop: List<&2, Ind.Individual>,
  +state: Norm.State,
  trip: Rng.State & List<&2, Ind.Individual>
) -> BigHold:
  (rng1, parents) = trip
  one_gen_big_n.o(mode, prob, cfg, pop, state, Algo.create_offspring(prob, pop, parents, Algo.cfg_pop(cfg), rng1, Algo.cfg_elim(cfg)))

def one_gen_big_n(+mode: BigNMode, +prob: Prob.Problem, +cfg: Algo.Config, hold: BigHold) -> BigHold:
  match hold:
    case BH{st, +xs, rng}:
      one_gen_big_n.p(mode, prob, cfg, xs, st, Tour.select_parents(Algo.cfg_mode(cfg), xs, Algo.cfg_pop(cfg), rng))

def gen_loop_big_n(fuel: Nat, hold: BigHold, +mode: BigNMode, +prob: Prob.Problem, +cfg: Algo.Config) -> List<&2, Ind.Individual>:
  match fuel hold:
    case 0n h:
      big_hold_pop(h)
    case 1n+g h:
      gen_loop_big_n(g, one_gen_big_n(mode, prob, cfg, h), mode, prob, cfg)

def run_big_n.after_prep(+mode: BigNMode, +prob: Prob.Problem, +cfg: Algo.Config, rng: Rng.State, pair: Norm.State & List<&2, Ind.Individual>) -> List<&2, Ind.Individual>:
  (st1, pop1) = pair
  gen_loop_big_n(Algo.cfg_gens(cfg), BH{st1, pop1, rng}, mode, prob, cfg)

def run_big_n.go(+mode: BigNMode, +prob: Prob.Problem, +cfg: Algo.Config, pair: Rng.State & List<&2, Ind.Individual>) -> List<&2, Ind.Individual>:
  (rng, raw) = pair
  run_big_n.after_prep(mode, prob, cfg, rng, prepare_big_n(mode, Prob.evaluate_all(prob, raw), Algo.cfg_dirs(cfg), Norm.new_state(Prob.n_obj(prob))))

def run_big_n.sized(+mode: BigNMode, +prob: Prob.Problem, +cfg: Algo.Config, n: Nat) -> List<&2, Ind.Individual>:
  match n:
    case 0n:
      Nil{}
    case 1n+p:
      run_big_n.go(mode, prob, cfg, Algo.init_pop(prob, 1n+p, Rng.from_nat(Algo.cfg_seed(cfg))))

def run_big_n(+mode: BigNMode, +prob: Prob.Problem, +cfg: Algo.Config) -> List<&2, Ind.Individual>:
  +n = Algo.cfg_pop(cfg)
  Util.list_take_pad(Ind.Individual, Ind.from_objectives(Nil{}), run_big_n.sized(mode, prob, cfg, n), n)

def one_gen_big_n_with.o(
  ~eval: @+x:List<&2, F32> -> Prob.Scored,
  +mode: BigNMode,
  +cfg: Algo.Config,
  +pop: List<&2, Ind.Individual>,
  +state: Norm.State,
  trip: Rng.State & List<&2, Ind.Individual>
) -> BigHold:
  (rng2, offs) = trip
  one_gen_big_n.s(
    mode,
    cfg,
    select_st_big_n(
      mode,
      List.append(&2, Ind.Individual, pop, Prob.evaluate_all_with(~eval, offs)),
      Algo.cfg_pop(cfg),
      Algo.cfg_dirs(cfg),
      state,
      rng2
    )
  )

def one_gen_big_n_with.p(
  ~eval: @+x:List<&2, F32> -> Prob.Scored,
  +mode: BigNMode,
  +box: Bounds.Box,
  +cfg: Algo.Config,
  +pop: List<&2, Ind.Individual>,
  +state: Norm.State,
  trip: Rng.State & List<&2, Ind.Individual>
) -> BigHold:
  (rng1, parents) = trip
  one_gen_big_n_with.o(~eval, mode, cfg, pop, state, Algo.create_offspring_box(box, pop, parents, Algo.cfg_pop(cfg), rng1, Algo.cfg_elim(cfg)))

def one_gen_big_n_with(
  ~eval: @+x:List<&2, F32> -> Prob.Scored,
  +mode: BigNMode,
  +box: Bounds.Box,
  +cfg: Algo.Config,
  hold: BigHold
) -> BigHold:
  match hold:
    case BH{st, +xs, rng}:
      one_gen_big_n_with.p(~eval, mode, box, cfg, xs, st, Tour.select_parents(Algo.cfg_mode(cfg), xs, Algo.cfg_pop(cfg), rng))

def gen_loop_big_n_with(
  ~eval: @+x:List<&2, F32> -> Prob.Scored,
  fuel: Nat,
  hold: BigHold,
  +mode: BigNMode,
  +box: Bounds.Box,
  +cfg: Algo.Config
) -> List<&2, Ind.Individual>:
  match fuel hold:
    case 0n h:
      big_hold_pop(h)
    case 1n+g h:
      gen_loop_big_n_with(~eval, g, one_gen_big_n_with(~eval, mode, box, cfg, h), mode, box, cfg)

def run_big_n_with.after_prep(
  ~eval: @+x:List<&2, F32> -> Prob.Scored,
  +mode: BigNMode,
  +box: Bounds.Box,
  +cfg: Algo.Config,
  rng: Rng.State,
  pair: Norm.State & List<&2, Ind.Individual>
) -> List<&2, Ind.Individual>:
  (st1, pop1) = pair
  gen_loop_big_n_with(~eval, Algo.cfg_gens(cfg), BH{st1, pop1, rng}, mode, box, cfg)

def run_big_n_with.go(
  ~eval: @+x:List<&2, F32> -> Prob.Scored,
  +mode: BigNMode,
  +box: Bounds.Box,
  +cfg: Algo.Config,
  pair: Rng.State & List<&2, Ind.Individual>
) -> List<&2, Ind.Individual>:
  (rng, raw) = pair
  run_big_n_with.after_prep(~eval, mode, box, cfg, rng, prepare_big_n(mode, Prob.evaluate_all_with(~eval, raw), Algo.cfg_dirs(cfg), Norm.new_state(Bounds.n_obj(box))))

def run_big_n_with.sized(
  ~eval: @+x:List<&2, F32> -> Prob.Scored,
  +mode: BigNMode,
  +box: Bounds.Box,
  +cfg: Algo.Config,
  n: Nat
) -> List<&2, Ind.Individual>:
  match n:
    case 0n:
      Nil{}
    case 1n+p:
      run_big_n_with.go(~eval, mode, box, cfg, Algo.init_pop_box(box, 1n+p, Rng.from_nat(Algo.cfg_seed(cfg))))

def run_big_n_with(
  ~eval: @+x:List<&2, F32> -> Prob.Scored,
  +mode: BigNMode,
  +box: Bounds.Box,
  +cfg: Algo.Config
) -> List<&2, Ind.Individual>:
  +n = Algo.cfg_pop(cfg)
  Util.list_take_pad(Ind.Individual, Ind.from_objectives(Nil{}), run_big_n_with.sized(~eval, mode, box, cfg, n), n)
