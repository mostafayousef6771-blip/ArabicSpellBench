import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Bell,
  BookOpen,
  Check,
  Menu,
  Moon,
  Search,
  SlidersHorizontal,
  Sun,
  Trash2,
  X,
} from 'lucide-react';

import {
  ALGORITHM_EXPLORER_DETAILS,
  getFriendlySystemStatus,
  WORKSPACE_NAV_ITEMS,
} from '../../config/platform';
import { useApp, type NavigateOptions } from '../../context/AppContext';
import { useTheme } from '../../context/ThemeContext';
import type { WorkspaceSectionId } from '../../types/api';
import { StatusIndicator } from '../ui/StatusIndicator';

interface TopBarProps {
  onOpenMobileMenu: () => void;
}

interface SearchTarget {
  id: string;
  label: string;
  subtitle: string;
  category: string;
  section?: WorkspaceSectionId;
  navOptions?: NavigateOptions;
  action?: () => void;
  keywords: string[];
}

export function TopBar({ onOpenMobileMenu }: TopBarProps) {
  const { theme, toggleTheme } = useTheme();
  const {
    activeSection,
    navigateTo,
    openDocs,
    setPreferencesOpen,
    health,
    isLoadingDiagnostics,
    notifications,
    unreadCount,
    markAllNotificationsRead,
    clearNotifications,
    refreshDiagnostics,
    preferences,
    updatePreference,
  } = useApp();

  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  const searchInputRef = useRef<HTMLInputElement>(null);
  const notifContainerRef = useRef<HTMLDivElement>(null);

  const currentNav =
    WORKSPACE_NAV_ITEMS.find((item) => item.id === activeSection) ??
    WORKSPACE_NAV_ITEMS[0];

  const searchTargets = useMemo<SearchTarget[]>(() => {
    const pageTargets: SearchTarget[] = WORKSPACE_NAV_ITEMS.map((item) => ({
      id: `page-${item.id}`,
      label: item.label,
      subtitle: item.shortDescription,
      category: 'Page',
      section: item.id,
      keywords: item.keywords,
    }));

    const featureTargets: SearchTarget[] = [
      {
        id: 'feature-spell-checker',
        label: 'Interactive Arabic Spell Checker',
        subtitle: 'Test Arabic words and explore live correction suggestions',
        category: 'Algorithms',
        section: 'algorithms',
        navOptions: { algorithmsTab: 'spell-checker' },
        keywords: ['spell', 'checker', 'arabic', 'rtl', 'typo'],
      },
      {
        id: 'feature-comparison',
        label: 'Algorithm Performance Comparison',
        subtitle: 'Compare latency, memory usage, accuracy, and scalability charts',
        category: 'Benchmark',
        section: 'benchmark',
        navOptions: { benchmarkTab: 'comparison' },
        keywords: ['comparison', 'charts', 'latency', 'memory', 'throughput'],
      },
      {
        id: 'feature-history',
        label: 'Experiment History',
        subtitle: 'Inspect completed experiment runs and download outputs',
        category: 'Benchmark',
        section: 'benchmark',
        navOptions: { benchmarkTab: 'history' },
        keywords: ['history', 'runs', 'logs', 'csv', 'json'],
      },
      {
        id: 'feature-outputs',
        label: 'Research Summary Tables & Exports',
        subtitle: 'Export verified summary tables and reproducibility records',
        category: 'Results',
        section: 'results',
        navOptions: { resultsTab: 'outputs' },
        keywords: ['tables', 'exports', 'csv', 'json'],
      },
      {
        id: 'feature-welcome',
        label: 'Welcome Page',
        subtitle: 'Return to the ArabicSpellBench landing page',
        category: 'Home',
        section: 'welcome',
        keywords: ['welcome', 'home', 'landing'],
      },
      {
        id: 'modal-docs',
        label: 'Documentation & Methodology',
        subtitle: 'Architecture, Arabic orthography, protocol, and reproducibility notes',
        category: 'Guide',
        action: () => openDocs('architecture'),
        keywords: ['docs', 'protocol', 'methodology', 'reproducibility'],
      },
      {
        id: 'modal-settings',
        label: 'Preferences & Diagnostics',
        subtitle: 'Theme, RTL direction, defaults, and developer diagnostics',
        category: 'System',
        action: () => setPreferencesOpen(true),
        keywords: ['settings', 'theme', 'rtl', 'diagnostics'],
      },
    ];

    const algTargets: SearchTarget[] = ALGORITHM_EXPLORER_DETAILS.map((alg) => ({
      id: `alg-${alg.id}`,
      label: alg.shortName,
      subtitle: alg.fullName,
      category: 'Algorithm',
      section: 'algorithms',
      navOptions: { algorithmsTab: 'explorer', algorithmId: alg.id },
      keywords: [alg.id, alg.shortName, alg.fullName, 'complexity'],
    }));

    return [...pageTargets, ...featureTargets, ...algTargets];
  }, [openDocs, setPreferencesOpen]);

  const filteredTargets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return searchTargets.slice(0, 8);
    return searchTargets.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.subtitle.toLowerCase().includes(q) ||
        item.keywords.some((kw) => kw.toLowerCase().includes(q)),
    );
  }, [searchQuery, searchTargets]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setSearchOpen((prev) => !prev);
        setNotificationsOpen(false);
      } else if (event.key === 'Escape') {
        setSearchOpen(false);
        setNotificationsOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  useEffect(() => {
    if (searchOpen) {
      setTimeout(() => searchInputRef.current?.focus(), 20);
    } else {
      setSearchQuery('');
    }
  }, [searchOpen]);

  useEffect(() => {
    if (!notificationsOpen) return;
    const onClickOutside = (event: MouseEvent) => {
      if (
        notifContainerRef.current &&
        !notifContainerRef.current.contains(event.target as Node)
      ) {
        setNotificationsOpen(false);
      }
    };
    document.addEventListener('mousedown', onClickOutside);
    return () => document.removeEventListener('mousedown', onClickOutside);
  }, [notificationsOpen]);

  const friendlyStatus = getFriendlySystemStatus({
    isLoading: isLoadingDiagnostics,
    backendReachable: Boolean(health),
    engineBuilt: Boolean(health?.cpp_engine_binary_present),
  });

  const handleSelectTarget = (target: SearchTarget) => {
    if (target.action) {
      target.action();
    } else if (target.section) {
      navigateTo(target.section, target.navOptions);
    }
    setSearchOpen(false);
  };

  return (
    <>
      <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-3 backdrop-blur sm:px-6 dark:border-slate-800/90 dark:bg-[#070B14]/95">
        <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-slate-600 hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-2 focus-visible:outline-cyan-500 lg:hidden dark:text-slate-300 dark:hover:bg-[#101827] dark:hover:text-white"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>

          <nav aria-label="Breadcrumb" className="min-w-0">
            <ol className="flex items-center gap-1.5 text-xs sm:text-sm">
              <li className="hidden sm:inline">
                <button
                  type="button"
                  onClick={() => navigateTo('welcome')}
                  className="text-slate-500 hover:text-slate-900 hover:underline dark:text-slate-400 dark:hover:text-slate-100"
                >
                  ArabicSpellBench
                </button>
              </li>
              <li
                aria-hidden="true"
                className="hidden text-slate-400 sm:inline dark:text-slate-600"
              >
                /
              </li>
              <li className="truncate font-semibold text-slate-900 dark:text-slate-50">
                {currentNav.label}
              </li>
            </ol>
          </nav>
        </div>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          <button
            type="button"
            onClick={() => setSearchOpen(true)}
            aria-label="Global search (Ctrl+K)"
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-xs text-slate-600 hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-2 focus-visible:outline-cyan-500 sm:h-9 sm:w-44 md:w-52 sm:justify-between dark:border-slate-800 dark:bg-[#101827] dark:text-slate-400 dark:hover:border-slate-700 dark:hover:text-slate-200"
          >
            <span className="flex items-center gap-2 truncate">
              <Search className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="hidden sm:inline truncate">Search...</span>
            </span>
            <kbd className="hidden rounded border border-slate-300 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-500 md:inline dark:border-slate-700 dark:bg-[#070B14] dark:text-slate-400">
              Ctrl K
            </kbd>
          </button>

          <button
            type="button"
            onClick={() => void refreshDiagnostics()}
            title={`${friendlyStatus.message} Click to refresh.`}
            className="hidden h-9 items-center rounded-lg border border-slate-200 bg-slate-50 px-2.5 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-cyan-500 md:inline-flex dark:border-slate-800 dark:bg-[#101827] dark:hover:border-slate-700"
          >
            <StatusIndicator
              tone={friendlyStatus.tone}
              label={friendlyStatus.shortLabel}
            />
          </button>

          <button
            type="button"
            onClick={() =>
              updatePreference(
                'defaultTextDirection',
                preferences.defaultTextDirection === 'rtl' ? 'ltr' : 'rtl',
              )
            }
            title="Toggle default Arabic RTL / English LTR direction"
            className="hidden h-9 items-center rounded-lg border border-slate-200 bg-slate-50 px-2.5 font-mono text-[11px] font-semibold text-slate-700 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-cyan-500 sm:inline-flex dark:border-slate-800 dark:bg-[#101827] dark:text-slate-300 dark:hover:border-slate-700"
          >
            {preferences.defaultTextDirection.toUpperCase()}
          </button>

          <button
            type="button"
            onClick={() => openDocs('architecture')}
            aria-label="Open documentation and methodology guide"
            title="Documentation & Methodology"
            className="inline-flex h-10 w-10 sm:h-9 sm:w-9 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:border-slate-800 dark:bg-[#101827] dark:text-slate-300 dark:hover:border-slate-700"
          >
            <BookOpen className="h-4 w-4" aria-hidden="true" />
          </button>

          <button
            type="button"
            onClick={() => setPreferencesOpen(true)}
            aria-label="Open preferences and diagnostics"
            title="Preferences & Diagnostics"
            className="inline-flex h-10 w-10 sm:h-9 sm:w-9 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:border-slate-800 dark:bg-[#101827] dark:text-slate-300 dark:hover:border-slate-700"
          >
            <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
          </button>

          <div className="relative" ref={notifContainerRef}>
            <button
              type="button"
              onClick={() => setNotificationsOpen((prev) => !prev)}
              aria-label={`System notifications (${unreadCount} unread)`}
              aria-expanded={notificationsOpen}
              className="relative inline-flex h-10 w-10 sm:h-9 sm:w-9 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:border-slate-800 dark:bg-[#101827] dark:text-slate-300 dark:hover:border-slate-700"
            >
              <Bell className="h-4 w-4" aria-hidden="true" />
              {unreadCount > 0 && (
                <span className="absolute right-1.5 top-1.5 flex h-2 w-2 rounded-full bg-blue-600 dark:bg-cyan-400" />
              )}
            </button>

            {notificationsOpen && (
              <div
                role="region"
                aria-label="System Notifications"
                className="absolute right-0 mt-2 w-80 max-w-[90vw] rounded-xl border border-slate-200 bg-white shadow-lg dark:border-slate-800 dark:bg-[#101827]"
              >
                <div className="flex items-center justify-between border-b border-slate-200 px-3.5 py-2.5 dark:border-slate-800">
                  <span className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                    System Events ({notifications.length})
                  </span>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={markAllNotificationsRead}
                      disabled={notifications.length === 0}
                      className="inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-100 disabled:opacity-40 dark:text-slate-400 dark:hover:bg-slate-800"
                    >
                      <Check className="h-3 w-3" aria-hidden="true" />
                      Read
                    </button>
                    <button
                      type="button"
                      onClick={clearNotifications}
                      disabled={notifications.length === 0}
                      className="inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-100 disabled:opacity-40 dark:text-slate-400 dark:hover:bg-slate-800"
                    >
                      <Trash2 className="h-3 w-3" aria-hidden="true" />
                      Clear
                    </button>
                  </div>
                </div>

                <div className="max-h-72 divide-y divide-slate-200 overflow-y-auto dark:divide-slate-800">
                  {notifications.length === 0 ? (
                    <p className="px-4 py-6 text-center text-xs text-slate-500 dark:text-slate-400">
                      No diagnostic events logged.
                    </p>
                  ) : (
                    notifications.map((item) => (
                      <div
                        key={item.id}
                        className={`px-3.5 py-2.5 text-xs ${
                          item.read
                            ? 'opacity-75'
                            : 'bg-blue-50/40 dark:bg-blue-500/5'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-slate-900 dark:text-slate-100">
                            {item.title}
                          </span>
                          <span className="font-mono text-[10px] text-slate-500 tabular-nums dark:text-slate-400">
                            {item.timestamp}
                          </span>
                        </div>
                        <p className="mt-1 leading-relaxed text-slate-600 dark:text-slate-400">
                          {item.message}
                        </p>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={toggleTheme}
            aria-label={
              theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'
            }
            className="inline-flex h-10 w-10 sm:h-9 sm:w-9 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-cyan-500 dark:border-slate-800 dark:bg-[#101827] dark:text-slate-300 dark:hover:border-slate-700"
          >
            {theme === 'dark' ? (
              <Sun className="h-4 w-4 text-cyan-400" aria-hidden="true" />
            ) : (
              <Moon className="h-4 w-4 text-blue-600" aria-hidden="true" />
            )}
          </button>
        </div>
      </header>

      {searchOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-slate-950/65 px-4 pt-16 backdrop-blur-[2px] sm:pt-24"
          role="dialog"
          aria-modal="true"
          aria-label="Global Workspace Search"
          onClick={() => setSearchOpen(false)}
        >
          <div
            className="w-full max-w-xl overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-[#101827]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2.5 border-b border-slate-200 px-3.5 py-2.5 dark:border-slate-800">
              <Search
                className="h-4 w-4 shrink-0 text-slate-400"
                aria-hidden="true"
              />
              <input
                ref={searchInputRef}
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && filteredTargets.length > 0) {
                    handleSelectTarget(filteredTargets[0]);
                  }
                }}
                placeholder="Jump to page, algorithm, or tool..."
                className="w-full bg-transparent text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none dark:text-slate-100"
              />
              <button
                type="button"
                onClick={() => setSearchOpen(false)}
                aria-label="Close search"
                className="inline-flex h-8 w-8 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <div className="max-h-80 divide-y divide-slate-100 overflow-y-auto dark:divide-slate-800/80">
              {filteredTargets.length === 0 ? (
                <p className="px-4 py-8 text-center text-xs text-slate-500 dark:text-slate-400">
                  No matching pages or tools found for &ldquo;{searchQuery}&rdquo;.
                </p>
              ) : (
                filteredTargets.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleSelectTarget(item)}
                    className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-slate-50 focus:bg-slate-50 focus:outline-none dark:hover:bg-[#162136] dark:focus:bg-[#162136]"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                        {item.label}
                      </p>
                      <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                        {item.subtitle}
                      </p>
                    </div>
                    <span className="shrink-0 font-mono text-[11px] text-blue-600 dark:text-cyan-400">
                      {item.category}
                    </span>
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
