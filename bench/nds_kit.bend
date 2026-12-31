# NDS bench-kit harness. Loads one nds-fixture v1 file, runs
# NonDominatedSort.sort, and either prints fronts or times the sort.
# Clock is CLOCK_MONOTONIC nanoseconds (Clock.ns). File I/O and parse
# sit outside the timed region.
#
#   nds_kit sort <file.nds>
#   nds_kit time <file.nds>
#
# sort prints one JSON array of fronts (0-based indices).
# time prints 12 nanosecond samples, one per line, after 3 warmup sorts.

import Base
import ../src/individual.bend as Ind
import ../src/non_dominated_sort.bend as NDS
import ../src/util.bend as Util

def Clock.ns() -> IO(Nat):
  import "./nds_kit_clock.c"
  import "./nds_kit_clock.js"

def die_u(msg: String) -> IO(Unit):
  IO.die(Unit, 1, msg)

def push_tok(cur: List<&2, Char>, acc: List<&2, String>) -> List<&2, String>:
  match cur:
    case Nil{}:
      acc
    case h <> t:
      String.from_list(List.reverse(&2, Char, {h <> t : List<&2, Char>})) <> acc

def tokenize.comment(cs: List<&2, Char>, commenting: Bool, cur: List<&2, Char>, acc: List<&2, String>) -> List<&2, String>:
  match cs:
    case Nil{}:
      match commenting:
        case True{}:
          List.reverse(&2, String, acc)
        case False{}:
          List.reverse(&2, String, push_tok(cur, acc))
    case h <> t:
      match h:
        case ' ':
          match commenting:
            case True{}:
              tokenize.comment(t, True{}, cur, acc)
            case False{}:
              tokenize.comment(t, False{}, Nil{}, push_tok(cur, acc))
        case '\t':
          match commenting:
            case True{}:
              tokenize.comment(t, True{}, cur, acc)
            case False{}:
              tokenize.comment(t, False{}, Nil{}, push_tok(cur, acc))
        case '\r':
          match commenting:
            case True{}:
              tokenize.comment(t, True{}, cur, acc)
            case False{}:
              tokenize.comment(t, False{}, Nil{}, push_tok(cur, acc))
        case '\n':
          match commenting:
            case True{}:
              tokenize.comment(t, False{}, Nil{}, acc)
            case False{}:
              tokenize.comment(t, False{}, Nil{}, push_tok(cur, acc))
        case '#':
          match commenting:
            case True{}:
              tokenize.comment(t, True{}, cur, acc)
            case False{}:
              tokenize.comment(t, True{}, Nil{}, push_tok(cur, acc))
        case _:
          match commenting:
            case True{}:
              tokenize.comment(t, True{}, cur, acc)
            case False{}:
              tokenize.comment(t, False{}, h <> cur, acc)

def tokenize(s: String) -> List<&2, String>:
  tokenize.comment(String.to_list(s), False{}, Nil{}, Nil{})

def parse_f32.got(got: Maybe<&2, F32>) -> IO(F32):
  match got:
    case None{}:
      IO.die(F32, 1, "bad float token")
    case Some{x}:
      IO.pure(F32, x)

def parse_f32(tok: String) -> IO(F32):
  parse_f32.got(F32.read(tok))

def parse_nat.got(got: Maybe<&2, Nat>) -> IO(Nat):
  match got:
    case None{}:
      IO.die(Nat, 1, "bad integer token")
    case Some{n}:
      IO.pure(Nat, n)

def parse_nat(tok: String) -> IO(Nat):
  parse_nat.got(Nat.read(tok))

def parse_f32s(toks: List<&2, String>) -> IO(List<&2, F32>):
  match toks:
    case Nil{}:
      IO.pure(List<&2, F32>, Nil{})
    case h <> t:
      do IO<List<&2, F32>>:
        x : F32 <- parse_f32(h)
        xs : List<&2, F32> <- parse_f32s(t)
        return (x <> xs : List<&2, F32>)

