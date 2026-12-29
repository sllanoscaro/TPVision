import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Movement, StockLevel } from '../../lib/inventory'
import { makeProduct } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'
import type { FakeRoutes } from '../../test/renderApp'

const pellet = makeProduct({ id: 1 })
const andes = makeProduct({ id: 3, brand: 'Pellet Andes', label: 'Pellet Andes 18 kg', weight_kg: 18, unit_price: 5200 })
const inactive = makeProduct({ id: 2, brand: 'Pellet Norte', label: 'Pellet Norte 18 kg', weight_kg: 18, is_active: false })

const level = (product_id: number, in_warehouse: number, committed = 0, dispatched = 0): StockLevel => ({
  product_id,
  in_warehouse,
  committed,
  available: in_warehouse - committed,
  dispatched,
})

const shipment = (fields: Partial<Extract<Movement, { type: 'shipment' }>> = {}): Movement => ({
  type: 'shipment',
  id: 5,
  date: '2026-12-11',
  created_at: '2026-12-11T14:00:00Z',
  voided_at: null,
  lines: [{ product_id: 1, product: 'Pellet Sur 15 kg', quantity: 80 }],
  bags: 80,
  has_notices: false,
  ...fields,
})

const adjustment = (fields: Partial<Extract<Movement, { type: 'adjustment' }>> = {}): Movement => ({
  type: 'adjustment',
  id: 6,
  date: '2026-12-10',
  created_at: '2026-12-10T21:40:00Z',
  voided_at: null,
  product_id: 1,
  product: 'Pellet Sur 15 kg',
  counted: 117,
  expected: 120,
  difference: -3,
  note: '3 bolsas mojadas',
  ...fields,
})

/** Backend de Inventario con productos, stock y movimientos configurables. */
function inventoryBackend(
  {
    products = [pellet],
    stock = [level(1, 0)],
    movements = [] as Movement[],
  }: { products?: typeof pellet[]; stock?: StockLevel[]; movements?: Movement[] } = {},
  routes: FakeRoutes = {},
) {
  return mockBackend('authenticated', {
    'GET /api/products/': () => products,
    'GET /api/inventory/stock/': () => stock,
    'GET /api/inventory/movements/': ({ url }) => {
      const limit = Number(url.searchParams.get('limit') ?? 20)
      return { results: movements.slice(0, limit), has_more: movements.length > limit }
    },
    ...routes,
  })
}

const writes = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.method !== 'GET' && request.url.startsWith('/api/'))

const card = (name: string) => screen.getByRole('article', { name })
const figures = (article: HTMLElement) =>
  within(article)
    .getAllByRole('term')
    .map((term) => `${term.textContent}: ${term.nextElementSibling?.querySelector('span')?.textContent}`)

