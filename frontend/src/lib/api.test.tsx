import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { LoadState } from '../components/LoadState'
import { json } from '../test/renderApp'
import { ApiError, FORM_ERRORS, ServerUnavailableError, apiRequest, flattenErrors, query, setUnauthorizedHandler } from './api'
import { createCustomer } from './customers'
import { createOrder } from './orders'
import { useResource } from './useResource'

function stubFetch(...responses: (Response | Error)[]) {
  const fetchMock = vi.fn(async () => {
    const next = responses.shift()
    if (!next) throw new Error('Sin respuesta preparada')
    if (next instanceof Error) throw next
    return next
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

async function rejection(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise
  } catch (error) {
    if (error instanceof ApiError) return error
    throw error
  }
  throw new Error('Se esperaba un error')
}

describe('mapeo de errores del backend', () => {
  it('aplana los errores por campo de DRF, incluidas las líneas del pedido', () => {
    expect(
      flattenErrors({
        customer: ['Elige un cliente.'],
        lines: { '1': { quantity: ['La cantidad debe ser un número entero.'] } },
        non_field_errors: ['Revisa el pedido.'],
      }),
    ).toEqual({
      customer: ['Elige un cliente.'],
      'lines.1.quantity': ['La cantidad debe ser un número entero.'],
      [FORM_ERRORS]: ['Revisa el pedido.'],
    })
    expect(flattenErrors({ lines: ['Agrega al menos un producto.'] })).toEqual({
      lines: ['Agrega al menos un producto.'],
    })
  })

  it('un 400 se convierte en errores por campo y conserva datos extra', async () => {
    stubFetch(
      json(400, {
        phone: ['Este celular ya está registrado a nombre de Juan Soto.'],
        duplicate_of: { id: 3, name: 'Juan Soto', is_active: false },
      }),
    )

    const error = await rejection(
      createCustomer({
        name: 'Ana',
        phone: '912345678',
        address: 'Calle 1',
        commune: 'TEMUCO',
        weekday_from: null,
        weekday_to: null,
        weekend_from: null,
        weekend_to: null,
      }),
    )

    expect(error.status).toBe(400)
    expect(error.fieldErrors).toEqual({ phone: ['Este celular ya está registrado a nombre de Juan Soto.'] })
    expect((error.body as { duplicate_of: unknown }).duplicate_of).toEqual({ id: 3, name: 'Juan Soto', is_active: false })
  })

  it('un 409 entrega el mensaje y el código de la regla', async () => {
    stubFetch(json(409, { detail: 'El pedido está pagado: primero desmarca el pago para cancelarlo.', code: 'paid' }))

    const error = await rejection(apiRequest('/api/orders/1/transition/', { method: 'POST', body: { to: 'CANCELLED' } }))

    expect(error.status).toBe(409)
    expect(error.code).toBe('paid')
    expect(error.message).toBe('El pedido está pagado: primero desmarca el pago para cancelarlo.')
    expect(error.fieldErrors).toEqual({ [FORM_ERRORS]: [error.message] })
  })

  it('un 404 sin detalle usa un mensaje en español', async () => {
    stubFetch(json(404, {}))
    expect((await rejection(apiRequest('/api/orders/99/'))).message).toMatch(/No se encontró/)
  })

  it('un 401 o 403 avisa a la sesión para que la compruebe', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    stubFetch(json(401, { detail: 'Sin sesión.' }), json(403, { detail: 'Sin acceso.' }))

    await rejection(apiRequest('/api/customers/'))
    await rejection(apiRequest('/api/customers/'))

    expect(handler).toHaveBeenCalledTimes(2)
    setUnauthorizedHandler(() => undefined)
  })

  it('las escrituras envían el token CSRF y el cuerpo JSON; las lecturas no', async () => {
    document.cookie = 'csrftoken=token-de-prueba'
    const fetchMock = stubFetch(json(201, { id: 1 }), json(200, []))

    await createOrder({
      customer: 1,
      lines: [{ product: 2, quantity: 3 }],
      address: 'Calle 1',
      commune: 'TEMUCO',
      delivery_date: null,
      window_from: null,
      window_to: null,
      delivery_fee: 0,
      adjustment: 0,
    })
    await apiRequest('/api/orders/')

    const [, write] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(write.method).toBe('POST')
    expect(write.headers).toMatchObject({ 'X-CSRFToken': 'token-de-prueba', 'Content-Type': 'application/json' })
    expect(JSON.parse(write.body as string).lines).toEqual([{ product: 2, quantity: 3 }])
    const [, read] = fetchMock.mock.calls[1] as unknown as [string, RequestInit]
    expect(read.headers).not.toHaveProperty('X-CSRFToken')
  })

  it('un 5xx o una falla de red es servidor no disponible', async () => {
    stubFetch(json(502, {}), new TypeError('Failed to fetch'))
    await expect(apiRequest('/api/orders/')).rejects.toBeInstanceOf(ServerUnavailableError)
    await expect(apiRequest('/api/orders/')).rejects.toBeInstanceOf(ServerUnavailableError)
  })

  it('arma la query omitiendo valores vacíos', () => {
    expect(query({ q: 'jose', include_inactive: true, from: '', to: undefined, active: false })).toBe(
      '?q=jose&include_inactive=1',
    )
    expect(query({})).toBe('')
  })
})

function CustomerNames() {
  const resource = useResource(() => apiRequest<{ name: string }[]>('/api/customers/'))
  return (
    <LoadState resource={resource}>
      {(customers) => (
        <ul>
          {customers.map((customer) => (
            <li key={customer.name}>{customer.name}</li>
          ))}
        </ul>
      )}
    </LoadState>
  )
}

describe('useResource', () => {
  it('muestra la carga, luego el error con reintentar y, al reintentar, los datos', async () => {
    const user = userEvent.setup()
    stubFetch(new TypeError('Failed to fetch'), json(200, [{ name: 'María José Pérez' }]))
    render(<CustomerNames />)

    expect(screen.getByRole('status')).toHaveTextContent('Cargando…')
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo conectar con el servidor')

    await user.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByText('María José Pérez')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('un error del backend muestra su mensaje', async () => {
    stubFetch(json(404, { detail: 'El cliente no existe.' }))
    render(<CustomerNames />)

    expect(await screen.findByRole('alert')).toHaveTextContent('El cliente no existe.')
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeEnabled()
  })
})
