import { FloppyDisk, Package, Plus, Trash } from '@phosphor-icons/react'
import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { AddressPreview } from '../../components/AddressPreview'
import { CONFIRM_REQUIRED, currentDecision, locationInput } from '../../lib/locationDecision'
import type { LocationDecision } from '../../lib/locationDecision'
import { Button } from '../../components/Button'
import { ButtonLink } from '../../components/ButtonLink'
import { EmptyState } from '../../components/EmptyState'
import { ErrorSummary } from '../../components/ErrorSummary'
import { Field, RequiredNote } from '../../components/Field'
import { Flash } from '../../components/Flash'
import formStyles from '../../components/Form.module.css'
import { LoadState } from '../../components/LoadState'
import { PageHeader } from '../../components/PageHeader'
import { ShortageDialog } from '../../components/ShortageDialog'
import { ApiError, FORM_ERRORS } from '../../lib/api'
import type { FieldErrors } from '../../lib/api'
import { COMMUNES, getCustomer } from '../../lib/customers'
import type { Commune, Customer } from '../../lib/customers'
import { isWeekend, suggestWindow } from '../../lib/delivery'
import type { Located } from '../../lib/geo'
import { flash } from '../../lib/flash'
import { formatCLP, parseAmount } from '../../lib/format'
import {
  createOrder,
  getDeliveryFee,
  getOrder,
  readShortages,
  STATUS_LABELS,
  toOrderCustomer,
  updateOrder,
} from '../../lib/orders'
import type { EditableField, OrderChanges, OrderCustomer, OrderDetail, OrderInput, Shortage } from '../../lib/orders'
import { listProducts } from '../../lib/products'
import type { Product } from '../../lib/products'
import { summaryItems, useForm } from '../../lib/useForm'
import { useResource } from '../../lib/useResource'
import listStyles from '../List.module.css'
import { CustomerPicker } from './CustomerPicker'
import styles from './OrderForm.module.css'

type Line = {
  key: string
  product: string
  quantity: string
  /** Línea ya guardada: conserva su precio y, en reparto, su cantidad mínima. */
  saved?: { product: number; quantity: number; unitPrice: number; label: string }
}

/** Dirección de partida: la habitual del cliente (pedido nuevo) o la guardada del pedido. */
type Place = { address: string; commune: Commune; saved: Located }

type Values = {
  customer: OrderCustomer | null
  /** Contra qué se compara la dirección para saber si hay que ubicarla. */
  base: Place | null
  address: string
  commune: Commune | ''
  /** Ubicación confirmada o pendiente de la dirección escrita (ver AddressPreview). */
  location: LocationDecision | null
  /** Al editar: la dirección ubicada pasa también a ser la habitual del cliente. */
  update_customer: boolean
  delivery_date: string
  window_from: string
  window_to: string
  lines: Line[]
  delivery_fee: string
  adjustment: string
}

/** Qué se puede cambiar: todo en un pedido nuevo; lo que diga el backend en uno existente. */
type Rules = {
  isNew: boolean
  can: (field: EditableField) => boolean
  addBagsOnly: boolean
  needsDelivery: boolean
}

const fieldId = (name: string) => `order-${name.replaceAll('.', '-')}`

let nextKey = 0
const newLine = (fields: Partial<Line> = {}): Line => ({ key: `line-${nextKey++}`, product: '', quantity: '', ...fields })

const time = (value: string | null) => (value ? value.slice(0, 5) : '')

const placeOf = (source: Located & { address: string; commune: Commune }): Place => ({
  address: source.address,
  commune: source.commune,
  saved: source,
})

/** La dirección difiere de la de partida: hay que ubicarla antes de guardar. */
function needsLocation(values: Values): boolean {
  const { base } = values
  return !base || values.address.trim() !== base.address || values.commune !== base.commune
}

const INCOMPLETE_WINDOW = 'Ingresa la hora de inicio y la de término de la franja.'
const INVALID_WINDOW = 'La franja no es válida: la hora de inicio debe ser anterior a la de término.'
const NEEDS_DELIVERY = 'Un pedido confirmado necesita fecha y franja de entrega.'

/** Precio de una línea: el guardado si sigue siendo el mismo producto, si no el del catálogo. */
function unitPrice(line: Line, products: Product[]): number | null {
  if (line.saved && String(line.saved.product) === line.product) return line.saved.unitPrice
  return products.find((product) => String(product.id) === line.product)?.unit_price ?? null
}

