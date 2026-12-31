import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import type { LinkState, PublicForm } from '../../lib/publicOrder'
import { Root } from '../../Root'
import { json } from '../../test/renderApp'

const CONTACT = 'https://wa.me/56987654321'

function makeForm(fields: Partial<PublicForm> = {}): PublicForm {
  return {
    order_id: null,
    new_customer: false,
    products: [
      { id: 3, label: 'Pellet Sur 15 kg', unit_price: 4500, quantity: null },
      { id: 7, label: 'Roble 15 kg', unit_price: 6000, quantity: null },
    ],
    delivery_fee: 2000,
    adjustment: 0,
    first_date: '2027-01-05',
    last_date: '2027-02-03',
    windows: [
      { id: '09:00-12:00', title: '09:00 a 12:00' },
      { id: '18:00-21:00', title: '18:00 a 21:00' },
    ],
    date: '',
    window: '',
    ...fields,
  }
}

const open = (fields?: Partial<PublicForm>): LinkState => ({
  status: 'open',
  contact_url: CONTACT,
  correction: Boolean(fields?.order_id),
  form: makeForm(fields),
})
const used = (fields = {}): LinkState => ({
  status: 'used',
  contact_url: CONTACT,
  correction: false,
  order: { id: 12, total: 47000 },
  can_order_again: true,
  ...fields,
})

type Call = { method: string; url: string; token: string; credentials?: string; body: unknown }

/** Responde a cada solicitud, en orden; la última respuesta se repite. */
function renderPage(...answers: (LinkState | Response | Error | Promise<Response>)[]) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit) => {
      const headers = init.headers as Record<string, string>
      calls.push({
        method: init.method ?? 'GET',
        url,
        token: headers['X-Order-Token'],
        credentials: init.credentials,
        body: init.body ? JSON.parse(String(init.body)) : undefined,
      })
      const answer = answers.length > 1 ? answers.shift()! : answers[0]
      if (answer instanceof Error) throw answer
      if (answer instanceof Promise) return answer
      return answer instanceof Response ? answer.clone() : json(200, answer)
    }),
  )
  render(
    <MemoryRouter initialEntries={['/pedir#token-1']}>
      <Root />
    </MemoryRouter>,
  )
  return { calls, user: userEvent.setup() }
}

const bags = (label: string) => screen.findByRole('textbox', { name: `Bolsas de ${label}` })
const heading = (name: string) => screen.findByRole('heading', { level: 1, name })

async function fill(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await bags('Pellet Sur 15 kg'), '10')
  await user.type(screen.getByLabelText(/Fecha/), '2027-01-08')
  await user.click(screen.getByRole('radio', { name: '18:00 a 21:00' }))
}

const submit = (name = 'Enviar pedido') => screen.getByRole('button', { name })