describe('stock en Inventario', () => {
  it('muestra el catálogo con las tres cifras de cada producto', async () => {
    inventoryBackend({ products: [pellet, andes], stock: [level(1, 120, 40, 15), level(3, 10, 14)] })
    renderApp('/inventario')

    const sur = await screen.findByRole('article', { name: 'Pellet Sur 15 kg' })
    expect(within(sur).getByRole('heading', { level: 3 })).toHaveTextContent('Pellet Sur 15 kg')
    expect(sur).toHaveTextContent('$4.500 por bolsa')
    await waitFor(() => expect(figures(sur)).toEqual(['En bodega: 120', 'Comprometido: 40', 'Disponible: 80']))
    expect(within(sur).queryByText(/Faltan/)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Registrar cargamento' })).toBeEnabled()
    expect(screen.queryByText(/El control de stock llegará más adelante/)).not.toBeInTheDocument()
  })

  it('un disponible negativo se indica con texto', async () => {
    inventoryBackend({ products: [andes], stock: [level(3, 10, 14)] })
    renderApp('/inventario')

    const article = await screen.findByRole('article', { name: 'Pellet Andes 18 kg' })
    await waitFor(() => expect(figures(article)).toEqual(['En bodega: 10', 'Comprometido: 14', 'Disponible: -4']))
    expect(within(article).getByText('Faltan 4 bolsas')).toBeInTheDocument()
  })

  it('los enlaces llevan a Pedidos filtrados por producto y estado', async () => {
    inventoryBackend({ products: [pellet, andes], stock: [level(1, 120, 40, 15), level(3, 30)] })
    renderApp('/inventario')

    const committed = await screen.findByRole('link', { name: 'Ver pedidos que comprometen Pellet Sur 15 kg' })
    expect(committed).toHaveAttribute('href', '/pedidos?estado=CONFIRMED,RESCHEDULED&producto=1')
    expect(screen.getByRole('link', { name: 'Ver salidas de Pellet Sur 15 kg' })).toHaveAttribute(
      'href',
      '/pedidos?estado=OUT_FOR_DELIVERY,DELIVERED,FINALIZED&producto=1',
    )
    // Sin pedidos comprometidos ni salidas, no hay enlaces.
    expect(within(card('Pellet Andes 18 kg')).queryByRole('link')).not.toBeInTheDocument()
  })

  it('un producto desactivado sin stock no muestra cifras; con stock, sí', async () => {
    const otherInactive = makeProduct({ id: 4, brand: 'Pellet Viejo', label: 'Pellet Viejo 15 kg', is_active: false })
    inventoryBackend({ products: [inactive, otherInactive], stock: [level(2, 0), level(4, 6)] })
    renderApp('/inventario')

    const empty = await screen.findByRole('article', { name: 'Pellet Norte 18 kg' })
    await waitFor(() => expect(figures(card('Pellet Viejo 15 kg'))[0]).toBe('En bodega: 6'))
    expect(within(empty).getByText('Desactivado')).toBeInTheDocument()
    expect(within(empty).queryByRole('term')).not.toBeInTheDocument()
    expect(within(empty).queryByRole('button', { name: /Contar/ })).not.toBeInTheDocument()
    expect(within(card('Pellet Viejo 15 kg')).getByRole('button', { name: 'Contar Pellet Viejo 15 kg' })).toBeInTheDocument()
  })
})

describe('catálogo en Inventario', () => {
  it('sin productos, explica qué hacer', async () => {
    inventoryBackend({ products: [], stock: [] })
    renderApp('/inventario')

    expect(await screen.findByRole('heading', { name: 'Aún no hay productos' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Registrar cargamento' })).toBeDisabled()
  })

  it('agrega un producto con peso decimal escrito con coma', async () => {
    const created = makeProduct({ id: 3, brand: 'Pellet Sur', weight_kg: 15.5, label: 'Pellet Sur 15,5 kg' })
    const backend = inventoryBackend({}, { 'POST /api/products/': () => [201, created] })
    backend.routes['GET /api/products/'] = () => (writes(backend).length ? [created] : [])
    const { user } = renderApp('/inventario')

    await user.click((await screen.findAllByRole('button', { name: 'Agregar producto' }))[0])
    const dialog = screen.getByRole('dialog', { name: 'Agregar producto' })
    expect(within(dialog).getByRole('textbox', { name: 'Marca' })).toHaveFocus()
    await user.type(within(dialog).getByRole('textbox', { name: 'Marca' }), 'Pellet Sur')
    await user.type(within(dialog).getByRole('textbox', { name: 'Peso por bolsa (kg)' }), '15,5')
    await user.type(within(dialog).getByRole('textbox', { name: 'Precio por bolsa ($)' }), '4.500')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar producto' }))

    expect(await screen.findByText('Pellet Sur 15,5 kg quedó en el catálogo.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(writes(backend)[0].body).toEqual({ brand: 'Pellet Sur', weight_kg: 15.5, unit_price: 4500, is_active: true })
    expect(await screen.findByRole('article', { name: 'Pellet Sur 15,5 kg' })).toBeInTheDocument()
  })

  it('valida peso y precio antes de enviar', async () => {
    const backend = inventoryBackend({ products: [] })
    const { user } = renderApp('/inventario')

    await user.click((await screen.findAllByRole('button', { name: 'Agregar producto' }))[0])
    const dialog = screen.getByRole('dialog')
    await user.type(within(dialog).getByRole('textbox', { name: 'Marca' }), 'Pellet Sur')
    await user.type(within(dialog).getByRole('textbox', { name: 'Peso por bolsa (kg)' }), '0')
    await user.type(within(dialog).getByRole('textbox', { name: 'Precio por bolsa ($)' }), '4500,5')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar producto' }))

    const summary = within(dialog).getByRole('alert', { name: 'Revisa estos 2 datos' })
    expect(summary).toHaveTextContent('El peso debe ser un número mayor que cero')
    expect(summary).toHaveTextContent('El precio debe ser un número entero de pesos, sin decimales.')
    expect(writes(backend)).toEqual([])
  })

  it('informa si el producto ya existe', async () => {
    inventoryBackend(
      {},
      {
        'POST /api/products/': () => [400, { brand: ['Ese producto ya existe: hay otro con la misma marca y el mismo peso.'] }],
      },
    )
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: 'Agregar producto' }))
    const dialog = screen.getByRole('dialog')
    await user.type(within(dialog).getByRole('textbox', { name: 'Marca' }), 'pellet sur')
    await user.type(within(dialog).getByRole('textbox', { name: 'Peso por bolsa (kg)' }), '15')
    await user.type(within(dialog).getByRole('textbox', { name: 'Precio por bolsa ($)' }), '4500')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar producto' }))

    expect(await within(dialog).findByRole('textbox', { name: 'Marca' })).toHaveAccessibleDescription(
      'Ese producto ya existe: hay otro con la misma marca y el mismo peso.',
    )
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('el diálogo de edición sigue funcionando: precio y desactivación', async () => {
    const backend = inventoryBackend({}, { 'PATCH /api/products/1/': ({ body }) => ({ ...pellet, ...(body as object) }) })
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: 'Editar Pellet Sur 15 kg' }))
    const dialog = screen.getByRole('dialog', { name: 'Editar Pellet Sur 15 kg' })
    const price = within(dialog).getByRole('textbox', { name: 'Precio por bolsa ($)' })
    expect(price).toHaveAccessibleDescription('Un cambio de precio solo se aplica a los pedidos nuevos.')
    await user.clear(price)
    await user.type(price, '4800')
    await user.click(within(dialog).getByRole('checkbox', { name: /Producto activo/ }))
    await user.click(within(dialog).getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText('Se guardaron los cambios de Pellet Sur 15 kg.')).toBeInTheDocument()
    expect(writes(backend)[0].body).toMatchObject({ unit_price: 4800, is_active: false })
  })

  it('si el producto tiene pedidos o movimientos, no lo elimina y ofrece desactivarlo', async () => {
    const backend = inventoryBackend(
      {},
      {
        'DELETE /api/products/1/': () => [
          409,
          {
            detail: 'Este producto tiene pedidos o movimientos de stock y no se puede eliminar. Puedes desactivarlo.',
            code: 'used_in_orders',
          },
        ],
        'PATCH /api/products/1/': () => ({ ...pellet, is_active: false }),
      },
    )
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: 'Editar Pellet Sur 15 kg' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Eliminar' }))
    const confirm = screen.getByRole('dialog', { name: '¿Eliminar Pellet Sur 15 kg?' })
    expect(confirm).toHaveTextContent('nunca se usó en un pedido, un cargamento ni un ajuste de stock')
    await user.click(within(confirm).getByRole('button', { name: 'Eliminar producto' }))

    const offer = await within(screen.getByRole('dialog')).findByRole('alert')
    expect(offer).toHaveTextContent('tiene pedidos o movimientos de stock y no se puede eliminar')
    await user.click(within(offer).getByRole('button', { name: 'Desactivar producto' }))

    expect(await screen.findByText(/quedó desactivado/)).toBeInTheDocument()
    expect(writes(backend).map((request) => [request.method, request.body])).toEqual([
      ['DELETE', undefined],
      ['PATCH', { is_active: false }],
    ])
  })
})

describe('registrar cargamento', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 11, 15, 0) })
  })
  afterEach(() => vi.useRealTimers())

  it('registra un cargamento con dos productos y avisa el total', async () => {
    let shipped = false
    const backend = inventoryBackend(
      { products: [pellet, andes, inactive], stock: [level(1, 0), level(3, 0), level(2, 0)] },
      {
        'POST /api/inventory/shipments/': () => {
          shipped = true
          return [201, shipment({ bags: 120 })]
        },
      },
    )
    backend.routes['GET /api/inventory/stock/'] = () => (shipped ? [level(1, 80), level(3, 40), level(2, 0)] : [level(1, 0), level(3, 0), level(2, 0)])
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: 'Registrar cargamento' }))
    const dialog = screen.getByRole('dialog', { name: 'Registrar cargamento' })
    const date = within(dialog).getByLabelText(/Fecha de llegada/)
    expect(date).toHaveValue('2026-12-11')
    expect(date).toHaveAttribute('max', '2026-12-11')
    expect(date).toHaveFocus()

    const first = within(dialog).getByRole('listitem', { name: 'Producto 1' })
    // Solo los productos activos.
    expect(within(first).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Elige un producto',
      'Pellet Sur 15 kg',
      'Pellet Andes 18 kg',
    ])
    await user.selectOptions(within(first).getByRole('combobox', { name: /Producto/ }), 'Pellet Sur 15 kg')
    await user.type(within(first).getByRole('textbox', { name: /Bolsas/ }), '80')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar otro producto' }))
    const second = within(dialog).getByRole('listitem', { name: 'Producto 2' })
    expect(within(second).getByRole('combobox', { name: /Producto/ })).toHaveFocus()
    expect(within(second).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Elige un producto',
      'Pellet Andes 18 kg',
    ])
    await user.selectOptions(within(second).getByRole('combobox', { name: /Producto/ }), 'Pellet Andes 18 kg')
    await user.type(within(second).getByRole('textbox', { name: /Bolsas/ }), '40')
    expect(within(dialog).getByText('Total: 120 bolsas')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Quitar Pellet Andes 18 kg' })).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Registrar cargamento' }))

    expect(await screen.findByText(/^Cargamento registrado: \+120 bolsas\./)).toBeInTheDocument()
    // Avisar es opcional: el registro ya quedó hecho.
    expect(within(screen.getAllByRole('status')[0]).getByRole('link', { name: 'Avisar a los clientes' })).toHaveAttribute(
      'href',
      '/inventario/cargamentos/5/aviso',
    )
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(writes(backend)[0].body).toEqual({
      arrival_date: '2026-12-11',
      lines: [
        { product: 1, quantity: 80 },
        { product: 3, quantity: 40 },
      ],
    })
    await waitFor(() => expect(figures(card('Pellet Andes 18 kg'))[0]).toBe('En bodega: 40'))
  })

  it('valida antes de enviar: producto, cantidad y fecha futura', async () => {
    const backend = inventoryBackend()
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: 'Registrar cargamento' }))
    const dialog = screen.getByRole('dialog')
    const date = within(dialog).getByLabelText(/Fecha de llegada/)
    await user.clear(date)
    await user.type(date, '2026-12-12')
    await user.type(within(dialog).getByRole('textbox', { name: /Bolsas/ }), '2,5')
    await user.click(within(dialog).getByRole('button', { name: 'Registrar cargamento' }))

    const summary = within(dialog).getByRole('alert', { name: 'Revisa estos 3 datos' })
    expect(within(summary).getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'La fecha de llegada no puede ser posterior a hoy.',
      'Elige un producto.',
      'La cantidad debe ser un número entero de bolsas mayor que cero.',
    ])
    expect(writes(backend)).toEqual([])
  })

  it('muestra los errores del servidor bajo cada línea', async () => {
    inventoryBackend(
      { products: [pellet, andes] },
      {
        'POST /api/inventory/shipments/': () => [
          400,
          { lines: { '1': { product: ['Pellet Andes 18 kg está desactivado: elige otro producto.'] } } },
        ],
      },
    )
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: 'Registrar cargamento' }))
    const dialog = screen.getByRole('dialog')
    await user.selectOptions(within(dialog).getByRole('combobox', { name: /Producto/ }), 'Pellet Sur 15 kg')
    await user.type(within(dialog).getByRole('textbox', { name: /Bolsas/ }), '10')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar otro producto' }))
    const second = within(dialog).getByRole('listitem', { name: 'Producto 2' })
    await user.selectOptions(within(second).getByRole('combobox', { name: /Producto/ }), 'Pellet Andes 18 kg')
    await user.type(within(second).getByRole('textbox', { name: /Bolsas/ }), '5')
    await user.click(within(dialog).getByRole('button', { name: 'Registrar cargamento' }))

    const select = within(within(dialog).getByRole('listitem', { name: 'Pellet Andes 18 kg' })).getByRole('combobox')
    await waitFor(() =>
      expect(select).toHaveAccessibleDescription('Pellet Andes 18 kg está desactivado: elige otro producto.'),
    )
    expect(within(dialog).getByRole('alert', { name: 'Revisa este dato' })).toBeInTheDocument()
  })
})

