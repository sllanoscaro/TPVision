import { FloppyDisk, Trash } from '@phosphor-icons/react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Button } from '../../components/Button'
import { ConfirmDialog } from '../../components/Dialog'
import { ErrorSummary } from '../../components/ErrorSummary'
import { Field, RequiredNote } from '../../components/Field'
import formStyles from '../../components/Form.module.css'
import { ApiError, FORM_ERRORS } from '../../lib/api'
import type { FieldErrors } from '../../lib/api'
import { createVehicle, deleteVehicle, DispatchConflict, updateVehicle } from '../../lib/dispatch'
import type { Vehicle } from '../../lib/dispatch'
import { parseAmount, parseDecimal } from '../../lib/format'
import { summaryItems, useForm } from '../../lib/useForm'

type Values = { name: string; capacity_kg: string; km_per_liter: string; is_active: boolean }

const FIELDS = ['name', 'capacity_kg', 'km_per_liter']
const fieldId = (name: string) => `vehicle-${name}`

const CAPACITY_INVALID = 'La capacidad debe ser un número entero de kilogramos mayor que cero, por ejemplo 450.'
const KM_PER_LITER_INVALID = 'El rendimiento debe ser un número mayor que cero, por ejemplo 10 o 7,5.'

function validate(values: Values): FieldErrors {
  const errors: FieldErrors = {}
  if (!values.name.trim()) errors.name = ['Escribe el nombre del vehículo.']
  const capacity = parseAmount(values.capacity_kg)
  if (!values.capacity_kg.trim()) errors.capacity_kg = ['Ingresa la capacidad de carga.']
  else if (capacity === null || capacity <= 0) errors.capacity_kg = [CAPACITY_INVALID]
  const kmPerLiter = parseDecimal(values.km_per_liter)
  if (!values.km_per_liter.trim()) errors.km_per_liter = ['Ingresa el rendimiento.']
  else if (kmPerLiter === null || kmPerLiter <= 0) errors.km_per_liter = [KM_PER_LITER_INVALID]
  else if (!/^\d+([.,]\d{1,2})?$/.test(values.km_per_liter.trim()))
    errors.km_per_liter = ['Usa como máximo dos decimales en el rendimiento.']
  return errors
}

/** "10.00" → "10" · "7.50" → "7,5" */
const decimalText = (value: string) => String(Number(value)).replace('.', ',')

