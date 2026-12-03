import { ArrowRight, Award, CircleCheck, List, Sparkles } from 'lucide-react'
import { useId } from 'react'
import { Button } from '../../components/ui/Button.tsx'
import type { CompletionSummary } from '../../types/missions.ts'
import { LabDialog } from '../lab/LabDialog.tsx'
import { formatDuration, formatRate } from './format.ts'

interface MissionSummaryDialogProps {
  /** Resumen del backend; `null` = diálogo cerrado. Nunca se calcula en el cliente. */
  summary: CompletionSummary | null
  missionTitle: string
  objectivesCompleted: number
  objectivesTotal: number
  /** Solo si la siguiente misión está disponible. */
  nextMissionTitle: string | null
  nextPending: boolean
  nextError: string | null
  onNext: () => void
  onBack: () => void
  onClose: () => void
}

/** Resumen de finalización: solo se muestra tras la respuesta `completed=true` del backend. */
export function MissionSummaryDialog({
  summary,
  missionTitle,
  objectivesCompleted,
  objectivesTotal,
  nextMissionTitle,
  nextPending,
  nextError,
  onNext,
  onBack,
  onClose,
}: MissionSummaryDialogProps) {
  const descriptionId = useId()

  return (
    <LabDialog
      open={summary !== null}
      title="Misión completada"
      process="mision.exe"
      onClose={onClose}
      describedBy={descriptionId}
      className="sm:max-w-lg"
      footer={
        summary ? (
          <>
            <Button data-autofocus variant="secondary" onClick={onBack}>
              <List aria-hidden="true" className="size-4" />
              Volver a misiones
            </Button>
            {nextMissionTitle !== null ? (
              <Button onClick={onNext} disabled={nextPending}>
                <ArrowRight aria-hidden="true" className="size-4" />
                {nextPending ? 'Iniciando…' : 'Siguiente misión'}
              </Button>
            ) : null}
          </>
        ) : null
      }
    >
      {summary ? (
        <div id={descriptionId} className="mt-2 flex flex-col gap-4 text-sm">
          <p className="flex items-center gap-2 text-fg">
            <CircleCheck aria-hidden="true" className="size-4 shrink-0 text-success" />
            <span>
              {missionTitle}: {objectivesCompleted}/{objectivesTotal} objetivos cumplidos
            </span>
          </p>

          <dl className="grid grid-cols-1 gap-3 font-mono text-xs sm:grid-cols-2">
            <div className="rounded-md border border-line bg-surface-sunken/60 p-3">
              <dt className="text-fg-muted">Experiencia</dt>
              <dd className="mt-1 text-fg">
                {summary.reward_status === 'already_rewarded'
                  ? 'Ya habías obtenido la experiencia de esta misión.'
                  : `+${summary.xp_awarded} XP`}
              </dd>
              <dd className="mt-1 text-fg-muted">{`XP total: ${summary.xp_total}`}</dd>
            </div>
            <div className="rounded-md border border-line bg-surface-sunken/60 p-3">
              <dt className="text-fg-muted">Tiempo en la misión</dt>
              <dd className="mt-1 text-fg">{formatDuration(summary.elapsed_seconds)}</dd>
            </div>
            <div className="rounded-md border border-line bg-surface-sunken/60 p-3">
              <dt className="text-fg-muted">Comandos</dt>
              <dd className="mt-1 text-fg">
                {`${summary.stats.commands_total} ejecutados · ${summary.stats.commands_success} correctos`}
              </dd>
            </div>
            <div className="rounded-md border border-line bg-surface-sunken/60 p-3">
              <dt className="text-fg-muted">Errores</dt>
              <dd className="mt-1 text-fg">
                {`Comandos fallidos: ${summary.stats.commands_failed} · Errores de sintaxis: ${summary.stats.syntax_errors}`}
              </dd>
            </div>
          </dl>

          {summary.adaptive_bonus && summary.adaptive_bonus.status === 'applied' ? (
            <AdaptiveBonusBreakdown summary={summary} />
          ) : null}

          <div className="flex flex-col gap-2">
            <p className="flex items-center gap-2 font-mono text-xs text-accent">
              <Award aria-hidden="true" className="size-4" />
              {`Nivel ${summary.level.level} · ${summary.level.title}`}
            </p>
            {summary.level_up ? (
              <p className="text-fg">{`¡Subes a nivel ${summary.level.level}: ${summary.level.title}!`}</p>
            ) : null}
          </div>

          <div>
            <h3 className="font-mono text-xs tracking-wider text-fg-muted uppercase">Logros desbloqueados</h3>
            {summary.achievements_unlocked.length > 0 ? (
              <ul className="mt-2 flex flex-col gap-1.5">
                {summary.achievements_unlocked.map((achievement) => (
                  <li key={achievement.id} className="text-fg">
                    <span className="font-medium">{achievement.title}</span>
                    <span className="text-fg-muted"> · {achievement.description}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-fg-muted">Ningún logro nuevo en esta misión.</p>
            )}
          </div>

          {nextError ? (
            <p role="alert" className="text-danger">
              {nextError}
            </p>
          ) : null}
        </div>
      ) : null}
    </LabDialog>
  )
}


/** Texto del componente de autonomía (contrato Fase 6.1 §7). */
const AUTONOMY_TEXT = 'Autonomía: +5 % si completas la misión sin ayuda sobre ella y sin superar el límite de errores.'

/** Desglose de la bonificación adaptativa (Fase 7). Solo muestra datos del backend. */
function AdaptiveBonusBreakdown({ summary }: { summary: CompletionSummary }) {
  const bonus = summary.adaptive_bonus
  if (!bonus) return null
  const parts = [
    { label: 'Esfuerzo estimado por la IA', value: bonus.difficulty_pct },
    { label: 'Impulso por tu posición en el ranking', value: bonus.catch_up_pct },
    { label: AUTONOMY_TEXT, value: bonus.performance_pct },
  ].filter((part) => part.value > 0)
  return (
    <div className="animate-scale-in rounded-md border border-accent/40 bg-accent-soft p-3">
      <p className="flex items-center gap-2 font-mono text-xs text-accent">
        <Sparkles aria-hidden="true" className="size-4" />
        {`Bonificación adaptativa: +${bonus.bonus_xp} XP`}
      </p>
      <p className="mt-1 text-xs text-fg-muted">
        {`${summary.base_xp ?? summary.xp_awarded - bonus.bonus_xp} XP base + ${bonus.bonus_xp} XP extra (${formatRate(bonus.total_pct)} de la misión).`}
      </p>
      {parts.length > 0 ? (
        <ul className="mt-2 flex flex-col gap-1 text-xs">
          {parts.map((part) => (
            <li key={part.label} className="flex justify-between gap-3">
              <span className="text-fg-muted">{part.label}</span>
              <span className="font-mono text-fg">{`+${formatRate(part.value)}`}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}
