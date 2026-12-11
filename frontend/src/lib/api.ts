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

export async function request(url: string, init: RequestInit = {}): Promise<Response> {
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

// --- API de negocio (JSON) ----------------------------------------------------

/** Errores por campo. Las líneas de un pedido usan rutas como "lines.0.quantity". */
export type FieldErrors = Record<string, string[]>

/** Clave de los errores que no pertenecen a un campo (por ejemplo, un 409). */
export const FORM_ERRORS = '_form'

/** El backend rechazó la solicitud (400, 404, 409...). */
export class ApiError extends Error {
  readonly status: number
  readonly code?: string
  readonly fieldErrors: FieldErrors
  /** Cuerpo de la respuesta, para datos extra (por ejemplo `duplicate_of`). */
  readonly body: unknown

  constructor(status: number, message: string, options: { code?: string; fieldErrors?: FieldErrors; body?: unknown } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = options.code
    this.fieldErrors = options.fieldErrors ?? {}
    this.body = options.body
  }
}

const GENERIC_ERROR = 'No se pudo completar la acción. Revisa los datos e inténtalo de nuevo.'

/**
 * Aplana los errores de DRF a rutas de campo:
 * `{"lines": {"0": {"quantity": ["…"]}}}` → `{"lines.0.quantity": ["…"]}`.
 * `non_field_errors` y `detail` quedan bajo FORM_ERRORS (o bajo el campo padre).
 */
export function flattenErrors(body: unknown, prefix = ''): FieldErrors {
  const errors: FieldErrors = {}
  const add = (key: string, messages: string[]) => {
    errors[key] = [...(errors[key] ?? []), ...messages]
  }
  if (typeof body === 'string') {
    add(prefix || FORM_ERRORS, [body])
  } else if (Array.isArray(body)) {
    if (body.every((item) => typeof item === 'string')) {
      add(prefix || FORM_ERRORS, body as string[])
    } else {
      body.forEach((item, index) => Object.assign(errors, flattenErrors(item, prefix ? `${prefix}.${index}` : String(index))))
    }
  } else if (body && typeof body === 'object') {
    for (const [key, value] of Object.entries(body)) {
      // Datos extra de un 409, no errores de un campo.
      if (key === 'code' || key === 'duplicate_of' || key === 'shortages' || key === 'in_warehouse') continue
      const general = key === 'non_field_errors' || key === 'detail'
      const path = general ? prefix || FORM_ERRORS : prefix ? `${prefix}.${key}` : key
      for (const [field, messages] of Object.entries(flattenErrors(value, path))) add(field, messages)
    }
  }
  return errors
}

let onUnauthorized: () => void = () => undefined

/** La sesión registra aquí cómo reaccionar si el backend responde 401 o 403. */
export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler
}

type JsonInit = { method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'; body?: unknown }

/** Solicitud JSON al backend. Envía el token CSRF en toda escritura. */
export async function apiRequest<T>(url: string, { method = 'GET', body }: JsonInit = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (method !== 'GET') headers['X-CSRFToken'] = getCsrfToken()
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await request(url, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (response.status === 204) return undefined as T
  const data: unknown = await response.json().catch(() => null)
  if (response.ok) return data as T

  if (response.status === 401 || response.status === 403) {
    onUnauthorized()
    throw new ApiError(response.status, 'Tu sesión no está activa. Vuelve a ingresar.')
  }
  const fieldErrors = flattenErrors(data)
  const record = (data ?? {}) as { detail?: unknown; code?: unknown }
  const message =
    typeof record.detail === 'string'
      ? record.detail
      : response.status === 404
        ? 'No se encontró lo que buscas. Puede que se haya eliminado.'
        : GENERIC_ERROR
  return Promise.reject(
    new ApiError(response.status, message, {
      code: typeof record.code === 'string' ? record.code : undefined,
      fieldErrors,
      body: data,
    }),
  )
}

/** Arma "?a=1&b=2" omitiendo los valores vacíos. */
export function query(params: Record<string, string | number | boolean | null | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '' || value === false) continue
    search.set(key, value === true ? '1' : String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}
