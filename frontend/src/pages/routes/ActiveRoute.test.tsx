import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { RouteDetail, RouteStop, StopState } from '../../lib/dispatch'
import { makeRoute, makeStop } from '../../test/fixtures'
import { mockBackend, renderApp } from '../../test/renderApp'

const ROUTE = '/api/routes/2026-12-12/'

const inProgress = (count: number): RouteDetail => {
  const stops = Array.from({ length: count }, (_, index) =>
    makeStop({
      order_id: 301 + index,
      customer_name: ['María José Pérez', 'Juan Soto', 'Ana Muñoz', 'Pedro Rojas'][index] ?? `Cliente ${index + 1}`,
      position: index + 1,
      latitude: `-38.7${index + 1}`,
      longitude: `-72.6${index + 1}`,
      state: 'PENDING',
      order_status: 'OUT_FOR_DELIVERY',
    }),
  )
  return makeRoute({
    status: 'IN_PROGRESS',
    stops,
    stop_count: count,
    pending_count: count,
    allowed_actions: ['record_outcome'],
    started_at: '2026-12-12T13:00:00Z',
  })
}

/** Backend de una ruta en curso: marca paradas y la termina cuando no quedan pendientes. */
function activeBackend(initial: RouteDetail) {
  let route = initial
  const routes: Record<string, (request: { body: unknown; url: URL }) => unknown> = {
    [`GET ${ROUTE}`]: () => route,
    'GET /api/vehicles/': () => [],
  }
  for (const stop of initial.stops) {
    routes[`POST ${ROUTE}stops/${stop.order_id}/outcome/`] = ({ body }) => {
      const delivered = (body as { delivered: boolean }).delivered
      const state: StopState = delivered ? 'DELIVERED' : 'NOT_DELIVERED'
      const stops: RouteStop[] = route.stops.map((item) =>
        item.order_id === stop.order_id
          ? { ...item, state, order_status: delivered ? 'DELIVERED' : 'RESCHEDULED' }
          : item,
      )
      const collected = stops.filter((item) => item.state === 'DELIVERED').reduce((sum, item) => sum + item.delivery_fee, 0)
      const finished = stops.every((item) => item.state !== 'PENDING')
      route = {
        ...route,
        stops,
        status: finished ? 'FINISHED' : 'IN_PROGRESS',
        allowed_actions: finished ? [] : ['record_outcome'],
        collected,
        difference: collected - (route.cost ?? 0),
      }
      return route
    }
  }
  const backend = mockBackend('authenticated', routes)
  return { backend, current: () => route }
}

const outcomes = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.method === 'POST').map(({ url, body }) => ({ url, body }))

const pendingNames = () =>
  within(screen.getByRole('region', { name: /Pendientes/ }))
    .getAllByRole('heading', { level: 3 })
    .map((heading) => heading.textContent)

