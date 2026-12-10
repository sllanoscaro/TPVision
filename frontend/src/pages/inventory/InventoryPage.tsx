import { CheckCircle, FloppyDisk, Package, Plus, Trash } from '@phosphor-icons/react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Button } from '../../components/Button'
import { ConfirmDialog, Dialog } from '../../components/Dialog'
import { EmptyState } from '../../components/EmptyState'
import { ErrorSummary } from '../../components/ErrorSummary'
import { Field, RequiredNote } from '../../components/Field'
import formStyles from '../../components/Form.module.css'
import flashStyles from '../../components/Flash.module.css'
import { LoadState } from '../../components/LoadState'
import { PageHeader } from '../../components/PageHeader'
import { Tag } from '../../components/StatusBadge'
import { ApiError, FORM_ERRORS } from '../../lib/api'
import type { FieldErrors } from '../../lib/api'
import { formatCLP, parseAmount } from '../../lib/format'
import { createProduct, deleteProduct, listProducts, updateProduct } from '../../lib/products'
import type { Product, ProductInput } from '../../lib/products'
import { summaryItems, useForm } from '../../lib/useForm'
import { useResource } from '../../lib/useResource'
import listStyles from '../List.module.css'

/** Diálogo abierto: alta (`'new'`) o edición de un producto. */
type Editing = 'new' | Product | null

