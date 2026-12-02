import {
  isAdaptiveInsights,
  isAdaptivePrediction,
  isAIDatasetsResponse,
  isAIMetricsResponse,
  isAIStatusResponse,
  isEducationalPrediction,
  type AdaptiveFeaturesInput,
  type AdaptiveInsights,
  type AdaptivePrediction,
  type AIDatasetsResponse,
  type AIMetricsResponse,
  type AIStatusResponse,
  type EducationalPrediction,
} from '../types/ai.ts'
import { ApiError, apiClient } from './apiClient.ts'

function ensure<T>(data: unknown, guard: (value: unknown) => value is T, path: string): T {
  if (!guard(data)) {
    throw new ApiError(`La respuesta de ${path} no cumple el contrato`, { kind: 'parse', url: path, body: data })
  }
  return data
}

const opts = (signal?: AbortSignal) => (signal ? { signal } : {})

export async function getAiStatus(signal?: AbortSignal): Promise<AIStatusResponse> {
  return ensure(await apiClient.get('/ai/status', opts(signal)), isAIStatusResponse, '/ai/status')
}

export async function getAiMetrics(signal?: AbortSignal): Promise<AIMetricsResponse> {
  return ensure(await apiClient.get('/ai/metrics', opts(signal)), isAIMetricsResponse, '/ai/metrics')
}

export async function getAiDatasets(signal?: AbortSignal): Promise<AIDatasetsResponse> {
  return ensure(await apiClient.get('/ai/datasets', opts(signal)), isAIDatasetsResponse, '/ai/datasets')
}

export async function getAdaptiveInsights(signal?: AbortSignal): Promise<AdaptiveInsights> {
  return ensure(
    await apiClient.get('/ai/adaptive/insights', opts(signal)),
    isAdaptiveInsights,
    '/ai/adaptive/insights',
  )
}

/** POST /ai/educational/predict: recomienda un comando sin ejecutarlo. */
export async function predictEducational(text: string, signal?: AbortSignal): Promise<EducationalPrediction> {
  const data = await apiClient.post('/ai/educational/predict', { text }, opts(signal))
  return ensure(data, isEducationalPrediction, '/ai/educational/predict')
}

/** POST /ai/adaptive/predict: intentos estimados para un perfil (datos sintéticos). */
export async function predictAdaptive(
  features: AdaptiveFeaturesInput,
  signal?: AbortSignal,
): Promise<AdaptivePrediction> {
  const data = await apiClient.post('/ai/adaptive/predict', features, opts(signal))
  return ensure(data, isAdaptivePrediction, '/ai/adaptive/predict')
}
