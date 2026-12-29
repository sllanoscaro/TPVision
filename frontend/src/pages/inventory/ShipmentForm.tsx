import { FloppyDisk, Plus, Trash, WarningCircle } from '@phosphor-icons/react'
import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Button } from '../../components/Button'
import { ErrorSummary } from '../../components/ErrorSummary'
import { Field, RequiredNote } from '../../components/Field'
import formStyles from '../../components/Form.module.css'
import { ApiError, FORM_ERRORS } from '../../lib/api'
import type { FieldErrors } from '../../lib/api'
import { bagsText, toISODate } from '../../lib/format'
import { registerShipment } from '../../lib/inventory'
import type { Product } from '../../lib/products'
import { summaryItems, useForm } from '../../lib/useForm'
import styles from './Inventory.module.css'

type Row = { key: string; product: string; quantity: string }
type Values = { arrival_date: string; lines: Row[] }

const fieldId = (name: string) => `shipment-${name.replaceAll('.', '-')}`
const INTEGER = /^\d+$/

let nextKey = 0
const newRow = (): Row => ({ key: `row-${nextKey++}`, product: '', quantity: '' })

function quantityOf(row: Row): number {
  const text = row.quantity.trim()
  return INTEGER.test(text) ? Number(text) : 0
}

function makeValidate(today: string) {
  return (values: Values): FieldErrors => {
    const errors: FieldErrors = {}
    if (!values.arrival_date) errors.arrival_date = ['Ingresa la fecha de llegada.']
    else if (values.arrival_date > today) errors.arrival_date = ['La fecha de llegada no puede ser posterior a hoy.']
    if (values.lines.length === 0) errors.lines = ['Agrega al menos un producto.']
    values.lines.forEach((row, index) => {
      if (!row.product) errors[`lines.${index}.product`] = ['Elige un producto.']
      const text = row.quantity.trim()
      if (!text) errors[`lines.${index}.quantity`] = ['Ingresa la cantidad de bolsas.']
      else if (!INTEGER.test(text) || Number(text) < 1)
        errors[`lines.${index}.quantity`] = ['La cantidad debe ser un número entero de bolsas mayor que cero.']
    })
    return errors
  }
}