def drop_last.rev(xs: List<&2, F32>) -> List<&2, F32>:
  match xs:
    case Nil{}:
      Nil{}
    case h <> t:
      t

def drop_last(xs: List<&2, F32>) -> List<&2, F32>:
  List.reverse(&2, F32, drop_last.rev(List.reverse(&2, F32, xs)))

def last_f32.rev(xs: List<&2, F32>) -> F32:
  match xs:
    case Nil{}:
      0.0
    case h <> t:
      h

def last_f32(xs: List<&2, F32>) -> F32:
  last_f32.rev(List.reverse(&2, F32, xs))

def ind_of(+vals: List<&2, F32>) -> Ind.Individual:
  Ind.MkIndividual{Nil{}, drop_last(vals), Nil{}, last_f32(vals), 0n, 0n, 0n, 0.0, True{}, False{}}

def chunk.walk(vals: List<&2, F32>, left_pts: Nat, left_in: Nat, +width: Nat, cur: List<&2, F32>, acc: List<&2, Ind.Individual>) -> IO(List<&2, Ind.Individual>):
  match vals:
    case Nil{}:
      match left_pts:
        case 0n:
          IO.pure(List<&2, Ind.Individual>, List.reverse(&2, Ind.Individual, acc))
        case 1n+p:
          IO.die(List<&2, Ind.Individual>, 1, "missing point values")
    case h <> t:
      match left_pts:
        case 0n:
          IO.die(List<&2, Ind.Individual>, 1, "extra point values")
        case 1n+p:
          match left_in:
            case 0n:
              IO.die(List<&2, Ind.Individual>, 1, "point width")
            case 1n:
              chunk.walk(t, p, width, width, Nil{}, ind_of(List.reverse(&2, F32, h <> cur)) <> acc)
            case 1n+k:
              chunk.walk(t, 1n+p, k, width, h <> cur, acc)

def chunk_points(vals: List<&2, F32>, +width: Nat, +n: Nat) -> IO(List<&2, Ind.Individual>):
  chunk.walk(vals, n, width, width, Nil{}, Nil{})

def parse_after_n(n: Nat, toks: List<&2, String>) -> IO(List<&2, Ind.Individual>):
  match toks:
    case "m" <> mtok <> rest:
      do IO<List<&2, Ind.Individual>>:
        m : Nat <- parse_nat(mtok)
        vals : List<&2, F32> <- parse_f32s(rest)
        chunk_points(vals, Nat.add(m, 1n), n)
    case _:
      IO.die(List<&2, Ind.Individual>, 1, "expected m <M>")

def parse_tokens(toks: List<&2, String>) -> IO(List<&2, Ind.Individual>):
  match toks:
    case "n" <> ntok <> rest:
      do IO<List<&2, Ind.Individual>>:
        n : Nat <- parse_nat(ntok)
        parse_after_n(n, rest)
    case _:
      IO.die(List<&2, Ind.Individual>, 1, "expected n <N>")

def parse_fixture(text: String) -> IO(List<&2, Ind.Individual>):
  parse_tokens(tokenize(text))

def after_read(got: File & Result<&1, &1, U32 & String, String>) -> IO(String):
  match got:
    case (f, rr):
      do IO<String>:
        text : String <- IO.try(String, IO.pure(Result<&1, &1, U32 & String, String>, rr))
        File.close(f)
        return text

def after_size(got: File & Result<&1, &1, U32 & String, U32>) -> IO(String):
  match got:
    case (f, szr):
      do IO<String>:
        sz : U32 <- IO.try(U32, IO.pure(Result<&1, &1, U32 & String, U32>, szr))
        rd : File & Result<&1, &1, U32 & String, String> <- File.read(f, sz)
        after_read(rd)

