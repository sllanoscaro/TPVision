import { Check, CurrencyCircleDollar, FloppyDisk, FunnelSimple, Plus, Receipt, WhatsappLogo } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Button } from '../../components/Button'
import { ButtonLink } from '../../components/ButtonLink'
import { Dialog } from '../../components/Dialog'
import { EmptyState } from '../../components/EmptyState'
import { ErrorSummary } from '../../components/ErrorSummary'
import { Field } from '../../components/Field'
import { Flash } from '../../components/Flash'
import formStyles from '../../components/Form.module.css'
import { LoadState } from '../../components/LoadState'
import { PageHeader } from '../../components/PageHeader'
import { AcceptanceBadge, StatusBadge, Tag } from '../../components/StatusBadge'
import { ApiError, FORM_ERRORS } from '../../lib/api'
import type { FieldErrors } from '../../lib/api'
import { communeLabel, formatPhone, isChileanMobile } from '../../lib/customers'
import { formatCLP, formatInteger, formatShortDate, formatWindow, parseAmount } from '../../lib/format'
import { getDeliveryFee, listOrders, ORDER_STATUSES, setDeliveryFee, STATUS_LABELS, visibleAcceptance } from '../../lib/orders'
import type { Order, OrderStatus } from '../../lib/orders'
import { listProducts } from '../../lib/products'
import { summaryItems, useForm } from '../../lib/useForm'
import { rememberOrdersSearch } from '../../lib/ordersList'
import { useResource } from '../../lib/useResource'
import { getWhatsAppContact, setWhatsAppContact } from '../../lib/whatsapp'
import listStyles from '../List.module.css'
import styles from './OrdersPage.module.css'

/**
 * Filtros de la dirección:
 * `?estado=PENDING,CONFIRMED&desde=2026-12-01&hasta=2026-12-31&producto=3&origen=whatsapp`.
 */
function readFilters(params: URLSearchParams) {
  const status = (params.get('estado') ?? '')
    .split(',')
    .filter((value): value is OrderStatus => (ORDER_STATUSES as string[]).includes(value))
  const product = params.get('producto') ?? ''
  return {
    status,
    from: params.get('desde') ?? '',
    to: params.get('hasta') ?? '',
    product: /^\d+$/.test(product) ? product : '',
    whatsapp: params.get('origen') === 'whatsapp',
  }
}

