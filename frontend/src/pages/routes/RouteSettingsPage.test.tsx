import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { DispatchSettings, Vehicle } from '../../lib/dispatch'
import { mockBackend, renderApp } from '../../test/renderApp'
import type { FakeRoutes } from '../../test/renderApp'

const EMPTY: DispatchSettings = {
  origin_address: '',
  origin_commune: '',
  origin_formatted: '',
  origin_latitude: null,
  origin_longitude: null,
  origin_located: false,
  diesel_price: null,
  updated_at: '2026-12-10T12:00:00Z',
}

const CONFIGURED: DispatchSettings = {
  origin_address: 'Av. Pablo Neruda 01020',
  origin_commune: 'TEMUCO',
  origin_formatted: 'Av. Pablo Neruda 01020, Temuco, Araucanía',
  origin_latitude: '-38.739000',
  origin_longitude: '-72.630000',
  origin_located: true,
  diesel_price: 1000,
  updated_at: '2026-12-10T12:00:00Z',
}

const kia: Vehicle = {
  id: 1,
  name: 'Kia Sorento 2013 (negro)',
  capacity_kg: 450,
  km_per_liter: '10.00',
  is_active: true,
  created_at: '2026-12-10T12:00:00Z',
  updated_at: '2026-12-10T12:00:00Z',
}

const PREVIEW = {
  formatted_address: 'Av. Pablo Neruda 01020, Temuco, Araucanía',
  latitude: '-38.739000',
  longitude: '-72.630000',
  maps_url: 'https://www.google.com/maps/search/?api=1&query=-38.739000%2C-72.630000',
  location_token: 'firmado',
}

function backendFor(routes: FakeRoutes = {}, settings = EMPTY, vehicles: Vehicle[] = []) {
  let current = settings
  let list = vehicles
  return mockBackend('authenticated', {
    'GET /api/settings/dispatch/': () => current,
    'PUT /api/settings/dispatch/': ({ body }) => {
      const input = body as Record<string, unknown>
      current = {
        ...current,
        ...(input.diesel_price !== undefined ? { diesel_price: input.diesel_price as number } : {}),
        ...(input.location_token
          ? {
              origin_address: input.origin_address as string,
              origin_commune: input.origin_commune as DispatchSettings['origin_commune'],
              origin_formatted: PREVIEW.formatted_address,
              origin_latitude: PREVIEW.latitude,
              origin_longitude: PREVIEW.longitude,
              origin_located: true,
            }
          : {}),
        updated_at: '2026-12-10T13:00:00Z',
      }
      return current
    },
    'GET /api/vehicles/': () => list,
    'POST /api/vehicles/': ({ body }) => {
      const created = { ...kia, id: 9, ...(body as object) } as Vehicle
      list = [...list, created]
      return [201, created]
    },
    'POST /api/geo/preview/': () => PREVIEW,
    ...routes,
  })
}

const writes = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.method !== 'GET' && !request.url.startsWith('/api/geo/'))

const origin = () => screen.getByRole('form', { name: 'Origen' })

