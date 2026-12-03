import type {
  ChallengeDetail,
  ChallengeSpecInput,
  ConditionKind,
  ConditionSpec,
  ScheduleInput,
} from '../../types/classroom.ts'

export const EMPTY_SCHEDULE: ScheduleInput = { opens_at: null, due_at: null, max_attempts: null, time_limit_minutes: null }

export function emptySpec(): ChallengeSpecInput {
  return {
    title: '',
    description: '',
    instructions: '',
    learning_goals: '',
    difficulty: 2,
    base_points: 100,
    commands: [],
    initial_fs: [],
    objectives: [{ description: '', conditions: [{ kind: 'path_exists', path: '', node_type: 'directory' }] }],
    hints: [],
    assistance: { tutor: 'conceptual', autonomy_bonus_pct: 10 },
  }
}

/** Plantilla de la propuesta: organizar los archivos de una empresa (dificultad 4, 500 puntos). */
export function exampleSpec(): ChallengeSpecInput {
  return {
    title: 'Organiza los archivos de la empresa',
    description: 'La carpeta de la empresa está desordenada. Pon orden antes de la auditoría.',
    instructions:
      'Entra en «empresa», crea la carpeta «archivo», mueve allí el informe, guarda una copia del contrato y elimina el archivo temporal.',
    learning_goals: 'Navegar con cd, crear carpetas con mkdir, mover con mv, copiar con cp y borrar con rm.',
    difficulty: 4,
    base_points: 500,
    commands: ['cd', 'ls', 'mkdir', 'mv', 'cp', 'rm'],
    initial_fs: [
      { path: 'empresa/informe.txt', type: 'file', content: 'Ventas del trimestre: 1200' },
      { path: 'empresa/contrato.txt', type: 'file', content: 'Contrato de servicios' },
      { path: 'empresa/temporal.tmp', type: 'file', content: '' },
    ],
    objectives: [
      {
        description: 'Crea la carpeta empresa/archivo',
        conditions: [{ kind: 'path_exists', path: 'empresa/archivo', node_type: 'directory' }],
      },
      {
        description: 'Mueve el informe a empresa/archivo',
        conditions: [
          { kind: 'path_exists', path: 'empresa/archivo/informe.txt', node_type: 'file' },
          { kind: 'path_absent', path: 'empresa/informe.txt' },
        ],
      },
      {
        description: 'Guarda una copia del contrato en empresa/archivo',
        conditions: [
          { kind: 'file_content_equals', path: 'empresa/archivo/contrato.txt', content: 'Contrato de servicios' },
          { kind: 'path_exists', path: 'empresa/contrato.txt', node_type: 'file' },
        ],
      },
      { description: 'Elimina el archivo temporal', conditions: [{ kind: 'path_absent', path: 'empresa/temporal.tmp' }] },
    ],
    hints: ['Empieza con «cd empresa» y mira qué hay con «ls».', 'mv mueve un archivo; cp lo copia y deja el original.'],
    assistance: { tutor: 'conceptual', autonomy_bonus_pct: 20 },
  }
}

export function newCondition(kind: ConditionKind): ConditionSpec {
  switch (kind) {
    case 'path_exists':
      return { kind, path: '', node_type: 'directory' }
    case 'file_content_equals':
      return { kind, path: '', content: '' }
    case 'command_succeeded':
      return { kind, command: 'mkdir', target: '' }
    default:
      return { kind, path: '' }
  }
}

/** Especificación editable a partir del detalle del reto (solo docentes reciben `spec`). */
const HOME_PREFIX = '/home/estudiante/'

/** Las rutas se guardan absolutas; en el constructor se muestran relativas a la carpeta personal. */
export function relativePath(path: string | null | undefined): string {
  if (!path) return ''
  return path.startsWith(HOME_PREFIX) ? path.slice(HOME_PREFIX.length) : path
}