function amounts(values: Values, products: Product[]) {
  const subtotal = values.lines.reduce((sum, line) => {
    const price = unitPrice(line, products)
    const quantity = /^\d+$/.test(line.quantity.trim()) ? Number(line.quantity) : 0
    return sum + (price ?? 0) * quantity
  }, 0)
  const fee = parseAmount(values.delivery_fee) ?? 0
  const adjustment = values.adjustment.trim() ? (parseAmount(values.adjustment) ?? 0) : 0
  return { subtotal, fee, adjustment, total: subtotal + fee + adjustment }
}

function makeValidate(products: Product[], rules: Rules) {
  return (values: Values): FieldErrors => {
    const errors: FieldErrors = {}
    if (!values.customer) errors.customer = ['Elige un cliente.']
    if (!values.address.trim()) errors.address = ['Ingresa la dirección de entrega.']
    if (!values.commune) errors.commune = ['Elige la comuna.']
    if (
      values.customer &&
      values.address.trim() &&
      values.commune &&
      (rules.can('address') || rules.can('commune')) &&
      needsLocation(values) &&
      !currentDecision(values.location, values.address, values.commune)
    )
      errors.location = [CONFIRM_REQUIRED]
    if (rules.needsDelivery && !values.delivery_date) errors.delivery_date = [NEEDS_DELIVERY]
    const { window_from: from, window_to: to } = values
    if (Boolean(from) !== Boolean(to)) errors[from ? 'window_to' : 'window_from'] = [INCOMPLETE_WINDOW]
    else if (from && to && from >= to) errors.window_to = [INVALID_WINDOW]
    else if (rules.needsDelivery && !from) errors.window_from = [NEEDS_DELIVERY]

    if (values.lines.length === 0) errors.lines = ['Agrega al menos un producto.']
    values.lines.forEach((line, index) => {
      if (!line.product) errors[`lines.${index}.product`] = ['Elige un producto.']
      const text = line.quantity.trim()
      if (!text) errors[`lines.${index}.quantity`] = ['Ingresa la cantidad de bolsas.']
      else if (!/^\d+$/.test(text) || Number(text) <= 0)
        errors[`lines.${index}.quantity`] = ['La cantidad debe ser un número entero de bolsas mayor que cero.']
      else if (rules.addBagsOnly && line.saved && Number(text) < line.saved.quantity)
        errors[`lines.${index}.quantity`] = [`En reparto no se puede reducir: el mínimo es ${line.saved.quantity}.`]
    })

    const fee = parseAmount(values.delivery_fee)
    if (!values.delivery_fee.trim()) errors.delivery_fee = ['Ingresa el cargo por despacho. Puede ser 0.']
    else if (fee === null || fee < 0) errors.delivery_fee = ['El cargo debe ser un número entero de pesos, 0 o mayor.']
    if (values.adjustment.trim() && parseAmount(values.adjustment) === null)
      errors.adjustment = ['El ajuste debe ser un número entero de pesos, por ejemplo -3.000 o 1.500.']
    if (!errors.delivery_fee && !errors.adjustment && amounts(values, products).total < 0)
      errors.adjustment = ['El total no puede ser negativo: revisa el ajuste.']
    return errors
  }
}

export function OrderFormPage() {
  const { id } = useParams()
  if (id) return <EditOrderPage key={id} id={id} />
  return <NewOrderPage />
}

function NewOrderPage() {
  const [params] = useSearchParams()
  const customerId = params.get('cliente')
  const load = useCallback(
    () =>
      Promise.all([
        listProducts({ active: true }),
        getDeliveryFee(),
        customerId ? getCustomer(customerId).catch(() => null) : Promise.resolve(null),
      ]),
    [customerId],
  )
  const data = useResource(load, customerId ?? '')
  return (
    <div className={listStyles.page}>
      <PageHeader title="Nuevo pedido" back={{ to: '/pedidos', label: 'Pedidos' }} />
      <LoadState resource={data}>
        {([products, fee, customer]) => (
          <OrderForm
            products={products}
            rules={{ isNew: true, can: () => true, addBagsOnly: false, needsDelivery: false }}
            initial={{
              customer: customer?.is_active ? toOrderCustomer(customer) : null,
              base: customer?.is_active ? placeOf(customer) : null,
              address: customer?.is_active ? customer.address : '',
              commune: customer?.is_active ? customer.commune : '',
              location: null,
              update_customer: false,
              delivery_date: '',
              window_from: '',
              window_to: '',
              lines: [newLine()],
              delivery_fee: String(fee.delivery_fee),
              adjustment: '',
            }}
          />
        )}
      </LoadState>
    </div>
  )
}

