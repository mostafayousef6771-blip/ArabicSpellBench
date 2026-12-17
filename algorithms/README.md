# Algorithm Modules

This directory isolates the three approximate string matching algorithms evaluated by **ArabicSpellBench**:

1. `bk_tree/` — Burkhard-Keller Metric Tree (**Implemented in Phase 05**; see `documentation/bk_tree.md`)
2. `symspell/` — Symmetric Delete Spelling Correction (**Implemented in Phase 06 — Levenshtein only**; see `documentation/symspell.md`)
3. `trie_levenshtein/` — Prefix Trie synchronized with a Levenshtein Automaton (**Implemented in Phase 07 — Levenshtein only**; see `documentation/trie_levenshtein.md`)

All three inherit `asb::ISpellCorrectionIndex` (`cpp_engine/include/asb/spell_index_interface.hpp`).
