import { BarChart2, FileSpreadsheet } from 'lucide-react';

import { useApp } from '../context/AppContext';
import { PageHeader } from '../components/ui/PageHeader';
import { ResultsPage } from './ResultsPage';
import { StatisticsPage } from './StatisticsPage';

export function ResultsAnalysisPage() {
  const { resultsTab, setResultsTab } = useApp();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Results & Analysis"
        description="Analyze real benchmark experiments with statistical significance tests, confidence intervals, scaling curves, error breakdowns, and exportable research tables."
        actions={
          <div
            role="tablist"
            aria-label="Results and statistical analysis views"
            className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]"
          >
            <button
              type="button"
              role="tab"
              aria-selected={resultsTab === 'analysis'}
              onClick={() => setResultsTab('analysis')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                resultsTab === 'analysis'
                  ? 'bg-white text-blue-700 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <BarChart2 className="h-3.5 w-3.5" aria-hidden="true" />
              Statistical Analysis
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={resultsTab === 'outputs'}
              onClick={() => setResultsTab('outputs')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                resultsTab === 'outputs'
                  ? 'bg-white text-blue-700 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <FileSpreadsheet className="h-3.5 w-3.5" aria-hidden="true" />
              Research Tables & Exports
            </button>
          </div>
        }
      />

      {resultsTab === 'analysis' ? (
        <StatisticsPage embedded />
      ) : (
        <ResultsPage embedded />
      )}
    </div>
  );
}
