import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
} from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Download,
  FileCode2,
  FlaskConical,
  History,
  RefreshCw,
  Scissors,
  SlidersHorizontal,
  Upload,
} from 'lucide-react';

import { useApp } from '../context/AppContext';
import {
  ApiClientError,
  generateDatasetErrors,
  getDatasetDetail,
  getDatasetDownloadUrl,
  listDatasets,
  processDataset,
  splitDataset,
  uploadDatasetWithProgress,
} from '../services/apiClient';
import type {
  ArabicNormalizationProfile,
  DatasetDetailResponse,
  DatasetManifest,
  SyntheticErrorOperation,
} from '../types/api';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { MetricReadout } from '../components/ui/MetricReadout';
import { PageHeader } from '../components/ui/PageHeader';
import { Panel } from '../components/ui/Panel';
import { StatusIndicator } from '../components/ui/StatusIndicator';

type WorkspaceTab =
  | 'statistics'
  | 'processing'
  | 'errors'
  | 'splitting'
  | 'manifest';

const DEFAULT_NORM_PROFILE: ArabicNormalizationProfile = {
  unicode_normalization: 'NFC',
  normalize_alif: false,
  normalize_alif_maqsura: false,
  normalize_ta_marbuta: false,
  strip_diacritics: false,
  strip_tatweel: true,
  normalize_whitespace: true,
};