describe('ajustar stock', () => {
  it('desde Contar, muestra lo esperado y la diferencia en vivo, y registra el ajuste', async () => {
    const backend = inventoryBackend(
      { stock: [level(1, 120)] },
      { 'POST /api/inventory/adjustments/': () => [201, adjustment()] },
    )
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: 'Contar Pellet Sur 15 kg' }))
    const dialog = screen.getByRole('dialog', { name: 'Ajustar stock' })
    expect(within(dialog).getByRole('combobox', { name: /Producto/ })).toHaveDisplayValue('Pellet Sur 15 kg')
    expect(dialog).toHaveTextContent('Según el sistema hay 120 bolsas en bodega.')
    const counted = within(dialog).getByRole('textbox', { name: /Bolsas contadas/ })
    expect(counted).toHaveFocus()
    expect(counted).toHaveAccessibleDescription('Según el sistema hay 120 bolsas en bodega.')

    await user.type(counted, '117')
    const output = within(dialog).getByRole('status')
    expect(output).toHaveTextContent('Diferencia: −3 bolsas')
    expect(output).toHaveAttribute('aria-live', 'polite')
    await user.type(within(dialog).getByRole('textbox', { name: 'Nota (opcional)' }), '3 bolsas mojadas')
    await user.click(within(dialog).getByRole('button', { name: 'Guardar ajuste' }))

    expect(
      await screen.findByText('Ajuste registrado: Pellet Sur 15 kg queda con 117 bolsas en bodega (−3 bolsas).'),
    ).toBeInTheDocument()
    expect(writes(backend)[0].body).toEqual({ product: 1, counted: 117, expected: 120, note: '3 bolsas mojadas' })
  })

  it('con el conteo igual al esperado, no deja guardar', async () => {
    const backend = inventoryBackend({ stock: [level(1, 50)] })
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: 'Contar Pellet Sur 15 kg' }))
    const dialog = screen.getByRole('dialog')
    await user.type(within(dialog).getByRole('textbox', { name: /Bolsas contadas/ }), '50')

    expect(within(dialog).getByRole('status')).toHaveTextContent('El conteo coincide con el stock: no hay nada que ajustar.')
    expect(within(dialog).getByRole('button', { name: 'Guardar ajuste' })).toBeDisabled()
    expect(writes(backend)).toEqual([])
  })

  it('si el stock cambió mientras se contaba, actualiza lo esperado y la diferencia', async () => {
    let attempts = 0
    const backend = inventoryBackend(
      { stock: [level(1, 120)] },
      {
        'POST /api/inventory/adjustments/': () => {
          attempts += 1
          return attempts === 1
            ? [409, { detail: 'El stock cambió mientras contabas.', code: 'stock_changed', in_warehouse: 110 }]
            : [201, adjustment({ counted: 117, expected: 110, difference: 7 })]
        },
      },
    )
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: 'Contar Pellet Sur 15 kg' }))
    const dialog = screen.getByRole('dialog')
    await user.type(within(dialog).getByRole('textbox', { name: /Bolsas contadas/ }), '117')
    await user.click(within(dialog).getByRole('button', { name: 'Guardar ajuste' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('El stock cambió mientras contabas: revisa la diferencia.')
    expect(dialog).toHaveTextContent('Según el sistema hay 110 bolsas en bodega.')
    expect(within(dialog).getByRole('status')).toHaveTextContent('Diferencia: +7 bolsas')
    await user.click(within(dialog).getByRole('button', { name: 'Guardar ajuste' }))

    expect(await screen.findByText(/Ajuste registrado/)).toBeInTheDocument()
    expect(writes(backend).map((request) => (request.body as { expected: number }).expected)).toEqual([120, 110])
  })
})

