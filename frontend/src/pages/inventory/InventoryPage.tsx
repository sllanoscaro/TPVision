import { CheckCircle, ClipboardText, FloppyDisk, Package, PencilSimple, Plus, Trash, Truck, WarningCircle } from '@phosphor-icons/react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'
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
import { bagsText, formatCLP, formatInteger, parseAmount } from '../../lib/format'
import { getStock, stockByProduct } from '../../lib/inventory'
import type { StockLevel } from '../../lib/inventory'
import { createProduct, deleteProduct, listProducts, updateProduct } from '../../lib/products'
import type { Product, ProductInput } from '../../lib/products'
import { summaryItems, useForm } from '../../lib/useForm'
import { useResource } from '../../lib/useResource'
import listStyles from '../List.module.css'
import { CountForm } from './CountForm'
import styles from './Inventory.module.css'
import { Movements } from './Movements'
import { ShipmentForm } from './ShipmentForm'

/** Diálogo abierto en la página. */
type Open =
  | { kind: 'product'; product?: Product }
  | { kind: 'shipment' }
  | { kind: 'count'; product?: number }
  | null

const COMMITTED = 'CONFIRMED,RESCHEDULED'
const DISPATCHED = 'OUT_FOR_DELIVERY,DELIVERED,FINALIZED'
const ZERO: StockLevel = { product_id: 0, in_warehouse: 0, committed: 0, available: 0, dispatched: 0 }

/** Un producto desactivado sin bolsas en bodega ni comprometidas no muestra su stock. */
const showsStock = (product: Product, level: StockLevel) =>
  product.is_active || level.in_warehouse !== 0 || level.committed !== 0

export function InventoryPage() {
  const products = useResource(() => listProducts())
  const stock = useResource(() => getStock())
  const [open, setOpen] = useState<Open>(null)
  const [message, setMessage] = useState('')
  /** Cargamento recién registrado, para ofrecer el aviso junto al mensaje. */
  const [registered, setRegistered] = useState<number | null>(null)
  const [version, setVersion] = useState(0)

  const levels = stockByProduct(stock.data ?? [])
  const levelOf = (product: Product) => levels.get(product.id) ?? { ...ZERO, product_id: product.id }
  const list = products.data ?? []
  const hasActive = list.some((product) => product.is_active)
  const countable = list.filter((product) => showsStock(product, levelOf(product)))

  /** Tras cualquier operación: aviso, y stock y movimientos recargados. */
  const changed = (text: string, shipment: number | null = null) => {
    setOpen(null)
    if (text) setMessage(text)
    setRegistered(shipment)
    stock.reload()
    setVersion((value) => value + 1)
  }
  const productDone = (text: string) => {
    changed(text)
    products.reload()
  }
  const openDialog = (next: Open) => {
    setMessage('')
    setOpen(next)
  }

  const dialogTitle =
    open?.kind === 'shipment'
      ? 'Registrar cargamento'
      : open?.kind === 'count'
        ? 'Ajustar stock'
        : open?.kind === 'product' && open.product
          ? `Editar ${open.product.label}`
          : 'Agregar producto'

  return (
    <div className={listStyles.page}>
      <PageHeader
        title="Inventario"
        actions={
          <>
            <Button onClick={() => openDialog({ kind: 'shipment' })} disabled={!hasActive}>
              <Truck weight="bold" aria-hidden="true" />
              Registrar cargamento
            </Button>
            <Button variant="secondary" onClick={() => openDialog({ kind: 'count' })} disabled={list.length === 0}>
              <ClipboardText aria-hidden="true" />
              Ajustar stock
            </Button>
            <Button variant="secondary" onClick={() => openDialog({ kind: 'product' })}>
              <Plus weight="bold" aria-hidden="true" />
              Agregar producto
            </Button>
          </>
        }
      >
        <p className={listStyles.count}>Bolsas en bodega, comprometidas en pedidos y disponibles para vender.</p>
      </PageHeader>

      <p className={flashStyles.flash} role="status">
        {message && (
          <>
            <CheckCircle weight="bold" aria-hidden="true" />
            <span>
              {message}
              {registered !== null && (
                <>
                  {' '}
                  <Link className={styles.noticeLink} to={`/inventario/cargamentos/${registered}/aviso`}>
                    Avisar a los clientes
                  </Link>
                </>
              )}
            </span>
          </>
        )}
      </p>

      <section className={styles.section} aria-labelledby="inventory-stock">
        <h2 id="inventory-stock" className={styles.sectionTitle}>
          Stock
        </h2>
        <LoadState resource={products}>
          {(catalog) =>
            catalog.length === 0 ? (
              <EmptyState
                icon={Package}
                title="Aún no hay productos"
                action={
                  <Button onClick={() => openDialog({ kind: 'product' })}>
                    <Plus weight="bold" aria-hidden="true" />
                    Agregar producto
                  </Button>
                }
              >
                Agrega los tipos de bolsa que vendes, con su peso y precio, para usarlos en los pedidos.
              </EmptyState>
            ) : (
              <ul className={listStyles.list} aria-label="Productos">
                {catalog.map((product) => (
                  <li key={product.id}>
                    <ProductCard
                      product={product}
                      level={stock.data ? levelOf(product) : null}
                      onEdit={() => openDialog({ kind: 'product', product })}
                      onCount={() => openDialog({ kind: 'count', product: product.id })}
                    />
                  </li>
                ))}
              </ul>
            )
          }
        </LoadState>
      </section>

      <Movements version={version} onChanged={changed} onCount={() => openDialog({ kind: 'count' })} />

      <Dialog open={open !== null} title={dialogTitle} onClose={() => setOpen(null)}>
        {open?.kind === 'shipment' && (
          <ShipmentForm products={list} onCancel={() => setOpen(null)} onDone={changed} />
        )}
        {open?.kind === 'count' && (
          <CountForm
            products={countable}
            stock={levels}
            initialProduct={open.product}
            onCancel={() => setOpen(null)}
            onDone={changed}
          />
        )}
        {open?.kind === 'product' && (
          <ProductForm
            key={open.product?.id ?? 'new'}
            product={open.product}
            onCancel={() => setOpen(null)}
            onDone={productDone}
          />
        )}
      </Dialog>
    </div>
  )
}

