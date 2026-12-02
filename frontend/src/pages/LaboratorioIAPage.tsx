import { BrainCircuit, Cpu, Database, Gauge, Layers, Target } from 'lucide-react'
import { useCallback, useEffect, useId, useState } from 'react'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { Badge } from '../components/ui/Badge.tsx'
import { Callout } from '../components/ui/Callout.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { SkeletonRegion, SkeletonWindow } from '../components/ui/Skeleton.tsx'
import { StatTile } from '../components/ui/StatTile.tsx'
import { AdaptiveDemo } from '../features/ai-lab/AdaptiveDemo.tsx'
import { EducationalDemo } from '../features/ai-lab/EducationalDemo.tsx'
import { adaptiveComparison, confusion, FEATURE_LABELS, INTENT_LABELS, num } from '../features/ai-lab/reportPaths.ts'
import { ColumnChart, HBarChart, Heatmap } from '../features/charts/Charts.tsx'
import { getAdaptiveInsights, getAiDatasets, getAiMetrics, getAiStatus } from '../services/aiService.ts'
import type {
  AdaptiveInsights,
  AIDatasetsResponse,
  AIMetricsResponse,
  AIModelStatus,
  AIStatusResponse,
} from '../types/ai.ts'

interface LabData {
  status: AIStatusResponse
  metrics: AIMetricsResponse | null
  datasets: AIDatasetsResponse | null
  insights: AdaptiveInsights | null
}

type State = { status: 'loading' } | { status: 'error' } | { status: 'ready'; data: LabData }

const pct = (value: number) => `${(value * 100).toFixed(1)} %`
const fixed = (digits: number) => (value: number) => value.toFixed(digits)

async function loadLab(signal: AbortSignal): Promise<LabData> {
  const status = await getAiStatus(signal)
  // Los demás bloques son opcionales: un fallo no tumba la página.
  const [metrics, datasets, insights] = await Promise.all([
    getAiMetrics(signal).catch(() => null),
    getAiDatasets(signal).catch(() => null),
    getAdaptiveInsights(signal).catch(() => null),
  ])
  return { status, metrics, datasets, insights }
}

function ModelCard({ name, algorithm, model }: { name: string; algorithm: string; model: AIModelStatus }) {
  return (
    <div className="glass flex flex-col gap-2 rounded-window border p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="font-semibold text-fg">{name}</p>
        {model.available ? <Badge tone="success">cargado</Badge> : <Badge tone="danger">no disponible</Badge>}
      </div>
      <p className="font-mono text-xs text-fg-muted">{model.algorithm ?? algorithm}</p>
      <p className="font-mono text-xs text-fg-muted">
        {model.version ? `versión ${model.version}` : 'sin versión activa'}
        {model.trained_at ? ` · ${model.trained_at.slice(0, 10)}` : ''}
      </p>
    </div>
  )
}

function EducationalMetrics({ report }: { report: unknown }) {
  const matrix = confusion(report, 'test_evaluation.classifier.confusion_matrix')
  return (
    <AppWindow title="metricas_nlp.exe" bodyClassName="flex flex-col gap-4 p-5 sm:p-6">
      <h3 className="text-lg font-semibold text-fg">Tutor de comandos · conjunto de prueba</h3>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Exactitud" value={num(report, 'summary.test_metrics.accuracy')} format={pct} icon={Target} />
        <StatTile label="F1 macro" value={num(report, 'summary.test_metrics.f1_macro')} format={pct} icon={Gauge} />
        <StatTile
          label="Exactitud aceptadas"
          value={num(report, 'summary.test_with_abstention.accepted_accuracy')}
          format={pct}
          hint="Solo las respuestas que el modelo no rechaza"
        />
        <StatTile
          label="Tasa de aceptación"
          value={num(report, 'summary.test_with_abstention.acceptance_rate')}
          format={pct}
        />
      </div>
      {matrix ? (
        <Heatmap
          title="Matriz de confusión (filas: real · columnas: predicho)"
          labels={matrix.labels.map((label) => (INTENT_LABELS[label] ?? label).split(' · ')[0] ?? label)}
          matrix={matrix.matrix}
        />
      ) : null}
    </AppWindow>
  )
}

