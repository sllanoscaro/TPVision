import { CheckCircle, FloppyDisk, Plus, Truck } from '@phosphor-icons/react'
import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { AddressPreview } from '../../components/AddressPreview'
import { currentDecision } from '../../lib/locationDecision'
import type { LocationDecision } from '../../lib/locationDecision'
import { Button } from '../../components/Button'
import { CommuneField } from '../../components/CommuneField'
import { Dialog } from '../../components/Dialog'
import { EmptyState } from '../../components/EmptyState'
import { ErrorSummary } from '../../components/ErrorSummary'
import { Field } from '../../components/Field'
import flashStyles from '../../components/Flash.module.css'
import formStyles from '../../components/Form.module.css'
import { LoadState } from '../../components/LoadState'
import { PageHeader } from '../../components/PageHeader'
import { Tag } from '../../components/StatusBadge'
import { ApiError, FORM_ERRORS } from '../../lib/api'
import type { FieldErrors } from '../../lib/api'
import type { Commune } from '../../lib/customers'
import { getDispatchSettings, listVehicles, saveDispatchSettings } from '../../lib/dispatch'
import type { DispatchSettings, Vehicle } from '../../lib/dispatch'
import { formatCLP, formatKmPerLiter, formatWeight, parseAmount } from '../../lib/format'
import type { Located } from '../../lib/geo'
import { summaryItems, useForm } from '../../lib/useForm'
import { useResource } from '../../lib/useResource'
import listStyles from '../List.module.css'
import styles from './Routes.module.css'
import { VehicleForm } from './VehicleForm'

const SERVER_DOWN = 'No se pudo conectar con el servidor. Inténtalo de nuevo.'

/** Errores del backend en el formulario; el del token se muestra en la previsualización. */
function serverErrors(failure: unknown): FieldErrors {
  if (!(failure instanceof ApiError)) return { [FORM_ERRORS]: [SERVER_DOWN] }
  if (!Object.keys(failure.fieldErrors).length) return { [FORM_ERRORS]: [failure.message] }
  const { location_token: locationErrors, ...fieldErrors } = failure.fieldErrors
  return locationErrors ? { ...fieldErrors, location: locationErrors } : fieldErrors
}

/** `/rutas/configuracion`: origen, precio del diésel y vehículos. */
export function RouteSettingsPage() {
  const load = useCallback(() => Promise.all([getDispatchSettings(), listVehicles()]), [])
  const data = useResource(load)
  const [message, setMessage] = useState('')

  const savedSettings = (settings: DispatchSettings, text: string) => {
    if (data.data) data.setData([settings, data.data[1]])
    setMessage(text)
  }

  return (
    <div className={listStyles.page}>
      <PageHeader title="Configuración de rutas" back={{ to: '/rutas', label: 'Rutas' }}>
        <p className={listStyles.count}>Desde dónde salen los despachos, cuánto cuesta el diésel y con qué vehículos se reparte.</p>
      </PageHeader>

      <p className={flashStyles.flash} role="status">
        {message && (
          <>
            <CheckCircle weight="bold" aria-hidden="true" />
            <span>{message}</span>
          </>
        )}
      </p>

      <LoadState resource={data}>
        {([settings, vehicles]) => (
          <div className={styles.settings}>
            <OriginForm
              key={[settings.origin_address, settings.origin_commune, settings.origin_latitude].join('|')}
              settings={settings}
              onSaved={(saved) => savedSettings(saved, `Se guardó el origen: ${saved.origin_formatted}.`)}
            />
            <DieselForm
              key={String(settings.diesel_price)}
              settings={settings}
              onSaved={(saved) =>
                savedSettings(
                  saved,
                  `El diésel quedó en ${formatCLP(saved.diesel_price ?? 0)} por litro. Se aplica a las rutas que no han terminado.`,
                )
              }
            />
            <Vehicles
              vehicles={vehicles}
              onChange={(text) => {
                setMessage(text)
                data.reload()
              }}
              onEdit={() => setMessage('')}
            />
          </div>
        )}
      </LoadState>
    </div>
  )
}

// --- Origen ---------------------------------------------------------------------

type OriginValues = { address: string; commune: Commune | ''; location: LocationDecision | null }

