import { BookOpen } from 'lucide-react';

import { useApp } from '../context/AppContext';
import type { DocSectionId } from '../types/api';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';

interface DocContentBlock {
  id: DocSectionId;
  title: string;
  sourceFile: string;
  summary: string;
  sections: Array<{ heading: string; body: string }>;
}

const DOC_TOPICS: DocContentBlock[] = [
  {
    id: 'architecture',
    title: 'Project Architecture',
    sourceFile: 'documentation/architecture.md',
    summary:
      'Four-layer separation isolating visualization, REST orchestration, native C++17 execution, and statistical evaluation.',
    sections: [
      {
        heading: 'Frontend Layer (frontend/)',
        body: 'React + TypeScript + Vite dashboard communicating exclusively over typed REST JSON endpoints (/api/v1/*). Never implements matching hot loops or fabricates data.',
      },
      {
        heading: 'Backend Orchestration (backend/)',
        body: 'Python FastAPI service validating ExperimentSpec payloads with Pydantic v2, resolving workspace paths relatively, and invoking arabic_spell_bench_cli via subprocess boundaries.',
      },
      {
        heading: 'Native Engine & Algorithms (cpp_engine/, algorithms/)',
        body: 'C++17 library and CLI compiled via CMake. Evaluates BK-Tree, SymSpell, and Trie + Levenshtein Automaton without Python interpreter overhead.',
      },
    ],
  },
  {
    id: 'algorithms',
    title: 'Algorithms Specification',
    sourceFile: 'algorithms/README.md',
    summary:
      'Uniform ISpellCorrectionIndex interface implemented across three fundamentally distinct approximate string matching paradigms.',
    sections: [
      {
        heading: '1. BK-Tree (Metric Space Tree)',
        body: 'Exploits the triangle inequality of Levenshtein edit distance. Each node stores a term and children keyed by exact integer distance d. Queries prune subtrees outside [d(q, node) - k, d(q, node) + k].',
      },
      {
        heading: '2. SymSpell (Symmetric Delete Index)',
        body: 'Precomputes all deletion variants up to distance k for every dictionary term at build time, storing hashes pointing back to source terms. At query time, only deletions of the query string are hashed.',
      },
      {
        heading: '3. Trie with Levenshtein Automaton',
        body: 'Stores dictionary terms in a shared-prefix Arabic codepoint trie and traverses branches in lockstep with a parametric Levenshtein finite automaton, pruning branches once minimum state cost exceeds k.',
      },
    ],
  },
  {
    id: 'datasets',
    title: 'Dataset Methodology',
    sourceFile: 'documentation/arabic_orthography_notes.md',
    summary:
      'Arabic Unicode handling, UTF-32 codepoint conversion, and controlled orthographic normalization.',
    sections: [
      {
        heading: 'UTF-32 Codepoint Edit Distance',
        body: 'Arabic characters occupy multi-byte UTF-8 sequences (U+0600–U+06FF). Computing Levenshtein distance on raw UTF-8 bytes produces invalid edit counts; therefore cpp_engine/src/utf8_arabic.cpp decodes every string into char32_t codepoints prior to indexing or matching.',
      },
      {
        heading: 'Controlled Normalization Variables',
        body: 'Hamza/Alif (أ/إ/آ → ا), Alif Maqsura (ى → ي), Ta Marbuta (ة → ه), Tashkeel diacritics (U+064B..U+065F), and Tatweel (U+0640) are parameterized as explicit boolean flags inside ArabicNormalizationProfile.',
      },
    ],
  },
  {
    id: 'benchmarks',
    title: 'Benchmark Methodology',
    sourceFile: 'benchmarks/README.md',
    summary:
      'Controlled timing, warmup cycles, memory capture, and single-thread isolation.',
    sections: [
      {
        heading: 'High-Resolution Timing',
        body: 'All query and index-build durations are measured inside C++17 using std::chrono::steady_clock via asb::ScopedTimer to avoid wall-clock drift and Python IPC noise.',
      },
      {
        heading: 'Warm-up & Repeated Trials',
        body: 'Each benchmark run executes configurable warmup_runs before recording measured_trials repetitions to stabilize CPU caches and branch predictors.',
      },
    ],
  },
  {
    id: 'protocol',
    title: 'Experimental Protocol & Statistics',
    sourceFile: 'documentation/statistical_methodology.md',
    summary:
      'Declarative ExperimentSpec schema, fairness guards, and non-parametric statistical testing.',
    sections: [
      {
        heading: 'Correctness Parity & Fairness Requirement',
        body: 'Primary cross-algorithm benchmarks enforce standard Levenshtein distance across identical dictionary entries, normalization profiles, max_edit_distance, and top_k. BK-Tree Damerau-Levenshtein ablations remain isolated.',
      },
      {
        heading: 'Statistical Hypothesis Testing',
        body: 'Paired per-query latency distributions are evaluated via Wilcoxon signed-rank tests, paired permutation tests (seed-controlled), Holm-Bonferroni correction across pairwise comparisons, percentile bootstrap confidence intervals, log-log scaling regressions, and Dolan-Moré performance profiles in statistical_analysis/.',
      },
    ],
  },
  {
    id: 'reproducibility',
    title: 'Reproducibility, Limitations & Governance',
    sourceFile: 'documentation/reproducibility.md',
    summary:
      'Cross-platform setup (Windows 11 PowerShell & Linux/macOS), compiler optimization tracking (-O2 vs -O3), and transparent limitations.',
    sections: [
      {
        heading: 'Zero Hardcoded Paths, Secrets, or Fabricated Data',
        body: 'All workspace paths resolve relative to repository root via backend/app/core/config.py and .env.example. Experiments without valid raw artifacts are excluded explicitly rather than filled.',
      },
      {
        heading: 'Compiler Optimization & Provenance Tracking',
        body: 'Every benchmark binds experiment_id, dataset SHA-256, Arabic normalization flags, random_seed, compiler identifier, and optimization_flags (-O2 vs -O3). Scaling and cohort pipelines warn or isolate runs if optimization flags differ.',
      },
      {
        heading: 'Reproducing Tables, Figures & Research Docs',
        body: 'Use scripts/setup_dev.ps1 or scripts/setup_dev.sh to configure dependencies, scripts/build_cpp_engine.ps1 / .sh for -O2 or -O3 builds, and python scripts/reproduce_analysis.py to regenerate CSV/JSON tables and Matplotlib PNG/PDF plots. See documentation/limitations.md, documentation/ai_usage_disclosure.md, and documentation/contributing.md.',
      },
    ],
  },
];

