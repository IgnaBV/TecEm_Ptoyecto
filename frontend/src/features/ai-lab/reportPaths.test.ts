import { describe, expect, it } from 'vitest'
import { adaptiveComparison, confusion, difficultyBonusPct, num, pick } from './reportPaths.ts'

describe('reportPaths', () => {
  it('pick y num leen rutas anidadas de forma defensiva', () => {
    const report = { a: { b: { c: 0.5, s: 'x', n: Number.NaN } } }
    expect(pick(report, 'a.b.c')).toBe(0.5)
    expect(pick(report, 'a.z.c')).toBeUndefined()
    expect(num(report, 'a.b.c')).toBe(0.5)
    expect(num(report, 'a.b.s')).toBeNull()
    expect(num(report, 'a.b.n')).toBeNull()
    expect(num(null, 'a')).toBeNull()
  })

  it('confusion valida la forma de la matriz', () => {
    expect(confusion({ m: { labels: ['a'], matrix: [[1]] } }, 'm')).toEqual({ labels: ['a'], matrix: [[1]] })
    expect(confusion({ m: { labels: ['a'], matrix: [['x']] } }, 'm')).toBeNull()
    expect(confusion({}, 'm')).toBeNull()
  })

  it('adaptiveComparison pone primero el modelo elegido y luego las baselines', () => {
    const rows = adaptiveComparison({
      summary: { cv: { rmse: { mean: 0.8 }, mae: { mean: 0.6 }, r2: { mean: 0.7 } } },
      cv: { baselines: { linear_regression: { cv: { mean: { rmse: 1, mae: 0.9, r2: 0.4 } } } } },
    })
    expect(rows.map((row) => row.name)).toEqual(['Gradient Boosting (elegido)', 'Regresión lineal'])
    expect(rows[0]).toMatchObject({ rmse: 0.8, r2: 0.7 })
    expect(adaptiveComparison({})).toHaveLength(1)
  })

  it('difficultyBonusPct replica la política v1.0 (máximo 25 %)', () => {
    expect(difficultyBonusPct(1)).toBe(0)
    expect(difficultyBonusPct(3)).toBeCloseTo(0.125)
    expect(difficultyBonusPct(10)).toBe(0.25)
    expect(difficultyBonusPct(0.5)).toBe(0)
  })
})
