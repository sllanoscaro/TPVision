import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router'
import { vi } from 'vitest'
import { App } from '../App'
import { AuthProvider } from '../auth/AuthContext'

/** Estado de la sesión según el backend simulado. */
export type MeState = 'authenticated' | 'anonymous' | 'forbidden' | 'down'

export const TEST_USER = { email: 'ana@example.com', name: 'Ana Pérez' }

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

/**
 * Reemplaza fetch por un backend simulado:
 * - GET /api/me/ responde según `me`.
 * - DELETE de la sesión de allauth la cierra (responde 401, como allauth).
 */
export function mockBackend(initial: MeState) {
  const backend = {
    me: initial,
    requests: [] as { url: string; method: string }[],
  }
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    backend.requests.push({ url, method })
    if (backend.me === 'down') throw new TypeError('Failed to fetch')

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

export function renderApp(path = '/') {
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
