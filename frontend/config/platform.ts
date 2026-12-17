import type {
  AlgorithmId,
  AlgorithmSpec,
  DocSectionId,
  InterfacePreferences,
  WorkspaceSectionId,
} from '../types/api';

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || ''
).replace(/\/$/, '');

export interface NavItemConfig {
  id: Exclude<WorkspaceSectionId, 'welcome'>;
  label: string;
  shortDescription: string;
  keywords: string[];
}

export const WORKSPACE_NAV_ITEMS: NavItemConfig[] = [
  {
    id: 'overview',
    label: 'Overview',
    shortDescription: 'Platform summary, live status, and quick research workflows',
    keywords: ['home', 'dashboard', 'health', 'status'],
  },
  {
    id: 'datasets',
    label: 'Dataset Management',
    shortDescription: 'Upload, validate, normalize, and split Arabic text datasets',
    keywords: ['corpus', 'dictionary', 'upload', 'csv', 'frequency', 'tokens'],
  },
  {
    id: 'algorithms',
    label: 'Algorithms',
    shortDescription: 'Explore BK-Tree, SymSpell, Trie + Automaton & test live spell correction',
    keywords: [
      'bk-tree',
      'symspell',
      'trie',
      'levenshtein',
      'automaton',
      'complexity',
      'spell checker',
      'arabic',
      'rtl',
    ],
  },
  {
    id: 'benchmark',
    label: 'Benchmark & Comparison',
    shortDescription: 'Configure and run experiments, compare performance, and inspect history',
    keywords: [
      'benchmark',
      'comparison',
      'history',
      'latency',
      'memory',
      'throughput',
      'warmup',
      'o2',
      'o3',
    ],
  },
  {
    id: 'results',
    label: 'Results & Analysis',
    shortDescription: 'Statistical inference, scaling curves, error analysis, and exports',
    keywords: [
      'results',
      'statistics',
      'wilcoxon',
      'bootstrap',
      'scaling',
      'ablation',
      'export',
      'csv',
      'json',
    ],
  },
];

export const ALGORITHM_CONTRACTS: AlgorithmSpec[] = [
  {
    id: 'bk_tree',
    display_name: 'BK-Tree (Burkhard-Keller Metric Tree)',
    theoretical_complexity_notes:
      'Metric tree exploiting the triangle inequality of edit distance; prunes subtrees outside [d - k, d + k].',
    status: 'ready',
    supported_metrics: ['levenshtein', 'damerau_levenshtein'],
  },
  {
    id: 'symspell',
    display_name: 'SymSpell (Symmetric Delete Index)',
    theoretical_complexity_notes:
      'Precomputes deletion signatures up to max edit distance during indexing; trades RAM for O(1) hash lookup (Levenshtein only).',
    status: 'ready',
    supported_metrics: ['levenshtein'],
  },
  {
    id: 'trie_levenshtein',
    display_name: 'Trie with Levenshtein Automaton',
    theoretical_complexity_notes:
      'Traverses shared Unicode codepoint dictionary prefixes synchronously with a lazy deterministic Levenshtein automaton and prunes dead branches.',
    status: 'ready',
    supported_metrics: ['levenshtein'],
  },
];

export interface AlgorithmDetailMeta {
  id: AlgorithmId;
  shortName: string;
  fullName: string;
  studentSummary: string;
  description: string;
  mainIdea: string;
  buildComplexity: string;
  queryComplexity: string;
  spaceComplexity: string;
  implementationStatus: string;
  testingStatus: string;
  headerPath: string;
  docAnchor: DocSectionId;
}

