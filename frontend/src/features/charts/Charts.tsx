/**
 * Gráficas SVG ligeras del dashboard y del Laboratorio IA (Fase 8), sin dependencias.
 *
 * Reglas: solo colores de la paleta (acento para la serie principal, `fg-muted` para la
 * secundaria, estados solo cuando el dato ES un estado). Cada gráfica es un `<figure>`
 * con `role="img"`, un `aria-label` que resume el dato y una tabla oculta con los valores.
 * Las barras y líneas aparecen con animación, desactivada con `prefers-reduced-motion`.
 */
import { useId, useState } from 'react'
import { CHART_COLORS } from './chartColors.ts'


function niceMax(value: number): number {
  if (value <= 0) return 1
  const exp = 10 ** Math.floor(Math.log10(value))
  const fraction = value / exp
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10
  return nice * exp
}

interface SrTableProps {
  caption: string
  headers: string[]
  rows: (string | number)[][]
}

function SrTable({ caption, headers, rows }: SrTableProps) {
  return (
    <table className="sr-only">
      <caption>{caption}</caption>
      <thead>
        <tr>
          {headers.map((header) => (
            <th key={header} scope="col">
              {header}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => (
          <tr key={index}>
            {row.map((cell, cellIndex) => (
              <td key={cellIndex}>{cell}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

// ---------------------------------------------------------------------------
// Línea / área
// ---------------------------------------------------------------------------
export interface LinePoint {
  label: string
  value: number
}

interface AreaChartProps {
  title: string
  points: LinePoint[]
  unit?: string
  height?: number
}

export function AreaChart({ title, points, unit = '', height = 180 }: AreaChartProps) {
  const gradientId = useId()
  const [hover, setHover] = useState<number | null>(null)
  const width = 560
  const pad = { top: 12, right: 12, bottom: 26, left: 40 }
  const innerW = width - pad.left - pad.right
  const innerH = height - pad.top - pad.bottom
  const max = niceMax(Math.max(0, ...points.map((point) => point.value)))
  const x = (index: number) =>
    pad.left + (points.length <= 1 ? innerW / 2 : (index / (points.length - 1)) * innerW)
  const y = (value: number) => pad.top + innerH - (value / max) * innerH
  const path = points.map((point, index) => `${index ? 'L' : 'M'}${x(index)},${y(point.value)}`).join(' ')
  const area = points.length
    ? `${path} L${x(points.length - 1)},${pad.top + innerH} L${x(0)},${pad.top + innerH} Z`
    : ''
  const last = points.at(-1)
  const summary = last
    ? `${title}: ${points.length} puntos, último valor ${last.value}${unit} (${last.label}).`
    : `${title}: sin datos.`
  const ticks = [0, 0.5, 1].map((fraction) => Math.round(max * fraction))
  const labelEvery = Math.max(1, Math.ceil(points.length / 6))

  return (
    <figure className="w-full">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={summary} className="h-auto w-full overflow-visible">
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={CHART_COLORS.accent} stopOpacity="0.45" />
            <stop offset="100%" stopColor={CHART_COLORS.accent} stopOpacity="0" />
          </linearGradient>
        </defs>
        {ticks.map((tick) => (
          <g key={tick}>
            <line x1={pad.left} x2={width - pad.right} y1={y(tick)} y2={y(tick)} stroke={CHART_COLORS.line} strokeDasharray="3 4" />
            <text x={pad.left - 8} y={y(tick) + 4} textAnchor="end" className="fill-fg-muted font-mono text-[10px]">
              {tick}
            </text>
          </g>
        ))}
        {points.length ? (
          <>
            <path d={area} fill={`url(#${gradientId})`} className="animate-fade-in" />
            <path
              d={path}
              fill="none"
              stroke={CHART_COLORS.accent}
              strokeWidth="2.5"
              strokeLinejoin="round"
              strokeLinecap="round"
              pathLength={1}
              strokeDasharray="1"
              className="[animation:draw_1.1s_ease-out_both] motion-reduce:[animation:none]"
              style={{ strokeDashoffset: 0 }}
            />
          </>
        ) : (
          <text x={width / 2} y={height / 2} textAnchor="middle" className="fill-fg-muted text-xs">
            Sin datos todavía
          </text>
        )}
        {points.map((point, index) => (
          <g key={`${point.label}-${index}`}>
            <circle
              cx={x(index)}
              cy={y(point.value)}
              r={hover === index ? 5 : 3.5}
              fill="var(--color-surface)"
              stroke={CHART_COLORS.accent}
              strokeWidth="2"
              className="transition-[r]"
            />
            <rect
              x={x(index) - innerW / Math.max(2, points.length * 2)}
              y={pad.top}
              width={innerW / Math.max(1, points.length)}
              height={innerH}
              fill="transparent"
              onPointerEnter={() => setHover(index)}
              onPointerLeave={() => setHover(null)}
            />
            {index % labelEvery === 0 || index === points.length - 1 ? (
              <text x={x(index)} y={height - 6} textAnchor="middle" className="fill-fg-muted font-mono text-[10px]">
                {point.label}
              </text>
            ) : null}
          </g>
        ))}
        {hover !== null && points[hover] ? (
          <g pointerEvents="none">
            <rect
              x={Math.min(width - 120, Math.max(pad.left, x(hover) - 55))}
              y={Math.max(0, y(points[hover].value) - 36)}
              width="110"
              height="24"
              rx="6"
              fill="var(--color-surface-overlay)"
            />
            <text
              x={Math.min(width - 65, Math.max(pad.left + 55, x(hover)))}
              y={Math.max(16, y(points[hover].value) - 20)}
              textAnchor="middle"
              className="fill-fg font-mono text-[11px]"
            >
              {`${points[hover].value}${unit} · ${points[hover].label}`}
            </text>
          </g>
        ) : null}
      </svg>
      <SrTable caption={title} headers={['Fecha', 'Valor']} rows={points.map((point) => [point.label, point.value])} />
    </figure>
  )
}

// ---------------------------------------------------------------------------
// Barras horizontales
// ---------------------------------------------------------------------------
export interface BarDatum {
  label: string
  value: number
  /** Texto a la derecha (por defecto el valor). */
  display?: string
  tone?: keyof typeof CHART_COLORS
  hint?: string
}

interface HBarChartProps {
  title: string
  data: BarDatum[]
  max?: number
}

export function HBarChart({ title, data, max }: HBarChartProps) {
  const top = max ?? Math.max(0, ...data.map((item) => item.value))
  const summary = `${title}: ${data.map((item) => `${item.label} ${item.display ?? item.value}`).join(', ')}.`
  return (
    <figure className="w-full">
      <ul role="img" aria-label={summary} className="stagger flex flex-col gap-2.5">
        {data.map((item) => {
          const percent = top > 0 ? Math.max(0, Math.min(100, (item.value / top) * 100)) : 0
          return (
            <li key={item.label} className="grid grid-cols-[minmax(0,9rem)_1fr_auto] items-center gap-3 sm:grid-cols-[minmax(0,12rem)_1fr_auto]">
              <span className="truncate font-mono text-xs text-fg-muted" title={item.hint ?? item.label}>
                {item.label}
              </span>
              <span className="relative h-2.5 overflow-hidden rounded-full bg-surface-overlay/70">
                <span
                  className="absolute inset-y-0 left-0 origin-left rounded-full [animation:bar-grow_0.8s_cubic-bezier(0.22,1,0.36,1)_both] motion-reduce:[animation:none]"
                  style={{ width: `${percent}%`, background: CHART_COLORS[item.tone ?? 'accent'] }}
                />
              </span>
              <span className="font-mono text-xs text-fg tabular-nums">{item.display ?? item.value}</span>
            </li>
          )
        })}
      </ul>
      <SrTable caption={title} headers={['Elemento', 'Valor']} rows={data.map((item) => [item.label, item.display ?? item.value])} />
    </figure>
  )
}

// ---------------------------------------------------------------------------
// Columnas (con dos series opcionales apiladas)
// ---------------------------------------------------------------------------
export interface ColumnDatum {
  label: string
  primary: number
  secondary?: number
  title?: string
}

interface ColumnChartProps {
  title: string
  data: ColumnDatum[]
  primaryLabel: string
  secondaryLabel?: string
  height?: number
}

export function ColumnChart({ title, data, primaryLabel, secondaryLabel, height = 190 }: ColumnChartProps) {
  const width = 560
  const pad = { top: 10, right: 8, bottom: 26, left: 34 }
  const innerW = width - pad.left - pad.right
  const innerH = height - pad.top - pad.bottom
  const max = niceMax(Math.max(0, ...data.map((item) => item.primary + (item.secondary ?? 0))))
  const slot = innerW / Math.max(1, data.length)
  const barW = Math.min(28, slot * 0.6)
  const scale = (value: number) => (value / max) * innerH
  const summary = `${title}: ${data.map((item) => `${item.label} ${item.primary}${item.secondary !== undefined ? `/${item.secondary}` : ''}`).join(', ')}.`

  return (
    <figure className="w-full">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={summary} className="h-auto w-full">
        {[0, 0.5, 1].map((fraction) => {
          const yy = pad.top + innerH - fraction * innerH
          return (
            <g key={fraction}>
              <line x1={pad.left} x2={width - pad.right} y1={yy} y2={yy} stroke={CHART_COLORS.line} strokeDasharray="3 4" />
              <text x={pad.left - 6} y={yy + 4} textAnchor="end" className="fill-fg-muted font-mono text-[10px]">
                {Math.round(max * fraction)}
              </text>
            </g>
          )
        })}
        {data.map((item, index) => {
          const cx = pad.left + slot * index + slot / 2
          const hPrimary = scale(item.primary)
          const hSecondary = scale(item.secondary ?? 0)
          const base = pad.top + innerH
          return (
            <g key={item.label} className="animate-fade-up" style={{ animationDelay: `${index * 40}ms` }}>
              <title>{`${item.title ?? item.label}: ${primaryLabel} ${item.primary}${secondaryLabel ? ` · ${secondaryLabel} ${item.secondary ?? 0}` : ''}`}</title>
              <rect x={cx - barW / 2} y={base - hPrimary} width={barW} height={hPrimary} rx="3" fill={CHART_COLORS.accent} />
              {hSecondary > 0 ? (
                <rect
                  x={cx - barW / 2}
                  y={base - hPrimary - hSecondary}
                  width={barW}
                  height={hSecondary}
                  rx="3"
                  fill={CHART_COLORS.danger}
                  opacity="0.85"
                />
              ) : null}
              <text x={cx} y={height - 8} textAnchor="middle" className="fill-fg-muted font-mono text-[10px]">
                {item.label}
              </text>
            </g>
          )
        })}
      </svg>
      <figcaption className="mt-2 flex flex-wrap gap-4 font-mono text-[11px] text-fg-muted">
        <span className="inline-flex items-center gap-1.5">
          <span aria-hidden="true" className="size-2.5 rounded-sm bg-accent" />
          {primaryLabel}
        </span>
        {secondaryLabel ? (
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden="true" className="size-2.5 rounded-sm bg-danger" />
            {secondaryLabel}
          </span>
        ) : null}
      </figcaption>
      <SrTable
        caption={title}
        headers={['Elemento', primaryLabel, ...(secondaryLabel ? [secondaryLabel] : [])]}
        rows={data.map((item) => [item.title ?? item.label, item.primary, ...(secondaryLabel ? [item.secondary ?? 0] : [])])}
      />
    </figure>
  )
}

// ---------------------------------------------------------------------------
// Anillo (donut)
// ---------------------------------------------------------------------------
export interface DonutSlice {
  label: string
  value: number
  tone: keyof typeof CHART_COLORS
}

interface DonutChartProps {
  title: string
  slices: DonutSlice[]
  centerLabel: string
  centerValue: string
}

export function DonutChart({ title, slices, centerLabel, centerValue }: DonutChartProps) {
  const total = slices.reduce((sum, slice) => sum + slice.value, 0)
  const radius = 52
  const circumference = 2 * Math.PI * radius
  const lengths = slices.map((slice) => (total > 0 ? (slice.value / total) * circumference : 0))
  const offsets = lengths.map((_, index) => lengths.slice(0, index).reduce((sum, value) => sum + value, 0))
  const summary = `${title}: ${slices.map((slice) => `${slice.label} ${slice.value}`).join(', ')}.`
  return (
    <figure className="flex flex-col items-center gap-4 sm:flex-row sm:items-center">
      <svg viewBox="0 0 140 140" role="img" aria-label={summary} className="size-36 shrink-0 -rotate-90">
        <circle cx="70" cy="70" r={radius} fill="none" stroke="var(--color-surface-overlay)" strokeWidth="14" />
        {total > 0
          ? slices.map((slice, index) => {
              const length = lengths[index] ?? 0
              const offset = offsets[index] ?? 0
              const dash = `${length} ${circumference - length}`
              const element = (
                <circle
                  key={slice.label}
                  cx="70"
                  cy="70"
                  r={radius}
                  fill="none"
                  stroke={CHART_COLORS[slice.tone]}
                  strokeWidth="14"
                  strokeDasharray={dash}
                  strokeDashoffset={-offset}
                  className="transition-[stroke-dasharray] duration-700"
                />
              )
              return element
            })
          : null}
        <g className="rotate-90 [transform-origin:70px_70px]">
          <text x="70" y="68" textAnchor="middle" className="fill-fg text-[22px] font-bold">
            {centerValue}
          </text>
          <text x="70" y="86" textAnchor="middle" className="fill-fg-muted font-mono text-[9px]">
            {centerLabel}
          </text>
        </g>
      </svg>
      <figcaption>
        <ul className="flex flex-col gap-1.5 font-mono text-xs">
          {slices.map((slice) => (
            <li key={slice.label} className="flex items-center gap-2">
              <span aria-hidden="true" className="size-2.5 rounded-full" style={{ background: CHART_COLORS[slice.tone] }} />
              <span className="text-fg-muted">{slice.label}</span>
              <span className="text-fg tabular-nums">{slice.value}</span>
            </li>
          ))}
        </ul>
      </figcaption>
    </figure>
  )
}

// ---------------------------------------------------------------------------
// Mapa de calor (matriz de confusión)
// ---------------------------------------------------------------------------
interface HeatmapProps {
  title: string
  labels: string[]
  matrix: number[][]
}

export function Heatmap({ title, labels, matrix }: HeatmapProps) {
  const max = Math.max(1, ...matrix.flat())
  const correct = matrix.reduce((sum, row, index) => sum + (row[index] ?? 0), 0)
  const total = matrix.flat().reduce((sum, value) => sum + value, 0)
  const summary = `${title}: ${correct} de ${total} aciertos en la diagonal.`
  return (
    <figure className="w-full overflow-x-auto">
      <table aria-label={summary} className="mx-auto border-separate border-spacing-0.5 font-mono text-[10px]">
        <caption className="sr-only">{summary}</caption>
        <thead>
          <tr>
            <th scope="col" className="p-1 text-left text-fg-muted">
              real \ predicho
            </th>
            {labels.map((label) => (
              <th key={label} scope="col" className="h-24 w-8 p-0 align-bottom text-fg-muted">
                <span className="inline-block origin-bottom-left translate-x-3 -rotate-60 whitespace-nowrap">{label}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matrix.map((row, rowIndex) => (
            <tr key={labels[rowIndex] ?? rowIndex}>
              <th scope="row" className="pr-2 text-right font-normal whitespace-nowrap text-fg-muted">
                {labels[rowIndex]}
              </th>
              {row.map((value, colIndex) => {
                const intensity = value / max
                const diagonal = rowIndex === colIndex
                return (
                  <td
                    key={colIndex}
                    title={`${labels[rowIndex]} → ${labels[colIndex]}: ${value}`}
                    className="size-8 rounded-sm text-center tabular-nums transition-transform hover:scale-110"
                    style={{
                      background: diagonal
                        ? `rgb(204 148 123 / ${0.15 + intensity * 0.85})`
                        : value > 0
                          ? `rgb(224 122 110 / ${0.12 + intensity * 0.7})`
                          : 'rgb(58 60 59 / 0.35)',
                      color: diagonal && intensity > 0.5 ? 'var(--color-on-accent)' : 'var(--color-fg)',
                    }}
                  >
                    {value || ''}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}
