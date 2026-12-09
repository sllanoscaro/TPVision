/**
 * Comunicación con el backend. Todo pasa por el mismo origen
 * (http://localhost:5173); Vite reenvía /api, /_allauth y /accounts a Django.
 */

export const LOGIN_PATH = '/ingreso'
const SESSION_URL = '/_allauth/browser/v1/auth/session'
const PROVIDER_REDIRECT_URL = '/_allauth/browser/v1/auth/provider/redirect'
const ME_URL = '/api/me/'

export type User = {
  email: string
  name: string
}

export type MeResult =
  | { status: 'authenticated'; user: User }
  | { status: 'anonymous' }
  | { status: 'forbidden' }

/** El servidor no respondió o respondió con un error propio (5xx). */
export class ServerUnavailableError extends Error {
  constructor(cause?: unknown) {
    super('No se pudo conectar con el servidor.', { cause })
    this.name = 'ServerUnavailableError'
  }
}

export function getCsrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)
  return match ? decodeURIComponent(match[1]) : ''
}

async function request(url: string, init: RequestInit = {}): Promise<Response> {
  let response: Response
  try {
    response = await fetch(url, {
      credentials: 'same-origin',
      ...init,
      headers: { Accept: 'application/json', ...init.headers },
    })
  } catch (error) {
    throw new ServerUnavailableError(error)
  }
  if (response.status >= 500) throw new ServerUnavailableError(response.status)
  return response
}

/**
 * Consulta quién es la persona conectada. El backend responde 401 sin sesión
 * y 403 si la cuenta ya no está autorizada. También entrega la cookie CSRF.
 */
export async function fetchMe(): Promise<MeResult> {
  const response = await request(ME_URL)
  if (response.status === 200) {
    return { status: 'authenticated', user: (await response.json()) as User }
  }
  if (response.status === 401) return { status: 'anonymous' }
  if (response.status === 403) return { status: 'forbidden' }
  throw new ServerUnavailableError(response.status)
}

/** Cierra la sesión de Django. allauth responde 401 cuando ya no hay sesión. */
export async function logout(): Promise<void> {
  const response = await request(SESSION_URL, {
    method: 'DELETE',
    headers: { 'X-CSRFToken': getCsrfToken() },
  })
  if (response.status !== 200 && response.status !== 401) {
    throw new ServerUnavailableError(response.status)
  }
}

/**
 * Inicia el flujo OAuth con Google. Es una navegación completa (formulario
 * POST): Django redirige a Google y Google devuelve a /ingreso, con
 * ?error=<código> si no se inició la sesión.
 */
export function startGoogleLogin(): void {
  const form = document.createElement('form')
  form.method = 'POST'
  form.action = PROVIDER_REDIRECT_URL
  form.hidden = true
  const fields = {
    provider: 'google',
    process: 'login',
    callback_url: LOGIN_PATH,
    csrfmiddlewaretoken: getCsrfToken(),
  }
  for (const [name, value] of Object.entries(fields)) {
    const input = document.createElement('input')
    input.type = 'hidden'
    input.name = name
    input.value = value
    form.append(input)
  }
  document.body.append(form)
  form.submit()
}
