import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { OrderNotification } from '../../lib/whatsapp'
import { makeOrder } from '../../test/fixtures'
import { mockBackend, renderApp } from '../../test/renderApp'

function notice(fields: Partial<OrderNotification>): OrderNotification {
  return {
    id: 1,
    kind: 'ORDER_STATUS',
    to_status: 'CONFIRMED',
    version: null,
    template: 'pedido_confirmado',
    status: 'PENDING',
    error_reason: '',
    simulated: false,
    created_at: '2026-12-22T15:00:00Z',
    sent_at: null,
    ...fields,
  }
}

function setup(notices: OrderNotification[] | (() => unknown)) {
  const order = makeOrder({ id: 124 })
  return mockBackend('authenticated', {
    'GET /api/orders/124/': () => order,
    'GET /api/orders/124/notifications/': typeof notices === 'function' ? notices : () => notices,
  })
}

const card = () => screen.findByRole('region', { name: 'Avisos de WhatsApp' })

describe('avisos de WhatsApp en el detalle del pedido', () => {
  it('sin avisos lo dice con un texto breve', async () => {
    setup([])
    renderApp('/pedidos/124')

    expect(await within(await card()).findByText('Este pedido aún no tiene avisos.')).toBeInTheDocument()
  })

  it('muestra cada aviso con su estado en texto y no solo con color', async () => {
    setup([
      notice({ id: 2, to_status: 'OUT_FOR_DELIVERY', template: 'pedido_en_reparto', status: 'DELIVERED', created_at: '2026-12-23T13:10:00Z' }),
      notice({ id: 1, status: 'READ' }),
    ])
    renderApp('/pedidos/124')

    const list = await within(await card()).findByRole('list', { name: 'Avisos de WhatsApp' })
    const items = within(list).getAllByRole('listitem')
    expect(items.map((item) => item.textContent)).toEqual([
      expect.stringMatching(/^Aviso de repartoEntregado.+/),
      expect.stringMatching(/^Aviso de confirmaciónLeído.+/),
    ])
    expect(within(items[0]).getByText('Entregado')).toBeVisible()
    expect(items[0].querySelector('time')).toHaveAttribute('datetime', '2026-12-23T13:10:00Z')
  })

  it('los resúmenes enviados al cliente indican su versión', async () => {
    setup([notice({ id: 3, kind: 'ORDER_SUMMARY', to_status: '', template: '', version: 2, status: 'READ' })])
    renderApp('/pedidos/124')

    expect(await within(await card()).findByText('Resumen del pedido, versión 2')).toBeVisible()
  })

  it('un aviso fallido muestra su motivo', async () => {
    setup([notice({ status: 'FAILED', error_reason: 'El celular no puede recibir mensajes de WhatsApp.' })])
    renderApp('/pedidos/124')

    const region = await card()
    expect(await within(region).findByText('Fallido')).toBeInTheDocument()
    expect(within(region).getByText('El celular no puede recibir mensajes de WhatsApp.')).toBeInTheDocument()
  })

  it('el motivo no se muestra si el aviso no falló', async () => {
    setup([notice({ status: 'SENT', error_reason: 'Meta limitó la cantidad de envíos por segundo.' })])
    renderApp('/pedidos/124')

    const region = await card()
    expect(await within(region).findByText('Enviado')).toBeInTheDocument()
    expect(within(region).queryByText(/Meta limitó/)).not.toBeInTheDocument()
  })

  it('indica cuando el envío fue simulado', async () => {
    setup([notice({ status: 'SENT', simulated: true })])
    renderApp('/pedidos/124')

    expect(await within(await card()).findByText('Envío simulado: no salió de este equipo.')).toBeInTheDocument()
  })

  it('un error al cargar los avisos no rompe el detalle y permite reintentar', async () => {
    let calls = 0
    setup(() => (++calls === 1 ? [500, { detail: 'Error' }] : [notice({ status: 'SENT' })]))
    renderApp('/pedidos/124')

    const region = await card()
    expect(await within(region).findByRole('alert')).toHaveTextContent('No se pudieron cargar los avisos.')
    expect(screen.getByRole('region', { name: 'Cliente y entrega' })).toBeInTheDocument()

    await userEvent.click(within(region).getByRole('button', { name: 'Reintentar' }))
    expect(await within(region).findByText('Enviado')).toBeInTheDocument()
  })

  it('Actualizar vuelve a pedir los avisos', async () => {
    let status: OrderNotification['status'] = 'SENT'
    const backend = setup(() => [notice({ status })])
    renderApp('/pedidos/124')

    const region = await card()
    expect(await within(region).findByText('Enviado')).toBeInTheDocument()
    status = 'READ'
    await userEvent.click(within(region).getByRole('button', { name: 'Actualizar' }))

    expect(await within(region).findByText('Leído')).toBeInTheDocument()
    await waitFor(() =>
      expect(backend.requests.filter((r) => r.url.endsWith('/notifications/'))).toHaveLength(2),
    )
  })
})
