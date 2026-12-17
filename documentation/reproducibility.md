# Reproducibility Protocol

ArabicSpellBench binds every dataset, C++17 build, benchmark trial, and statistical report to explicit provenance records so independent researchers can audit or regenerate every number from raw artifacts.

---

## 1. Compiler Optimization Cohorts (`-O2` vs `-O3`)

C++ compiler flags materially affect branch layout, auto-vectorization, and hash-probe throughput. Therefore:

- Every build embeds `ASB_OPT_FLAGS` (`-O2`, `-O3`, or `/O2`) and the exact compiler version string (`GCC X.Y.Z`, `Clang X.Y.Z`, or `MSVC ...`).
- `arabic_spell_bench_cli --health`, `--version`, and `--benchmark` emit `"compiler"` and `"optimization_flags"` directly in JSON output.
- `benchmarks/metadata.py` persists these fields into `metadata.cpp_engine` for every run in `results/raw/<experiment_id>.json`.
- **Strict isolation policy**: `statistical_analysis/scaling.py` and `statistical_analysis/report.py` never merge `-O2` and `-O3` benchmarks silently into a single scaling fit—cohorts with differing `optimization_flags` are excluded from scaling fits or flagged with an explicit cohort warning.

### Building Explicitly with `-O2` or `-O3`

- **Windows 11 PowerShell**:
  ```powershell
  .\scripts\build_cpp_engine.ps1 -OptLevel O2
  # Or for -O3 comparisons (record separately):
  .\scripts\build_cpp_engine.ps1 -OptLevel O3
  ```
- **Linux / macOS**:
  ```bash
  bash scripts/build_cpp_engine.sh O2
  # Or for -O3 comparisons (record separately):
  bash scripts/build_cpp_engine.sh O3
  ```

---

## 2. Deterministic Dataset & Query Provenance

1. **Immutable Raw Corpus**: Uploads are hashed (`SHA-256`) and written unmodified to `dataset/raw/`.
2. **Versioned Normalization**: Reprocessing reads raw bytes cleanly and writes `dataset/processed/<dataset_id>.jsonl` with `normalization_profile` recorded in `dataset/manifests/<dataset_id>.json`.
3. **Seeded Synthetic Errors & Splits**:
   - `dataset/synthetic_errors/<dataset_id>_errors.jsonl` tags every item with `data_category: "synthetic_evaluation_data"` and `random_seed`.
   - `dataset/splits/<dataset_id>/{train,validation,test}.jsonl` guarantees zero duplicate leakage across normalized or raw word keys.
4. **No Fabricated Baseline Data**: Before genuine uploads or benchmark runs execute, `dataset/`, `results/raw/`, `results/processed/`, and `results/figures/` contain no pre-baked outputs.

---

## 3. Reproducing Statistical Tables & Figures

Once raw experiment JSON files exist under `results/raw/`, regenerate all descriptive statistics, bootstrap confidence intervals (`random_seed`), paired Wilcoxon signed-rank and permutation tests, Holm-Bonferroni adjustments, log-log scaling regressions, ablations, CSV/JSON tables, and Matplotlib PNG/PDF plots deterministically:

```bash
python scripts/reproduce_analysis.py --analysis-id reproduced_study --seed 42
```

Useful options:
- `--experiment-id <id>`: restrict analysis to specific experiment IDs (repeatable).
- `--category synthetic_evaluation_data`: stratify strictly to synthetic or corpus queries.
- `--bootstrap-resamples 2000 --permutation-resamples 2000`: increase resampling precision.
- `--no-figures`: regenerate CSV/JSON tables without requiring Matplotlib.

All outputs write to:
- `results/processed/analysis/<analysis_id>/report.json`
- `results/processed/analysis/<analysis_id>/*.csv` and `*.json`
- `results/figures/<analysis_id>/*.png` and `*.pdf`
