import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { makeProduct } from '../../test/fixtures'
import { mockBackend, renderApp } from '../../test/renderApp'

const pellet = makeProduct({ id: 1 })
const inactive = makeProduct({ id: 2, brand: 'Pellet Norte', label: 'Pellet Norte 18 kg', weight_kg: 18, is_active: false })

const writes = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.method !== 'GET' && request.url.startsWith('/api/'))

describe('catálogo en Inventario', () => {
  it('muestra marca, peso, precio y estado de cada producto', async () => {
    mockBackend('authenticated', { 'GET /api/products/': () => [pellet, inactive] })
    renderApp('/inventario')

    const list = await screen.findByRole('list', { name: 'Productos' })
    expect(within(list).getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Pellet Sur 15 kgActivo$4.500 por bolsa',
      'Pellet Norte 18 kgDesactivado$4.500 por bolsa',
    ])
  })

  it('sin productos, explica qué hacer', async () => {
    mockBackend('authenticated', { 'GET /api/products/': () => [] })
    renderApp('/inventario')

    expect(await screen.findByRole('heading', { name: 'Aún no hay productos' })).toBeInTheDocument()
  })

  it('agrega un producto con peso decimal escrito con coma', async () => {
    const created = makeProduct({ id: 3, brand: 'Pellet Sur', weight_kg: 15.5, label: 'Pellet Sur 15,5 kg' })
    const backend = mockBackend('authenticated', {
      'GET /api/products/': () => (writes(backend).length ? [created] : []),
      'POST /api/products/': () => [201, created],
    })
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
    expect(await screen.findByRole('button', { name: /Pellet Sur 15,5 kg/ })).toBeInTheDocument()
  })

  it('valida peso y precio antes de enviar', async () => {
    const backend = mockBackend('authenticated', { 'GET /api/products/': () => [] })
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
    mockBackend('authenticated', {
      'GET /api/products/': () => [pellet],
      'POST /api/products/': () => [400, { brand: ['Ese producto ya existe: hay otro con la misma marca y el mismo peso.'] }],
    })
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

  it('edita el precio y avisa que solo afecta a pedidos nuevos', async () => {
    const backend = mockBackend('authenticated', {
      'GET /api/products/': () => [pellet],
      'PATCH /api/products/1/': ({ body }) => ({ ...pellet, ...(body as object) }),
    })
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: /Pellet Sur 15 kg/ }))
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

  it('si el producto se usó en pedidos, no lo elimina y ofrece desactivarlo', async () => {
    const backend = mockBackend('authenticated', {
      'GET /api/products/': () => [pellet],
      'DELETE /api/products/1/': () => [409, { detail: 'Este producto se usó en pedidos.', code: 'used_in_orders' }],
      'PATCH /api/products/1/': () => ({ ...pellet, is_active: false }),
    })
    const { user } = renderApp('/inventario')

    await user.click(await screen.findByRole('button', { name: /Pellet Sur 15 kg/ }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Eliminar' }))
    const confirm = screen.getByRole('dialog', { name: '¿Eliminar Pellet Sur 15 kg?' })
    await user.click(within(confirm).getByRole('button', { name: 'Eliminar producto' }))

    const offer = await screen.findByRole('alert')
    expect(offer).toHaveTextContent('se usó en pedidos y no se puede eliminar')
    await user.click(within(offer).getByRole('button', { name: 'Desactivar producto' }))

    expect(await screen.findByText(/quedó desactivado/)).toBeInTheDocument()
    expect(writes(backend).map((request) => [request.method, request.body])).toEqual([
      ['DELETE', undefined],
      ['PATCH', { is_active: false }],
    ])
  })
})