describe('configuración de rutas', () => {
  it('guarda el origen solo después de confirmar su ubicación', async () => {
    const backend = backendFor()
    const { user } = renderApp('/rutas/configuracion')

    await user.type(await screen.findByRole('textbox', { name: 'Dirección' }), 'Av. Pablo Neruda 01020')
    await user.click(within(origin()).getByRole('radio', { name: 'Temuco' }))
    await user.click(screen.getByRole('button', { name: 'Guardar origen' }))

    const summary = within(origin()).getByRole('alert', { name: 'Revisa este dato' })
    await waitFor(() => expect(summary).toHaveFocus())
    expect(within(summary).getByRole('link')).toHaveTextContent(
      'Previsualiza y confirma la ubicación del origen antes de guardarlo.',
    )
    expect(writes(backend)).toEqual([])

    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))
    await user.click(await screen.findByRole('button', { name: 'Confirmar ubicación' }))
    await user.click(screen.getByRole('button', { name: 'Guardar origen' }))

    expect(await screen.findByText('Se guardó el origen: Av. Pablo Neruda 01020, Temuco, Araucanía.')).toBeInTheDocument()
    expect(writes(backend)[0].body).toEqual({
      origin_address: 'Av. Pablo Neruda 01020',
      origin_commune: 'TEMUCO',
      location_token: 'firmado',
    })
    expect(within(origin()).getByRole('link', { name: 'Ver en Google Maps (abre Google Maps)' })).toBeInTheDocument()
  })

  it('el origen no se puede dejar con ubicación pendiente', async () => {
    backendFor({
      'POST /api/geo/preview/': () => [422, { code: 'NOT_FOUND', detail: 'No pudimos ubicar esta dirección.' }],
    })
    const { user } = renderApp('/rutas/configuracion')
    await user.type(await screen.findByRole('textbox', { name: 'Dirección' }), 'Parcela 7')
    await user.click(within(origin()).getByRole('radio', { name: 'Temuco' }))

    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))

    expect(await screen.findByText('No pudimos ubicar esta dirección.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Corregir la dirección' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Guardar con ubicación pendiente' })).not.toBeInTheDocument()
  })

  it('guarda el precio del diésel con teclado numérico y valida que sea mayor que cero', async () => {
    const backend = backendFor({}, CONFIGURED)
    const { user } = renderApp('/rutas/configuracion')
    const price = await screen.findByRole('textbox', { name: 'Precio por litro ($)' })
    expect(price).toHaveValue('1000')
    expect(price).toHaveAttribute('inputmode', 'numeric')

    await user.clear(price)
    await user.type(price, '0')
    await user.click(screen.getByRole('button', { name: 'Guardar precio' }))
    expect(price).toHaveAccessibleDescription(/mayor que cero/)
    expect(writes(backend)).toEqual([])
    // El foco pasa al resumen de errores en el cuadro siguiente: se espera antes de volver a escribir.
    await waitFor(() => expect(screen.getByRole('alert', { name: 'Revisa este dato' })).toHaveFocus())

    await user.clear(price)
    await user.type(price, '1.100')
    await user.click(screen.getByRole('button', { name: 'Guardar precio' }))

    expect(
      await screen.findByText('El diésel quedó en $1.100 por litro. Se aplica a las rutas que no han terminado.'),
    ).toBeInTheDocument()
    expect(writes(backend)[0].body).toEqual({ diesel_price: 1100 })
  })

  it('agrega un vehículo y lo muestra como activo', async () => {
    const backend = backendFor({}, CONFIGURED)
    const { user } = renderApp('/rutas/configuracion')

    expect(await screen.findByRole('heading', { name: 'Aún no hay vehículos' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Agregar vehículo' }))
    const dialog = screen.getByRole('dialog', { name: 'Agregar vehículo' })
    expect(within(dialog).getByRole('textbox', { name: /Nombre/ })).toHaveFocus()

    await user.click(within(dialog).getByRole('button', { name: 'Agregar vehículo' }))
    const summary = within(dialog).getByRole('alert', { name: 'Revisa estos 3 datos' })
    await waitFor(() => expect(summary).toHaveFocus())

    await user.type(within(dialog).getByRole('textbox', { name: /Nombre/ }), 'Kia Sorento 2013 (negro)')
    await user.type(within(dialog).getByRole('textbox', { name: 'Capacidad de carga (kg)' }), '450')
    await user.type(within(dialog).getByRole('textbox', { name: 'Rendimiento (km/l)' }), '10')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar vehículo' }))

    expect(await screen.findByText('Kia Sorento 2013 (negro) quedó entre los vehículos.')).toBeInTheDocument()
    expect(writes(backend)[0].body).toEqual({
      name: 'Kia Sorento 2013 (negro)',
      capacity_kg: 450,
      km_per_liter: '10',
      is_active: true,
    })
    const card = await screen.findByRole('button', { name: /Kia Sorento 2013 \(negro\)/ })
    expect(card).toHaveTextContent('Activo')
    expect(card).toHaveTextContent('Capacidad 450 kg')
    expect(card).toHaveTextContent('Rendimiento 10 km/l')
  })

  it('un vehículo usado en rutas no se elimina: ofrece desactivarlo', async () => {
    let vehicle = kia
    const backend = backendFor(
      {
        'GET /api/vehicles/': () => [vehicle],
        'DELETE /api/vehicles/1/': () => [
          409,
          { detail: 'Este vehículo se usó en rutas y no se puede eliminar. Puedes desactivarlo.', code: 'vehicle_used' },
        ],
        'PATCH /api/vehicles/1/': ({ body }) => {
          vehicle = { ...vehicle, ...(body as object) }
          return vehicle
        },
      },
      CONFIGURED,
    )
    const { user } = renderApp('/rutas/configuracion')

    await user.click(await screen.findByRole('button', { name: /Kia Sorento 2013 \(negro\)/ }))
    const dialog = screen.getByRole('dialog', { name: 'Editar Kia Sorento 2013 (negro)' })
    expect(within(dialog).getByRole('textbox', { name: 'Rendimiento (km/l)' })).toHaveValue('10')
    await user.click(within(dialog).getByRole('button', { name: 'Eliminar' }))
    await user.click(screen.getByRole('button', { name: 'Eliminar vehículo' }))

    const alert = await within(dialog).findByRole('alert')
    expect(alert).toHaveTextContent('Este vehículo se usó en rutas y no se puede eliminar.')
    await user.click(within(alert).getByRole('button', { name: 'Desactivar vehículo' }))

    expect(
      await screen.findByText('Kia Sorento 2013 (negro) quedó desactivado: ya no se ofrece para rutas nuevas.'),
    ).toBeInTheDocument()
    expect(writes(backend).at(-1)?.body).toEqual({ is_active: false })
    await waitFor(() => expect(screen.getByRole('button', { name: /Kia Sorento/ })).toHaveTextContent('Desactivado'))
  })
})
