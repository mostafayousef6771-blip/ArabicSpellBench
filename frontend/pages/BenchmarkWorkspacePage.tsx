import { Activity, GitCompare, History } from 'lucide-react';

import { getFriendlySystemStatus } from '../config/platform';
import { useApp } from '../context/AppContext';
import { PageHeader } from '../components/ui/PageHeader';
import { StatusIndicator } from '../components/ui/StatusIndicator';
import { BenchmarksPage } from './BenchmarksPage';
import { ComparisonPage } from './ComparisonPage';
import { HistoryPage } from './HistoryPage';

export function BenchmarkWorkspacePage() {
  const { benchmarkTab, setBenchmarkTab, health, isLoadingDiagnostics } =
    useApp();

  const friendlyStatus = getFriendlySystemStatus({
    isLoading: isLoadingDiagnostics,
    backendReachable: Boolean(health),
    engineBuilt: Boolean(health?.cpp_engine_binary_present),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Benchmark & Comparison"
        description="Configure and run reproducible experiments, compare algorithm performance metrics, and inspect experiment history."
        status={
          <StatusIndicator
            tone={friendlyStatus.tone}
            label={friendlyStatus.shortLabel}
          />
        }
        actions={
          <div
            role="tablist"
            aria-label="Benchmark and comparison views"
            className="inline-flex flex-wrap rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]"
          >
            <button
              type="button"
              role="tab"
              aria-selected={benchmarkTab === 'configure'}
              onClick={() => setBenchmarkTab('configure')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                benchmarkTab === 'configure'
                  ? 'bg-white text-blue-700 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <Activity className="h-3.5 w-3.5" aria-hidden="true" />
              Configure & Run
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={benchmarkTab === 'comparison'}
              onClick={() => setBenchmarkTab('comparison')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                benchmarkTab === 'comparison'
                  ? 'bg-white text-blue-700 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <GitCompare className="h-3.5 w-3.5" aria-hidden="true" />
              Performance Comparison
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={benchmarkTab === 'history'}
              onClick={() => setBenchmarkTab('history')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                benchmarkTab === 'history'
                  ? 'bg-white text-blue-700 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <History className="h-3.5 w-3.5" aria-hidden="true" />
              Experiment History
            </button>
          </div>
        }
      />

      {benchmarkTab === 'configure' && <BenchmarksPage embedded />}
      {benchmarkTab === 'comparison' && <ComparisonPage embedded />}
      {benchmarkTab === 'history' && <HistoryPage embedded />}
    </div>
  );
}
