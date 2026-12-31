function nds_kit_clock_ns() {
  return Math.floor(performance.now() * 1e6);
}

io_eff(CID(Clock.ns), nds_kit_clock_ns);
