import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { BroadcastPreview, BroadcastResult } from '../../lib/broadcasts'
import { makeProduct } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'
import type { FakeRoutes } from '../../test/renderApp'

const NOTICE = '/inventario/cargamentos/5/aviso'
const API = '/api/whatsapp/broadcasts/'

const shipment = {
  type: 'shipment',
  id: 5,
  date: '2026-12-11',
  created_at: '2026-12-11T14:00:00Z',
  voided_at: null as string | null,
  lines: [{ product_id: 1, product: 'Pellet Sur 15 kg', quantity: 80 }],
  bags: 80,
  has_notices: false,
}

const ana = { id: 1, name: 'Ana Rojas', commune: 'TEMUCO' as const }
const juan = { id: 2, name: 'Juan Soto', commune: 'PLC' as const }

const preview = (fields: Partial<BroadcastPreview> = {}): BroadcastPreview => ({
  text: 'Hola Ana Rojas!, nos llegó un nuevo cargamento de pellets: Pellet Sur 15 kg.',
  button: 'No recibir más avisos',
  recipients: [ana, juan],
  excluded: {},
  ...fields,
})

const result = (fields: Partial<BroadcastResult> = {}): BroadcastResult => ({
  id: 9,
  created_at: '2026-12-11T15:00:00Z',
  total: 12,
  reached: 9,
  on_the_way: 1,
  failed: 2,
  simulated: false,
  failures: [
    { id: 1, customer: 1, name: 'Ana Rojas', reason: 'Meta limitó los mensajes a este cliente.' },
    { id: 2, customer: null, name: 'Cliente eliminado', reason: 'El cliente fue eliminado antes del envío.' },
  ],
  ...fields,
})

function backendWith(routes: FakeRoutes = {}) {
  return mockBackend('authenticated', {
    'GET /api/products/': () => [makeProduct({ id: 3 })],
    [`GET ${API}`]: ({ url }) => ({ shipment: url.searchParams.get('shipment') ? shipment : null, results: [] }),
    [`GET ${API}preview/`]: () => preview(),
    ...routes,
  })
}

const posts = (backend: ReturnType<typeof mockBackend>) => backend.requests.filter((request) => request.method === 'POST')
const sendButton = (n: string) => screen.findByRole('button', { name: `Enviar a ${n}` })
const section = async (name: string) => within(await screen.findByRole('region', { name }))

