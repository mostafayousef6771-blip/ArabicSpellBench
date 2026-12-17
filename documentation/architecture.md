# System Architecture — ArabicSpellBench

## Layer Separation

1. **Frontend (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS research dashboard. Communicates exclusively via REST JSON (`/api/v1/*`) with the Python FastAPI orchestration layer.
2. **Backend (`backend/`)**: FastAPI + Pydantic v2 validation, experiment lifecycle management, relative path resolution, and subprocess orchestration (`CppEngineRunner`).
3. **C++17 Engine (`cpp_engine/` + `algorithms/`)**: High-performance native execution engine compiling `arabic_spell_bench_cli`. Isolates UTF-8 Unicode processing, Arabic normalization, edit distance computation, candidate ranking, and future algorithmic indexing/query latency from Python interpreter overhead (see `documentation/cpp_core_engine.md`).
4. **Statistical Analysis (`statistical_analysis/`)**: Post-hoc evaluation reading verified raw/processed artifacts from `results/raw/` and `results/processed/`. Uses Pandas, NumPy, SciPy, and Matplotlib when available with exact mathematical pure-Python fallbacks, exporting tables to `results/processed/analysis/` and figures to `results/figures/` (see `documentation/statistical_methodology.md`).

## Execution Boundary Contract

- Python never implements approximate matching hot loops.
- C++ never handles HTTP requests or statistical hypothesis testing.
- Frontend never generates or interpolates synthetic metrics.
