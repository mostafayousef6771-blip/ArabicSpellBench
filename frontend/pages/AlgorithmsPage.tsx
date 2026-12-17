import { ArrowUpRight, Code2, Cpu, Play } from 'lucide-react';

import {
  ALGORITHM_EXPLORER_DETAILS,
  getFriendlySystemStatus,
} from '../config/platform';
import { useApp } from '../context/AppContext';
import type { AlgorithmId } from '../types/api';
import { Button } from '../components/ui/Button';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';
import { StatusIndicator } from '../components/ui/StatusIndicator';

interface AlgorithmsPageProps {
  embedded?: boolean;
  onTestAlgorithm?: (algId: AlgorithmId) => void;
}

export function AlgorithmsPage({
  embedded = false,
  onTestAlgorithm,
}: AlgorithmsPageProps) {
  const {
    navigateTo,
    openDocs,
    architecture,
    availability,
    health,
    isLoadingDiagnostics,
  } = useApp();

  const backendAlgorithms = architecture?.algorithms ?? [];
  const friendlyStatus = getFriendlySystemStatus({
    isLoading: isLoadingDiagnostics,
    backendReachable: Boolean(health),
    engineBuilt: Boolean(health?.cpp_engine_binary_present),
  });

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          title="Algorithms Explorer"
          description="Architectural comparison of the three approximate string matching algorithms implemented in the C++17 engine: BK-Tree, SymSpell, and Trie + Levenshtein Automaton."
        />
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {ALGORITHM_EXPLORER_DETAILS.map((alg) => {
          const contract = backendAlgorithms.find((item) => item.id === alg.id);
          const hasExecutable = Boolean(health?.cpp_engine_binary_present);
          const hasImplementation =
            availability?.algorithms?.[alg.id] !== undefined
              ? Boolean(availability.algorithms[alg.id])
              : contract?.status === 'ready';
          const isReady = Boolean(health && hasExecutable && hasImplementation);

          const statusTone = isLoadingDiagnostics
            ? 'pending'
            : !health
              ? 'offline'
              : !hasExecutable
                ? 'warning'
                : isReady
                  ? 'nominal'
                  : 'pending';
          const statusLabel = isLoadingDiagnostics
            ? 'Checking'
            : !health
              ? 'Backend Unavailable'
              : !hasExecutable
                ? 'Engine Not Built'
                : isReady
                  ? 'Ready'
                  : 'Not Available';

          return (
            <Panel
              key={alg.id}
              title={alg.shortName}
              subtitle={alg.fullName}
              action={<StatusIndicator tone={statusTone} label={statusLabel} />}
              className="flex flex-col"
            >
              <div className="flex flex-1 flex-col justify-between space-y-5">
                <div className="space-y-4">
                  <div>
                    <h3 className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                      Overview
                    </h3>
                    <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                      {alg.description}
                    </p>
                  </div>

                  <div>
                    <h3 className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                      Core Algorithmic Mechanism
                    </h3>
                    <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                      {alg.mainIdea}
                    </p>
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
                    <h3 className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                      Theoretical Complexity
                    </h3>
                    <dl className="mt-2 space-y-1.5 text-xs">
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-500 dark:text-slate-400">
                          Index Build
                        </dt>
                        <dd className="text-right font-mono text-[11px] text-slate-800 dark:text-slate-200">
                          {alg.buildComplexity}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-500 dark:text-slate-400">
                          Query Lookup
                        </dt>
                        <dd className="text-right font-mono text-[11px] text-slate-800 dark:text-slate-200">
                          {alg.queryComplexity}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-500 dark:text-slate-400">
                          Space
                        </dt>
                        <dd className="text-right font-mono text-[11px] text-slate-800 dark:text-slate-200">
                          {alg.spaceComplexity}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-slate-500 dark:text-slate-400">
                          Metrics
                        </dt>
                        <dd className="text-right font-mono text-[11px] text-violet-700 dark:text-violet-300">
                          {contract?.supported_metrics.join(', ') ?? 'levenshtein'}
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <dl className="space-y-1.5 text-xs">
                    <div className="flex items-start justify-between gap-2">
                      <dt className="text-slate-500 dark:text-slate-400">
                        Implementation
                      </dt>
                      <dd className="text-right font-medium text-slate-800 dark:text-slate-200">
                        {isReady
                          ? alg.implementationStatus
                          : friendlyStatus.shortLabel}
                      </dd>
                    </div>
                    <div className="flex items-start justify-between gap-2">
                      <dt className="text-slate-500 dark:text-slate-400">
                        Testing
                      </dt>
                      <dd className="text-right font-medium text-slate-800 dark:text-slate-200">
                        {alg.testingStatus}
                      </dd>
                    </div>
                  </dl>
                </div>

                <div className="space-y-2.5 border-t border-slate-200 pt-3.5 dark:border-slate-800">
                  <div className="flex items-center gap-2 font-mono text-[11px] text-slate-500 dark:text-slate-400">
                    <Code2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span className="truncate">{alg.headerPath}</span>
                  </div>
                  {isReady && (
                    <Button
                      variant="primary"
                      className="w-full"
                      onClick={() =>
                        onTestAlgorithm
                          ? onTestAlgorithm(alg.id)
                          : navigateTo('algorithms', {
                              algorithmsTab: 'spell-checker',
                              algorithmId: alg.id,
                            })
                      }
                    >
                      <Play className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Test in Spell Checker</span>
                    </Button>
                  )}
                  <Button
                    variant="secondary"
                    className="w-full"
                    onClick={() => openDocs(alg.docAnchor)}
                  >
                    <span>View Algorithm Documentation</span>
                    <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </div>
              </div>
            </Panel>
          );
        })}
      </div>

      <Panel
        title="Unified C++17 Engine Contract"
        subtitle="All three algorithms implement asb::ISpellCorrectionIndex over UTF-32 Arabic codepoints"
        action={
          <span className="inline-flex items-center gap-1.5 font-mono text-xs text-slate-500 dark:text-slate-400">
            <Cpu className="h-3.5 w-3.5" aria-hidden="true" />
            cpp_engine/include/asb/spell_index_interface.hpp
          </span>
        }
      >
        <pre className="overflow-x-auto rounded-lg border border-slate-200 bg-slate-50 p-4 font-mono text-xs leading-relaxed text-slate-800 dark:border-slate-800 dark:bg-[#070B14] dark:text-cyan-300">
{`class ISpellCorrectionIndex {
public:
    virtual AlgorithmMetadata metadata() const = 0;

    virtual void build(
        const std::vector<DictionaryEntry>& dictionary,
        std::uint32_t max_edit_distance,
        DistanceMetric metric,
        const NormalizationConfig& normalization = {}) = 0;

    virtual SearchResult search(
        const std::string& query_utf8,
        const SearchOptions& options) const = 0;

    virtual void clear() noexcept = 0;
    virtual IndexStatistics statistics() const noexcept = 0;
    virtual std::size_t memory_usage_bytes() const noexcept = 0;
    virtual std::size_t entry_count() const noexcept = 0;
};`}
        </pre>
      </Panel>
    </div>
  );
}