function EditOrderPage({ id }: { id: string }) {
  const load = useCallback(() => Promise.all([getOrder(id), listProducts({ active: true })]), [id])
  const data = useResource(load, id)
  // Se lee al llegar: <Flash /> limpia el estado de la navegación enseguida.
  const location = useLocation()
  const [focusField] = useState(() => (location.state as { focus?: string } | null)?.focus)
  return (
    <div className={listStyles.page}>
      <PageHeader title={`Editar pedido #${id}`} back={{ to: `/pedidos/${id}`, label: `Pedido #${id}` }} />
      <Flash />
      <LoadState resource={data}>
        {([order, products]) => <EditOrder order={order} products={products} focusField={focusField} />}
      </LoadState>
    </div>
  )
}

function EditOrder({ order, products, focusField }: { order: OrderDetail; products: Product[]; focusField?: string }) {
  const editable = order.editable_fields
  if (editable.length === 0) {
    return (
      <div className={styles.notice}>
        <p>
          El pedido está {STATUS_LABELS[order.status].toLowerCase()} y ya no se puede editar.
        </p>
        <ButtonLink to={`/pedidos/${order.id}`} variant="secondary">
          Volver al pedido
        </ButtonLink>
      </div>
    )
  }
  const rules: Rules = {
    isNew: false,
    can: (field) => editable.includes(field) || (field === 'lines' && editable.includes('add_bags')),
    addBagsOnly: editable.includes('add_bags'),
    needsDelivery: order.status === 'CONFIRMED',
  }
  return (
    <OrderForm
      order={order}
      products={products}
      rules={rules}
      focusField={focusField}
      initial={{
        customer: order.customer,
        base: placeOf(order),
        address: order.address,
        commune: order.commune,
        location: null,
        update_customer: false,
        delivery_date: order.delivery_date ?? '',
        window_from: time(order.window_from),
        window_to: time(order.window_to),
        lines: order.lines.map((line) =>
          newLine({
            product: String(line.product),
            quantity: String(line.quantity),
            saved: { product: line.product, quantity: line.quantity, unitPrice: line.unit_price, label: line.product_label },
          }),
        ),
        delivery_fee: String(order.delivery_fee),
        adjustment: order.adjustment ? String(order.adjustment) : '',
      }}
    />
  )
}

function editNotice(order: OrderDetail): string | null {
  if (order.status === 'OUT_FOR_DELIVERY')
    return 'El pedido está en reparto: solo se pueden agregar bolsas (sumar productos o aumentar cantidades).'
  if (order.status === 'RESCHEDULED') return 'El pedido está reprogramado: solo se pueden cambiar la fecha y la franja de entrega.'
  if (order.status === 'CONFIRMED') return 'El pedido está confirmado: la fecha y la franja de entrega son obligatorias.'
  return null
}