const ORIGIN_REQUIRED = 'Previsualiza y confirma la ubicación del origen antes de guardarlo.'
const originId = (name: string) => `origin-${name}`
const ORIGIN_FIELDS = ['address', 'commune', 'location']

function originChanged(values: OriginValues, settings: DispatchSettings): boolean {
  return (
    !settings.origin_located ||
    values.address.trim() !== settings.origin_address ||
    values.commune !== settings.origin_commune
  )
}

function OriginForm({ settings, onSaved }: { settings: DispatchSettings; onSaved: (settings: DispatchSettings) => void }) {
  const validate = useCallback(
    (values: OriginValues): FieldErrors => {
      const errors: FieldErrors = {}
      if (!values.address.trim()) errors.address = ['Escribe la dirección desde donde salen los despachos.']
      if (!values.commune) errors.commune = ['Elige la comuna.']
      if (
        !errors.address &&
        !errors.commune &&
        originChanged(values, settings) &&
        currentDecision(values.location, values.address, values.commune)?.kind !== 'confirmed'
      )
        errors.location = [ORIGIN_REQUIRED]
      return errors
    },
    [settings],
  )
  const form = useForm<OriginValues>(
    { address: settings.origin_address, commune: settings.origin_commune, location: null },
    validate,
  )
  const { values, setValue, blur, error } = form
  const [saving, setSaving] = useState(false)
  const saved: Located | undefined = settings.origin_located
    ? {
        latitude: settings.origin_latitude,
        longitude: settings.origin_longitude,
        formatted_address: settings.origin_formatted,
        location_status: 'LOCATED',
      }
    : undefined

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!form.check()) return
    const decision = currentDecision(values.location, values.address, values.commune)
    setSaving(true)
    try {
      onSaved(
        await saveDispatchSettings({
          origin_address: values.address.trim(),
          origin_commune: values.commune as Commune,
          ...(decision?.kind === 'confirmed' ? { location_token: decision.preview.location_token } : {}),
        }),
      )
    } catch (failure) {
      setSaving(false)
      form.setServerErrors(serverErrors(failure))
    }
  }

  return (
    <form className={`${formStyles.form} ${styles.block}`} noValidate onSubmit={onSubmit} aria-labelledby="origin-title">
      <h2 id="origin-title" className={styles.blockTitle}>
        Origen
      </h2>
      <p className={styles.muted}>
        Desde aquí sale el vehículo y aquí vuelve al terminar. Sin un origen ubicado no se pueden generar rutas.
      </p>
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, ORIGIN_FIELDS, originId)} />
      <Field id={originId('address')} name="address" label="Dirección" required error={error('address')}>
        {(control) => (
          <input
            {...control}
            type="text"
            autoComplete="street-address"
            value={values.address}
            onChange={(event) => setValue('address', event.target.value)}
            onBlur={() => blur('address')}
          />
        )}
      </Field>
      <CommuneField
        id={originId('commune')}
        name="origin_commune"
        value={values.commune}
        error={error('commune')}
        onChange={(commune) => setValue('commune', commune)}
      />
      <AddressPreview
        id={originId('location')}
        addressInputId={originId('address')}
        address={values.address}
        commune={values.commune}
        decision={values.location}
        onDecision={(decision) => setValue('location', decision)}
        required={originChanged(values, settings)}
        saved={saved}
        error={error('location')}
        allowPending={false}
      />
      <div className={formStyles.actions}>
        <Button type="submit" busy={saving} busyLabel="Guardando…">
          <FloppyDisk aria-hidden="true" />
          Guardar origen
        </Button>
      </div>
    </form>
  )
}

// --- Precio del diésel ------------------------------------------------------------

type DieselValues = { diesel_price: string }

function validateDiesel(values: DieselValues): FieldErrors {
  const price = parseAmount(values.diesel_price)
  if (!values.diesel_price.trim()) return { diesel_price: ['Ingresa el precio del litro de diésel.'] }
  if (price === null || price <= 0)
    return { diesel_price: ['El precio debe ser un número entero de pesos mayor que cero, por ejemplo 1.100.'] }
  return {}
}

