# AI Usage Disclosure

To uphold academic transparency and reproducible engineering standards for ArabicSpellBench, this document records the scope and boundaries of AI-assisted software development used while building this platform:

---

## 1. Role of AI Assistance

AI coding assistance was used as an engineering productivity aid under human specification and verification across:

- Repository scaffolding and modular TypeScript / Python FastAPI / C++17 boilerplate structuring.
- Drafting unit test harnesses, edge-case validation checks, cross-platform build scripts (PowerShell & Bash), and technical documentation formatting.
- Auditing type contracts, path-confinement boundaries, and statistical calculation formulas against standard references.

---

## 2. Strictly Excluded from AI Generation

- **Zero AI-generated or fabricated empirical data**: No Arabic corpora, word frequencies, synthetic timing curves, accuracy percentages, p-values, or benchmark figures were generated or populated by any language model.
- **Native algorithmic execution**: All approximate string matching indexes (`BK-Tree`, `SymSpell`, `Trie + Levenshtein Automaton`) and edit distance calculations execute deterministically in compiled C++17 without LLM or probabilistic API calls in the runtime correction loop.
- **Empirical ground truth**: All displayed statistics, comparison plots, and hypothesis test outputs originate strictly from user-supplied datasets executed against the compiled C++17 binary and Python statistical pipeline.