/** Registrar un cargamento: fecha de llegada y bolsas por producto (solo productos activos). */
export function ShipmentForm({
  products,
  onCancel,
  onDone,
}: {
  products: Product[]
  onCancel: () => void
  /** `shipment`: el cargamento recién registrado. */
  onDone: (message: string, shipment: number) => void
}) {
  const [today] = useState(() => toISODate(new Date()))
  const [validate] = useState(() => makeValidate(today))
  const form = useForm<Values>(() => ({ arrival_date: today, lines: [newRow()] }), validate)
  const { values, setValue, blur, error } = form
  const [saving, setSaving] = useState(false)
  const focusRow = useRef<string | null>(null)
  const active = products.filter((product) => product.is_active)
  const chosen = new Set(values.lines.map((row) => row.product).filter(Boolean))
  const total = values.lines.reduce((sum, row) => sum + quantityOf(row), 0)
  const labelOf = (id: string) => active.find((product) => String(product.id) === id)?.label

  const setRows = (lines: Row[]) => setValue('lines', lines)
  const updateRow = (key: string, changes: Partial<Row>) =>
    setRows(values.lines.map((row) => (row.key === key ? { ...row, ...changes } : row)))
  const addRow = () => {
    const row = newRow()
    focusRow.current = row.key
    setRows([...values.lines, row])
  }

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!form.check()) return
    setSaving(true)
    try {
      const saved = await registerShipment({
        arrival_date: values.arrival_date,
        lines: values.lines.map((row) => ({ product: Number(row.product), quantity: Number(row.quantity.trim()) })),
      })
      onDone(`Cargamento registrado: +${bagsText(saved.bags)}.`, saved.id)
    } catch (failure) {
      setSaving(false)
      form.setServerErrors(
        failure instanceof ApiError && Object.keys(failure.fieldErrors).length
          ? failure.fieldErrors
          : { [FORM_ERRORS]: ['No se pudo conectar con el servidor. Inténtalo de nuevo.'] },
      )
    }
  }

  const order = [
    'arrival_date',
    'lines',
    ...values.lines.flatMap((_, index) => [`lines.${index}.product`, `lines.${index}.quantity`]),
  ]

  return (
    <form className={formStyles.form} noValidate onSubmit={onSubmit} aria-label="Datos del cargamento">
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, order, fieldId)} />
      <RequiredNote />
      <Field id={fieldId('arrival_date')} name="arrival_date" label="Fecha de llegada" required error={error('arrival_date')}>
        {(control) => (
          <input
            {...control}
            type="date"
            max={today}
            data-autofocus
            value={values.arrival_date}
            onChange={(event) => setValue('arrival_date', event.target.value)}
            onBlur={() => blur('arrival_date')}
          />
        )}
      </Field>

      <fieldset className={styles.fieldset} aria-describedby={error('lines') ? `${fieldId('lines')}-error` : undefined}>
        <legend className={styles.legend}>Productos</legend>
        <ul className={styles.rows} aria-label="Productos del cargamento">
          {values.lines.map((row, index) => {
            const productName = `lines.${index}.product`
            const quantityName = `lines.${index}.quantity`
            const options = active.filter((product) => String(product.id) === row.product || !chosen.has(String(product.id)))
            const label = labelOf(row.product)
            return (
              <li key={row.key} className={styles.row} aria-label={label ?? `Producto ${index + 1}`}>
                <Field id={fieldId(productName)} name={productName} label="Producto" required error={error(productName)}>
                  {(control) => (
                    <select
                      {...control}
                      className={control.className}
                      value={row.product}
                      ref={(element) => {
                        if (element && focusRow.current === row.key) {
                          focusRow.current = null
                          element.focus()
                        }
                      }}
                      onChange={(event) => updateRow(row.key, { product: event.target.value })}
                      onBlur={() => blur('lines', [productName])}
                    >
                      <option value="">Elige un producto</option>
                      {options.map((product) => (
                        <option key={product.id} value={String(product.id)}>
                          {product.label}
                        </option>
                      ))}
                    </select>
                  )}
                </Field>
                <Field id={fieldId(quantityName)} name={quantityName} label="Bolsas" required error={error(quantityName)}>
                  {(control) => (
                    <input
                      {...control}
                      type="text"
                      inputMode="numeric"
                      autoComplete="off"
                      enterKeyHint="done"
                      value={row.quantity}
                      onChange={(event) => updateRow(row.key, { quantity: event.target.value })}
                      onBlur={() => blur('lines', [quantityName])}
                    />
                  )}
                </Field>
                <Button
                  variant="ghost"
                  iconOnly
                  aria-label={`Quitar ${label ?? `producto ${index + 1}`}`}
                  onClick={() => setRows(values.lines.filter((item) => item.key !== row.key))}
                >
                  <Trash aria-hidden="true" />
                </Button>
              </li>
            )
          })}
        </ul>
        {error('lines') && (
          <p id={`${fieldId('lines')}-error`} className={formStyles.error}>
            <WarningCircle weight="bold" aria-hidden="true" />
            <span>{error('lines')}</span>
          </p>
        )}
        {/* El resumen de errores enlaza aquí el error "Agrega al menos un producto". */}
        <Button id={fieldId('lines')} variant="secondary" onClick={addRow} disabled={values.lines.length >= active.length}>
          <Plus weight="bold" aria-hidden="true" />
          Agregar otro producto
        </Button>
        <p className={styles.total}>
          <output htmlFor={values.lines.map((_, index) => fieldId(`lines.${index}.quantity`)).join(' ')} aria-live="off">
            Total: {bagsText(total)}
          </output>
        </p>
      </fieldset>

      <div className={formStyles.actions}>
        <Button type="submit" busy={saving} busyLabel="Registrando…">
          <FloppyDisk aria-hidden="true" />
          Registrar cargamento
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  )
}