describe('formulario público de pedido', () => {
  it('un cliente registrado pide sin sesión, sin menú y sin repetir sus datos', async () => {
    const { calls, user } = renderPage(open(), json(201, used()))

    expect(await heading('Haz tu pedido')).toHaveFocus()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
    expect(screen.queryByLabelText(/Nombre/)).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Escríbenos por WhatsApp' })).toHaveAttribute('href', CONTACT)

    const total = screen.getByRole('region', { name: 'Total del pedido' })
    expect(total).toHaveTextContent('Total—')
    await fill(user)
    await user.type(await bags('Roble 15 kg'), '1')
    expect(total).toHaveTextContent('10 bolsas de Pellet Sur 15 kg$45.000')
    expect(total).toHaveTextContent('Despacho$2.000')
    expect(total).toHaveTextContent('Total$53.000')

    await user.click(submit())
    expect(await heading('Recibimos tu pedido #12')).toHaveFocus()
    expect(screen.getByText('$47.000')).toBeVisible()
    expect(screen.getByText(/revisa el resumen/)).toBeVisible()

    // Solo llama a la API del formulario, con el token y sin cookies.
    expect(calls.map(({ method, url }) => `${method} ${url}`)).toEqual(['GET /api/order-form/', 'POST /api/order-form/'])
    expect(calls.every((call) => call.token === 'token-1' && call.credentials === 'omit')).toBe(true)
    expect(calls[1].body).toEqual({ quantities: { 3: '10', 7: '1' }, date: '2027-01-08', window: '18:00-21:00' })
  })

  it('un número nuevo indica sus datos, y los avisos parten sin marcar', async () => {
    const { calls, user } = renderPage(open({ new_customer: true }), json(201, used()))
    await fill(user)
    await user.type(screen.getByLabelText(/Nombre/), 'Luis Soto')
    await user.type(screen.getByLabelText(/Dirección/), 'Los Aromos 45')
    await user.click(screen.getByRole('radio', { name: 'Padre Las Casas' }))
    expect(screen.getByRole('checkbox', { name: /Quiero recibir avisos/ })).not.toBeChecked()

    await user.click(submit())
    await heading('Recibimos tu pedido #12')
    expect(calls[1].body).toMatchObject({ name: 'Luis Soto', address: 'Los Aromos 45', commune: 'PLC', notices: false })
  })

  it('una corrección trae los datos del pedido y su ajuste', async () => {
    const { user } = renderPage(
      open({
        order_id: 12,
        products: [{ id: 3, label: 'Pellet Sur 15 kg', unit_price: 4500, quantity: 10 }],
        adjustment: -1000,
        date: '2027-01-08',
        window: '18:00-21:00',
      }),
      json(201, used({ correction: true, can_order_again: false })),
    )
    await heading('Corrige tu pedido #12')
    expect(await bags('Pellet Sur 15 kg')).toHaveValue('10')
    expect(screen.getByLabelText(/Fecha/)).toHaveValue('2027-01-08')
    expect(screen.getByRole('radio', { name: '18:00 a 21:00' })).toBeChecked()
    expect(screen.getByRole('region')).toHaveTextContent('Descuento-$1.000Total$46.000')

    await user.click(submit('Guardar cambios'))
    await heading('Guardamos tu pedido #12')
    expect(screen.queryByRole('button', { name: 'Hacer otro pedido' })).not.toBeInTheDocument()
  })

  it('no envía datos incompletos: el foco va al resumen de errores, que lleva a cada campo', async () => {
    const { calls, user } = renderPage(open({ new_customer: true }))
    await bags('Roble 15 kg')
    await user.click(submit())

    const summary = await screen.findByRole('alert', { name: 'Revisa estos 6 datos' })
    await waitFor(() => expect(summary).toHaveFocus())
    await user.click(within(summary).getByRole('link', { name: /Indica cuántas bolsas/ }))
    expect(await bags('Pellet Sur 15 kg')).toHaveFocus()
    await user.type(await bags('Roble 15 kg'), '2')
    expect(screen.queryByText(/Indica cuántas bolsas/)).not.toBeInTheDocument()
    await user.click(within(summary).getByRole('link', { name: 'Elige un horario de entrega.' }))
    expect(screen.getByRole('radio', { name: '09:00 a 12:00' })).toHaveFocus()
    expect(calls).toHaveLength(1)
  })

  it.each(['2,5', '1000', '-3', 'diez'])('no acepta «%s» bolsas', async (value) => {
    const { user } = renderPage(open())
    const field = await bags('Pellet Sur 15 kg')
    await user.type(field, value)
    await user.tab()
    expect(await screen.findByText('Escribe un número entero, hasta 999 bolsas.')).toBeVisible()
    expect(field).toBeInvalid()
  })

  it('muestra el error del servidor en su campo y conserva lo escrito', async () => {
    const message = 'Pellet Sur 15 kg ya no está disponible. Deja sus bolsas en 0.'
    const { user } = renderPage(open(), json(400, { quantities: { 3: [message] } }), json(201, used()))
    await fill(user)
    await user.click(submit())

    const field = await bags('Pellet Sur 15 kg')
    await waitFor(() => expect(field).toHaveAccessibleDescription(expect.stringContaining(message)))
    expect(field).toHaveValue('10')
    expect(screen.getByLabelText(/Fecha/)).toHaveValue('2027-01-08')

    await user.clear(field)
    await user.type(await bags('Roble 15 kg'), '2')
    await user.click(submit())
    await heading('Recibimos tu pedido #12')
  })

  it('explica el límite de pedidos por confirmar', async () => {
    const detail = 'Ya tienes 3 pedidos por confirmar, así que no registramos otro.'
    const { user } = renderPage(open(), json(409, { code: 'limit', detail }))
    await fill(user)
    await user.click(submit())
    expect(await screen.findByText(detail)).toBeVisible()
    expect(await bags('Pellet Sur 15 kg')).toHaveValue('10')
    expect(screen.getByRole('link', { name: 'Escríbenos por WhatsApp' })).toBeVisible()
  })

  it('mientras envía no se puede enviar otra vez', async () => {
    let finish: (response: Response) => void = () => undefined
    const { calls, user } = renderPage(open(), new Promise<Response>((resolve) => (finish = resolve)))
    await fill(user)
    await user.click(submit())
    expect(submit('Enviando…')).toBeDisabled()
    await user.type(await bags('Roble 15 kg'), '{Enter}')
    expect(calls).toHaveLength(2)
    finish(json(201, used()))
    await heading('Recibimos tu pedido #12')
  })

  it.each([new TypeError('Failed to fetch'), json(502, null)])('sin conexión conserva lo escrito y reintenta', async (failure) => {
    const { calls, user } = renderPage(open(), failure, json(200, used()))
    await fill(user)
    await user.click(submit())
    expect(await screen.findByText(/No se pudo enviar. Revisa tu conexión/)).toBeVisible()
    expect(await bags('Pellet Sur 15 kg')).toHaveValue('10')
    await user.click(submit('Reintentar'))
    await heading('Recibimos tu pedido #12')
    expect(calls[2].body).toEqual(calls[1].body)
  })

  it('reintenta si no pudo cargar', async () => {
    const { user } = renderPage(new TypeError('Failed to fetch'), open())
    await heading('No se pudo cargar el formulario')
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    await heading('Haz tu pedido')
  })

  it.each([
    [200, 'expired', 'Este enlace venció'],
    [404, 'unknown', 'Este enlace no es válido'],
    [200, 'unavailable', 'Por ahora no puedes pedir por aquí'],
    [200, 'changed', 'Tu pedido cambió'],
    [200, 'closed', 'Este pedido ya no se puede corregir aquí'],
  ])('con un enlace que no sirve (%i %s) explica por qué y ofrece el contacto', async (code, status, title) => {
    renderPage(json(code, { status, contact_url: CONTACT, correction: false }))
    expect(await heading(title)).toBeVisible()
    expect(screen.getByRole('link', { name: 'Escríbenos por WhatsApp' })).toBeVisible()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('si el pedido cambió mientras lo corregía, lo explica', async () => {
    const values = { order_id: 12, date: '2027-01-08', window: '18:00-21:00' }
    const { user } = renderPage(open(values), json(409, { status: 'changed', contact_url: CONTACT, correction: true }))
    await user.type(await bags('Pellet Sur 15 kg'), '5')
    await user.click(submit('Guardar cambios'))
    expect(await heading('Tu pedido cambió')).toHaveFocus()
  })

  it('desde un enlace usado abre otro formulario, vacío', async () => {
    const { calls, user } = renderPage(used(), json(201, { token: 'token-2' }), open())
    await user.click(await screen.findByRole('button', { name: 'Hacer otro pedido' }))
    await heading('Haz tu pedido')
    expect(await bags('Pellet Sur 15 kg')).toHaveValue('')
    expect(calls.map(({ method, url, token }) => [method, url, token])).toEqual([
      ['GET', '/api/order-form/', 'token-1'],
      ['POST', '/api/order-form/another/', 'token-1'],
      ['GET', '/api/order-form/', 'token-2'],
    ])
  })

  it('sin contacto configurado no muestra el enlace', async () => {
    renderPage(json(200, { status: 'expired', contact_url: '', correction: false }))
    await heading('Este enlace venció')
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })
})
