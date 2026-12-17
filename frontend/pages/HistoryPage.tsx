import { useEffect, useMemo, useState } from 'react';
import { Download, History, RefreshCw, Search } from 'lucide-react';

import { useApp } from '../context/AppContext';
import { getBenchmarkDownloadUrl, listBenchmarks } from '../services/apiClient';
import type { BenchmarkSummary } from '../types/api';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';
import { StatusIndicator } from '../components/ui/StatusIndicator';

export function HistoryPage({ embedded = false }: { embedded?: boolean }) {
  const { navigateTo } = useApp();
  const [experiments, setExperiments] = useState<BenchmarkSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState<
    'all' | 'completed' | 'running' | 'failed'
  >('all');

  const loadHistory = (signal?: AbortSignal) => {
    setLoading(true);
    listBenchmarks(signal)
      .then((res) => {
        setExperiments(res.experiments);
      })
      .catch(() => {
        // Offline handled via empty state
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    const controller = new AbortController();
    loadHistory(controller.signal);
    return () => controller.abort();
  }, []);

  const filtered = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return experiments.filter((item) => {
      if (statusFilter !== 'all' && item.status !== statusFilter) {
        return false;
      }
      if (!q) return true;
      return (
        item.experiment_id.toLowerCase().includes(q) ||
        item.dataset_id.toLowerCase().includes(q) ||
        item.title.toLowerCase().includes(q)
      );
    });
  }, [experiments, searchTerm, statusFilter]);

  return (
    <div className="space-y-6">
      {embedded ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 dark:border-slate-800/90 dark:bg-[#101827]">
          <StatusIndicator
            tone={experiments.length > 0 ? 'nominal' : 'pending'}
            label={`${experiments.length} Recorded Runs`}
          />
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              onClick={() => loadHistory()}
              disabled={loading}
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`}
                aria-hidden="true"
              />
              Refresh
            </Button>
            <Button
              variant="primary"
              onClick={() =>
                navigateTo('benchmark', { benchmarkTab: 'configure' })
              }
            >
              New Experiment
            </Button>
          </div>
        </div>
      ) : (
        <PageHeader
          title="Experiments History"
          description="Immutable audit log of executed benchmark configurations, timestamps, and downloadable raw JSON/CSV artifacts."
          status={
            <StatusIndicator
              tone={experiments.length > 0 ? 'nominal' : 'pending'}
              label={`${experiments.length} Recorded Runs`}
            />
          }
          actions={
            <>
              <Button
                variant="secondary"
                onClick={() => loadHistory()}
                disabled={loading}
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`}
                  aria-hidden="true"
                />
                Refresh
              </Button>
              <Button
                variant="primary"
                onClick={() =>
                  navigateTo('benchmark', { benchmarkTab: 'configure' })
                }
              >
                New Experiment
              </Button>
            </>
          }
        />
      )}

      <Panel compact>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 sm:max-w-xs">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Filter by experiment ID or dataset..."
              className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 pl-9 pr-3 text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
            />
          </div>

          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]">
            {(['all', 'completed', 'running', 'failed'] as const).map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium capitalize transition-colors ${
                  statusFilter === st
                    ? 'bg-white text-slate-900 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                }`}
              >
                {st}
              </button>
            ))}
          </div>
        </div>
      </Panel>

      <Panel
        title="Experiment Registry"
        subtitle="Chronological log of completed spelling benchmark runs"
        noPadding
      >
        {filtered.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                  <th className="px-4 py-3 font-semibold">Experiment ID</th>
                  <th className="px-4 py-3 font-semibold">Date & Time</th>
                  <th className="px-4 py-3 font-semibold">Algorithms</th>
                  <th className="px-4 py-3 font-semibold">Dataset</th>
                  <th className="px-4 py-3 font-semibold">Configuration</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 text-right font-semibold">
                    Result Artifacts
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {filtered.map((exp) => (
                  <tr
                    key={exp.experiment_id}
                    className="hover:bg-slate-50/70 dark:hover:bg-[#0B1120]/60"
                  >
                    <td className="px-4 py-3 font-mono font-semibold text-slate-900 dark:text-slate-100">
                      {exp.experiment_id}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] tabular-nums text-slate-500 dark:text-slate-400">
                      {new Date(exp.created_at_utc).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-700 dark:text-slate-300">
                      {exp.algorithm_results.map((r) => r.algorithm).join(', ')}
                      {exp.bk_tree_damerau_ablation && ' (+dl_ablation)'}
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      <div className="font-medium">{exp.dataset_name}</div>
                      <div className="font-mono text-[10px] text-slate-500">
                        {exp.selected_dictionary_count} entries · {exp.query_count} queries
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-600 dark:text-slate-400">
                      {exp.distance_metric} · k={exp.max_edit_distance} · trials={exp.measured_trials}
                    </td>
                    <td className="px-4 py-3">
                      <StatusIndicator
                        tone={exp.status === 'completed' ? 'nominal' : 'pending'}
                        label={exp.status}
                      />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <a
                          href={getBenchmarkDownloadUrl(exp.experiment_id, 'csv')}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                        >
                          <Download className="h-3 w-3" aria-hidden="true" />
                          CSV
                        </a>
                        <a
                          href={getBenchmarkDownloadUrl(exp.experiment_id, 'raw_json')}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                        >
                          <Download className="h-3 w-3" aria-hidden="true" />
                          JSON
                        </a>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-5">
            <EmptyState
              icon={<History className="h-5 w-5" />}
              title={
                searchTerm || statusFilter !== 'all'
                  ? 'No Matching Experiment Runs'
                  : 'No Experiments Executed Yet'
              }
              description="No experiments have been executed yet. Upload a dataset and run your first benchmark."
            />
          </div>
        )}
      </Panel>
    </div>
  );
}
