import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';

import { DEFAULT_INTERFACE_PREFERENCES } from '../config/platform';
import {
  ApiClientError,
  fetchBackendHealth,
  fetchBackendReadiness,
  fetchSpellCheckAvailability,
  fetchSystemArchitecture,
} from '../services/apiClient';
import type {
  AlgorithmId,
  AlgorithmsTabId,
  BenchmarkTabId,
  DocSectionId,
  HealthStatusResponse,
  InterfacePreferences,
  NotificationItem,
  ReadinessResponse,
  ResultsTabId,
  SpellCheckAvailabilityResponse,
  SystemArchitectureResponse,
  WorkspaceSectionId,
} from '../types/api';

const PREFERENCES_STORAGE_KEY = 'asb-ui-preferences';

function loadPreferences(): InterfacePreferences {
  try {
    const raw = localStorage.getItem(PREFERENCES_STORAGE_KEY);
    if (!raw) return DEFAULT_INTERFACE_PREFERENCES;
    const parsed = JSON.parse(raw) as Partial<InterfacePreferences>;
    return {
      defaultTextDirection:
        parsed.defaultTextDirection === 'ltr' ? 'ltr' : 'rtl',
      compactDensity: Boolean(parsed.compactDensity),
      defaultMaxEditDistance:
        parsed.defaultMaxEditDistance === 1 ||
        parsed.defaultMaxEditDistance === 2 ||
        parsed.defaultMaxEditDistance === 3
          ? parsed.defaultMaxEditDistance
          : 2,
      sidebarDefaultCollapsed: Boolean(parsed.sidebarDefaultCollapsed),
    };
  } catch {
    return DEFAULT_INTERFACE_PREFERENCES;
  }
}

export interface NavigateOptions {
  algorithmsTab?: AlgorithmsTabId;
  benchmarkTab?: BenchmarkTabId;
  resultsTab?: ResultsTabId;
  algorithmId?: AlgorithmId;
  docSection?: DocSectionId;
}

interface ParsedHashRoute {
  section: WorkspaceSectionId;
  algorithmsTab?: AlgorithmsTabId;
  benchmarkTab?: BenchmarkTabId;
  resultsTab?: ResultsTabId;
}

