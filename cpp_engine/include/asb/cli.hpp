#pragma once

#include <ostream>

namespace asb {

inline constexpr const char* ASB_ENGINE_NAME = "arabic_spell_bench_cli";
inline constexpr const char* ASB_ENGINE_VERSION = "0.4.0";
inline constexpr const char* ASB_ENGINE_PHASE = "phase_08_benchmark_engine";

/**
 * Execute the ArabicSpellBench CLI against provided arguments and streams.
 * Separated from main() so CLI commands can be tested directly in unit tests.
 */
int run_cli(int argc, const char* const* argv, std::ostream& out, std::ostream& err);

}  // namespace asb
