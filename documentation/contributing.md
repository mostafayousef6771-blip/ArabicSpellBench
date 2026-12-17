# Contributing & 5-Member Team Engineering Guide

This guide coordinates parallel development, scientific review, and verification across a **5-member academic engineering team**.

---

## 1. Recommended 5-Member Ownership Matrix

| Member Role | Primary Directories | Key Responsibilities |
| :--- | :--- | :--- |
| **1. Core C++ & Algorithms Lead** | `cpp_engine/`, `algorithms/bk_tree/`, `algorithms/symspell/`, `algorithms/trie_levenshtein/` | Memory safety, C++17 standard compliance, UTF-32 edit distance invariants, `-O2`/`-O3` parity, brute-force oracle checks |
| **2. Arabic NLP & Dataset Engineer** | `backend/app/services/dataset_pipeline/`, `dataset/schemas/` | UTF-8/BOM handling, Arabic normalization parity (Python ↔ C++), dataset validation, zero-leakage splits |
| **3. Benchmark & Backend Orchestration Lead** | `backend/`, `benchmarks/`, `experiments/` | FastAPI endpoints, Pydantic contracts, path confinement, fairness guards, subprocess adapters, metadata tracking |
| **4. Statistical Analysis & Research Scientist** | `statistical_analysis/`, `scripts/reproduce_analysis.py`, `documentation/` | Wilcoxon/permutation tests, Holm-Bonferroni correction, bootstrap CIs, scaling/ablation audits, Matplotlib figures |
| **5. Frontend UI & Integration QA Lead** | `frontend/`, `src/`, `tests/` | React + TypeScript views, RTL Arabic input UX, Recharts visualizations, empty-state rigor, end-to-end QA |

---

## 2. Git Branching & Pull Request Protocol

1. **Branch Naming**:
   - `feat/<area>-<short-slug>` (e.g., `feat/cpp-trie-pruning-counter`)
   - `fix/<area>-<short-slug>` (e.g., `fix/backend-upload-size-cap`)
   - `docs/<topic>` or `exp/<study-id>`
2. **Never Commit Generated Artifacts or Secrets**:
   - `.gitignore` excludes `.env`, `.venv/`, `node_modules/`, `dist/`, `cpp_engine/build/`, `dataset/raw/*`, `dataset/processed/*`, `results/raw/*`, `results/processed/*`, and `results/figures/*`.
   - Commit declarative experiment configs under `experiments/configs/` rather than multi-megabyte raw outputs.
3. **Mandatory Pre-Merge Verification Gates**:
   - **C++17 Engine**:
     - Clean compile under `-O2` (and `-O3` if benchmarking `-O3`) with `-Wall -Wextra -Wpedantic` (or `/W4` on MSVC).
     - Both CTest/GoogleTest (`ctest --test-dir cpp_engine/build --output-on-failure`) and `verify_core_standalone` pass 100%.
   - **Python Backend & Statistics**:
     - `python -m compileall backend benchmarks statistical_analysis tests scripts` passes.
     - `pytest tests/backend` (or `python -m unittest discover -s tests/backend -v`) passes with zero failures.
     - Verify normalization parity test (`test_cpp_normalization_parity.py`) matches the compiled binary.
   - **Frontend TypeScript / Vite**:
     - `npm run lint` (`tsc --noEmit`) exits `0`.
     - `npm run build` succeeds cleanly.

---

## 3. Non-Negotiable Scientific Integrity Rules

1. **No Fake Data**: Never check in mock benchmark tables, synthetic latency/accuracy numbers, or fallback results when the backend is offline.
2. **Never Mix Metrics or Optimization Levels**:
   - Do not compare Damerau-Levenshtein (BK-Tree) directly against Levenshtein-only engines (SymSpell, Trie + Automaton) inside primary rankings.
   - Never compare `-O2` and `-O3` builds inside the same scaling regression or paired test.
3. **Preserve Arabic Unicode Semantics**: Never compute character edit distance on raw UTF-8 byte arrays; always decode to `std::u32string` code points.