describe('aviso de un cargamento', () => {
  it('muestra el mensaje, los destinatarios y cuántos son antes de enviar', async () => {
    const backend = backendWith({ [`GET ${API}preview/`]: () => preview({ excluded: { WITHDRAWN: 1, UNSET: 4 } }) })
    renderApp(NOTICE)

    expect(await sendButton('2 clientes')).toBeEnabled()
    expect(screen.getByText('Cargamento del vie, 11 dic: Pellet Sur 15 kg.')).toBeInTheDocument()
    const message = await section('Mensaje')
    expect(message.getByText(/nos llegó un nuevo cargamento/)).toBeInTheDocument()
    // El botón del mensaje se muestra como texto, no como un control.
    expect(message.getByText('Botón: No recibir más avisos')).toBeInTheDocument()
    expect(message.queryByRole('button')).not.toBeInTheDocument()
    expect(screen.getByText('2 clientes recibirán el aviso')).toHaveAttribute('role', 'status')
    const people = within(screen.getByRole('list', { name: 'Destinatarios' })).getAllByRole('listitem')
    expect(people.map((item) => item.textContent)).toEqual(['Ana Rojas · Temuco', 'Juan Soto · Padre Las Casas'])
    expect(screen.getByText('No han dicho si quieren recibir avisos: 4')).toBeInTheDocument()
    expect(screen.getByText('Se dieron de baja: 1')).toBeInTheDocument()
    expect(posts(backend)).toEqual([])
  })

  it('pide confirmar con la cantidad, y cancelar no envía', async () => {
    const backend = backendWith()
    const { user } = renderApp(NOTICE)

    await user.click(await sendButton('2 clientes'))
    const dialog = screen.getByRole('dialog', { name: '¿Enviar el aviso a 2 clientes?' })
    expect(dialog).toHaveTextContent('no se puede deshacer')
    expect(dialog).toHaveTextContent('Meta cobra cada mensaje entregado')
    await user.click(within(dialog).getByRole('button', { name: 'No enviar' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(posts(backend)).toEqual([])
  })

  it('envía a los clientes de la lista con sus filtros e informa quién quedó fuera', async () => {
    let sent = false
    const backend = backendWith({
      [`GET ${API}`]: () => ({ shipment, results: sent ? [result({ total: 1, reached: 0, on_the_way: 1, failed: 0, failures: [] })] : [] }),
      [`GET ${API}preview/`]: () => (sent ? preview({ recipients: [], excluded: { ALREADY_SENT: 1 } }) : preview()),
      [`POST ${API}`]: () => {
        sent = true
        return [201, { id: 9, created: 1, skipped: 1 }]
      },
    })
    const { user } = renderApp(`${NOTICE}?comuna=TEMUCO`)

    await user.click(await sendButton('2 clientes'))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Enviar a 2 clientes' }))

    expect(
      await screen.findByText('Se está enviando el aviso a 1 cliente. 1 cliente quedó fuera porque ya no podía recibir el mensaje.'),
    ).toBeInTheDocument()
    expect(posts(backend).map((request) => request.body)).toEqual([
      { kind: 'SHIPMENT', shipment: 5, commune: 'TEMUCO', customers: [1, 2] },
    ])
    expect(await screen.findByText('En camino 1')).toBeInTheDocument()
    expect(await screen.findByText('Ningún cliente recibirá el mensaje')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Enviar a/ })).not.toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Envíos anteriores' })).toHaveFocus())
  })

  it('los filtros quedan en la dirección y no se puede enviar hasta tener la lista nueva', async () => {
    let release = () => {}
    const backend = backendWith({
      [`GET ${API}preview/`]: async ({ url }) => {
        if (!url.searchParams.get('commune')) return preview()
        await new Promise<void>((resolve) => (release = resolve))
        return preview({ recipients: [ana] })
      },
    })
    const { user } = renderApp(NOTICE)
    await sendButton('2 clientes')

    await user.selectOptions(screen.getByRole('combobox', { name: 'Comuna' }), 'TEMUCO')
    expect(currentPath()).toBe(`${NOTICE}?comuna=TEMUCO`)
    expect(await sendButton('2 clientes')).toBeDisabled()
    release()

    expect(await sendButton('1 cliente')).toBeEnabled()
    expect(screen.getByText('1 cliente recibirá el aviso')).toBeInTheDocument()
    expect(backend.requests.at(-1)?.url).toBe(`${API}preview/?kind=SHIPMENT&shipment=5&commune=TEMUCO`)
  })

  it('un rango de fechas inválido se explica en el campo y no permite enviar', async () => {
    backendWith({
      [`GET ${API}preview/`]: () => [400, { last_order_to: ['La fecha de inicio debe ser anterior o igual a la de término.'] }],
    })
    renderApp(`${NOTICE}?desde=2026-12-20&hasta=2026-12-01`)

    expect(await screen.findByText('La fecha de inicio debe ser anterior o igual a la de término.')).toBeInTheDocument()
    expect(screen.getByLabelText('Último pedido hasta')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.queryByRole('button', { name: /^Enviar a/ })).not.toBeInTheDocument()
  })

  it.each([
    ['un rechazo', () => [409, { detail: 'Ninguno de esos clientes puede recibir el mensaje ahora.', code: 'no_recipients' }], /Ninguno de esos clientes/],
    ['un error del servidor', () => [503, {}], /No se pudo confirmar el envío/],
  ])('informa %s y vuelve a cargar la lista', async (_, response, text) => {
    const backend = backendWith({ [`POST ${API}`]: response })
    const { user } = renderApp(NOTICE)
    await user.click(await sendButton('2 clientes'))
    const before = backend.requests.length
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Enviar a 2 clientes' }))

    expect(await screen.findByText(text)).toHaveAttribute('role', 'alert')
    await waitFor(() =>
      expect(backend.requests.slice(before).map((request) => request.method + request.url.split('?')[0])).toEqual(
        expect.arrayContaining([`GET${API}`, `GET${API}preview/`]),
      ),
    )
  })

  it('muestra el resultado de cada envío, con los fallidos por nombre y motivo', async () => {
    backendWith({ [`GET ${API}`]: () => ({ shipment, results: [result()] }) })
    const { user } = renderApp(NOTICE)

    const history = await section('Envíos anteriores')
    for (const text of ['Llegó a 9', 'En camino 1', 'No llegó a 2']) expect(history.getByText(text)).toBeInTheDocument()
    await user.click(history.getByText('Ver a quiénes no llegó'))
    expect(history.getByRole('link', { name: 'Ana Rojas' })).toHaveAttribute('href', '/clientes/1')
    expect(history.getByText(/Meta limitó los mensajes a este cliente/)).toBeInTheDocument()
    expect(history.getByText('Cliente eliminado: El cliente fue eliminado antes del envío.')).toBeInTheDocument()
    expect(history.getByRole('button', { name: 'Actualizar' })).toBeInTheDocument()
  })

  it('actualizar también renueva los destinatarios', async () => {
    let limited = true
    backendWith({
      [`GET ${API}`]: () => ({ shipment, results: [result()] }),
      [`GET ${API}preview/`]: () => (limited ? preview({ recipients: [], excluded: { LIMITED: 2 } }) : preview()),
    })
    const { user } = renderApp(NOTICE)
    expect(await screen.findByText(/Meta limitó sus mensajes.*: 2/)).toBeInTheDocument()
    limited = false
    await user.click(screen.getByRole('button', { name: 'Actualizar' }))
    expect(await sendButton('2 clientes')).toBeEnabled()
  })

  it('un cargamento anulado muestra sus envíos y no ofrece enviar', async () => {
    const backend = backendWith({
      [`GET ${API}`]: () => ({ shipment: { ...shipment, voided_at: '2026-12-12T12:00:00Z' }, results: [result()] }),
    })
    renderApp(NOTICE)

    expect(await screen.findByRole('heading', { name: 'Este cargamento está anulado' })).toBeInTheDocument()
    expect(screen.getByText('Llegó a 9')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Enviar a/ })).not.toBeInTheDocument()
    expect(backend.requests.some((request) => request.url.includes('preview'))).toBe(false)
  })

  it('si nadie acepta avisos, lleva a invitar', async () => {
    backendWith({ [`GET ${API}preview/`]: () => preview({ recipients: [], excluded: { UNSET: 5 } }) })
    renderApp(NOTICE)
    expect(await screen.findByRole('link', { name: 'Invitar a recibir avisos' })).toHaveAttribute('href', '/clientes/invitacion')
  })

  it('si los filtros no dejan a nadie, ofrece quitarlos', async () => {
    backendWith({
      [`GET ${API}preview/`]: ({ url }) => (url.searchParams.get('commune') ? preview({ recipients: [] }) : preview()),
    })
    const { user } = renderApp(`${NOTICE}?comuna=PLC`)
    await user.click(await screen.findByRole('button', { name: 'Quitar filtros' }))
    expect(await sendButton('2 clientes')).toBeEnabled()
    expect(currentPath()).toBe(NOTICE)
  })
})

