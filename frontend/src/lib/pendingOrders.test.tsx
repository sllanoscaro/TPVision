import { act, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { makeOrder } from '../test/fixtures'
import { mockBackend, renderApp } from '../test/renderApp'

const PENDING = 'GET /api/orders/whatsapp-pending/'

function setup(count: number) {
  const state = { count }
  const backend = mockBackend('authenticated', { [PENDING]: () => ({ count: state.count }) })
  return { state, backend }
}

const bars = () => screen.getAllByRole('navigation', { name: 'Secciones' })
const calls = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.url === '/api/orders/whatsapp-pending/').length

/** El enlace a Pedidos de ambas barras tiene este nombre accesible. */
async function expectName(name: string) {
  await waitFor(() => {
    for (const bar of bars()) expect(within(bar).getByRole('link', { name })).toHaveAttribute('href', '/pedidos')
  })
}

function setVisibility(value: DocumentVisibilityState) {
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue(value)
  act(() => void document.dispatchEvent(new Event('visibilitychange')))
}

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('contador de pedidos de WhatsApp en el menú', () => {
  it.each([
    [1, '1', 'Pedidos, 1 pedido de WhatsApp pendiente'],
    [3, '3', 'Pedidos, 3 pedidos de WhatsApp pendientes'],
    [120, '99+', 'Pedidos, 120 pedidos de WhatsApp pendientes'],
  ])('con %i pendientes muestra %s y se anuncia completo', async (count, badge, name) => {
    setup(count)
    renderApp('/')
    await expectName(name)
    for (const bar of bars()) expect(within(bar).getByText(badge)).toBeInTheDocument()
  })

  it('sin pendientes no muestra un número', async () => {
    const { backend } = setup(0)
    renderApp('/')
    await waitFor(() => expect(calls(backend)).toBeGreaterThan(0))
    await expectName('Pedidos')
  })

  it('se actualiza al cambiar de sección y, si falla, conserva el último valor', async () => {
    const { state, backend } = setup(1)
    const { user } = renderApp('/')
    await expectName('Pedidos, 1 pedido de WhatsApp pendiente')

    state.count = 2
    await user.click(within(bars()[0]).getByRole('link', { name: 'Clientes' }))
    await expectName('Pedidos, 2 pedidos de WhatsApp pendientes')

    backend.routes[PENDING] = () => [500, {}]
    const before = calls(backend)
    await user.click(within(bars()[0]).getByRole('link', { name: 'Rutas' }))
    await waitFor(() => expect(calls(backend)).toBeGreaterThan(before))
    await expectName('Pedidos, 2 pedidos de WhatsApp pendientes')
  })

  it('desaparece al confirmar el único pedido pendiente', async () => {
    const { state, backend } = setup(1)
    const order = makeOrder({ source: 'WHATSAPP' })
    backend.routes['GET /api/orders/124/'] = () => order
    backend.routes['POST /api/orders/124/transition/'] = () => {
      state.count = 0
      return { ...order, status: 'CONFIRMED', allowed_transitions: [] }
    }
    const { user } = renderApp('/pedidos/124')
    await user.click(await screen.findByRole('button', { name: 'Confirmar pedido' }))
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Confirmar pedido' }))
    await expectName('Pedidos')
  })

  it('consulta cada minuto con la pestaña a la vista, se detiene oculta y consulta al volver', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { state, backend } = setup(0)
    renderApp('/')
    await waitFor(() => expect(calls(backend)).toBeGreaterThan(0))

    state.count = 1
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    await expectName('Pedidos, 1 pedido de WhatsApp pendiente')

    setVisibility('hidden')
    const hidden = calls(backend)
    await act(() => vi.advanceTimersByTimeAsync(180_000))
    expect(calls(backend)).toBe(hidden)

    state.count = 2
    setVisibility('visible')
    await expectName('Pedidos, 2 pedidos de WhatsApp pendientes')
  })
})
