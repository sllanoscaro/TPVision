import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { Forecast } from '../../lib/forecast'
import { makeForecast } from '../../test/fixtures'
import { currentPath, json, mockBackend, renderApp } from '../../test/renderApp'

/** Intl usa espacios especiales (NBSP) en algunos formatos. */
const plain = (text: string | null) => (text ?? '').replace(/\s/g, ' ')

function open(forecast: Forecast) {
  mockBackend('authenticated', { 'GET /api/forecast/': () => forecast })
  return renderApp('/proyeccion')
}

const section = (name: string) => screen.getByRole('region', { name })

/** Pares "término: descripción" del desglose. */
const breakdown = () =>
  within(section('Ventas proyectadas'))
    .getAllByRole('term')
    .map((term) => `${term.textContent}: ${term.nextElementSibling?.textContent}`)

describe('sección Proyección', () => {
  it('muestra la ventana, la proyección, el rango y el desglose', async () => {
    open(makeForecast())

    expect(await screen.findByText('600')).toBeInTheDocument()
    expect(plain(screen.getByText(/próximos 30 días/).textContent)).toBe(
      'Bolsas que se venderían en los próximos 30 días: 12 dic – 10 ene.',
    )
    const main = section('Ventas proyectadas')
    expect(within(main).getByText('600').closest('p')).toHaveTextContent('600 bolsas')
    expect(within(main).getByText('Entre 150 y 600 bolsas, según el criterio.')).toBeInTheDocument()
    expect(breakdown()).toEqual([
      'Comprometido: 80 bolsas en 5 pedidos',
      'Estimado: 600 bolsas, según el año anterior',
    ])
    expect(screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent)).toEqual([
      'Ventas proyectadas',
      'Cómo se calculó',
      'Comparación con el stock',
    ])
  })

  it('según el año anterior con factor 1: nombra el período y dice que el crecimiento no se puede medir', async () => {
    open(makeForecast({ range: null, recent: null }))

    const how = await screen.findByRole('region', { name: 'Cómo se calculó' })
    expect(plain(how.textContent)).toContain('entre el 13 de diciembre de 2025 y el 11 de enero de 2026')
    expect(how).toHaveTextContent('El crecimiento todavía no se puede medir')
    expect(screen.queryByText(/según el criterio/)).not.toBeInTheDocument()
  })

  it('según el ritmo reciente: se basa en las últimas 6 semanas y no hay año anterior', async () => {
    open(makeForecast({ estimate: { bags: 150, method: 'recent' }, last_year: null, range: null, projection: 150 }))

    const how = await screen.findByRole('region', { name: 'Cómo se calculó' })
    expect(how).toHaveTextContent('Se basa en las ventas de las últimas 6 semanas')
    expect(how).toHaveTextContent('No hay ventas del mismo período del año anterior')
    expect(breakdown()).toContain('Estimado: 150 bolsas, según las últimas 6 semanas')
  })

  it('sin datos suficientes: lo indica y muestra solo el comprometido, sin un estimado en cero', async () => {
    open(
      makeForecast({
        estimate: null,
        last_year: null,
        recent: null,
        range: null,
        projection: 30,
        committed: { bags: 30, orders: 2 },
        stock: { in_warehouse: 250, difference: -220, stale: false },
      }),
    )

    const main = await screen.findByRole('region', { name: 'Ventas proyectadas' })
    expect(within(main).getByText(/No hay datos suficientes para estimar/)).toHaveTextContent(
      'mejorará a medida que se registren entregas',
    )
    expect(within(main).getByText('30').closest('p')).toHaveTextContent('30 bolsas')
    expect(breakdown()).toEqual(['Comprometido: 30 bolsas en 2 pedidos', 'Estimado: Sin datos suficientes'])
  })

  it('stock: faltan bolsas', async () => {
    open(makeForecast())

    const stock = await screen.findByRole('region', { name: 'Comparación con el stock' })
    expect(stock).toHaveTextContent('En bodega: 250 bolsas')
    expect(within(stock).getByText('Faltarían 350 bolsas')).toBeInTheDocument()
    expect(within(stock).queryByRole('link', { name: 'Ir a Inventario' })).not.toBeInTheDocument()
  })

  it('stock: sobran bolsas', async () => {
    open(makeForecast({ stock: { in_warehouse: 700, difference: -100, stale: false } }))

    const stock = await screen.findByRole('region', { name: 'Comparación con el stock' })
    expect(within(stock).getByText('Sobrarían 100 bolsas')).toBeInTheDocument()
  })

  it('stock desactualizado: lo advierte y enlaza a Inventario', async () => {
    const { user } = open(makeForecast({ stock: { in_warehouse: 210, difference: 390, stale: true } }))

    const stock = await screen.findByRole('region', { name: 'Comparación con el stock' })
    expect(within(stock).getByRole('note')).toHaveTextContent('El stock no está al día')
    await user.click(within(stock).getByRole('link', { name: 'Ir a Inventario' }))
    expect(currentPath()).toBe('/inventario')
  })

  it('si falla la carga, muestra el error y permite reintentar', async () => {
    let calls = 0
    mockBackend('authenticated', {
      'GET /api/forecast/': () => (++calls === 1 ? json(400, { detail: 'Error de prueba.' }) : makeForecast()),
    })
    const { user } = renderApp('/proyeccion')

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo cargar la informaciónError de prueba.')
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('600')).toBeInTheDocument()
  })
})
