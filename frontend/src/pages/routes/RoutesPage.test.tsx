import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DispatchSettings } from '../../lib/dispatch'
import { makeRoute, routeSummary } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'
import type { FakeRoutes } from '../../test/renderApp'

const SETTINGS: DispatchSettings = {
  origin_address: 'Av. Pablo Neruda 01020',
  origin_commune: 'TEMUCO',
  origin_formatted: 'Av. Pablo Neruda 01020, Temuco, Araucanía',
  origin_latitude: '-38.739000',
  origin_longitude: '-72.630000',
  origin_located: true,
  diesel_price: 1000,
  updated_at: '2026-12-10T12:00:00Z',
}

// Hoy es jueves 10 de diciembre de 2026 (solo se simula la fecha, no los temporizadores).
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 10, 9, 30) })
})
afterEach(() => vi.useRealTimers())

const today = makeRoute({ date: '2026-12-10', status: 'IN_PROGRESS', pending_count: 1, delivered_count: 1 })
const tomorrow = makeRoute({ date: '2026-12-11' })
const lastWeek = makeRoute({
  date: '2026-12-03',
  status: 'FINISHED',
  distance_m: 52000,
  cost: 5200,
  collected: 4000,
  difference: -1200,
})
const yesterday = makeRoute({ date: '2026-12-09', status: 'FINISHED', cost: 3840, collected: 14000, difference: 10160 })

function backendFor(routes: FakeRoutes = {}, settings = SETTINGS, list = [today, tomorrow, lastWeek, yesterday]) {
  return mockBackend('authenticated', {
    'GET /api/routes/': () => list.map(routeSummary),
    'GET /api/settings/dispatch/': () => settings,
    ...routes,
  })
}

