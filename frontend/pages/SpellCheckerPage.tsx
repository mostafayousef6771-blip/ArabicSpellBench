import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  AlignLeft,
  AlignRight,
  Database,
  Eraser,
  Play,
  Sparkles,
} from 'lucide-react';

import {
  ALGORITHM_EXPLORER_DETAILS,
  getFriendlySystemStatus,
} from '../config/platform';
import { useApp } from '../context/AppContext';
import {
  ApiClientError,
  fetchSpellCheckAvailability,
  listDatasets,
  requestSpellCheck,
} from '../services/apiClient';
import type {
  AlgorithmId,
  ArabicNormalizationProfile,
  DatasetManifest,
  EditDistanceMetric,
  SpellCheckAvailabilityResponse,
  SpellCheckResponse,
} from '../types/api';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';
import { StatusIndicator } from '../components/ui/StatusIndicator';

const LINGUISTIC_SAMPLE_ARABIC = 'ادارة مستشفي الكتابه العربية';

interface SpellCheckerPageProps {
  embedded?: boolean;
  initialAlgorithm?: AlgorithmId;
}

export function SpellCheckerPage({
  embedded = false,
  initialAlgorithm,
}: SpellCheckerPageProps) {
  const {
    preferences,
    pushNotification,
    health,
    isLoadingDiagnostics,
    navigateTo,
  } = useApp();

  const [inputText, setInputText] = useState<string>('');
  const [textDirection, setTextDirection] = useState<'rtl' | 'ltr'>(
    preferences.defaultTextDirection,
  );
  const [selectedAlgorithm, setSelectedAlgorithm] = useState<AlgorithmId>(
    initialAlgorithm ?? 'bk_tree',
  );
  const [distanceMetric, setDistanceMetric] =
    useState<EditDistanceMetric>('levenshtein');
  const [maxEditDistance, setMaxEditDistance] = useState<number>(
    preferences.defaultMaxEditDistance,
  );
  const [prefixLength, setPrefixLength] = useState<number>(7);
  const [topK, setTopK] = useState<number>(5);
  const [normalization, setNormalization] =
    useState<ArabicNormalizationProfile>({
      unicode_normalization: 'NFC',
      normalize_alif: false,
      normalize_alif_maqsura: false,
      normalize_ta_marbuta: false,
      strip_diacritics: false,
      strip_tatweel: true,
      normalize_whitespace: true,
    });

  const [datasets, setDatasets] = useState<DatasetManifest[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>('');
  const [availability, setAvailability] =
    useState<SpellCheckAvailabilityResponse | null>(null);
  const [loadingSetup, setLoadingSetup] = useState<boolean>(true);

  const [validationError, setValidationError] = useState<string | null>(null);
  const [executionStatus, setExecutionStatus] = useState<
    'idle' | 'running' | 'error' | 'success'
  >('idle');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [result, setResult] = useState<SpellCheckResponse | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoadingSetup(true);
    Promise.allSettled([
      listDatasets(controller.signal),
      fetchSpellCheckAvailability(controller.signal),
    ])
      .then(([dsRes, availRes]) => {
        if (dsRes.status === 'fulfilled') {
          setDatasets(dsRes.value.datasets);
          if (dsRes.value.datasets.length > 0) {
            setSelectedDatasetId((prev) =>
              prev && dsRes.value.datasets.some((d) => d.dataset_id === prev)
                ? prev
                : dsRes.value.datasets[0].dataset_id,
            );
          }
        }
        if (availRes.status === 'fulfilled') {
          setAvailability(availRes.value);
        }
      })
      .finally(() => setLoadingSetup(false));

    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (initialAlgorithm) {
      setSelectedAlgorithm(initialAlgorithm);
    }
  }, [initialAlgorithm]);

  useEffect(() => {
    setTextDirection(preferences.defaultTextDirection);
  }, [preferences.defaultTextDirection]);

  const trimmedText = inputText.trim();
  const tokenCount = trimmedText ? trimmedText.split(/\s+/).length : 0;
  const charCount = inputText.length;

  const friendlyStatus = getFriendlySystemStatus({
    isLoading: isLoadingDiagnostics,
    backendReachable: Boolean(health),
    engineBuilt: Boolean(health?.cpp_engine_binary_present),
  });

  const isSelectedAlgorithmReady = Boolean(
    health?.cpp_engine_binary_present &&
      availability?.algorithms?.[selectedAlgorithm],
  );

  const selectedAlgorithmLabel =
    selectedAlgorithm === 'symspell'
      ? 'SymSpell'
      : selectedAlgorithm === 'trie_levenshtein'
        ? 'Trie + Levenshtein Automaton'
        : 'BK-Tree';

  const handleToggleNorm = (
    key: Exclude<keyof ArabicNormalizationProfile, 'unicode_normalization'>,
  ) => {
    setNormalization((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleRunCorrection = async () => {
    setValidationError(null);
    setErrorMessage(null);

    if (!trimmedText) {
      setValidationError(
        'Enter at least one Arabic or English word before running spell correction.',
      );
      return;
    }

    if (!selectedDatasetId) {
      setValidationError(
        'Select an uploaded Arabic corpus dataset to serve as the dictionary.',
      );
      return;
    }

    if (maxEditDistance < 0 || maxEditDistance > 4) {
      setValidationError('Maximum edit distance must be between 0 and 4.');
      return;
    }

    if (selectedAlgorithm === 'symspell' && (prefixLength < 1 || prefixLength > 64)) {
      setValidationError('SymSpell prefix length must be between 1 and 64.');
      return;
    }

    setExecutionStatus('running');
    setResult(null);

    try {
      const response = await requestSpellCheck({
        text: trimmedText,
        algorithm: selectedAlgorithm,
        dataset_id: selectedDatasetId,
        max_edit_distance: maxEditDistance,
        prefix_length: selectedAlgorithm === 'symspell' ? prefixLength : undefined,
        distance_metric: distanceMetric,
        top_k: topK,
        normalization_profile: normalization,
      });
      setResult(response);
      setExecutionStatus('success');
    } catch (err) {
      setExecutionStatus('error');
      if (err instanceof ApiClientError) {
        setErrorMessage(err.message);
        pushNotification({
          title: 'Spell Check Execution Error',
          message: err.message,
          tone: 'warning',
        });
      } else {
        setErrorMessage(
          'Unable to reach FastAPI /api/v1/spellcheck service. No simulated suggestions were generated.',
        );
      }
    }
  };

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          title="Arabic Spell Checker Workspace"
          description="Execute approximate spelling correction in C++17 across BK-Tree, SymSpell, and Trie + Levenshtein Automaton against your uploaded Arabic corpora."
          status={
            <StatusIndicator
              tone={
                executionStatus === 'running'
                  ? 'pending'
                  : executionStatus === 'success'
                    ? 'nominal'
                    : executionStatus === 'error'
                      ? 'warning'
                      : isSelectedAlgorithmReady
                        ? 'nominal'
                        : friendlyStatus.tone
              }
              label={
                executionStatus === 'running'
                  ? 'Running Spell Check'
                  : executionStatus === 'success'
                    ? 'Completed'
                    : executionStatus === 'error'
                      ? 'Execution Error'
                      : isSelectedAlgorithmReady
                        ? `${selectedAlgorithmLabel} Ready`
                        : friendlyStatus.shortLabel
              }
            />
          }
        />
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="space-y-6 xl:col-span-7">
          <Panel
            title="Input Text & Target Dictionary"
            subtitle="Supports UTF-8 Arabic script, diacritics, and mixed Arabic/English tokens"
            action={
              <div className="flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]">
                <button
                  type="button"
                  onClick={() => setTextDirection('rtl')}
                  className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    textDirection === 'rtl'
                      ? 'bg-white text-slate-900 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
                  }`}
                >
                  <AlignRight className="h-3.5 w-3.5" aria-hidden="true" />
                  RTL
                </button>
                <button
                  type="button"
                  onClick={() => setTextDirection('ltr')}
                  className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    textDirection === 'ltr'
                      ? 'bg-white text-slate-900 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
                  }`}
                >
                  <AlignLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  LTR
                </button>
              </div>
            }
          >
            <div className="space-y-3.5">
              <div>
                <label
                  htmlFor="spellcheck-dataset-select"
                  className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Corpus Dictionary Source
                </label>
                {datasets.length > 0 ? (
                  <select
                    id="spellcheck-dataset-select"
                    value={selectedDatasetId}
                    onChange={(e) => {
                      setSelectedDatasetId(e.target.value);
                      if (validationError) setValidationError(null);
                    }}
                    className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
                  >
                    {datasets.map((ds) => (
                      <option key={ds.dataset_id} value={ds.dataset_id}>
                        {ds.dataset_name} ({ds.unique_words.toLocaleString()} unique words · {ds.dataset_id})
                      </option>
                    ))}
                  </select>
                ) : (
                  <div className="flex flex-col gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs sm:flex-row sm:items-center sm:justify-between dark:border-slate-800 dark:bg-[#0B1120]">
                    <span className="text-slate-600 dark:text-slate-400">
                      {loadingSetup
                        ? 'Checking registered corpora...'
                        : 'No processed corpus uploaded yet. Upload a real dictionary in Dataset Management.'}
                    </span>
                    <Button
                      variant="secondary"
                      onClick={() => navigateTo('datasets')}
                    >
                      <Database className="h-3.5 w-3.5" aria-hidden="true" />
                      Upload Corpus
                    </Button>
                  </div>
                )}
              </div>

              <div>
                <label htmlFor="arabic-spell-input" className="sr-only">
                  Arabic or English input text for spelling correction
                </label>
                <textarea
                  id="arabic-spell-input"
                  dir={textDirection}
                  lang={textDirection === 'rtl' ? 'ar' : 'en'}
                  rows={5}
                  value={inputText}
                  onChange={(e) => {
                    setInputText(e.target.value);
                    if (validationError) setValidationError(null);
                  }}
                  placeholder={
                    textDirection === 'rtl'
                      ? 'أدخل الكلمات العربية أو الإنجليزية هنا لاختبار البحث عبر BK-Tree أو SymSpell أو Trie...'
                      : 'Enter Arabic or English words to query the C++17 BK-Tree, SymSpell, or Trie + Automaton index...'
                  }
                  className="w-full resize-y rounded-lg border border-slate-300 bg-slate-50 p-4 font-arabic text-base leading-loose text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20 dark:border-slate-700/90 dark:bg-[#070B14] dark:text-slate-100 dark:focus:border-cyan-400 dark:focus:ring-cyan-400/20"
                />
              </div>

              {validationError && (
                <p
                  role="alert"
                  className="flex items-center gap-2 text-xs font-medium text-rose-600 dark:text-rose-400"
                >
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>{validationError}</span>
                </p>
              )}

              <div className="flex flex-col gap-3 pt-1 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-center gap-3 font-mono text-xs text-slate-500 tabular-nums dark:text-slate-400">
                  <span>{tokenCount} tokens</span>
                  <span aria-hidden="true">·</span>
                  <span>{charCount} chars</span>
                  <span aria-hidden="true">·</span>
                  <span>UTF-8</span>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setInputText(LINGUISTIC_SAMPLE_ARABIC);
                      setTextDirection('rtl');
                      setValidationError(null);
                    }}
                  >
                    Insert Arabic Sample
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setInputText('');
                      setResult(null);
                      setErrorMessage(null);
                      setExecutionStatus('idle');
                    }}
                    disabled={!inputText}
                  >
                    <Eraser className="h-3.5 w-3.5" aria-hidden="true" />
                    Clear
                  </Button>
                  <Button
                    variant="primary"
                    onClick={() => void handleRunCorrection()}
                    disabled={executionStatus === 'running'}
                  >
                    <Play className="h-3.5 w-3.5" aria-hidden="true" />
                    {executionStatus === 'running'
                      ? 'Searching...'
                      : 'Run Correction'}
                  </Button>
                </div>
              </div>
            </div>
          </Panel>

          <Panel
            title="Candidate Suggestions & Index Telemetry"
            subtitle="Deterministic ranked matches from the C++17 engine"
            action={
              <span className="font-mono text-xs text-slate-500 tabular-nums dark:text-slate-400">
                d ≤ {maxEditDistance} · top-{topK}
              </span>
            }
          >
            {executionStatus === 'error' && errorMessage ? (
              <div className="rounded-lg border border-amber-300/70 bg-amber-50/70 p-4 dark:border-amber-500/30 dark:bg-amber-500/10">
                <div className="flex items-start gap-3">
                  <AlertTriangle
                    className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400"
                    aria-hidden="true"
                  />
                  <div className="space-y-1.5">
                    <p className="text-xs font-semibold text-amber-900 dark:text-amber-200">
                      Correction Execution Error
                    </p>
                    <p className="text-xs leading-relaxed text-amber-800 dark:text-amber-300/90">
                      {errorMessage}
                    </p>
                  </div>
                </div>
              </div>
            ) : result ? (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2.5 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs sm:grid-cols-4 dark:border-slate-800 dark:bg-[#0B1120]">
                  {result.algorithm === 'symspell' ? (
                    <>
                      <div>
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">
                          Delete Keys / P={result.index_statistics.prefix_length}
                        </p>
                        <p className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                          {result.index_statistics.delete_key_count.toLocaleString()}
                        </p>
                      </div>
                      <div>
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">
                          Associations / Max Bucket
                        </p>
                        <p className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                          {result.index_statistics.delete_association_count.toLocaleString()} /{' '}
                          {result.index_statistics.max_bucket_size.toLocaleString()}
                        </p>
                      </div>
                    </>
                  ) : result.algorithm === 'trie_levenshtein' ? (
                    <>
                      <div>
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">
                          Trie Nodes / Terminals
                        </p>
                        <p className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                          {result.index_statistics.node_count.toLocaleString()} /{' '}
                          {result.index_statistics.terminal_node_count.toLocaleString()}
                        </p>
                      </div>
                      <div>
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">
                          Max Depth / Edges
                        </p>
                        <p className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                          {result.index_statistics.tree_depth} /{' '}
                          {result.index_statistics.edge_count.toLocaleString()}
                        </p>
                      </div>
                    </>
                  ) : (
                    <>
                      <div>
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">
                          Index Nodes
                        </p>
                        <p className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                          {result.index_statistics.node_count.toLocaleString()}
                        </p>
                      </div>
                      <div>
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">
                          Tree Depth / Edges
                        </p>
                        <p className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                          {result.index_statistics.tree_depth} /{' '}
                          {result.index_statistics.edge_count.toLocaleString()}
                        </p>
                      </div>
                    </>
                  )}
                  <div>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      Est. Memory
                    </p>
                    <p className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                      {(result.index_statistics.memory_usage_bytes / 1024).toFixed(1)} KB
                    </p>
                  </div>
                  <div>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      Build / Query Time
                    </p>
                    <p className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                      {result.index_statistics.build_duration_ms.toFixed(2)} /{' '}
                      {result.elapsed_ms.toFixed(3)} ms
                    </p>
                  </div>
                </div>

                {result.suggestions.map((entry, idx) => (
                  <div
                    key={`${entry.token}-${idx}`}
                    className="rounded-lg border border-slate-200 p-3.5 dark:border-slate-800"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p
                        dir="auto"
                        className="font-arabic text-sm font-semibold text-slate-900 dark:text-slate-100"
                      >
                        {entry.token}
                        {entry.normalized_token !== entry.token && (
                          <span className="ml-2 font-mono text-[11px] font-normal text-slate-500 dark:text-slate-400">
                            (norm: {entry.normalized_token})
                          </span>
                        )}
                      </p>
                      <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-slate-500 tabular-nums dark:text-slate-400">
                        {result.algorithm === 'trie_levenshtein' && (
                          <span>
                            states={entry.states_visited.toLocaleString()} · trans={entry.transitions_evaluated.toLocaleString()} · pruned={entry.branches_pruned.toLocaleString()}
                          </span>
                        )}
                        <span>{entry.elapsed_ms.toFixed(3)} ms</span>
                      </div>
                    </div>

                    {entry.candidates.length > 0 ? (
                      <div className="mt-2.5 space-y-1.5">
                        {entry.candidates.map((cand) => (
                          <div
                            key={`${cand.term}-${cand.edit_distance}`}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-slate-50 px-2.5 py-1.5 text-xs dark:bg-[#0B1120]"
                          >
                            <span dir="auto" className="font-arabic font-medium">
                              {cand.term}
                            </span>
                            <div className="flex items-center gap-3 font-mono text-[11px] tabular-nums text-slate-500 dark:text-slate-400">
                              <span>d={cand.edit_distance}</span>
                              <span>sim={cand.similarity_score.toFixed(3)}</span>
                              {cand.frequency !== null &&
                                cand.frequency !== undefined && (
                                  <span className="text-cyan-700 dark:text-cyan-300">
                                    freq={cand.frequency.toLocaleString()}
                                  </span>
                                )}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                        No corpus terms matched within d ≤ {maxEditDistance}.
                      </p>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState
                icon={<Sparkles className="h-5 w-5" />}
                title="Awaiting Correction Execution"
                description="Select an uploaded corpus and search parameters (BK-Tree, SymSpell, or Trie + Automaton), enter Arabic or English text, and run correction to execute the C++17 engine."
                hint="Deterministic ranking: edit distance → available frequency → lexicographical order"
              />
            )}
          </Panel>
        </div>

        <div className="space-y-6 xl:col-span-5">
          <Panel
            title="Algorithm & Search Constraints"
            subtitle="Configure index traversal metric and radius"
          >
            <div className="space-y-4">
              <div>
                <label className="mb-2 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Target Algorithm
                </label>
                <div className="space-y-2">
                  {ALGORITHM_EXPLORER_DETAILS.map((alg) => {
                    const active = selectedAlgorithm === alg.id;
                    const ready = Boolean(
                      health?.cpp_engine_binary_present &&
                        availability?.algorithms?.[alg.id],
                    );
                    return (
                      <button
                        key={alg.id}
                        type="button"
                        onClick={() => setSelectedAlgorithm(alg.id)}
                        className={`flex w-full items-center justify-between rounded-lg border px-3.5 py-2.5 text-left text-xs transition-colors ${
                          active
                            ? 'border-blue-500 bg-blue-50 text-blue-800 dark:border-cyan-400/60 dark:bg-blue-500/15 dark:text-cyan-200'
                            : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-300 dark:hover:border-slate-700'
                        }`}
                      >
                        <div>
                          <span className="font-semibold">{alg.shortName}</span>
                          <span className="ml-2 font-mono text-[10px] opacity-75">
                            {ready ? 'ready' : 'unavailable'}
                          </span>
                        </div>
                        <span className="font-mono text-[11px] opacity-80">
                          {alg.id}
                        </span>
                      </button>
                    );
                  })}
                </div>
                {!isSelectedAlgorithmReady && (
                  <p className="mt-2 text-[11px] text-amber-700 dark:text-amber-300">
                    {friendlyStatus.message}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="metric-select"
                  className="mb-2 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Edit Distance Metric
                </label>
                <select
                  id="metric-select"
                  value={distanceMetric}
                  onChange={(e) =>
                    setDistanceMetric(e.target.value as EditDistanceMetric)
                  }
                  className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
                >
                  <option value="levenshtein">Levenshtein (Standard DP)</option>
                  <option value="damerau_levenshtein">
                    Damerau-Levenshtein (Lowrance-Wagner)
                  </option>
                </select>
                {(selectedAlgorithm === 'symspell' ||
                  selectedAlgorithm === 'trie_levenshtein') &&
                  distanceMetric === 'damerau_levenshtein' && (
                    <p className="mt-2 rounded-md border border-amber-300/70 bg-amber-50/70 px-2.5 py-1.5 text-[11px] text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
                      {selectedAlgorithm === 'symspell'
                        ? 'SymSpell supports Levenshtein distance only; running with Damerau-Levenshtein returns an explicit HTTP 422 UNSUPPORTED_METRIC error.'
                        : 'Trie + Levenshtein Automaton supports Levenshtein distance only; running with Damerau-Levenshtein returns an explicit HTTP 422 UNSUPPORTED_METRIC error.'}
                    </p>
                  )}
              </div>

              {selectedAlgorithm === 'symspell' && (
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <label
                      htmlFor="prefix-length-input"
                      className="text-xs font-semibold text-slate-700 dark:text-slate-300"
                    >
                      SymSpell Prefix Length (P)
                    </label>
                    <span className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
                      code points (1–64)
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <input
                      id="prefix-length-input"
                      type="number"
                      min={1}
                      max={64}
                      value={prefixLength}
                      onChange={(e) => {
                        const val = Number(e.target.value);
                        if (Number.isFinite(val)) {
                          setPrefixLength(Math.max(1, Math.min(64, Math.trunc(val))));
                        }
                      }}
                      className="min-h-[40px] w-24 rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
                    />
                    <div className="grid flex-1 grid-cols-3 gap-1.5">
                      {[5, 7, 12].map((p) => (
                        <button
                          key={p}
                          type="button"
                          onClick={() => setPrefixLength(p)}
                          className={`min-h-[40px] rounded-lg border font-mono text-xs font-semibold tabular-nums transition-colors ${
                            prefixLength === p
                              ? 'border-blue-600 bg-blue-600 text-white dark:border-cyan-400 dark:bg-cyan-500 dark:text-slate-950'
                              : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-300'
                          }`}
                        >
                          P={p}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-2 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                    Max Edit Distance (k)
                  </label>
                  <div className="grid grid-cols-4 gap-1.5">
                    {[0, 1, 2, 3].map((k) => (
                      <button
                        key={k}
                        type="button"
                        onClick={() => setMaxEditDistance(k)}
                        className={`min-h-[40px] rounded-lg border font-mono text-xs font-semibold tabular-nums transition-colors ${
                          maxEditDistance === k
                            ? 'border-blue-600 bg-blue-600 text-white dark:border-cyan-400 dark:bg-cyan-500 dark:text-slate-950'
                            : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-300'
                        }`}
                      >
                        d≤{k}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="top-k-select"
                    className="mb-2 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                  >
                    Top-K Candidates
                  </label>
                  <select
                    id="top-k-select"
                    value={topK}
                    onChange={(e) => setTopK(Number(e.target.value))}
                    className="min-h-[40px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-100"
                  >
                    {[1, 3, 5, 10, 20].map((val) => (
                      <option key={val} value={val}>
                        Top {val}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </div>
          </Panel>

          <Panel
            title="Arabic Normalization Profile"
            subtitle="Shared TextNormalizer configuration applied in C++17"
          >
            <div className="space-y-2.5">
              {(
                [
                  ['normalize_alif', 'Normalize Alif (أ, إ, آ, ٱ → ا)'],
                  ['normalize_alif_maqsura', 'Normalize Alif Maqsura (ى → ي)'],
                  ['normalize_ta_marbuta', 'Normalize Ta Marbuta (ة → ه)'],
                  ['strip_diacritics', 'Strip Tashkeel Diacritics'],
                  ['strip_tatweel', 'Strip Tatweel (ـ)'],
                  ['normalize_whitespace', 'Normalize Whitespace'],
                ] as const
              ).map(([key, label]) => (
                <label
                  key={key}
                  className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-200 px-3 py-2.5 text-xs hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-[#0B1120]"
                >
                  <span className="text-slate-700 dark:text-slate-300">
                    {label}
                  </span>
                  <input
                    type="checkbox"
                    checked={Boolean(normalization[key])}
                    onChange={() => handleToggleNorm(key)}
                    className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-cyan-500"
                  />
                </label>
              ))}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
