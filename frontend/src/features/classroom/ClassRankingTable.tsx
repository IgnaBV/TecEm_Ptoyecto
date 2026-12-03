import { Crown } from 'lucide-react'
import type { ClassRanking } from '../../types/classroom.ts'

interface ClassRankingTableProps {
  ranking: ClassRanking
}

/** Ranking propio de la clase (independiente de la XP global). Tabla en escritorio, lista en móvil. */
export function ClassRankingTable({ ranking }: ClassRankingTableProps) {
  if (ranking.items.length === 0) {
    return <p className="text-sm text-fg-muted">Aún no hay estudiantes en esta clase.</p>
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[22rem] text-left text-sm">
        <caption className="sr-only">Ranking de la clase</caption>
        <thead className="font-mono text-xs tracking-wider text-fg-muted uppercase">
          <tr className="border-b border-line">
            <th scope="col" className="py-2 pr-3">#</th>
            <th scope="col" className="py-2 pr-3">Estudiante</th>
            <th scope="col" className="py-2 pr-3 text-right">Retos</th>
            <th scope="col" className="py-2 text-right">Puntos</th>
          </tr>
        </thead>
        <tbody>
          {ranking.items.map((row) => (
            <tr
              key={row.username}
              className={`border-b border-line/50 ${row.is_me ? 'bg-accent-soft' : ''}`}
              aria-current={row.is_me ? 'true' : undefined}
            >
              <td className="py-2.5 pr-3 font-mono">
                <span className="inline-flex items-center gap-1">
                  {row.position === 1 && row.points > 0 ? (
                    <Crown aria-hidden="true" className="size-3.5 text-warning" />
                  ) : null}
                  {row.position}
                </span>
              </td>
              <td className="py-2.5 pr-3">
                <span className="text-fg">{row.display_name}</span>
                {row.is_me ? <span className="ml-2 font-mono text-xs text-accent">(tú)</span> : null}
                <span className="block font-mono text-xs text-fg-muted">@{row.username}</span>
              </td>
              <td className="py-2.5 pr-3 text-right font-mono">{row.challenges_completed}</td>
              <td className="py-2.5 text-right font-mono text-fg">{row.points}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