describe('sección Rutas', () => {
  it('muestra la ruta de hoy, las próximas y las anteriores, sin el aviso de próximamente', async () => {
    backendFor()
    renderApp('/rutas')

    const todayCard = await screen.findByRole('region', { name: 'Hoy, jue, 10 dic' })
    const link = within(todayCard).getByRole('link', { name: /Ruta de hoy/ })
    expect(link).toHaveAttribute('href', '/rutas/2026-12-10')
    expect(link).toHaveTextContent('En curso')
    expect(link).toHaveTextContent('2 paradas')
    expect(link).toHaveTextContent('1 pendientes')
    expect(link).toHaveTextContent('38,4 km')
    expect(screen.queryByText('Esta sección estará disponible próximamente.')).not.toBeInTheDocument()

    const upcoming = screen.getByRole('table', { name: 'Próximas rutas' })
    expect(within(upcoming).getByRole('link', { name: 'vie, 11 dic' })).toHaveAttribute('href', '/rutas/2026-12-11')

    // Las anteriores, de la más reciente a la más antigua.
    const past = screen.getByRole('table', { name: 'Rutas anteriores' })
    const rows = within(past).getAllByRole('row').slice(1)
    expect(rows.map((row) => within(row).getByRole('link').textContent)).toEqual(['mié, 9 dic', 'jue, 3 dic'])
  })

  it('cada ruta muestra vehículo, paradas, km, costo, cobrado y diferencia con signo y texto', async () => {
    backendFor()
    renderApp('/rutas')

    const past = await screen.findByRole('table', { name: 'Rutas anteriores' })
    const headers = within(past).getAllByRole('columnheader').map((cell) => cell.textContent)
    expect(headers).toEqual(['Fecha', 'Estado', 'Vehículo', 'Paradas', 'Km', 'Costo', 'Cobrado', 'Diferencia'])
    const loss = within(past).getByRole('row', { name: /3 dic/ })
    expect(within(loss).getAllByRole('cell').map((cell) => cell.textContent)).toEqual([
      'jue, 3 dic',
      'Terminada',
      'Kia Sorento',
      '2 paradas',
      '52,0 km',
      '$5.200',
      '$4.000',
      '-$1.200 en contra',
    ])
    expect(within(past).getByRole('row', { name: /9 dic/ })).toHaveTextContent('+$10.160 a favor')
  })

  it('sin ruta hoy, ofrece generarla', async () => {
    backendFor({}, SETTINGS, [lastWeek])
    const { user } = renderApp('/rutas')

    const todayCard = await screen.findByRole('region', { name: 'Hoy, jue, 10 dic' })
    expect(within(todayCard).getByText('Hoy no hay ruta.')).toBeInTheDocument()
    await user.click(within(todayCard).getByRole('button', { name: 'Generar la ruta de hoy' }))

    expect(screen.getByRole('dialog', { name: 'Generar ruta' })).toBeInTheDocument()
    expect(screen.getByLabelText(/Fecha de la ruta/)).toHaveValue('2026-12-10')
  })

  it('genera la ruta de mañana por defecto y la abre', async () => {
    const created = makeRoute({ date: '2026-12-11' })
    const backend = backendFor({
      'POST /api/routes/': () => [201, created],
      'GET /api/routes/2026-12-11/': () => created,
      'GET /api/vehicles/': () => [],
    })
    const { user } = renderApp('/rutas')

    await user.click(await screen.findByRole('button', { name: 'Generar ruta' }))
    const dialog = screen.getByRole('dialog', { name: 'Generar ruta' })
    const date = within(dialog).getByLabelText(/Fecha de la ruta/)
    expect(date).toHaveValue('2026-12-11')
    expect(date).toHaveFocus()
    await user.click(within(dialog).getByRole('button', { name: 'Generar ruta' }))

    await waitFor(() => expect(currentPath()).toBe('/rutas/2026-12-11'))
    expect(
      await screen.findByText('Se generó la ruta del viernes, 11 de diciembre de 2026 con 2 paradas.'),
    ).toBeInTheDocument()
    expect(backend.requests.find((request) => request.method === 'POST')?.body).toEqual({ date: '2026-12-11' })
  })

  it('si la ruta de esa fecha ya existe, no crea otra y abre la existente', async () => {
    const existing = makeRoute({ date: '2026-12-11' })
    const backend = backendFor({
      'POST /api/routes/': () => [
        409,
        { detail: 'Ya existe la ruta del 11 de diciembre.', code: 'route_exists', date: '2026-12-11' },
      ],
      'GET /api/routes/2026-12-11/': () => existing,
      'GET /api/vehicles/': () => [],
    })
    const { user } = renderApp('/rutas')
    await user.click(await screen.findByRole('button', { name: 'Generar ruta' }))
    const dialog = screen.getByRole('dialog', { name: 'Generar ruta' })

    await user.click(within(dialog).getByRole('button', { name: 'Generar ruta' }))

    await waitFor(() => expect(currentPath()).toBe('/rutas/2026-12-11'))
    expect(
      await screen.findByText('Ya existía la ruta del viernes, 11 de diciembre de 2026: se abrió esa en vez de generar otra.'),
    ).toBeInTheDocument()
    expect(backend.requests.filter((request) => request.method === 'POST')).toHaveLength(1)
  })

  it('sin pedidos confirmados para la fecha, informa y no navega', async () => {
    backendFor({
      'POST /api/routes/': () => [
        409,
        { detail: 'No hay pedidos confirmados para el 11 de diciembre.', code: 'no_orders' },
      ],
    })
    const { user } = renderApp('/rutas')
    await user.click(await screen.findByRole('button', { name: 'Generar ruta' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Generar ruta' }))

    expect(await screen.findByRole('link', { name: 'No hay pedidos confirmados para el 11 de diciembre.' })).toHaveAttribute(
      'href',
      '#route-date',
    )
    expect(currentPath()).toBe('/rutas')
  })

  it('sin origen ni precio del diésel, lleva a la configuración en lugar de generar', async () => {
    backendFor({}, { ...SETTINGS, origin_located: false, diesel_price: null }, [])
    renderApp('/rutas')

    expect(await screen.findByRole('heading', { name: 'Configura las rutas para empezar' })).toBeInTheDocument()
    expect(
      screen.getByText('Para generar rutas y estimar su costo falta la dirección de origen y el precio del diésel.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ir a la configuración' })).toHaveAttribute('href', '/rutas/configuracion')
    expect(screen.queryByRole('button', { name: /Generar/ })).not.toBeInTheDocument()
  })
})