export function DocumentationPage() {
  const { activeDocSection, setActiveDocSection } = useApp();
  const currentDoc =
    DOC_TOPICS.find((t) => t.id === activeDocSection) ?? DOC_TOPICS[0];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Documentation"
        description="Technical architecture, algorithmic foundations, Arabic orthographic specifications, and reproducibility protocols."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Panel
          compact
          title="Sections"
          className="lg:col-span-4 xl:col-span-3"
        >
          <nav aria-label="Documentation Sections" className="space-y-1">
            {DOC_TOPICS.map((topic) => {
              const active = topic.id === currentDoc.id;
              return (
                <button
                  key={topic.id}
                  type="button"
                  onClick={() => setActiveDocSection(topic.id)}
                  className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2.5 text-left text-xs font-medium transition-colors ${
                    active
                      ? 'bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-cyan-300'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-[#0B1120] dark:hover:text-slate-200'
                  }`}
                >
                  <BookOpen className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>{topic.title}</span>
                </button>
              );
            })}
          </nav>
        </Panel>

        <Panel
          title={currentDoc.title}
          subtitle={currentDoc.summary}
          action={
            <span className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
              {currentDoc.sourceFile}
            </span>
          }
          className="lg:col-span-8 xl:col-span-9"
        >
          <div className="space-y-6">
            {currentDoc.sections.map((sec) => (
              <div key={sec.heading} className="space-y-1.5">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  {sec.heading}
                </h3>
                <p className="text-xs leading-relaxed text-slate-600 sm:text-sm dark:text-slate-300">
                  {sec.body}
                </p>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
