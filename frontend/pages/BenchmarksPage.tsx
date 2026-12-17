import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  Play,
  RotateCcw,
  ShieldAlert,
  Terminal,
} from 'lucide-react';

import { ALGORITHM_EXPLORER_DETAILS } from '../config/platform';
import { useApp } from '../context/AppContext';
import {
  getBenchmarkDownloadUrl,
  listDatasets,
  runBenchmark,
} from '../services/apiClient';
import type {
  AlgorithmId,
  ArabicNormalizationProfile,
  BenchmarkQuerySource,
  BenchmarkRunRequest,
  BenchmarkSizePreset,
  BenchmarkSummary,
  DatasetManifest,
  EditDistanceMetric,
} from '../types/api';
import { Button } from '../components/ui/Button';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';
import { StatusIndicator } from '../components/ui/StatusIndicator';

interface LogEntry {
  timestamp: string;
  level: 'INFO' | 'WARN' | 'ERROR';
  message: string;
}

const SIZE_PRESET_LABELS: Record<BenchmarkSizePreset, string> = {
  small: 'Small (up to 1,000)',
  medium: 'Medium (up to 10,000)',
  large: 'Large (up to 50,000)',
  full: 'Full Dataset',
  custom: 'Custom Cap',
};

export function BenchmarksPage({ embedded = false }: { embedded?: boolean }) {
  const { health, pushNotification, refreshDiagnostics, navigateTo } = useApp();

  const [datasets, setDatasets] = useState<DatasetManifest[]>([]);
  const [datasetsLoading, setDatasetsLoading] = useState(true);

  const [experimentId, setExperimentId] = useState('exp_arabic_baseline_01');
  const [title, setTitle] = useState(
    'Arabic Approximate Matching Controlled Benchmark',
  );
  const [selectedAlgorithms, setSelectedAlgorithms] = useState<AlgorithmId[]>([
    'bk_tree',
    'symspell',
    'trie_levenshtein',
  ]);
  const [datasetSelection, setDatasetSelection] = useState<string>('');
  const [sizePreset, setSizePreset] = useState<BenchmarkSizePreset>('full');
  const [customSizeCap, setCustomSizeCap] = useState<string>('5000');
  const [querySource, setQuerySource] = useState<BenchmarkQuerySource>('auto');
  const [queryLimit, setQueryLimit] = useState<number>(250);
  const [maxEditDistance, setMaxEditDistance] = useState<number>(2);
  const [metric, setMetric] = useState<EditDistanceMetric>('levenshtein');
  const [topK, setTopK] = useState<number>(5);
  const [symspellPrefixLength, setSymspellPrefixLength] = useState<number>(7);
  const [measuredTrials, setMeasuredTrials] = useState<number>(5);
  const [warmupRuns, setWarmupRuns] = useState<number>(2);
  const [randomSeed, setRandomSeed] = useState<number>(42);
  const [optimizationProfile, setOptimizationProfile] = useState<'O2' | 'O3'>(
    'O2',
  );
  const [runDamerauAblation, setRunDamerauAblation] = useState<boolean>(false);
  const [normalization, setNormalization] =
    useState<ArabicNormalizationProfile>({
      unicode_normalization: 'NFC',
      normalize_alif: true,
      normalize_alif_maqsura: true,
      normalize_ta_marbuta: false,
      strip_diacritics: true,
      strip_tatweel: true,
      normalize_whitespace: true,
    });

  const [validationError, setValidationError] = useState<string | null>(null);
  const [runState, setRunState] = useState<
    'idle' | 'running' | 'completed' | 'error'
  >('idle');
  const [progressPercent, setProgressPercent] = useState<number>(0);
  const [lastResult, setLastResult] = useState<BenchmarkSummary | null>(null);
  const [logs, setLogs] = useState<LogEntry[]>([
    {
      timestamp: new Date().toLocaleTimeString(),
      level: 'INFO',
      message:
        'Benchmark Center ready. Select a verified dataset and run reproducible C++17 trials.',
    },
  ]);

  const appendLog = (level: LogEntry['level'], message: string) => {
    setLogs((prev) => [
      ...prev,
      {
        timestamp: new Date().toLocaleTimeString(),
        level,
        message,
      },
    ]);
  };

  useEffect(() => {
    const controller = new AbortController();
    setDatasetsLoading(true);
    listDatasets(controller.signal)
      .then((res) => {
        setDatasets(res.datasets);
        if (res.datasets.length > 0 && !datasetSelection) {
          setDatasetSelection(res.datasets[0].dataset_id);
        }
      })
      .catch(() => {
        // Backend offline handled cleanly via health status
      })
      .finally(() => {
        setDatasetsLoading(false);
      });
    return () => controller.abort();
  }, []);

  const selectedDataset = useMemo(
    () => datasets.find((d) => d.dataset_id === datasetSelection) ?? null,
    [datasets, datasetSelection],
  );

  const hasFairnessConflict =
    metric === 'damerau_levenshtein' &&
    (selectedAlgorithms.includes('symspell') ||
      selectedAlgorithms.includes('trie_levenshtein') ||
      selectedAlgorithms.length > 1);

  const benchmarkPayload = useMemo<BenchmarkRunRequest>(
    () => ({
      experiment_id: experimentId.trim() || 'exp_unnamed',
      title: title.trim() || 'ArabicSpellBench Controlled Benchmark',
      dataset_id: datasetSelection,
      algorithms: selectedAlgorithms,
      distance_metric: metric,
      max_edit_distance: maxEditDistance,
      top_k: topK,
      symspell_prefix_length: symspellPrefixLength,
      warmup_runs: warmupRuns,
      measured_trials: measuredTrials,
      size_preset: sizePreset,
      dictionary_size_cap:
        sizePreset === 'custom' ? Number(customSizeCap) || null : null,
      query_source: querySource,
      query_limit: queryLimit,
      random_seed: randomSeed,
      normalize_query: true,
      normalization_profile: normalization,
      run_bk_tree_damerau_ablation:
        metric === 'levenshtein' ? runDamerauAblation : false,
    }),
    [
      experimentId,
      title,
      datasetSelection,
      selectedAlgorithms,
      metric,
      maxEditDistance,
      topK,
      symspellPrefixLength,
      warmupRuns,
      measuredTrials,
      sizePreset,
      customSizeCap,
      querySource,
      queryLimit,
      randomSeed,
      normalization,
      runDamerauAblation,
    ],
  );

  const toggleAlgorithm = (id: AlgorithmId) => {
    setSelectedAlgorithms((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
    setValidationError(null);
  };

  const validateConfiguration = (): string | null => {
    if (!/^[a-zA-Z0-9][a-zA-Z0-9_-]{2,63}$/.test(experimentId.trim())) {
      return 'Experiment ID must be 3–64 characters starting with alphanumeric (letters, digits, _, -).';
    }
    if (!datasetSelection) {
      return 'Select a verified Arabic dataset first (upload one in Dataset Management if empty).';
    }
    if (selectedAlgorithms.length === 0) {
      return 'Select at least one algorithm (BK-Tree, SymSpell, or Trie + Automaton).';
    }
    if (hasFairnessConflict) {
      return 'Fairness rule: Damerau-Levenshtein cannot be compared against Levenshtein-only engines (SymSpell / Trie + Automaton). Use Levenshtein for primary comparison and optionally enable the isolated BK-Tree Damerau ablation.';
    }
    if (sizePreset === 'custom') {
      const cap = Number(customSizeCap);
      if (!Number.isFinite(cap) || cap < 1) {
        return 'Custom vocabulary size cap must be a positive integer.';
      }
    }
    if (measuredTrials < 1 || measuredTrials > 100) {
      return 'Measured repetitions must be between 1 and 100.';
    }
    if (warmupRuns < 0 || warmupRuns > 50) {
      return 'Warm-up runs must be between 0 and 50.';
    }
    return null;
  };

  const handleRunBenchmark = async () => {
    const err = validateConfiguration();
    if (err) {
      setValidationError(err);
      appendLog('ERROR', `Validation failed: ${err}`);
      return;
    }
    if (!health) {
      const msg =
        'Cannot connect to the backend. Start the local Python service.';
      setValidationError(msg);
      appendLog('ERROR', msg);
      return;
    }
    if (!health.cpp_engine_binary_present) {
      const msg = 'The C++ engine has not been built yet.';
      setValidationError(msg);
      appendLog('ERROR', msg);
      return;
    }

    setValidationError(null);
    setRunState('running');
    setProgressPercent(25);
    appendLog(
      'INFO',
      `Executing C++17 benchmark '${benchmarkPayload.experiment_id}' on dataset '${benchmarkPayload.dataset_id}' (${benchmarkPayload.algorithms.join(', ')}, metric=${benchmarkPayload.distance_metric}, k=${benchmarkPayload.max_edit_distance}, trials=${benchmarkPayload.measured_trials}).`,
    );

    try {
      setProgressPercent(60);
      const summary = await runBenchmark(benchmarkPayload);
      setProgressPercent(100);
      setRunState('completed');
      setLastResult(summary);
      appendLog(
        'INFO',
        `Completed '${summary.experiment_id}': ${summary.selected_dictionary_count} dictionary entries, ${summary.query_count} queries (${summary.query_data_category}). Artifacts saved to results/raw/${summary.experiment_id}.json.`,
      );
      if (summary.cross_algorithm_parity) {
        appendLog(
          summary.cross_algorithm_parity.parity_verified ? 'INFO' : 'WARN',
          `Cross-algorithm Levenshtein parity: ${summary.cross_algorithm_parity.exact_candidate_set_parity_count}/${summary.cross_algorithm_parity.queries_checked} exact candidate set matches.`,
        );
      }
      pushNotification({
        title: 'Benchmark Experiment Completed',
        message: `${summary.experiment_id} finished across ${summary.algorithm_results.length} algorithm(s).`,
        tone: 'success',
      });
      await refreshDiagnostics();
    } catch (e) {
      const msg =
        e instanceof Error ? e.message : 'Benchmark execution failed.';
      setRunState('error');
      setProgressPercent(0);
      setValidationError(msg);
      appendLog('ERROR', msg);
      pushNotification({
        title: 'Benchmark Failed',
        message: msg,
        tone: 'warning',
      });
    }
  };

  const handleDownloadConfigJson = () => {
    const blob = new Blob([JSON.stringify(benchmarkPayload, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${benchmarkPayload.experiment_id}_config.json`;
    link.click();
    URL.revokeObjectURL(url);
    appendLog(
      'INFO',
      `Exported benchmark configuration (${benchmarkPayload.experiment_id}_config.json).`,
    );
  };

  const handleReset = () => {
    setExperimentId('exp_arabic_baseline_01');
    setTitle('Arabic Approximate Matching Controlled Benchmark');
    setSelectedAlgorithms(['bk_tree', 'symspell', 'trie_levenshtein']);
    setSizePreset('full');
    setQuerySource('auto');
    setQueryLimit(250);
    setMaxEditDistance(2);
    setMetric('levenshtein');
    setTopK(5);
    setSymspellPrefixLength(7);
    setMeasuredTrials(5);
    setWarmupRuns(2);
    setRandomSeed(42);
    setRunDamerauAblation(false);
    setValidationError(null);
    setRunState('idle');
    setProgressPercent(0);
    appendLog('INFO', 'Experiment parameters reset to baseline defaults.');
  };

  return (
    <div className="space-y-6">
      {embedded ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 dark:border-slate-800/90 dark:bg-[#101827]">
          <StatusIndicator
            tone={
              runState === 'running'
                ? 'pending'
                : runState === 'completed'
                  ? 'nominal'
                  : runState === 'error'
                    ? 'offline'
                    : !health
                      ? 'offline'
                      : health.cpp_engine_binary_present
                        ? 'nominal'
                        : 'warning'
            }
            label={
              runState === 'running'
                ? 'Running Trials'
                : runState === 'completed'
                  ? 'Run Completed'
                  : runState === 'error'
                    ? 'Execution Error'
                    : !health
                      ? 'Backend Unavailable'
                      : health.cpp_engine_binary_present
                        ? 'Engine Ready'
                        : 'Engine Not Built'
            }
          />
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" onClick={handleDownloadConfigJson}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Export Config JSON
            </Button>
            <Button
              variant="secondary"
              onClick={handleReset}
              disabled={runState === 'running'}
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Reset
            </Button>
            <Button
              variant="primary"
              onClick={() => void handleRunBenchmark()}
              disabled={runState === 'running'}
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              {runState === 'running' ? 'Running Trials...' : 'Run Benchmark'}
            </Button>
          </div>
        </div>
      ) : (
        <PageHeader
          title="Benchmark Center"
          description="Execute reproducible C++17 experiments across BK-Tree, SymSpell, and Trie with Levenshtein Automaton under controlled fairness conditions."
          status={
            <StatusIndicator
              tone={
                runState === 'running'
                  ? 'pending'
                  : runState === 'completed'
                    ? 'nominal'
                    : runState === 'error'
                      ? 'offline'
                      : !health
                        ? 'offline'
                        : health.cpp_engine_binary_present
                          ? 'nominal'
                          : 'warning'
              }
              label={
                runState === 'running'
                  ? 'Running Trials'
                  : runState === 'completed'
                    ? 'Run Completed'
                    : runState === 'error'
                      ? 'Execution Error'
                      : !health
                        ? 'Backend Unavailable'
                        : health.cpp_engine_binary_present
                          ? 'Engine Ready'
                          : 'Engine Not Built'
              }
            />
          }
          actions={
            <>
              <Button variant="secondary" onClick={handleDownloadConfigJson}>
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                Export Config JSON
              </Button>
              <Button
                variant="secondary"
                onClick={handleReset}
                disabled={runState === 'running'}
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Reset
              </Button>
              <Button
                variant="primary"
                onClick={() => void handleRunBenchmark()}
                disabled={runState === 'running'}
              >
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                {runState === 'running' ? 'Running Trials...' : 'Run Benchmark'}
              </Button>
            </>
          }
        />
      )}

      {validationError && (
        <div
          role="alert"
          className="flex items-center gap-2.5 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-200"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{validationError}</span>
        </div>
      )}

      {hasFairnessConflict && (
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">Scientific Fairness Guard Active</p>
            <p className="mt-0.5">
              SymSpell and Trie + Levenshtein Automaton support Levenshtein only.
              Use Levenshtein as the primary metric across all three algorithms,
              or select BK-Tree alone for an isolated Damerau-Levenshtein
              experiment.
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="space-y-6 xl:col-span-7">
          <Panel
            title="Experiment Specification"
            subtitle="Bound to FastAPI BenchmarkRunRequest & C++17 --benchmark"
          >
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="exp-id"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Experiment Identifier
                </label>
                <input
                  id="exp-id"
                  type="text"
                  value={experimentId}
                  onChange={(e) => setExperimentId(e.target.value)}
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>

              <div>
                <label
                  htmlFor="exp-dataset"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Registered Dataset
                </label>
                <select
                  id="exp-dataset"
                  value={datasetSelection}
                  onChange={(e) => setDatasetSelection(e.target.value)}
                  disabled={datasetsLoading}
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                >
                  {datasets.length === 0 ? (
                    <option value="">
                      {datasetsLoading
                        ? 'Loading datasets...'
                        : 'No datasets registered (upload in Dataset Management)'}
                    </option>
                  ) : (
                    datasets.map((ds) => (
                      <option key={ds.dataset_id} value={ds.dataset_id}>
                        {ds.dataset_name} ({ds.unique_words} unique words)
                      </option>
                    ))
                  )}
                </select>
              </div>

              <div className="sm:col-span-2">
                <label
                  htmlFor="exp-title"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Experiment Title
                </label>
                <input
                  id="exp-title"
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>

              <div className="sm:col-span-2">
                <p className="mb-2 text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Algorithms Included
                </p>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  {ALGORITHM_EXPLORER_DETAILS.map((alg) => {
                    const checked = selectedAlgorithms.includes(alg.id);
                    return (
                      <label
                        key={alg.id}
                        className={`flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2.5 text-xs transition-colors ${
                          checked
                            ? 'border-blue-500 bg-blue-50 text-blue-800 dark:border-cyan-400/50 dark:bg-blue-500/15 dark:text-cyan-200'
                            : 'border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-300'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleAlgorithm(alg.id)}
                          className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-cyan-500"
                        />
                        <span className="font-medium">{alg.shortName}</span>
                      </label>
                    );
                  })}
                </div>
              </div>
            </div>
          </Panel>

          <Panel
            title="Protocol & Reproducibility Parameters"
            subtitle="Dataset subsetting, query provenance, timing repetitions, and normalization"
          >
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="size-preset"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Dictionary Size Preset
                </label>
                <select
                  id="size-preset"
                  value={sizePreset}
                  onChange={(e) =>
                    setSizePreset(e.target.value as BenchmarkSizePreset)
                  }
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                >
                  {(
                    Object.entries(SIZE_PRESET_LABELS) as [
                      BenchmarkSizePreset,
                      string,
                    ][]
                  ).map(([val, label]) => (
                    <option key={val} value={val}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>

              {sizePreset === 'custom' ? (
                <div>
                  <label
                    htmlFor="dataset-size"
                    className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                  >
                    Custom Size Cap
                  </label>
                  <input
                    id="dataset-size"
                    type="number"
                    min={1}
                    value={customSizeCap}
                    onChange={(e) => setCustomSizeCap(e.target.value)}
                    className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                  />
                </div>
              ) : (
                <div>
                  <label
                    htmlFor="query-source"
                    className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                  >
                    Query Set Source
                  </label>
                  <select
                    id="query-source"
                    value={querySource}
                    onChange={(e) =>
                      setQuerySource(e.target.value as BenchmarkQuerySource)
                    }
                    className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                  >
                    <option value="auto">
                      Auto ({selectedDataset?.synthetic_errors_summary ? 'Synthetic Errors' : 'Corpus Sample'})
                    </option>
                    <option value="synthetic_errors">Synthetic Errors</option>
                    <option value="test_split">Held-out Test Split</option>
                    <option value="corpus_sample">Corpus Sample</option>
                  </select>
                </div>
              )}

              <div>
                <label
                  htmlFor="query-limit"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Query Batch Limit
                </label>
                <input
                  id="query-limit"
                  type="number"
                  min={1}
                  max={50000}
                  value={queryLimit}
                  onChange={(e) => setQueryLimit(Number(e.target.value))}
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>

              <div>
                <label
                  htmlFor="measured-trials"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Measured Trials
                </label>
                <input
                  id="measured-trials"
                  type="number"
                  min={1}
                  max={100}
                  value={measuredTrials}
                  onChange={(e) => setMeasuredTrials(Number(e.target.value))}
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>

              <div>
                <label
                  htmlFor="warmup-runs"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Warm-up Passes
                </label>
                <input
                  id="warmup-runs"
                  type="number"
                  min={0}
                  max={50}
                  value={warmupRuns}
                  onChange={(e) => setWarmupRuns(Number(e.target.value))}
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>

              <div>
                <label
                  htmlFor="max-distance"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Max Edit Distance (k)
                </label>
                <select
                  id="max-distance"
                  value={maxEditDistance}
                  onChange={(e) => setMaxEditDistance(Number(e.target.value))}
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                >
                  {[1, 2, 3, 4].map((val) => (
                    <option key={val} value={val}>
                      k = {val}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="distance-metric"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Distance Metric
                </label>
                <select
                  id="distance-metric"
                  value={metric}
                  onChange={(e) =>
                    setMetric(e.target.value as EditDistanceMetric)
                  }
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                >
                  <option value="levenshtein">Levenshtein (Fair Primary)</option>
                  <option value="damerau_levenshtein">
                    Damerau-Levenshtein (BK-Tree Only)
                  </option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="top-k"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Top-K Candidates
                </label>
                <input
                  id="top-k"
                  type="number"
                  min={1}
                  max={50}
                  value={topK}
                  onChange={(e) => setTopK(Number(e.target.value))}
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>

              <div>
                <label
                  htmlFor="random-seed"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Random Seed
                </label>
                <input
                  id="random-seed"
                  type="number"
                  value={randomSeed}
                  onChange={(e) => setRandomSeed(Number(e.target.value))}
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>
            </div>

            {selectedAlgorithms.includes('symspell') && (
              <div className="mt-4 grid grid-cols-1 gap-4 border-t border-slate-200 pt-4 sm:grid-cols-2 dark:border-slate-800">
                <div>
                  <label
                    htmlFor="prefix-length"
                    className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                  >
                    SymSpell Prefix Length (recorded in metadata)
                  </label>
                  <input
                    id="prefix-length"
                    type="number"
                    min={1}
                    max={64}
                    value={symspellPrefixLength}
                    onChange={(e) =>
                      setSymspellPrefixLength(Number(e.target.value))
                    }
                    className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                  />
                </div>
                {metric === 'levenshtein' && (
                  <label className="flex cursor-pointer items-center gap-2.5 self-end rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs dark:border-slate-800 dark:bg-[#0B1120]">
                    <input
                      type="checkbox"
                      checked={runDamerauAblation}
                      onChange={(e) => setRunDamerauAblation(e.target.checked)}
                      className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-cyan-500"
                    />
                    <span className="text-slate-700 dark:text-slate-300">
                      Run isolated BK-Tree Damerau-Levenshtein ablation
                    </span>
                  </label>
                )}
              </div>
            )}

            <div className="mt-4 space-y-2.5 border-t border-slate-200 pt-4 text-xs dark:border-slate-800">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-slate-700 dark:text-slate-300">
                  C++ Engine Optimization Target (-O2 / -O3)
                </span>
                <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-800 dark:bg-[#0B1120]">
                  {(['O2', 'O3'] as const).map((opt) => (
                    <button
                      key={opt}
                      type="button"
                      onClick={() => setOptimizationProfile(opt)}
                      className={`rounded-md px-2.5 py-1 font-mono text-[11px] font-medium transition-colors ${
                        optimizationProfile === opt
                          ? 'bg-white text-blue-700 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                          : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                      }`}
                    >
                      -{opt}
                    </button>
                  ))}
                </div>
              </div>
              <p className="text-slate-500 dark:text-slate-400">
                Compile-time flag recorded automatically in experiment metadata to prevent mixing -O2 and -O3 scaling cohorts. Build locally with{' '}
                <code className="font-mono text-slate-800 dark:text-cyan-300">
                  bash scripts/build_cpp_engine.sh {optimizationProfile}
                </code>
                {lastResult?.metadata?.cpp_engine
                  ? ` · Last run recorded: ${String(
                      (lastResult.metadata.cpp_engine as Record<string, unknown>)
                        .optimization_flags ?? 'unknown',
                    )}`
                  : ''}
              </p>
            </div>
          </Panel>
        </div>

        <div className="space-y-6 xl:col-span-5">
          <Panel
            title="Execution Progress & Status"
            subtitle="Native C++17 steady-clock pipeline"
          >
            <div className="space-y-3">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-slate-700 dark:text-slate-300">
                  {runState === 'running'
                    ? 'Running compiled C++17 engine trials...'
                    : runState === 'completed'
                      ? 'Benchmark completed & artifacts saved'
                      : runState === 'error'
                        ? 'Benchmark terminated with validation/execution error'
                        : 'Ready — Awaiting Run Trigger'}
                </span>
                <span className="font-mono tabular-nums text-slate-600 dark:text-slate-400">
                  {progressPercent}%
                </span>
              </div>
              <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                <div
                  className="h-full bg-blue-600 transition-all duration-200 dark:bg-cyan-400"
                  style={{ width: `${progressPercent}%` }}
                />
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Arabic normalization flags:{' '}
                {Object.entries(normalization)
                  .filter(([, v]) => v === true)
                  .map(([k]) => k)
                  .join(', ') || 'none'}
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                {(
                  [
                    ['normalize_alif', 'Alif'],
                    ['normalize_alif_maqsura', 'Ya/Maqsura'],
                    ['normalize_ta_marbuta', 'Ta Marbuta'],
                    ['strip_diacritics', 'Tashkeel'],
                    ['strip_tatweel', 'Tatweel'],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() =>
                      setNormalization((prev) => ({
                        ...prev,
                        [key]: !prev[key],
                      }))
                    }
                    className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                      normalization[key]
                        ? 'border-blue-500/40 bg-blue-50 text-blue-700 dark:border-cyan-400/40 dark:bg-cyan-500/10 dark:text-cyan-300'
                        : 'border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          </Panel>

          <Panel
            title="Execution Logs"
            subtitle="Authentic orchestration & C++17 trial diagnostics"
            action={
              <Terminal className="h-4 w-4 text-slate-400" aria-hidden="true" />
            }
          >
            <div className="max-h-72 space-y-2 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] dark:border-slate-800 dark:bg-[#070B14]">
              {logs.map((entry, idx) => (
                <div key={`${entry.timestamp}-${idx}`} className="leading-relaxed">
                  <span className="text-slate-400 tabular-nums">
                    [{entry.timestamp}]
                  </span>{' '}
                  <span
                    className={
                      entry.level === 'ERROR'
                        ? 'text-rose-600 dark:text-rose-400'
                        : entry.level === 'WARN'
                          ? 'text-amber-600 dark:text-amber-400'
                          : 'text-cyan-700 dark:text-cyan-400'
                    }
                  >
                    {entry.level}
                  </span>{' '}
                  <span className="text-slate-700 dark:text-slate-300">
                    {entry.message}
                  </span>
                </div>
              ))}
            </div>
          </Panel>
        </div>
      </div>

      {lastResult && (
        <Panel
          title={`Latest Run Summary: ${lastResult.experiment_id}`}
          subtitle={`${lastResult.selected_dictionary_count} dictionary entries · ${lastResult.query_count} queries (${lastResult.query_data_category})`}
          action={
            <div className="flex flex-wrap items-center gap-2">
              {lastResult.cross_algorithm_parity && (
                <span
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium ${
                    lastResult.cross_algorithm_parity.parity_verified
                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                      : 'border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300'
                  }`}
                >
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Parity:{' '}
                  {lastResult.cross_algorithm_parity.exact_candidate_set_parity_count}
                  /{lastResult.cross_algorithm_parity.queries_checked}
                </span>
              )}
              <a
                href={getBenchmarkDownloadUrl(lastResult.experiment_id, 'csv')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-[#0B1120] dark:text-slate-200"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                CSV
              </a>
              <Button
                variant="secondary"
                onClick={() =>
                  navigateTo('benchmark', { benchmarkTab: 'comparison' })
                }
              >
                Open Charts
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            </div>
          }
          noPadding
        >
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                  <th className="px-4 py-3 font-semibold">Algorithm</th>
                  <th className="px-4 py-3 font-semibold">Build (ms)</th>
                  <th className="px-4 py-3 font-semibold">Mean (ms)</th>
                  <th className="px-4 py-3 font-semibold">Median (ms)</th>
                  <th className="px-4 py-3 font-semibold">P95 (ms)</th>
                  <th className="px-4 py-3 font-semibold">QPS</th>
                  <th className="px-4 py-3 font-semibold">Index Heap (MB)</th>
                  <th className="px-4 py-3 font-semibold">Top-1</th>
                  <th className="px-4 py-3 font-semibold">MRR</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 font-mono tabular-nums dark:divide-slate-800">
                {lastResult.algorithm_results.map((row) => (
                  <tr key={row.algorithm}>
                    <td className="px-4 py-3 font-sans font-semibold text-slate-900 dark:text-slate-100">
                      {row.algorithm}
                      {row.prefix_length !== null && (
                        <span className="ml-1.5 font-mono text-[10px] font-normal text-slate-500">
                          (P={row.prefix_length})
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {row.latency_ms.index_build_ms.toFixed(3)}
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {row.latency_ms.mean_query_ms.toFixed(4)}
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {row.latency_ms.median_query_ms.toFixed(4)}
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {row.latency_ms.p95_query_ms.toFixed(4)}
                    </td>
                    <td className="px-4 py-3 text-cyan-700 dark:text-cyan-300">
                      {row.latency_ms.throughput_qps.toFixed(1)}
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {row.memory.index_heap_mb.toFixed(3)}
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {row.accuracy.top_1_accuracy !== null
                        ? `${(row.accuracy.top_1_accuracy * 100).toFixed(1)}%`
                        : '—'}
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {row.accuracy.mrr !== null
                        ? row.accuracy.mrr.toFixed(3)
                        : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
}
