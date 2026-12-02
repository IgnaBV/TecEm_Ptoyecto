import { describe, expect, it } from 'vitest'
import { DEFAULT_AFTER_LOGIN, loginPathFor, safeNextPath } from './nextPath.ts'

describe('safeNextPath', () => {
  it.each(['/perfil', '/ranking', '/laboratorio?tab=1', '/progreso/semana'])('acepta la ruta interna %s', (path) => {
    expect(safeNextPath(path)).toBe(path)
  })

  it.each([
    ['URL externa', 'https://evil.example'],
    ['doble barra', '//evil.example'],
    ['barra y barra invertida', '/\\evil.example'],
    ['barra invertida', '\\\\evil.example'],
    ['sin barra inicial', 'perfil'],
    ['con salto de línea', '/perfil\nx'],
    ['vuelve a acceso', '/acceso?next=/perfil'],
    ['vacío', ''],
    ['ausente', null],
  ])('rechaza %s', (_label, value) => {
    expect(safeNextPath(value)).toBe(DEFAULT_AFTER_LOGIN)
  })

  it('loginPathFor codifica la ruta de retorno', () => {
    expect(loginPathFor('/ranking?x=1')).toBe('/acceso?next=%2Franking%3Fx%3D1')
    expect(loginPathFor('//evil.example')).toBe('/acceso?next=%2F')
  })
})