describe('invitación', () => {
  it('se envía sin cargamento, con su propio texto', async () => {
    const backend = backendWith({ [`POST ${API}`]: () => [201, { id: 1, created: 2, skipped: 0 }] })
    const { user } = renderApp('/clientes/invitacion')

    await user.click(await sendButton('2 clientes'))
    const dialog = screen.getByRole('dialog', { name: '¿Enviar la invitación a 2 clientes?' })
    await user.click(within(dialog).getByRole('button', { name: 'Enviar a 2 clientes' }))

    expect(await screen.findByText('Se está enviando la invitación a 2 clientes.')).toBeInTheDocument()
    expect(posts(backend).map((request) => request.body)).toEqual([{ kind: 'INVITATION', customers: [1, 2] }])
  })

  it('cuando todos respondieron o ya fueron invitados, lo explica', async () => {
    backendWith({ [`GET ${API}preview/`]: () => preview({ recipients: [], excluded: { ALREADY_SENT: 3, GRANTED: 2 } }) })
    renderApp('/clientes/invitacion')
    expect(await screen.findByRole('heading', { name: 'No queda nadie por invitar' })).toBeInTheDocument()
    expect(screen.getByText('Ya se les envió la invitación: 3')).toBeInTheDocument()
    expect(screen.getByText('Ya aceptan los avisos: 2')).toBeInTheDocument()
  })
})
