import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { jsonResponse, mockFetch } from '../test/fixtures.ts'
import { LaboratorioIAPage } from './LaboratorioIAPage.tsx'

const model = (available: boolean, algorithm: string) => ({
  available,
  status: available ? 'loaded' : 'not_found',
  version: available ? '2.0.0' : null,
  algorithm: available ? algorithm : null,
  trained_at: available ? '2026-11-30T10:00:00Z' : null,
  error: null,
})

const EDU_REPORT = {
  summary: { test_metrics: { accuracy: 0.954, f1_macro: 0.95 }, test_with_abstention: { acceptance_rate: 0.9, accepted_accuracy: 0.985 } },
  test_evaluation: { classifier: { confusion_matrix: { labels: ['listar_archivos', 'crear_directorio'], matrix: [[10, 1], [0, 9]] } } },
}
const ADA_REPORT = {
  summary: { cv: { rmse: { mean: 0.8 }, mae: { mean: 0.6 }, r2: { mean: 0.7 } } },
  cv: { baselines: { dummy_mean: { cv: { mean: { rmse: 1.6, mae: 1.3, r2: 0 } } } } },
}

interface Backend {
  available?: boolean
  statusFails?: boolean
  metricsFails?: boolean
  predictions?: unknown[]
}

function install(backend: Backend) {
  const available = backend.available ?? true
  return mockFetch(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input)).pathname.replace('/api/v1', '')
    if (path === '/ai/status') {
      if (backend.statusFails) return jsonResponse({ detail: { code: 'internal_error', message: 'Fallo' } }, 500)
      return jsonResponse({ models: { educational: model(available, 'tfidf+logreg'), adaptive: model(available, 'gbr') } })
    }
    if (path === '/ai/metrics') {
      if (backend.metricsFails) return jsonResponse({ detail: { code: 'internal_error', message: 'Fallo' } }, 500)
      return jsonResponse({ educational: { available: true, report: EDU_REPORT }, adaptive: { available: true, report: ADA_REPORT } })
    }
    if (path === '/ai/datasets') {
      return jsonResponse({
        educational: { version: '2.0.0', records: 1200, train: 960, test: 240, intents: [{ intent: 'listar_archivos', command: 'ls', total: 120, train: 96, test: 24 }], words_mean: 5.2, chars_mean: 30, synthetic: true },
        adaptive: { version: '2.0.0', records: 5000, students: 250, train: 4000, test: 1000, target: 'attempts_next', target_distribution: { '1': 900, '2': 1200 }, difficulty_distribution: { '1': 1000 }, features: [], synthetic: true, warning: null },
      })
    }
    if (path === '/ai/adaptive/insights') {
      return jsonResponse({
        feature_importance: { difficulty: 0.4, accuracy: 0.2 },
        importance_method: 'media de 5 folds',
        training_distribution: [],
        compatibility: { students: 3, students_with_history: 2, out_of_distribution: {}, feature_status: {}, harmonization: ['missions_completed reescalado al temario de 40'] },
      })
    }
    if (path === '/ai/educational/predict') {
      backend.predictions?.push(JSON.parse(String(init?.body)))
      return jsonResponse({
        text: 'x', accepted: true, abstention_reason: null, intent: 'crear_directorio', command: 'mkdir', confidence: 0.91,
        explanation: 'Crea carpetas', syntax: 'mkdir <carpeta>', example: 'mkdir fotos', message: 'Usa mkdir.',
        candidates: [{ intent: 'crear_directorio', command: 'mkdir', probability: 0.91 }, { intent: 'crear_archivo', command: 'touch', probability: 0.05 }],
      })
    }
    if (path === '/ai/adaptive/predict') {
      backend.predictions?.push(JSON.parse(String(init?.body)))
      return jsonResponse({ predicted_attempts: 3, raw_prediction: 3, clipped: false, model: 'gbr', model_version: '2.0.0', features_used: [], ignored_features: [], trained_on_synthetic_data: true })
    }
    return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
  })
}

describe('LaboratorioIAPage', () => {
  it('carga con esqueletos y muestra estado, métricas, datasets e importancia', async () => {
    install({})
    render(<LaboratorioIAPage />)
    expect(screen.getByRole('status')).toHaveTextContent('Cargando el laboratorio…')
    expect(await screen.findByText('Tutor de comandos')).toBeInTheDocument()
    expect(screen.getAllByText('cargado')).toHaveLength(2)
    expect(screen.getAllByText('95.4 %').length).toBeGreaterThan(0)
    expect(screen.getAllByText('98.5 %').length).toBeGreaterThan(0)
    expect(screen.getByRole('table', { name: /Matriz de confusión.*19 de 20 aciertos/ })).toBeInTheDocument()
    expect(screen.getAllByText('0.800').length).toBeGreaterThan(0)
    expect(screen.getByRole('img', { name: /RMSE frente a los modelos de referencia/ })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Frases de entrenamiento' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '¿Qué mira el modelo?' })).toBeInTheDocument()
    expect(screen.getByText('Los perfiles reales caen dentro del rango del entrenamiento.')).toBeInTheDocument()
  })

  it('la demo educativa envía la frase de ejemplo y muestra la recomendación', async () => {
    const predictions: unknown[] = []
    install({ predictions })
    const user = userEvent.setup()
    render(<LaboratorioIAPage />)
    await user.click(await screen.findByRole('button', { name: 'quiero crear una carpeta llamada fotos' }))
    expect(await screen.findByText('Usa mkdir.')).toBeInTheDocument()
    expect(screen.getByText('aceptada')).toBeInTheDocument()
    expect(screen.getByText('mkdir fotos')).toBeInTheDocument()
    expect(predictions).toEqual([{ text: 'quiero crear una carpeta llamada fotos' }])
  })

  it('el simulador adaptativo predice y muestra la bonificación de esfuerzo', async () => {
    const predictions: Record<string, number>[] = []
    install({ predictions })
    const user = userEvent.setup()
    render(<LaboratorioIAPage />)
    await user.click(await screen.findByRole('button', { name: 'Predecir intentos' }))
    const meter = await screen.findByRole('meter', { name: 'Intentos estimados' })
    expect(meter).toHaveAttribute('aria-valuenow', '3')
    expect(screen.getByText('+13 %')).toBeInTheDocument()
    expect(predictions[0]).toMatchObject({ difficulty: 3, missions_completed: 8, progress_rate: 0.2 })
  })

  it('desactiva las demos si los modelos no están cargados', async () => {
    install({ available: false })
    render(<LaboratorioIAPage />)
    expect(await screen.findAllByText('no disponible')).toHaveLength(2)
    expect(screen.getByRole('button', { name: 'Predecir intentos' })).toBeDisabled()
    expect(screen.getByText('El motor educativo no está cargado en el servidor.')).toBeInTheDocument()
  })

  it('si las métricas fallan, el resto del laboratorio sigue visible', async () => {
    install({ metricsFails: true })
    render(<LaboratorioIAPage />)
    expect(await screen.findByText('Todavía no hay reportes de entrenamiento publicados en el servidor.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Frases de entrenamiento' })).toBeInTheDocument()
  })

  it('muestra un error con Reintentar cuando falla el estado de la IA', async () => {
    const backend: Backend = { statusFails: true }
    install(backend)
    const user = userEvent.setup()
    render(<LaboratorioIAPage />)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('No se pudo cargar el laboratorio')
    backend.statusFails = false
    await user.click(within(alert).getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('Tutor de comandos')).toBeInTheDocument()
  })
})
