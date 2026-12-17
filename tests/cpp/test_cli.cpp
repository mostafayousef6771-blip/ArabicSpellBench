#include <gtest/gtest.h>

#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "asb/cli.hpp"

namespace {

struct CliCallResult {
    int exit_code = 0;
    std::string out;
    std::string err;
};

CliCallResult invoke_cli(const std::vector<std::string>& args) {
    std::vector<const char*> ptrs;
    ptrs.reserve(args.size());
    for (const auto& s : args) {
        ptrs.push_back(s.c_str());
    }
    std::ostringstream out;
    std::ostringstream err;
    const int rc = asb::run_cli(static_cast<int>(ptrs.size()), ptrs.data(), out, err);
    return {rc, out.str(), err.str()};
}

}  // namespace

TEST(CliTest, HealthAndVersionReportAllThreeAlgorithmsImplemented) {
    const auto health = invoke_cli({"arabic_spell_bench_cli", "--health"});
    EXPECT_EQ(health.exit_code, 0);
    EXPECT_NE(health.out.find("\"algorithms_implemented\":true"), std::string::npos);
    EXPECT_NE(health.out.find("\"bk_tree\":true"), std::string::npos);
    EXPECT_NE(health.out.find("\"symspell\":true"), std::string::npos);
    EXPECT_NE(health.out.find("\"trie_levenshtein\":true"), std::string::npos);

    const auto version = invoke_cli({"arabic_spell_bench_cli", "--version"});
    EXPECT_EQ(version.exit_code, 0);
    EXPECT_NE(version.out.find("\"version\":\"0.4.0\""), std::string::npos);
    EXPECT_NE(version.out.find("\"phase\":\"phase_08_benchmark_engine\""), std::string::npos);
}

TEST(CliTest, NormalizeAndDistanceCommandsProduceValidJson) {
    const auto norm = invoke_cli({
        "arabic_spell_bench_cli",
        "--normalize",
        "--text",
        u8"أَحْـمَد",
        "--normalize-alif",
        "--strip-diacritics",
    });
    EXPECT_EQ(norm.exit_code, 0);
    EXPECT_NE(norm.out.find(u8"\"normalized\":\"احمد\""), std::string::npos);

    const auto dist = invoke_cli({
        "arabic_spell_bench_cli",
        "--distance",
        "--source",
        u8"كتب",
        "--target",
        u8"كبت",
        "--metric",
        "damerau_levenshtein",
    });
    EXPECT_EQ(dist.exit_code, 0);
    EXPECT_NE(dist.out.find("\"distance\":1"), std::string::npos);
}

