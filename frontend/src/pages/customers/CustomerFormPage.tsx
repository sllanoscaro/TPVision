import { CheckCircle, ClipboardText, FloppyDisk, MapPin, Plus, Prohibit, Trash, UserCheck } from '@phosphor-icons/react'
import { useCallback, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { AddressPreview } from '../../components/AddressPreview'
import { CONFIRM_REQUIRED, currentDecision, locationInput } from '../../lib/locationDecision'
import type { LocationDecision } from '../../lib/locationDecision'
import { Button } from '../../components/Button'
import { ButtonLink } from '../../components/ButtonLink'
import { ConfirmDialog } from '../../components/Dialog'
import { ErrorSummary } from '../../components/ErrorSummary'
import { Field, RequiredNote } from '../../components/Field'
import { Flash } from '../../components/Flash'
import formStyles from '../../components/Form.module.css'
import { LoadState } from '../../components/LoadState'
import { PageHeader } from '../../components/PageHeader'
import { StatusBadge, Tag } from '../../components/StatusBadge'
import { ApiError, FORM_ERRORS } from '../../lib/api'
import type { FieldErrors } from '../../lib/api'
import {
  COMMUNES,
  createCustomer,
  deleteCustomer,
  getCustomer,
  isChileanMobile,
  updateCustomer,
} from '../../lib/customers'
import type { Commune, Customer, CustomerInput, DuplicateOf, ShipmentNotices } from '../../lib/customers'
import { flash } from '../../lib/flash'
import { formatCLP, formatDateTime, formatShortDate } from '../../lib/format'
import { listOrders } from '../../lib/orders'
import { summaryItems, useForm } from '../../lib/useForm'
import { useResource } from '../../lib/useResource'
import listStyles from '../List.module.css'
import styles from './CustomerFormPage.module.css'

type Values = {
  name: string
  phone: string
  address: string
  commune: Commune | ''
  weekday_from: string
  weekday_to: string
  weekend_from: string
  weekend_to: string
  /** Ubicación confirmada o pendiente de la dirección escrita (ver AddressPreview). */
  location: LocationDecision | null
  accepts_shipment_notices: boolean
}

const FIELDS: (keyof Values)[] = [
  'name',
  'phone',
  'address',
  'commune',
  'location',
  'weekday_from',
  'weekday_to',
  'weekend_from',
  'weekend_to',
]

const fieldId = (name: string) => `customer-${name}`

const INCOMPLETE_WINDOW = 'Ingresa la hora de inicio y la de término, o deja ambas vacías.'
const INVALID_WINDOW = 'La franja no es válida: la hora de inicio debe ser anterior a la de término.'

/** La dirección es nueva o cambió: hay que ubicarla antes de guardar. */
function needsLocation(values: Values, customer?: Customer): boolean {
  return !customer || values.address.trim() !== customer.address || values.commune !== customer.commune
}

function makeValidate(customer?: Customer) {
  return (values: Values): FieldErrors => {
    const errors = validate(values)
    if (
      values.address.trim() &&
      values.commune &&
      needsLocation(values, customer) &&
      !currentDecision(values.location, values.address, values.commune)
    ) {
      errors.location = [CONFIRM_REQUIRED]
    }
    return errors
  }
}

function validate(values: Values): FieldErrors {
  const errors: FieldErrors = {}
  if (!values.name.trim()) errors.name = ['Ingresa el nombre del cliente.']
  if (!values.phone.trim()) errors.phone = ['Ingresa el celular del cliente.']
  else if (!isChileanMobile(values.phone))
    errors.phone = ['El celular no es válido. Escribe un celular chileno, por ejemplo 9 1234 5678.']
  if (!values.address.trim()) errors.address = ['Ingresa la dirección de entrega habitual.']
  if (!values.commune) errors.commune = ['Elige la comuna.']
  for (const prefix of ['weekday', 'weekend'] as const) {
    const from = values[`${prefix}_from`]
    const to = values[`${prefix}_to`]
    if (Boolean(from) !== Boolean(to)) errors[from ? `${prefix}_to` : `${prefix}_from`] = [INCOMPLETE_WINDOW]
    else if (from && to && from >= to) errors[`${prefix}_to`] = [INVALID_WINDOW]
  }
  return errors
}

const time = (value: string | null) => (value ? value.slice(0, 5) : '')

const accepts = (customer?: Customer) => customer?.shipment_notices.status === 'GRANTED'

function toValues(customer?: Customer): Values {
  return {
    name: customer?.name ?? '',
    phone: customer?.phone ?? '',
    address: customer?.address ?? '',
    commune: customer?.commune ?? '',
    weekday_from: time(customer?.weekday_from ?? null),
    weekday_to: time(customer?.weekday_to ?? null),
    weekend_from: time(customer?.weekend_from ?? null),
    weekend_to: time(customer?.weekend_to ?? null),
    location: null,
    accepts_shipment_notices: accepts(customer),
  }
}

function toInput(values: Values, customer?: Customer): CustomerInput {
  const orNull = (value: string) => value || null
  const decision = currentDecision(values.location, values.address, values.commune)
  return {
    ...(decision ? locationInput(decision) : {}),
    name: values.name.trim(),
    phone: values.phone.trim(),
    address: values.address.trim(),
    commune: values.commune as Commune,
    weekday_from: orNull(values.weekday_from),
    weekday_to: orNull(values.weekday_to),
    weekend_from: orNull(values.weekend_from),
    weekend_to: orNull(values.weekend_to),
    // Solo si cambió: el cliente pudo responder por WhatsApp con la ficha abierta.
    ...(values.accepts_shipment_notices !== accepts(customer)
      ? { accepts_shipment_notices: values.accepts_shipment_notices }
      : {}),
  }
}

const SOURCES: Record<ShipmentNotices['source'], string> = {
  ADMIN: 'desde esta ficha',
  WHATSAPP_BUTTON: 'desde WhatsApp',
  WHATSAPP_SETTINGS: 'desde los ajustes de WhatsApp',
  WHATSAPP_FORM: 'al hacer un pedido por WhatsApp',
  '': '',
}

/** Estado del consentimiento, con su fecha y su medio. */
function noticesHint(notices?: ShipmentNotices): string {
  if (!notices?.changed_at || notices.status === 'UNSET')
    return 'Márcala solo si el cliente te dijo que quiere saber por WhatsApp cuando llega un cargamento.'
  const when = `el ${formatDateTime(notices.changed_at).replace(/,.*$/, '')} ${SOURCES[notices.source]}`
  return notices.status === 'GRANTED'
    ? `Aceptó ${when}.`
    : `Se dio de baja ${when}. Vuelve a marcarla solo si te lo pidió.`
}

export function CustomerFormPage() {
  const { id } = useParams()
  if (id) return <EditCustomerPage key={id} id={id} />
  return (
    <div className={listStyles.page}>
      <PageHeader title="Registrar cliente" back={{ to: '/clientes', label: 'Clientes' }} />
      <CustomerForm />
    </div>
  )
}

function EditCustomerPage({ id }: { id: string }) {
  const load = useCallback(() => getCustomer(id), [id])
  const customer = useResource(load, id)
  const data = customer.data
  return (
    <div className={listStyles.page}>
      <PageHeader
        title={
          <>
            {data?.name ?? 'Cliente'}
            {data && !data.is_active && <Tag>Desactivado</Tag>}
            {data?.needs_review && (
              <Tag tone="info" icon={ClipboardText}>
                Por revisar
              </Tag>
            )}
            {data?.location_status === 'PENDING' && (
              <Tag tone="warning" icon={MapPin}>
                Ubicación pendiente
              </Tag>
            )}
          </>
        }
        back={{ to: '/clientes', label: 'Clientes' }}
      />
      <Flash resetKey={customer.data} />
      <LoadState resource={customer}>
        {(loaded) => (
          <>
            <ReviewNotice customer={loaded} onReviewed={customer.setData} />
            <div className={styles.layout}>
              <CustomerForm key={loaded.updated_at} customer={loaded} />
              <aside className={styles.side} aria-label="Pedidos y estado del cliente">
                <RecentOrders customer={loaded} />
                <CustomerStatus customer={loaded} onChange={customer.setData} />
              </aside>
            </div>
          </>
        )}
      </LoadState>
    </div>
  )
}

/** Un cliente que se registró desde WhatsApp queda marcado hasta que el administrador revisa sus datos. */
function ReviewNotice({ customer, onReviewed }: { customer: Customer; onReviewed: (customer: Customer) => void }) {
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [problem, setProblem] = useState('')
  const result = useRef<HTMLParagraphElement>(null)

  const review = async () => {
    setBusy(true)
    setProblem('')
    try {
      await updateCustomer(customer.id, { needs_review: false })
      // Solo cambia la marca: lo que se esté escribiendo en el formulario se conserva.
      onReviewed({ ...customer, needs_review: false })
      setDone(true)
      // El botón desaparece: el foco pasa al resultado.
      requestAnimationFrame(() => result.current?.focus())
    } catch (failure) {
      setProblem(failure instanceof ApiError ? failure.message : 'No se pudo conectar con el servidor. Inténtalo de nuevo.')
    } finally {
      setBusy(false)
    }
  }

  if (done)
    return (
      <p ref={result} tabIndex={-1} role="status" className={styles.muted}>
        {customer.name} quedó como revisado.
      </p>
    )
  if (!customer.needs_review) return null
  return (
    <section className={styles.section} aria-labelledby="customer-review">
      <h2 id="customer-review" className={styles.sectionTitle}>
        Se registró por WhatsApp
      </h2>
      <p>Revisa sus datos. Si corriges algo, guarda también los cambios.</p>
      {problem && (
        <p role="alert" className={formStyles.error}>
          {problem}
        </p>
      )}
      <div className={formStyles.actions}>
        <Button variant="secondary" busy={busy} busyLabel="Guardando…" onClick={review}>
          <CheckCircle aria-hidden="true" />
          Marcar como revisado
        </Button>
      </div>
    </section>
  )
}

function CustomerForm({ customer }: { customer?: Customer }) {
  const navigate = useNavigate()
  const validateForm = useMemo(() => makeValidate(customer), [customer])
  const form = useForm<Values>(() => toValues(customer), validateForm)
  const [saving, setSaving] = useState(false)
  const [duplicate, setDuplicate] = useState<DuplicateOf | null>(null)
  const [reactivating, setReactivating] = useState(false)
  const { values, setValue, blur, error } = form

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    setDuplicate(null)
    if (!form.check()) return
    setSaving(true)
    try {
      if (customer) {
        const saved = await updateCustomer(customer.id, toInput(values, customer))
        navigate('/clientes', flash(`Se guardaron los cambios de ${saved.name}.`))
      } else {
        const saved = await createCustomer(toInput(values))
        navigate('/clientes', flash(`${saved.name} quedó registrado.`))
      }
    } catch (failure) {
      setSaving(false)
      if (failure instanceof ApiError) {
        const body = failure.body as { duplicate_of?: DuplicateOf } | null
        setDuplicate(body?.duplicate_of ?? null)
        const { location_token: locationErrors, ...fieldErrors } = failure.fieldErrors
        if (locationErrors) fieldErrors.location = locationErrors
        form.setServerErrors(Object.keys(fieldErrors).length ? fieldErrors : { [FORM_ERRORS]: [failure.message] })
      } else {
        form.setServerErrors({ [FORM_ERRORS]: ['No se pudo conectar con el servidor. Inténtalo de nuevo.'] })
      }
    }
  }

  const reactivate = async (target: DuplicateOf) => {
    setReactivating(true)
    try {
      await updateCustomer(target.id, { is_active: true })
      navigate(`/clientes/${target.id}`, flash(`${target.name} quedó activo de nuevo.`))
    } catch {
      setReactivating(false)
      form.setServerErrors({ [FORM_ERRORS]: [`No se pudo reactivar a ${target.name}. Inténtalo de nuevo.`] })
    }
  }

  const text = (name: 'name' | 'address', label: string, autoComplete = 'off') => (
    <Field id={fieldId(name)} name={name} label={label} required error={error(name)}>
      {(control) => (
        <input
          {...control}
          type="text"
          autoComplete={autoComplete}
          value={values[name]}
          onChange={(event) => setValue(name, event.target.value)}
          onBlur={() => blur(name)}
        />
      )}
    </Field>
  )

  const timeField = (name: `${'weekday' | 'weekend'}_${'from' | 'to'}`, label: string, related: string[]) => (
    <Field id={fieldId(name)} name={name} label={label} error={error(name)}>
      {(control) => (
        <input
          {...control}
          type="time"
          step={900}
          value={values[name]}
          onChange={(event) => setValue(name, event.target.value)}
          onBlur={() => blur(name, related)}
        />
      )}
    </Field>
  )

  const windowGroup = (prefix: 'weekday' | 'weekend', legend: string, hint: string) => (
    <fieldset className={styles.group} aria-describedby={`${prefix}-hint`}>
      <legend className={styles.groupLegend}>{legend}</legend>
      <p id={`${prefix}-hint`} className={formStyles.hint}>
        {hint}
      </p>
      <div className={formStyles.pair}>
        {timeField(`${prefix}_from`, 'Desde', [`${prefix}_to`])}
        {timeField(`${prefix}_to`, 'Hasta', [`${prefix}_from`])}
      </div>
    </fieldset>
  )

  const communeError = error('commune')

  return (
    <form className={formStyles.form} noValidate onSubmit={onSubmit} aria-label={customer ? 'Datos del cliente' : 'Registrar cliente'}>
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, FIELDS, fieldId)} />
      <RequiredNote />

      <fieldset className={formStyles.fieldset}>
        <legend className={formStyles.legend}>Datos del cliente</legend>
        {text('name', 'Nombre')}
        <Field
          id={fieldId('phone')}
          name="phone"
          label="Celular"
          required
          hint="Con o sin +56, por ejemplo 9 1234 5678."
          error={error('phone')}
        >
          {(control) => (
            <input
              {...control}
              type="tel"
              autoComplete="off"
              value={values.phone}
              onChange={(event) => {
                setDuplicate(null)
                setValue('phone', event.target.value)
              }}
              onBlur={() => blur('phone')}
            />
          )}
        </Field>
        {duplicate && (
          <div className={styles.duplicate}>
            {duplicate.is_active ? (
              <Link to={`/clientes/${duplicate.id}`}>Ver la ficha de {duplicate.name}</Link>
            ) : (
              <>
                <p className={styles.muted}>{duplicate.name} está desactivado. Puedes reactivarlo en lugar de registrarlo de nuevo.</p>
                <Button variant="secondary" busy={reactivating} busyLabel="Reactivando…" onClick={() => reactivate(duplicate)}>
                  <UserCheck aria-hidden="true" />
                  Reactivar a {duplicate.name}
                </Button>
              </>
            )}
          </div>
        )}
      </fieldset>

      <fieldset className={formStyles.fieldset}>
        <legend className={formStyles.legend}>Entrega habitual</legend>
        {text('address', 'Dirección', 'street-address')}
        <fieldset
          className={styles.group}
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
                  required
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
        <AddressPreview
          id={fieldId('location')}
          addressInputId={fieldId('address')}
          address={values.address}
          commune={values.commune}
          decision={values.location}
          onDecision={(decision) => setValue('location', decision)}
          required={needsLocation(values, customer)}
          saved={customer}
          error={error('location')}
        />
      </fieldset>

      <fieldset className={formStyles.fieldset}>
        <legend className={formStyles.legend}>Horario habitual (opcional)</legend>
        {windowGroup('weekday', 'Días laborales', 'De lunes a viernes. Se sugiere al elegir la fecha de un pedido.')}
        {windowGroup('weekend', 'Fin de semana', 'Sábado y domingo.')}
      </fieldset>

      <fieldset className={formStyles.fieldset}>
        <legend className={formStyles.legend}>Avisos por WhatsApp</legend>
        <div className={formStyles.field}>
          <label className={formStyles.checkbox}>
            <input
              type="checkbox"
              aria-describedby={`${fieldId('notices')}-hint`}
              checked={values.accepts_shipment_notices}
              onChange={(event) => setValue('accepts_shipment_notices', event.target.checked)}
            />
            Acepta avisos de cargamento
          </label>
          <p id={`${fieldId('notices')}-hint`} className={formStyles.hint}>
            {noticesHint(customer?.shipment_notices)} Los avisos de sus pedidos le llegan igual.
          </p>
        </div>
      </fieldset>

      <div className={formStyles.actions}>
        <Button type="submit" busy={saving} busyLabel="Guardando…">
          <FloppyDisk aria-hidden="true" />
          {customer ? 'Guardar cambios' : 'Registrar cliente'}
        </Button>
        <ButtonLink to="/clientes" variant="ghost">
          Cancelar
        </ButtonLink>
      </div>
    </form>
  )
}