describe('movimientos', () => {
  it('sin movimientos, invita al primer conteo', async () => {
    inventoryBackend()
    const { user } = renderApp('/inventario')

    const empty = await screen.findByRole('heading', { name: 'Aún no hay movimientos' })
    expect(empty.parentElement).toHaveTextContent('Empieza contando las bolsas que tienes hoy en bodega')
    await user.click(within(empty.parentElement as HTMLElement).getByRole('button', { name: 'Ajustar stock' }))
    expect(screen.getByRole('dialog', { name: 'Ajustar stock' })).toBeInTheDocument()
  })

  it('lista cargamentos y ajustes, y distingue los anulados con texto', async () => {
    inventoryBackend({
      movements: [shipment(), adjustment(), adjustment({ id: 7, voided_at: '2026-12-11T15:00:00Z', note: '' })],
    })
    renderApp('/inventario')

    const list = await screen.findByRole('list', { name: 'Movimientos' })
    const items = within(list).getAllByRole('listitem').filter((item) => item.parentElement === list)
    expect(items.map((item) => item.textContent)).toEqual([
      'Cargamento · vie, 11 dicAnular el cargamento del vie, 11 dicPellet Sur 15 kg: +80 bolsasAvisar a los clientes del cargamento del vie, 11 dic',
      'Ajuste · 10 dic 2026, 18:40Anular el ajuste de Pellet Sur 15 kg del jue, 10 dicPellet Sur 15 kg: −3 bolsas (contadas 117 de 120)“3 bolsas mojadas”',
      'Ajuste · 10 dic 2026, 18:40Anulado el 11 dicPellet Sur 15 kg: −3 bolsas (contadas 117 de 120)',
    ])
    expect(within(items[2]).queryByRole('button')).not.toBeInTheDocument()
  })

  it('anula un cargamento tras confirmar el efecto', async () => {
    let voided = false
    const backend = inventoryBackend(
      { stock: [level(1, 80)], movements: [shipment()] },
      {
        'POST /api/inventory/shipments/5/void/': () => {
          voided = true
          return shipment({ voided_at: '2026-12-11T15:00:00Z' })
        },
      },
    )
    backend.routes['GET /api/inventory/movements/'] = () => ({
      results: [shipment({ voided_at: voided ? '2026-12-11T15:00:00Z' : null })],
      has_more: false,
    })
    backend.routes['GET /api/inventory/stock/'] = () => [level(1, voided ? 0 : 80)]
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: 'Anular el cargamento del vie, 11 dic' }))
    const confirm = screen.getByRole('dialog', { name: '¿Anular el cargamento del vie, 11 dic?' })
    expect(confirm).toHaveAccessibleDescription(
      'Pellet Sur 15 kg dejará de sumar 80 bolsas. Seguirá en la lista, marcado como anulado. No se puede deshacer.',
    )
    expect(within(confirm).getByRole('button', { name: 'No anular' })).toHaveFocus()
    await user.click(within(confirm).getByRole('button', { name: 'Anular cargamento' }))

    expect(await screen.findByText('Se anuló el cargamento del vie, 11 dic.')).toBeInTheDocument()
    expect(await screen.findByText('Anulado el 11 dic')).toBeInTheDocument()
    await waitFor(() => expect(figures(card('Pellet Sur 15 kg'))[0]).toBe('En bodega: 0'))
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Movimientos' })).toHaveFocus())
    expect(writes(backend).map((request) => request.url)).toEqual(['/api/inventory/shipments/5/void/'])
  })

  it('anula un ajuste: el efecto dice cuántas bolsas vuelve a sumar', async () => {
    const backend = inventoryBackend(
      { movements: [adjustment()] },
      { 'POST /api/inventory/adjustments/6/void/': () => adjustment({ voided_at: '2026-12-11T15:00:00Z' }) },
    )
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: /^Anular el ajuste de Pellet Sur 15 kg/ }))
    const confirm = screen.getByRole('dialog')
    expect(confirm).toHaveTextContent('Pellet Sur 15 kg volverá a sumar 3 bolsas en bodega.')
    await user.click(within(confirm).getByRole('button', { name: 'Anular ajuste' }))

    expect(await screen.findByText('Se anuló el ajuste de Pellet Sur 15 kg del jue, 10 dic.')).toBeInTheDocument()
    expect(writes(backend).map((request) => request.url)).toEqual(['/api/inventory/adjustments/6/void/'])
  })

  it('"Mostrar más" carga la página siguiente y lleva el foco al primer movimiento nuevo', async () => {
    const many = Array.from({ length: 25 }, (_, index) =>
      adjustment({ id: 100 + index, note: `Conteo ${index + 1}`, created_at: `2026-12-${String(25 - index).padStart(2, '0')}T15:00:00Z`, date: `2026-12-${String(25 - index).padStart(2, '0')}` }),
    )
    const backend = inventoryBackend({ movements: many })
    const { user } = renderApp('/inventario')

    const list = await screen.findByRole('list', { name: 'Movimientos' })
    const top = () => within(list).getAllByRole('listitem').filter((item) => item.parentElement === list)
    expect(top()).toHaveLength(20)
    await user.click(screen.getByRole('button', { name: 'Mostrar más' }))

    await waitFor(() => expect(top()).toHaveLength(25))
    expect(screen.queryByRole('button', { name: 'Mostrar más' })).not.toBeInTheDocument()
    await waitFor(() => expect(top()[20]).toHaveFocus())
    expect(top()[20]).toHaveTextContent('Conteo 21')
    expect(backend.requests.filter((request) => request.url.includes('movements')).map((request) => request.url)).toEqual([
      '/api/inventory/movements/?limit=20&offset=0',
      '/api/inventory/movements/?limit=40&offset=0',
    ])
  })

  it('el enlace de comprometido abre Pedidos filtrado', async () => {
    const backend = inventoryBackend({ stock: [level(1, 120, 40)] })
    backend.routes['GET /api/orders/'] = () => []
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('link', { name: 'Ver pedidos que comprometen Pellet Sur 15 kg' }))

    expect(currentPath()).toBe('/pedidos?estado=CONFIRMED,RESCHEDULED&producto=1')
    expect(await screen.findByRole('combobox', { name: 'Producto' })).toHaveDisplayValue('Pellet Sur 15 kg')
  })
})

describe('avisos a los clientes', () => {
  it('cada cargamento lleva a su aviso; uno anulado, solo si tuvo envíos', async () => {
    const voided_at = '2026-12-12T12:00:00Z'
    inventoryBackend({
      movements: [shipment(), shipment({ id: 6, voided_at, has_notices: true }), shipment({ id: 7, voided_at }), adjustment()],
    })
    renderApp('/inventario')

    const list = await screen.findByRole('list', { name: 'Movimientos' })
    expect(within(list).getAllByRole('link').map((link) => [link.textContent, link.getAttribute('href')])).toEqual([
      ['Avisar a los clientes del cargamento del vie, 11 dic', '/inventario/cargamentos/5/aviso'],
      ['Ver avisos enviados del cargamento del vie, 11 dic', '/inventario/cargamentos/6/aviso'],
    ])
  })
})