function parseHashRoute(hashValue: string): ParsedHashRoute {
  const cleaned = hashValue.replace(/^#\/?/, '').trim().toLowerCase();
  if (!cleaned || cleaned === 'welcome') {
    return { section: 'welcome' };
  }

  const [primary, sub] = cleaned.split('/');
  switch (primary) {
    case 'overview':
      return { section: 'overview' };
    case 'datasets':
      return { section: 'datasets' };
    case 'algorithms':
      return {
        section: 'algorithms',
        algorithmsTab: sub === 'spell-checker' ? 'spell-checker' : 'explorer',
      };
    case 'spell-checker':
      return { section: 'algorithms', algorithmsTab: 'spell-checker' };
    case 'benchmark':
    case 'benchmarks':
      return {
        section: 'benchmark',
        benchmarkTab:
          sub === 'comparison'
            ? 'comparison'
            : sub === 'history'
              ? 'history'
              : 'configure',
      };
    case 'comparison':
      return { section: 'benchmark', benchmarkTab: 'comparison' };
    case 'history':
      return { section: 'benchmark', benchmarkTab: 'history' };
    case 'results':
      return {
        section: 'results',
        resultsTab: sub === 'outputs' ? 'outputs' : 'analysis',
      };
    case 'statistics':
      return { section: 'results', resultsTab: 'analysis' };
    default:
      return { section: 'welcome' };
  }
}

function buildHashRoute(
  section: WorkspaceSectionId,
  options?: {
    algorithmsTab?: AlgorithmsTabId;
    benchmarkTab?: BenchmarkTabId;
    resultsTab?: ResultsTabId;
  },
): string {
  switch (section) {
    case 'welcome':
      return '#/';
    case 'overview':
      return '#/overview';
    case 'datasets':
      return '#/datasets';
    case 'algorithms':
      return options?.algorithmsTab === 'spell-checker'
        ? '#/algorithms/spell-checker'
        : '#/algorithms';
    case 'benchmark':
      if (options?.benchmarkTab === 'comparison') return '#/benchmark/comparison';
      if (options?.benchmarkTab === 'history') return '#/benchmark/history';
      return '#/benchmark';
    case 'results':
      return options?.resultsTab === 'outputs'
        ? '#/results/outputs'
        : '#/results';
  }
}

interface AppContextValue {
  activeSection: WorkspaceSectionId;
  navigateTo: (section: WorkspaceSectionId, options?: NavigateOptions) => void;
  algorithmsTab: AlgorithmsTabId;
  setAlgorithmsTab: (tab: AlgorithmsTabId) => void;
  benchmarkTab: BenchmarkTabId;
  setBenchmarkTab: (tab: BenchmarkTabId) => void;
  resultsTab: ResultsTabId;
  setResultsTab: (tab: ResultsTabId) => void;
  spellCheckerAlgorithm: AlgorithmId;
  setSpellCheckerAlgorithm: (alg: AlgorithmId) => void;
  activeDocSection: DocSectionId;
  setActiveDocSection: (section: DocSectionId) => void;
  preferencesOpen: boolean;
  setPreferencesOpen: (open: boolean) => void;
  docsOpen: boolean;
  openDocs: (docSection?: DocSectionId) => void;
  closeDocs: () => void;
  health: HealthStatusResponse | null;
  readiness: ReadinessResponse | null;
  architecture: SystemArchitectureResponse | null;
  availability: SpellCheckAvailabilityResponse | null;
  backendError: string | null;
  isLoadingDiagnostics: boolean;
  lastCheckedAt: string | null;
  refreshDiagnostics: () => Promise<void>;
  notifications: NotificationItem[];
  unreadCount: number;
  markAllNotificationsRead: () => void;
  clearNotifications: () => void;
  pushNotification: (
    item: Omit<NotificationItem, 'id' | 'timestamp' | 'read'>,
  ) => void;
  preferences: InterfacePreferences;
  updatePreference: <K extends keyof InterfacePreferences>(
    key: K,
    value: InterfacePreferences[K],
  ) => void;
  resetPreferences: () => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const initialRoute =
    typeof window !== 'undefined'
      ? parseHashRoute(window.location.hash)
      : { section: 'welcome' as const };

  const [activeSection, setActiveSection] = useState<WorkspaceSectionId>(
    initialRoute.section,
  );
  const [algorithmsTab, setAlgorithmsTabState] = useState<AlgorithmsTabId>(
    initialRoute.algorithmsTab ?? 'explorer',
  );
  const [benchmarkTab, setBenchmarkTabState] = useState<BenchmarkTabId>(
    initialRoute.benchmarkTab ?? 'configure',
  );
  const [resultsTab, setResultsTabState] = useState<ResultsTabId>(
    initialRoute.resultsTab ?? 'analysis',
  );
  const [spellCheckerAlgorithm, setSpellCheckerAlgorithm] =
    useState<AlgorithmId>('bk_tree');
  const [activeDocSection, setActiveDocSection] =
    useState<DocSectionId>('architecture');
  const [preferencesOpen, setPreferencesOpen] = useState(false);
  const [docsOpen, setDocsOpen] = useState(false);

  const [health, setHealth] = useState<HealthStatusResponse | null>(null);
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [architecture, setArchitecture] =
    useState<SystemArchitectureResponse | null>(null);
  const [availability, setAvailability] =
    useState<SpellCheckAvailabilityResponse | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [isLoadingDiagnostics, setIsLoadingDiagnostics] =
    useState<boolean>(true);
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null);

  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [preferences, setPreferences] =
    useState<InterfacePreferences>(loadPreferences);

  const pushNotification = useCallback(
    (item: Omit<NotificationItem, 'id' | 'timestamp' | 'read'>) => {
      const entry: NotificationItem = {
        ...item,
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        timestamp: new Date().toLocaleTimeString([], {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        }),
        read: false,
      };
      setNotifications((prev) => [entry, ...prev].slice(0, 12));
    },
    [],
  );

  const runDiagnostics = useCallback(
    async (signal?: AbortSignal) => {
      setIsLoadingDiagnostics(true);
      setBackendError(null);
      try {
        const [healthRes, readyRes, archRes, availRes] = await Promise.all([
          fetchBackendHealth(signal),
          fetchBackendReadiness(signal),
          fetchSystemArchitecture(signal),
          fetchSpellCheckAvailability(signal).catch(() => null),
        ]);
        setHealth(healthRes);
        setReadiness(readyRes);
        setArchitecture(archRes);
        setAvailability(availRes);
        setLastCheckedAt(new Date().toLocaleTimeString());
        pushNotification({
          title: healthRes.cpp_engine_binary_present
            ? 'All Services Running'
            : 'Engine Build Required',
          message: healthRes.cpp_engine_binary_present
            ? 'All services are running.'
            : 'The C++ engine has not been built yet.',
          tone: healthRes.cpp_engine_binary_present ? 'success' : 'warning',
        });
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        setHealth(null);
        setReadiness(null);
        setArchitecture(null);
        setAvailability(null);
        setLastCheckedAt(new Date().toLocaleTimeString());
        const message =
          err instanceof ApiClientError
            ? err.message
            : 'Cannot connect to the backend. Start the local Python service.';
        setBackendError(message);
        pushNotification({
          title: 'Backend Unavailable',
          message:
            'Cannot connect to the backend. Start the local Python service.',
          tone: 'warning',
        });
      } finally {
        setIsLoadingDiagnostics(false);
      }
    },
    [pushNotification],
  );

  useEffect(() => {
    const controller = new AbortController();
    void runDiagnostics(controller.signal);
    return () => controller.abort();
  }, [runDiagnostics]);

  useEffect(() => {
    const onHashChange = () => {
      const parsed = parseHashRoute(window.location.hash);
      setActiveSection(parsed.section);
      if (parsed.algorithmsTab) {
        setAlgorithmsTabState(parsed.algorithmsTab);
      }
      if (parsed.benchmarkTab) {
        setBenchmarkTabState(parsed.benchmarkTab);
      }
      if (parsed.resultsTab) {
        setResultsTabState(parsed.resultsTab);
      }
    };
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const refreshDiagnostics = useCallback(async () => {
    await runDiagnostics();
  }, [runDiagnostics]);

  const navigateTo = useCallback(
    (section: WorkspaceSectionId, options?: NavigateOptions) => {
      const nextAlgTab =
        section === 'algorithms'
          ? (options?.algorithmsTab ?? 'explorer')
          : algorithmsTab;
      const nextBenchTab =
        section === 'benchmark'
          ? (options?.benchmarkTab ?? 'configure')
          : benchmarkTab;
      const nextResultsTab =
        section === 'results'
          ? (options?.resultsTab ?? 'analysis')
          : resultsTab;

      if (section === 'algorithms') {
        setAlgorithmsTabState(nextAlgTab);
      }
      if (section === 'benchmark') {
        setBenchmarkTabState(nextBenchTab);
      }
      if (section === 'results') {
        setResultsTabState(nextResultsTab);
      }
      if (options?.algorithmId) {
        setSpellCheckerAlgorithm(options.algorithmId);
      }
      if (options?.docSection) {
        setActiveDocSection(options.docSection);
      }

      setActiveSection(section);
      setDocsOpen(false);
      setPreferencesOpen(false);

      if (typeof window !== 'undefined') {
        const nextHash = buildHashRoute(section, {
          algorithmsTab: nextAlgTab,
          benchmarkTab: nextBenchTab,
          resultsTab: nextResultsTab,
        });
        if (window.location.hash !== nextHash) {
          window.location.hash = nextHash;
        }
        window.scrollTo({ top: 0, behavior: 'auto' });
      }
    },
    [algorithmsTab, benchmarkTab, resultsTab],
  );

  const setAlgorithmsTab = useCallback((tab: AlgorithmsTabId) => {
    setAlgorithmsTabState(tab);
    if (typeof window !== 'undefined') {
      const nextHash = buildHashRoute('algorithms', { algorithmsTab: tab });
      if (window.location.hash !== nextHash) {
        window.location.hash = nextHash;
      }
    }
  }, []);

  const setBenchmarkTab = useCallback((tab: BenchmarkTabId) => {
    setBenchmarkTabState(tab);
    if (typeof window !== 'undefined') {
      const nextHash = buildHashRoute('benchmark', { benchmarkTab: tab });
      if (window.location.hash !== nextHash) {
        window.location.hash = nextHash;
      }
    }
  }, []);

  const setResultsTab = useCallback((tab: ResultsTabId) => {
    setResultsTabState(tab);
    if (typeof window !== 'undefined') {
      const nextHash = buildHashRoute('results', { resultsTab: tab });
      if (window.location.hash !== nextHash) {
        window.location.hash = nextHash;
      }
    }
  }, []);

  const openDocs = useCallback((docSection?: DocSectionId) => {
    if (docSection) {
      setActiveDocSection(docSection);
    }
    setPreferencesOpen(false);
    setDocsOpen(true);
  }, []);

  const closeDocs = useCallback(() => {
    setDocsOpen(false);
  }, []);

  const markAllNotificationsRead = useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  }, []);

  const clearNotifications = useCallback(() => {
    setNotifications([]);
  }, []);

  const updatePreference = useCallback(
    <K extends keyof InterfacePreferences>(
      key: K,
      value: InterfacePreferences[K],
    ) => {
      setPreferences((prev) => {
        const next = { ...prev, [key]: value };
        try {
          localStorage.setItem(PREFERENCES_STORAGE_KEY, JSON.stringify(next));
        } catch {
          // Ignore storage errors
        }
        return next;
      });
    },
    [],
  );

  const resetPreferences = useCallback(() => {
    setPreferences(DEFAULT_INTERFACE_PREFERENCES);
    try {
      localStorage.setItem(
        PREFERENCES_STORAGE_KEY,
        JSON.stringify(DEFAULT_INTERFACE_PREFERENCES),
      );
    } catch {
      // Ignore storage errors
    }
  }, []);

  const unreadCount = notifications.filter((n) => !n.read).length;

  return (
    <AppContext.Provider
      value={{
        activeSection,
        navigateTo,
        algorithmsTab,
        setAlgorithmsTab,
        benchmarkTab,
        setBenchmarkTab,
        resultsTab,
        setResultsTab,
        spellCheckerAlgorithm,
        setSpellCheckerAlgorithm,
        activeDocSection,
        setActiveDocSection,
        preferencesOpen,
        setPreferencesOpen,
        docsOpen,
        openDocs,
        closeDocs,
        health,
        readiness,
        architecture,
        availability,
        backendError,
        isLoadingDiagnostics,
        lastCheckedAt,
        refreshDiagnostics,
        notifications,
        unreadCount,
        markAllNotificationsRead,
        clearNotifications,
        pushNotification,
        preferences,
        updatePreference,
        resetPreferences,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error('useApp must be used within an AppProvider');
  }
  return ctx;
}
