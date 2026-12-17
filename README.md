# ArabicSpellBench

**ArabicSpellBench** is an academic research and reproducible benchmarking platform designed to evaluate and compare three approximate string matching algorithms for Arabic spelling correction:

1. **BK-Tree** (Burkhard-Keller metric tree over Levenshtein / Damerau-Levenshtein distance)
2. **SymSpell** (Symmetric Delete spelling correction with precomputed edit-distance deletion dictionaries)
3. **Trie with Levenshtein Automaton** (Prefix trie traversal pruned synchronously via deterministic Levenshtein automaton states)

---

## Scientific Integrity Policy

ArabicSpellBench is built as a rigorous empirical research system:

- **Zero fabricated data**: No mock benchmark timings, simulated accuracy numbers, or synthetic scientific conclusions are included.
- **Reproducible pipelines**: All experiments bind explicitly to versioned dataset manifests (SHA-256), Arabic normalization profiles, random seeds, C++ compiler versions, and optimization flags (`-O2` / `-O3`).
- **Clear separation of concerns**: UI visualization, REST orchestration, C++17 algorithmic execution, and Python statistical testing are isolated behind typed contracts.
- **Fair metric & build cohorts**: Primary comparisons enforce Levenshtein distance across all three engines; BK-Tree Damerau-Levenshtein ablations are isolated, and `-O2` vs `-O3` builds are tracked separately.

---
ِ
## Repository Architecture

```text
ArabicSpellBench/
├── frontend/              # React 19 + TypeScript + Tailwind CSS v4 dashboard (11 pages)
├── backend/               # Python FastAPI REST API, Pydantic v2 schemas, subprocess orchestration
├── cpp_engine/            # C++17 CMake build system, CLI runner, steady_clock timing & UTF-8 Arabic core
├── algorithms/            # Isolated algorithm modules (bk_tree, symspell, trie_levenshtein)
├── dataset/               # Corpus schemas, raw/processed/manifest/split/synthetic_errors storage
├── experiments/           # Declarative experiment configuration templates & manifests
├── benchmarks/            # Measurement protocols (warmup, repeated trials, Peak RSS, parity evaluator)
├── statistical_analysis/  # Pandas, NumPy, SciPy, Matplotlib statistical verification pipeline
├── results/               # Raw trial JSON, processed summaries/CSV tables, Matplotlib PNG/PDF figures
├── tests/                 # C++ (GoogleTest + standalone oracle) and Python backend/E2E tests
├── documentation/         # Methodology, orthography, reproducibility, limitations & contributing docs
├── scripts/               # Linux/macOS (.sh), Windows 11 (.ps1), and analysis reproduction scripts
├── src/                   # Vite root entry bridge into frontend/
├── index.html             # Web application entry point
├── package.json           # Frontend dependency manifest
└── .env.example           # Environment configuration template (zero secrets)
```

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, Recharts, Lucide Icons, Motion |
| **Backend** | Python 3.11+, FastAPI, Pydantic v2, Uvicorn |
| **Algorithm Engine** | C++17, CMake (>= 3.16) / GCC / Clang / MSVC, GoogleTest |
| **Data & Analysis** | CSV / JSON / JSONL, Pandas, NumPy, SciPy, Matplotlib |

---

## Installation & Quick Start

### Option A: Windows 11 (PowerShell)

Prerequisites: Node.js 20+, Python 3.11+, and either CMake (>= 3.16) + Visual Studio Build Tools (MSVC) or MSYS2 MinGW-w64 (`g++`).

```powershell
# 1. Automated setup (.env, npm install, .venv, Python deps, C++17 build with -O2)
powershell -ExecutionPolicy Bypass -File .\scripts\setup_dev.ps1 -OptLevel O2

# 2. (Optional) Rebuild C++17 engine explicitly with -O3 for optimization ablation
powershell -ExecutionPolicy Bypass -File .\scripts\build_cpp_engine.ps1 -OptLevel O3

# 3. Start FastAPI backend (Terminal 1 — port 8000)
powershell -ExecutionPolicy Bypass -File .\scripts\run_backend.ps1

# 4. Start Vite frontend (Terminal 2 — port 3000)
powershell -ExecutionPolicy Bypass -File .\scripts\run_frontend.ps1
```

### Option B: Linux / macOS (Bash)

```bash
# 1. Automated setup (.env, npm install, .venv, Python deps, C++17 build with -O2)
bash scripts/setup_dev.sh O2

# 2. (Optional) Rebuild C++17 engine explicitly with -O3
bash scripts/build_cpp_engine.sh O3

# 3. Start FastAPI backend (Terminal 1 — port 8000)
source .venv/bin/activate
bash scripts/run_backend.sh

# 4. Start Vite frontend (Terminal 2 — port 3000)
bash scripts/run_frontend.sh
```

The web UI opens at `http://localhost:3000` and proxies `/api/*` requests to `http://127.0.0.1:8000`.

---

## Verification & Reproducibility Commands

### Frontend Checks
```bash
npm run lint     # TypeScript strict check (tsc --noEmit)
npm run build    # Production Vite bundle
```

