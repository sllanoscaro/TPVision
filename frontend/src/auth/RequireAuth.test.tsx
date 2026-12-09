import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { currentPath, mockBackend, renderApp } from '../test/renderApp'

const loginButton = () => screen.findByRole('button', { name: 'Continuar con Google' })

describe('protección de rutas', () => {
  it('muestra el estado de carga mientras consulta la sesión', async () => {
    mockBackend('authenticated')
    renderApp('/')

    expect(screen.getByRole('status')).toHaveTextContent('Cargando…')
    expect(screen.getByRole('progressbar', { name: 'Cargando' })).toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 1, name: 'Inicio' })).toBeInTheDocument()
  })

  it('sin sesión, una pantalla interna muestra la pantalla de ingreso', async () => {
    mockBackend('anonymous')
    renderApp('/pedidos')

    expect(await loginButton()).toBeInTheDocument()
    expect(currentPath()).toBe('/ingreso')
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('con sesión, muestra la pantalla pedida con la navegación', async () => {
    mockBackend('authenticated')
    renderApp('/clientes')

    expect(await screen.findByRole('heading', { level: 1, name: 'Clientes' })).toBeInTheDocument()
    expect(currentPath()).toBe('/clientes')
    expect(screen.getByRole('button', { name: 'Cerrar sesión' })).toBeInTheDocument()
  })

  it('con sesión, la recarga mantiene a la persona en la aplicación', async () => {
    mockBackend('authenticated')
    const first = renderApp('/inventario')
    expect(await screen.findByRole('heading', { level: 1, name: 'Inventario' })).toBeInTheDocument()

    first.unmount()
    renderApp('/inventario')

    expect(await screen.findByRole('heading', { level: 1, name: 'Inventario' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Continuar con Google' })).not.toBeInTheDocument()
  })

  it('si la sesión expira, al usar otra pantalla interna muestra el ingreso', async () => {
    const backend = mockBackend('authenticated')
    const { user } = renderApp('/')
    await screen.findByRole('heading', { level: 1, name: 'Inicio' })

    backend.me = 'anonymous' // la sesión expiró en el servidor
    const [nav] = screen.getAllByRole('navigation', { name: 'Secciones' })
    await user.click(within(nav).getByRole('link', { name: 'Pedidos' }))

    expect(await loginButton()).toBeInTheDocument()
    expect(currentPath()).toBe('/ingreso')
    expect(screen.getByRole('status')).toHaveTextContent('Tu sesión expiró. Vuelve a ingresar.')
  })

  it('si el correo fue retirado de la lista, cierra la sesión e informa que no tiene acceso', async () => {
    const backend = mockBackend('forbidden')
    renderApp('/')

    expect(await screen.findByRole('alert')).toHaveTextContent('Esta cuenta de Google no tiene acceso')
    expect(currentPath()).toBe('/ingreso')
    expect(backend.requests).toContainEqual({ url: '/_allauth/browser/v1/auth/session', method: 'DELETE' })
  })

  it('"Cerrar sesión" termina la sesión y muestra la pantalla de ingreso', async () => {
    const backend = mockBackend('authenticated')
    const { user } = renderApp('/rutas')
    await screen.findByRole('heading', { level: 1, name: 'Rutas' })

    await user.click(screen.getByRole('button', { name: 'Cerrar sesión' }))

    expect(await loginButton()).toBeInTheDocument()
    expect(currentPath()).toBe('/ingreso')
    expect(screen.getByRole('status')).toHaveTextContent('Cerraste la sesión.')
    expect(backend.requests).toContainEqual({ url: '/_allauth/browser/v1/auth/session', method: 'DELETE' })
    expect(backend.me).toBe('anonymous')
  })

  it('con el servidor caído, muestra el error y un botón para reintentar', async () => {
    const backend = mockBackend('down')
    const { user } = renderApp('/')

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo conectar con el servidor')
    const retry = screen.getByRole('button', { name: 'Reintentar' })

    backend.me = 'authenticated' // el servidor vuelve
    await user.click(retry)

    expect(await screen.findByRole('heading', { level: 1, name: 'Inicio' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('una respuesta 5xx del proxy también cuenta como servidor caído', async () => {
    mockBackend('anonymous')
    const fetchMock = globalThis.fetch as unknown as { mockResolvedValueOnce: (r: Response) => void }
    fetchMock.mockResolvedValueOnce(new Response('Bad Gateway', { status: 502 }))
    renderApp('/')

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo conectar con el servidor')
  })

  it('un corte momentáneo al cambiar de pantalla no expulsa a la persona', async () => {
    const backend = mockBackend('authenticated')
    const { user } = renderApp('/')
    await screen.findByRole('heading', { level: 1, name: 'Inicio' })

    backend.me = 'down'
    const [nav] = screen.getAllByRole('navigation', { name: 'Secciones' })
    await user.click(within(nav).getByRole('link', { name: 'Clientes' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Clientes' })).toBeInTheDocument()
    await waitFor(() => expect(backend.requests.length).toBeGreaterThan(1))
    expect(screen.getByRole('heading', { level: 1, name: 'Clientes' })).toBeInTheDocument()
  })
})
