import { Moon, RefreshCw, RotateCcw, Sun } from 'lucide-react';

import { getFriendlySystemStatus } from '../config/platform';
import { useApp } from '../context/AppContext';
import { useTheme } from '../context/ThemeContext';
import { Button } from '../components/ui/Button';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';
import { StatusIndicator } from '../components/ui/StatusIndicator';

export function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const {
    preferences,
    updatePreference,
    resetPreferences,
    health,
    readiness,
    backendError,
    isLoadingDiagnostics,
    refreshDiagnostics,
  } = useApp();

  const friendlyStatus = getFriendlySystemStatus({
    isLoading: isLoadingDiagnostics,
    backendReachable: Boolean(health),
    engineBuilt: Boolean(health?.cpp_engine_binary_present),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings & Diagnostics"
        description="Configure persistent appearance and workspace preferences, and inspect live FastAPI & C++17 diagnostics."
        actions={
          <Button variant="secondary" onClick={resetPreferences}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Reset Preferences
          </Button>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel
          title="Theme Preferences"
          subtitle="Persisted automatically in browser localStorage"
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => setTheme('dark')}
              className={`flex items-center gap-3 rounded-xl border p-4 text-left transition-colors ${
                theme === 'dark'
                  ? 'border-cyan-400 bg-blue-500/10 text-slate-900 dark:text-cyan-200'
                  : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-300'
              }`}
            >
              <Moon className="h-5 w-5 shrink-0 text-cyan-500" aria-hidden="true" />
              <div>
                <p className="text-xs font-semibold">Deep Navy Dark</p>
                <p className="mt-0.5 font-mono text-[11px] opacity-75">
                  #070B14 · Default
                </p>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setTheme('light')}
              className={`flex items-center gap-3 rounded-xl border p-4 text-left transition-colors ${
                theme === 'light'
                  ? 'border-blue-600 bg-blue-50 text-blue-900'
                  : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-300'
              }`}
            >
              <Sun className="h-5 w-5 shrink-0 text-blue-600" aria-hidden="true" />
              <div>
                <p className="text-xs font-semibold">Clinical Light</p>
                <p className="mt-0.5 font-mono text-[11px] opacity-75">
                  #F8FAFC · High Contrast
                </p>
              </div>
            </button>
          </div>
        </Panel>

        <Panel
          title="Interface Preferences"
          subtitle="Applied across Spell Checker, Sidebar, and Data Panels"
        >
          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3.5 py-2.5 dark:border-slate-800">
              <div>
                <p className="font-semibold text-slate-900 dark:text-slate-100">
                  Default Arabic Text Direction
                </p>
                <p className="text-slate-500 dark:text-slate-400">
                  Initial direction for Spell Checker input
                </p>
              </div>
              <select
                value={preferences.defaultTextDirection}
                onChange={(e) =>
                  updatePreference(
                    'defaultTextDirection',
                    e.target.value as 'rtl' | 'ltr',
                  )
                }
                className="min-h-[36px] rounded-lg border border-slate-200 bg-slate-50 px-2.5 font-mono text-xs dark:border-slate-700 dark:bg-[#0B1120]"
              >
                <option value="rtl">RTL</option>
                <option value="ltr">LTR</option>
              </select>
            </div>

            <div className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3.5 py-2.5 dark:border-slate-800">
              <div>
                <p className="font-semibold text-slate-900 dark:text-slate-100">
                  Default Max Edit Distance
                </p>
                <p className="text-slate-500 dark:text-slate-400">
                  Preselected edit radius in Spell Checker
                </p>
              </div>
              <select
                value={preferences.defaultMaxEditDistance}
                onChange={(e) =>
                  updatePreference(
                    'defaultMaxEditDistance',
                    Number(e.target.value) as 1 | 2 | 3,
                  )
                }
                className="min-h-[36px] rounded-lg border border-slate-200 bg-slate-50 px-2.5 font-mono text-xs dark:border-slate-700 dark:bg-[#0B1120]"
              >
                <option value={1}>d ≤ 1</option>
                <option value={2}>d ≤ 2</option>
                <option value={3}>d ≤ 3</option>
              </select>
            </div>

            <label className="flex cursor-pointer items-center justify-between gap-3 rounded-lg border border-slate-200 px-3.5 py-2.5 dark:border-slate-800">
              <div>
                <p className="font-semibold text-slate-900 dark:text-slate-100">
                  Compact Panel Density
                </p>
                <p className="text-slate-500 dark:text-slate-400">
                  Tighter card headers and padding on Overview
                </p>
              </div>
              <input
                type="checkbox"
                checked={preferences.compactDensity}
                onChange={(e) =>
                  updatePreference('compactDensity', e.target.checked)
                }
                className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-cyan-500"
              />
            </label>
          </div>
        </Panel>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Panel
          title="Application Information"
          subtitle="Platform identity and configured technology stack"
          className="lg:col-span-5"
        >
          <dl className="space-y-2.5 text-xs">
            {[
              ['Application', 'ArabicSpellBench'],
              ['Frontend', 'React 19 · TypeScript · Vite · Tailwind CSS v4'],
              ['Charting', 'Recharts ResponsiveContainer'],
              ['Backend', 'Python 3.11+ · FastAPI · Pydantic v2'],
              ['Algorithm Engine', 'C++17 · CMake · GoogleTest'],
              ['Analysis Stack', 'Pandas · NumPy · SciPy · Matplotlib'],
            ].map(([label, val]) => (
              <div
                key={label}
                className="flex items-start justify-between gap-4 border-b border-slate-200 pb-2 last:border-b-0 last:pb-0 dark:border-slate-800"
              >
                <dt className="text-slate-500 dark:text-slate-400">{label}</dt>
                <dd className="text-right font-mono text-[11px] text-slate-800 dark:text-slate-200">
                  {val}
                </dd>
              </div>
            ))}
          </dl>
        </Panel>

        <Panel
          title="System Diagnostics"
          subtitle={friendlyStatus.message}
          action={
            <div className="flex items-center gap-2">
              <StatusIndicator
                tone={friendlyStatus.tone}
                label={friendlyStatus.shortLabel}
              />
              <Button
                variant="secondary"
                onClick={() => void refreshDiagnostics()}
                disabled={isLoadingDiagnostics}
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${isLoadingDiagnostics ? 'animate-spin' : ''}`}
                  aria-hidden="true"
                />
                Refresh
              </Button>
            </div>
          }
          className="lg:col-span-7"
        >
          <pre className="max-h-64 overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-3.5 font-mono text-[11px] leading-relaxed text-slate-800 dark:border-slate-800 dark:bg-[#070B14] dark:text-cyan-300">
            {health
              ? JSON.stringify({ health, readiness }, null, 2)
              : JSON.stringify(
                  {
                    status: 'backend_unreachable',
                    message: friendlyStatus.message,
                    detail: backendError,
                  },
                  null,
                  2,
                )}
          </pre>
        </Panel>
      </div>
    </div>
  );
}
