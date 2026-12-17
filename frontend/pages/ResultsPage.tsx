import { useEffect, useMemo, useState } from 'react';
import { Download, FileSpreadsheet, ShieldCheck } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { useApp } from '../context/AppContext';
import {
  getAnalysisDownloadUrl,
  getBenchmarkDownloadUrl,
  getSavedAnalysis,
  listBenchmarks,
  listSavedAnalyses,
} from '../services/apiClient';
import type {
  BenchmarkSummary,
  StatisticalAnalysisReport,
} from '../types/api';
import { ChartFrame } from '../components/charts/ChartFrame';
import { EmptyState } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';
import { StatusIndicator } from '../components/ui/StatusIndicator';

type ResultsTab = 'tables' | 'charts' | 'summaries';

export function ResultsPage({ embedded = false }: { embedded?: boolean }) {
  const { health } = useApp();
  const [activeTab, setActiveTab] = useState<ResultsTab>('tables');
  const [experiments, setExperiments] = useState<BenchmarkSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedExpId, setSelectedExpId] = useState<string>('');
  const [latestAnalysis, setLatestAnalysis] =
    useState<StatisticalAnalysisReport | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    Promise.all([
      listBenchmarks(controller.signal),
      listSavedAnalyses(controller.signal).catch(() => ({ analyses: [], count: 0 })),
    ])
      .then(async ([benchRes, savedRes]) => {
        setExperiments(benchRes.experiments);
        if (benchRes.experiments.length > 0) {
          setSelectedExpId(benchRes.experiments[0].experiment_id);
        }
        if (savedRes.analyses.length > 0) {
          const rep = await getSavedAnalysis(
            savedRes.analyses[0].analysis_id,
            controller.signal,
          ).catch(() => null);
          setLatestAnalysis(rep);
        }
      })
      .catch(() => {
        // Offline handled cleanly
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, []);

  const activeExperiment = useMemo(
    () =>
      experiments.find((e) => e.experiment_id === selectedExpId) ??
      experiments[0] ??
      null,
    [experiments, selectedExpId],
  );

  const chartSeries = useMemo(() => {
    if (!activeExperiment) return [];
    return activeExperiment.algorithm_results.map((r) => ({
      algorithm: r.algorithm,
      mean_ms: Number(r.latency_ms.mean_query_ms.toFixed(4)),
      p95_ms: Number(r.latency_ms.p95_query_ms.toFixed(4)),
      build_ms: Number(r.latency_ms.index_build_ms.toFixed(3)),
    }));
  }, [activeExperiment]);

  const envMeta =
    (activeExperiment?.metadata?.environment as Record<string, unknown>) ?? null;
  const cppMeta =
    (activeExperiment?.metadata?.cpp_engine as Record<string, unknown>) ?? null;
  const datasetMeta =
    (activeExperiment?.metadata?.dataset_provenance as Record<string, unknown>) ??
    null;

  return (
    <div className="space-y-6">
      {embedded ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 dark:border-slate-800/80 dark:bg-[#101827]">
          <StatusIndicator
            tone={experiments.length > 0 ? 'nominal' : 'pending'}
            label={`${experiments.length} Result Bundles`}
          />
          <div className="flex flex-wrap items-center gap-2">
            {experiments.length > 0 && (
              <select
                aria-label="Select Experiment Bundle"
                value={activeExperiment?.experiment_id ?? ''}
                onChange={(e) => setSelectedExpId(e.target.value)}
                className="min-h-[36px] rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
              >
                {experiments.map((exp) => (
                  <option key={exp.experiment_id} value={exp.experiment_id}>
                    {exp.experiment_id}
                  </option>
                ))}
              </select>
            )}
            {activeExperiment ? (
              <>
                <a
                  href={getBenchmarkDownloadUrl(
                    activeExperiment.experiment_id,
                    'csv',
                  )}
                  className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-[#101827] dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  Export CSV
                </a>
                <a
                  href={getBenchmarkDownloadUrl(
                    activeExperiment.experiment_id,
                    'raw_json',
                  )}
                  className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-[#101827] dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  Export JSON
                </a>
              </>
            ) : null}
          </div>
        </div>
      ) : (
        <PageHeader
          title="Research Results"
          description="Publication-ready tables, summary charts, and reproducible CSV/JSON export bundles generated exclusively from verified C++17 benchmark artifacts."
          status={
            <StatusIndicator
              tone={experiments.length > 0 ? 'nominal' : 'pending'}
              label={`${experiments.length} Result Bundles`}
            />
          }
          actions={
            <div className="flex flex-wrap items-center gap-2">
              {experiments.length > 0 && (
                <select
                  aria-label="Select Experiment Bundle"
                  value={activeExperiment?.experiment_id ?? ''}
                  onChange={(e) => setSelectedExpId(e.target.value)}
                  className="min-h-[36px] rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
                >
                  {experiments.map((exp) => (
                    <option key={exp.experiment_id} value={exp.experiment_id}>
                      {exp.experiment_id}
                    </option>
                  ))}
                </select>
              )}
              {activeExperiment ? (
                <>
                  <a
                    href={getBenchmarkDownloadUrl(
                      activeExperiment.experiment_id,
                      'csv',
                    )}
                    className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-[#101827] dark:text-slate-200 dark:hover:bg-slate-800"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    Export CSV
                  </a>
                  <a
                    href={getBenchmarkDownloadUrl(
                      activeExperiment.experiment_id,
                      'raw_json',
                    )}
                    className="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-[#101827] dark:text-slate-200 dark:hover:bg-slate-800"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    Export JSON
                  </a>
                </>
              ) : null}
            </div>
          }
        />
      )}

      <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]">
        {(
          [
            ['tables', 'Research Tables'],
            ['charts', 'Summary Charts'],
            ['summaries', 'Statistical Summaries'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setActiveTab(id)}
            className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              activeTab === id
                ? 'bg-white text-slate-900 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {activeTab === 'tables' && (
        <Panel
          title="Aggregated Research Tables"
          subtitle={
            activeExperiment
              ? `${activeExperiment.title} · ${activeExperiment.distance_metric} (k=${activeExperiment.max_edit_distance}, N=${activeExperiment.selected_dictionary_count})`
              : 'Comparison matrices across algorithms and edit distances'
          }
          noPadding={Boolean(activeExperiment)}
        >
          {activeExperiment ? (
            <div className="space-y-4">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[840px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                      <th className="px-4 py-3 font-semibold">Algorithm</th>
                      <th className="px-4 py-3 font-semibold">Metric</th>
                      <th className="px-4 py-3 font-semibold">Build (ms)</th>
                      <th className="px-4 py-3 font-semibold">Mean (ms)</th>
                      <th className="px-4 py-3 font-semibold">Median / IQR (ms)</th>
                      <th className="px-4 py-3 font-semibold">P95 / P99 (ms)</th>
                      <th className="px-4 py-3 font-semibold">QPS</th>
                      <th className="px-4 py-3 font-semibold">Heap / RSS (MB)</th>
                      <th className="px-4 py-3 font-semibold">Top-1 / Top-K / MRR</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 font-mono tabular-nums dark:divide-slate-800">
                    {activeExperiment.algorithm_results.map((r) => (
                      <tr key={r.algorithm}>
                        <td className="px-4 py-3 font-sans font-semibold text-slate-900 dark:text-slate-100">
                          {r.algorithm}
                          {r.prefix_length !== null && ` (P=${r.prefix_length})`}
                        </td>
                        <td className="px-4 py-3 text-slate-600 dark:text-slate-400">
                          {r.metric}
                        </td>
                        <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                          {r.latency_ms.index_build_ms.toFixed(3)}
                        </td>
                        <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                          {r.latency_ms.mean_query_ms.toFixed(4)}
                        </td>
                        <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                          {r.latency_ms.median_query_ms.toFixed(4)} /{' '}
                          {r.latency_ms.iqr_query_ms.toFixed(4)}
                        </td>
                        <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                          {r.latency_ms.p95_query_ms.toFixed(4)} /{' '}
                          {r.latency_ms.p99_query_ms.toFixed(4)}
                        </td>
                        <td className="px-4 py-3 text-cyan-700 dark:text-cyan-300">
                          {r.latency_ms.throughput_qps.toFixed(1)}
                        </td>
                        <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                          {r.memory.index_heap_mb.toFixed(3)} /{' '}
                          {r.memory.peak_rss_mb.toFixed(2)}
                        </td>
                        <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                          {r.accuracy.top_1_accuracy !== null
                            ? `${(r.accuracy.top_1_accuracy * 100).toFixed(1)}% / ${(
                                (r.accuracy.top_k_accuracy ?? 0) * 100
                              ).toFixed(1)}% / ${(r.accuracy.mrr ?? 0).toFixed(3)}`
                            : 'No ground truth'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {activeExperiment.bk_tree_damerau_ablation && (
                <div className="border-t border-slate-200 px-4 py-3 text-xs dark:border-slate-800">
                  <p className="font-semibold text-amber-700 dark:text-amber-300">
                    Isolated BK-Tree Damerau-Levenshtein Ablation (Non-Comparable to Primary Levenshtein Runs):
                  </p>
                  <p className="mt-1 font-mono text-slate-700 dark:text-slate-300">
                    mean={activeExperiment.bk_tree_damerau_ablation.latency_ms.mean_query_ms.toFixed(4)}ms ·
                    median={activeExperiment.bk_tree_damerau_ablation.latency_ms.median_query_ms.toFixed(4)}ms ·
                    QPS={activeExperiment.bk_tree_damerau_ablation.latency_ms.throughput_qps.toFixed(1)}
                  </p>
                </div>
              )}
            </div>
          ) : (
            <EmptyState
              icon={<FileSpreadsheet className="h-5 w-5" />}
              title="No Research Tables Available"
              description="Summary tables and CSV/JSON exports will appear once benchmark experiments complete."
            />
          )}
        </Panel>
      )}

      {activeTab === 'charts' && (
        <Panel
          title="Publication Summary Chart"
          subtitle={
            activeExperiment
              ? `${activeExperiment.experiment_id} · C++17 query latency comparison`
              : 'Interactive Recharts views from recorded experiment summaries'
          }
        >
          <ChartFrame
            height={280}
            isLoading={loading}
            isEmpty={chartSeries.length === 0}
            emptyTitle="No Summary Figures Generated"
            emptyDescription="Publication charts will populate once experimental outputs are processed."
          >
            <BarChart data={chartSeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="algorithm" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="mean_ms" name="Mean Query (ms)" fill="#2563EB" radius={[4, 4, 0, 0]} />
              <Bar dataKey="p95_ms" name="P95 Query (ms)" fill="#22D3EE" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ChartFrame>
        </Panel>
      )}

      {activeTab === 'summaries' && (
        <Panel
          title="Statistical Findings Summary"
          subtitle={
            latestAnalysis
              ? `Report ${latestAnalysis.analysis_id} · Holm-Bonferroni paired tests & practical effect sizes`
              : 'Persisted Phase 09 statistical test findings'
          }
          action={
            latestAnalysis ? (
              <a
                href={getAnalysisDownloadUrl(
                  latestAnalysis.analysis_id,
                  'statistical_tests_csv',
                )}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-[#101827] dark:text-slate-200"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                Tests CSV
              </a>
            ) : undefined
          }
        >
          {latestAnalysis &&
          latestAnalysis.hypothesis_tests.some(
            (s) => s.comparisons.length > 0,
          ) ? (
            <div className="space-y-3 text-xs">
              {latestAnalysis.hypothesis_tests.flatMap((suite) =>
                suite.comparisons.map((comp) => (
                  <div
                    key={`${suite.experiment_id}-${comp.pair_id}`}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900 dark:text-slate-100">
                        {comp.algorithm_a} vs {comp.algorithm_b} ({suite.experiment_id})
                      </span>
                      <span className="font-mono text-cyan-700 dark:text-cyan-300">
                        {comp.wilcoxon
                          ? `Wilcoxon p_adj=${comp.wilcoxon.adjusted_p_value_holm?.toFixed(6) ?? '—'}`
                          : ''}{' '}
                        {comp.permutation
                          ? `· Perm p_adj=${comp.permutation.adjusted_p_value_holm?.toFixed(6) ?? '—'}`
                          : ''}
                      </span>
                    </div>
                    {comp.effect_sizes && (
                      <p className="mt-1 text-slate-600 dark:text-slate-400">
                        {comp.effect_sizes.practical_interpretation}
                      </p>
                    )}
                  </div>
                )),
              )}
            </div>
          ) : (
            <EmptyState
              icon={<FileSpreadsheet className="h-5 w-5" />}
              title="No Statistical Analysis Reports Saved Yet"
              description="Open the Statistical Analysis page and run hypothesis testing and confidence interval analysis on completed benchmark experiments."
            />
          )}
        </Panel>
      )}

      <Panel
        title="Reproducibility Metadata"
        subtitle="Environment provenance attached to every exported research artifact"
        action={
          <ShieldCheck
            className="h-4 w-4 text-cyan-600 dark:text-cyan-400"
            aria-hidden="true"
          />
        }
      >
        <dl className="grid grid-cols-1 gap-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
            <dt className="text-slate-500 dark:text-slate-400">Engine Target</dt>
            <dd className="mt-1 font-mono font-medium text-slate-900 dark:text-slate-100">
              {cppMeta?.version
                ? `C++17 v${String(cppMeta.version)} (${String(cppMeta.cpp_standard ?? '')})`
                : 'C++17 (Native Engine)'}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
            <dt className="text-slate-500 dark:text-slate-400">
              Host Environment
            </dt>
            <dd className="mt-1 font-mono font-medium text-slate-900 dark:text-slate-100">
              {envMeta
                ? `${String(envMeta.os)} (${String(envMeta.machine)}, ${String(envMeta.cpu_logical_cores ?? '?')} cores)`
                : health
                  ? `FastAPI v${health.version}`
                  : 'FastAPI v0.1.0'}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
            <dt className="text-slate-500 dark:text-slate-400">
              Dataset SHA-256
            </dt>
            <dd className="mt-1 truncate font-mono font-medium text-slate-900 dark:text-slate-100">
              {datasetMeta?.processed_sha256
                ? String(datasetMeta.processed_sha256)
                : 'UTF-8 → UTF-32 Codepoints'}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
            <dt className="text-slate-500 dark:text-slate-400">
              Synthetic Data Policy
            </dt>
            <dd className="mt-1 font-mono font-medium text-cyan-700 dark:text-cyan-400">
              Strictly Prohibited
            </dd>
          </div>
        </dl>
      </Panel>
    </div>
  );
}
