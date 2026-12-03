import { Activity, CircleCheck, Lightbulb, MessageSquareText, Target, Timer, Users } from 'lucide-react'
import { AppWindow } from '../../components/ui/AppWindow.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { StatTile } from '../../components/ui/StatTile.tsx'
import type { ClassAnalytics } from '../../types/classroom.ts'
import { AreaChart, ColumnChart, HBarChart } from '../charts/Charts.tsx'
import { formatDateTime, formatDuration, formatPercent } from './format.ts'

interface ClassAnalyticsViewProps {
  data: ClassAnalytics
}

const pct = (value: number) => `${Math.round(value * 100)} %`

/** Analítica de la clase para el docente (CONTRACT_PHASE8_X §8). */
export function ClassAnalyticsView({ data }: ClassAnalyticsViewProps) {
  const needSupport = data.students.filter((student) => student.needs_support)
  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatTile label="Estudiantes" value={data.members} icon={Users} />
        <StatTile label="Activos (7 días)" value={data.active_students} icon={Activity} />
        <StatTile label="Finalización" value={data.completion_rate} icon={CircleCheck} format={pct} />
        <StatTile label="Comandos correctos" value={data.success_rate} icon={Target} format={pct} />
        <StatTile
          label="Intentos por reto"
          value={data.avg_attempts_per_challenge}
          icon={Activity}
          format={(v) => v.toFixed(1)}
        />
        <StatTile label="Tiempo medio" value={data.avg_time_seconds} icon={Timer} format={(v) => formatDuration(v)} />
        <StatTile label="Pistas usadas" value={data.hints_used} icon={Lightbulb} />
        <StatTile label="Consultas al tutor" value={data.tutor_requests} icon={MessageSquareText} />
      </div>

      {needSupport.length > 0 ? (
        <AppWindow title="apoyo.log" bodyClassName="flex flex-col gap-2 p-5">
          <h3 className="text-sm font-semibold text-fg">Estudiantes que podrían necesitar apoyo</h3>
          <p className="text-xs text-fg-muted">
            Muchos comandos fallidos o varios retos sin terminar. Es una señal para acompañar, no una nota.
          </p>
          <ul className="flex flex-wrap gap-2">
            {needSupport.map((student) => (
              <li key={student.username}>
                <Badge tone="warning">{student.display_name}</Badge>
              </li>
            ))}
          </ul>
        </AppWindow>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <AppWindow title="errores.chart" bodyClassName="p-5">
          {data.top_failed_commands.length > 0 ? (
            <HBarChart
              title="Comandos con más errores"
              data={data.top_failed_commands.map((item) => ({ label: item.label, value: item.value, tone: 'danger' }))}
            />
          ) : (
            <p className="text-sm text-fg-muted">Sin errores registrados todavía.</p>
          )}
        </AppWindow>
        <AppWindow title="puntos.chart" bodyClassName="p-5">
          <ColumnChart
            title="Distribución de puntos"
            primaryLabel="Estudiantes"
            data={data.score_distribution.map((item) => ({ label: item.label, primary: item.value }))}
          />
        </AppWindow>
      </div>

      {data.points_timeline.length > 1 ? (
        <AppWindow title="evolucion.chart" bodyClassName="p-5">
          <AreaChart
            title="Puntos ganados por día"
            unit=" pts"
            points={data.points_timeline.map((item) => ({ label: item.label, value: item.value }))}
          />
        </AppWindow>
      ) : null}

      <AppWindow title="retos.csv" bodyClassName="p-5">
        <h3 className="mb-3 text-sm font-semibold text-fg">Rendimiento por reto</h3>
        {data.challenges.length === 0 ? (
          <p className="text-sm text-fg-muted">Publica un reto para ver sus resultados.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[36rem] text-left text-sm">
              <thead className="font-mono text-xs tracking-wider text-fg-muted uppercase">
                <tr className="border-b border-line">
                  <th scope="col" className="py-2 pr-3">Reto</th>
                  <th scope="col" className="py-2 pr-3 text-right">Completado por</th>
                  <th scope="col" className="py-2 pr-3 text-right">Intentos</th>
                  <th scope="col" className="py-2 pr-3 text-right">Tiempo medio</th>
                  <th scope="col" className="py-2">Objetivo más difícil</th>
                </tr>
              </thead>
              <tbody>
                {data.challenges.map((challenge) => {
                  const hardest = challenge.hardest_objectives[0]
                  return (
                    <tr key={challenge.challenge_id} className="border-b border-line/50">
                      <td className="py-2.5 pr-3 text-fg">{challenge.title}</td>
                      <td className="py-2.5 pr-3 text-right font-mono">
                        {challenge.students_completed}/{data.members}
                      </td>
                      <td className="py-2.5 pr-3 text-right font-mono">{challenge.attempts}</td>
                      <td className="py-2.5 pr-3 text-right font-mono">{formatDuration(challenge.avg_time_seconds)}</td>
                      <td className="py-2.5 text-xs text-fg-muted">
                        {hardest ? `${hardest.description} (sin lograr en ${hardest.pending_in})` : '—'}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </AppWindow>

      <AppWindow title="estudiantes.csv" bodyClassName="p-5">
        <h3 className="mb-3 text-sm font-semibold text-fg">Progreso por estudiante</h3>
        {data.students.length === 0 ? (
          <p className="text-sm text-fg-muted">Comparte el código de invitación para que se unan.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[40rem] text-left text-sm">
              <thead className="font-mono text-xs tracking-wider text-fg-muted uppercase">
                <tr className="border-b border-line">
                  <th scope="col" className="py-2 pr-3">Estudiante</th>
                  <th scope="col" className="py-2 pr-3 text-right">Puntos</th>
                  <th scope="col" className="py-2 pr-3 text-right">Retos</th>
                  <th scope="col" className="py-2 pr-3 text-right">Acierto</th>
                  <th scope="col" className="py-2 pr-3 text-right">Pistas / tutor</th>
                  <th scope="col" className="py-2">Última actividad</th>
                </tr>
              </thead>
              <tbody>
                {data.students.map((student) => (
                  <tr key={student.username} className="border-b border-line/50">
                    <td className="py-2.5 pr-3">
                      <span className="text-fg">{student.display_name}</span>
                      {student.needs_support ? (
                        <span className="ml-2 font-mono text-xs text-warning">apoyo</span>
                      ) : null}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono">{student.points}</td>
                    <td className="py-2.5 pr-3 text-right font-mono">{student.challenges_completed}</td>
                    <td className="py-2.5 pr-3 text-right font-mono">{formatPercent(student.success_rate)}</td>
                    <td className="py-2.5 pr-3 text-right font-mono">
                      {student.hints_used} / {student.tutor_requests}
                    </td>
                    <td className="py-2.5 text-xs text-fg-muted">{formatDateTime(student.last_activity_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </AppWindow>
    </div>
  )
}
