import { afterEach, describe, expect, it, vi } from 'vitest'
import { json } from '../test/renderApp'
import { ApiError } from './api'
import { listOrders, readShortages, transitionOrder, updateOrder } from './orders'

function stubFetch(response: Response) {
  const fetchMock = vi.fn(async () => response.clone())
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => vi.unstubAllGlobals())

const call = (fetchMock: ReturnType<typeof stubFetch>) => {
  const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
  return { url, method: init.method, body: init.body ? JSON.parse(String(init.body)) : undefined }
}

const SHORTAGE = { product_id: 3, product: 'Pellet Sur 15 kg', requested: 20, available: 12, missing: 8 }

describe('stock insuficiente en pedidos', () => {
  it('confirmar envía allow_shortage solo al confirmar igual', async () => {
    const fetchMock = stubFetch(json(200, {}))
    await transitionOrder(7, 'CONFIRMED')
    expect(call(fetchMock)).toEqual({ url: '/api/orders/7/transition/', method: 'POST', body: { to: 'CONFIRMED' } })

    fetchMock.mockClear()
    await transitionOrder(7, 'CONFIRMED', { allowShortage: true })
    expect(call(fetchMock).body).toEqual({ to: 'CONFIRMED', allow_shortage: true })
  })

  it('guardar igual repite el PATCH con allow_shortage', async () => {
    const fetchMock = stubFetch(json(200, {}))
    await updateOrder(7, { lines: [{ product: 3, quantity: 15 }], allow_shortage: true })
    expect(call(fetchMock)).toEqual({
      url: '/api/orders/7/',
      method: 'PATCH',
      body: { lines: [{ product: 3, quantity: 15 }], allow_shortage: true },
    })
  })

  it('lee los faltantes de un 409 insufficient_stock sin tratarlos como errores de campo', async () => {
    stubFetch(
      json(409, {
        detail: 'No hay stock suficiente para confirmar: faltan 8 bolsas de Pellet Sur 15 kg.',
        code: 'insufficient_stock',
        shortages: [SHORTAGE],
      }),
    )

    const failure = await transitionOrder(7, 'CONFIRMED').catch((error: unknown) => error)

    expect(failure).toBeInstanceOf(ApiError)
    expect(readShortages(failure)).toEqual([SHORTAGE])
    expect((failure as ApiError).fieldErrors).toEqual({
      _form: ['No hay stock suficiente para confirmar: faltan 8 bolsas de Pellet Sur 15 kg.'],
    })
  })

  it('otros errores no son faltantes', () => {
    expect(readShortages(new ApiError(409, 'No.', { code: 'delivery_required' }))).toBeNull()
    expect(readShortages(new Error('red'))).toBeNull()
  })
})

describe('lista de pedidos', () => {
  it('filtra por producto junto a los demás filtros', async () => {
    const fetchMock = stubFetch(json(200, []))
    await listOrders({ status: ['CONFIRMED', 'RESCHEDULED'], product: 3 })
    expect(call(fetchMock).url).toBe('/api/orders/?status=CONFIRMED%2CRESCHEDULED&product=3')
  })
})
