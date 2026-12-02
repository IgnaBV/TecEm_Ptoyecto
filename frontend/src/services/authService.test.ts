import { describe, expect, it } from 'vitest'
import { csrfStore } from './apiClient.ts'
import { apiError, authResponse, CSRF_TOKEN, mockApi, userPublic } from '../test/authFixtures.ts'
import { jsonResponse } from '../test/fixtures.ts'
import * as authService from './authService.ts'
import { describeAuthError, isUnauthorizedError } from './authService.ts'

const REGISTER_INPUT = {
  display_name: 'Ana',
  username: 'ana.lopez',
  email: 'ana@example.com',
  password: 'frase de paso larga',
}

describe('authService', () => {
  it('register envía el cuerpo y guarda el token CSRF en memoria', async () => {
    const fetchMock = mockApi({
      'POST /auth/register': () => jsonResponse(authResponse(), 201),
    })
    const response = await authService.register(REGISTER_INPUT)
    expect(response.user.username).toBe('ana.lopez')
    expect(csrfStore.get()).toBe(CSRF_TOKEN)
    const [, init] = fetchMock.mock.calls[0] ?? []
    expect(JSON.parse(String(init?.body))).toMatchObject({ username: 'ana.lopez' })
    expect(init?.credentials).toBe('include')
  })

  it('login guarda el token CSRF y logout lo borra', async () => {
    mockApi({
      'POST /auth/login': () => jsonResponse(authResponse()),
      'POST /auth/logout': () => new Response(null, { status: 204 }),
    })
    await authService.login({ email: 'ana@example.com', password: 'contraseña-larga' })
    expect(csrfStore.get()).toBe(CSRF_TOKEN)
    await authService.logout()
    expect(csrfStore.get()).toBeNull()
  })

  it('logout borra el token CSRF aunque el servidor falle', async () => {
    mockApi({ 'POST /auth/logout': () => apiError('csrf_failed', 403) })
    csrfStore.set('algo')
    await expect(authService.logout()).rejects.toBeDefined()
    expect(csrfStore.get()).toBeNull()
  })

  it('me, getProfile y updateProfile usan las rutas del contrato', async () => {
    const fetchMock = mockApi({
      'GET /auth/me': () => jsonResponse(authResponse()),
      'GET /users/me': () => jsonResponse(userPublic({ display_name: 'Ana' })),
      'PATCH /users/me': () => jsonResponse(userPublic({ display_name: 'Ana B' })),
    })
    expect((await authService.me()).user.id).toBe(7)
    expect((await authService.getProfile()).display_name).toBe('Ana')
    const updated = await authService.updateProfile('Ana B')
    expect(updated.display_name).toBe('Ana B')
    expect(fetchMock.mock.calls.at(-1)?.[1]?.method).toBe('PATCH')
  })

  it('rechaza respuestas que no cumplen el contrato', async () => {
    mockApi({ 'GET /auth/me': () => jsonResponse({ hola: 1 }) })
    const error = await authService.me().catch((e: unknown) => e)
    expect(error).toBeInstanceOf(Error)
    expect(csrfStore.get()).toBeNull()
  })
})

describe('describeAuthError', () => {
  it.each([
    ['username_taken', /nombre de usuario ya está en uso/],
    ['email_taken', /correo electrónico/],
    ['invalid_credentials', /Correo o contraseña incorrectos/],
    ['account_disabled', /desactivada/],
    ['auth_rate_limited', /demasiados intentos/],
    ['csrf_failed', /sesión de seguridad/],
  ])('traduce el código %s', async (code, message) => {
    mockApi({ 'POST /auth/login': () => apiError(code, 400) })
    const error = await authService.login({ email: 'a@b.c', password: 'x' }).catch((e: unknown) => e)
    expect(describeAuthError(error)).toMatch(message)
  })

  it('usa un mensaje de revisión para errores 422', async () => {
    mockApi({ 'POST /auth/register': () => jsonResponse({ detail: [{ msg: 'x' }] }, 422) })
    const error = await authService.register(REGISTER_INPUT).catch((e: unknown) => e)
    expect(describeAuthError(error)).toMatch(/Revisa los datos/)
    expect(describeAuthError(new Error('x'))).toBe('Ha ocurrido un error inesperado.')
  })

  it('isUnauthorizedError solo es true para 401', async () => {
    mockApi({ 'GET /auth/me': () => apiError('not_authenticated', 401) })
    const error = await authService.me().catch((e: unknown) => e)
    expect(isUnauthorizedError(error)).toBe(true)
    expect(isUnauthorizedError(new Error('x'))).toBe(false)
  })
})
