import { afterEach, describe, expect, it, vi } from 'vitest'
import { json } from '../test/renderApp'
import { makeForecast } from '../test/fixtures'
import { committedText, explanationText, getForecast, stockText, windowText } from './forecast'

/** Intl usa espacios especiales (NBSP) en algunos formatos. */
const plain = (text: string) => text.replace(/\s/g, ' ')

afterEach(() => vi.unstubAllGlobals())

describe('API de proyección', () => {
  it('lee la proyección', async () => {
    const forecast = makeForecast()
    const fetchMock = vi.fn(async () => json(200, forecast))
    vi.stubGlobal('fetch', fetchMock)

    await expect(getForecast()).resolves.toEqual(forecast)
    expect(fetchMock).toHaveBeenCalledWith('/api/forecast/', expect.anything())
  })
})

describe('textos de la proyección', () => {
  it('ventana y comprometido', () => {
    expect(plain(windowText({ from: '2026-12-12', to: '2027-01-10' }))).toBe('12 dic – 10 ene')
    expect(committedText({ bags: 80, orders: 5 })).toBe('80 bolsas en 5 pedidos')
    expect(committedText({ bags: 1, orders: 1 })).toBe('1 bolsa en 1 pedido')
  })

  it('año anterior sin factor: nombra el período y dice que el crecimiento no se puede medir', () => {
    const text = plain(explanationText(makeForecast({ recent: null, range: null })))
    expect(text).toContain('mismas fechas del año anterior, entre el 13 de diciembre de 2025 y el 11 de enero de 2026: 600 bolsas')
    expect(text).toContain('El crecimiento todavía no se puede medir')
    expect(text).not.toContain('rango')
  })

  it('año anterior con factor: indica el factor aplicado', () => {
    const forecast = makeForecast({ range: null, recent: null })
    forecast.last_year = { ...forecast.last_year!, bags: 660, growth_factor: 1.1 }
    const text = plain(explanationText(forecast))
    expect(text).toContain('se multiplica por 1,1')
    expect(text).not.toContain('no se puede medir')
  })

  it('con ambos criterios explica el rango', () => {
    expect(explanationText(makeForecast())).toContain('Según el ritmo de las últimas 6 semanas serían 150 bolsas')
  })

  it('ritmo reciente: dice que se basa en las últimas 6 semanas y que no hay año anterior', () => {
    const text = plain(
      explanationText(
        makeForecast({ estimate: { bags: 150, method: 'recent' }, last_year: null, range: null, projection: 150 }),
      ),
    )
    expect(text).toContain('últimas 6 semanas, entre el 31 de octubre de 2026 y el 11 de diciembre de 2026: 210 bolsas')
    expect(text).toContain('5 por día')
    expect(text).toContain('No hay ventas del mismo período del año anterior')
  })

  it('comprometido mayor que el estimado', () => {
    const forecast = makeForecast({
      estimate: { bags: 150, method: 'recent' },
      last_year: null,
      range: null,
      projection: 180,
      committed: { bags: 180, orders: 3 },
    })
    expect(explanationText(forecast)).toContain('la proyección es igual a lo comprometido')
  })

  it('sin datos suficientes', () => {
    const text = explanationText(makeForecast({ estimate: null, last_year: null, recent: null, range: null }))
    expect(text).toContain('no hay datos suficientes para estimar')
    expect(text).toContain('mejorará a medida que se registren entregas')
  })

  it.each([
    [350, 'short', 'Faltarían 350 bolsas'],
    [1, 'short', 'Faltaría 1 bolsa'],
    [-1, 'surplus', 'Sobraría 1 bolsa'],
    [-100, 'surplus', 'Sobrarían 100 bolsas'],
    [0, 'exact', 'Alcanza justo para la proyección'],
  ])('stock con diferencia %i', (difference, kind, text) => {
    expect(stockText({ in_warehouse: 0, difference, stale: false })).toEqual({ kind, text })
  })
})