function OrderForm({
  order,
  products,
  rules,
  initial,
  focusField,
}: {
  order?: OrderDetail
  products: Product[]
  rules: Rules
  initial: Values
  /** Campo que recibe el foco al abrir (por ejemplo, la fecha si falta para confirmar). */
  focusField?: string
}) {
  const navigate = useNavigate()
  const validate = useMemo(() => makeValidate(products, rules), [products, rules])
  const form = useForm<Values>(initial, validate)
  const { values, setValue, blur, error } = form
  const [saving, setSaving] = useState(false)
  /** Faltantes de un cambio que sube bolsas sin stock suficiente, y el cambio por repetir. */
  const [shortages, setShortages] = useState<Shortage[] | null>(null)
  const pendingChanges = useRef<OrderChanges | null>(null)
  useEffect(() => {
    if (focusField) document.getElementById(focusField)?.focus()
  }, [focusField])
  // Franja que el sistema sugirió (mientras no la cambie la persona).
  const [suggested, setSuggested] = useState<string | null>(null)
  const focusLine = useRef<string | null>(null)
  const windowHintId = useId()
  const { subtotal, fee, adjustment, total } = amounts(values, products)
  const can = rules.can
  const canLocate = can('address') || can('commune')
  const decision = currentDecision(values.location, values.address, values.commune)

  const applySuggestion = (customer: OrderCustomer | null, date: string) => {
    if (!can('window_from') || !customer || !date) return
    const manual = (values.window_from || values.window_to) && suggested === null
    if (manual) return
    const window = suggestWindow(customer, date)
    if (window) {
      setValue('window_from', window.from)
      setValue('window_to', window.to)
      setSuggested(isWeekend(date) ? 'fin de semana' : 'días laborales')
    } else if (suggested !== null) {
      setValue('window_from', '')
      setValue('window_to', '')
      setSuggested(null)
    }
  }

  const pickCustomer = (customer: Customer | null) => {
    setValue('customer', customer ? toOrderCustomer(customer) : null)
    if (customer) {
      // La dirección y la comuna se copian del cliente; se pueden cambiar para este pedido.
      setValue('base', placeOf(customer))
      setValue('address', customer.address)
      setValue('commune', customer.commune)
      applySuggestion(toOrderCustomer(customer), values.delivery_date)
    }
  }

  const setLines = (lines: Line[]) => setValue('lines', lines)
  const updateLine = (key: string, changes: Partial<Line>) =>
    setLines(values.lines.map((line) => (line.key === key ? { ...line, ...changes } : line)))

  const chosen = new Set(values.lines.map((line) => line.product).filter(Boolean))
  const available = products.filter((product) => !chosen.has(String(product.id)))
  const canAddLine = can('lines') && available.length > 0

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!form.check()) return
    const lines = values.lines.map((line) => ({ product: Number(line.product), quantity: Number(line.quantity) }))
    const input: OrderInput = {
      customer: values.customer!.id,
      lines,
      address: values.address.trim(),
      commune: values.commune as Commune,
      delivery_date: values.delivery_date || null,
      window_from: values.window_from || null,
      window_to: values.window_to || null,
      delivery_fee: fee,
      adjustment,
      ...(decision ? locationInput(decision) : {}),
    }
    setSaving(true)
    try {
      if (order) {
        // Solo se envía lo que el estado permite cambiar.
        const changes: OrderChanges = {}
        if (can('lines')) changes.lines = lines
        for (const field of ['address', 'commune', 'delivery_date', 'window_from', 'window_to', 'delivery_fee', 'adjustment'] as const) {
          if (can(field)) Object.assign(changes, { [field]: input[field] })
        }
        if (decision && canLocate) {
          Object.assign(changes, locationInput(decision))
          if (values.update_customer) changes.update_customer_address = true
        }
        pendingChanges.current = changes
        const saved = await updateOrder(order.id, changes)
        navigate(`/pedidos/${saved.id}`, flash(`Se guardaron los cambios del pedido #${saved.id}.`))
      } else {
        const saved = await createOrder(input)
        navigate(`/pedidos/${saved.id}`, flash(`Pedido #${saved.id} registrado para ${saved.customer.name}.`))
      }
    } catch (failure) {
      fail(failure)
    }
  }

  /** Repite el mismo cambio aceptando el faltante de stock. */
  const saveAnyway = async () => {
    setShortages(null)
    if (!order || !pendingChanges.current) return
    setSaving(true)
    try {
      const saved = await updateOrder(order.id, { ...pendingChanges.current, allow_shortage: true })
      const short = saved.events.at(-1)?.kind === 'STOCK_SHORTAGE'
      navigate(
        `/pedidos/${saved.id}`,
        flash(
          short
            ? `Se guardaron los cambios del pedido #${saved.id} con stock insuficiente: el historial registra el faltante.`
            : `Se guardaron los cambios del pedido #${saved.id}.`,
        ),
      )
    } catch (failure) {
      fail(failure)
    }
  }

  const fail = (failure: unknown) => {
    setSaving(false)
    const missing = readShortages(failure)
    if (missing) {
      setShortages(missing)
      return
    }
    if (failure instanceof ApiError && Object.keys(failure.fieldErrors).length) {
      const { location_token: locationErrors, ...fieldErrors } = failure.fieldErrors
      form.setServerErrors(locationErrors ? { ...fieldErrors, location: locationErrors } : fieldErrors)
    } else
      form.setServerErrors({
        [FORM_ERRORS]: [failure instanceof ApiError ? failure.message : 'No se pudo conectar con el servidor. Inténtalo de nuevo.'],
      })
  }

  const order_ = [
    'customer',
    'address',
    'commune',
    'location',
    'delivery_date',
    'window_from',
    'window_to',
    'lines',
    ...values.lines.flatMap((_, index) => [`lines.${index}.product`, `lines.${index}.quantity`]),
    'delivery_fee',
    'adjustment',
  ]
  const notice = order ? editNotice(order) : null
  const communeError = error('commune')
  const deliveryRequired = rules.needsDelivery

  return (
    <>
    <form className={`${formStyles.form} ${styles.form}`} noValidate onSubmit={onSubmit} aria-label={order ? 'Editar pedido' : 'Nuevo pedido'}>
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, order_, fieldId)} />
      {notice && <p className={styles.notice}>{notice}</p>}
      <RequiredNote />

      <fieldset className={formStyles.fieldset}>
        <legend className={formStyles.legend}>Cliente</legend>
        <CustomerPicker
          id={fieldId('customer')}
          value={values.customer}
          locked={!rules.isNew}
          error={error('customer')}
          onChange={pickCustomer}
        />
      </fieldset>

      <fieldset className={formStyles.fieldset}>
        <legend className={formStyles.legend}>Entrega</legend>
        <Field
          id={fieldId('address')}
          name="address"
          label="Dirección"
          required
          hint={rules.isNew ? 'Se copia del cliente; puedes cambiarla solo para este pedido.' : undefined}
          error={error('address')}
        >
          {(control) => (
            <input
              {...control}
              type="text"
              autoComplete="off"
              disabled={!can('address')}
              value={values.address}
              onChange={(event) => setValue('address', event.target.value)}
              onBlur={() => blur('address')}
            />
          )}
        </Field>
        <fieldset
          className={styles.group}
          disabled={!can('commune')}
          aria-describedby={communeError ? `${fieldId('commune')}-error` : undefined}
          aria-invalid={Boolean(communeError)}
        >
          <legend className={styles.groupLegend}>
            Comuna
            <span className={formStyles.required} aria-hidden="true">
              {' '}
              *
            </span>
          </legend>
          <div className={styles.radios}>
            {COMMUNES.map((commune, index) => (
              <label key={commune.value} className={formStyles.checkbox}>
                <input
                  type="radio"
                  name="commune"
                  id={index === 0 ? fieldId('commune') : undefined}
                  value={commune.value}
                  checked={values.commune === commune.value}
                  onChange={() => setValue('commune', commune.value)}
                />
                {commune.label}
              </label>
            ))}
          </div>
          {communeError && (
            <p id={`${fieldId('commune')}-error`} className={formStyles.error}>
              {communeError}
            </p>
          )}
        </fieldset>
        {canLocate && values.customer && (
          <AddressPreview
            id={fieldId('location')}
            addressInputId={fieldId('address')}
            address={values.address}
            commune={values.commune}
            decision={values.location}
            onDecision={(next) => setValue('location', next)}
            required={needsLocation(values)}
            saved={values.base?.saved}
            error={error('location')}
          />
        )}
        {!rules.isNew && canLocate && decision && (
          <div>
            <label className={formStyles.checkbox}>
              <input
                type="checkbox"
                name="update_customer"
                checked={values.update_customer}
                aria-describedby={`${fieldId('update_customer')}-hint`}
                onChange={(event) => setValue('update_customer', event.target.checked)}
              />
              Actualizar también la dirección habitual del cliente
            </label>
            <p id={`${fieldId('update_customer')}-hint`} className={formStyles.hint}>
              {values.update_customer
                ? `${values.customer?.name ?? 'El cliente'} quedará con esta dirección y sus próximos pedidos la copiarán. Sus otros pedidos no cambian.`
                : 'Sin marcar, solo cambia la dirección de este pedido.'}
            </p>
          </div>
        )}
        <Field
          id={fieldId('delivery_date')}
          name="delivery_date"
          label="Fecha de entrega"
          required={deliveryRequired}
          hint={deliveryRequired ? undefined : 'Opcional mientras el pedido esté pendiente; se necesita para confirmarlo.'}
          error={error('delivery_date')}
        >
          {(control) => (
            <input
              {...control}
              type="date"
              disabled={!can('delivery_date')}
              value={values.delivery_date}
              onChange={(event) => {
                setValue('delivery_date', event.target.value)
                applySuggestion(values.customer, event.target.value)
              }}
              onBlur={() => blur('delivery_date')}
            />
          )}
        </Field>
        <fieldset className={styles.group} aria-describedby={windowHintId}>
          <legend className={styles.groupLegend}>
            Franja de entrega
            {deliveryRequired && (
              <span className={formStyles.required} aria-hidden="true">
                {' '}
                *
              </span>
            )}
          </legend>
          <p id={windowHintId} className={formStyles.hint} aria-live="polite">
            {suggested && values.customer
              ? `Sugerida según el horario habitual de ${values.customer.name} (${suggested}). Puedes cambiarla.`
              : values.customer && values.delivery_date && !values.window_from
                ? `${values.customer.name} no tiene un horario habitual para ${isWeekend(values.delivery_date) ? 'fin de semana' : 'días laborales'}.`
                : 'Al elegir la fecha se sugiere la franja habitual del cliente.'}
          </p>
          <div className={formStyles.pair}>
            {(['window_from', 'window_to'] as const).map((name) => (
              <Field key={name} id={fieldId(name)} name={name} label={name === 'window_from' ? 'Desde' : 'Hasta'} error={error(name)}>
                {(control) => (
                  <input
                    {...control}
                    type="time"
                    step={900}
                    disabled={!can(name)}
                    value={values[name]}
                    onChange={(event) => {
                      setSuggested(null)
                      setValue(name, event.target.value)
                    }}
                    onBlur={() => blur(name, [name === 'window_from' ? 'window_to' : 'window_from'])}
                  />
                )}
              </Field>
            ))}
          </div>
        </fieldset>
      </fieldset>

      <fieldset className={formStyles.fieldset}>
        <legend className={formStyles.legend}>Productos</legend>
        {products.length === 0 && values.lines.every((line) => !line.saved) ? (
          <EmptyState
            icon={Package}
            title="No hay productos en el catálogo"
            action={
              <ButtonLink to="/inventario" variant="secondary">
                Ir a Inventario
              </ButtonLink>
            }
          >
            Agrega en Inventario los productos que vendes para poder registrar pedidos.
          </EmptyState>
        ) : (
          <>
            <ul className={styles.lines} aria-label="Productos del pedido">
              {values.lines.map((line, index) => {
                const price = unitPrice(line, products)
                const quantity = /^\d+$/.test(line.quantity.trim()) ? Number(line.quantity) : 0
                const lockedLine = rules.addBagsOnly && Boolean(line.saved)
                const options = products.filter(
                  (product) => String(product.id) === line.product || !chosen.has(String(product.id)),
                )
                const savedInactive =
                  line.saved && !products.some((product) => product.id === line.saved!.product) ? line.saved : null
                const productName = `lines.${index}.product`
                const quantityName = `lines.${index}.quantity`
                return (
                  <li key={line.key} className={styles.line} aria-label={`Producto ${index + 1}`}>
                    <Field
                      id={fieldId(productName)}
                      name={productName}
                      label="Producto"
                      required
                      error={error(productName)}
                      className={styles.lineProduct}
                    >
                      {(control) => (
                        <select
                          {...control}
                          className={`${control.className} ${formStyles.select}`}
                          disabled={!can('lines') || lockedLine}
                          value={line.product}
                          ref={(element) => {
                            if (element && focusLine.current === line.key) {
                              focusLine.current = null
                              element.focus()
                            }
                          }}
                          onChange={(event) => updateLine(line.key, { product: event.target.value })}
                          onBlur={() => blur('lines', [productName])}
                        >
                          <option value="">Elige un producto</option>
                          {savedInactive && (
                            <option value={String(savedInactive.product)}>{savedInactive.label} (desactivado)</option>
                          )}
                          {options.map((product) => (
                            <option key={product.id} value={String(product.id)}>
                              {product.label} · {formatCLP(product.unit_price)}
                            </option>
                          ))}
                        </select>
                      )}
                    </Field>
                    <Field
                      id={fieldId(quantityName)}
                      name={quantityName}
                      label="Bolsas"
                      required
                      error={error(quantityName)}
                      className={styles.lineQuantity}
                    >
                      {(control) => (
                        <input
                          {...control}
                          type="text"
                          inputMode="numeric"
                          autoComplete="off"
                          disabled={!can('lines')}
                          value={line.quantity}
                          onChange={(event) => updateLine(line.key, { quantity: event.target.value })}
                          onBlur={() => blur('lines', [quantityName])}
                        />
                      )}
                    </Field>
                    <span className={styles.lineTotal}>
                      {price !== null && quantity > 0 ? formatCLP(price * quantity) : '—'}
                    </span>
                    {can('lines') && !lockedLine && (
                      <Button
                        variant="ghost"
                        iconOnly
                        className={styles.lineRemove}
                        aria-label={`Quitar producto ${index + 1}`}
                        onClick={() => setLines(values.lines.filter((item) => item.key !== line.key))}
                      >
                        <Trash aria-hidden="true" />
                      </Button>
                    )}
                  </li>
                )
              })}
            </ul>
            {error('lines') && (
              <p id={`${fieldId('lines')}-error`} className={formStyles.error}>
                {error('lines')}
              </p>
            )}
            {can('lines') && (
              <div>
                <Button
                  id={fieldId('lines')}
                  variant="secondary"
                  disabled={!canAddLine}
                  aria-describedby={error('lines') ? `${fieldId('lines')}-error` : undefined}
                  onClick={() => {
                    const line = newLine()
                    focusLine.current = line.key
                    setLines([...values.lines, line])
                  }}
                >
                  <Plus weight="bold" aria-hidden="true" />
                  Agregar producto
                </Button>
                {!canAddLine && products.length > 0 && (
                  <p className={formStyles.hint}>Ya están todos los productos del catálogo en el pedido.</p>
                )}
              </div>
            )}
          </>
        )}
      </fieldset>

      <fieldset className={formStyles.fieldset}>
        <legend className={formStyles.legend}>Montos</legend>
        <div className={formStyles.pair}>
          <Field
            id={fieldId('delivery_fee')}
            name="delivery_fee"
            label="Despacho ($)"
            required
            hint={rules.isNew ? 'Cargo configurado en Pedidos › Despacho.' : undefined}
            error={error('delivery_fee')}
          >
            {(control) => (
              <input
                {...control}
                type="text"
                inputMode="numeric"
                autoComplete="off"
                disabled={!can('delivery_fee')}
                value={values.delivery_fee}
                onChange={(event) => setValue('delivery_fee', event.target.value)}
                onBlur={() => blur('delivery_fee', ['adjustment'])}
              />
            )}
          </Field>
          <Field
            id={fieldId('adjustment')}
            name="adjustment"
            label="Ajuste ($)"
            hint="Negativo para un descuento, por ejemplo -3.000."
            error={error('adjustment')}
          >
            {(control) => (
              <input
                {...control}
                type="text"
                autoComplete="off"
                disabled={!can('adjustment')}
                value={values.adjustment}
                onChange={(event) => setValue('adjustment', event.target.value)}
                onBlur={() => blur('adjustment')}
              />
            )}
          </Field>
        </div>
        <dl className={styles.amounts} aria-label="Resumen de montos">
          <div className={styles.amountRow}>
            <dt>Subtotal</dt>
            <dd>{formatCLP(subtotal)}</dd>
          </div>
          <div className={styles.amountRow}>
            <dt>Despacho</dt>
            <dd>{formatCLP(fee)}</dd>
          </div>
          <div className={styles.amountRow}>
            <dt>Ajuste</dt>
            <dd>{formatCLP(adjustment)}</dd>
          </div>
          <div className={`${styles.amountRow} ${styles.totalRow}`}>
            <dt>Total</dt>
            <dd className={total < 0 ? styles.negative : undefined}>
              <output htmlFor={[fieldId('delivery_fee'), fieldId('adjustment')].join(' ')} aria-live="off">
                {formatCLP(total)}
              </output>
            </dd>
          </div>
        </dl>
      </fieldset>

      <div className={formStyles.actions}>
        <Button type="submit" busy={saving} busyLabel="Guardando…">
          <FloppyDisk aria-hidden="true" />
          {order ? 'Guardar cambios' : 'Registrar pedido'}
        </Button>
        <ButtonLink to={order ? `/pedidos/${order.id}` : '/pedidos'} variant="ghost">
          Cancelar
        </ButtonLink>
      </div>
    </form>
    <ShortageDialog
      shortages={shortages}
      action="edit"
      onProceed={() => void saveAnyway()}
      onCancel={() => setShortages(null)}
    />
    </>
  )
}