def read_file(path: String) -> IO(String):
  do IO<String>:
    f : File <- IO.try(File, File.open(path, "r"))
    got : File & Result<&1, &1, U32 & String, U32> <- File.size(f)
    after_size(got)

def show_nats(xs: List<&2, Nat>) -> String:
  match xs:
    case Nil{}:
      ""
    case n <> Nil{}:
      Nat.show(n)
    case n <> rest:
      Nat.show(n) ++ "," ++ show_nats(rest)

def show_front(xs: List<&2, Nat>) -> String:
  "[" ++ show_nats(xs) ++ "]"

def show_fronts(fs: List<&2, List<&2, Nat>>) -> String:
  match fs:
    case Nil{}:
      ""
    case h <> Nil{}:
      show_front(h)
    case h <> rest:
      show_front(h) ++ "," ++ show_fronts(rest)

def show_json(fs: List<&2, List<&2, Nat>>) -> String:
  "[" ++ show_fronts(fs) ++ "]"

def sink(+pop: List<&2, Ind.Individual>) -> Nat:
  NDS.front_index_count(NDS.sort(pop))

def warmup(+pop: List<&2, Ind.Individual>, +k: Nat) -> Nat:
  match k:
    case 0n:
      0n
    case 1n+p:
      Nat.add(sink(pop), warmup(pop, p))

def time_once(+pop: List<&2, Ind.Individual>) -> IO(Nat):
  do IO<Nat>:
    t0 : Nat <- Clock.ns()
    n : Nat = sink(pop)
    t1 : Nat <- Clock.ns()
    return Nat.add(Nat.sub(t1, t0), Nat.mul(n, 0n))

def time_runs(+pop: List<&2, Ind.Individual>, +k: Nat) -> IO(Unit):
  match k:
    case 0n:
      IO.pure(Unit, Unit{})
    case 1n+p:
      do IO<Unit>:
        dt : Nat <- time_once(pop)
        IO.print(Nat.show(dt))
        time_runs(pop, p)

def load_pop(path: String) -> IO(List<&2, Ind.Individual>):
  do IO<List<&2, Ind.Individual>>:
    text : String <- read_file(path)
    parse_fixture(text)

def run_sort(path: String) -> IO(Unit):
  do IO<Unit>:
    pop : List<&2, Ind.Individual> <- load_pop(path)
    IO.print(show_json(NDS.sort(pop)))

def run_time(path: String) -> IO(Unit):
  do IO<Unit>:
    +pop : List<&2, Ind.Individual> <- load_pop(path)
    w : Nat = warmup(pop, 3n)
    time_runs(pop, 12n)
    IO.print("# sink " ++ Nat.show(w))

def dispatch.time.ok(ok: Bool, path: String) -> IO(Unit):
  match ok:
    case True{}:
      run_time(path)
    case False{}:
      die_u("usage: nds_kit sort|time <file.nds>")

def dispatch.time(mode: String, path: String) -> IO(Unit):
  dispatch.time.ok(String.eq(mode, "time"), path)

def dispatch.path.ok(ok: Bool, +mode: String, path: String) -> IO(Unit):
  match ok:
    case True{}:
      run_sort(path)
    case False{}:
      dispatch.time(mode, path)

def dispatch.path(+mode: String, path: String) -> IO(Unit):
  dispatch.path.ok(String.eq(mode, "sort"), mode, path)

def dispatch.mode(mode: String, rest: List<&1, String>) -> IO(Unit):
  match rest:
    case path <> Nil{}:
      dispatch.path(mode, path)
    case _:
      die_u("usage: nds_kit sort|time <file.nds>")

def dispatch(args: List<&1, String>) -> IO(Unit):
  match args:
    case _ <> mode <> rest:
      dispatch.mode(mode, rest)
    case _:
      die_u("usage: nds_kit sort|time <file.nds>")

def main() -> IO(Unit):
  do IO<Unit>:
    args : List<&1, String> <- IO.args()
    dispatch(args)
