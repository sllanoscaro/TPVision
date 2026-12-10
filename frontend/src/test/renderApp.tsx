import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router'
import { vi } from 'vitest'
import { App } from '../App'
import { AuthProvider } from '../auth/AuthContext'

/** Estado de la sesión según el backend simulado. */
export type MeState = 'authenticated' | 'anonymous' | 'forbidden' | 'down'

export const TEST_USER = { email: 'ana@example.com', name: 'Ana Pérez' }

export function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

/** Solicitud recibida por el backend simulado. */
export type FakeRequest = { url: URL; method: string; body: unknown }

/** Ruta del backend simulado: `GET /api/customers/` (sin query) y su respuesta. */
export type FakeRoutes = Record<string, (request: FakeRequest) => Response | [number, unknown] | unknown>

/**
 * Reemplaza fetch por un backend simulado:
 * - GET /api/me/ responde según `me`.
 * - DELETE de la sesión de allauth la cierra (responde 401, como allauth).
 * - `routes` responde las llamadas de negocio por "MÉTODO /ruta/". Un handler
 *   puede devolver un Response, un par [estado, cuerpo] o el cuerpo (200).
 */
export function mockBackend(initial: MeState, routes: FakeRoutes = {}) {
  const backend = {
    me: initial,
    routes,
    requests: [] as { url: string; method: string; body?: unknown }[],
  }
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    backend.requests.push(body === undefined ? { url, method } : { url, method, body })
    if (backend.me === 'down') throw new TypeError('Failed to fetch')

    const parsed = new URL(url, 'http://localhost:5173')
    const handler = backend.routes[`${method} ${parsed.pathname}`]
    if (handler) {
      if (backend.me !== 'authenticated') return json(backend.me === 'forbidden' ? 403 : 401, { detail: 'Sin acceso.' })
      const result = await handler({ url: parsed, method, body })
      if (result instanceof Response) return result
      if (Array.isArray(result) && result.length === 2 && typeof result[0] === 'number') {
        return result[1] === null ? new Response(null, { status: result[0] }) : json(result[0], result[1])
      }
      return json(200, result)
    }

    if (url === '/api/me/') {
      if (backend.me === 'authenticated') return json(200, TEST_USER)
      if (backend.me === 'forbidden') return json(403, { detail: 'Esta cuenta no tiene acceso.' })
      return json(401, { detail: 'Las credenciales de autenticación no se proveyeron.' })
    }
    if (url === '/_allauth/browser/v1/auth/session' && method === 'DELETE') {
      backend.me = 'anonymous'
      return json(401, { status: 401, meta: { is_authenticated: false } })
    }
    return json(404, {})
  })
  vi.stubGlobal('fetch', fetchMock)
  return backend
}

function CurrentPath() {
  const location = useLocation()
  return <span data-testid="ruta">{location.pathname + location.search}</span>
}

/** `path` puede llevar estado de navegación, por ejemplo un aviso (`{ pathname, state: { flash } }`). */
export function renderApp(path: string | { pathname: string; state?: unknown } = '/') {
  const user = userEvent.setup()
  const result = render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
      <CurrentPath />
    </MemoryRouter>,
  )
  return { user, ...result }
}

export function currentPath(): string {
  return screen.getByTestId('ruta').textContent ?? ''
}