/** Tarjeta de un producto: catálogo, sus tres cifras de stock y sus acciones. */
function ProductCard({
  product,
  level,
  onEdit,
  onCount,
}: {
  product: Product
  /** `null` mientras carga el stock. */
  level: StockLevel | null
  onEdit: () => void
  onCount: () => void
}) {
  const titleId = `product-${product.id}-title`
  const visible = level !== null && showsStock(product, level)
  return (
    <article className={[styles.card, !product.is_active && styles.inactive].filter(Boolean).join(' ')} aria-labelledby={titleId}>
      <div className={styles.cardTop}>
        <h3 id={titleId} className={styles.cardTitle}>
          {product.label}
        </h3>
        {!product.is_active && <Tag>Desactivado</Tag>}
      </div>
      <p className={styles.price}>{formatCLP(product.unit_price)} por bolsa</p>
      {visible && (
        <>
          <dl className={styles.figures}>
            <div className={styles.figure}>
              <dt>En bodega</dt>
              <dd>
                <span className={styles.number}>{formatInteger(level.in_warehouse)}</span>
                {level.dispatched > 0 && (
                  <Link className={styles.figureLink} to={`/pedidos?estado=${DISPATCHED}&producto=${product.id}`}>
                    Ver salidas{' '}<span className="visually-hidden">de {product.label}</span>
                  </Link>
                )}
              </dd>
            </div>
            <div className={styles.figure}>
              <dt>Comprometido</dt>
              <dd>
                <span className={styles.number}>{formatInteger(level.committed)}</span>
                {level.committed > 0 && (
                  <Link className={styles.figureLink} to={`/pedidos?estado=${COMMITTED}&producto=${product.id}`}>
                    Ver pedidos{' '}<span className="visually-hidden">que comprometen {product.label}</span>
                  </Link>
                )}
              </dd>
            </div>
            <div className={styles.figure}>
              <dt>Disponible</dt>
              <dd>
                <span className={styles.number}>{formatInteger(level.available)}</span>
              </dd>
            </div>
          </dl>
          {level.available < 0 && (
            <p className={styles.shortage}>
              <WarningCircle weight="bold" aria-hidden="true" />
              {`Faltan ${bagsText(-level.available)}`}
            </p>
          )}
        </>
      )}
      <div className={styles.cardActions}>
        <Button variant="secondary" onClick={onEdit}>
          <PencilSimple aria-hidden="true" />
          Editar{' '}<span className="visually-hidden">{product.label}</span>
        </Button>
        {(product.is_active || visible) && (
          <Button variant="secondary" onClick={onCount}>
            <ClipboardText aria-hidden="true" />
            Contar{' '}<span className="visually-hidden">{product.label}</span>
          </Button>
        )}
      </div>
    </article>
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
      onDone(`${saved.label} quedó desactivado: ya no se ofrece en pedidos nuevos ni en cargamentos.`)
    } catch (failure) {
      fail(failure)
    }
  }

  return (
    <>
    <form className={formStyles.form} noValidate onSubmit={onSubmit} aria-label="Datos del producto">
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, FIELDS, fieldId)} />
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
          <p>
            Este producto tiene pedidos o movimientos de stock y no se puede eliminar. Puedes desactivarlo para que no se
            ofrezca en pedidos nuevos ni en cargamentos.
          </p>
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
          <p>
            Esta acción no se puede deshacer. Solo se puede eliminar un producto que nunca se usó en un pedido, un
            cargamento ni un ajuste de stock.
          </p>
        </ConfirmDialog>
      )}
    </>
  )
}
