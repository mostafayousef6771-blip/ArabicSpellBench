import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  ArrowRight,
  BarChart2,
  ChevronDown,
  ChevronUp,
  Cpu,
  Database,
  History,
  Home,
  RefreshCw,
  Terminal,
} from 'lucide-react';

import {
  ALGORITHM_CONTRACTS,
  ALGORITHM_EXPLORER_DETAILS,
  formatAlgorithmName,
  getFriendlySystemStatus,
} from '../config/platform';
import { useApp } from '../context/AppContext';
import { listBenchmarks } from '../services/apiClient';
import type { BenchmarkSummary } from '../types/api';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { MetricReadout } from '../components/ui/MetricReadout';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';
import { StatusIndicator } from '../components/ui/StatusIndicator';

function formatExperimentDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

function formatExperimentDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function OverviewPage() {
  const {
    health,
    readiness,
    architecture,
    availability,
    backendError,
    isLoadingDiagnostics,
    lastCheckedAt,
    refreshDiagnostics,
    navigateTo,
    preferences,
  } = useApp();

  const [experiments, setExperiments] = useState<BenchmarkSummary[]>([]);
  const [isLoadingExperiments, setIsLoadingExperiments] = useState<boolean>(true);
  const [experimentsError, setExperimentsError] = useState<string | null>(null);
  const [showDeveloperDiagnostics, setShowDeveloperDiagnostics] =
    useState<boolean>(false);

  const loadExperiments = useCallback(async (signal?: AbortSignal) => {
    setIsLoadingExperiments(true);
    setExperimentsError(null);
    try {
      const res = await listBenchmarks(signal);
      setExperiments(res.experiments);
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        return;
      }
      setExperiments([]);
      setExperimentsError(
        err instanceof Error
          ? err.message
          : 'Cannot connect to the backend. Start the local Python service.',
      );
    } finally {
      setIsLoadingExperiments(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadExperiments(controller.signal);
    return () => controller.abort();
  }, [loadExperiments, architecture?.results_files_count]);

  const handleRefresh = async () => {
    await Promise.all([refreshDiagnostics(), loadExperiments()]);
  };

  const friendlyStatus = getFriendlySystemStatus({
    isLoading: isLoadingDiagnostics,
    backendReachable: Boolean(health),
    engineBuilt: Boolean(health?.cpp_engine_binary_present),
  });

  const algorithms = architecture?.algorithms ?? ALGORITHM_CONTRACTS;
  const datasetCount = architecture?.dataset_manifests_count ?? 0;

  const completedExperiments = experiments.filter(
    (exp) => exp.status === 'completed',
  );
  const completedCount =
    experiments.length > 0
      ? completedExperiments.length
      : (architecture?.results_files_count ?? 0);

  const latestExperiment = experiments[0] ?? null;
  const latestExperimentValue = latestExperiment
    ? formatExperimentDate(latestExperiment.created_at_utc)
    : 'No experiments yet';

  const recentExperiments = experiments.slice(0, 5);
  const isBusy = isLoadingDiagnostics || isLoadingExperiments;

  return (
    <div className="space-y-6">
      <PageHeader
        title="ArabicSpellBench"
        description="Arabic Spelling Correction Research Platform"
        status={
          <StatusIndicator
            tone={friendlyStatus.tone}
            label={friendlyStatus.message}
          />
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              onClick={() => navigateTo('welcome')}
            >
              <Home className="h-3.5 w-3.5" aria-hidden="true" />
              Welcome
            </Button>
            <Button
              variant="secondary"
              onClick={() => void handleRefresh()}
              disabled={isBusy}
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${isBusy ? 'animate-spin' : ''}`}
                aria-hidden="true"
              />
              Refresh
            </Button>
          </div>
        }
      />

      <section aria-label="Workspace Summary" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricReadout
          label="Available Algorithms"
          value={3}
          caption="BK-Tree · SymSpell · Trie + Automaton"
        />
        <MetricReadout
          label="Registered Datasets"
          value={health ? datasetCount : '—'}
          caption={
            !health
              ? 'Backend connection required'
              : datasetCount === 0
                ? 'No datasets uploaded yet'
                : 'Ready for experiments'
          }
        />
        <MetricReadout
          label="Completed Experiments"
          value={health ? completedCount : '—'}
          caption={
            !health
              ? 'Backend connection required'
              : completedCount === 0
                ? 'No experiments recorded yet'
                : 'Recorded benchmark runs'
          }
        />
        <MetricReadout
          label="Latest Experiment"
          value={latestExperimentValue}
          caption={
            latestExperiment
              ? latestExperiment.title || latestExperiment.experiment_id
              : !health
                ? 'Connect backend to check history'
                : 'Run your first benchmark to record results'
          }
        />
      </section>

      <section aria-label="Main Research Actions" className="space-y-3">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          Research Workflows
        </h2>
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
          {[
            {
              title: 'Dataset Management',
              description:
                'Upload, validate, normalize, and split Arabic text datasets.',
              icon: Database,
              target: 'datasets' as const,
            },
            {
              title: 'Algorithms',
              description:
                'Explore all three algorithms and test live Arabic spelling correction.',
              icon: Cpu,
              target: 'algorithms' as const,
            },
            {
              title: 'Benchmark & Comparison',
              description:
                'Run performance experiments, compare results, and browse history.',
              icon: Activity,
              target: 'benchmark' as const,
            },
            {
              title: 'Results & Analysis',
              description:
                'Analyze actual experimental results and generate research charts.',
              icon: BarChart2,
              target: 'results' as const,
            },
          ].map((action) => {
            const Icon = action.icon;
            return (
              <button
                key={action.target}
                type="button"
                onClick={() => navigateTo(action.target)}
                className="group flex flex-col justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 text-left transition-colors duration-150 hover:border-blue-500/40 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:border-slate-800/90 dark:bg-[#101827] dark:hover:border-cyan-400/40 dark:hover:bg-[#141F33]"
              >
                <div className="flex items-start gap-3.5">
                  <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-blue-600 dark:border-slate-700/80 dark:bg-[#0B1120] dark:text-cyan-400">
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold text-slate-900 group-hover:text-blue-600 dark:text-slate-100 dark:group-hover:text-cyan-300">
                      {action.title}
                    </p>
                    <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                      {action.description}
                    </p>
                  </div>
                </div>
                <div className="flex items-center justify-end text-xs font-medium text-blue-600 dark:text-cyan-400">
                  <span>Open</span>
                  <ArrowRight
                    className="ml-1 h-3.5 w-3.5 transition-transform duration-150 group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </div>
              </button>
            );
          })}
        </div>
      </section>

      <section aria-label="Algorithm Overview" className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Algorithms
          </h2>
          <button
            type="button"
            onClick={() => navigateTo('algorithms')}
            className="text-xs font-medium text-blue-600 hover:underline dark:text-cyan-400"
          >
            Explore in Algorithms Explorer
          </button>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {ALGORITHM_EXPLORER_DETAILS.map((alg) => {
            const spec = algorithms.find((item) => item.id === alg.id);
            const hasExecutable = Boolean(health?.cpp_engine_binary_present);
            const hasImplementation =
              availability?.algorithms?.[alg.id] !== undefined
                ? Boolean(availability.algorithms[alg.id])
                : spec?.status === 'ready';

            let statusTone: 'nominal' | 'warning' | 'offline' | 'pending' =
              'pending';
            let statusLabel = 'Checking';

            if (isLoadingDiagnostics) {
              statusTone = 'pending';
              statusLabel = 'Checking';
            } else if (!health) {
              statusTone = 'offline';
              statusLabel = 'Backend Unavailable';
            } else if (!hasExecutable) {
              statusTone = 'warning';
              statusLabel = 'Engine Not Built';
            } else if (hasImplementation) {
              statusTone = 'nominal';
              statusLabel = 'Ready';
            } else {
              statusTone = 'pending';
              statusLabel = 'Not Available';
            }

            return (
              <Panel
                key={alg.id}
                compact={preferences.compactDensity}
                title={alg.shortName}
                action={
                  <StatusIndicator tone={statusTone} label={statusLabel} />
                }
              >
                <div className="flex h-full flex-col justify-between gap-4">
                  <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                    {alg.studentSummary}
                  </p>
                  <div className="border-t border-slate-200 pt-3 dark:border-slate-800/80">
                    <button
                      type="button"
                      onClick={() => navigateTo('algorithms')}
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:underline dark:text-cyan-400"
                    >
                      <span>View details in Algorithms Explorer</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </div>
              </Panel>
            );
          })}
        </div>
      </section>

      <Panel
        compact={preferences.compactDensity}
        title="Recent Experiments"
        subtitle="Latest benchmark runs recorded in this workspace"
        action={
          <button
            type="button"
            onClick={() =>
              navigateTo('benchmark', { benchmarkTab: 'history' })
            }
            className="text-xs font-medium text-blue-600 hover:underline dark:text-cyan-400"
          >
            View All Experiments
          </button>
        }
        noPadding={recentExperiments.length > 0}
      >
        {isLoadingExperiments ? (
          <div className="space-y-2.5 p-4">
            {[0, 1, 2].map((row) => (
              <div
                key={row}
                className="h-10 animate-pulse rounded-lg bg-slate-100 dark:bg-[#0B1120]"
              />
            ))}
          </div>
        ) : experimentsError && !health ? (
          <div className="p-4">
            <EmptyState
              icon={<History className="h-5 w-5" />}
              title="Cannot Load Recent Experiments"
              description="Cannot connect to the backend. Start the local Python service to view recorded experiment runs."
            />
          </div>
        ) : recentExperiments.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                  <th className="px-4 py-3 font-semibold">Experiment Name</th>
                  <th className="px-4 py-3 font-semibold">Algorithm</th>
                  <th className="px-4 py-3 font-semibold">Dataset</th>
                  <th className="px-4 py-3 font-semibold">Execution Date</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {recentExperiments.map((exp) => (
                  <tr
                    key={exp.experiment_id}
                    className="hover:bg-slate-50/80 dark:hover:bg-[#0B1120]/70"
                  >
                    <td className="px-4 py-3 font-medium text-slate-900 dark:text-slate-100">
                      <button
                        type="button"
                        onClick={() =>
                          navigateTo('benchmark', { benchmarkTab: 'history' })
                        }
                        className="text-left hover:text-blue-600 hover:underline dark:hover:text-cyan-300"
                      >
                        {exp.title || exp.experiment_id}
                      </button>
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {exp.algorithm_results.length > 0
                        ? exp.algorithm_results
                            .map((r) => formatAlgorithmName(r.algorithm))
                            .join(', ')
                        : '—'}
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {exp.dataset_name}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] tabular-nums text-slate-600 dark:text-slate-400">
                      {formatExperimentDateTime(exp.created_at_utc)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusIndicator
                        tone={
                          exp.status === 'completed' ? 'nominal' : 'pending'
                        }
                        label={
                          exp.status === 'completed' ? 'Completed' : exp.status
                        }
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="space-y-4">
            <EmptyState
              icon={<History className="h-5 w-5" />}
              title="No Recent Experiments"
              description="No experiments have been executed yet. Upload a dataset and run your first benchmark."
            />
            <div className="flex flex-wrap items-center justify-center gap-2.5">
              <Button
                variant="secondary"
                onClick={() => navigateTo('datasets')}
              >
                Upload Dataset
              </Button>
              <Button
                variant="primary"
                onClick={() =>
                  navigateTo('benchmark', { benchmarkTab: 'configure' })
                }
              >
                Open Benchmark Center
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            </div>
          </div>
        )}
      </Panel>

      <Panel
        compact={preferences.compactDensity}
        title="System Status"
        subtitle={
          lastCheckedAt
            ? `Last checked at ${lastCheckedAt}`
            : 'Backend and spelling engine availability'
        }
        action={
          <StatusIndicator
            tone={friendlyStatus.tone}
            label={friendlyStatus.shortLabel}
          />
        }
      >
        <div className="space-y-4">
          <div className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 sm:flex-row sm:items-center sm:justify-between dark:border-slate-800 dark:bg-[#0B1120]">
            <p className="text-xs font-medium text-slate-800 dark:text-slate-200">
              {friendlyStatus.message}
            </p>
            <button
              type="button"
              onClick={() => setShowDeveloperDiagnostics((prev) => !prev)}
              aria-expanded={showDeveloperDiagnostics}
              className="inline-flex items-center gap-1.5 self-start text-xs font-medium text-blue-600 hover:underline sm:self-auto dark:text-cyan-400"
            >
              <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                {showDeveloperDiagnostics
                  ? 'Hide Diagnostics'
                  : 'Diagnostics'}
              </span>
              {showDeveloperDiagnostics ? (
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          </div>

          {showDeveloperDiagnostics && (
            <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-[#0B1120]">
              <p className="font-semibold text-slate-900 dark:text-slate-100">
                Developer Diagnostics
              </p>

              {(backendError || experimentsError) && (
                <div className="rounded-md border border-rose-500/30 bg-rose-500/5 px-3 py-2 text-rose-700 dark:text-rose-300">
                  {backendError || experimentsError}
                </div>
              )}

              {health ? (
                <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <div className="flex items-center justify-between gap-2 rounded-md border border-slate-200 px-3 py-2 dark:border-slate-800">
                    <dt className="text-slate-500 dark:text-slate-400">
                      Service
                    </dt>
                    <dd className="font-mono text-[11px] text-slate-900 dark:text-slate-100">
                      {health.service} v{health.version} ({health.environment})
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2 rounded-md border border-slate-200 px-3 py-2 dark:border-slate-800">
                    <dt className="text-slate-500 dark:text-slate-400">
                      C++ Engine Binary
                    </dt>
                    <dd className="font-mono text-[11px] text-slate-900 dark:text-slate-100">
                      {health.cpp_engine_binary_present ? 'Built' : 'Missing'}
                    </dd>
                  </div>
                  <div className="sm:col-span-2 flex items-center justify-between gap-2 rounded-md border border-slate-200 px-3 py-2 dark:border-slate-800">
                    <dt className="text-slate-500 dark:text-slate-400">
                      Readiness Summary
                    </dt>
                    <dd className="text-right text-slate-800 dark:text-slate-200">
                      {readiness?.message ?? 'Workspace checks completed.'}
                    </dd>
                  </div>
                </dl>
              ) : (
                <div className="space-y-2">
                  <p className="text-slate-600 dark:text-slate-400">
                    Start the local Python backend service to connect live search
                    and benchmarking:
                  </p>
                  <pre className="overflow-x-auto rounded-md border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-[11px] text-slate-800 dark:border-slate-800 dark:bg-[#070B14] dark:text-cyan-300">
                    uvicorn backend.app.main:app --reload --port 8000
                  </pre>
                </div>
              )}

              {health && !health.cpp_engine_binary_present && (
                <div className="space-y-2">
                  <p className="text-slate-600 dark:text-slate-400">
                    Build the C++ engine executable using:
                  </p>
                  <pre className="overflow-x-auto rounded-md border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-[11px] text-slate-800 dark:border-slate-800 dark:bg-[#070B14] dark:text-cyan-300">
                    bash scripts/build_cpp_engine.sh O2
                  </pre>
                </div>
              )}
            </div>
          )}
        </div>
      </Panel>
    </div>
  );
}