function DieselForm({ settings, onSaved }: { settings: DispatchSettings; onSaved: (settings: DispatchSettings) => void }) {
  const form = useForm<DieselValues>(
    { diesel_price: settings.diesel_price === null ? '' : String(settings.diesel_price) },
    validateDiesel,
  )
  const { values, setValue, blur, error } = form
  const [saving, setSaving] = useState(false)

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!form.check()) return
    setSaving(true)
    try {
      onSaved(await saveDispatchSettings({ diesel_price: parseAmount(values.diesel_price) as number }))
    } catch (failure) {
      setSaving(false)
      form.setServerErrors(serverErrors(failure))
    }
  }

  return (
    <form className={`${formStyles.form} ${styles.block}`} noValidate onSubmit={onSubmit} aria-labelledby="diesel-title">
      <h2 id="diesel-title" className={styles.blockTitle}>
        Precio del diésel
      </h2>
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, ['diesel_price'], (name) => `settings-${name}`)} />
      <Field
        id="settings-diesel_price"
        name="diesel_price"
        label="Precio por litro ($)"
        required
        hint="Común a todos los vehículos. Un cambio se aplica a las rutas que no han terminado."
        error={error('diesel_price')}
      >
        {(control) => (
          <input
            {...control}
            type="text"
            inputMode="numeric"
            autoComplete="off"
            value={values.diesel_price}
            onChange={(event) => setValue('diesel_price', event.target.value)}
            onBlur={() => blur('diesel_price')}
          />
        )}
      </Field>
      <div className={formStyles.actions}>
        <Button type="submit" busy={saving} busyLabel="Guardando…">
          <FloppyDisk aria-hidden="true" />
          Guardar precio
        </Button>
      </div>
    </form>
  )
}

// --- Vehículos ----------------------------------------------------------------------

type Editing = 'new' | Vehicle | null

function Vehicles({
  vehicles,
  onChange,
  onEdit,
}: {
  vehicles: Vehicle[]
  onChange: (message: string) => void
  onEdit: () => void
}) {
  const [editing, setEditing] = useState<Editing>(null)
  const open = (target: Editing) => {
    onEdit()
    setEditing(target)
  }
  const add = (
    <Button variant="secondary" onClick={() => open('new')}>
      <Plus weight="bold" aria-hidden="true" />
      Agregar vehículo
    </Button>
  )

  return (
    <section className={styles.block} aria-labelledby="vehicles-title">
      <div className={styles.blockHeader}>
        <h2 id="vehicles-title" className={styles.blockTitle}>
          Vehículos
        </h2>
        {vehicles.length > 0 && add}
      </div>
      {vehicles.length === 0 ? (
        <EmptyState icon={Truck} title="Aún no hay vehículos" action={add}>
          Agrega los vehículos de reparto con su capacidad y rendimiento para elegir el de cada ruta y estimar su costo.
        </EmptyState>
      ) : (
        <ul className={listStyles.list} aria-label="Vehículos">
          {vehicles.map((vehicle) => (
            <li key={vehicle.id}>
              <button
                type="button"
                className={[listStyles.card, listStyles.cardButton, !vehicle.is_active && listStyles.inactive]
                  .filter(Boolean)
                  .join(' ')}
                onClick={() => open(vehicle)}
              >
                <span className={listStyles.cardTop}>
                  <span className={listStyles.cardTitle}>{vehicle.name}</span>
                  {vehicle.is_active ? <Tag tone="success">Activo</Tag> : <Tag>Desactivado</Tag>}
                </span>
                <span className={listStyles.meta}>
                  <span>Capacidad {formatWeight(vehicle.capacity_kg)}</span>
                  <span>Rendimiento {formatKmPerLiter(vehicle.km_per_liter)}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <Dialog
        open={editing !== null}
        title={editing === 'new' || editing === null ? 'Agregar vehículo' : `Editar ${editing.name}`}
        onClose={() => setEditing(null)}
      >
        <VehicleForm
          key={editing === 'new' || editing === null ? 'new' : editing.id}
          vehicle={editing === 'new' || editing === null ? undefined : editing}
          onCancel={() => setEditing(null)}
          onDone={(text) => {
            setEditing(null)
            onChange(text)
          }}
        />
      </Dialog>
    </section>
  )
}
