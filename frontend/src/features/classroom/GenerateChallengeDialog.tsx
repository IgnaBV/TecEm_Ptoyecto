import { Dices } from 'lucide-react'
import { useId, useState } from 'react'
import { Button } from '../../components/ui/Button.tsx'
import { Callout } from '../../components/ui/Callout.tsx'
import { SelectField } from '../../components/ui/FormField.tsx'
import type { GeneratorLength, GeneratorTheme } from '../../types/classroom.ts'
import { LabDialog } from '../lab/LabDialog.tsx'
import { DIFFICULTY_LABELS } from './format.ts'

export interface GenerateOptions {
  theme: string
  difficulty: number
  length: string
}

interface GenerateChallengeDialogProps {
  themes: GeneratorTheme[]
  lengths: GeneratorLength[]
  /** Valores iniciales (la dificultad del reto que se está editando, si la hay). */
  initialDifficulty: number
  /** Si el constructor ya tiene contenido, se avisa de que se reemplazará. */
  hasContent: boolean
  pending: boolean
  error: string | null
  onCancel: () => void
  onSubmit: (options: GenerateOptions) => void
}

/** Diálogo «Generar reto automáticamente»: elige tema, dificultad y duración. Nada se guarda aquí. */
export function GenerateChallengeDialog({
  themes,
  lengths,
  initialDifficulty,
  hasContent,
  pending,
  error,
  onCancel,
  onSubmit,
}: GenerateChallengeDialogProps) {
  const descriptionId = useId()
  const [theme, setTheme] = useState(themes[0]?.id ?? '')
  const [difficulty, setDifficulty] = useState(
    initialDifficulty >= 1 && initialDifficulty <= 5 ? initialDifficulty : 2,
  )
  const [length, setLength] = useState(lengths.find((option) => option.id === 'medium')?.id ?? lengths[0]?.id ?? '')

  const selectedTheme = themes.find((option) => option.id === theme)
  const canGenerate = themes.length > 0 && lengths.length > 0 && theme !== '' && length !== ''
  const close = () => {
    if (!pending) onCancel()
  }

  return (
    <LabDialog
      open
      title="Generar reto automáticamente"
      process="generador.exe"
      onClose={close}
      describedBy={descriptionId}
      className="sm:max-w-lg"
      footer={
        <>
          <Button variant="secondary" onClick={close} disabled={pending}>
            Cancelar
          </Button>
          <Button
            loading={pending}
            disabled={!canGenerate}
            onClick={() => onSubmit({ theme, difficulty, length })}
          >
            <Dices aria-hidden="true" className="size-4" />
            {pending ? 'Generando…' : 'Generar'}
          </Button>
        </>
      }
    >
      <div id={descriptionId} className="mt-2 flex flex-col gap-4">
        <p className="text-sm leading-relaxed text-fg-muted">
          Crea un reto encadenado a partir de un tema. Se carga en el constructor para que lo revises antes de guardarlo.
        </p>
        {themes.length === 0 ? (
          <Callout tone="warning">No hay temas disponibles en este momento. Inténtalo de nuevo más tarde.</Callout>
        ) : null}
        <SelectField
          label="Tema"
          value={theme}
          onChange={(event) => setTheme(event.target.value)}
          hint={selectedTheme?.description}
          options={themes.map((option) => ({ value: option.id, label: option.label }))}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            label="Dificultad"
            value={String(difficulty)}
            onChange={(event) => setDifficulty(Number(event.target.value))}
            options={[1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: `${n} · ${DIFFICULTY_LABELS[n]}` }))}
          />
          <SelectField
            label="Duración"
            value={length}
            onChange={(event) => setLength(event.target.value)}
            options={lengths.map((option) => ({ value: option.id, label: `${option.label} · ${option.objectives} objetivos` }))}
          />
        </div>
        {hasContent ? <Callout tone="warning">Se reemplazará el contenido actual del reto.</Callout> : null}
        {error ? <Callout tone="danger" title="No se pudo generar el reto">{error}</Callout> : null}
      </div>
    </LabDialog>
  )
}
