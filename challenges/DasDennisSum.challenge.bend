# Trusted challenge surface for Laws.das_dennis_comp_sum.
# The closure is PROOF.bend (`def Laws.das_dennis_comp_sum`). This file is the
# hole: it restates the contract and does not prove it. Do not import it
# from PROOF.bend. Do not weaken LAWS.bend to match a stub.

import Base
import ../src/reference_directions.bend as Refs
import ../src/util.bend as Util

# LAW: for positive objective count 1+m, nth_comp sums to p (simplex partition invariant)
law das_dennis_comp_sum:
  for +m: Nat
  for +p: Nat
  for +k: Nat
  {Util.nats_sum(Refs.nth_comp(1n+m, p, k)) == p : Nat}

# Hole. Not a second proof.
def das_dennis_comp_sum(m, p, k):
  ?TODO