export function OrdersPage() {
  const [params, setParams] = useSearchParams()
  const filters = readFilters(params)
  const [feeOpen, setFeeOpen] = useState(false)
  const [feeMessage, setFeeMessage] = useState('')
  const [contactOpen, setContactOpen] = useState(false)
  const search = params.toString()
  useEffect(() => rememberOrdersSearch(search), [search])
  const filtered =
    filters.status.length > 0 || Boolean(filters.from) || Boolean(filters.to) || Boolean(filters.product) || filters.whatsapp

  const orders = useResource(
    () =>
      listOrders({
        status: filters.status,
        from: filters.from || undefined,
        to: filters.to || undefined,
        product: filters.product ? Number(filters.product) : undefined,
        source: filters.whatsapp ? 'whatsapp' : undefined,
      }),
    search,
  )
  const products = useResource(() => listProducts())

  const update = (changes: Record<string, string>) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        for (const [key, value] of Object.entries(changes)) {
          if (value) next.set(key, value)
          else next.delete(key)
        }
        return next
      },
      { replace: true },
    )

  const toggleStatus = (status: OrderStatus) => {
    const selected = filters.status.includes(status)
      ? filters.status.filter((value) => value !== status)
      : ORDER_STATUSES.filter((value) => value === status || filters.status.includes(value))
    update({ estado: selected.join(',') })
  }

  return (
    <div className={listStyles.page}>
      <PageHeader
        title="Pedidos"
        actions={
          <>
            <Button variant="secondary" onClick={() => setFeeOpen(true)}>
              <CurrencyCircleDollar aria-hidden="true" />
              Despacho
            </Button>
            <Button variant="secondary" onClick={() => setContactOpen(true)}>
              <WhatsappLogo aria-hidden="true" />
              WhatsApp
            </Button>
            <ButtonLink to="/pedidos/nuevo">
              <Plus weight="bold" aria-hidden="true" />
              Nuevo pedido
            </ButtonLink>
          </>
        }
      />
      <Flash />
      <p className={listStyles.count} role="status">
        {feeMessage}
      </p>

      <search className={styles.filters} aria-label="Filtrar pedidos">
        <fieldset className={styles.group}>
          <legend className={styles.groupLegend}>Estado</legend>
          <div className={styles.chips}>
            <button
              type="button"
              className={styles.chip}
              aria-pressed={filters.status.length === 0}
              onClick={() => update({ estado: '' })}
            >
              {filters.status.length === 0 && <Check weight="bold" aria-hidden="true" />}
              Todos
            </button>
            {ORDER_STATUSES.map((status) => {
              const pressed = filters.status.includes(status)
              return (
                <button
                  key={status}
                  type="button"
                  className={styles.chip}
                  aria-pressed={pressed}
                  onClick={() => toggleStatus(status)}
                >
                  {pressed && <Check weight="bold" aria-hidden="true" />}
                  {STATUS_LABELS[status]}
                </button>
              )
            })}
          </div>
        </fieldset>
        <fieldset className={styles.group}>
          <legend className={styles.groupLegend}>Fecha de entrega</legend>
          <div className={styles.dates}>
            <div className={formStyles.field}>
              <label htmlFor="orders-from" className={formStyles.label}>
                Desde
              </label>
              <input
                id="orders-from"
                type="date"
                className={formStyles.control}
                value={filters.from}
                max={filters.to || undefined}
                onChange={(event) => update({ desde: event.target.value })}
              />
            </div>
            <div className={formStyles.field}>
              <label htmlFor="orders-to" className={formStyles.label}>
                Hasta
              </label>
              <input
                id="orders-to"
                type="date"
                className={formStyles.control}
                value={filters.to}
                min={filters.from || undefined}
                onChange={(event) => update({ hasta: event.target.value })}
              />
            </div>
          </div>
        </fieldset>
        <div className={`${formStyles.field} ${styles.product}`}>
          <label htmlFor="orders-product" className={formStyles.label}>
            Producto
          </label>
          <select
            id="orders-product"
            className={formStyles.control}
            value={filters.product}
            onChange={(event) => update({ producto: event.target.value })}
          >
            <option value="">Todos</option>
            {(products.data ?? []).map((product) => (
              <option key={product.id} value={String(product.id)}>
                {product.is_active ? product.label : `${product.label} (desactivado)`}
              </option>
            ))}
            {filters.product && !products.data?.some((product) => String(product.id) === filters.product) && (
              <option value={filters.product}>
                {products.status === 'loading' ? 'Cargando productos…' : `Producto #${filters.product}`}
              </option>
            )}
          </select>
        </div>
        <label className={formStyles.checkbox}>
          <input
            type="checkbox"
            checked={filters.whatsapp}
            onChange={(event) => update({ origen: event.target.checked ? 'whatsapp' : '' })}
          />
          Solo hechos por WhatsApp
        </label>
      </search>

      <LoadState resource={orders}>
        {(list) =>
          list.length > 0 ? (
            <OrderTable orders={list} />
          ) : filtered ? (
            <>
              <p className="visually-hidden" role="status">
                No hay resultados
              </p>
              <EmptyState
                icon={FunnelSimple}
                title="No hay pedidos con estos filtros"
                action={
                  <Button variant="secondary" onClick={() => update({ estado: '', desde: '', hasta: '', producto: '', origen: '' })}>
                    Quitar filtros
                  </Button>
                }
              >
                Prueba con otro estado, otro rango de fechas u otro producto, o quita los filtros.
              </EmptyState>
            </>
          ) : (
            <EmptyState
              icon={Receipt}
              title="Aún no hay pedidos"
              action={
                <ButtonLink to="/pedidos/nuevo">
                  <Plus weight="bold" aria-hidden="true" />
                  Nuevo pedido
                </ButtonLink>
              }
            >
              Registra el primer pedido de un cliente con sus productos y la fecha de entrega.
            </EmptyState>
          )
        }
      </LoadState>

      <Dialog open={feeOpen} title="Cargo por despacho" onClose={() => setFeeOpen(false)}>
        <DeliveryFeeForm
          onCancel={() => setFeeOpen(false)}
          onSaved={(fee) => {
            setFeeOpen(false)
            setFeeMessage(`El cargo por despacho quedó en ${formatCLP(fee)} para los pedidos nuevos.`)
          }}
        />
      </Dialog>

      <Dialog open={contactOpen} title="Avisos por WhatsApp" onClose={() => setContactOpen(false)}>
        <WhatsAppContactForm
          onCancel={() => setContactOpen(false)}
          onSaved={(phone) => {
            setContactOpen(false)
            setFeeMessage(
              phone
                ? `La respuesta automática de WhatsApp entregará el contacto ${formatPhone(phone)}.`
                : 'La respuesta automática de WhatsApp quedó desactivada.',
            )
          }}
        />
      </Dialog>
    </div>
  )
}

