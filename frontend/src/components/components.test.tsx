import { Receipt } from '@phosphor-icons/react'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useRef, useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { ConfirmDialog, Dialog } from './Dialog'
import { EmptyState } from './EmptyState'
import { ErrorSummary } from './ErrorSummary'
import { Field } from './Field'
import { StatusBadge } from './StatusBadge'
import type { OrderStatus } from '../lib/orders'

describe('insignia de estado', () => {
  it.each<[OrderStatus, string]>([
    ['PENDING', 'Pendiente'],
    ['CONFIRMED', 'Confirmado'],
    ['OUT_FOR_DELIVERY', 'En reparto'],
    ['RESCHEDULED', 'Reprogramado'],
    ['DELIVERED', 'Entregado'],
    ['FINALIZED', 'Finalizado'],
    ['CANCELLED', 'Cancelado'],
  ])('%s se lee como "%s" (texto, no solo color) con icono decorativo', (status, label) => {
    const { container } = render(<StatusBadge status={status} />)

    expect(container).toHaveTextContent(label)
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
  })
})

describe('campo de formulario', () => {
  it('tiene nombre accesible por su etiqueta y la ayuda como descripción', () => {
    render(
      <Field id="phone" label="Celular" required hint="Por ejemplo, 9 1234 5678.">
        {(control) => <input {...control} type="tel" />}
      </Field>,
    )

    const input = screen.getByRole('textbox', { name: 'Celular' })
    expect(input).toBeRequired()
    expect(input).toHaveAttribute('aria-invalid', 'false')
    expect(input).toHaveAccessibleDescription('Por ejemplo, 9 1234 5678.')
  })

  it('con error, lo marca inválido y enlaza el mensaje', () => {
    render(
      <Field id="phone" label="Celular" hint="Por ejemplo, 9 1234 5678." error="El celular no es válido.">
        {(control) => <input {...control} type="tel" />}
      </Field>,
    )

    const input = screen.getByRole('textbox', { name: 'Celular' })
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(input).toHaveAccessibleDescription('Por ejemplo, 9 1234 5678. El celular no es válido.')
  })
})

function FormWithSummary() {
  const summary = useRef<HTMLDivElement>(null)
  const [failed, setFailed] = useState(false)
  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        setFailed(true)
        requestAnimationFrame(() => summary.current?.focus())
      }}
    >
      <ErrorSummary ref={summary} items={failed ? [{ id: 'name', message: 'Ingresa el nombre.' }] : []} />
      <Field id="name" label="Nombre" required error={failed ? 'Ingresa el nombre.' : undefined}>
        {(control) => <input {...control} />}
      </Field>
      <button type="submit">Guardar</button>
    </form>
  )
}

describe('resumen de errores', () => {
  it('recibe el foco tras un envío fallido y enlaza al campo con error', async () => {
    const user = userEvent.setup()
    render(<FormWithSummary />)

    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    const summary = await screen.findByRole('alert', { name: 'Revisa este dato' })
    await vi.waitFor(() => expect(summary).toHaveFocus())
    await user.click(screen.getByRole('link', { name: 'Ingresa el nombre.' }))
    expect(screen.getByRole('textbox', { name: 'Nombre' })).toHaveFocus()
  })

  it('sin errores no se muestra', () => {
    render(<ErrorSummary items={[]} />)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('un error general aparece como texto, sin enlace a un campo', () => {
    render(
      <ErrorSummary
        items={[{ message: 'No se pudo conectar con el servidor.' }, { id: 'name', message: 'Ingresa el nombre.' }]}
      />,
    )
    const items = within(screen.getByRole('alert', { name: 'Revisa estos 2 datos' })).getAllByRole('listitem')
    expect(within(items[0]).queryByRole('link')).not.toBeInTheDocument()
    expect(items[0]).toHaveTextContent('No se pudo conectar con el servidor.')
    expect(within(items[1]).getByRole('link', { name: 'Ingresa el nombre.' })).toHaveAttribute('href', '#name')
  })
})

function Confirmable({ onConfirm, onCancel }: { onConfirm: () => void; onCancel: () => void }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Cancelar pedido
      </button>
      <ConfirmDialog
        open={open}
        tone="danger"
        title="¿Cancelar el pedido #12?"
        confirmLabel="Sí, cancelar pedido"
        cancelLabel="No, mantenerlo"
        onConfirm={() => {
          setOpen(false)
          onConfirm()
        }}
        onCancel={() => {
          setOpen(false)
          onCancel()
        }}
      >
        <p>El pedido quedará cancelado y no podrá retomarse.</p>
      </ConfirmDialog>
    </>
  )
}

describe('diálogo de confirmación', () => {
  it('tiene nombre y descripción, y en una acción destructiva el foco parte en la opción segura', async () => {
    const user = userEvent.setup()
    render(<Confirmable onConfirm={vi.fn()} onCancel={vi.fn()} />)

    await user.click(screen.getByRole('button', { name: 'Cancelar pedido' }))

    const dialog = screen.getByRole('dialog', { name: '¿Cancelar el pedido #12?' })
    expect(dialog).toHaveAccessibleDescription('El pedido quedará cancelado y no podrá retomarse.')
    expect(screen.getByRole('button', { name: 'No, mantenerlo' })).toHaveFocus()
  })

  it('confirmar o volver llaman a la acción correspondiente y cierran el diálogo', async () => {
    const user = userEvent.setup()
    const onConfirm = vi.fn()
    const onCancel = vi.fn()
    render(<Confirmable onConfirm={onConfirm} onCancel={onCancel} />)

    await user.click(screen.getByRole('button', { name: 'Cancelar pedido' }))
    await user.click(screen.getByRole('button', { name: 'No, mantenerlo' }))
    expect(onCancel).toHaveBeenCalledOnce()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Cancelar pedido' }))
    await user.click(screen.getByRole('button', { name: 'Sí, cancelar pedido' }))
    expect(onConfirm).toHaveBeenCalledOnce()
    expect(onCancel).toHaveBeenCalledOnce()
  })
})

describe('estado vacío', () => {
  it('explica qué pasa y ofrece una acción', () => {
    render(
      <EmptyState icon={Receipt} title="Aún no hay pedidos" action={<a href="/pedidos/nuevo">Registrar pedido</a>}>
        Registra el primero para verlo aquí.
      </EmptyState>,
    )

    expect(screen.getByRole('heading', { name: 'Aún no hay pedidos' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Registrar pedido' })).toBeInTheDocument()
  })
})

describe('diálogos anidados', () => {
  it('cerrar una confirmación dentro de otro diálogo no cierra el exterior', async () => {
    const outerClosed = vi.fn()
    const user = userEvent.setup()
    render(
      <Dialog open title="Editar" onClose={outerClosed}>
        <ConfirmDialog open title="¿Seguro?" confirmLabel="Sí" onConfirm={() => {}} onCancel={() => {}} />
      </Dialog>,
    )
    await user.click(screen.getByRole('button', { name: 'Volver' }))
    expect(outerClosed).not.toHaveBeenCalled()
  })
})
