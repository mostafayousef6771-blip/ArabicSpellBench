import { Cpu, SpellCheck } from 'lucide-react';

import { getFriendlySystemStatus } from '../config/platform';
import { useApp } from '../context/AppContext';
import { PageHeader } from '../components/ui/PageHeader';
import { StatusIndicator } from '../components/ui/StatusIndicator';
import { AlgorithmsPage } from './AlgorithmsPage';
import { SpellCheckerPage } from './SpellCheckerPage';

export function AlgorithmsHubPage() {
  const {
    algorithmsTab,
    setAlgorithmsTab,
    spellCheckerAlgorithm,
    setSpellCheckerAlgorithm,
    health,
    isLoadingDiagnostics,
  } = useApp();

  const friendlyStatus = getFriendlySystemStatus({
    isLoading: isLoadingDiagnostics,
    backendReachable: Boolean(health),
    engineBuilt: Boolean(health?.cpp_engine_binary_present),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Algorithms"
        description="Explore BK-Tree, SymSpell, and Trie + Levenshtein Automaton specifications, complexity bounds, and test live Arabic spelling correction."
        status={
          <StatusIndicator
            tone={friendlyStatus.tone}
            label={friendlyStatus.message}
          />
        }
        actions={
          <div
            role="tablist"
            aria-label="Algorithms views"
            className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]"
          >
            <button
              type="button"
              role="tab"
              aria-selected={algorithmsTab === 'explorer'}
              onClick={() => setAlgorithmsTab('explorer')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                algorithmsTab === 'explorer'
                  ? 'bg-white text-blue-700 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <Cpu className="h-3.5 w-3.5" aria-hidden="true" />
              Algorithms Explorer
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={algorithmsTab === 'spell-checker'}
              onClick={() => setAlgorithmsTab('spell-checker')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                algorithmsTab === 'spell-checker'
                  ? 'bg-white text-blue-700 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <SpellCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Interactive Spell Checker
            </button>
          </div>
        }
      />

      {algorithmsTab === 'explorer' ? (
        <AlgorithmsPage
          embedded
          onTestAlgorithm={(algId) => {
            setSpellCheckerAlgorithm(algId);
            setAlgorithmsTab('spell-checker');
          }}
        />
      ) : (
        <SpellCheckerPage
          embedded
          initialAlgorithm={spellCheckerAlgorithm}
        />
      )}
    </div>
  );
}