export function InventoryPage() {
  const products = useResource(() => listProducts())
  const [editing, setEditing] = useState<Editing>(null)
  const [message, setMessage] = useState('')

  const done = (text: string) => {
    setEditing(null)
    setMessage(text)
    products.reload()
  }

  return (
    <div className={listStyles.page}>
      <PageHeader
        title="Inventario"
        actions={
          <Button onClick={() => setEditing('new')}>
            <Plus weight="bold" aria-hidden="true" />
            Agregar producto
          </Button>
        }
      >
        <p className={listStyles.count}>Catálogo de productos. El control de stock llegará más adelante.</p>
      </PageHeader>

      <p className={flashStyles.flash} role="status">
        {message && (
          <>
            <CheckCircle weight="bold" aria-hidden="true" />
            <span>{message}</span>
          </>
        )}
      </p>

      <LoadState resource={products}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState
              icon={Package}
              title="Aún no hay productos"
              action={
                <Button onClick={() => setEditing('new')}>
                  <Plus weight="bold" aria-hidden="true" />
                  Agregar producto
                </Button>
              }
            >
              Agrega los tipos de bolsa que vendes, con su peso y precio, para usarlos en los pedidos.
            </EmptyState>
          ) : (
            <ul className={listStyles.list} aria-label="Productos">
              {list.map((product) => (
                <li key={product.id}>
                  <button
                    type="button"
                    className={[listStyles.card, listStyles.cardButton, !product.is_active && listStyles.inactive]
                      .filter(Boolean)
                      .join(' ')}
                    onClick={() => {
                      setMessage('')
                      setEditing(product)
                    }}
                  >
                    <span className={listStyles.cardTop}>
                      <span className={listStyles.cardTitle}>{product.label}</span>
                      {product.is_active ? <Tag tone="success">Activo</Tag> : <Tag>Desactivado</Tag>}
                    </span>
                    <span className={listStyles.meta}>
                      <span>{formatCLP(product.unit_price)} por bolsa</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )
        }
      </LoadState>

      <Dialog
        open={editing !== null}
        title={editing === 'new' || editing === null ? 'Agregar producto' : `Editar ${editing.label}`}
        onClose={() => setEditing(null)}
      >
        <ProductForm
          key={editing === 'new' || editing === null ? 'new' : editing.id}
          product={editing === 'new' || editing === null ? undefined : editing}
          onCancel={() => setEditing(null)}
          onDone={done}
        />
      </Dialog>
    </div>
  )
}

type Values = { brand: string; weight_kg: string; unit_price: string; is_active: boolean }

const FIELDS = ['brand', 'weight_kg', 'unit_price']
const fieldId = (name: string) => `product-${name}`

/** "15,5" o "15.5" → 15.5; null si no es un número. */
function parseWeight(text: string): number | null {
  const normalized = text.trim().replace(',', '.')
  if (!/^\d+(\.\d+)?$/.test(normalized)) return null
  return Number(normalized)
}

function validate(values: Values): FieldErrors {
  const errors: FieldErrors = {}
  if (!values.brand.trim()) errors.brand = ['Ingresa la marca.']
  const weight = parseWeight(values.weight_kg)
  if (!values.weight_kg.trim()) errors.weight_kg = ['Ingresa el peso por bolsa.']
  else if (weight === null || weight <= 0)
    errors.weight_kg = ['El peso debe ser un número mayor que cero, por ejemplo 15 o 15,5.']
  else if (!/^\d+([.,]\d{1,2})?$/.test(values.weight_kg.trim())) errors.weight_kg = ['El peso admite hasta dos decimales.']
  const price = parseAmount(values.unit_price)
  if (!values.unit_price.trim()) errors.unit_price = ['Ingresa el precio por bolsa.']
  else if (price === null) errors.unit_price = ['El precio debe ser un número entero de pesos, sin decimales.']
  else if (price <= 0) errors.unit_price = ['El precio debe ser mayor que cero.']
  return errors
}

function ProductForm({
  product,
  onCancel,
  onDone,
}: {
  product?: Product
  onCancel: () => void
  onDone: (message: string) => void
}) {
  const form = useForm<Values>(
    () => ({
      brand: product?.brand ?? '',
      weight_kg: product ? String(product.weight_kg).replace('.', ',') : '',
      unit_price: product ? String(product.unit_price) : '',
      is_active: product?.is_active ?? true,
    }),
    validate,
  )
  const { values, setValue, blur, error } = form
  const [saving, setSaving] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [usedInOrders, setUsedInOrders] = useState(false)

  const fail = (failure: unknown) => {
    setSaving(false)
    if (failure instanceof ApiError && Object.keys(failure.fieldErrors).length) form.setServerErrors(failure.fieldErrors)
    else
      form.setServerErrors({
        [FORM_ERRORS]: [failure instanceof ApiError ? failure.message : 'No se pudo conectar con el servidor. Inténtalo de nuevo.'],
      })
  }

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!form.check()) return
    const input: ProductInput = {
      brand: values.brand.trim(),
      weight_kg: parseWeight(values.weight_kg) as number,
      unit_price: parseAmount(values.unit_price) as number,
      is_active: values.is_active,
    }
    setSaving(true)
    try {
      const saved = product ? await updateProduct(product.id, input) : await createProduct(input)
      onDone(product ? `Se guardaron los cambios de ${saved.label}.` : `${saved.label} quedó en el catálogo.`)
    } catch (failure) {
      fail(failure)
    }
  }

  const remove = async () => {
    if (!product) return
    setConfirmDelete(false)
    setSaving(true)
    try {
      await deleteProduct(product.id)
      onDone(`${product.label} se eliminó del catálogo.`)
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 409) {
        setSaving(false)
        setUsedInOrders(true)
      } else fail(failure)
    }
  }

  const deactivate = async () => {
    if (!product) return
    setSaving(true)
    try {
      const saved = await updateProduct(product.id, { is_active: false })
      onDone(`${saved.label} quedó desactivado: ya no se ofrece en pedidos nuevos.`)
    } catch (failure) {
      fail(failure)
    }
  }

  return (
    <>
    <form className={formStyles.form} noValidate onSubmit={onSubmit} aria-label="Datos del producto">
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.errors, FIELDS, fieldId)} />
      <RequiredNote />
      <Field id={fieldId('brand')} name="brand" label="Marca" required error={error('brand')}>
        {(control) => (
          <input
            {...control}
            type="text"
            autoComplete="off"
            data-autofocus
            value={values.brand}
            onChange={(event) => setValue('brand', event.target.value)}
            onBlur={() => blur('brand')}
          />
        )}
      </Field>
      <div className={formStyles.pair}>
        <Field id={fieldId('weight_kg')} name="weight_kg" label="Peso por bolsa (kg)" required error={error('weight_kg')}>
          {(control) => (
            <input
              {...control}
              type="text"
              inputMode="decimal"
              autoComplete="off"
              value={values.weight_kg}
              onChange={(event) => setValue('weight_kg', event.target.value)}
              onBlur={() => blur('weight_kg')}
            />
          )}
        </Field>
        <Field
          id={fieldId('unit_price')}
          name="unit_price"
          label="Precio por bolsa ($)"
          required
          hint={product ? 'Un cambio de precio solo se aplica a los pedidos nuevos.' : undefined}
          error={error('unit_price')}
        >
          {(control) => (
            <input
              {...control}
              type="text"
              inputMode="numeric"
              autoComplete="off"
              value={values.unit_price}
              onChange={(event) => setValue('unit_price', event.target.value)}
              onBlur={() => blur('unit_price')}
            />
          )}
        </Field>
      </div>
      {product && (
        <label className={formStyles.checkbox}>
          <input
            type="checkbox"
            checked={values.is_active}
            onChange={(event) => setValue('is_active', event.target.checked)}
          />
          Producto activo (se ofrece en pedidos nuevos)
        </label>
      )}

      {usedInOrders && (
        <div className={formStyles.summary} role="alert">
          <p>Este producto se usó en pedidos y no se puede eliminar. Puedes desactivarlo para que no se ofrezca en pedidos nuevos.</p>
          <div className={formStyles.actions}>
            <Button variant="secondary" busy={saving} onClick={deactivate}>
              Desactivar producto
            </Button>
          </div>
        </div>
      )}

      <div className={formStyles.actions}>
        <Button type="submit" busy={saving} busyLabel="Guardando…">
          <FloppyDisk aria-hidden="true" />
          {product ? 'Guardar cambios' : 'Agregar producto'}
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
        {product && (
          <Button variant="danger" busy={saving} onClick={() => setConfirmDelete(true)}>
            <Trash aria-hidden="true" />
            Eliminar
          </Button>
        )}
      </div>
    </form>

      {product && (
        <ConfirmDialog
          open={confirmDelete}
          tone="danger"
          title={`¿Eliminar ${product.label}?`}
          confirmLabel="Eliminar producto"
          cancelLabel="No eliminar"
          onConfirm={remove}
          onCancel={() => setConfirmDelete(false)}
        >
          <p>Esta acción no se puede deshacer. Solo se puede eliminar un producto que nunca se usó en un pedido.</p>
        </ConfirmDialog>
      )}
    </>
  )
}
