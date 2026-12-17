import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  BarChart2,
  Download,
  Play,
  Sigma,
} from 'lucide-react';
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

import {
  fetchAnalysisExperiments,
  getAnalysisDownloadUrl,
  getSavedAnalysis,
  listSavedAnalyses,
  runStatisticalAnalysis,
} from '../services/apiClient';
import type {
  AlgorithmId,
  AnalysisExperimentInventoryResponse,
  SavedAnalysisListItem,
  StatisticalAnalysisReport,
  StatisticalTestMode,
} from '../types/api';
import { ChartFrame } from '../components/charts/ChartFrame';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';
import { StatusIndicator } from '../components/ui/StatusIndicator';

const ALGORITHM_LABELS: Record<string, string> = {
  bk_tree: 'BK-Tree',
  symspell: 'SymSpell',
  trie_levenshtein: 'Trie + Automaton',
};

const ALL_ALGORITHMS: AlgorithmId[] = [
  'bk_tree',
  'symspell',
  'trie_levenshtein',
];

function fmtNum(val: number | null | undefined, digits = 4): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return val.toFixed(digits);
}

function fmtPValue(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  if (val < 0.0001) return val.toExponential(2);
  return val.toFixed(6);
}

export function StatisticsPage({ embedded = false }: { embedded?: boolean }) {
  const [inventory, setInventory] =
    useState<AnalysisExperimentInventoryResponse | null>(null);
  const [savedAnalyses, setSavedAnalyses] = useState<SavedAnalysisListItem[]>(
    [],
  );
  const [report, setReport] = useState<StatisticalAnalysisReport | null>(null);
  const [loadingInventory, setLoadingInventory] = useState(true);
  const [running, setRunning] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Interactive statistical configuration controls
  const [analysisId, setAnalysisId] = useState('analysis_01');
  const [selectedExpIds, setSelectedExpIds] = useState<string[]>([]);
  const [selectedAlgorithms, setSelectedAlgorithms] =
    useState<AlgorithmId[]>(ALL_ALGORITHMS);
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [alpha, setAlpha] = useState<0.01 | 0.05 | 0.1>(0.05);
  const [confidenceLevel, setConfidenceLevel] = useState<0.9 | 0.95 | 0.99>(
    0.95,
  );
  const [bootstrapSamples, setBootstrapSamples] = useState<1000 | 5000>(1000);
  const [permutationSamples, setPermutationSamples] = useState<
    1000 | 2000 | 5000
  >(2000);
  const [testMode, setTestMode] = useState<StatisticalTestMode>('both');
  const [randomSeed, setRandomSeed] = useState<number>(42);

  const loadWorkspace = useCallback(async (signal?: AbortSignal) => {
    setLoadingInventory(true);
    try {
      const [inv, saved] = await Promise.all([
        fetchAnalysisExperiments(signal),
        listSavedAnalyses(signal),
      ]);
      setInventory(inv);
      setSavedAnalyses(saved.analyses);
      if (inv.valid_experiments.length > 0) {
        setSelectedExpIds((prev) =>
          prev.length > 0
            ? prev
            : inv.valid_experiments.map((e) => e.experiment_id),
        );
      }
      if (saved.analyses.length > 0) {
        const latest = await getSavedAnalysis(
          saved.analyses[0].analysis_id,
          signal,
        );
        setReport((prev) => prev ?? latest);
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return;
    } finally {
      setLoadingInventory(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadWorkspace(controller.signal);
    return () => controller.abort();
  }, [loadWorkspace]);

  const handleToggleExp = (expId: string) => {
    setSelectedExpIds((prev) =>
      prev.includes(expId)
        ? prev.filter((id) => id !== expId)
        : [...prev, expId],
    );
  };

  const handleToggleAlg = (alg: AlgorithmId) => {
    setSelectedAlgorithms((prev) => {
      if (prev.includes(alg)) {
        return prev.length > 1 ? prev.filter((a) => a !== alg) : prev;
      }
      return [...prev, alg];
    });
  };

  const handleRunAnalysis = async () => {
    setErrorMessage(null);
    setRunning(true);
    try {
      const result = await runStatisticalAnalysis({
        analysis_id: analysisId.trim() || 'analysis_01',
        experiment_ids: selectedExpIds,
        algorithms: selectedAlgorithms,
        query_data_category_filter:
          categoryFilter === 'all' ? null : categoryFilter,
        alpha,
        confidence_level: confidenceLevel,
        bootstrap_resamples: bootstrapSamples,
        permutation_resamples: permutationSamples,
        random_seed: randomSeed,
        test_mode: testMode,
        generate_figures: true,
      });
      setReport(result);
      const saved = await listSavedAnalyses();
      setSavedAnalyses(saved.analyses);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : 'Statistical analysis failed.',
      );
    } finally {
      setRunning(false);
    }
  };

  const handleLoadSaved = async (savedId: string) => {
    if (!savedId) return;
    setErrorMessage(null);
    try {
      const loaded = await getSavedAnalysis(savedId);
      setReport(loaded);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : 'Failed to load saved report.',
      );
    }
  };

  const latestDescriptive = useMemo(() => {
    if (!report || report.descriptive_statistics.length === 0) return [];
    const primaryOnly = report.descriptive_statistics.filter(
      (r) => r.comparable_to_primary,
    );
    const targetExp = primaryOnly[0]?.experiment_id;
    return primaryOnly.filter((r) => r.experiment_id === targetExp);
  }, [report]);

  const medianChartData = useMemo(
    () =>
      latestDescriptive.map((r) => {
        const ci =
          report?.confidence_intervals?.[
            `${r.experiment_id}::${r.algorithm}`
          ]?.median_latency_ms;
        return {
          algorithm: ALGORITHM_LABELS[r.algorithm] ?? r.algorithm,
          median_ms: Number((r.latency_ms.median ?? 0).toFixed(4)),
          ci_lower: Number((ci?.lower ?? r.latency_ms.median ?? 0).toFixed(4)),
          ci_upper: Number((ci?.upper ?? r.latency_ms.median ?? 0).toFixed(4)),
          p95_ms: Number((r.latency_ms.p95 ?? 0).toFixed(4)),
        };
      }),
    [latestDescriptive, report],
  );

  const memoryChartData = useMemo(
    () =>
      latestDescriptive.map((r) => ({
        algorithm: ALGORITHM_LABELS[r.algorithm] ?? r.algorithm,
        index_heap_mb: Number(r.memory.index_heap_mb.toFixed(4)),
        peak_rss_mb: Number(r.memory.peak_rss_mb.toFixed(2)),
      })),
    [latestDescriptive],
  );

  const activeDolanMore = useMemo(
    () =>
      report?.dolan_more_profiles.find((p) => p.available && p.series.length > 0) ??
      null,
    [report],
  );

  const activeAccuracyReport = useMemo(() => {
    if (!report) return null;
    return (
      report.accuracy_and_errors.find((rep) =>
        Object.values(rep.by_algorithm).some((a) => a.ground_truth_available),
      ) ?? null
    );
  }, [report]);

  const accuracyChartData = useMemo(() => {
    if (!activeAccuracyReport) return [];
    return Object.values(activeAccuracyReport.by_algorithm)
      .filter((a) => a.ground_truth_available)
      .map((a) => ({
        algorithm: ALGORITHM_LABELS[a.algorithm] ?? a.algorithm,
        top_1_pct: Number(((a.top_1_accuracy ?? 0) * 100).toFixed(2)),
        top_3_pct:
          a.top_3_accuracy !== null
            ? Number((a.top_3_accuracy * 100).toFixed(2))
            : Number(((a.top_k_accuracy ?? 0) * 100).toFixed(2)),
        top_5_pct:
          a.top_5_accuracy !== null
            ? Number((a.top_5_accuracy * 100).toFixed(2))
            : Number(((a.top_k_accuracy ?? 0) * 100).toFixed(2)),
        mrr_pct: Number(((a.mrr ?? 0) * 100).toFixed(2)),
      }));
  }, [activeAccuracyReport]);

  const errorTaxonomyChartData = useMemo(() => {
    if (!activeAccuracyReport) return [];
    return Object.values(activeAccuracyReport.by_algorithm)
      .filter((a) => a.error_taxonomy !== null)
      .map((a) => ({
        algorithm: ALGORITHM_LABELS[a.algorithm] ?? a.algorithm,
        ranking_error: a.error_taxonomy?.ranking_error ?? 0,
        missing_target: a.error_taxonomy?.missing_target_error ?? 0,
        no_result: a.error_taxonomy?.no_result_error ?? 0,
      }));
  }, [activeAccuracyReport]);

  const scalingChartData = useMemo(() => {
    if (!report || report.scaling_analysis.status !== 'completed') return [];
    const byN = new Map<number, Record<string, number>>();
    for (const [alg, pts] of Object.entries(
      report.scaling_analysis.series_by_algorithm,
    )) {
      for (const pt of pts) {
        const entry = byN.get(pt.dictionary_size) ?? {
          dictionary_size: pt.dictionary_size,
        };
        if (pt.median_query_ms !== null) {
          entry[alg] = Number(pt.median_query_ms.toFixed(4));
        }
        byN.set(pt.dictionary_size, entry);
      }
    }
    return Array.from(byN.values()).sort(
      (a, b) => a.dictionary_size - b.dictionary_size,
    );
  }, [report]);

  const queryCategories = useMemo(() => {
    if (!inventory) return [];
    return Object.keys(inventory.query_category_counts);
  }, [inventory]);

  const backendLabel = inventory?.capabilities
    ? inventory.capabilities.scipy_available
      ? 'SciPy + NumPy Active'
      : 'Exact Pure-Python Inference Active'
    : 'Statistical Pipeline Ready';

  return (
    <div className="space-y-6">
      {embedded ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 dark:border-slate-800/80 dark:bg-[#101827]">
          <StatusIndicator
            tone={
              report && report.valid_experiments_count > 0
                ? 'nominal'
                : 'pending'
            }
            label={backendLabel}
          />
          <div className="flex flex-wrap items-center gap-2">
            {savedAnalyses.length > 0 && (
              <select
                aria-label="Load Saved Statistical Report"
                value={report?.analysis_id ?? ''}
                onChange={(e) => handleLoadSaved(e.target.value)}
                className="min-h-[36px] rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
              >
                {savedAnalyses.map((item) => (
                  <option key={item.analysis_id} value={item.analysis_id}>
                    {item.analysis_id} ({item.valid_experiments_count} exp)
                  </option>
                ))}
              </select>
            )}
            <Button
              variant="primary"
              onClick={handleRunAnalysis}
              disabled={
                running ||
                loadingInventory ||
                (inventory?.valid_count ?? 0) === 0 ||
                selectedExpIds.length === 0
              }
            >
              <Play className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              {running ? 'Analyzing…' : 'Run Statistical Analysis'}
            </Button>
          </div>
        </div>
      ) : (
        <PageHeader
          title="Statistical Analysis & Inference"
          description="Reproducible paired non-parametric inference, seeded bootstrap CIs, Holm-Bonferroni adjustment, effect sizes, empirical scaling, and orthographic ablations computed exclusively from real Phase 08 benchmark artifacts."
          status={
            <StatusIndicator
              tone={
                report && report.valid_experiments_count > 0
                  ? 'nominal'
                  : 'pending'
              }
              label={backendLabel}
            />
          }
          actions={
            <div className="flex flex-wrap items-center gap-2">
              {savedAnalyses.length > 0 && (
                <select
                  aria-label="Load Saved Statistical Report"
                  value={report?.analysis_id ?? ''}
                  onChange={(e) => handleLoadSaved(e.target.value)}
                  className="min-h-[36px] rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
                >
                  {savedAnalyses.map((item) => (
                    <option key={item.analysis_id} value={item.analysis_id}>
                      {item.analysis_id} ({item.valid_experiments_count} exp)
                    </option>
                  ))}
                </select>
              )}
              <Button
                variant="primary"
                onClick={handleRunAnalysis}
                disabled={
                  running ||
                  loadingInventory ||
                  (inventory?.valid_count ?? 0) === 0 ||
                  selectedExpIds.length === 0
                }
              >
                <Play className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
                {running ? 'Analyzing…' : 'Run Statistical Analysis'}
              </Button>
            </div>
          }
        />
      )}

      {errorMessage && (
        <div className="flex items-center gap-2.5 rounded-xl border border-red-300 bg-red-50 px-4 py-3 text-xs text-red-900 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-200">
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMessage}</span>
        </div>
      )}

      {inventory && inventory.excluded_count > 0 && (
        <Panel
          compact
          title={`Excluded / Incomplete Experiments Preserved (${inventory.excluded_count})`}
          subtitle="Incomplete or invalid artifacts are never silently hidden or dropped"
        >
          <div className="space-y-2 text-xs">
            {inventory.excluded_experiments.map((ex) => (
              <div
                key={ex.experiment_id}
                className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-amber-950 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200"
              >
                <span className="font-mono font-semibold">
                  {ex.experiment_id}
                </span>{' '}
                (status: {ex.status}): {ex.reasons.join(' · ')}
              </div>
            ))}
          </div>
        </Panel>
      )}

      <Panel
        compact
        title="Statistical Protocol & Cohort Selection"
        subtitle="Controlled parameters for descriptive summaries, paired hypothesis testing, and bootstrap resampling"
      >
        <div className="space-y-4 text-xs">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
            <label className="block space-y-1">
              <span className="font-semibold text-slate-700 dark:text-slate-300">
                Analysis Run ID
              </span>
              <input
                type="text"
                value={analysisId}
                onChange={(e) => setAnalysisId(e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-xs text-slate-900 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
              />
            </label>

            <label className="block space-y-1">
              <span className="font-semibold text-slate-700 dark:text-slate-300">
                Query Dataset Category
              </span>
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-xs text-slate-900 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
              >
                <option value="all">All Valid Categories (Stratified)</option>
                {queryCategories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </label>

            <label className="block space-y-1">
              <span className="font-semibold text-slate-700 dark:text-slate-300">
                Paired Hypothesis Test
              </span>
              <select
                value={testMode}
                onChange={(e) =>
                  setTestMode(e.target.value as StatisticalTestMode)
                }
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-xs text-slate-900 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
              >
                <option value="both">Wilcoxon + Paired Permutation</option>
                <option value="wilcoxon">Wilcoxon Signed-Rank Only</option>
                <option value="permutation">Paired Permutation Only</option>
              </select>
            </label>

            <label className="block space-y-1">
              <span className="font-semibold text-slate-700 dark:text-slate-300">
                Random Seed
              </span>
              <input
                type="number"
                value={randomSeed}
                onChange={(e) => setRandomSeed(Number(e.target.value) || 42)}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-xs text-slate-900 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
              />
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-6">
            <div className="flex items-center gap-2">
              <span className="font-semibold text-slate-700 dark:text-slate-300">
                Significance (α):
              </span>
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]">
                {([0.01, 0.05, 0.1] as const).map((val) => (
                  <button
                    key={val}
                    type="button"
                    onClick={() => setAlpha(val)}
                    className={`rounded-md px-2.5 py-1 font-mono font-medium transition-colors ${
                      alpha === val
                        ? 'bg-white text-slate-900 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                        : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                    }`}
                  >
                    α={val.toFixed(2)}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex items-center gap-2">
              <span className="font-semibold text-slate-700 dark:text-slate-300">
                Confidence Level:
              </span>
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]">
                {([0.9, 0.95, 0.99] as const).map((val) => (
                  <button
                    key={val}
                    type="button"
                    onClick={() => setConfidenceLevel(val)}
                    className={`rounded-md px-2.5 py-1 font-mono font-medium transition-colors ${
                      confidenceLevel === val
                        ? 'bg-white text-slate-900 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                        : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                    }`}
                  >
                    {Math.round(val * 100)}%
                  </button>
                ))}
              </div>
            </div>

            <div className="flex items-center gap-2">
              <span className="font-semibold text-slate-700 dark:text-slate-300">
                Bootstrap B:
              </span>
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]">
                {([1000, 5000] as const).map((val) => (
                  <button
                    key={val}
                    type="button"
                    onClick={() => setBootstrapSamples(val)}
                    className={`rounded-md px-2.5 py-1 font-mono font-medium tabular-nums transition-colors ${
                      bootstrapSamples === val
                        ? 'bg-white text-slate-900 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                        : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                    }`}
                  >
                    {val}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex items-center gap-2">
              <span className="font-semibold text-slate-700 dark:text-slate-300">
                Permutations:
              </span>
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]">
                {([1000, 2000, 5000] as const).map((val) => (
                  <button
                    key={val}
                    type="button"
                    onClick={() => setPermutationSamples(val)}
                    className={`rounded-md px-2.5 py-1 font-mono font-medium tabular-nums transition-colors ${
                      permutationSamples === val
                        ? 'bg-white text-slate-900 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                        : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                    }`}
                  >
                    {val}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-4 border-t border-slate-200 pt-3 dark:border-slate-800">
            <span className="font-semibold text-slate-700 dark:text-slate-300">
              Algorithms:
            </span>
            {ALL_ALGORITHMS.map((alg) => (
              <label
                key={alg}
                className="inline-flex cursor-pointer items-center gap-1.5 font-mono"
              >
                <input
                  type="checkbox"
                  checked={selectedAlgorithms.includes(alg)}
                  onChange={() => handleToggleAlg(alg)}
                />
                <span>{ALGORITHM_LABELS[alg]}</span>
              </label>
            ))}
          </div>

          {inventory && inventory.valid_experiments.length > 0 && (
            <div className="border-t border-slate-200 pt-3 dark:border-slate-800">
              <div className="mb-2 flex items-center justify-between">
                <span className="font-semibold text-slate-700 dark:text-slate-300">
                  Validated Experiments ({selectedExpIds.length}/
                  {inventory.valid_experiments.length} selected)
                </span>
                <button
                  type="button"
                  onClick={() =>
                    setSelectedExpIds(
                      inventory.valid_experiments.map((e) => e.experiment_id),
                    )
                  }
                  className="font-mono text-cyan-600 hover:underline dark:text-cyan-400"
                >
                  Select All Valid
                </button>
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {inventory.valid_experiments.map((exp) => (
                  <label
                    key={exp.experiment_id}
                    className="flex cursor-pointer items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-800 dark:bg-[#0B1120]"
                  >
                    <input
                      type="checkbox"
                      checked={selectedExpIds.includes(exp.experiment_id)}
                      onChange={() => handleToggleExp(exp.experiment_id)}
                      className="mt-0.5"
                    />
                    <div className="min-w-0">
                      <p className="truncate font-mono font-semibold text-slate-900 dark:text-slate-100">
                        {exp.experiment_id}
                      </p>
                      <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">
                        N={exp.selected_dictionary_count} · k=
                        {exp.max_edit_distance} · {exp.query_data_category}
                      </p>
                    </div>
                  </label>
                ))}
              </div>
            </div>
          )}
        </div>
      </Panel>

      {report && report.warnings.length > 0 && (
        <div className="space-y-1 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-950 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          {report.warnings.map((w, idx) => (
            <p key={idx}>• {w}</p>
          ))}
          <p className="text-[11px] opacity-90">
            {report.data_stratification.synthetic_vs_real_policy}
          </p>
        </div>
      )}

      {report && (
        <Panel
          compact
          title={`Export Research Tables & Artifacts (${report.analysis_id})`}
          subtitle={`Full-precision CSV/JSON tables persisted under results/processed/analysis/${report.analysis_id}/`}
        >
          <div className="flex flex-wrap gap-2 text-xs">
            {(
              [
                ['report_json', 'Full Analysis JSON'],
                ['performance_summary_csv', 'Performance CSV'],
                ['accuracy_summary_csv', 'Accuracy CSV'],
                ['statistical_tests_csv', 'Hypothesis Tests CSV'],
                ['scaling_summary_csv', 'Scaling CSV'],
                ['ablation_summary_csv', 'Ablation CSV'],
              ] as const
            ).map(([key, label]) => (
              <a
                key={key}
                href={getAnalysisDownloadUrl(report.analysis_id, key)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-[#101827] dark:text-slate-200 dark:hover:bg-slate-800"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                {label}
              </a>
            ))}
          </div>
        </Panel>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel
          title="Descriptive Query Latency & Bootstrap CIs"
          subtitle={
            report
              ? `Median, IQR, P95, P99, and ${Math.round(report.config.confidence_level * 100)}% percentile bootstrap CI (B=${report.config.bootstrap_resamples}, seed=${report.config.random_seed})`
              : 'Robust central tendency and dispersion from real trials'
          }
          noPadding
        >
          <div className="overflow-x-auto">
            <table className="w-full min-w-[620px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                  <th className="px-4 py-2.5 font-semibold">Algorithm</th>
                  <th className="px-4 py-2.5 text-right font-semibold">
                    Median (ms)
                  </th>
                  <th className="px-4 py-2.5 text-right font-semibold">
                    IQR (ms)
                  </th>
                  <th className="px-4 py-2.5 text-right font-semibold">
                    P95 / P99 (ms)
                  </th>
                  <th className="px-4 py-2.5 text-right font-semibold">
                    Bootstrap CI
                  </th>
                  <th className="px-4 py-2.5 text-right font-semibold">
                    Heap / RSS (MB)
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 font-mono tabular-nums dark:divide-slate-800">
                {latestDescriptive.length > 0 ? (
                  latestDescriptive.map((row) => {
                    const ci =
                      report?.confidence_intervals?.[
                        `${row.experiment_id}::${row.algorithm}`
                      ]?.median_latency_ms;
                    return (
                      <tr key={`${row.experiment_id}-${row.algorithm}`}>
                        <td className="px-4 py-3 font-sans font-medium text-slate-900 dark:text-slate-100">
                          {ALGORITHM_LABELS[row.algorithm] ?? row.algorithm}
                          <div className="font-mono text-[10px] text-slate-500">
                            {row.experiment_id} · n={row.latency_ms.count}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-right text-slate-800 dark:text-slate-200">
                          {fmtNum(row.latency_ms.median, 4)}
                        </td>
                        <td className="px-4 py-3 text-right text-slate-600 dark:text-slate-400">
                          {fmtNum(row.latency_ms.iqr, 4)}
                        </td>
                        <td className="px-4 py-3 text-right text-slate-600 dark:text-slate-400">
                          {fmtNum(row.latency_ms.p95, 4)} /{' '}
                          {fmtNum(row.latency_ms.p99, 4)}
                        </td>
                        <td className="px-4 py-3 text-right text-cyan-700 dark:text-cyan-300">
                          {ci && ci.lower !== null && ci.upper !== null
                            ? `[${fmtNum(ci.lower, 4)}, ${fmtNum(ci.upper, 4)}]`
                            : 'Insufficient n'}
                        </td>
                        <td className="px-4 py-3 text-right text-slate-600 dark:text-slate-400">
                          {row.memory.index_heap_mb.toFixed(3)} est /{' '}
                          {row.memory.peak_rss_mb.toFixed(2)} OS
                        </td>
                      </tr>
                    );
                  })
                ) : (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-4 py-6 text-center font-sans text-slate-500 dark:text-slate-400"
                    >
                      Run statistical analysis against completed benchmark runs
                      to inspect latency distributions and confidence intervals.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel
          title="Paired Hypothesis Tests & Effect Sizes"
          subtitle="All pairwise comparisons reported with raw & Holm-Bonferroni adjusted p-values, Rank-Biserial r, and Cohen's d_z"
          noPadding
        >
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                  <th className="px-4 py-2.5 font-semibold">Paired Comparison</th>
                  <th className="px-4 py-2.5 text-right font-semibold">n</th>
                  <th className="px-4 py-2.5 text-right font-semibold">
                    Wilcoxon W / p_adj
                  </th>
                  <th className="px-4 py-2.5 text-right font-semibold">
                    Perm p_raw / p_adj
                  </th>
                  <th className="px-4 py-2.5 text-right font-semibold">
                    Rank-Biserial r / d_z
                  </th>
                  <th className="px-4 py-2.5 text-right font-semibold">
                    Holm Result
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 font-mono tabular-nums dark:divide-slate-800">
                {report &&
                report.hypothesis_tests.some((s) => s.comparisons.length > 0) ? (
                  report.hypothesis_tests.flatMap((suite) =>
                    suite.comparisons.map((comp) => (
                      <tr key={`${suite.experiment_id}-${comp.pair_id}`}>
                        <td className="px-4 py-3 font-sans font-medium text-slate-900 dark:text-slate-100">
                          {ALGORITHM_LABELS[comp.algorithm_a] ??
                            comp.algorithm_a}{' '}
                          vs{' '}
                          {ALGORITHM_LABELS[comp.algorithm_b] ??
                            comp.algorithm_b}
                          <div className="font-mono text-[10px] text-slate-500">
                            {suite.experiment_id} · Δmed=
                            {fmtNum(
                              comp.effect_sizes?.median_difference_a_minus_b,
                              4,
                            )}
                            ms
                          </div>
                        </td>
                        <td className="px-4 py-3 text-right text-slate-600 dark:text-slate-400">
                          {comp.wilcoxon?.sample_size ??
                            comp.permutation?.sample_size ??
                            0}
                        </td>
                        <td className="px-4 py-3 text-right text-slate-700 dark:text-slate-300">
                          {comp.wilcoxon
                            ? `${fmtNum(comp.wilcoxon.statistic, 1)} / ${fmtPValue(comp.wilcoxon.adjusted_p_value_holm)}`
                            : '—'}
                        </td>
                        <td className="px-4 py-3 text-right text-slate-700 dark:text-slate-300">
                          {comp.permutation
                            ? `${fmtPValue(comp.permutation.raw_p_value)} / ${fmtPValue(comp.permutation.adjusted_p_value_holm)}`
                            : '—'}
                        </td>
                        <td className="px-4 py-3 text-right text-slate-700 dark:text-slate-300">
                          {fmtNum(comp.effect_sizes?.rank_biserial_r, 3)} (
                          {comp.effect_sizes?.rank_biserial_magnitude ?? '—'}) /{' '}
                          {fmtNum(comp.effect_sizes?.cohens_dz, 3)}
                        </td>
                        <td className="px-4 py-3 text-right font-sans">
                          {!comp.compatible ? (
                            <span className="text-amber-600 dark:text-amber-400">
                              Incompatible
                            </span>
                          ) : comp.wilcoxon?.significant_at_alpha ||
                            comp.permutation?.significant_at_alpha ? (
                            <span className="font-semibold text-emerald-700 dark:text-emerald-400">
                              Significant (p_adj &lt; {suite.alpha})
                            </span>
                          ) : (
                            <span className="text-slate-500 dark:text-slate-400">
                              Not significant
                            </span>
                          )}
                        </td>
                      </tr>
                    )),
                  )
                ) : (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-4 py-6 text-center font-sans text-slate-500 dark:text-slate-400"
                    >
                      No paired hypothesis test results computed yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Panel>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel
          title="Dolan-Moré Performance Profiles"
          subtitle="Cumulative probability P(r_{p,s} ≤ τ) across paired Arabic queries"
        >
          <ChartFrame
            height={240}
            isEmpty={!activeDolanMore}
            emptyTitle="Performance Profiles Pending Analysis"
            emptyDescription="Requires paired per-query latency vectors from at least two algorithms in a completed experiment."
            emptyHint="statistical_analysis/descriptive.py · τ ≥ 1.0"
          >
            <LineChart data={activeDolanMore?.series ?? []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="tau" tick={{ fontSize: 11 }} />
              <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Line
                type="stepAfter"
                dataKey="bk_tree"
                name="BK-Tree"
                stroke="#2563EB"
                strokeWidth={2}
                dot={false}
              />
              <Line
                type="stepAfter"
                dataKey="symspell"
                name="SymSpell"
                stroke="#22D3EE"
                strokeWidth={2}
                dot={false}
              />
              <Line
                type="stepAfter"
                dataKey="trie_levenshtein"
                name="Trie + Automaton"
                stroke="#A855F7"
                strokeWidth={2}
                dot={false}
              />
            </LineChart>
          </ChartFrame>
        </Panel>

        <Panel
          title="Median Latency & P95 Comparison"
          subtitle="Query latency distribution across comparable primary runs"
        >
          <ChartFrame
            height={240}
            isEmpty={medianChartData.length === 0}
            emptyTitle="Latency Chart Pending Analysis"
            emptyDescription="Run statistical analysis to visualize per-query median, bootstrap CI bounds, and P95 latency."
            emptyHint="Per-query steady-clock timings (ms)"
          >
            <BarChart data={medianChartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="algorithm" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar
                dataKey="median_ms"
                name="Median (ms)"
                fill="#22D3EE"
                radius={[4, 4, 0, 0]}
              />
              <Bar
                dataKey="p95_ms"
                name="P95 (ms)"
                fill="#8B5CF6"
                radius={[4, 4, 0, 0]}
              />
            </BarChart>
          </ChartFrame>
        </Panel>

        <Panel
          title="Separated Memory Footprint"
          subtitle="Estimated index structure heap MB vs OS-measured process peak RSS MB"
        >
          <ChartFrame
            height={240}
            isEmpty={memoryChartData.length === 0}
            emptyTitle="Memory Chart Pending Analysis"
            emptyDescription="Estimated index heap and OS Peak RSS are always tracked and plotted separately."
            emptyHint="index_heap_bytes vs peak_rss_bytes"
          >
            <BarChart data={memoryChartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="algorithm" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar
                dataKey="index_heap_mb"
                name="Index Heap Est. (MB)"
                fill="#06B6D4"
                radius={[4, 4, 0, 0]}
              />
              <Bar
                dataKey="peak_rss_mb"
                name="OS Peak RSS (MB)"
                fill="#2563EB"
                radius={[4, 4, 0, 0]}
              />
            </BarChart>
          </ChartFrame>
        </Panel>

        <Panel
          title="Empirical Scaling Analysis (Log-Log OLS)"
          subtitle="Dictionary size N vs median query latency (ms) without extrapolation"
        >
          {report && report.scaling_analysis.status === 'completed' ? (
            <div className="space-y-3">
              <ChartFrame
                height={200}
                isEmpty={scalingChartData.length === 0}
              >
                <LineChart data={scalingChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="dictionary_size" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line
                    type="monotone"
                    dataKey="bk_tree"
                    name="BK-Tree (ms)"
                    stroke="#2563EB"
                    strokeWidth={2}
                    dot
                  />
                  <Line
                    type="monotone"
                    dataKey="symspell"
                    name="SymSpell (ms)"
                    stroke="#22D3EE"
                    strokeWidth={2}
                    dot
                  />
                  <Line
                    type="monotone"
                    dataKey="trie_levenshtein"
                    name="Trie + Automaton (ms)"
                    stroke="#A855F7"
                    strokeWidth={2}
                    dot
                  />
                </LineChart>
              </ChartFrame>
              <div className="grid grid-cols-1 gap-2 font-mono text-[11px] sm:grid-cols-3">
                {Object.entries(
                  report.scaling_analysis.fits_by_algorithm,
                ).map(([alg, fit]) => (
                  <div
                    key={alg}
                    className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-800 dark:bg-[#0B1120]"
                  >
                    <p className="font-sans font-semibold text-slate-900 dark:text-slate-100">
                      {ALGORITHM_LABELS[alg] ?? alg}
                    </p>
                    <p className="text-slate-600 dark:text-slate-400">
                      β={fmtNum(fit.query_median_latency.beta, 3)} · R²=
                      {fmtNum(fit.query_median_latency.r_squared, 3)}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <ChartFrame
              height={240}
              isEmpty
              emptyTitle="Scaling Curves Unavailable"
              emptyDescription={
                report?.scaling_analysis.reason ??
                'Requires completed benchmark runs across at least 2 distinct dictionary sizes under identical protocol settings.'
              }
              emptyHint="statistical_analysis/scaling.py"
            />
          )}
        </Panel>

        <Panel
          title="Accuracy Comparison (Top-1, Top-3, Top-5 & MRR)"
          subtitle={
            activeAccuracyReport
              ? `${activeAccuracyReport.experiment_id} · ${activeAccuracyReport.query_data_category}`
              : 'Computed only when real ground-truth labels exist'
          }
        >
          <ChartFrame
            height={240}
            isEmpty={accuracyChartData.length === 0}
            emptyTitle="Ground-Truth Accuracy Unavailable"
            emptyDescription="Requires labeled query pairs such as synthetic_evaluation_data or corpus_sample."
            emptyHint="statistical_analysis/accuracy_analysis.py"
          >
            <BarChart data={accuracyChartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="algorithm" tick={{ fontSize: 11 }} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="top_1_pct" name="Top-1 (%)" fill="#10B981" radius={[4, 4, 0, 0]} />
              <Bar dataKey="top_3_pct" name="Top-3 (%)" fill="#06B6D4" radius={[4, 4, 0, 0]} />
              <Bar dataKey="top_5_pct" name="Top-5 (%)" fill="#6366F1" radius={[4, 4, 0, 0]} />
              <Bar dataKey="mrr_pct" name="MRR (%)" fill="#F59E0B" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ChartFrame>
        </Panel>

        <Panel
          title="Error Taxonomy Breakdown"
          subtitle="Ranking errors, missing target errors, and zero-candidate queries"
        >
          <ChartFrame
            height={240}
            isEmpty={errorTaxonomyChartData.length === 0}
            emptyTitle="Error Breakdown Unavailable"
            emptyDescription="Requires per-query predictions paired with ground-truth reference words."
            emptyHint="ranking_error vs missing_target vs no_result"
          >
            <BarChart data={errorTaxonomyChartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
              <XAxis dataKey="algorithm" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="ranking_error" name="Ranking Error" fill="#F59E0B" radius={[4, 4, 0, 0]} />
              <Bar dataKey="missing_target" name="Target Missing" fill="#EF4444" radius={[4, 4, 0, 0]} />
              <Bar dataKey="no_result" name="No Result" fill="#64748B" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ChartFrame>
        </Panel>
      </div>

      <Panel
        title="Controlled Single-Variable Ablation Studies"
        subtitle="Isolates normalization flags, max_edit_distance, SymSpell prefix length, and Damerau-Levenshtein metric without confounded comparisons"
        action={<Sigma className="h-4 w-4 text-slate-400" aria-hidden="true" />}
      >
        {report && report.ablation_analysis.ablations.length > 0 ? (
          <div className="space-y-4">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                    <th className="px-4 py-2 font-semibold">Factor</th>
                    <th className="px-4 py-2 font-semibold">Algorithm</th>
                    <th className="px-4 py-2 font-semibold">Baseline → Variant</th>
                    <th className="px-4 py-2 text-right font-semibold">
                      Δ Median (ms)
                    </th>
                    <th className="px-4 py-2 text-right font-semibold">
                      Relative Δ (%)
                    </th>
                    <th className="px-4 py-2 text-right font-semibold">
                      Δ Top-1 (pp)
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 font-mono tabular-nums dark:divide-slate-800">
                  {report.ablation_analysis.ablations.map((ab, idx) => (
                    <tr key={idx}>
                      <td className="px-4 py-2.5 font-sans font-medium text-slate-900 dark:text-slate-100">
                        {ab.ablation_factor}
                      </td>
                      <td className="px-4 py-2.5">
                        {ALGORITHM_LABELS[ab.algorithm] ?? ab.algorithm}
                      </td>
                      <td className="px-4 py-2.5 text-[11px] text-slate-600 dark:text-slate-400">
                        {ab.baseline_experiment_id} → {ab.variant_experiment_id}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {fmtNum(ab.deltas.median_latency_delta_ms, 4)}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {ab.deltas.relative_median_change_pct !== null
                          ? `${ab.deltas.relative_median_change_pct.toFixed(2)}%`
                          : '—'}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {ab.deltas.top_1_accuracy_delta_pp !== null
                          ? `${ab.deltas.top_1_accuracy_delta_pp.toFixed(2)} pp`
                          : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {report.ablation_analysis.confounded_pairs_rejected.length > 0 && (
              <p className="text-[11px] text-amber-700 dark:text-amber-300">
                Rejected {report.ablation_analysis.confounded_pairs_rejected.length}{' '}
                confounded experiment pair(s) differing on multiple parameters
                simultaneously.
              </p>
            )}
          </div>
        ) : (
          <EmptyState
            icon={<BarChart2 className="h-5 w-5" />}
            title="No Single-Variable Ablation Pairs Found"
            description={
              report?.ablation_analysis.missing_configurations_note ??
              'Run paired experiments changing exactly one parameter (e.g., Arabic normalization flags, max_edit_distance, SymSpell prefix_length, or BK-Tree Damerau ablation) to unlock controlled ablation analysis.'
            }
            hint="statistical_analysis/ablation.py"
          />
        )}
      </Panel>

      {report && (
        <Panel
          title="Generated Research Figures Inventory (12 Standard Plots)"
          subtitle={
            report.visualizations.matplotlib_available
              ? `Matplotlib active (${report.visualizations.figures_generated_count} rendered to results/figures/${report.analysis_id}/)`
              : 'Matplotlib not installed in runtime environment; full structured chart datasets remain exportable via JSON/CSV.'
          }
          noPadding
        >
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                  <th className="px-4 py-2.5 font-semibold">Figure ID</th>
                  <th className="px-4 py-2.5 font-semibold">Title</th>
                  <th className="px-4 py-2.5 font-semibold">Status</th>
                  <th className="px-4 py-2.5 text-right font-semibold">
                    Exports
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {report.visualizations.figures.map((fig) => {
                  const filename = fig.png_relative_path
                    ? fig.png_relative_path.split('/').pop()
                    : null;
                  const pdfName = fig.pdf_relative_path
                    ? fig.pdf_relative_path.split('/').pop()
                    : null;
                  return (
                    <tr key={fig.figure_id}>
                      <td className="px-4 py-2.5 font-mono text-slate-800 dark:text-slate-200">
                        {fig.figure_id}
                      </td>
                      <td className="px-4 py-2.5 text-slate-700 dark:text-slate-300">
                        {fig.title}
                        {fig.unavailable_reason && (
                          <div className="text-[11px] text-slate-500">
                            {fig.unavailable_reason}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-slate-600 dark:text-slate-400">
                        {fig.render_status}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {filename && pdfName ? (
                          <div className="inline-flex gap-2">
                            <a
                              href={getAnalysisDownloadUrl(
                                report.analysis_id,
                                `figure:${filename}`,
                              )}
                              className="font-mono text-cyan-700 hover:underline dark:text-cyan-300"
                            >
                              PNG
                            </a>
                            <a
                              href={getAnalysisDownloadUrl(
                                report.analysis_id,
                                `figure:${pdfName}`,
                              )}
                              className="font-mono text-cyan-700 hover:underline dark:text-cyan-300"
                            >
                              PDF
                            </a>
                          </div>
                        ) : (
                          <span className="font-mono text-[11px] text-slate-400">
                            —
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
}
