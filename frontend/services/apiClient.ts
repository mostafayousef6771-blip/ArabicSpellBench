import { API_BASE_URL } from '../config/platform';
import type {
  ApiErrorResponse,
  ArabicNormalizationProfile,
  BenchmarkListResponse,
  BenchmarkRunRequest,
  BenchmarkSummary,
  DatasetDetailResponse,
  DatasetListResponse,
  DatasetManifest,
  DatasetProcessRequest,
  DatasetSplitRequest,
  DatasetSplitSummary,
  DatasetStatistics,
  HealthStatusResponse,
  ReadinessResponse,
  SpellCheckAvailabilityResponse,
  SpellCheckRequest,
  SpellCheckResponse,
  AblationAnalysisResult,
  AnalysisExperimentInventoryResponse,
  ScalingAnalysisResult,
  StatisticalAnalysisListResponse,
  StatisticalAnalysisReport,
  StatisticalAnalysisRunRequest,
  SyntheticErrorGenerationRequest,
  SyntheticErrorSummary,
  SystemArchitectureResponse,
} from '../types/api';

export class ApiClientError extends Error {
  readonly status?: number;
  readonly code: string;

  constructor(message: string, code: string, status?: number) {
    super(message);
    this.name = 'ApiClientError';
    this.code = code;
    this.status = status;
  }
}

async function requestJson<T>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  let response: Response;

  try {
    response = await fetch(url, {
      ...options,
      headers: {
        Accept: 'application/json',
        ...(options?.body ? { 'Content-Type': 'application/json' } : {}),
        ...(options?.headers ?? {}),
      },
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    throw new ApiClientError(
      'Cannot connect to the backend. Start the local Python service.',
      'BACKEND_UNREACHABLE',
    );
  }

  const contentType = response.headers.get('content-type') || '';
  if (!response.ok) {
    if (contentType.includes('application/json')) {
      const errorBody = (await response.json()) as Partial<ApiErrorResponse>;
      throw new ApiClientError(
        errorBody.error?.message || `Service error (status ${response.status})`,
        errorBody.error?.code || `HTTP_${response.status}`,
        response.status,
      );
    }
    throw new ApiClientError(
      `The backend returned an unexpected response (status ${response.status}).`,
      `HTTP_${response.status}`,
      response.status,
    );
  }

  if (!contentType.includes('application/json')) {
    throw new ApiClientError(
      'Cannot connect to the backend. Ensure the local Python API service is running.',
      'NON_JSON_RESPONSE',
      response.status,
    );
  }

  return (await response.json()) as T;
}

export function fetchBackendHealth(
  signal?: AbortSignal,
): Promise<HealthStatusResponse> {
  return requestJson<HealthStatusResponse>('/api/v1/health', {
    method: 'GET',
    signal,
  });
}

export function fetchBackendReadiness(
  signal?: AbortSignal,
): Promise<ReadinessResponse> {
  return requestJson<ReadinessResponse>('/api/v1/health/ready', {
    method: 'GET',
    signal,
  });
}

export function fetchSystemArchitecture(
  signal?: AbortSignal,
): Promise<SystemArchitectureResponse> {
  return requestJson<SystemArchitectureResponse>('/api/v1/system/architecture', {
    method: 'GET',
    signal,
  });
}

export function fetchSpellCheckAvailability(
  signal?: AbortSignal,
): Promise<SpellCheckAvailabilityResponse> {
  return requestJson<SpellCheckAvailabilityResponse>(
    '/api/v1/spellcheck/availability',
    {
      method: 'GET',
      signal,
    },
  );
}

export function requestSpellCheck(
  payload: SpellCheckRequest,
  signal?: AbortSignal,
): Promise<SpellCheckResponse> {
  return requestJson<SpellCheckResponse>('/api/v1/spellcheck', {
    method: 'POST',
    body: JSON.stringify(payload),
    signal,
  });
}

export function listDatasets(
  signal?: AbortSignal,
): Promise<DatasetListResponse> {
  return requestJson<DatasetListResponse>('/api/v1/datasets', {
    method: 'GET',
    signal,
  });
}

export function getDatasetDetail(
  datasetId: string,
  signal?: AbortSignal,
): Promise<DatasetDetailResponse> {
  return requestJson<DatasetDetailResponse>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}`,
    { method: 'GET', signal },
  );
}

export function getDatasetStatistics(
  datasetId: string,
  signal?: AbortSignal,
): Promise<DatasetStatistics> {
  return requestJson<DatasetStatistics>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/statistics`,
    { method: 'GET', signal },
  );
}

export function getDatasetManifest(
  datasetId: string,
  signal?: AbortSignal,
): Promise<DatasetManifest> {
  return requestJson<DatasetManifest>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/manifest`,
    { method: 'GET', signal },
  );
}

export function processDataset(
  datasetId: string,
  payload: DatasetProcessRequest,
): Promise<DatasetDetailResponse> {
  return requestJson<DatasetDetailResponse>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/process`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  );
}

export function generateDatasetErrors(
  datasetId: string,
  payload: SyntheticErrorGenerationRequest,
): Promise<SyntheticErrorSummary> {
  return requestJson<SyntheticErrorSummary>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/generate-errors`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  );
}

export function splitDataset(
  datasetId: string,
  payload: DatasetSplitRequest,
): Promise<DatasetSplitSummary> {
  return requestJson<DatasetSplitSummary>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/split`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  );
}

export function getDatasetDownloadUrl(
  datasetId: string,
  artifact:
    | 'raw'
    | 'processed'
    | 'manifest'
    | 'synthetic_errors'
    | 'split_train'
    | 'split_validation'
    | 'split_test',
): string {
  return `${API_BASE_URL}/api/v1/datasets/${encodeURIComponent(
    datasetId,
  )}/download?artifact=${encodeURIComponent(artifact)}`;
}

