import { describe, expect, it } from 'vitest'
import { validateDisplayName, validateEmail, validateNewPassword, validateUsername } from './validation.ts'

describe('validación de cuenta', () => {
  it.each(['ana', 'ana.lopez', 'a_b-c.9', 'a'.repeat(30)])('acepta el usuario %s', (value) => {
    expect(validateUsername(value)).toBeNull()
  })

  it.each(['ab', 'Ana Lopez', 'ana!', '-ana', 'ana-', 'a'.repeat(31)])('rechaza el usuario %s', (value) => {
    expect(validateUsername(value)).not.toBeNull()
  })

  it('normaliza mayúsculas y espacios del usuario antes de validar', () => {
    expect(validateUsername('  ANA.Lopez ')).toBeNull()
  })

  it('valida correos y pide el campo cuando está vacío', () => {
    expect(validateEmail('ana@example.com')).toBeNull()
    expect(validateEmail('ana@example')).not.toBeNull()
    expect(validateEmail('   ')).toBe('Escribe tu correo electrónico.')
  })

  it('exige entre 12 y 128 caracteres en la contraseña, contando puntos de código', () => {
    expect(validateNewPassword('a'.repeat(11), 'ana', 'a@b.c')).not.toBeNull()
    expect(validateNewPassword('a'.repeat(12), 'ana', 'a@b.c')).toBeNull()
    expect(validateNewPassword('a'.repeat(128), 'ana', 'a@b.c')).toBeNull()
    expect(validateNewPassword('a'.repeat(129), 'ana', 'a@b.c')).not.toBeNull()
    expect(validateNewPassword('ñ'.repeat(12), 'ana', 'a@b.c')).toBeNull()
  })

  it('rechaza una contraseña igual al usuario o al correo, sin distinguir mayúsculas', () => {
    expect(validateNewPassword('ANA.LOPEZ', 'ana.lopez', 'a@b.c')).not.toBeNull()
    expect(validateNewPassword('A@B.C', 'ana', 'a@b.c')).not.toBeNull()
  })

  it('valida el nombre visible: 1 a 60 caracteres y sin control', () => {
    expect(validateDisplayName('   ')).not.toBeNull()
    expect(validateDisplayName('Ana López')).toBeNull()
    expect(validateDisplayName('a'.repeat(61))).not.toBeNull()
    expect(validateDisplayName('Ana\u0007')).not.toBeNull()
  })
})
