import { afterEach, describe, expect, it, vi } from 'vitest'
import { json } from '../test/renderApp'
import { ApiError } from './api'
import { UNAVAILABLE_MESSAGE, previewLocation } from './geo'

function stubFetch(response: Response | Error) {
  const fetchMock = vi.fn(async () => {
    if (response instanceof Error) throw response
    return response
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => vi.unstubAllGlobals())

const PREVIEW = {
  formatted_address: 'Av. Alemania 0671, Temuco, Araucanía',
  latitude: '-38.735912',
  longitude: '-72.610123',
  maps_url: 'https://www.google.com/maps/search/?api=1&query=-38.735912%2C-72.610123',
  location_token: 'firmado',
}

describe('previewLocation', () => {
  it('envía la dirección sin espacios sobrantes y la comuna, y entrega la previsualización', async () => {
    const fetchMock = stubFetch(json(200, PREVIEW))

    const result = await previewLocation('  Av. Alemania 0671 ', 'TEMUCO')

    expect(result).toEqual({ ok: true, preview: PREVIEW })
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/geo/preview/')
    expect(init.method).toBe('POST')
    expect(JSON.parse(String(init.body))).toEqual({ address: 'Av. Alemania 0671', commune: 'TEMUCO' })
  })

  it.each([
    ['NOT_FOUND', 'No pudimos ubicar esta dirección.'],
    ['OTHER_COMMUNE', 'Google ubicó esta dirección fuera de Padre Las Casas.'],
  ])('422 %s entrega el código y el mensaje del servidor', async (code, detail) => {
    stubFetch(json(422, { code, detail }))

    expect(await previewLocation('Los Robles 123', 'PLC')).toEqual({ ok: false, code, message: detail })
  })

  it('503: Google no responde', async () => {
    stubFetch(json(503, { code: 'UNAVAILABLE', detail: 'x' }))

    expect(await previewLocation('Av. Alemania 0671', 'TEMUCO')).toEqual({
      ok: false,
      code: 'UNAVAILABLE',
      message: UNAVAILABLE_MESSAGE,
    })
  })

  it('sin conexión con el servidor también permite guardar pendiente', async () => {
    stubFetch(new TypeError('Failed to fetch'))

    const result = await previewLocation('Av. Alemania 0671', 'TEMUCO')

    expect(result).toMatchObject({ ok: false, code: 'UNAVAILABLE' })
  })

  it('otros errores (400) se propagan', async () => {
    stubFetch(json(400, { address: ['Escribe la dirección.'] }))

    await expect(previewLocation('', 'TEMUCO')).rejects.toBeInstanceOf(ApiError)
  })
})