describe('ruta En curso', () => {
  it('muestra el avance, destaca la siguiente parada y abre Google Maps desde la ubicación del teléfono', async () => {
    activeBackend(inProgress(3))
    renderApp('/rutas/2026-12-12')

    const progress = await screen.findByRole('progressbar', { name: 'Paradas completadas' })
    expect(progress).toHaveAttribute('value', '0')
    expect(progress).toHaveAttribute('max', '3')
    expect(progress).toHaveAccessibleDescription('0 de 3 · 0 entregadas')

    const first = screen.getByRole('listitem', { name: 'Parada 1: María José Pérez' })
    expect(within(first).getByText('Siguiente')).toBeInTheDocument()
    expect(within(screen.getByRole('listitem', { name: 'Parada 2: Juan Soto' })).queryByText('Siguiente')).toBeNull()
    expect(within(first).getByRole('link', { name: '+56 9 1234 5678' })).toHaveAttribute('href', 'tel:+56912345678')

    const maps = screen.getByRole('link', { name: 'Abrir en Google Maps (abre Google Maps)' })
    const url = new URL(maps.getAttribute('href')!)
    expect(url.searchParams.has('origin')).toBe(false)
    expect(url.searchParams.get('waypoints')).toBe('-38.71,-72.61|-38.72,-72.62|-38.73,-72.63')
    expect(url.searchParams.get('destination')).toBe('-38.739000,-72.630000')
  })

  it('con muchas paradas pendientes ofrece un botón por tramo', async () => {
    activeBackend(inProgress(12))
    renderApp('/rutas/2026-12-12')

    const links = await screen.findAllByRole('link', { name: /^Abrir tramo/ })
    expect(links.map((link) => link.textContent)).toEqual([
      'Abrir tramo 1 en Google Maps, paradas 1 a 10 (abre Google Maps)',
      'Abrir tramo 2 en Google Maps, paradas 11 a 12 (abre Google Maps)',
    ])
  })

  it('marcar entregado actualiza la pantalla, anuncia el cambio y lleva el foco a la siguiente parada', async () => {
    const { backend } = activeBackend(inProgress(3))
    const { user } = renderApp('/rutas/2026-12-12')

    await user.click(await screen.findByRole('button', { name: 'Entregado: María José Pérez' }))

    expect(await screen.findByText('María José Pérez: entregado.')).toBeInTheDocument()
    expect(outcomes(backend)).toEqual([{ url: `${ROUTE}stops/301/outcome/`, body: { delivered: true } }])
    expect(pendingNames()).toEqual(['Parada 2: Juan Soto', 'Parada 3: Ana Muñoz'])
    const done = screen.getByRole('region', { name: 'Completadas · 1' })
    expect(within(done).getByRole('listitem', { name: 'Parada 1: María José Pérez' })).toHaveTextContent('Entregado')
    expect(screen.getByRole('progressbar', { name: 'Paradas completadas' })).toHaveAccessibleDescription(
      '1 de 3 · 1 entregadas',
    )
    expect(within(screen.getByRole('listitem', { name: 'Parada 2: Juan Soto' })).getByText('Siguiente')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Parada 2: Juan Soto' })).toHaveFocus())
    expect(screen.getByText('Cobrado en despacho').nextElementSibling).toHaveTextContent('$2.000')
  })

  it('"No se pudo entregar" pide confirmación porque reprograma el pedido', async () => {
    const { backend } = activeBackend(inProgress(2))
    const { user } = renderApp('/rutas/2026-12-12')

    await user.click(await screen.findByRole('button', { name: 'No se pudo entregar: Juan Soto' }))
    const dialog = screen.getByRole('dialog', { name: '¿No se pudo entregar a Juan Soto?' })
    expect(dialog).toHaveTextContent('El pedido pasará a Reprogramado')
    await user.click(within(dialog).getByRole('button', { name: 'Volver' }))
    expect(outcomes(backend)).toEqual([])

    await user.click(screen.getByRole('button', { name: 'No se pudo entregar: Juan Soto' }))
    await user.click(within(screen.getByRole('dialog', { name: /Juan Soto/ })).getByRole('button', { name: 'No se pudo entregar' }))

    expect(await screen.findByText('Juan Soto: no se pudo entregar; el pedido quedó Reprogramado.')).toBeInTheDocument()
    expect(outcomes(backend)).toEqual([{ url: `${ROUTE}stops/302/outcome/`, body: { delivered: false } }])
    expect(within(screen.getByRole('region', { name: /Completadas/ })).getByText('No entregado')).toBeInTheDocument()
  })

  it('mientras se envía una marca, los botones quedan en espera para no marcar dos veces', async () => {
    let release: () => void = () => undefined
    const route = inProgress(2)
    mockBackend('authenticated', {
      [`GET ${ROUTE}`]: () => route,
      'GET /api/vehicles/': () => [],
      [`POST ${ROUTE}stops/301/outcome/`]: () =>
        new Promise((resolve) => {
          release = () => resolve(route)
        }),
    })
    const { user } = renderApp('/rutas/2026-12-12')

    await user.click(await screen.findByRole('button', { name: 'Entregado: María José Pérez' }))

    const busy = screen.getByRole('button', { name: 'Guardando…' })
    expect(busy).toBeDisabled()
    expect(busy).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('button', { name: 'No se pudo entregar: Juan Soto' })).toBeDisabled()
    release()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Entregado: María José Pérez' })).toBeEnabled())
  })

  it('la última marca termina la ruta y muestra costo, cobrado y diferencia', async () => {
    activeBackend(inProgress(1))
    const { user } = renderApp('/rutas/2026-12-12')

    await user.click(await screen.findByRole('button', { name: 'Entregado: María José Pérez' }))

    expect(
      await screen.findByText('María José Pérez: entregado. Se completaron todas las paradas y la ruta terminó.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Terminada')
    expect(screen.getByRole('heading', { name: 'Resumen del reparto' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Entregado|No se pudo/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Abrir.*Google Maps/ })).not.toBeInTheDocument()
  })
})

describe('ruta Terminada', () => {
  const finished = makeRoute({
    status: 'FINISHED',
    distance_m: 52000,
    cost: 5200,
    collected: 4000,
    difference: -1200,
    stops: [
      makeStop({ order_id: 401, position: 1, state: 'DELIVERED', order_status: 'FINALIZED' }),
      makeStop({ order_id: 402, customer_name: 'Juan Soto', position: 2, state: 'NOT_DELIVERED', order_status: 'RESCHEDULED' }),
    ],
    allowed_actions: [],
    finished_at: '2026-12-12T20:00:00Z',
  })

  it('muestra costo, cobrado y la diferencia con signo y texto, sin acciones', async () => {
    mockBackend('authenticated', { [`GET ${ROUTE}`]: () => finished, 'GET /api/vehicles/': () => [] })
    renderApp('/rutas/2026-12-12')

    const summary = await screen.findByRole('region', { name: 'Resumen del reparto' })
    const fact = (label: string) => within(summary).getByText(label).nextElementSibling?.textContent
    expect(fact('Kilómetros')).toBe('52,0 km')
    expect(fact('Rendimiento')).toBe('10 km/l')
    expect(fact('Diésel')).toBe('$1.000 por litro')
    expect(fact('Costo')).toBe('$5.200')
    expect(fact('Cobrado en despacho')).toBe('$4.000')
    expect(fact('Diferencia')).toBe('-$1.200 en contra')
    expect(screen.getByRole('listitem', { name: 'Parada 1: María José Pérez' })).toHaveTextContent('Entregado')
    expect(screen.getByRole('listitem', { name: 'Parada 2: Juan Soto' })).toHaveTextContent('No entregado')
    expect(screen.queryByRole('button', { name: /Entregado|No se pudo|Subir|Bajar|Quitar|Regenerar|Iniciar/ })).toBeNull()
  })
})