function AdaptiveMetrics({ report }: { report: unknown }) {
  const rows = adaptiveComparison(report)
  const chosen = rows[0]
  return (
    <AppWindow title="metricas_gbr.exe" bodyClassName="flex flex-col gap-4 p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-lg font-semibold text-fg">Motor adaptativo · validación cruzada</h3>
        <Badge tone="warning">datos sintéticos</Badge>
      </div>
      <div className="grid grid-cols-3 gap-3">
        <StatTile label="RMSE" value={chosen?.rmse ?? null} format={fixed(3)} hint="Error en intentos" />
        <StatTile label="MAE" value={chosen?.mae ?? null} format={fixed(3)} />
        <StatTile label="R²" value={chosen?.r2 ?? null} format={fixed(3)} />
      </div>
      <HBarChart
        title="RMSE frente a los modelos de referencia (menor es mejor)"
        data={rows
          .filter((row) => row.rmse !== null)
          .map((row, index) => ({
            label: row.name,
            value: row.rmse ?? 0,
            display: (row.rmse ?? 0).toFixed(3),
            tone: index === 0 ? 'accent' : 'muted',
          }))}
      />
    </AppWindow>
  )
}

function DatasetsSection({ datasets }: { datasets: AIDatasetsResponse }) {
  const edu = datasets.educational
  const ada = datasets.adaptive
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {edu ? (
        <AppWindow title="dataset_nlp.csv" bodyClassName="flex flex-col gap-3 p-5 sm:p-6">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-lg font-semibold text-fg">Frases de entrenamiento</h3>
            {edu.version ? <Badge>{`v${edu.version}`}</Badge> : null}
            {edu.synthetic ? <Badge tone="warning">sintético</Badge> : null}
          </div>
          <p className="font-mono text-xs text-fg-muted">
            {`${edu.records ?? '—'} frases · ${edu.train ?? '—'} train / ${edu.test ?? '—'} test`}
            {edu.words_mean !== null ? ` · ${edu.words_mean.toFixed(1)} palabras de media` : ''}
          </p>
          <HBarChart
            title="Frases por intención"
            data={edu.intents.map((row) => ({
              label: INTENT_LABELS[row.intent] ?? row.intent,
              value: row.total ?? 0,
              tone: 'accent',
            }))}
          />
        </AppWindow>
      ) : null}
      {ada ? (
        <AppWindow title="dataset_estudiantes.csv" bodyClassName="flex flex-col gap-3 p-5 sm:p-6">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-lg font-semibold text-fg">Perfiles de estudiantes</h3>
            {ada.version ? <Badge>{`v${ada.version}`}</Badge> : null}
            {ada.synthetic ? <Badge tone="warning">sintético</Badge> : null}
          </div>
          <p className="font-mono text-xs text-fg-muted">
            {`${ada.records ?? '—'} registros · ${ada.students ?? '—'} estudiantes · objetivo: ${ada.target ?? '—'}`}
          </p>
          <ColumnChart
            title="Distribución de intentos (objetivo)"
            primaryLabel="Registros"
            data={Object.entries(ada.target_distribution).map(([label, value]) => ({ label, primary: value }))}
          />
          <ColumnChart
            title="Registros por dificultad"
            primaryLabel="Registros"
            height={140}
            data={Object.entries(ada.difficulty_distribution).map(([label, value]) => ({ label: `D${label}`, primary: value }))}
          />
          {ada.warning ? <Callout tone="warning">{ada.warning}</Callout> : null}
        </AppWindow>
      ) : null}
    </div>
  )
}

