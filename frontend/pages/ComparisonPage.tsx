import { useEffect, useMemo, useState } from 'react';
import { ShieldAlert } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { useApp } from '../context/AppContext';
import { listBenchmarks } from '../services/apiClient';
import type { BenchmarkSummary, EditDistanceMetric } from '../types/api';
import { ChartFrame } from '../components/charts/ChartFrame';
import { Button } from '../components/ui/Button';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';
import { StatusIndicator } from '../components/ui/StatusIndicator';

const ALGORITHM_LABELS: Record<string, string> = {
  bk_tree: 'BK-Tree',
  symspell: 'SymSpell',
  trie_levenshtein: 'Trie + Automaton',
};

export function ComparisonPage({ embedded = false }: { embedded?: boolean }) {
  const { navigateTo } = useApp();
  const [experiments, setExperiments] = useState<BenchmarkSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedExperimentId, setSelectedExperimentId] = useState<string>('');
  const [selectedDistance, setSelectedDistance] = useState<'all' | 1 | 2 | 3>(
    'all',
  );
  const [selectedMetric, setSelectedMetric] =
    useState<EditDistanceMetric>('levenshtein');

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    listBenchmarks(controller.signal)
      .then((res) => {
        setExperiments(res.experiments);
        if (res.experiments.length > 0) {
          setSelectedExperimentId(res.experiments[0].experiment_id);
        }
      })
      .catch(() => {
        // Offline handled via empty state
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, []);

  const filteredRuns = useMemo(
    () =>
      experiments.filter(
        (e) =>
          e.distance_metric === selectedMetric &&
          (selectedDistance === 'all' || e.max_edit_distance === selectedDistance),
      ),
    [experiments, selectedMetric, selectedDistance],
  );

  const activeRun = useMemo(() => {
    const exact = filteredRuns.find(
      (r) => r.experiment_id === selectedExperimentId,
    );
    return exact ?? filteredRuns[0] ?? null;
  }, [filteredRuns, selectedExperimentId]);

  const latencySeries = useMemo(() => {
    if (!activeRun) return [];
    return activeRun.algorithm_results.map((r) => ({
      algorithm: ALGORITHM_LABELS[r.algorithm] ?? r.algorithm,
      mean_ms: Number(r.latency_ms.mean_query_ms.toFixed(4)),
      median_ms: Number(r.latency_ms.median_query_ms.toFixed(4)),
      iqr_ms: Number(r.latency_ms.iqr_query_ms.toFixed(4)),
      p95_ms: Number(r.latency_ms.p95_query_ms.toFixed(4)),
      p99_ms: Number(r.latency_ms.p99_query_ms.toFixed(4)),
      build_ms: Number(r.latency_ms.index_build_ms.toFixed(3)),
    }));
  }, [activeRun]);

  const memorySeries = useMemo(() => {
    if (!activeRun) return [];
    return activeRun.algorithm_results.map((r) => ({
      algorithm: ALGORITHM_LABELS[r.algorithm] ?? r.algorithm,
      index_heap_mb: Number(r.memory.index_heap_mb.toFixed(4)),
      peak_rss_mb: Number(r.memory.peak_rss_mb.toFixed(2)),
    }));
  }, [activeRun]);

  const accuracySeries = useMemo(() => {
    if (!activeRun || !activeRun.has_ground_truth) return [];
    return activeRun.algorithm_results.map((r) => ({
      algorithm: ALGORITHM_LABELS[r.algorithm] ?? r.algorithm,
      top_1_pct:
        r.accuracy.top_1_accuracy !== null
          ? Number((r.accuracy.top_1_accuracy * 100).toFixed(2))
          : 0,
      top_k_pct:
        r.accuracy.top_k_accuracy !== null
          ? Number((r.accuracy.top_k_accuracy * 100).toFixed(2))
          : 0,
      mrr_pct:
        r.accuracy.mrr !== null ? Number((r.accuracy.mrr * 100).toFixed(2)) : 0,
    }));
  }, [activeRun]);

  const throughputSeries = useMemo(() => {
    if (!activeRun) return [];
    return activeRun.algorithm_results.map((r) => ({
      algorithm: ALGORITHM_LABELS[r.algorithm] ?? r.algorithm,
      qps: Number(r.latency_ms.throughput_qps.toFixed(1)),
    }));
  }, [activeRun]);

  const scalabilitySeries = useMemo(() => {
    if (filteredRuns.length === 0) return [];
    const bySize = new Map<number, Record<string, number>>();
    for (const run of filteredRuns) {
      const entry = bySize.get(run.selected_dictionary_count) ?? {
        dictionary_size: run.selected_dictionary_count,
      };
      for (const alg of run.algorithm_results) {
        entry[alg.algorithm] = Number(alg.latency_ms.mean_query_ms.toFixed(4));
      }
      bySize.set(run.selected_dictionary_count, entry);
    }
    return Array.from(bySize.values()).sort(
      (a, b) => a.dictionary_size - b.dictionary_size,
    );
  }, [filteredRuns]);

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          title="Algorithm Comparison"
          description="Interactive multi-dimensional comparison workspace for BK-Tree, SymSpell, and Trie with Levenshtein Automaton. Charts render exclusively from real C++17 trial outputs."
          status={
            <StatusIndicator
              tone={filteredRuns.length > 0 ? 'nominal' : 'pending'}
              label={`${filteredRuns.length} Matching Series`}
            />
          }
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                onClick={() => navigateTo('results', { resultsTab: 'analysis' })}
              >
                Statistical Inference
              </Button>
              <Button
                variant="primary"
                onClick={() =>
                  navigateTo('benchmark', { benchmarkTab: 'configure' })
                }
              >
                Configure Experiment
              </Button>
            </div>
          }
        />
      )}

      <Panel compact>
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                Edit Distance:
              </span>
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]">
                {(['all', 1, 2, 3] as const).map((dist) => (
                  <button
                    key={String(dist)}
                    type="button"
                    onClick={() => setSelectedDistance(dist)}
                    className={`rounded-md px-2.5 py-1 font-mono text-xs font-medium transition-colors ${
                      selectedDistance === dist
                        ? 'bg-white text-slate-900 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                        : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
                    }`}
                  >
                    {dist === 'all' ? 'All k' : `k=${dist}`}
                  </button>
                ))}
              </div>
            </div>

            {filteredRuns.length > 0 && (
              <div className="flex items-center gap-2">
                <label
                  htmlFor="active-experiment-select"
                  className="text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Experiment:
                </label>
                <select
                  id="active-experiment-select"
                  value={activeRun?.experiment_id ?? ''}
                  onChange={(e) => setSelectedExperimentId(e.target.value)}
                  className="min-h-[36px] rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
                >
                  {filteredRuns.map((run) => (
                    <option key={run.experiment_id} value={run.experiment_id}>
                      {run.experiment_id} (N={run.selected_dictionary_count}, k={run.max_edit_distance})
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          <div className="flex items-center gap-2">
            <label
              htmlFor="comparison-metric"
              className="text-xs font-semibold text-slate-700 dark:text-slate-300"
            >
              Metric:
            </label>
            <select
              id="comparison-metric"
              value={selectedMetric}
              onChange={(e) =>
                setSelectedMetric(e.target.value as EditDistanceMetric)
              }
              className="min-h-[36px] rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
            >
              <option value="levenshtein">Levenshtein</option>
              <option value="damerau_levenshtein">
                Damerau-Levenshtein (BK-Tree Ablation)
              </option>
            </select>
          </div>
        </div>
      </Panel>

      {selectedMetric === 'damerau_levenshtein' && (
        <div className="flex items-center gap-2.5 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            Damerau-Levenshtein experiments are isolated BK-Tree runs and are not
            comparable against Levenshtein-only engines (SymSpell / Trie +
            Automaton).
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel
          title="Execution Time (Query Latency)"
          subtitle={
            activeRun
              ? `${activeRun.experiment_id} · mean, median, p95 query latency (ms)`
              : 'Mean, median, p95 query latency in milliseconds'
          }
        >
          <ChartFrame
            height={250}
            isLoading={loading}
            isEmpty={latencySeries.length === 0}
            emptyTitle="Awaiting Real Benchmark Results"
            emptyDescription="No comparative latency series can be plotted until C++17 trials execute against a verified Arabic corpus."
            emptyHint="LatencyMetrics · BK-Tree vs SymSpell vs Trie + Automaton"
          >
            <BarChart data={latencySeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="algorithm" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="mean_ms" name="Mean (ms)" fill="#2563EB" radius={[4, 4, 0, 0]} />
              <Bar dataKey="median_ms" name="Median (ms)" fill="#22D3EE" radius={[4, 4, 0, 0]} />
              <Bar dataKey="p95_ms" name="P95 (ms)" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
              <Bar dataKey="p99_ms" name="P99 (ms)" fill="#F59E0B" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ChartFrame>
        </Panel>

        <Panel
          title="Memory Consumption (Index Heap & Peak RSS)"
          subtitle={
            activeRun
              ? `${activeRun.experiment_id} · estimated heap & OS Peak RSS (MB)`
              : 'Memory footprint in MB across algorithms'
          }
        >
          <ChartFrame
            height={250}
            isLoading={loading}
            isEmpty={memorySeries.length === 0}
            emptyTitle="Awaiting Real Memory Measurements"
            emptyDescription="Memory series populate after C++17 benchmark trials execute."
            emptyHint="MemoryMetrics · peak_rss_bytes & index_heap_bytes"
          >
            <BarChart data={memorySeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="algorithm" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="index_heap_mb" name="Index Heap (MB)" fill="#06B6D4" radius={[4, 4, 0, 0]} />
              <Bar dataKey="peak_rss_mb" name="Peak RSS (MB)" fill="#3B82F6" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ChartFrame>
        </Panel>

        <Panel
          title="Retrieval Accuracy (Top-1, Top-K & MRR)"
          subtitle={
            activeRun
              ? activeRun.has_ground_truth
                ? `${activeRun.experiment_id} · percentage over ${activeRun.query_count} labeled queries`
                : 'No ground-truth pairs in active query source (accuracy withheld honestly)'
              : 'Correction precision & recall over annotated error pairs'
          }
        >
          <ChartFrame
            height={250}
            isLoading={loading}
            isEmpty={accuracySeries.length === 0}
            emptyTitle={
              activeRun && !activeRun.has_ground_truth
                ? 'Ground Truth Not Available for Active Query Source'
                : 'Awaiting Ground-Truth Accuracy Results'
            }
            emptyDescription="Accuracy metrics require paired (incorrect_word, correct_word) evaluation records such as synthetic error datasets."
            emptyHint="AccuracyMetrics · top_1_accuracy, top_k_accuracy, mrr"
          >
            <BarChart data={accuracySeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="algorithm" tick={{ fontSize: 11 }} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="top_1_pct" name="Top-1 (%)" fill="#10B981" radius={[4, 4, 0, 0]} />
              <Bar dataKey="top_k_pct" name="Top-K (%)" fill="#22D3EE" radius={[4, 4, 0, 0]} />
              <Bar dataKey="mrr_pct" name="MRR (%)" fill="#6366F1" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ChartFrame>
        </Panel>

        <Panel
          title="Query Throughput (Queries / Second)"
          subtitle={
            activeRun
              ? `${activeRun.experiment_id} · C++17 steady-clock batch throughput`
              : 'Single-thread C++17 steady-clock throughput'
          }
        >
          <ChartFrame
            height={250}
            isLoading={loading}
            isEmpty={throughputSeries.length === 0}
            emptyTitle="Awaiting Throughput Measurements"
            emptyDescription="Queries/second throughput renders from measured C++17 query batches."
            emptyHint="Throughput = query_count / total_elapsed_seconds"
          >
            <BarChart data={throughputSeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="algorithm" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="qps" name="Queries / sec" fill="#2563EB" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ChartFrame>
        </Panel>

        <Panel
          title="Vocabulary Scalability Curve"
          subtitle="Mean query latency (ms) across recorded dictionary sizes N"
          className="lg:col-span-2"
        >
          <ChartFrame
            height={260}
            isLoading={loading}
            isEmpty={scalabilitySeries.length === 0}
            emptyTitle="Awaiting Multi-Size Benchmark Runs"
            emptyDescription="Run experiments across different dictionary size presets (small, medium, large, full) to plot scaling behavior."
            emptyHint="N across recorded C++17 experiment runs"
          >
            <LineChart data={scalabilitySeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="dictionary_size" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Line type="monotone" dataKey="bk_tree" name="BK-Tree (ms)" stroke="#2563EB" strokeWidth={2} dot />
              <Line type="monotone" dataKey="symspell" name="SymSpell (ms)" stroke="#22D3EE" strokeWidth={2} dot />
              <Line type="monotone" dataKey="trie_levenshtein" name="Trie + Automaton (ms)" stroke="#A855F7" strokeWidth={2} dot />
            </LineChart>
          </ChartFrame>
        </Panel>
      </div>
    </div>
  );
}
