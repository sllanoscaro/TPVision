import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { RouteDetail, RouteStop, Vehicle } from '../../lib/dispatch'
import { KIA, makeRoute, makeStop } from '../../test/fixtures'
import { mockBackend, renderApp } from '../../test/renderApp'
import type { FakeRoutes } from '../../test/renderApp'

const ROUTE = '/api/routes/2026-12-12/'

const vehicle = (fields: Partial<Vehicle>): Vehicle => ({
  id: 1,
  name: 'Kia Sorento',
  capacity_kg: 450,
  km_per_liter: '10.00',
  is_active: true,
  created_at: '2026-12-10T12:00:00Z',
  updated_at: '2026-12-10T12:00:00Z',
  ...fields,
})
const kia = vehicle({})
const mighty = vehicle({ id: 2, name: 'Hyundai Mighty', capacity_kg: 6750, km_per_liter: '7.00' })

const three = () => [
  makeStop({ order_id: 201, customer_name: 'María José Pérez', position: 1 }),
  makeStop({ order_id: 202, customer_name: 'Juan Soto', position: 2 }),
  makeStop({ order_id: 203, customer_name: 'Ana Muñoz', position: 3, window_from: '18:00', window_to: '21:00' }),
]

/** Backend de una ruta en Borrador que reordena, quita y agrega paradas. */
function draftBackend(initial: RouteDetail, routes: FakeRoutes = {}) {
  let route = initial
  const renumber = (stops: RouteStop[]) => stops.map((stop, index) => ({ ...stop, position: index + 1 }))
  const backend = mockBackend('authenticated', {
    [`GET ${ROUTE}`]: () => route,
    'GET /api/vehicles/': () => [kia, mighty],
    [`PATCH ${ROUTE}`]: ({ body }) => {
      const { stop_order: order } = body as { stop_order?: number[] }
      if (order) route = { ...route, stops: renumber(order.map((id) => route.stops.find((stop) => stop.order_id === id)!)) }
      return route
    },
    [`DELETE ${ROUTE}stops/202/`]: () => {
      route = { ...route, stops: renumber(route.stops.filter((stop) => stop.order_id !== 202)) }
      return route
    },
    ...routes,
  })
  return { backend, current: () => route }
}

const writes = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.method !== 'GET').map(({ method, url, body }) => ({ method, url, body }))

const stopNames = () =>
  within(screen.getByRole('region', { name: /Paradas/ }))
    .getAllByRole('heading', { level: 4 })
    .map((heading) => heading.textContent)