function InsightsSection({ insights }: { insights: AdaptiveInsights }) {
  const importance = Object.entries(insights.feature_importance).sort((a, b) => b[1] - a[1])
  const compat = insights.compatibility
  const ood = Object.entries(compat.out_of_distribution).filter(([, count]) => count > 0)
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <AppWindow title="importancia.exe" bodyClassName="flex flex-col gap-3 p-5 sm:p-6">
        <h3 className="text-lg font-semibold text-fg">¿Qué mira el modelo?</h3>
        <p className="text-sm text-fg-muted">{`Importancia por permutación (${insights.importance_method}).`}</p>
        <HBarChart
          title="Importancia de cada variable"
          data={importance.map(([name, value], index) => ({
            label: FEATURE_LABELS[name] ?? name,
            value: Math.max(0, value),
            display: value.toFixed(3),
            tone: index === 0 ? 'accent' : 'muted',
          }))}
        />
      </AppWindow>
      <AppWindow title="compatibilidad.exe" bodyClassName="flex flex-col gap-3 p-5 sm:p-6">
        <h3 className="text-lg font-semibold text-fg">Datos reales frente a sintéticos</h3>
        <div className="grid grid-cols-2 gap-3">
          <StatTile label="Estudiantes" value={compat.students} icon={Database} />
          <StatTile label="Con historial" value={compat.students_with_history} icon={Layers} />
        </div>
        {ood.length === 0 ? (
          <Callout tone="success">Los perfiles reales caen dentro del rango del entrenamiento.</Callout>
        ) : (
          <Callout tone="warning" title="Variables fuera de rango">
            {ood.map(([name, count]) => `${FEATURE_LABELS[name] ?? name}: ${count}`).join(' · ')}
          </Callout>
        )}
        {compat.harmonization.length > 0 ? (
          <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-fg-muted">
            {compat.harmonization.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        ) : null}
      </AppWindow>
    </div>
  )
}

/** Fase 8: datasets, métricas reales de los modelos y demostraciones de la IA. */
export function LaboratorioIAPage() {
  const titleId = useId()
  const [state, setState] = useState<State>({ status: 'loading' })
  const [reload, setReload] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    loadLab(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setState({ status: 'ready', data })
      },
      () => {
        if (!controller.signal.aborted) setState({ status: 'error' })
      },
    )
    return () => controller.abort()
  }, [reload])

  const retry = useCallback(() => {
    setState({ status: 'loading' })
    setReload((value) => value + 1)
  }, [])

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-6">
      <PageHeader
        titleId={titleId}
        kicker="// laboratorio · inteligencia artificial"
        title="Laboratorio IA"
        description="Mira por dentro los dos modelos de RootQuest: con qué datos aprendieron, cómo de bien funcionan y pruébalos en directo."
        icon={BrainCircuit}
      />

      {state.status === 'loading' ? (
        <SkeletonRegion label="Cargando el laboratorio…" className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <SkeletonWindow lines={2} />
            <SkeletonWindow lines={2} />
          </div>
          <SkeletonWindow lines={6} />
        </SkeletonRegion>
      ) : null}

      {state.status === 'error' ? (
        <Callout
          tone="danger"
          title="No se pudo cargar el laboratorio"
          action={
            <button type="button" onClick={retry} className="font-medium text-fg underline underline-offset-4">
              Reintentar
            </button>
          }
        >
          Comprueba tu conexión e inténtalo de nuevo.
        </Callout>
      ) : null}

      {state.status === 'ready' ? (
        <>
          <div className="stagger grid gap-4 sm:grid-cols-2">
            <ModelCard name="Tutor de comandos" algorithm="TF-IDF + Logistic Regression" model={state.data.status.models.educational} />
            <ModelCard name="Motor adaptativo" algorithm="Gradient Boosting Regressor" model={state.data.status.models.adaptive} />
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            <EducationalDemo available={state.data.status.models.educational.available} />
            <AdaptiveDemo available={state.data.status.models.adaptive.available} />
          </div>

          <h2 className="flex items-center gap-2 text-xl font-semibold text-fg">
            <Cpu aria-hidden="true" className="size-5 text-accent" /> Métricas de los modelos
          </h2>
          {state.data.metrics?.educational.report || state.data.metrics?.adaptive.report ? (
            <div className="grid gap-4 xl:grid-cols-2">
              {state.data.metrics.educational.report ? <EducationalMetrics report={state.data.metrics.educational.report} /> : null}
              {state.data.metrics.adaptive.report ? <AdaptiveMetrics report={state.data.metrics.adaptive.report} /> : null}
            </div>
          ) : (
            <Callout tone="info">Todavía no hay reportes de entrenamiento publicados en el servidor.</Callout>
          )}

          <h2 className="flex items-center gap-2 text-xl font-semibold text-fg">
            <Database aria-hidden="true" className="size-5 text-accent" /> Datasets
          </h2>
          {state.data.datasets && (state.data.datasets.educational || state.data.datasets.adaptive) ? (
            <DatasetsSection datasets={state.data.datasets} />
          ) : (
            <Callout tone="info">No hay resúmenes de datasets disponibles.</Callout>
          )}

          {state.data.insights ? <InsightsSection insights={state.data.insights} /> : null}
        </>
      ) : null}
    </section>
  )
}
