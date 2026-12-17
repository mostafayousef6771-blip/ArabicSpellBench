from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Dict, List

from backend.app.services.dataset_pipeline.normalizer import (
    NormalizationOptions,
    normalize_arabic_text,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CPP_CLI_BASE = PROJECT_ROOT / "cpp_engine" / "build" / "arabic_spell_bench_cli"

CPP_CLI_BIN = (
    CPP_CLI_BASE.with_suffix(".exe")
    if CPP_CLI_BASE.with_suffix(".exe").is_file()
    else CPP_CLI_BASE
)


def _run_cpp_cli(args: List[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(CPP_CLI_BIN), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def _options_to_cli_flags(opts: NormalizationOptions) -> List[str]:
    return [
        "--unicode-norm",
        opts.unicode_normalization or "none",
        "--normalize-alif" if opts.normalize_alif else "--no-normalize-alif",
        "--normalize-alif-maqsura"
        if opts.normalize_alif_maqsura
        else "--no-normalize-alif-maqsura",
        "--normalize-ta-marbuta"
        if opts.normalize_ta_marbuta
        else "--no-normalize-ta-marbuta",
        "--strip-diacritics" if opts.strip_diacritics else "--no-strip-diacritics",
        "--strip-tatweel" if opts.strip_tatweel else "--no-strip-tatweel",
        "--normalize-whitespace"
        if opts.normalize_whitespace
        else "--no-normalize-whitespace",
    ]


@unittest.skipUnless(
    CPP_CLI_BIN.is_file(),
    "Compiled C++ binary cpp_engine/build/arabic_spell_bench_cli not present",
)
class CppCliAndParityTests(unittest.TestCase):
    def test_cpp_health_and_version_report_all_three_algorithms_ready(self) -> None:
        health = _run_cpp_cli(["--health"])
        self.assertEqual(health.returncode, 0, health.stderr)
        payload = json.loads(health.stdout)
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["algorithms_implemented"])
        self.assertEqual(
            payload["algorithms"],
            {"bk_tree": True, "symspell": True, "trie_levenshtein": True},
        )
        self.assertTrue(payload["capabilities"]["utf8_codepoint_codec"])
        self.assertTrue(payload["capabilities"]["arabic_normalization"])
        self.assertTrue(payload["capabilities"]["levenshtein_distance"])
        self.assertTrue(payload["capabilities"]["damerau_levenshtein_distance"])
        self.assertTrue(payload["capabilities"]["bk_tree_search"])
        self.assertTrue(payload["capabilities"]["symspell_search"])
        self.assertTrue(payload["capabilities"]["trie_levenshtein_search"])
        self.assertTrue(payload["capabilities"]["benchmark_mode"])

        version = _run_cpp_cli(["--version"])
        self.assertEqual(version.returncode, 0, version.stderr)
        v_payload = json.loads(version.stdout)
        self.assertEqual(v_payload["version"], "0.4.0")
        self.assertEqual(v_payload["phase"], "phase_08_benchmark_engine")
        self.assertTrue(v_payload["algorithms_implemented"])

    def test_python_and_cpp_normalization_parity_across_configurations(self) -> None:
        samples = [
            "",
            "   ",
            "  أَحْـمَدُ   إِبْـرَاهِيم  آدَم  ٱسْم  ",
            "على مستشفى كبرى سلوى يحيى",
            "المدرسةُ العربيةُ والمكتبةُ الحديثةُ",
            "كتـــــــابٌ مَفْتُوحٌ",
            "Mixed Arabic العربية & English 123\t\n  نصّ  ",
            "\u0627\u0654\u062d\u0645\u062f \u0627\u0655\u0633\u0644\u0627\u0645",
        ]

        configs: List[NormalizationOptions] = [
            NormalizationOptions(),
            NormalizationOptions(normalize_alif=True, strip_tatweel=False, normalize_whitespace=False),
            NormalizationOptions(normalize_alif_maqsura=True, strip_tatweel=False, normalize_whitespace=False),
            NormalizationOptions(normalize_ta_marbuta=True, strip_tatweel=False, normalize_whitespace=False),
            NormalizationOptions(strip_diacritics=True, strip_tatweel=False, normalize_whitespace=False),
            NormalizationOptions(strip_tatweel=True, normalize_whitespace=False),
            NormalizationOptions(strip_tatweel=False, normalize_whitespace=True),
            NormalizationOptions(unicode_normalization="NFD", strip_diacritics=True),
            NormalizationOptions(unicode_normalization=None, normalize_alif=True, strip_diacritics=True),
            NormalizationOptions(
                unicode_normalization="NFC",
                normalize_alif=True,
                normalize_alif_maqsura=True,
                normalize_ta_marbuta=True,
                strip_diacritics=True,
                strip_tatweel=True,
                normalize_whitespace=True,
            ),
        ]

        for cfg in configs:
            flags = _options_to_cli_flags(cfg)
            for sample in samples:
                py_norm = normalize_arabic_text(sample, cfg)
                proc = _run_cpp_cli(["--normalize", "--text", sample, *flags])
                self.assertEqual(proc.returncode, 0, f"CLI failed for {sample!r}: {proc.stderr}")
                cpp_payload: Dict[str, object] = json.loads(proc.stdout)
                self.assertEqual(cpp_payload["original"], sample)
                self.assertEqual(
                    cpp_payload["normalized"],
                    py_norm,
                    f"Parity mismatch for sample={sample!r} cfg={cfg}",
                )

    def test_cpp_distance_cli_metrics_and_bounds(self) -> None:
        lev = _run_cpp_cli(["--distance", "--source", "كتب", "--target", "كبت", "--metric", "levenshtein"])
        self.assertEqual(lev.returncode, 0, lev.stderr)
        self.assertEqual(json.loads(lev.stdout)["distance"], 2)

        dl = _run_cpp_cli(
            ["--distance", "--source", "كتب", "--target", "كبت", "--metric", "damerau_levenshtein"]
        )
        self.assertEqual(dl.returncode, 0, dl.stderr)
        self.assertEqual(json.loads(dl.stdout)["distance"], 1)

        dl_osa_diff = _run_cpp_cli(
            ["--distance", "--source", "ca", "--target", "abc", "--metric", "damerau_levenshtein"]
        )
        self.assertEqual(dl_osa_diff.returncode, 0, dl_osa_diff.stderr)
        dl_payload = json.loads(dl_osa_diff.stdout)
        self.assertEqual(dl_payload["variant"], "unrestricted_lowrance_wagner")
        self.assertEqual(dl_payload["distance"], 2)

        bounded = _run_cpp_cli(
            ["--distance", "--source", "أ", "--target", "الجامعة", "--max-distance", "2"]
        )
        self.assertEqual(bounded.returncode, 0, bounded.stderr)
        b_payload = json.loads(bounded.stdout)
        self.assertIsNone(b_payload["distance"])
        self.assertFalse(b_payload["within_max_distance"])

    def test_cpp_run_all_three_algorithms_arabic_and_rejections(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            dict_path = Path(tmpdir) / "arabic_dict.jsonl"
            records = [
                {"word": "كتاب", "normalized_word": "كتاب", "frequency": 500},
                {"word": "كاتب", "normalized_word": "كاتب", "frequency": 200},
                {"word": "مكتبة", "normalized_word": "مكتبة", "frequency": None},
                {"word": "أحمد", "normalized_word": "أحمد", "frequency": 150},
                {"word": "كتب", "normalized_word": "كتب", "frequency": 300},
                {"word": "كبت", "normalized_word": "كبت", "frequency": 90},
            ]
            dict_path.write_text(
                "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
                encoding="utf-8",
            )

            res = _run_cpp_cli([
                "--run",
                "--algorithm",
                "bk_tree",
                "--dictionary",
                str(dict_path),
                "--query",
                "مكتبه",
                "--query",
                "احمد",
                "--max-distance",
                "1",
                "--normalize-ta-marbuta",
                "--normalize-alif",
            ])
            self.assertEqual(res.returncode, 0, res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["status"], "ok")
            self.assertEqual(payload["algorithm"], "bk_tree")
            self.assertEqual(len(payload["results"]), 2)
            self.assertEqual(payload["results"][0]["candidates"][0]["term"], "مكتبة")
            self.assertIsNone(payload["results"][0]["candidates"][0]["frequency"])
            self.assertEqual(payload["results"][1]["candidates"][0]["term"], "أحمد")
            self.assertEqual(payload["results"][1]["candidates"][0]["edit_distance"], 0)
            self.assertEqual(payload["index_statistics"]["node_count"], 6)

            sym_res = _run_cpp_cli([
                "--run",
                "--algorithm",
                "symspell",
                "--dictionary",
                str(dict_path),
                "--query",
                "مكتبه",
                "--query",
                "احمد",
                "--max-distance",
                "1",
                "--prefix-length",
                "5",
                "--normalize-ta-marbuta",
                "--normalize-alif",
            ])
            self.assertEqual(sym_res.returncode, 0, sym_res.stderr)
            sym_payload = json.loads(sym_res.stdout)
            self.assertEqual(sym_payload["status"], "ok")
            self.assertEqual(sym_payload["algorithm"], "symspell")
            self.assertEqual(sym_payload["prefix_length"], 5)
            self.assertEqual(sym_payload["results"][0]["candidates"][0]["term"], "مكتبة")
            self.assertIsNone(sym_payload["results"][0]["candidates"][0]["frequency"])
            self.assertEqual(sym_payload["results"][1]["candidates"][0]["term"], "أحمد")
            self.assertGreater(sym_payload["index_statistics"]["delete_key_count"], 0)

            trie_res = _run_cpp_cli([
                "--run",
                "--algorithm",
                "trie_levenshtein",
                "--dictionary",
                str(dict_path),
                "--query",
                "مكتبه",
                "--query",
                "احمد",
                "--max-distance",
                "1",
                "--normalize-ta-marbuta",
                "--normalize-alif",
            ])
            self.assertEqual(trie_res.returncode, 0, trie_res.stderr)
            trie_payload = json.loads(trie_res.stdout)
            self.assertEqual(trie_payload["status"], "ok")
            self.assertEqual(trie_payload["algorithm"], "trie_levenshtein")
            self.assertEqual(trie_payload["results"][0]["candidates"], payload["results"][0]["candidates"])
            self.assertEqual(trie_payload["results"][1]["candidates"], payload["results"][1]["candidates"])
            self.assertEqual(trie_payload["index_statistics"]["terminal_node_count"], 6)
            self.assertGreater(trie_payload["index_statistics"]["node_count"], 6)
            self.assertGreater(trie_payload["results"][0]["states_visited"], 0)
            self.assertGreater(trie_payload["results"][0]["branches_pruned"], 0)

        sym_dl = _run_cpp_cli([
            "--run",
            "--algorithm",
            "symspell",
            "--metric",
            "damerau_levenshtein",
        ])
        self.assertEqual(sym_dl.returncode, 1)
        self.assertIn("UNSUPPORTED_METRIC", sym_dl.stderr)

        trie_dl = _run_cpp_cli([
            "--run",
            "--algorithm",
            "trie_levenshtein",
            "--metric",
            "damerau_levenshtein",
        ])
        self.assertEqual(trie_dl.returncode, 1)
        self.assertIn("UNSUPPORTED_METRIC", trie_dl.stderr)


if __name__ == "__main__":
    unittest.main()