function OrderTable({ orders }: { orders: Order[] }) {
  const count = orders.length === 1 ? '1 pedido' : `${orders.length} pedidos`
  return (
    <>
      <p className={listStyles.count} role="status">
        {count}
      </p>
      <table className={styles.table}>
        <caption className="visually-hidden">Pedidos</caption>
        <thead>
          <tr>
            <th scope="col">Cliente</th>
            <th scope="col">Entrega</th>
            <th scope="col" className={styles.end}>
              Bolsas
            </th>
            <th scope="col" className={styles.end}>
              Total
            </th>
            <th scope="col">Estado</th>
          </tr>
        </thead>
        <tbody>
          {orders.map((order) => {
            const acceptance = visibleAcceptance(order)
            return (
              <tr key={order.id} className={styles.row}>
                <td className={styles.customer}>
                  <Link to={`/pedidos/${order.id}`} className={styles.link}>
                    {order.customer.name}
                  </Link>
                  <span className={styles.number}>Pedido #{order.id}</span>
                  {order.source === 'WHATSAPP' && (
                    <Tag tone="info" icon={WhatsappLogo}>
                      WhatsApp
                    </Tag>
                  )}
                </td>
                <td className={styles.delivery}>
                  <span className={styles.commune}>{communeLabel(order.commune)}</span>{' '}
                  {order.delivery_date ? (
                    <span>
                      {formatShortDate(order.delivery_date)}
                      {order.window_from && order.window_to && `, ${formatWindow(order.window_from, order.window_to)}`}
                    </span>
                  ) : (
                    <span>Sin fecha</span>
                  )}
                </td>
                <td className={`${styles.bags} ${styles.end}`}>
                  {order.bags === 1 ? '1 bolsa' : `${formatInteger(order.bags)} bolsas`}
                </td>
                <td className={`${styles.total} ${styles.end}`}>
                  <span>{formatCLP(order.total)}</span>
                  {order.is_paid ? (
                    <Tag tone="success" icon={Check}>
                      Pagado
                    </Tag>
                  ) : (
                    <span className={styles.unpaid}>Sin pagar</span>
                  )}
                </td>
                <td className={styles.status}>
                  <div className={styles.badges}>
                    <StatusBadge status={order.status} />
                    {acceptance && <AcceptanceBadge acceptance={acceptance} />}
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </>
  )
}

type FeeValues = { delivery_fee: string }

function validateFee(values: FeeValues): FieldErrors {
  const amount = parseAmount(values.delivery_fee)
  if (!values.delivery_fee.trim()) return { delivery_fee: ['Ingresa el cargo por despacho. Puede ser 0.'] }
  if (amount === null || amount < 0)
    return { delivery_fee: ['El cargo debe ser un número entero de pesos, 0 o mayor.'] }
  return {}
}

function DeliveryFeeForm({ onCancel, onSaved }: { onCancel: () => void; onSaved: (fee: number) => void }) {
  const current = useResource(getDeliveryFee)
  return (
    <LoadState resource={current}>
      {(data) => <FeeForm initial={data.delivery_fee} onCancel={onCancel} onSaved={onSaved} />}
    </LoadState>
  )
}

function FeeForm({ initial, onCancel, onSaved }: { initial: number; onCancel: () => void; onSaved: (fee: number) => void }) {
  const form = useForm<FeeValues>({ delivery_fee: String(initial) }, validateFee)
  const [saving, setSaving] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  // El campo aparece después de cargar el valor actual, cuando el diálogo ya se abrió.
  useEffect(() => inputRef.current?.focus(), [])

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!form.check()) return
    setSaving(true)
    try {
      const saved = await setDeliveryFee(parseAmount(form.values.delivery_fee) as number)
      onSaved(saved.delivery_fee)
    } catch (failure) {
      setSaving(false)
      form.setServerErrors(
        failure instanceof ApiError && Object.keys(failure.fieldErrors).length
          ? failure.fieldErrors
          : { [FORM_ERRORS]: ['No se pudo guardar el cargo. Inténtalo de nuevo.'] },
      )
    }
  }

  return (
    <form className={formStyles.form} noValidate onSubmit={onSubmit} aria-label="Cargo por despacho">
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, ['delivery_fee'], () => 'delivery-fee')} />
      <Field
        id="delivery-fee"
        name="delivery_fee"
        label="Cargo por pedido ($)"
        required
        hint="Se aplica a los pedidos nuevos. Los pedidos ya registrados conservan su cargo."
        error={form.error('delivery_fee')}
      >
        {(control) => (
          <input
            {...control}
            type="text"
            inputMode="numeric"
            autoComplete="off"
            ref={inputRef}
            value={form.values.delivery_fee}
            onChange={(event) => form.setValue('delivery_fee', event.target.value)}
            onBlur={() => form.blur('delivery_fee')}
          />
        )}
      </Field>
      <div className={formStyles.actions}>
        <Button type="submit" busy={saving} busyLabel="Guardando…">
          <FloppyDisk aria-hidden="true" />
          Guardar cargo
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  )
}