export function specFromDetail(detail: ChallengeDetail): ChallengeSpecInput {
  const base = emptySpec()
  const spec = detail.spec ?? {}
  return {
    ...base,
    ...spec,
    title: spec.title ?? detail.title,
    assistance: { ...base.assistance, ...(spec.assistance ?? {}) },
    initial_fs: (spec.initial_fs ?? []).map((entry) => ({ ...entry, path: relativePath(entry.path) })),
    objectives: (spec.objectives ?? base.objectives).map((objective) => ({
      description: objective.description,
      conditions: objective.conditions.map((condition) => ({
        ...condition,
        ...(condition.path ? { path: relativePath(condition.path) } : {}),
        ...(condition.target ? { target: relativePath(condition.target) } : {}),
      })),
    })),
    hints: spec.hints ?? [],
    commands: spec.commands ?? [],
  }
}

/** Un reto generado se carga como un borrador más: rutas relativas y campos completos. */
export function specFromGenerated(generated: ChallengeSpecInput): ChallengeSpecInput {
  const base = emptySpec()
  return {
    ...base,
    ...generated,
    assistance: { ...base.assistance, ...generated.assistance },
    initial_fs: generated.initial_fs.map((entry) => ({ ...entry, path: relativePath(entry.path) })),
    objectives: generated.objectives.map((objective) => ({
      description: objective.description,
      conditions: objective.conditions.map((condition) => ({
        ...condition,
        ...(condition.path ? { path: relativePath(condition.path) } : {}),
        ...(condition.target ? { target: relativePath(condition.target) } : {}),
      })),
    })),
    hints: generated.hints ?? [],
    commands: generated.commands ?? [],
  }
}

/** Indica si el constructor tiene algo que reemplazar: título, algún objetivo escrito o archivos del entorno. */
export function builderHasContent(spec: ChallengeSpecInput): boolean {
  return (
    spec.title.trim() !== '' ||
    spec.objectives.some((objective) => objective.description.trim() !== '') ||
    spec.initial_fs.length > 0
  )
}

export function scheduleFromDetail(detail: ChallengeDetail): ScheduleInput {
  return {
    opens_at: detail.opens_at,
    due_at: detail.due_at,
    max_attempts: detail.max_attempts,
    time_limit_minutes: detail.time_limit_minutes,
  }
}

/** Limpia campos vacíos antes de enviar (el backend valida el resto). */
export function cleanSpec(spec: ChallengeSpecInput): ChallengeSpecInput {
  return {
    ...spec,
    title: spec.title.trim(),
    hints: spec.hints.map((hint) => hint.trim()).filter(Boolean),
    initial_fs: spec.initial_fs
      .filter((entry) => entry.path.trim() !== '')
      .map((entry) =>
        entry.type === 'file'
          ? { path: entry.path.trim(), type: 'file', content: entry.content ?? '' }
          : { path: entry.path.trim(), type: 'directory' },
      ),
    objectives: spec.objectives.map((objective) => ({
      description: objective.description.trim(),
      conditions: objective.conditions.map((condition) => {
        const clean: ConditionSpec = { kind: condition.kind }
        if (condition.path) clean.path = condition.path.trim()
        if (condition.kind === 'path_exists' && condition.node_type) clean.node_type = condition.node_type
        if (condition.kind === 'file_content_equals') clean.content = condition.content ?? ''
        if (condition.kind === 'command_succeeded') {
          clean.command = condition.command ?? ''
          if (condition.target) clean.target = condition.target.trim()
        }
        return clean
      }),
    })),
  }
}

/** Árbol de texto del entorno inicial para la vista previa. */
export function fsPreview(spec: ChallengeSpecInput, home: string): string[] {
  const paths = new Map<string, 'file' | 'directory'>()
  for (const entry of spec.initial_fs) {
    const clean = entry.path.trim().replace(/^\/+|\/+$/g, '')
    if (!clean) continue
    const relative = clean.startsWith(home.slice(1)) ? clean.slice(home.length) : clean
    const parts = relative.split('/').filter(Boolean)
    parts.forEach((_, index) => {
      const sub = parts.slice(0, index + 1).join('/')
      if (!paths.has(sub)) paths.set(sub, index === parts.length - 1 ? entry.type : 'directory')
    })
  }
  return [...paths.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([path, type]) => {
      const depth = path.split('/').length - 1
      const name = path.split('/').at(-1) ?? path
      return `${'  '.repeat(depth)}${type === 'directory' ? '📁' : '📄'} ${name}${type === 'directory' ? '/' : ''}`
    })
}