export const ALGORITHM_EXPLORER_DETAILS: AlgorithmDetailMeta[] = [
  {
    id: 'bk_tree',
    shortName: 'BK-Tree',
    fullName: 'Burkhard-Keller Metric Tree',
    studentSummary:
      'Organizes dictionary words in a tree by edit distance so unrelated branches can be skipped during search.',
    description:
      'A discrete metric space tree indexing dictionary terms by pairwise integer edit distance along labeled child edges.',
    mainIdea:
      'Because Levenshtein and Unrestricted Lowrance-Wagner Damerau-Levenshtein satisfy the triangle inequality, any candidate within distance k of query q must reside on child edges in [d(node, q) - k, d(node, q) + k], pruning distant subtrees.',
    buildComplexity: 'O(N · L² · log N) expected',
    queryComplexity: 'O(N^α · L²), 0 < α < 1 (metric dependent)',
    spaceComplexity: 'O(N · L) + child edge pointers',
    implementationStatus: 'Implemented in C++17',
    testingStatus: 'Verified against reference exact-search baseline',
    headerPath: 'algorithms/bk_tree/bk_tree_index.hpp',
    docAnchor: 'algorithms',
  },
  {
    id: 'symspell',
    shortName: 'SymSpell',
    fullName: 'Symmetric Delete Spelling Correction',
    studentSummary:
      'Precomputes character-deletion patterns during indexing so candidate lookups happen via fast hash-table matching.',
    description:
      'An asymmetric precomputation index that transforms edit-distance search into fast hash-table lookups of deletion-only variants.',
    mainIdea:
      'Instead of generating insertions, substitutions, and transpositions at query time, both dictionary term prefixes and query prefixes are reduced solely by deletions up to max_edit_distance k, intersecting via hash signatures before Levenshtein verification.',
    buildComplexity: 'O(N · Σ C(min(L, P), i) for i ≤ k)',
    queryComplexity: 'O(Σ C(min(L_q, P), i)) hash lookups + verification',
    spaceComplexity: 'O(N · P^k) worst-case delete associations',
    implementationStatus: 'Implemented in C++17 (Levenshtein)',
    testingStatus: 'Verified against reference exact-search baseline',
    headerPath: 'algorithms/symspell/symspell_index.hpp',
    docAnchor: 'algorithms',
  },
  {
    id: 'trie_levenshtein',
    shortName: 'Trie + Levenshtein Automaton',
    fullName: 'Prefix Trie with Levenshtein Automaton',
    studentSummary:
      'Walks shared Arabic word prefixes alongside an edit-distance automaton, stopping early when branches exceed the edit limit.',
    description:
      'A Unicode codepoint prefix trie walked synchronously with a lazy deterministic bounded Levenshtein finite-state automaton.',
    mainIdea:
      'Shared dictionary prefixes are evaluated once per query traversal; cached automaton DP-frontier states track active edit budgets along each trie edge and prune entire subtrees whenever minimum reachable cost exceeds k.',
    buildComplexity: 'O(N · L) codepoint trie insertion',
    queryComplexity: 'O(|Visited Trie States| · m) cached DFA transitions',
    spaceComplexity: 'O(Total Unique Prefixes · node edge fan-out)',
    implementationStatus: 'Implemented in C++17 (Levenshtein)',
    testingStatus: 'Verified against reference exact-search baseline',
    headerPath: 'algorithms/trie_levenshtein/trie_levenshtein_index.hpp',
    docAnchor: 'algorithms',
  },
];

export function formatAlgorithmName(id: AlgorithmId | string): string {
  const matched = ALGORITHM_EXPLORER_DETAILS.find((item) => item.id === id);
  return matched ? matched.shortName : id;
}

export interface FriendlySystemStatus {
  state: 'checking' | 'connected' | 'engine_missing' | 'backend_offline';
  tone: 'pending' | 'nominal' | 'warning' | 'offline';
  shortLabel: string;
  message: string;
}

export function getFriendlySystemStatus(options: {
  isLoading: boolean;
  backendReachable: boolean;
  engineBuilt: boolean;
}): FriendlySystemStatus {
  if (options.isLoading) {
    return {
      state: 'checking',
      tone: 'pending',
      shortLabel: 'Checking',
      message: 'Checking system status...',
    };
  }
  if (!options.backendReachable) {
    return {
      state: 'backend_offline',
      tone: 'offline',
      shortLabel: 'Backend Unavailable',
      message: 'Cannot connect to the backend. Start the local Python service.',
    };
  }
  if (!options.engineBuilt) {
    return {
      state: 'engine_missing',
      tone: 'warning',
      shortLabel: 'Engine Not Built',
      message: 'The C++ engine has not been built yet.',
    };
  }
  return {
    state: 'connected',
    tone: 'nominal',
    shortLabel: 'Services Running',
    message: 'All services are running.',
  };
}

export const DEFAULT_INTERFACE_PREFERENCES: InterfacePreferences = {
  defaultTextDirection: 'rtl',
  compactDensity: false,
  defaultMaxEditDistance: 2,
  sidebarDefaultCollapsed: false,
};
