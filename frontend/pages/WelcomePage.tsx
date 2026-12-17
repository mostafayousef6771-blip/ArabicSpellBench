import {
  AlignLeft,
  AlignRight,
  ArrowRight,
  GitBranch,
  Hash,
  Moon,
  Network,
  Sun,
} from 'lucide-react';

import { BrandLogoMark } from '../components/layout/Sidebar';
import { ALGORITHM_EXPLORER_DETAILS } from '../config/platform';
import { useApp } from '../context/AppContext';
import { useTheme } from '../context/ThemeContext';

const ALGORITHM_CARD_ICONS = {
  bk_tree: GitBranch,
  symspell: Hash,
  trie_levenshtein: Network,
} as const;

export function WelcomePage() {
  const { navigateTo, preferences, updatePreference } = useApp();
  const { theme, toggleTheme } = useTheme();

  const isRtl = preferences.defaultTextDirection === 'rtl';

  return (
    <div
      dir={isRtl ? 'rtl' : 'ltr'}
      className="relative flex min-h-screen flex-col overflow-x-hidden bg-slate-50 text-slate-900 dark:bg-[#070B14] dark:text-slate-100"
    >
      {/* Subtle deep-navy scientific backdrop glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 overflow-hidden"
      >
        <div className="absolute -top-40 left-1/2 h-[420px] w-[760px] -translate-x-1/2 rounded-full bg-blue-500/8 blur-3xl dark:bg-cyan-500/10" />
      </div>

      {/* Top navigation bar strictly following 3-zone layout */}
      <header
        dir="ltr"
        className="relative z-10 mx-auto flex w-full max-w-[1200px] items-center justify-between gap-8 px-5 py-5 sm:px-8"
      >
        <button
          type="button"
          onClick={() => navigateTo('welcome')}
          className="flex items-center gap-2.5 text-left whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-cyan-500"
        >
          <BrandLogoMark />
          <span className="text-base font-bold tracking-tight text-slate-900 dark:text-slate-50">
            ArabicSpellBench
          </span>
        </button>

        <nav
          aria-label="Primary sections"
          className="hidden items-center gap-6 text-sm font-medium text-slate-600 md:flex dark:text-slate-400"
        >
          <button
            type="button"
            onClick={() => navigateTo('overview')}
            className="whitespace-nowrap shrink-0 transition-colors hover:text-slate-900 hover:underline underline-offset-4 dark:hover:text-slate-100"
          >
            Overview
          </button>
          <button
            type="button"
            onClick={() => navigateTo('datasets')}
            className="whitespace-nowrap shrink-0 transition-colors hover:text-slate-900 hover:underline underline-offset-4 dark:hover:text-slate-100"
          >
            Datasets
          </button>
          <button
            type="button"
            onClick={() => navigateTo('algorithms')}
            className="whitespace-nowrap shrink-0 transition-colors hover:text-slate-900 hover:underline underline-offset-4 dark:hover:text-slate-100"
          >
            Algorithms
          </button>
          <button
            type="button"
            onClick={() => navigateTo('benchmark')}
            className="whitespace-nowrap shrink-0 transition-colors hover:text-slate-900 hover:underline underline-offset-4 dark:hover:text-slate-100"
          >
            Benchmarks
          </button>
          <button
            type="button"
            onClick={() => navigateTo('results')}
            className="whitespace-nowrap shrink-0 transition-colors hover:text-slate-900 hover:underline underline-offset-4 dark:hover:text-slate-100"
          >
            Results
          </button>
        </nav>

        <div className="shrink-0">
          <button
            type="button"
            onClick={() => navigateTo('overview')}
            className="inline-flex min-h-[40px] items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white whitespace-nowrap shrink-0 transition-colors duration-150 hover:bg-blue-700 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:bg-cyan-500 dark:text-slate-950 dark:hover:bg-cyan-400"
          >
            <span>Get Started</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      </header>

      <main className="relative z-10 mx-auto flex w-full max-w-[1200px] flex-1 flex-col justify-center px-5 py-10 sm:px-8 sm:py-16">
        <section className="max-w-3xl space-y-6">
          <p className="text-sm font-medium text-blue-700 dark:text-cyan-400">
            ArabicSpellBench · Arabic Spelling Correction Research Platform
          </p>

          <h1 className="text-[clamp(2.15rem,4vw,3.35rem)] font-bold leading-[1.12] tracking-tight text-slate-900 text-balance dark:text-slate-50">
            Exploring Efficient Algorithms for Arabic Spelling Correction
          </h1>

          <p className="max-w-2xl text-base leading-relaxed text-slate-600 sm:text-lg dark:text-slate-300">
            A research platform for implementing, testing, and comparing three
            approximate string matching algorithms for Arabic spelling
            correction.
          </p>

          <div className="flex flex-wrap items-center gap-4 pt-2">
            <button
              type="button"
              onClick={() => navigateTo('overview')}
              className="inline-flex min-h-[46px] items-center gap-2.5 rounded-xl bg-blue-600 px-6 py-3 text-sm font-semibold text-white whitespace-nowrap shrink-0 transition-transform duration-150 hover:-translate-y-0.5 hover:bg-blue-700 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:bg-cyan-500 dark:text-slate-950 dark:hover:bg-cyan-400"
            >
              <span>Get Started</span>
              <ArrowRight
                className={`h-4 w-4 ${isRtl ? 'rotate-180' : ''}`}
                aria-hidden="true"
              />
            </button>

            <button
              type="button"
              onClick={() =>
                navigateTo('algorithms', { algorithmsTab: 'spell-checker' })
              }
              className="inline-flex min-h-[46px] items-center gap-2 rounded-xl border border-slate-300 bg-white px-5 py-3 text-sm font-medium text-slate-800 whitespace-nowrap shrink-0 transition-colors duration-150 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:border-slate-700/90 dark:bg-[#101827] dark:text-slate-200 dark:hover:border-cyan-400/40 dark:hover:bg-[#141F33]"
            >
              Try Arabic Spell Checker
            </button>
          </div>
        </section>

        <section
          aria-label="Core Spelling Correction Algorithms"
          className="mt-12 sm:mt-16"
        >
          <div className="mb-5 flex items-baseline justify-between gap-4 border-b border-slate-200 pb-3 dark:border-slate-800/80">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Three Approximate String Matching Algorithms
            </h2>
            <button
              type="button"
              onClick={() => navigateTo('algorithms')}
              className="text-xs font-medium text-blue-600 hover:underline whitespace-nowrap shrink-0 dark:text-cyan-400"
            >
              Explore Algorithms
            </button>
          </div>

          <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
            {ALGORITHM_EXPLORER_DETAILS.map((alg) => {
              const Icon = ALGORITHM_CARD_ICONS[alg.id];
              return (
                <button
                  key={alg.id}
                  type="button"
                  onClick={() =>
                    navigateTo('algorithms', {
                      algorithmsTab: 'explorer',
                      algorithmId: alg.id,
                    })
                  }
                  className="group flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 text-start transition-all duration-150 hover:-translate-y-0.5 hover:border-blue-500/40 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:border-slate-800/90 dark:bg-[#101827] dark:hover:border-cyan-400/40"
                >
                  <div className="space-y-3">
                    <div className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-blue-600 dark:border-slate-700/80 dark:bg-[#0B1120] dark:text-cyan-400">
                      <Icon className="h-4.5 w-4.5" aria-hidden="true" />
                    </div>
                    <div>
                      <h3 className="text-base font-semibold tracking-tight text-slate-900 group-hover:text-blue-600 dark:text-slate-50 dark:group-hover:text-cyan-300">
                        {alg.shortName}
                      </h3>
                      <p className="mt-1.5 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                        {alg.studentSummary}
                      </p>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </section>
      </main>

      <footer
        dir="ltr"
        className="relative z-10 mx-auto flex w-full max-w-[1200px] flex-wrap items-center justify-between gap-4 border-t border-slate-200 px-5 py-5 text-xs text-slate-500 sm:px-8 dark:border-slate-800/80 dark:text-slate-400"
      >
        <p>ArabicSpellBench · Arabic Spelling Correction Research Platform</p>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="Text direction preference"
            className="inline-flex items-center rounded-lg border border-slate-200 bg-white p-0.5 dark:border-slate-800 dark:bg-[#101827]"
          >
            <button
              type="button"
              onClick={() => updatePreference('defaultTextDirection', 'rtl')}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium whitespace-nowrap transition-colors ${
                isRtl
                  ? 'bg-slate-100 text-blue-700 dark:bg-[#0B1120] dark:text-cyan-300'
                  : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <AlignRight className="h-3 w-3" aria-hidden="true" />
              Arabic RTL
            </button>
            <button
              type="button"
              onClick={() => updatePreference('defaultTextDirection', 'ltr')}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium whitespace-nowrap transition-colors ${
                !isRtl
                  ? 'bg-slate-100 text-blue-700 dark:bg-[#0B1120] dark:text-cyan-300'
                  : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <AlignLeft className="h-3 w-3" aria-hidden="true" />
              English LTR
            </button>
          </div>

          <button
            type="button"
            onClick={toggleTheme}
            aria-label={
              theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 whitespace-nowrap hover:bg-slate-100 dark:border-slate-800 dark:bg-[#101827] dark:text-slate-300 dark:hover:border-slate-700"
          >
            {theme === 'dark' ? (
              <>
                <Sun className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
                <span>Light</span>
              </>
            ) : (
              <>
                <Moon className="h-3.5 w-3.5 text-blue-600" aria-hidden="true" />
                <span>Dark</span>
              </>
            )}
          </button>
        </div>
      </footer>
    </div>
  );
}