TEST(CliTest, RunExecutesBkTreeAndSymSpellAndRejectsUnsupportedCases) {
    const std::string temp_path = "temp_cli_phase06_dict.jsonl";
    {
        std::ofstream f(temp_path, std::ios::binary);
        f << u8"{\"word\":\"كتاب\",\"normalized_word\":\"كتاب\",\"frequency\":420}\n";
        f << u8"{\"word\":\"كاتب\",\"normalized_word\":\"كاتب\",\"frequency\":null}\n";
    }

    const auto bk_run = invoke_cli({
        "arabic_spell_bench_cli",
        "--run",
        "--algorithm",
        "bk_tree",
        "--dictionary",
        temp_path,
        "--query",
        u8"كتااب",
        "--max-distance",
        "1",
        "--top-k",
        "5",
    });
    EXPECT_EQ(bk_run.exit_code, 0);
    EXPECT_NE(bk_run.out.find("\"status\":\"ok\""), std::string::npos);
    EXPECT_NE(bk_run.out.find(u8"\"term\":\"كتاب\""), std::string::npos);
    EXPECT_NE(bk_run.out.find("\"frequency\":420"), std::string::npos);
    EXPECT_NE(bk_run.out.find("\"node_count\":2"), std::string::npos);

    const auto sym_run = invoke_cli({
        "arabic_spell_bench_cli",
        "--run",
        "--algorithm",
        "symspell",
        "--dictionary",
        temp_path,
        "--query",
        u8"كتااب",
        "--max-distance",
        "1",
        "--prefix-length",
        "6",
        "--top-k",
        "5",
    });
    const auto trie_run = invoke_cli({
        "arabic_spell_bench_cli",
        "--run",
        "--algorithm",
        "trie_levenshtein",
        "--dictionary",
        temp_path,
        "--query",
        u8"كتااب",
        "--max-distance",
        "1",
        "--top-k",
        "5",
    });
    std::remove(temp_path.c_str());

    EXPECT_EQ(sym_run.exit_code, 0);
    EXPECT_NE(sym_run.out.find("\"algorithm\":\"symspell\""), std::string::npos);
    EXPECT_NE(sym_run.out.find("\"prefix_length\":6"), std::string::npos);
    EXPECT_NE(sym_run.out.find(u8"\"term\":\"كتاب\""), std::string::npos);
    EXPECT_NE(sym_run.out.find("\"delete_key_count\":"), std::string::npos);

    EXPECT_EQ(trie_run.exit_code, 0);
    EXPECT_NE(trie_run.out.find("\"algorithm\":\"trie_levenshtein\""), std::string::npos);
    EXPECT_NE(trie_run.out.find(u8"\"term\":\"كتاب\""), std::string::npos);
    EXPECT_NE(trie_run.out.find("\"terminal_node_count\":2"), std::string::npos);
    EXPECT_NE(trie_run.out.find("\"states_visited\":"), std::string::npos);

    const auto sym_dl = invoke_cli({
        "cli",
        "--run",
        "--algorithm",
        "symspell",
        "--metric",
        "damerau_levenshtein",
    });
    EXPECT_EQ(sym_dl.exit_code, 1);
    EXPECT_NE(sym_dl.err.find("UNSUPPORTED_METRIC"), std::string::npos);

    const auto trie_dl = invoke_cli({
        "cli",
        "--run",
        "--algorithm",
        "trie_levenshtein",
        "--metric",
        "damerau_levenshtein",
    });
    EXPECT_EQ(trie_dl.exit_code, 1);
    EXPECT_NE(trie_dl.err.find("UNSUPPORTED_METRIC"), std::string::npos);
}

TEST(CliTest, BenchmarkModeExecutesTrialsAndEmitsLatencyMemoryAndPredictions) {
    const std::string dict_path = "temp_cli_phase08_dict.jsonl";
    const std::string queries_path = "temp_cli_phase08_queries.jsonl";
    {
        std::ofstream f(dict_path, std::ios::binary);
        f << u8"{\"word\":\"كتاب\",\"normalized_word\":\"كتاب\",\"frequency\":420}\n";
        f << u8"{\"word\":\"مكتبة\",\"normalized_word\":\"مكتبة\",\"frequency\":210}\n";
    }
    {
        std::ofstream q(queries_path, std::ios::binary);
        q << u8"{\"incorrect_word\":\"كتااب\",\"correct_word\":\"كتاب\"}\n";
        q << u8"{\"incorrect_word\":\"مكتيه\",\"correct_word\":\"مكتبة\"}\n";
    }

    for (const char* alg : {"bk_tree", "symspell", "trie_levenshtein"}) {
        const auto res = invoke_cli({
            "arabic_spell_bench_cli",
            "--benchmark",
            "--algorithm",
            alg,
            "--dictionary",
            dict_path,
            "--queries-file",
            queries_path,
            "--max-distance",
            "1",
            "--warmup-runs",
            "1",
            "--measured-trials",
            "2",
        });
        EXPECT_EQ(res.exit_code, 0);
        EXPECT_NE(res.out.find("\"mode\":\"benchmark\""), std::string::npos);
        EXPECT_NE(res.out.find("\"latency_summary_ms\":"), std::string::npos);
        EXPECT_NE(res.out.find("\"peak_rss_bytes\":"), std::string::npos);
        EXPECT_NE(res.out.find("\"predictions\":"), std::string::npos);
    }

    std::remove(dict_path.c_str());
    std::remove(queries_path.c_str());
}
