// CLOCK_MONOTONIC nanoseconds. IO.now() is this tick divided by 1e6.
Term nds_kit_clock_ns_run(Env e, Term* f, IoWork* w) {
  return (Term)io_tick();
}

static void __attribute__((constructor)) nds_kit_clock_ns_use(void) {
  io_eff(CID(Clock.ns), nds_kit_clock_ns_run);
}