export function listBenchmarks(
  signal?: AbortSignal,
): Promise<BenchmarkListResponse> {
  return requestJson<BenchmarkListResponse>('/api/v1/benchmarks', {
    method: 'GET',
    signal,
  });
}

export function runBenchmark(
  payload: BenchmarkRunRequest,
): Promise<BenchmarkSummary> {
  return requestJson<BenchmarkSummary>('/api/v1/benchmarks/run', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getBenchmarkDetail(
  experimentId: string,
  signal?: AbortSignal,
): Promise<BenchmarkSummary> {
  return requestJson<BenchmarkSummary>(
    `/api/v1/benchmarks/${encodeURIComponent(experimentId)}`,
    { method: 'GET', signal },
  );
}

export function getBenchmarkDownloadUrl(
  experimentId: string,
  format: 'json' | 'csv' | 'trials_csv' | 'raw_json' | 'config_json',
): string {
  return `${API_BASE_URL}/api/v1/benchmarks/${encodeURIComponent(
    experimentId,
  )}/download?format=${encodeURIComponent(format)}`;
}

export function fetchAnalysisExperiments(
  signal?: AbortSignal,
): Promise<AnalysisExperimentInventoryResponse> {
  return requestJson<AnalysisExperimentInventoryResponse>(
    '/api/v1/analysis/experiments',
    { method: 'GET', signal },
  );
}

export function listSavedAnalyses(
  signal?: AbortSignal,
): Promise<StatisticalAnalysisListResponse> {
  return requestJson<StatisticalAnalysisListResponse>('/api/v1/analysis', {
    method: 'GET',
    signal,
  });
}

export function runStatisticalAnalysis(
  payload: StatisticalAnalysisRunRequest,
): Promise<StatisticalAnalysisReport> {
  return requestJson<StatisticalAnalysisReport>('/api/v1/analysis/run', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getSavedAnalysis(
  analysisId: string,
  signal?: AbortSignal,
): Promise<StatisticalAnalysisReport> {
  return requestJson<StatisticalAnalysisReport>(
    `/api/v1/analysis/${encodeURIComponent(analysisId)}`,
    { method: 'GET', signal },
  );
}

export function runScalingAnalysis(payload: {
  experiment_ids?: string[];
  dataset_id?: string | null;
  distance_metric?: string;
  max_edit_distance?: number | null;
  query_data_category?: string | null;
}): Promise<{ excluded_experiments: unknown[]; scaling: ScalingAnalysisResult }> {
  return requestJson('/api/v1/analysis/scaling', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function runAblationAnalysis(payload: {
  experiment_ids?: string[];
}): Promise<{ excluded_experiments: unknown[]; ablation: AblationAnalysisResult }> {
  return requestJson('/api/v1/analysis/ablation', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getAnalysisDownloadUrl(
  analysisId: string,
  artifact: string,
): string {
  return `${API_BASE_URL}/api/v1/analysis/${encodeURIComponent(
    analysisId,
  )}/download?artifact=${encodeURIComponent(artifact)}`;
}

export interface DatasetUploadParams {
  file: File;
  datasetName: string;
  sourceName?: string;
  sourceUrl?: string;
  licenseInfo?: string;
  normalizationProfile: ArabicNormalizationProfile;
  onProgress?: (percent: number) => void;
}

export function uploadDatasetWithProgress(
  params: DatasetUploadParams,
): Promise<DatasetDetailResponse> {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append('file', params.file);
    formData.append('dataset_name', params.datasetName);
    if (params.sourceName?.trim()) {
      formData.append('source_name', params.sourceName.trim());
    }
    if (params.sourceUrl?.trim()) {
      formData.append('source_url', params.sourceUrl.trim());
    }
    if (params.licenseInfo?.trim()) {
      formData.append('license_info', params.licenseInfo.trim());
    }
    formData.append(
      'normalization_json',
      JSON.stringify(params.normalizationProfile),
    );

    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE_URL}/api/v1/datasets/upload`);
    xhr.setRequestHeader('Accept', 'application/json');

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && params.onProgress) {
        const pct = Math.min(100, Math.round((event.loaded / event.total) * 100));
        params.onProgress(pct);
      }
    };

    xhr.onerror = () => {
      reject(
        new ApiClientError(
          'Network error while uploading dataset. Ensure FastAPI is running on port 8000.',
          'BACKEND_UNREACHABLE',
        ),
      );
    };

    xhr.onload = () => {
      const contentType = xhr.getResponseHeader('content-type') || '';
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const parsed = JSON.parse(xhr.responseText) as DatasetDetailResponse;
          resolve(parsed);
        } catch {
          reject(
            new ApiClientError(
              'Invalid JSON response returned from upload endpoint.',
              'NON_JSON_RESPONSE',
              xhr.status,
            ),
          );
        }
        return;
      }

      if (contentType.includes('application/json')) {
        try {
          const errBody = JSON.parse(xhr.responseText) as Partial<ApiErrorResponse>;
          reject(
            new ApiClientError(
              errBody.error?.message || `Upload failed (HTTP ${xhr.status})`,
              errBody.error?.code || `HTTP_${xhr.status}`,
              xhr.status,
            ),
          );
          return;
        } catch {
          // Fall through
        }
      }

      reject(
        new ApiClientError(
          `Dataset upload failed with HTTP ${xhr.status}.`,
          `HTTP_${xhr.status}`,
          xhr.status,
        ),
      );
    };

    xhr.send(formData);
  });
}
