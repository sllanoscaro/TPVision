import { afterEach, describe, expect, it, vi } from 'vitest'
import { json } from '../test/renderApp'
import { ApiError } from './api'
import {
  InventoryConflict,
  getStock,
  listMovements,
  registerCount,
  registerShipment,
  stockByProduct,
  voidAdjustment,
  voidShipment,
} from './inventory'

function stubFetch(response: Response) {
  const fetchMock = vi.fn(async () => response.clone())
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => vi.unstubAllGlobals())

const call = (fetchMock: ReturnType<typeof stubFetch>) => {
  const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
  return { url, method: init.method ?? 'GET', body: init.body ? JSON.parse(String(init.body)) : undefined }
}

describe('API de inventario', () => {
  it('lee el stock y lo indexa por producto', async () => {
    const levels = [{ product_id: 3, in_warehouse: 10, committed: 14, available: -4, dispatched: 0 }]
    const fetchMock = stubFetch(json(200, levels))

    const result = await getStock()

    expect(call(fetchMock).url).toBe('/api/inventory/stock/')
    expect(stockByProduct(result).get(3)?.available).toBe(-4)
  })

  it('registra cargamentos y ajustes, y anula', async () => {
    const fetchMock = stubFetch(json(201, {}))
    const shipment = { arrival_date: '2026-12-11', lines: [{ product: 3, quantity: 80 }] }
    await registerShipment(shipment)
    expect(call(fetchMock)).toEqual({ url: '/api/inventory/shipments/', method: 'POST', body: shipment })

    fetchMock.mockClear()
    await registerCount({ product: 3, counted: 117, expected: 120, note: '' })
    expect(call(fetchMock)).toMatchObject({ url: '/api/inventory/adjustments/', method: 'POST' })

    fetchMock.mockClear()
    await voidShipment(5)
    expect(call(fetchMock)).toMatchObject({ url: '/api/inventory/shipments/5/void/', method: 'POST' })

    fetchMock.mockClear()
    await voidAdjustment(6)
    expect(call(fetchMock)).toMatchObject({ url: '/api/inventory/adjustments/6/void/', method: 'POST' })
  })

  it('pide los movimientos por páginas', async () => {
    const fetchMock = stubFetch(json(200, { results: [], has_more: false }))
    await listMovements({ offset: 20 })
    expect(call(fetchMock).url).toBe('/api/inventory/movements/?limit=20&offset=20')
  })

  it('el stock que cambió trae el valor actual en bodega', async () => {
    stubFetch(json(409, { detail: 'El stock cambió mientras contabas.', code: 'stock_changed', in_warehouse: 110 }))

    const failure = await registerCount({ product: 3, counted: 117, expected: 120, note: '' }).catch((e: unknown) => e)

    expect(failure).toBeInstanceOf(InventoryConflict)
    expect(failure).toMatchObject({ status: 409, code: 'stock_changed', inWarehouse: 110 })
    expect((failure as ApiError).fieldErrors).toEqual({ _form: ['El stock cambió mientras contabas.'] })
  })

  it.each([
    ['count_matches', 'El conteo coincide con el stock: no hay nada que ajustar.'],
    ['already_voided', 'Este cargamento ya está anulado.'],
  ])('mapea el 409 %s', async (code, detail) => {
    stubFetch(json(409, { detail, code }))
    const failure = await voidShipment(1).catch((e: unknown) => e)
    expect(failure).toMatchObject({ code, message: detail })
    expect((failure as InventoryConflict).inWarehouse).toBeUndefined()
  })

  it('los errores de datos siguen siendo ApiError con errores por campo', async () => {
    stubFetch(json(400, { lines: { '0': { quantity: ['La cantidad debe ser un número entero de bolsas mayor que cero.'] } } }))
    const failure = await registerShipment({ arrival_date: '2026-12-11', lines: [] }).catch((e: unknown) => e)
    expect(failure).not.toBeInstanceOf(InventoryConflict)
    expect((failure as ApiError).fieldErrors).toEqual({
      'lines.0.quantity': ['La cantidad debe ser un número entero de bolsas mayor que cero.'],
    })
  })
})