describe('ruta en Borrador', () => {
  it('muestra el vehículo sugerido, la carga con su porcentaje, los km y el costo', async () => {
    draftBackend(makeRoute())
    renderApp('/rutas/2026-12-12')

    const select = await screen.findByRole('combobox', { name: 'Vehículo' })
    expect(select).toHaveDisplayValue('Kia Sorento · 450 kg (sugerido)')
    expect(select).toHaveAccessibleDescription('Sugerido: Kia Sorento, el de menor capacidad que lleva la carga.')
    const meter = screen.getByRole('meter', { name: 'Carga' })
    expect(meter).toHaveAttribute('value', '222')
    expect(meter).toHaveAttribute('max', '450')
    expect(meter).toHaveAccessibleDescription('222 / 450 kg · 49%')
    expect(screen.getByText('38,4 km · Costo estimado $3.840')).toBeInTheDocument()
  })

  it('cambia el vehículo, y si no le cabe la carga lo informa y conserva el anterior', async () => {
    const { backend } = draftBackend(makeRoute(), {
      [`PATCH ${ROUTE}`]: ({ body }) =>
        (body as { vehicle: number }).vehicle === 2
          ? makeRoute({ vehicle: { ...KIA, id: 2, name: 'Hyundai Mighty', capacity_kg: 6750 }, capacity_kg: 6750 })
          : [409, { detail: 'La carga (520 kg) excede la capacidad de Kia Sorento (450 kg).', code: 'capacity_exceeded' }],
    })
    const { user } = renderApp('/rutas/2026-12-12')
    const select = await screen.findByRole('combobox', { name: 'Vehículo' })

    await user.selectOptions(select, 'Hyundai Mighty · 6.750 kg')
    expect(await screen.findByText('La ruta va en Hyundai Mighty.')).toBeInTheDocument()
    expect(screen.getByRole('meter', { name: 'Carga' })).toHaveAccessibleDescription('222 / 6.750 kg · 3%')

    await user.selectOptions(select, 'Kia Sorento · 450 kg (sugerido)')
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'La carga (520 kg) excede la capacidad de Kia Sorento (450 kg).',
    )
    expect(select).toHaveDisplayValue('Hyundai Mighty · 6.750 kg')
    expect(writes(backend).map((request) => request.body)).toEqual([{ vehicle: 2 }, { vehicle: 1 }])
  })

  it('la carga excedida se avisa con texto y bloquea el inicio con el motivo visible', async () => {
    draftBackend(
      makeRoute({
        load_kg: 9200,
        capacity_kg: 6750,
        vehicle: { ...KIA, id: 2, name: 'Hyundai Mighty', capacity_kg: 6750 },
        over_capacity: true,
        excess_kg: 2450,
        suggested_vehicle_id: null,
        start_blocker: {
          code: 'over_capacity',
          message: 'La carga excede en 2.450 kg la capacidad de Hyundai Mighty: revisa las cantidades o quita pedidos.',
        },
        allowed_actions: ['change_vehicle', 'reorder', 'add_stops', 'remove_stop', 'regenerate'],
      }),
    )
    renderApp('/rutas/2026-12-12')

    expect(
      await screen.findByText(/Excede en 2\.450 kg la capacidad de Hyundai Mighty\. Revisa las cantidades o quita pedidos\./),
    ).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Vehículo' })).toHaveAccessibleDescription(
      'Ningún vehículo activo lleva toda la carga.',
    )
    const start = screen.getByRole('button', { name: 'Iniciar reparto' })
    expect(start).toBeDisabled()
    expect(start).toHaveAccessibleDescription(
      'La carga excede en 2.450 kg la capacidad de Hyundai Mighty: revisa las cantidades o quita pedidos.',
    )
  })

  it('con los km pendientes ofrece reintentar', async () => {
    let calls = 0
    draftBackend(makeRoute(), {
      [`GET ${ROUTE}`]: () => {
        calls += 1
        return calls === 1
          ? makeRoute({ distance_m: null, cost: null, difference: null, allowed_actions: ['regenerate', 'retry_distance'] })
          : makeRoute()
      },
    })
    const { user } = renderApp('/rutas/2026-12-12')

    expect(await screen.findByText('Kilómetros y costo pendientes: Google no respondió.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByText('Se calcularon los kilómetros: 38,4 km.')).toBeInTheDocument()
    expect(screen.getByText('38,4 km · Costo estimado $3.840')).toBeInTheDocument()
  })

  it('agrupa las paradas por franja y marca las que no respetan el orden', async () => {
    draftBackend(
      makeRoute({
        stops: [
          makeStop({ order_id: 202, customer_name: 'Juan Soto', position: 1, window_from: '18:00', window_to: '21:00', window_warning: true }),
          makeStop({ order_id: 201, customer_name: 'María José Pérez', position: 2, window_warning: true }),
        ],
      }),
    )
    renderApp('/rutas/2026-12-12')

    const stops = await screen.findByRole('region', { name: /Paradas/ })
    expect(within(stops).getAllByRole('heading', { level: 3 }).map((heading) => heading.textContent)).toEqual([
      '18:00–21:00',
      '10:00–13:00',
    ])
    for (const name of ['Juan Soto', 'María José Pérez']) {
      const item = within(stops).getByRole('listitem', { name: new RegExp(name) })
      expect(within(item).getByText('Fuera de franja: el orden no respeta las horas de entrega.')).toBeInTheDocument()
    }
    expect(within(stops).getAllByRole('link', { name: 'Ver en Google Maps (abre Google Maps)' })).toHaveLength(2)
  })

  it('se reordena con teclado: el foco sigue a la parada y se anuncia su nueva posición', async () => {
    const { backend } = draftBackend(makeRoute({ stops: three() }))
    const { user } = renderApp('/rutas/2026-12-12')

    const down = await screen.findByRole('button', { name: 'Bajar parada 1, María José Pérez' })
    expect(screen.getByRole('button', { name: 'Subir parada 1, María José Pérez' })).toBeDisabled()
    down.focus()
    await user.keyboard('{Enter}')

    expect(await screen.findByText('María José Pérez ahora es la parada 2.')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('María José Pérez ahora es la parada 2.')
    expect(stopNames()).toEqual(['Parada 1: Juan Soto', 'Parada 2: María José Pérez', 'Parada 3: Ana Muñoz'])
    await waitFor(() => expect(screen.getByRole('button', { name: 'Bajar parada 2, María José Pérez' })).toHaveFocus())

    // Al llegar al final, el foco pasa a "Subir" (el botón "Bajar" queda deshabilitado).
    await user.keyboard('{Enter}')
    expect(await screen.findByText('María José Pérez ahora es la parada 3.')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Subir parada 3, María José Pérez' })).toHaveFocus())

    expect(writes(backend).map((request) => request.body)).toEqual([
      { stop_order: [202, 201, 203] },
      { stop_order: [202, 203, 201] },
    ])
  })

  it('quitar una parada no pide confirmación y el foco pasa a la siguiente', async () => {
    const { backend } = draftBackend(makeRoute({ stops: three() }))
    const { user } = renderApp('/rutas/2026-12-12')

    await user.click(await screen.findByRole('button', { name: 'Quitar parada 2, Juan Soto' }))

    expect(
      await screen.findByText('Se quitó a Juan Soto de la ruta: quedó entre los pedidos fuera de la ruta.'),
    ).toBeInTheDocument()
    expect(writes(backend)).toEqual([{ method: 'DELETE', url: `${ROUTE}stops/202/`, body: undefined }])
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Parada 2: Ana Muñoz' })).toHaveFocus())
  })

  it('avisa los pedidos fuera de la ruta y permite agregarlos al final', async () => {
    const outside = { order_id: 205, customer_name: 'Pedro Rojas', address: 'Prat 100', commune: 'TEMUCO' as const, window_from: '10:00', window_to: '13:00' }
    const { backend } = draftBackend(makeRoute({ outside_orders: [outside] }), {
      [`POST ${ROUTE}stops/`]: () =>
        makeRoute({
          stops: [...makeRoute().stops, makeStop({ order_id: 205, customer_name: 'Pedro Rojas', position: 3 })],
        }),
    })
    const { user } = renderApp('/rutas/2026-12-12')

    const notice = await screen.findByRole('region', { name: '1 pedido confirmado fuera de la ruta' })
    expect(notice).toHaveTextContent('Pedro Rojas · 10:00–13:00')
    await user.click(within(notice).getByRole('button', { name: 'Agregar al final: Pedro Rojas' }))

    expect(await screen.findByText('Se agregó Pedro Rojas al final de la ruta (3 paradas).')).toBeInTheDocument()
    expect(writes(backend)).toEqual([{ method: 'POST', url: `${ROUTE}stops/`, body: { order_ids: [205] } }])
    expect(screen.queryByRole('region', { name: /fuera de la ruta/ })).not.toBeInTheDocument()
  })

  it('avisa los pedidos sin ubicación con acceso para corregir su dirección', async () => {
    const unlocated = { order_id: 206, customer_name: 'Rosa Díaz', address: 'Parcela 7', commune: 'PLC' as const, window_from: null, window_to: null }
    draftBackend(makeRoute({ unlocated_orders: [unlocated] }))
    renderApp('/rutas/2026-12-12')

    const notice = await screen.findByRole('region', { name: '1 pedido sin ubicación' })
    expect(within(notice).getByRole('link', { name: 'Corregir la dirección de Rosa Díaz' })).toHaveAttribute(
      'href',
      '/pedidos/206/editar',
    )
  })

  it('regenerar pide confirmación porque descarta los ajustes manuales', async () => {
    const { backend } = draftBackend(makeRoute(), { [`POST ${ROUTE}regenerate/`]: () => makeRoute() })
    const { user } = renderApp('/rutas/2026-12-12')

    await user.click(await screen.findByRole('button', { name: 'Regenerar' }))
    const dialog = screen.getByRole('dialog', { name: '¿Regenerar la ruta?' })
    expect(dialog).toHaveTextContent('Se perderán los ajustes manuales')
    expect(within(dialog).getByRole('button', { name: 'No regenerar' })).toHaveFocus()
    await user.click(within(dialog).getByRole('button', { name: 'No regenerar' }))
    expect(writes(backend)).toEqual([])

    await user.click(screen.getByRole('button', { name: 'Regenerar' }))
    await user.click(screen.getByRole('button', { name: 'Regenerar ruta' }))

    expect(await screen.findByText('Se regeneró la ruta con 2 paradas.')).toBeInTheDocument()
    expect(writes(backend)).toEqual([{ method: 'POST', url: `${ROUTE}regenerate/`, body: undefined }])
  })

  it('ofrece abrir la ruta en Google Maps desde el origen y de vuelta', async () => {
    draftBackend(makeRoute())
    renderApp('/rutas/2026-12-12')

    const link = await screen.findByRole('link', { name: 'Abrir en Google Maps (abre Google Maps)' })
    const url = new URL(link.getAttribute('href')!)
    expect(url.searchParams.get('origin')).toBe('-38.739000,-72.630000')
    expect(url.searchParams.get('destination')).toBe('-38.739000,-72.630000')
    expect(url.searchParams.get('waypoints')).toBe('-38.735912,-72.610123|-38.766900,-72.597300')
    expect(link).toHaveAttribute('target', '_blank')
  })

  it('iniciar el reparto pide confirmación y pasa la ruta a En curso', async () => {
    const started = makeRoute({
      status: 'IN_PROGRESS',
      stops: makeRoute().stops.map((stop) => ({ ...stop, state: 'PENDING' as const, order_status: 'OUT_FOR_DELIVERY' as const })),
      allowed_actions: ['record_outcome'],
    })
    const { backend } = draftBackend(makeRoute(), { [`POST ${ROUTE}start/`]: () => started })
    const { user } = renderApp('/rutas/2026-12-12')

    await user.click(await screen.findByRole('button', { name: 'Iniciar reparto' }))
    const dialog = screen.getByRole('dialog', { name: '¿Iniciar el reparto?' })
    expect(dialog).toHaveTextContent('Los 2 pedidos pasarán a En reparto y el orden de las paradas quedará fijo.')
    await user.click(within(dialog).getByRole('button', { name: 'Iniciar reparto' }))

    expect(await screen.findByText('Comenzó el reparto: 2 pedidos pasaron a En reparto.')).toBeInTheDocument()
    expect(writes(backend)).toEqual([{ method: 'POST', url: `${ROUTE}start/`, body: undefined }])
    // El título se actualiza después del aviso: esperarlo evita una carrera con la máquina cargada.
    await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('En curso'))
    expect(screen.queryByRole('button', { name: /Subir|Bajar|Quitar/ })).not.toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Avance del reparto' })).toHaveFocus())
  })

  it('los controles corresponden a las acciones permitidas', async () => {
    draftBackend(makeRoute({ allowed_actions: ['regenerate'] }))
    renderApp('/rutas/2026-12-12')

    expect(await screen.findByRole('combobox', { name: 'Vehículo' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: /Subir|Bajar|Quitar/ })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Iniciar reparto' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Regenerar' })).toBeEnabled()
  })
})