/** Alta y edición de un vehículo. Uno usado en rutas no se elimina: se ofrece desactivarlo. */
export function VehicleForm({
  vehicle,
  onCancel,
  onDone,
}: {
  vehicle?: Vehicle
  onCancel: () => void
  onDone: (message: string) => void
}) {
  const form = useForm<Values>(
    () => ({
      name: vehicle?.name ?? '',
      capacity_kg: vehicle ? String(vehicle.capacity_kg) : '',
      km_per_liter: vehicle ? decimalText(vehicle.km_per_liter) : '',
      is_active: vehicle?.is_active ?? true,
    }),
    validate,
  )
  const { values, setValue, blur, error } = form
  const [saving, setSaving] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [usedInRoutes, setUsedInRoutes] = useState(false)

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
    const input = {
      name: values.name.trim(),
      capacity_kg: parseAmount(values.capacity_kg) as number,
      km_per_liter: String(parseDecimal(values.km_per_liter)),
      is_active: values.is_active,
    }
    setSaving(true)
    try {
      const saved = vehicle ? await updateVehicle(vehicle.id, input) : await createVehicle(input)
      onDone(vehicle ? `Se guardaron los cambios de ${saved.name}.` : `${saved.name} quedó entre los vehículos.`)
    } catch (failure) {
      fail(failure)
    }
  }

  const remove = async () => {
    if (!vehicle) return
    setConfirmDelete(false)
    setSaving(true)
    try {
      await deleteVehicle(vehicle.id)
      onDone(`${vehicle.name} se eliminó.`)
    } catch (failure) {
      if (failure instanceof DispatchConflict && failure.code === 'vehicle_used') {
        setSaving(false)
        setUsedInRoutes(true)
      } else fail(failure)
    }
  }

  const deactivate = async () => {
    if (!vehicle) return
    setSaving(true)
    try {
      const saved = await updateVehicle(vehicle.id, { is_active: false })
      onDone(`${saved.name} quedó desactivado: ya no se ofrece para rutas nuevas.`)
    } catch (failure) {
      fail(failure)
    }
  }

  return (
    <>
      <form className={formStyles.form} noValidate onSubmit={onSubmit} aria-label="Datos del vehículo">
        <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, FIELDS, fieldId)} />
        <RequiredNote />
        <Field
          id={fieldId('name')}
          name="name"
          label="Nombre"
          required
          hint="Para reconocerlo, por ejemplo «Kia Sorento 2013 (negro)»."
          error={error('name')}
        >
          {(control) => (
            <input
              {...control}
              type="text"
              autoComplete="off"
              data-autofocus
              value={values.name}
              onChange={(event) => setValue('name', event.target.value)}
              onBlur={() => blur('name')}
            />
          )}
        </Field>
        <div className={formStyles.pair}>
          <Field id={fieldId('capacity_kg')} name="capacity_kg" label="Capacidad de carga (kg)" required error={error('capacity_kg')}>
            {(control) => (
              <input
                {...control}
                type="text"
                inputMode="numeric"
                autoComplete="off"
                value={values.capacity_kg}
                onChange={(event) => setValue('capacity_kg', event.target.value)}
                onBlur={() => blur('capacity_kg')}
              />
            )}
          </Field>
          <Field
            id={fieldId('km_per_liter')}
            name="km_per_liter"
            label="Rendimiento (km/l)"
            required
            hint={vehicle ? 'Las rutas terminadas conservan el rendimiento con que se calcularon.' : undefined}
            error={error('km_per_liter')}
          >
            {(control) => (
              <input
                {...control}
                type="text"
                inputMode="decimal"
                autoComplete="off"
                value={values.km_per_liter}
                onChange={(event) => setValue('km_per_liter', event.target.value)}
                onBlur={() => blur('km_per_liter')}
              />
            )}
          </Field>
        </div>
        {vehicle && (
          <label className={formStyles.checkbox}>
            <input type="checkbox" checked={values.is_active} onChange={(event) => setValue('is_active', event.target.checked)} />
            Vehículo activo (se ofrece para rutas nuevas)
          </label>
        )}

        {usedInRoutes && (
          <div className={formStyles.summary} role="alert">
            <p>Este vehículo se usó en rutas y no se puede eliminar. Puedes desactivarlo para que no se ofrezca en rutas nuevas.</p>
            <div className={formStyles.actions}>
              <Button variant="secondary" busy={saving} onClick={deactivate}>
                Desactivar vehículo
              </Button>
            </div>
          </div>
        )}

        <div className={formStyles.actions}>
          <Button type="submit" busy={saving} busyLabel="Guardando…">
            <FloppyDisk aria-hidden="true" />
            {vehicle ? 'Guardar cambios' : 'Agregar vehículo'}
          </Button>
          <Button variant="ghost" onClick={onCancel}>
            Cancelar
          </Button>
          {vehicle && (
            <Button variant="danger" busy={saving} onClick={() => setConfirmDelete(true)}>
              <Trash aria-hidden="true" />
              Eliminar
            </Button>
          )}
        </div>
      </form>

      {vehicle && (
        <ConfirmDialog
          open={confirmDelete}
          tone="danger"
          title={`¿Eliminar ${vehicle.name}?`}
          confirmLabel="Eliminar vehículo"
          cancelLabel="No eliminar"
          onConfirm={remove}
          onCancel={() => setConfirmDelete(false)}
        >
          <p>Esta acción no se puede deshacer. Solo se puede eliminar un vehículo que nunca se usó en una ruta.</p>
        </ConfirmDialog>
      )}
    </>
  )
}
