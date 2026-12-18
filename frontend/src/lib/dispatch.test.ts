import { afterEach, describe, expect, it, vi } from 'vitest'
import { json } from '../test/renderApp'
import { ApiError, ServerUnavailableError } from './api'
import { DispatchConflict, deleteVehicle, generateRoute, missingSetup, reorderStops, startRoute } from './dispatch'
import type { DispatchSettings } from './dispatch'

function stubFetch(response: Response | Error) {
  const fetchMock = vi.fn(async () => {
    if (response instanceof Error) throw response
    return response
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => vi.unstubAllGlobals())

const call = (fetchMock: ReturnType<typeof stubFetch>) => {
  const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
  return { url, method: init.method, body: init.body ? JSON.parse(String(init.body)) : undefined }
}

describe('conflictos de despacho (409)', () => {
  it('generar una ruta que ya existe entrega el código y la fecha de la existente', async () => {
    stubFetch(json(409, { detail: 'Ya existe la ruta del 12 de diciembre.', code: 'route_exists', date: '2026-12-12' }))

    const failure = await generateRoute('2026-12-12').catch((error: unknown) => error)

    expect(failure).toBeInstanceOf(DispatchConflict)
    expect(failure).toBeInstanceOf(ApiError)
    expect(failure).toMatchObject({
      status: 409,
      code: 'route_exists',
      date: '2026-12-12',
      message: 'Ya existe la ruta del 12 de diciembre.',
    })
  })

  it('eliminar un vehículo usado en rutas avisa que se puede desactivar', async () => {
    stubFetch(
      json(409, { detail: 'Este vehículo se usó en rutas y no se puede eliminar. Puedes desactivarlo.', code: 'vehicle_used' }),
    )

    const failure = await deleteVehicle(2).catch((error: unknown) => error)

    expect(failure).toBeInstanceOf(DispatchConflict)
    expect((failure as DispatchConflict).code).toBe('vehicle_used')
    expect((failure as DispatchConflict).date).toBeUndefined()
  })

  it('iniciar una ruta rechazada por una transición de pedido conserva el código del pedido', async () => {
    stubFetch(json(409, { detail: 'El pedido #7 ya no está Confirmado.', code: 'invalid_transition' }))

    const failure = await startRoute('2026-12-12').catch((error: unknown) => error)

    expect(failure).toMatchObject({ code: 'invalid_transition', message: 'El pedido #7 ya no está Confirmado.' })
  })

  it('los errores que no son 409 no cambian', async () => {
    stubFetch(json(400, { stop_order: ['Envía números de pedido.'] }))
    const invalid = await reorderStops('2026-12-12', [1]).catch((error: unknown) => error)
    expect(invalid).toBeInstanceOf(ApiError)
    expect(invalid).not.toBeInstanceOf(DispatchConflict)
    expect((invalid as ApiError).fieldErrors).toEqual({ stop_order: ['Envía números de pedido.'] })

    stubFetch(json(503, {}))
    await expect(startRoute('2026-12-12')).rejects.toBeInstanceOf(ServerUnavailableError)
  })
})

describe('solicitudes de rutas', () => {
  it('la ruta se identifica por su fecha y el orden se envía como lista de pedidos', async () => {
    const fetchMock = stubFetch(json(200, {}))

    await reorderStops('2026-12-12', [7, 3, 5])

    expect(call(fetchMock)).toEqual({ url: '/api/routes/2026-12-12/', method: 'PATCH', body: { stop_order: [7, 3, 5] } })
  })
})

describe('missingSetup', () => {
  const settings = (fields: Partial<DispatchSettings>): DispatchSettings => ({
    origin_address: 'Av. Pablo Neruda 01020',
    origin_commune: 'TEMUCO',
    origin_formatted: 'Av. Pablo Neruda 01020, Temuco, Araucanía',
    origin_latitude: '-38.739000',
    origin_longitude: '-72.630000',
    origin_located: true,
    diesel_price: 1000,
    updated_at: '2026-12-10T12:00:00Z',
    ...fields,
  })

  it('indica qué falta para generar rutas', () => {
    expect(missingSetup(settings({}))).toEqual([])
    expect(missingSetup(settings({ origin_located: false, diesel_price: null }))).toEqual(['origin', 'diesel_price'])
  })
})