export function DatasetsPage() {
  const { pushNotification, refreshDiagnostics } = useApp();
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Registry state
  const [datasets, setDatasets] = useState<DatasetManifest[]>([]);
  const [isLoadingList, setIsLoadingList] = useState<boolean>(true);
  const [listError, setListError] = useState<string | null>(null);

  // Active selected dataset detail
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<DatasetDetailResponse | null>(null);
  const [isLoadingDetail, setIsLoadingDetail] = useState<boolean>(false);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('statistics');

  // Upload form state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState('');
  const [sourceName, setSourceName] = useState('');
  const [sourceUrl, setSourceUrl] = useState('');
  const [licenseInfo, setLicenseInfo] = useState('');
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [isUploading, setIsUploading] = useState<boolean>(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);

  // Processing / normalization state
  const [normProfile, setNormProfile] =
    useState<ArabicNormalizationProfile>(DEFAULT_NORM_PROFILE);
  const [dedupNormalized, setDedupNormalized] = useState<boolean>(false);
  const [isProcessing, setIsProcessing] = useState<boolean>(false);

  // Synthetic error generation state
  const [errorRate, setErrorRate] = useState<number>(0.25);
  const [maxErrorsPerWord, setMaxErrorsPerWord] = useState<number>(1);
  const [errorOps, setErrorOps] = useState<SyntheticErrorOperation[]>([
    'insertion',
    'deletion',
    'substitution',
    'transposition',
  ]);
  const [errorSeed, setErrorSeed] = useState<number>(42);
  const [isGeneratingErrors, setIsGeneratingErrors] = useState<boolean>(false);

  // Splitting state
  const [trainRatio, setTrainRatio] = useState<number>(0.7);
  const [valRatio, setValRatio] = useState<number>(0.15);
  const [testRatio, setTestRatio] = useState<number>(0.15);
  const [splitSeed, setSplitSeed] = useState<number>(42);
  const [isSplitting, setIsSplitting] = useState<boolean>(false);

  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const fetchDatasets = useCallback(async (signal?: AbortSignal) => {
    setIsLoadingList(true);
    setListError(null);
    try {
      const res = await listDatasets(signal);
      setDatasets(res.datasets);
      setSelectedId((prev) => {
        if (prev && res.datasets.some((d) => d.dataset_id === prev)) {
          return prev;
        }
        return res.datasets[0]?.dataset_id ?? null;
      });
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return;
      setDatasets([]);
      setListError(
        err instanceof ApiClientError
          ? err.message
          : 'Unable to fetch datasets from backend.',
      );
    } finally {
      setIsLoadingList(false);
    }
  }, []);

  const fetchSelectedDetail = useCallback(
    async (datasetId: string, signal?: AbortSignal) => {
      setIsLoadingDetail(true);
      setActionError(null);
      try {
        const res = await getDatasetDetail(datasetId, signal);
        setDetail(res);
        setNormProfile(res.manifest.processing_config);
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setDetail(null);
        setActionError(
          err instanceof ApiClientError
            ? err.message
            : 'Unable to load dataset detail.',
        );
      } finally {
        setIsLoadingDetail(false);
      }
    },
    [],
  );

  useEffect(() => {
    const controller = new AbortController();
    void fetchDatasets(controller.signal);
    return () => controller.abort();
  }, [fetchDatasets]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    const controller = new AbortController();
    void fetchSelectedDetail(selectedId, controller.signal);
    return () => controller.abort();
  }, [selectedId, fetchSelectedDetail]);

  const handleFilePicked = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    setUploadError(null);
    setUploadSuccess(null);
    setSelectedFile(file);
    if (file && !datasetName.trim()) {
      setDatasetName(file.name.replace(/\.[^.]+$/, ''));
    }
  };

  const handleUpload = async () => {
    setUploadError(null);
    setUploadSuccess(null);

    if (!selectedFile) {
      setUploadError('Choose a UTF-8 .txt, .csv, .tsv, .json, or .jsonl file first.');
      return;
    }
    if (!datasetName.trim()) {
      setUploadError('Dataset name is required.');
      return;
    }

    setIsUploading(true);
    setUploadProgress(0);
    try {
      const created = await uploadDatasetWithProgress({
        file: selectedFile,
        datasetName: datasetName.trim(),
        sourceName,
        sourceUrl,
        licenseInfo,
        normalizationProfile: DEFAULT_NORM_PROFILE,
        onProgress: setUploadProgress,
      });
      setUploadSuccess(
        `Uploaded "${created.manifest.dataset_name}" (${created.manifest.valid_records.toLocaleString()} valid records, SHA-256 ${created.manifest.original_file_hash.slice(0, 12)}...).`,
      );
      pushNotification({
        title: 'Dataset Ingested',
        message: `Persisted ${created.manifest.dataset_id} (${created.manifest.unique_words} unique words).`,
        tone: 'success',
      });
      setSelectedFile(null);
      setDatasetName('');
      setSourceName('');
      setSourceUrl('');
      setLicenseInfo('');
      if (fileInputRef.current) fileInputRef.current.value = '';
      await fetchDatasets();
      setSelectedId(created.manifest.dataset_id);
      setDetail(created);
      void refreshDiagnostics();
    } catch (err) {
      setUploadError(
        err instanceof ApiClientError
          ? err.message
          : 'Dataset upload failed.',
      );
    } finally {
      setIsUploading(false);
    }
  };

  const handleProcess = async () => {
    if (!selectedId) return;
    setIsProcessing(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      const updated = await processDataset(selectedId, {
        normalization_profile: normProfile,
        deduplicate_by_normalized: dedupNormalized,
      });
      setDetail(updated);
      setActionSuccess(
        `Reprocessed dataset (${updated.manifest.valid_records.toLocaleString()} valid records, ${updated.manifest.unique_words.toLocaleString()} unique words).`,
      );
      await fetchDatasets();
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : 'Processing failed.',
      );
    } finally {
      setIsProcessing(false);
    }
  };

  const handleGenerateErrors = async () => {
    if (!selectedId) return;
    if (errorOps.length === 0) {
      setActionError('Select at least one synthetic error operation.');
      return;
    }
    setIsGeneratingErrors(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      const summary = await generateDatasetErrors(selectedId, {
        error_rate: errorRate,
        max_errors_per_word: maxErrorsPerWord,
        operations: errorOps,
        random_seed: errorSeed,
      });
      setActionSuccess(
        `Generated ${summary.total_pairs_generated.toLocaleString()} synthetic evaluation error pairs (seed=${summary.random_seed}).`,
      );
      await fetchSelectedDetail(selectedId);
    } catch (err) {
      setActionError(
        err instanceof ApiClientError
          ? err.message
          : 'Synthetic error generation failed.',
      );
    } finally {
      setIsGeneratingErrors(false);
    }
  };

  const handleSplit = async () => {
    if (!selectedId) return;
    const sum = trainRatio + valRatio + testRatio;
    if (Math.abs(sum - 1.0) > 0.001) {
      setActionError(
        `Split ratios must sum to 1.00 (currently ${sum.toFixed(2)}).`,
      );
      return;
    }
    setIsSplitting(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      const splitRes = await splitDataset(selectedId, {
        train_ratio: trainRatio,
        validation_ratio: valRatio,
        test_ratio: testRatio,
        random_seed: splitSeed,
      });
      setActionSuccess(
        `Created reproducible splits: train=${splitRes.train_count}, val=${splitRes.validation_count}, test=${splitRes.test_count} (zero leakage: ${splitRes.duplicate_leakage_verified_zero ? 'verified' : 'failed'}).`,
      );
      await fetchSelectedDetail(selectedId);
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : 'Splitting failed.',
      );
    } finally {
      setIsSplitting(false);
    }
  };

  const toggleErrorOp = (op: SyntheticErrorOperation) => {
    setErrorOps((prev) =>
      prev.includes(op) ? prev.filter((item) => item !== op) : [...prev, op],
    );
  };

  const stats = detail?.statistics;
  const manifest = detail?.manifest;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dataset Management"
        description="Upload, validate, clean, normalize, split, and inspect real UTF-8 Arabic corpora. Every displayed metric is calculated directly from persisted backend records."
        status={
          <StatusIndicator
            tone={
              listError
                ? 'offline'
                : datasets.length > 0
                  ? 'nominal'
                  : 'pending'
            }
            label={
              listError
                ? 'Backend Unavailable'
                : `${datasets.length} Registered Datasets`
            }
          />
        }
        actions={
          <Button
            variant="secondary"
            onClick={() => void fetchDatasets()}
            disabled={isLoadingList}
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${isLoadingList ? 'animate-spin' : ''}`}
              aria-hidden="true"
            />
            Refresh Registry
          </Button>
        }
      />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <Panel
          title="Upload Arabic Corpus"
          subtitle="Supports UTF-8 (with or without BOM) .txt, .csv, .tsv, .json, and .jsonl"
          className="xl:col-span-5"
        >
          <div className="space-y-3.5">
            <input
              ref={fileInputRef}
              type="file"
              accept=".txt,.csv,.tsv,.json,.jsonl"
              onChange={handleFilePicked}
              className="hidden"
            />

            <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-5 text-center dark:border-slate-700 dark:bg-[#0B1120]">
              <Upload
                className="h-5 w-5 text-blue-600 dark:text-cyan-400"
                aria-hidden="true"
              />
              <p className="mt-2 text-xs font-semibold text-slate-900 dark:text-slate-100">
                {selectedFile ? selectedFile.name : 'Select Dataset File'}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-500 dark:text-slate-400">
                {selectedFile
                  ? `${(selectedFile.size / 1024).toFixed(2)} KB`
                  : 'Original file is preserved immutably in dataset/raw/'}
              </p>
              <Button
                variant="secondary"
                className="mt-3"
                onClick={() => fileInputRef.current?.click()}
                disabled={isUploading}
              >
                Choose File
              </Button>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label
                  htmlFor="ds-name"
                  className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Dataset Name *
                </label>
                <input
                  id="ds-name"
                  type="text"
                  value={datasetName}
                  onChange={(e) => setDatasetName(e.target.value)}
                  placeholder="e.g. Arabic Modern Standard Lexicon"
                  className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>

              <div>
                <label
                  htmlFor="ds-source"
                  className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Source Name (Optional)
                </label>
                <input
                  id="ds-source"
                  type="text"
                  value={sourceName}
                  onChange={(e) => setSourceName(e.target.value)}
                  placeholder="Optional provenance"
                  className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>

              <div>
                <label
                  htmlFor="ds-license"
                  className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  License (Optional)
                </label>
                <input
                  id="ds-license"
                  type="text"
                  value={licenseInfo}
                  onChange={(e) => setLicenseInfo(e.target.value)}
                  placeholder="e.g. CC-BY-4.0"
                  className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>

              <div className="sm:col-span-2">
                <label
                  htmlFor="ds-url"
                  className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                >
                  Source URL (Optional)
                </label>
                <input
                  id="ds-url"
                  type="url"
                  value={sourceUrl}
                  onChange={(e) => setSourceUrl(e.target.value)}
                  placeholder="https://..."
                  className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-800 dark:bg-[#070B14] dark:text-slate-100"
                />
              </div>
            </div>

            {isUploading && (
              <div className="space-y-1.5">
                <div className="flex justify-between font-mono text-[11px] text-slate-600 tabular-nums dark:text-slate-400">
                  <span>Uploading & Validating...</span>
                  <span>{uploadProgress}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                  <div
                    className="h-full bg-blue-600 transition-all duration-150 dark:bg-cyan-400"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              </div>
            )}

            {uploadError && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-lg border border-rose-300 bg-rose-50 p-3 text-xs text-rose-800 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-200"
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{uploadError}</span>
              </div>
            )}

            {uploadSuccess && (
              <div className="flex items-start gap-2 rounded-lg border border-cyan-300 bg-cyan-50 p-3 text-xs text-cyan-900 dark:border-cyan-500/30 dark:bg-cyan-500/10 dark:text-cyan-200">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{uploadSuccess}</span>
              </div>
            )}

            <Button
              variant="primary"
              className="w-full"
              onClick={() => void handleUpload()}
              disabled={isUploading}
            >
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              {isUploading ? 'Ingesting Dataset...' : 'Upload & Ingest Dataset'}
            </Button>
          </div>
        </Panel>

        <Panel
          title="Registered Datasets"
          subtitle="Persisted corpora with SHA-256 provenance in dataset/manifests/"
          className="xl:col-span-7"
          noPadding
        >
          {listError ? (
            <div className="p-5">
              <EmptyState
                icon={<Database className="h-5 w-5" />}
                title="FastAPI Dataset Service Standby"
                description={listError}
                hint="uvicorn backend.app.main:app --reload --port 8000"
              />
            </div>
          ) : datasets.length === 0 ? (
            <div className="p-5">
              <EmptyState
                icon={<Database className="h-5 w-5" />}
                title="No Datasets Uploaded Yet"
                description="Upload an Arabic UTF-8 .txt, .csv, .tsv, .json, or .jsonl file on the left to compute real statistics, normalization, synthetic evaluation errors, and splits."
                hint="dataset/manifests/ · 0 registered corpora"
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[600px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                    <th className="px-4 py-3 font-semibold">Dataset</th>
                    <th className="px-4 py-3 font-semibold">Format</th>
                    <th className="px-4 py-3 text-right font-semibold">Valid</th>
                    <th className="px-4 py-3 text-right font-semibold">Unique</th>
                    <th className="px-4 py-3 text-right font-semibold">Invalid</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800/80">
                  {datasets.map((ds) => {
                    const isSelected = ds.dataset_id === selectedId;
                    return (
                      <tr
                        key={ds.dataset_id}
                        onClick={() => setSelectedId(ds.dataset_id)}
                        className={`cursor-pointer transition-colors ${
                          isSelected
                            ? 'bg-blue-50/70 dark:bg-blue-500/10'
                            : 'hover:bg-slate-50 dark:hover:bg-[#141F33]'
                        }`}
                      >
                        <td className="px-4 py-3">
                          <p className="font-semibold text-slate-900 dark:text-slate-100">
                            {ds.dataset_name}
                          </p>
                          <p className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
                            {ds.dataset_id}
                          </p>
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] text-slate-600 dark:text-slate-300">
                          {ds.original_filename.split('.').pop()?.toUpperCase()}
                        </td>
                        <td className="px-4 py-3 text-right font-mono tabular-nums text-slate-900 dark:text-slate-100">
                          {ds.valid_records.toLocaleString()}
                        </td>
                        <td className="px-4 py-3 text-right font-mono tabular-nums text-cyan-700 dark:text-cyan-400">
                          {ds.unique_words.toLocaleString()}
                        </td>
                        <td className="px-4 py-3 text-right font-mono tabular-nums text-slate-600 dark:text-slate-400">
                          {ds.invalid_records.toLocaleString()}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </div>

      {detail && manifest && stats && (
        <div className="space-y-6">
          <div className="flex flex-col gap-3 border-t border-slate-200 pt-6 sm:flex-row sm:items-center sm:justify-between dark:border-slate-800">
            <div>
              <h2 className="text-lg font-bold tracking-tight text-slate-900 dark:text-slate-50">
                {manifest.dataset_name}
              </h2>
              <p className="font-mono text-xs text-slate-500 dark:text-slate-400">
                {manifest.dataset_id} · {manifest.original_filename} · SHA-256{' '}
                {manifest.original_file_hash.slice(0, 16)}...
              </p>
            </div>

            <div className="flex flex-wrap gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-[#0B1120]">
              {(
                [
                  ['statistics', 'Statistics & Cleaning'],
                  ['processing', 'Normalization'],
                  ['errors', 'Synthetic Errors'],
                  ['splitting', 'Splits'],
                  ['manifest', 'Manifest & Downloads'],
                ] as const
              ).map(([tabId, label]) => (
                <button
                  key={tabId}
                  type="button"
                  onClick={() => setActiveTab(tabId)}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                    activeTab === tabId
                      ? 'bg-white text-slate-900 shadow-xs dark:bg-[#101827] dark:text-cyan-300'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {actionError && (
            <div
              role="alert"
              className="flex items-center gap-2 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-xs text-rose-800 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-200"
            >
              <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{actionError}</span>
            </div>
          )}

          {actionSuccess && (
            <div className="flex items-center gap-2 rounded-xl border border-cyan-300 bg-cyan-50 px-4 py-3 text-xs text-cyan-900 dark:border-cyan-500/30 dark:bg-cyan-500/10 dark:text-cyan-200">
              <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{actionSuccess}</span>
            </div>
          )}

          {isLoadingDetail ? (
            <div className="h-48 animate-pulse rounded-xl border border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-[#101827]" />
          ) : (
            <>
              {activeTab === 'statistics' && (
                <div className="space-y-6">
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                    <MetricReadout
                      label="Total Records"
                      value={stats.total_records.toLocaleString()}
                      caption={`${manifest.valid_records.toLocaleString()} valid · ${stats.invalid_records.toLocaleString()} invalid`}
                    />
                    <MetricReadout
                      label="Unique Words"
                      value={stats.unique_words.toLocaleString()}
                      caption={`${stats.duplicate_records.toLocaleString()} duplicates detected`}
                    />
                    <MetricReadout
                      label="Arabic Word Count"
                      value={stats.arabic_word_count.toLocaleString()}
                      caption={`Avg length ${stats.avg_word_length} chars`}
                    />
                    <MetricReadout
                      label="Word Length Bounds"
                      value={`${stats.min_word_length} – ${stats.max_word_length}`}
                      unit="chars"
                      caption={
                        stats.has_frequency_data
                          ? 'Frequency metadata present'
                          : 'Frequency not provided in source'
                      }
                    />
                  </div>

                  <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                    <Panel
                      title="Sample Original vs. Normalized Words"
                      subtitle="First 15 persisted processed records"
                      noPadding
                    >
                      <div className="overflow-x-auto">
                        <table className="w-full border-collapse text-left text-xs">
                          <thead>
                            <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                              <th className="px-4 py-2.5 font-semibold">
                                Original Word
                              </th>
                              <th className="px-4 py-2.5 font-semibold">
                                Normalized Word
                              </th>
                              <th className="px-4 py-2.5 text-right font-semibold">
                                Frequency
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-200 dark:divide-slate-800/80">
                            {detail.sample_records.slice(0, 15).map((rec, idx) => (
                              <tr key={`${rec.word}-${idx}`}>
                                <td
                                  dir="rtl"
                                  lang="ar"
                                  className="px-4 py-2 font-arabic text-sm text-slate-900 dark:text-slate-100"
                                >
                                  {rec.word}
                                </td>
                                <td
                                  dir="rtl"
                                  lang="ar"
                                  className="px-4 py-2 font-arabic text-sm text-cyan-700 dark:text-cyan-300"
                                >
                                  {rec.normalized_word}
                                </td>
                                <td className="px-4 py-2 text-right font-mono tabular-nums text-slate-600 dark:text-slate-400">
                                  {rec.frequency !== null
                                    ? rec.frequency.toLocaleString()
                                    : '—'}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </Panel>

                    <Panel
                      title="Cleaning & Frequency Report"
                      subtitle="Calculated directly from raw ingestion validation"
                    >
                      <div className="space-y-4 text-xs">
                        <dl className="grid grid-cols-2 gap-3">
                          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
                            <dt className="text-slate-500 dark:text-slate-400">
                              UTF-8 BOM Detected
                            </dt>
                            <dd className="mt-1 font-mono font-semibold text-slate-900 dark:text-slate-100">
                              {manifest.processing_report.bom_detected
                                ? 'Yes (stripped)'
                                : 'No'}
                            </dd>
                          </div>
                          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
                            <dt className="text-slate-500 dark:text-slate-400">
                              Non-Arabic / Empty
                            </dt>
                            <dd className="mt-1 font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                              {manifest.processing_report.non_arabic_records} /{' '}
                              {manifest.processing_report.empty_records}
                            </dd>
                          </div>
                        </dl>

                        {stats.frequency_summary ? (
                          <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                            <p className="font-semibold text-slate-900 dark:text-slate-100">
                              Frequency Distribution Summary
                            </p>
                            <p className="mt-1 font-mono text-[11px] tabular-nums text-slate-600 dark:text-slate-400">
                              Min: {stats.frequency_summary.min_frequency} ·
                              Median: {stats.frequency_summary.median_frequency}{' '}
                              · Mean: {stats.frequency_summary.mean_frequency} ·
                              Max: {stats.frequency_summary.max_frequency.toLocaleString()}
                            </p>
                          </div>
                        ) : (
                          <p className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-slate-600 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-400">
                            Frequency column was not present in the source file.
                            No synthetic frequencies were invented.
                          </p>
                        )}

                        {manifest.processing_report.invalid_samples.length > 0 && (
                          <div className="space-y-1.5">
                            <p className="font-semibold text-slate-900 dark:text-slate-100">
                              Flagged Invalid Records (Sample)
                            </p>
                            <div className="max-h-36 space-y-1 overflow-y-auto rounded-lg border border-slate-200 p-2 font-mono text-[11px] dark:border-slate-800">
                              {manifest.processing_report.invalid_samples.map(
                                (sample, i) => (
                                  <div
                                    key={`${sample.line_number}-${i}`}
                                    className="text-slate-600 dark:text-slate-400"
                                  >
                                    Line {sample.line_number}: {sample.reason} (
                                    {sample.raw_preview})
                                  </div>
                                ),
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    </Panel>
                  </div>
                </div>
              )}

              {activeTab === 'processing' && (
                <Panel
                  title="Configurable Arabic Normalization"
                  subtitle="Reprocess from immutable raw source without overwriting original words"
                  action={
                    <SlidersHorizontal
                      className="h-4 w-4 text-slate-400"
                      aria-hidden="true"
                    />
                  }
                >
                  <div className="space-y-4">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      <div className="rounded-lg border border-slate-200 px-3.5 py-2.5 text-xs dark:border-slate-800">
                        <label
                          htmlFor="unicode-norm-form"
                          className="block font-semibold text-slate-700 dark:text-slate-300"
                        >
                          Unicode Normalization
                        </label>
                        <select
                          id="unicode-norm-form"
                          value={normProfile.unicode_normalization ?? 'NONE'}
                          onChange={(e) =>
                            setNormProfile((prev) => ({
                              ...prev,
                              unicode_normalization:
                                e.target.value === 'NONE'
                                  ? null
                                  : (e.target.value as 'NFC' | 'NFKC' | 'NFD' | 'NFKD'),
                            }))
                          }
                          className="mt-1.5 min-h-[36px] w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 font-mono text-xs dark:border-slate-700 dark:bg-[#070B14]"
                        >
                          <option value="NFC">NFC (Canonical)</option>
                          <option value="NFKC">NFKC (Compatibility)</option>
                          <option value="NFD">NFD</option>
                          <option value="NONE">Disabled</option>
                        </select>
                      </div>

                      {(
                        [
                          ['normalize_alif', 'Alef Variants (أ, إ, آ, ٱ → ا)'],
                          ['normalize_alif_maqsura', 'Ya / Alef Maksura (ى → ي)'],
                          ['normalize_ta_marbuta', 'Ta Marbuta (ة → ه)'],
                          ['strip_diacritics', 'Remove Tashkeel Diacritics'],
                          ['strip_tatweel', 'Remove Tatweel (ـ)'],
                          ['normalize_whitespace', 'Collapse Whitespace'],
                        ] as const
                      ).map(([key, label]) => (
                        <label
                          key={key}
                          className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-200 px-3.5 py-3 text-xs dark:border-slate-800"
                        >
                          <span className="text-slate-700 dark:text-slate-300">
                            {label}
                          </span>
                          <input
                            type="checkbox"
                            checked={Boolean(normProfile[key])}
                            onChange={() =>
                              setNormProfile((prev) => ({
                                ...prev,
                                [key]: !prev[key],
                              }))
                            }
                            className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-cyan-500"
                          />
                        </label>
                      ))}
                    </div>

                    <label className="flex cursor-pointer items-center gap-2.5 text-xs text-slate-700 dark:text-slate-300">
                      <input
                        type="checkbox"
                        checked={dedupNormalized}
                        onChange={(e) => setDedupNormalized(e.target.checked)}
                        className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-cyan-500"
                      />
                      <span>
                        Deduplicate processed output by normalized word (preserves
                        first original word)
                      </span>
                    </label>

                    <Button
                      variant="primary"
                      onClick={() => void handleProcess()}
                      disabled={isProcessing}
                    >
                      {isProcessing
                        ? 'Reprocessing Corpus...'
                        : 'Apply Normalization & Reprocess'}
                    </Button>
                  </div>
                </Panel>
              )}

              {activeTab === 'errors' && (
                <Panel
                  title="Synthetic Evaluation Error Generator"
                  subtitle="Generates labeled synthetic test errors stored separately in dataset/synthetic_errors/ (never mixed with original corpus)"
                  action={
                    <StatusIndicator
                      tone="warning"
                      label="Synthetic Evaluation Data"
                    />
                  }
                >
                  <div className="space-y-5">
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                      <div>
                        <label
                          htmlFor="err-rate"
                          className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                        >
                          Error Rate (0.05 – 1.0)
                        </label>
                        <input
                          id="err-rate"
                          type="number"
                          min={0.05}
                          max={1}
                          step={0.05}
                          value={errorRate}
                          onChange={(e) => setErrorRate(Number(e.target.value))}
                          className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums dark:border-slate-800 dark:bg-[#070B14]"
                        />
                      </div>

                      <div>
                        <label
                          htmlFor="err-max"
                          className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                        >
                          Max Edits Per Word
                        </label>
                        <select
                          id="err-max"
                          value={maxErrorsPerWord}
                          onChange={(e) =>
                            setMaxErrorsPerWord(Number(e.target.value))
                          }
                          className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs dark:border-slate-800 dark:bg-[#070B14]"
                        >
                          {[1, 2, 3].map((v) => (
                            <option key={v} value={v}>
                              {v} edit(s)
                            </option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label
                          htmlFor="err-seed"
                          className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                        >
                          Random Seed
                        </label>
                        <input
                          id="err-seed"
                          type="number"
                          value={errorSeed}
                          onChange={(e) => setErrorSeed(Number(e.target.value))}
                          className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums dark:border-slate-800 dark:bg-[#070B14]"
                        />
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {(
                        [
                          'insertion',
                          'deletion',
                          'substitution',
                          'transposition',
                        ] as const
                      ).map((op) => (
                        <label
                          key={op}
                          className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs capitalize dark:border-slate-800"
                        >
                          <input
                            type="checkbox"
                            checked={errorOps.includes(op)}
                            onChange={() => toggleErrorOp(op)}
                            className="h-4 w-4 rounded border-slate-300 text-blue-600"
                          />
                          <span>{op}</span>
                        </label>
                      ))}
                    </div>

                    <Button
                      variant="primary"
                      onClick={() => void handleGenerateErrors()}
                      disabled={isGeneratingErrors}
                    >
                      <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
                      {isGeneratingErrors
                        ? 'Generating Synthetic Errors...'
                        : 'Generate Synthetic Evaluation Errors'}
                    </Button>

                    {manifest.synthetic_errors_summary && (
                      <div className="space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800">
                        <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                          Generated{' '}
                          {manifest.synthetic_errors_summary.total_pairs_generated.toLocaleString()}{' '}
                          Synthetic Pairs (Seed{' '}
                          {manifest.synthetic_errors_summary.random_seed})
                        </p>
                        <div className="overflow-x-auto">
                          <table className="w-full border-collapse text-left text-xs">
                            <thead>
                              <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                                <th className="py-2 font-semibold">
                                  Original Word
                                </th>
                                <th className="py-2 font-semibold">
                                  Synthetic Error
                                </th>
                                <th className="py-2 font-semibold">Operation</th>
                                <th className="py-2 text-right font-semibold">
                                  Category
                                </th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
                              {manifest.synthetic_errors_summary.preview_samples
                                .slice(0, 10)
                                .map((pair, idx) => (
                                  <tr key={`${pair.correct_word}-${idx}`}>
                                    <td
                                      dir="rtl"
                                      lang="ar"
                                      className="py-2 font-arabic text-sm"
                                    >
                                      {pair.correct_word}
                                    </td>
                                    <td
                                      dir="rtl"
                                      lang="ar"
                                      className="py-2 font-arabic text-sm text-amber-700 dark:text-amber-300"
                                    >
                                      {pair.incorrect_word}
                                    </td>
                                    <td className="py-2 font-mono text-[11px]">
                                      {pair.operations_applied.join(', ')}
                                    </td>
                                    <td className="py-2 text-right font-mono text-[11px] text-slate-500">
                                      {pair.data_category}
                                    </td>
                                  </tr>
                                ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}
                  </div>
                </Panel>
              )}

              {activeTab === 'splitting' && (
                <Panel
                  title="Reproducible Dataset Splitting"
                  subtitle="Deterministic zero-leakage train / validation / test partitioning in dataset/splits/"
                  action={
                    <Scissors className="h-4 w-4 text-slate-400" aria-hidden="true" />
                  }
                >
                  <div className="space-y-5">
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
                      <div>
                        <label
                          htmlFor="split-train"
                          className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                        >
                          Train Ratio
                        </label>
                        <input
                          id="split-train"
                          type="number"
                          step={0.05}
                          min={0.1}
                          max={0.9}
                          value={trainRatio}
                          onChange={(e) => setTrainRatio(Number(e.target.value))}
                          className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums dark:border-slate-800 dark:bg-[#070B14]"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="split-val"
                          className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                        >
                          Validation Ratio
                        </label>
                        <input
                          id="split-val"
                          type="number"
                          step={0.05}
                          min={0}
                          max={0.5}
                          value={valRatio}
                          onChange={(e) => setValRatio(Number(e.target.value))}
                          className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums dark:border-slate-800 dark:bg-[#070B14]"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="split-test"
                          className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                        >
                          Test Ratio
                        </label>
                        <input
                          id="split-test"
                          type="number"
                          step={0.05}
                          min={0.05}
                          max={0.5}
                          value={testRatio}
                          onChange={(e) => setTestRatio(Number(e.target.value))}
                          className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums dark:border-slate-800 dark:bg-[#070B14]"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="split-seed"
                          className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                        >
                          Random Seed
                        </label>
                        <input
                          id="split-seed"
                          type="number"
                          value={splitSeed}
                          onChange={(e) => setSplitSeed(Number(e.target.value))}
                          className="min-h-[38px] w-full rounded-lg border border-slate-200 bg-slate-50 px-3 font-mono text-xs tabular-nums dark:border-slate-800 dark:bg-[#070B14]"
                        />
                      </div>
                    </div>

                    <Button
                      variant="primary"
                      onClick={() => void handleSplit()}
                      disabled={isSplitting}
                    >
                      <Scissors className="h-3.5 w-3.5" aria-hidden="true" />
                      {isSplitting
                        ? 'Splitting Dataset...'
                        : 'Create Reproducible Splits'}
                    </Button>

                    {manifest.split_summary && (
                      <div className="grid grid-cols-1 gap-3 border-t border-slate-200 pt-4 sm:grid-cols-4 dark:border-slate-800">
                        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
                          <p className="text-xs text-slate-500">Train Set</p>
                          <p className="mt-1 font-mono text-lg font-semibold tabular-nums">
                            {manifest.split_summary.train_count.toLocaleString()}
                          </p>
                        </div>
                        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
                          <p className="text-xs text-slate-500">
                            Validation Set
                          </p>
                          <p className="mt-1 font-mono text-lg font-semibold tabular-nums">
                            {manifest.split_summary.validation_count.toLocaleString()}
                          </p>
                        </div>
                        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
                          <p className="text-xs text-slate-500">Test Set</p>
                          <p className="mt-1 font-mono text-lg font-semibold tabular-nums">
                            {manifest.split_summary.test_count.toLocaleString()}
                          </p>
                        </div>
                        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-[#0B1120]">
                          <p className="text-xs text-slate-500">
                            Leakage Check
                          </p>
                          <p className="mt-1 font-mono text-xs font-semibold text-cyan-700 dark:text-cyan-400">
                            {manifest.split_summary.duplicate_leakage_verified_zero
                              ? '0 Overlap Verified'
                              : 'Overlap Detected'}
                          </p>
                        </div>
                      </div>
                    )}
                  </div>
                </Panel>
              )}

              {activeTab === 'manifest' && (
                <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                  <Panel
                    title="Artifact Downloads"
                    subtitle="Direct download of immutable raw, processed, manifest, and split artifacts"
                    className="lg:col-span-5"
                  >
                    <div className="space-y-4">
                      <div className="flex flex-wrap gap-2">
                        {(
                          [
                            ['raw', 'Raw Source'],
                            ['processed', 'Processed JSONL'],
                            ['manifest', 'Manifest JSON'],
                          ] as const
                        ).map(([art, label]) => (
                          <a
                            key={art}
                            href={getDatasetDownloadUrl(manifest.dataset_id, art)}
                            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-200 dark:hover:bg-[#162136]"
                          >
                            <Download className="h-3.5 w-3.5" aria-hidden="true" />
                            {label}
                          </a>
                        ))}

                        {manifest.synthetic_errors_summary && (
                          <a
                            href={getDatasetDownloadUrl(
                              manifest.dataset_id,
                              'synthetic_errors',
                            )}
                            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-200"
                          >
                            <Download className="h-3.5 w-3.5" aria-hidden="true" />
                            Synthetic Errors
                          </a>
                        )}

                        {manifest.split_summary &&
                          (
                            [
                              ['split_train', 'Train Split'],
                              ['split_validation', 'Validation Split'],
                              ['split_test', 'Test Split'],
                            ] as const
                          ).map(([art, label]) => (
                            <a
                              key={art}
                              href={getDatasetDownloadUrl(
                                manifest.dataset_id,
                                art,
                              )}
                              className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100 dark:border-slate-800 dark:bg-[#0B1120] dark:text-slate-200"
                            >
                              <Download
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                              {label}
                            </a>
                          ))}
                      </div>

                      <div className="space-y-2 border-t border-slate-200 pt-4 dark:border-slate-800">
                        <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-900 dark:text-slate-100">
                          <History className="h-3.5 w-3.5" aria-hidden="true" />
                          Processing History
                        </p>
                        <div className="max-h-52 space-y-2 overflow-y-auto text-xs">
                          {manifest.processing_history.map((entry, idx) => (
                            <div
                              key={`${entry.timestamp_utc}-${idx}`}
                              className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-slate-800 dark:bg-[#0B1120]"
                            >
                              <div className="flex justify-between gap-2 font-mono text-[11px] text-cyan-700 dark:text-cyan-400">
                                <span>{entry.operation}</span>
                                <span>
                                  {new Date(
                                    entry.timestamp_utc,
                                  ).toLocaleTimeString()}
                                </span>
                              </div>
                              <p className="mt-1 text-slate-700 dark:text-slate-300">
                                {entry.summary}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  </Panel>

                  <Panel
                    title="Dataset Manifest (JSON)"
                    subtitle="Full provenance, SHA-256 hash, and processing configuration"
                    action={
                      <FileCode2
                        className="h-4 w-4 text-slate-400"
                        aria-hidden="true"
                      />
                    }
                    className="lg:col-span-7"
                  >
                    <pre className="max-h-96 overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-3.5 font-mono text-[11px] leading-relaxed text-slate-800 dark:border-slate-800 dark:bg-[#070B14] dark:text-cyan-300">
                      {JSON.stringify(manifest, null, 2)}
                    </pre>
                  </Panel>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
