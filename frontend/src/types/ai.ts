/** Tipos de la API de IA usados por el Laboratorio IA (Fases 3 y 8). */

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export interface AIModelStatus {
  available: boolean
  status: 'loaded' | 'not_found' | 'error'
  version: string | null
  algorithm: string | null
  trained_at: string | null
  error: string | null
}

export interface AIStatusResponse {
  models: { educational: AIModelStatus; adaptive: AIModelStatus }
}

export interface AIReport {
  available: boolean
  report: Record<string, unknown> | null
}

export interface AIMetricsResponse {
  educational: AIReport
  adaptive: AIReport
}

export interface EducationalIntentRow {
  intent: string
  command: string | null
  total: number | null
  train: number | null
  test: number | null
}

export interface EducationalDataset {
  version: string | null
  records: number | null
  train: number | null
  test: number | null
  intents: EducationalIntentRow[]
  words_mean: number | null
  chars_mean: number | null
  synthetic: boolean
}

export interface AdaptiveDataset {
  version: string | null
  records: number | null
  students: number | null
  train: number | null
  test: number | null
  target: string | null
  target_distribution: Record<string, number>
  difficulty_distribution: Record<string, number>
  features: string[]
  synthetic: boolean
  warning: string | null
}

export interface AIDatasetsResponse {
  educational: EducationalDataset | null
  adaptive: AdaptiveDataset | null
}

export interface FeatureDistribution {
  name: string
  minimum: number
  p01: number
  p25: number
  median: number
  p75: number
  p99: number
  maximum: number
  mean: number
}

export interface AdaptiveInsights {
  feature_importance: Record<string, number>
  importance_method: string
  training_distribution: FeatureDistribution[]
  compatibility: {
    students: number
    students_with_history: number
    out_of_distribution: Record<string, number>
    feature_status: Record<string, string>
    harmonization: string[]
  }
}

export interface EducationalCandidate {
  intent: string
  command: string
  probability: number
}

export interface EducationalPrediction {
  text: string
  accepted: boolean
  abstention_reason: string | null
  intent: string | null
  command: string | null
  confidence: number | null
  explanation: string | null
  syntax: string | null
  example: string | null
  message: string
  candidates: EducationalCandidate[]
}

export interface AdaptiveFeaturesInput {
  missions_completed: number
  accuracy: number
  average_attempts: number
  average_time_seconds: number
  current_streak: number
  difficulty: number
  progress_rate: number
}

export interface AdaptivePrediction {
  predicted_attempts: number
  raw_prediction: number
  clipped: boolean
  model: string
  model_version: string
  features_used: string[]
  ignored_features: string[]
  trained_on_synthetic_data: boolean
}

export const isAIStatusResponse = (value: unknown): value is AIStatusResponse =>
  isRecord(value) && isRecord(value['models'])
export const isAIMetricsResponse = (value: unknown): value is AIMetricsResponse =>
  isRecord(value) && isRecord(value['educational']) && isRecord(value['adaptive'])
export const isAIDatasetsResponse = (value: unknown): value is AIDatasetsResponse =>
  isRecord(value) && 'educational' in value && 'adaptive' in value
export const isAdaptiveInsights = (value: unknown): value is AdaptiveInsights =>
  isRecord(value) && isRecord(value['feature_importance']) && isRecord(value['compatibility'])
export const isEducationalPrediction = (value: unknown): value is EducationalPrediction =>
  isRecord(value) && typeof value['accepted'] === 'boolean' && Array.isArray(value['candidates'])
export const isAdaptivePrediction = (value: unknown): value is AdaptivePrediction =>
  isRecord(value) && typeof value['predicted_attempts'] === 'number'
