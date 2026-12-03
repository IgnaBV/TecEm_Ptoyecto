import { ArrowLeft, Dices, Eye, FilePlus2, FolderPlus, Plus, Save, Send, Sparkles, Trash2, Wrench } from 'lucide-react'
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { useNavigate, useParams } from 'react-router'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { Badge } from '../components/ui/Badge.tsx'
import { Button } from '../components/ui/Button.tsx'
import { Callout } from '../components/ui/Callout.tsx'
import { SelectField, TextAreaField, TextField } from '../components/ui/FormField.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { SkeletonRegion, SkeletonWindow } from '../components/ui/Skeleton.tsx'
import { attemptPath, classPath } from '../config/navigation.ts'
import {
  EMPTY_SCHEDULE,
  builderHasContent,
  cleanSpec,
  emptySpec,
  exampleSpec,
  fsPreview,
  newCondition,
  scheduleFromDetail,
  specFromDetail,
  specFromGenerated,
} from '../features/classroom/builderModel.ts'
import { GenerateChallengeDialog, type GenerateOptions } from '../features/classroom/GenerateChallengeDialog.tsx'
import {
  CONDITION_LABELS,
  DIFFICULTY_LABELS,
  STATUS_LABELS,
  TUTOR_LABELS,
  fromLocalInput,
  toLocalInput,
} from '../features/classroom/format.ts'
import {
  createChallenge,
  generateChallenge,
  getBuilderMeta,
  getChallenge,
  publishChallenge,
  startChallenge,
  updateChallenge,
} from '../services/classroomService.ts'
import { describeMissionError } from '../services/missionsService.ts'
import type {
  BuilderMeta,
  ChallengeDetail,
  ChallengeSpecInput,
  ConditionKind,
  ConditionSpec,
  ScheduleInput,
  TutorMode,
} from '../types/classroom.ts'

type LoadState = { status: 'loading' } | { status: 'error'; message: string } | { status: 'ready' }

const FALLBACK_META: BuilderMeta = {
  condition_kinds: ['path_exists', 'path_absent', 'file_content_equals', 'cwd_is', 'command_succeeded', 'visited'],
  commands: ['cat', 'cd', 'cp', 'ls', 'mkdir', 'mv', 'pwd', 'rm', 'touch'],
  tutor_modes: ['full', 'conceptual', 'off'],
  limits: { fs_entries: 60, objectives: 15, conditions: 6, hints: 5, min_points: 10, max_points: 1000 },
  home: '/home/estudiante',
  generator_themes: [],
  generator_lengths: [],
}

/** Último reto generado: parámetros para «Otra variante», semilla y solución de referencia (nunca se guarda). */
interface GenerationResult {
  options: GenerateOptions
  seed: number
  referenceSolution: string[]
}

function Section({ step, title, description, children }: { step: number; title: string; description: string; children: ReactNode }) {
  const headingId = useId()
  return (
    <AppWindow title={`paso-${step}`} labelledBy={headingId} bodyClassName="flex flex-col gap-4 p-5 sm:p-6">
      <div className="flex flex-col gap-1">
        <h2 id={headingId} className="flex items-center gap-2 text-base font-semibold text-fg">
          <span className="grid size-6 place-items-center rounded-full bg-accent-soft font-mono text-xs text-accent">{step}</span>
          {title}
        </h2>
        <p className="text-sm text-fg-muted">{description}</p>
      </div>
      {children}
    </AppWindow>
  )
}