### C++17 Engine & Tests
```bash
# Via CMake + GoogleTest + CTest:
cmake -S cpp_engine -B cpp_engine/build -DCMAKE_BUILD_TYPE=Release -DASB_OPT_LEVEL=O2
cmake --build cpp_engine/build --parallel
ctest --test-dir cpp_engine/build --output-on-failure

# Verify CLI diagnostics & compiler/optimization reporting:
./cpp_engine/build/arabic_spell_bench_cli --health
./cpp_engine/build/arabic_spell_bench_cli --version
```

### Python Backend, E2E Smoke & Security Tests
```bash
# With pytest (when .venv is active):
pytest tests/backend -v

# Or using Python standard library unittest:
python3 -m unittest discover -s tests/backend -v
```

### Reproduce Statistical Tables & Matplotlib Figures from Stored Runs
```bash
python3 scripts/reproduce_analysis.py --analysis-id thesis_tables_v1 --seed 42
```

---

## API Overview (`/api/v1`)

- **Health & Architecture**: `GET /api/v1/health`, `GET /api/v1/health/ready`, `GET /api/v1/system/architecture`
- **Live Spell Checker**: `GET /api/v1/spellcheck/availability`, `POST /api/v1/spellcheck`
- **Arabic Dataset Pipeline**: `POST /api/v1/datasets/upload`, `GET /api/v1/datasets`, `GET /api/v1/datasets/{dataset_id}`, `GET /api/v1/datasets/{dataset_id}/statistics`, `POST /api/v1/datasets/{dataset_id}/process`, `POST /api/v1/datasets/{dataset_id}/generate-errors`, `POST /api/v1/datasets/{dataset_id}/split`, `GET /api/v1/datasets/{dataset_id}/manifest`, `GET /api/v1/datasets/{dataset_id}/download`
- **Benchmark Engine**: `GET /api/v1/benchmarks`, `POST /api/v1/benchmarks/run`, `GET /api/v1/benchmarks/{experiment_id}`, `GET /api/v1/benchmarks/{experiment_id}/download`
- **Statistical Analysis**: `GET /api/v1/analysis/experiments`, `GET /api/v1/analysis`, `POST /api/v1/analysis/run`, `POST /api/v1/analysis/scaling`, `POST /api/v1/analysis/ablation`, `GET /api/v1/analysis/{analysis_id}`, `GET /api/v1/analysis/{analysis_id}/download`

---

## Documentation Index

- `documentation/architecture.md` — 4-layer system design & data flow
- `documentation/cpp_core_engine.md` — UTF-32 Arabic codec, `TextNormalizer`, edit distances, ranking & CLI
- `documentation/bk_tree.md`, `documentation/symspell.md`, `documentation/trie_levenshtein.md` — C++17 index internals
- `documentation/arabic_orthography_notes.md` — Unicode Arabic orthographic rules
- `documentation/data_models.md` — Dataset, experiment & output contracts
- `documentation/benchmark_engine.md` — Fairness rules, warmup/trials, Peak RSS & parity checking
- `documentation/statistical_methodology.md` — Bootstrap CIs, Wilcoxon, permutation, Holm-Bonferroni & scaling
- `documentation/reproducibility.md` — Cross-platform & `-O2` / `-O3` reproduction protocol
- `documentation/limitations.md` — Known algorithmic, memory & methodological threats to validity
- `documentation/ai_usage_disclosure.md` — Academic AI assistance disclosure
- `documentation/contributing.md` — 5-member team workflow & verification gates

---

## Completed 10-Phase Roadmap

- **Phase 01**: Modular layout, shared contracts (TS / Pydantic / C++17), FastAPI foundation, CMake engine shell.
- **Phase 02**: Responsive 11-page research dashboard shell with dark/light themes & strict empty states.
- **Phase 03**: Arabic corpus ingestion, UTF-8/BOM validation, normalization, synthetic error generator, zero-leakage splits.
- **Phase 04**: C++17 Shared Core Engine (`utf8_arabic`, `TextNormalizer`, Levenshtein & Unrestricted Lowrance-Wagner Damerau-Levenshtein, deterministic ranking).
- **Phase 05**: Genuine C++17 BK-Tree implementation (`algorithms/bk_tree/`).
- **Phase 06**: Genuine C++17 SymSpell implementation (`algorithms/symspell/`), configurable prefix length & metric guard.
- **Phase 07**: Genuine C++17 Unicode Prefix Trie + lazy deterministic Levenshtein Automaton (`algorithms/trie_levenshtein/`).
- **Phase 08**: Scientific Benchmark Engine (`cpp_engine` `--benchmark`, Python `benchmarks/`, parity verification).
- **Phase 09**: Statistical Analysis & Visualization (`statistical_analysis/` non-parametric inference, tables, Matplotlib plots).
- **Phase 10**: Final integration hardening (`-O2`/`-O3` tracking, security & E2E verification, Windows 11 PowerShell & Linux/macOS scripts, complete documentation).
