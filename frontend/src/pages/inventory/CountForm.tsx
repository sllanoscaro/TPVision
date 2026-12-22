import { FloppyDisk } from '@phosphor-icons/react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Button } from '../../components/Button'
import { ErrorSummary } from '../../components/ErrorSummary'
import { Field, RequiredNote } from '../../components/Field'
import formStyles from '../../components/Form.module.css'
import { ApiError, FORM_ERRORS } from '../../lib/api'
import type { FieldErrors } from '../../lib/api'
import { bagsText, formatInteger, signedBags } from '../../lib/format'
import { InventoryConflict, registerCount } from '../../lib/inventory'
import type { StockLevel } from '../../lib/inventory'
import type { Product } from '../../lib/products'
import { summaryItems, useForm } from '../../lib/useForm'
import styles from './Inventory.module.css'

type Values = { product: string; counted: string; note: string }

const fieldId = (name: string) => `count-${name}`
const FIELDS = ['product', 'counted', 'note']
const INTEGER = /^\d+$/
const NOTE_MAX = 200

function validate(values: Values): FieldErrors {
  const errors: FieldErrors = {}
  if (!values.product) errors.product = ['Elige un producto.']
  const text = values.counted.trim()
  if (!text) errors.counted = ['Ingresa cuántas bolsas contaste.']
  else if (!INTEGER.test(text))
    errors.counted = ['Ingresa la cantidad de bolsas contadas, como un número entero mayor o igual que cero.']
  if (values.note.length > NOTE_MAX) errors.note = [`La nota puede tener hasta ${NOTE_MAX} caracteres.`]
  return errors
}

/**
 * Ajuste por conteo: se ingresa lo contado en bodega y se ve en vivo la
 * diferencia con lo que espera el sistema. Si el stock cambió mientras se
 * contaba, el servidor lo rechaza y se muestra el valor nuevo.
 */
export function CountForm({
  products,
  stock,
  initialProduct,
  onCancel,
  onDone,
}: {
  /** Productos que se pueden ajustar (incluye desactivados con stock). */
  products: Product[]
  stock: Map<number, StockLevel>
  initialProduct?: number
  onCancel: () => void
  onDone: (message: string) => void
}) {
  const form = useForm<Values>(
    () => ({ product: initialProduct ? String(initialProduct) : '', counted: '', note: '' }),
    validate,
  )
  const { values, setValue, blur, error } = form
  const [saving, setSaving] = useState(false)
  /** Valor en bodega informado por el servidor tras un `stock_changed`. */
  const [refreshed, setRefreshed] = useState<Record<string, number>>({})

  const product = products.find((item) => String(item.id) === values.product)
  const expected = values.product
    ? (refreshed[values.product] ?? stock.get(Number(values.product))?.in_warehouse ?? 0)
    : null
  const countedText = values.counted.trim()
  const counted = INTEGER.test(countedText) ? Number(countedText) : null
  const difference = expected !== null && counted !== null ? counted - expected : null

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!form.check() || expected === null || counted === null) return
    setSaving(true)
    try {
      const saved = await registerCount({ product: Number(values.product), counted, expected, note: values.note.trim() })
      onDone(
        `Ajuste registrado: ${saved.product} queda con ${bagsText(saved.counted)} en bodega (${signedBags(saved.difference)}).`,
      )
    } catch (failure) {
      setSaving(false)
      if (failure instanceof InventoryConflict && failure.code === 'stock_changed' && failure.inWarehouse !== undefined) {
        setRefreshed((current) => ({ ...current, [values.product]: failure.inWarehouse as number }))
        form.setServerErrors({ [FORM_ERRORS]: ['El stock cambió mientras contabas: revisa la diferencia.'] })
        return
      }
      form.setServerErrors(
        failure instanceof ApiError && Object.keys(failure.fieldErrors).length
          ? failure.fieldErrors
          : { [FORM_ERRORS]: ['No se pudo conectar con el servidor. Inténtalo de nuevo.'] },
      )
    }
  }

  const differenceText =
    difference === null
      ? ''
      : difference === 0
        ? 'El conteo coincide con el stock: no hay nada que ajustar.'
        : `Diferencia: ${signedBags(difference)}`

  return (
    <form className={formStyles.form} noValidate onSubmit={onSubmit} aria-label="Ajuste por conteo">
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, FIELDS, fieldId)} />
      <RequiredNote />
      <Field id={fieldId('product')} name="product" label="Producto" required error={error('product')}>
        {(control) => (
          <select
            {...control}
            data-autofocus={initialProduct ? undefined : true}
            value={values.product}
            onChange={(event) => setValue('product', event.target.value)}
            onBlur={() => blur('product')}
          >
            <option value="">Elige un producto</option>
            {products.map((item) => (
              <option key={item.id} value={String(item.id)}>
                {item.is_active ? item.label : `${item.label} (desactivado)`}
              </option>
            ))}
          </select>
        )}
      </Field>

      {product && expected !== null && (
        <p id={fieldId('expected')} className={styles.expected}>
          Según el sistema hay {bagsText(expected)} en bodega.
        </p>
      )}

      <Field
        id={fieldId('counted')}
        name="counted"
        label="Bolsas contadas"
        required
        hint={product ? undefined : 'Elige primero el producto que contaste.'}
        error={error('counted')}
      >
        {(control) => (
          <input
            {...control}
            type="text"
            inputMode="numeric"
            autoComplete="off"
            enterKeyHint="done"
            data-autofocus={initialProduct ? true : undefined}
            aria-describedby={[control['aria-describedby'], product ? fieldId('expected') : undefined].filter(Boolean).join(' ') || undefined}
            value={values.counted}
            onChange={(event) => setValue('counted', event.target.value)}
            onBlur={() => blur('counted')}
          />
        )}
      </Field>
      {/* La frase completa se anuncia al escribir, sin mover el foco. */}
      <output htmlFor={fieldId('counted')} aria-live="polite" aria-atomic="true" className={styles.difference}>
        {differenceText}
      </output>

      <Field
        id={fieldId('note')}
        name="note"
        label="Nota (opcional)"
        hint={`Por ejemplo, "3 bolsas mojadas". Hasta ${formatInteger(NOTE_MAX)} caracteres.`}
        error={error('note')}
      >
        {(control) => (
          <input
            {...control}
            type="text"
            autoComplete="off"
            maxLength={NOTE_MAX}
            value={values.note}
            onChange={(event) => setValue('note', event.target.value)}
            onBlur={() => blur('note')}
          />
        )}
      </Field>

      <div className={formStyles.actions}>
        <Button type="submit" busy={saving} busyLabel="Guardando…" disabled={difference === 0}>
          <FloppyDisk aria-hidden="true" />
          Guardar ajuste
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  )
}