/** Constructor de retos del docente (CONTRACT_PHASE8_X §4): crear, editar, probar y publicar. */
export function RetoEditorPage() {
  const titleId = useId()
  const navigate = useNavigate()
  const { classId = '', challengeId } = useParams()
  const editing = challengeId !== undefined
  const [state, setState] = useState<LoadState>({ status: 'loading' })
  const [meta, setMeta] = useState<BuilderMeta>(FALLBACK_META)
  const [spec, setSpec] = useState<ChallengeSpecInput>(emptySpec)
  const [schedule, setSchedule] = useState<ScheduleInput>(EMPTY_SCHEDULE)
  const [detail, setDetail] = useState<ChallengeDetail | null>(null)
  const [pending, setPending] = useState<'save' | 'preview' | 'publish' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [generatorOpen, setGeneratorOpen] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [generatorError, setGeneratorError] = useState<string | null>(null)
  const [generation, setGeneration] = useState<GenerationResult | null>(null)
  const generationAbort = useRef<AbortController | null>(null)

  useEffect(() => () => generationAbort.current?.abort(), [])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const load = async () => {
      const [metaData, current] = await Promise.all([
        getBuilderMeta(signal).catch(() => FALLBACK_META),
        challengeId ? getChallenge(classId, challengeId, signal) : Promise.resolve(null),
      ])
      if (signal.aborted) return
      setMeta(metaData)
      if (current) {
        setDetail(current)
        setSpec(specFromDetail(current))
        setSchedule(scheduleFromDetail(current))
      }
      setState({ status: 'ready' })
    }
    load().catch((err: unknown) => {
      if (!signal.aborted) setState({ status: 'error', message: describeMissionError(err) })
    })
    return () => controller.abort()
  }, [classId, challengeId])

  const patch = (changes: Partial<ChallengeSpecInput>) => setSpec((prev) => ({ ...prev, ...changes }))

  const save = async (): Promise<ChallengeDetail | null> => {
    setError(null)
    setNotice(null)
    try {
      const body = cleanSpec(spec)
      const saved =
        editing && challengeId
          ? await updateChallenge(classId, challengeId, body, schedule)
          : await createChallenge(classId, body, schedule)
      setDetail(saved)
      if (!editing) navigate(`${classPath(classId)}/retos/${encodeURIComponent(saved.id)}/editar`, { replace: true })
      return saved
    } catch (err) {
      setError(describeMissionError(err))
      return null
    }
  }

  /** Genera un reto y lo carga en el constructor. No guarda nada: el docente lo revisa antes. */
  const runGeneration = async (options: GenerateOptions) => {
    generationAbort.current?.abort()
    const controller = new AbortController()
    generationAbort.current = controller
    setGenerating(true)
    setGeneratorError(null)
    try {
      const result = await generateChallenge(classId, { ...options, seed: null }, controller.signal)
      if (controller.signal.aborted) return
      setSpec(specFromGenerated(result.spec))
      setGeneration({ options, seed: result.seed, referenceSolution: result.reference_solution })
      setGeneratorOpen(false)
    } catch (err) {
      if (!controller.signal.aborted) setGeneratorError(describeMissionError(err))
    } finally {
      if (generationAbort.current === controller) {
        generationAbort.current = null
        setGenerating(false)
      }
    }
  }

  const openGenerator = () => {
    setGeneratorError(null)
    setGeneratorOpen(true)
  }

  const onSave = async () => {
    setPending('save')
    const saved = await save()
    if (saved) {
      setNotice(
        saved.published_version !== null && saved.version !== saved.published_version
          ? `Guardado como versión ${saved.version}. Los estudiantes siguen viendo la v${saved.published_version} hasta que publiques.`
          : 'Borrador guardado.',
      )
    }
    setPending(null)
  }

  const onPreview = async () => {
    setPending('preview')
    const saved = await save()
    if (saved) {
      try {
        const attempt = await startChallenge(classId, saved.id, true)
        navigate(attemptPath(classId, attempt.attempt_id))
        return
      } catch (err) {
        setError(describeMissionError(err))
      }
    }
    setPending(null)
  }

  const onPublish = async () => {
    setPending('publish')
    const saved = await save()
    if (saved) {
      try {
        await publishChallenge(classId, saved.id)
        navigate(classPath(classId))
        return
      } catch (err) {
        setError(describeMissionError(err))
      }
    }
    setPending(null)
  }

  if (state.status === 'loading') {
    return (
      <SkeletonRegion label="Cargando el constructor…" className="flex flex-col gap-4">
        <SkeletonWindow lines={4} />
        <SkeletonWindow lines={6} />
      </SkeletonRegion>
    )
  }
  if (state.status === 'error') {
    return (
      <Callout tone="danger" title="No se pudo abrir el reto" action={<Button variant="secondary" size="sm" to={classPath(classId)}>Volver a la clase</Button>}>
        {state.message}
      </Callout>
    )
  }

  const status = detail ? STATUS_LABELS[detail.status] : null
  const hasContent = builderHasContent(spec)
  const preview = fsPreview(spec, meta.home)
  const maxEntries = meta.limits['fs_entries'] ?? 60
  const maxObjectives = meta.limits['objectives'] ?? 15
  const maxConditions = meta.limits['conditions'] ?? 6
  const maxHints = meta.limits['hints'] ?? 5

  const updateEntry = (index: number, changes: Partial<ChallengeSpecInput['initial_fs'][number]>) =>
    patch({ initial_fs: spec.initial_fs.map((entry, i) => (i === index ? { ...entry, ...changes } : entry)) })
  const updateObjective = (index: number, changes: Partial<ChallengeSpecInput['objectives'][number]>) =>
    patch({ objectives: spec.objectives.map((objective, i) => (i === index ? { ...objective, ...changes } : objective)) })
  const updateCondition = (objectiveIndex: number, conditionIndex: number, next: ConditionSpec) => {
    const objective = spec.objectives[objectiveIndex]
    if (!objective) return
    updateObjective(objectiveIndex, {
      conditions: objective.conditions.map((condition, i) => (i === conditionIndex ? next : condition)),
    })
  }

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-6 pb-24">
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <PageHeader
          titleId={titleId}
          kicker="// constructor de retos"
          title={editing ? spec.title || 'Editar reto' : 'Nuevo reto'}
          description="Define el entorno inicial, los objetivos que se evalúan automáticamente y la ayuda disponible."
          icon={Wrench}
        />
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {status ? <Badge tone={status.tone}>{status.label}</Badge> : null}
          {detail ? <Badge>{`v${detail.version}`}</Badge> : null}
          <Button variant="secondary" size="sm" onClick={openGenerator} disabled={generating}>
            <Dices aria-hidden="true" className="size-3.5" />
            Generar reto automáticamente
          </Button>
          <Button variant="ghost" size="sm" to={classPath(classId)}>
            <ArrowLeft aria-hidden="true" className="size-4" />
            Clase
          </Button>
        </div>
      </div>

      {!editing ? (
        <Callout
          tone="info"
          title="¿Primera vez?"
          action={
            <Button variant="secondary" size="sm" onClick={() => setSpec(exampleSpec())}>
              <Sparkles aria-hidden="true" className="size-3.5" />
              Cargar ejemplo
            </Button>
          }
        >
          Carga el reto de ejemplo «Organiza los archivos de la empresa» y adáptalo.
        </Callout>
      ) : null}

      {generatorError && !generatorOpen ? (
        <Callout tone="danger" title="No se pudo generar el reto">
          {generatorError}
        </Callout>
      ) : null}

      {generation ? (
        <Callout
          tone="info"
          title="Reto generado. Revísalo y ajústalo antes de guardarlo."
          action={
            <Button
              variant="secondary"
              size="sm"
              loading={generating}
              onClick={() => void runGeneration(generation.options)}
            >
              Otra variante
            </Button>
          }
        >
          <details className="mt-2">
            <summary className="cursor-pointer font-medium text-fg hover:text-accent">
              Solución de referencia (solo la ves tú)
            </summary>
            <ol className="mt-2 flex list-decimal flex-col gap-1 pl-5 font-mono text-xs text-fg">
              {generation.referenceSolution.map((line, index) => (
                <li key={index}>{line}</li>
              ))}
            </ol>
            <p className="mt-2 text-xs text-fg-muted">La solución no se guarda con el reto. Semilla {generation.seed}.</p>
          </details>
        </Callout>
      ) : null}

      {generatorOpen ? (
        <GenerateChallengeDialog
          themes={meta.generator_themes}
          lengths={meta.generator_lengths}
          initialDifficulty={spec.difficulty}
          hasContent={hasContent}
          pending={generating}
          error={generatorError}
          onCancel={() => setGeneratorOpen(false)}
          onSubmit={(options) => void runGeneration(options)}
        />
      ) : null}

      <Section step={1} title="Información general" description="Lo que verán tus estudiantes antes de empezar.">
        <div className="grid gap-4 md:grid-cols-2">
          <TextField label="Título" value={spec.title} onChange={(e) => patch({ title: e.target.value })} maxLength={120} required />
          <div className="grid grid-cols-2 gap-3">
            <SelectField
              label="Dificultad"
              value={String(spec.difficulty)}
              onChange={(e) => patch({ difficulty: Number(e.target.value) })}
              options={[1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: `${n} · ${DIFFICULTY_LABELS[n]}` }))}
            />
            <TextField
              label="Puntos base"
              type="number"
              inputMode="numeric"
              min={meta.limits['min_points'] ?? 10}
              max={meta.limits['max_points'] ?? 1000}
              value={spec.base_points}
              onChange={(e) => patch({ base_points: Number(e.target.value) })}
            />
          </div>
        </div>
        <TextAreaField label="Descripción" value={spec.description} onChange={(e) => patch({ description: e.target.value })} rows={2} maxLength={2000} />
        <TextAreaField
          label="Instrucciones"
          hint="Se muestran junto a la terminal mientras el estudiante trabaja."
          value={spec.instructions}
          onChange={(e) => patch({ instructions: e.target.value })}
          rows={3}
          maxLength={2000}
        />
        <TextAreaField
          label="Objetivos de aprendizaje"
          value={spec.learning_goals}
          onChange={(e) => patch({ learning_goals: e.target.value })}
          rows={2}
          maxLength={2000}
        />
      </Section>

      <Section
        step={2}
        title="Entorno inicial"
        description={`Archivos y carpetas con los que empieza cada estudiante, dentro de ${meta.home}. Las carpetas intermedias se crean solas.`}
      >
        <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <div className="flex flex-col gap-3">
            {spec.initial_fs.length === 0 ? (
              <p className="text-sm text-fg-muted">Sin archivos: el estudiante empieza con su carpeta personal vacía.</p>
            ) : null}
            {spec.initial_fs.map((entry, index) => (
              <div key={index} className="flex flex-col gap-2 rounded-md border border-line bg-surface-sunken/50 p-3">
                <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_9rem_auto] sm:items-end">
                  <TextField
                    label={entry.type === 'file' ? 'Ruta del archivo' : 'Ruta de la carpeta'}
                    value={entry.path}
                    placeholder={entry.type === 'file' ? 'empresa/informe.txt' : 'empresa/documentos'}
                    onChange={(e) => updateEntry(index, { path: e.target.value })}
                    className="font-mono"
                  />
                  <SelectField
                    label="Tipo"
                    value={entry.type}
                    onChange={(e) => updateEntry(index, { type: e.target.value === 'file' ? 'file' : 'directory' })}
                    options={[
                      { value: 'directory', label: 'Carpeta' },
                      { value: 'file', label: 'Archivo' },
                    ]}
                  />
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`Quitar ${entry.path || 'elemento'}`}
                    onClick={() => patch({ initial_fs: spec.initial_fs.filter((_, i) => i !== index) })}
                  >
                    <Trash2 aria-hidden="true" className="size-4" />
                  </Button>
                </div>
                {entry.type === 'file' ? (
                  <TextAreaField
                    label="Contenido"
                    value={entry.content ?? ''}
                    onChange={(e) => updateEntry(index, { content: e.target.value })}
                    rows={2}
                    maxLength={4000}
                    className="font-mono"
                  />
                ) : null}
              </div>
            ))}
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={spec.initial_fs.length >= maxEntries}
                onClick={() => patch({ initial_fs: [...spec.initial_fs, { path: '', type: 'directory' }] })}
              >
                <FolderPlus aria-hidden="true" className="size-3.5" />
                Carpeta
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={spec.initial_fs.length >= maxEntries}
                onClick={() => patch({ initial_fs: [...spec.initial_fs, { path: '', type: 'file', content: '' }] })}
              >
                <FilePlus2 aria-hidden="true" className="size-3.5" />
                Archivo
              </Button>
            </div>
          </div>
          <div className="rounded-md border border-line bg-surface-sunken p-3">
            <p className="mb-2 font-mono text-xs tracking-wider text-fg-muted uppercase">Vista previa</p>
            <pre className="overflow-x-auto font-mono text-xs leading-relaxed text-fg" aria-label="Árbol del entorno inicial">
              {['~/', ...preview.map((line) => `  ${line}`)].join('\n')}
            </pre>
          </div>
        </div>
      </Section>

      <Section
        step={3}
        title="Objetivos y evaluación"
        description="Cada objetivo se cumple cuando se cumplen todas sus condiciones. La evaluación es automática tras cada comando."
      >
        {spec.objectives.map((objective, objectiveIndex) => (
          <div key={objectiveIndex} className="flex flex-col gap-3 rounded-md border border-line bg-surface-sunken/50 p-3 sm:p-4">
            <div className="flex items-end gap-2">
              <div className="min-w-0 flex-1">
                <TextField
                  label={`Objetivo ${objectiveIndex + 1}`}
                  value={objective.description}
                  placeholder="Crea la carpeta empresa/archivo"
                  onChange={(e) => updateObjective(objectiveIndex, { description: e.target.value })}
                  maxLength={300}
                />
              </div>
              <Button
                variant="ghost"
                size="sm"
                aria-label={`Quitar objetivo ${objectiveIndex + 1}`}
                disabled={spec.objectives.length <= 1}
                onClick={() => patch({ objectives: spec.objectives.filter((_, i) => i !== objectiveIndex) })}
              >
                <Trash2 aria-hidden="true" className="size-4" />
              </Button>
            </div>
            <ul className="flex flex-col gap-2">
              {objective.conditions.map((condition, conditionIndex) => (
                <li key={conditionIndex} className="grid gap-2 rounded-md border border-line/70 p-2.5 md:grid-cols-[13rem_minmax(0,1fr)_auto] md:items-end">
                  <SelectField
                    label="Condición"
                    value={condition.kind}
                    onChange={(e) => updateCondition(objectiveIndex, conditionIndex, newCondition(e.target.value as ConditionKind))}
                    options={meta.condition_kinds.map((kind) => ({ value: kind, label: CONDITION_LABELS[kind] }))}
                  />
                  <ConditionFields
                    condition={condition}
                    commands={meta.commands}
                    onChange={(next) => updateCondition(objectiveIndex, conditionIndex, next)}
                  />
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label="Quitar condición"
                    disabled={objective.conditions.length <= 1}
                    onClick={() =>
                      updateObjective(objectiveIndex, {
                        conditions: objective.conditions.filter((_, i) => i !== conditionIndex),
                      })
                    }
                  >
                    <Trash2 aria-hidden="true" className="size-4" />
                  </Button>
                </li>
              ))}
            </ul>
            <div>
              <Button
                variant="ghost"
                size="sm"
                disabled={objective.conditions.length >= maxConditions}
                onClick={() =>
                  updateObjective(objectiveIndex, { conditions: [...objective.conditions, newCondition('path_exists')] })
                }
              >
                <Plus aria-hidden="true" className="size-3.5" />
                Condición
              </Button>
            </div>
          </div>
        ))}
        <div>
          <Button
            variant="secondary"
            size="sm"
            disabled={spec.objectives.length >= maxObjectives}
            onClick={() =>
              patch({ objectives: [...spec.objectives, { description: '', conditions: [newCondition('path_exists')] }] })
            }
          >
            <Plus aria-hidden="true" className="size-3.5" />
            Objetivo
          </Button>
        </div>
      </Section>

      <Section step={4} title="Asistencia" description="Cuánta ayuda recibe el estudiante y cuánto premias resolverlo solo.">
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium text-fg">Tutor</legend>
          <div className="grid gap-2 sm:grid-cols-3">
            {meta.tutor_modes.map((mode) => (
              <label
                key={mode}
                className={`flex cursor-pointer flex-col gap-0.5 rounded-md border p-3 ${
                  spec.assistance.tutor === mode ? 'border-accent bg-accent-soft' : 'border-line bg-surface-sunken/50'
                }`}
              >
                <span className="flex items-center gap-2 text-sm font-medium text-fg">
                  <input
                    type="radio"
                    name="tutor-mode"
                    value={mode}
                    checked={spec.assistance.tutor === mode}
                    onChange={() => patch({ assistance: { ...spec.assistance, tutor: mode as TutorMode } })}
                    className="accent-[var(--color-accent)]"
                  />
                  {TUTOR_LABELS[mode].label}
                </span>
                <span className="text-xs text-fg-muted">{TUTOR_LABELS[mode].help}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <TextField
          label="Bono de autonomía (%)"
          hint="Puntos extra si se completa sin pistas ni tutor (0 a 30 %). Nunca se restan puntos."
          type="number"
          min={0}
          max={30}
          value={spec.assistance.autonomy_bonus_pct}
          onChange={(e) => patch({ assistance: { ...spec.assistance, autonomy_bonus_pct: Number(e.target.value) } })}
        />
        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium text-fg">Pistas progresivas</p>
          {spec.hints.map((hint, index) => (
            <div key={index} className="flex items-end gap-2">
              <div className="min-w-0 flex-1">
                <TextField
                  label={`Pista ${index + 1}`}
                  value={hint}
                  maxLength={300}
                  onChange={(e) => patch({ hints: spec.hints.map((h, i) => (i === index ? e.target.value : h)) })}
                />
              </div>
              <Button
                variant="ghost"
                size="sm"
                aria-label={`Quitar pista ${index + 1}`}
                onClick={() => patch({ hints: spec.hints.filter((_, i) => i !== index) })}
              >
                <Trash2 aria-hidden="true" className="size-4" />
              </Button>
            </div>
          ))}
          <div>
            <Button variant="ghost" size="sm" disabled={spec.hints.length >= maxHints} onClick={() => patch({ hints: [...spec.hints, ''] })}>
              <Plus aria-hidden="true" className="size-3.5" />
              Pista
            </Button>
          </div>
        </div>
      </Section>

      <Section step={5} title="Disponibilidad" description="Todo es opcional: sin fechas ni límites, el reto queda abierto.">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <TextField
            label="Abre"
            type="datetime-local"
            value={toLocalInput(schedule.opens_at)}
            onChange={(e) => setSchedule((prev) => ({ ...prev, opens_at: fromLocalInput(e.target.value) }))}
          />
          <TextField
            label="Cierra"
            type="datetime-local"
            value={toLocalInput(schedule.due_at)}
            onChange={(e) => setSchedule((prev) => ({ ...prev, due_at: fromLocalInput(e.target.value) }))}
          />
          <TextField
            label="Intentos máximos"
            type="number"
            min={1}
            max={50}
            placeholder="Sin límite"
            value={schedule.max_attempts ?? ''}
            onChange={(e) => setSchedule((prev) => ({ ...prev, max_attempts: e.target.value ? Number(e.target.value) : null }))}
          />
          <TextField
            label="Tiempo (minutos)"
            type="number"
            min={5}
            max={480}
            placeholder="Sin límite"
            value={schedule.time_limit_minutes ?? ''}
            onChange={(e) =>
              setSchedule((prev) => ({ ...prev, time_limit_minutes: e.target.value ? Number(e.target.value) : null }))
            }
          />
        </div>
      </Section>

      <div className="glass sticky bottom-3 z-10 flex flex-col gap-2 rounded-lg border border-line p-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-h-5 text-sm" aria-live="polite">
          {error ? <span className="text-danger">{error}</span> : notice ? <span className="text-success">{notice}</span> : null}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={() => void onSave()} disabled={pending !== null}>
            <Save aria-hidden="true" className="size-3.5" />
            {pending === 'save' ? 'Guardando…' : 'Guardar'}
          </Button>
          <Button variant="secondary" size="sm" onClick={() => void onPreview()} disabled={pending !== null}>
            <Eye aria-hidden="true" className="size-3.5" />
            {pending === 'preview' ? 'Preparando…' : 'Probar'}
          </Button>
          <Button size="sm" onClick={() => void onPublish()} disabled={pending !== null}>
            <Send aria-hidden="true" className="size-3.5" />
            {pending === 'publish' ? 'Publicando…' : 'Publicar'}
          </Button>
        </div>
      </div>
    </section>
  )
}

interface ConditionFieldsProps {
  condition: ConditionSpec
  commands: string[]
  onChange: (next: ConditionSpec) => void
}

function ConditionFields({ condition, commands, onChange }: ConditionFieldsProps) {
  if (condition.kind === 'command_succeeded') {
    return (
      <div className="grid gap-2 sm:grid-cols-2">
        <SelectField
          label="Comando"
          value={condition.command ?? ''}
          onChange={(e) => onChange({ ...condition, command: e.target.value })}
          options={commands.map((command) => ({ value: command, label: command }))}
        />
        <TextField
          label="Sobre la ruta (opcional)"
          value={condition.target ?? ''}
          onChange={(e) => onChange({ ...condition, target: e.target.value })}
          className="font-mono"
        />
      </div>
    )
  }
  const pathField = (
    <TextField
      label="Ruta"
      value={condition.path ?? ''}
      placeholder="empresa/archivo"
      onChange={(e) => onChange({ ...condition, path: e.target.value })}
      className="font-mono"
    />
  )
  if (condition.kind === 'path_exists') {
    return (
      <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_9rem]">
        {pathField}
        <SelectField
          label="Tipo"
          value={condition.node_type ?? ''}
          onChange={(e) =>
            onChange({
              ...condition,
              node_type: e.target.value === 'file' ? 'file' : e.target.value === 'directory' ? 'directory' : null,
            })
          }
          options={[
            { value: 'directory', label: 'Carpeta' },
            { value: 'file', label: 'Archivo' },
            { value: '', label: 'Cualquiera' },
          ]}
        />
      </div>
    )
  }
  if (condition.kind === 'file_content_equals') {
    return (
      <div className="grid gap-2 sm:grid-cols-2">
        {pathField}
        <TextField
          label="Contenido exacto"
          value={condition.content ?? ''}
          onChange={(e) => onChange({ ...condition, content: e.target.value })}
          className="font-mono"
        />
      </div>
    )
  }
  return pathField
}