type ContactValues = { admin_phone: string }

function validateContact(values: ContactValues): FieldErrors {
  const phone = values.admin_phone.trim()
  if (phone && !isChileanMobile(phone))
    return { admin_phone: ['El celular no es válido. Escribe un celular chileno, por ejemplo 9 1234 5678.'] }
  return {}
}

function WhatsAppContactForm({ onCancel, onSaved }: { onCancel: () => void; onSaved: (phone: string) => void }) {
  const current = useResource(getWhatsAppContact)
  return (
    <LoadState resource={current}>
      {(data) => <ContactForm initial={data.admin_phone} onCancel={onCancel} onSaved={onSaved} />}
    </LoadState>
  )
}

function ContactForm({ initial, onCancel, onSaved }: { initial: string; onCancel: () => void; onSaved: (phone: string) => void }) {
  const form = useForm<ContactValues>({ admin_phone: initial ? formatPhone(initial) : '' }, validateContact)
  const [saving, setSaving] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  // El campo aparece después de cargar el valor actual, cuando el diálogo ya se abrió.
  useEffect(() => inputRef.current?.focus(), [])

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!form.check()) return
    setSaving(true)
    try {
      const saved = await setWhatsAppContact(form.values.admin_phone.trim())
      onSaved(saved.admin_phone)
    } catch (failure) {
      setSaving(false)
      form.setServerErrors(
        failure instanceof ApiError && Object.keys(failure.fieldErrors).length
          ? failure.fieldErrors
          : { [FORM_ERRORS]: ['No se pudo guardar el contacto. Inténtalo de nuevo.'] },
      )
    }
  }

  return (
    <form className={formStyles.form} noValidate onSubmit={onSubmit} aria-label="Avisos por WhatsApp">
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, ['admin_phone'], () => 'admin-phone')} />
      <Field
        id="admin-phone"
        name="admin_phone"
        label="Celular de contacto"
        hint="Los clientes que escriban al número de avisos recibirán este número para hablar contigo. Déjalo vacío para no responderles."
        error={form.error('admin_phone')}
      >
        {(control) => (
          <input
            {...control}
            type="tel"
            autoComplete="tel"
            ref={inputRef}
            value={form.values.admin_phone}
            onChange={(event) => form.setValue('admin_phone', event.target.value)}
            onBlur={() => form.blur('admin_phone')}
          />
        )}
      </Field>
      <div className={formStyles.actions}>
        <Button type="submit" busy={saving} busyLabel="Guardando…">
          <FloppyDisk aria-hidden="true" />
          Guardar contacto
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  )
}