function RecentOrders({ customer }: { customer: Customer }) {
  const load = useCallback(() => listOrders({ customer: customer.id }), [customer.id])
  const orders = useResource(load, String(customer.id))
  return (
    <section className={styles.section} aria-labelledby="recent-orders">
      <h2 id="recent-orders" className={styles.sectionTitle}>
        Pedidos recientes
      </h2>
      <LoadState resource={orders}>
        {(list) =>
          list.length === 0 ? (
            <p className={styles.muted}>Este cliente aún no tiene pedidos.</p>
          ) : (
            <ul className={styles.orders}>
              {list.slice(0, 5).map((order) => (
                <li key={order.id}>
                  <Link to={`/pedidos/${order.id}`} className={styles.orderLink}>
                    <span className={styles.orderTop}>
                      <span>Pedido #{order.id}</span>
                      <span>{formatCLP(order.total)}</span>
                    </span>
                    <span className={listStyles.meta}>
                      <StatusBadge status={order.status} />
                      <span>{order.delivery_date ? formatShortDate(order.delivery_date) : 'Sin fecha de entrega'}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )
        }
      </LoadState>
      {customer.is_active && (
        <ButtonLink to={`/pedidos/nuevo?cliente=${customer.id}`} variant="secondary">
          <Plus weight="bold" aria-hidden="true" />
          Registrar pedido
        </ButtonLink>
      )}
    </section>
  )
}

type Pending = 'deactivate' | 'delete' | 'has-orders' | null

function CustomerStatus({ customer, onChange }: { customer: Customer; onChange: (customer: Customer) => void }) {
  const navigate = useNavigate()
  const [pending, setPending] = useState<Pending>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  const setActive = async (isActive: boolean) => {
    setPending(null)
    setBusy(true)
    setMessage('')
    try {
      onChange(await updateCustomer(customer.id, { is_active: isActive }))
      setMessage(isActive ? 'El cliente quedó activo.' : 'El cliente quedó desactivado: ya no se ofrece al registrar pedidos.')
    } catch (failure) {
      setMessage(failure instanceof ApiError ? failure.message : 'No se pudo conectar con el servidor.')
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    setPending(null)
    setBusy(true)
    setMessage('')
    try {
      await deleteCustomer(customer.id)
      navigate('/clientes', flash(`${customer.name} se eliminó.`))
    } catch (failure) {
      setBusy(false)
      if (failure instanceof ApiError && failure.status === 409) setPending('has-orders')
      else setMessage(failure instanceof ApiError ? failure.message : 'No se pudo conectar con el servidor.')
    }
  }

  return (
    <section className={styles.section} aria-labelledby="customer-status">
      <h2 id="customer-status" className={styles.sectionTitle}>
        Estado del cliente
      </h2>
      <p className={styles.muted}>
        {customer.is_active
          ? 'Un cliente con pedidos no se elimina: se desactiva y deja de ofrecerse al registrar pedidos.'
          : 'Está desactivado: no se ofrece al registrar pedidos, pero sus pedidos se conservan.'}
      </p>
      <p role="status" className={styles.muted}>
        {message}
      </p>
      <div className={formStyles.actions}>
        {customer.is_active ? (
          <Button variant="secondary" busy={busy} onClick={() => setPending('deactivate')}>
            <Prohibit aria-hidden="true" />
            Desactivar cliente
          </Button>
        ) : (
          <Button variant="secondary" busy={busy} onClick={() => setActive(true)}>
            <UserCheck aria-hidden="true" />
            Reactivar cliente
          </Button>
        )}
        <Button variant="danger" busy={busy} onClick={() => setPending('delete')}>
          <Trash aria-hidden="true" />
          Eliminar cliente
        </Button>
      </div>

      <ConfirmDialog
        open={pending === 'deactivate'}
        title={`¿Desactivar a ${customer.name}?`}
        confirmLabel="Desactivar cliente"
        onConfirm={() => setActive(false)}
        onCancel={() => setPending(null)}
      >
        <p>Dejará de ofrecerse al registrar pedidos. Sus pedidos se conservan y puedes reactivarlo cuando quieras.</p>
      </ConfirmDialog>
      <ConfirmDialog
        open={pending === 'delete'}
        tone="danger"
        title={`¿Eliminar a ${customer.name}?`}
        confirmLabel="Eliminar cliente"
        cancelLabel="No eliminar"
        onConfirm={remove}
        onCancel={() => setPending(null)}
      >
        <p>Esta acción no se puede deshacer. Solo se puede eliminar un cliente sin pedidos.</p>
      </ConfirmDialog>
      <ConfirmDialog
        open={pending === 'has-orders'}
        title="Este cliente tiene pedidos"
        confirmLabel="Desactivar cliente"
        onConfirm={() => setActive(false)}
        onCancel={() => setPending(null)}
      >
        <p>No se puede eliminar porque tiene pedidos registrados. Puedes desactivarlo para que no se ofrezca en pedidos nuevos.</p>
      </ConfirmDialog>
    </section>
  )
}
