import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Button } from '../../components/Button'
import { CommuneField } from '../../components/CommuneField'
import { ErrorSummary } from '../../components/ErrorSummary'
import { Field, RequiredNote } from '../../components/Field'
import formStyles from '../../components/Form.module.css'
import { RadioField } from '../../components/RadioField'
import type { FieldErrors } from '../../lib/api'
import type { Commune } from '../../lib/customers'
import { bagsText, formatCLP, formatDate } from '../../lib/format'
import { submitOrder } from '../../lib/publicOrder'
import type { LinkState, PublicForm, PublicProduct } from '../../lib/publicOrder'
import { summaryItems, useForm } from '../../lib/useForm'
import styles from './PublicOrder.module.css'

const MAX_BAGS = 999
const QUANTITIES = 'quantities'
const OFFLINE = 'No se pudo enviar. Revisa tu conexión y toca «Reintentar». No se borró nada de lo que escribiste.'

// Las bolsas usan la misma clave que sus errores en el backend: "quantities.3".
type BagsKey = `quantities.${number}`
type Values = {
  date: string
  window: string
  name: string
  address: string
  commune: Commune | ''
  notices: boolean
  [bags: BagsKey]: string
}

const bagsKey = (product: PublicProduct): BagsKey => `quantities.${product.id}`
const fieldId = (name: string) => `pedido-${name.replace('.', '-')}`

/** Bolsas escritas: 0 si está vacío, null si no es un número válido. */
function parseBags(text: string): number | null {
  const clean = text.trim()
  if (!clean) return 0
  if (!/^\d{1,6}$/.test(clean)) return null
  return Number(clean) <= MAX_BAGS ? Number(clean) : null
}

function initialValues(form: PublicForm): Values {
  const values: Values = { date: form.date, window: form.window, name: '', address: '', commune: '', notices: false }
  for (const product of form.products) values[bagsKey(product)] = product.quantity ? String(product.quantity) : ''
  return values
}

function validate(form: PublicForm, values: Values): FieldErrors {
  const errors: FieldErrors = {}
  const bags = form.products.map((product) => parseBags(values[bagsKey(product)]))
  form.products.forEach((product, index) => {
    if (bags[index] === null) errors[bagsKey(product)] = [`Escribe un número entero, hasta ${MAX_BAGS} bolsas.`]
  })
  if (bags.every((count) => count === 0)) errors[QUANTITIES] = ['Indica cuántas bolsas quieres de al menos un producto.']
  if (!values.date) errors.date = ['Elige una fecha de entrega.']
  else if (values.date < form.first_date || values.date > form.last_date) {
    errors.date = [`Elige una fecha entre el ${formatDate(form.first_date)} y el ${formatDate(form.last_date)}.`]
  }
  if (!values.window) errors.window = ['Elige un horario de entrega.']
  if (form.new_customer) {
    if (!values.name.trim()) errors.name = ['Escribe tu nombre.']
    if (!values.address.trim()) errors.address = ['Escribe tu dirección, con calle y número.']
    if (!values.commune) errors.commune = ['Elige tu comuna.']
  }
  return errors
}

export function PublicOrderForm({
  token,
  form,
  onState,
}: {
  token: string
  form: PublicForm
  onState: (state: LinkState) => void
}) {
  const check = useCallback((values: Values) => validate(form, values), [form])
  const { values, setValue, summaryErrors, error, blur, check: isValid, setServerErrors, summaryRef } = useForm<Values>(
    () => initialValues(form),
    check,
  )
  const [sending, setSending] = useState(false)
  const [offline, setOffline] = useState(false)
  const correction = form.order_id !== null

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (sending) return
    setOffline(false)
    if (!isValid()) return
    setSending(true)
    try {
      const result = await submitOrder(token, {
        quantities: Object.fromEntries(form.products.map((product) => [product.id, values[bagsKey(product)].trim()])),
        date: values.date,
        window: values.window,
        ...(form.new_customer && {
          name: values.name,
          address: values.address,
          commune: values.commune,
          notices: values.notices,
        }),
      })
      if ('errors' in result) setServerErrors(result.errors)
      else onState(result.state)
    } catch {
      setOffline(true)
    }
    setSending(false)
  }

  const bags = form.products.map((product) => ({ product, count: parseBags(values[bagsKey(product)]) ?? 0 }))
  const ordered = bags.filter(({ count }) => count > 0)
  const products = ordered.reduce((sum, { product, count }) => sum + product.unit_price * count, 0)
  // Ese error es de todos los productos: se va al escribir bolsas en cualquiera.
  const noBags = ordered.length === 0 ? summaryErrors[QUANTITIES] : undefined
  const items = summaryItems(
    { ...summaryErrors, [QUANTITIES]: noBags ?? [] },
    [QUANTITIES, ...form.products.map(bagsKey), 'date', 'window', 'name', 'address', 'commune'],
    (name) => fieldId(name === QUANTITIES ? bagsKey(form.products[0]) : name),
  )

  return (
    <form className={formStyles.form} onSubmit={(event) => void onSubmit(event)} noValidate>
      <ErrorSummary ref={summaryRef} items={items} />
      <RequiredNote />

      <fieldset className={formStyles.fieldset}>
        <legend className={formStyles.legend}>Tu pedido</legend>
        <p className={formStyles.hint}>Escribe cuántas bolsas quieres. Deja vacío lo que no necesites.</p>
        <ul className={styles.products}>
          {form.products.map((product) => {
            const name = bagsKey(product)
            return (
              <li key={product.id}>
                <Field
                  id={fieldId(name)}
                  name={name}
                  className={styles.product}
                  label={
                    <>
                      <span className="visually-hidden">Bolsas de</span> {product.label}
                    </>
                  }
                  hint={`${formatCLP(product.unit_price)} por bolsa`}
                  error={error(name)}
                >
                  {(control) => (
                    <input
                      {...control}
                      type="text"
                      inputMode="numeric"
                      autoComplete="off"
                      enterKeyHint="next"
                      placeholder="0"
                      value={values[name]}
                      onChange={(event) => setValue(name, event.target.value)}
                      onBlur={() => blur(name)}
                    />
                  )}
                </Field>
              </li>
            )
          })}
        </ul>
        {noBags && <p className={formStyles.error}>{noBags[0]}</p>}
      </fieldset>

      <fieldset className={formStyles.fieldset}>
        <legend className={formStyles.legend}>Entrega</legend>
        <Field id={fieldId('date')} name="date" label="Fecha" required error={error('date')}>
          {(control) => (
            <input
              {...control}
              type="date"
              min={form.first_date}
              max={form.last_date}
              value={values.date}
              onChange={(event) => setValue('date', event.target.value)}
              onBlur={() => blur('date')}
            />
          )}
        </Field>
        <RadioField
          id={fieldId('window')}
          name="window"
          legend="Horario"
          options={form.windows.map((window) => ({ value: window.id, label: window.title }))}
          value={values.window}
          error={error('window')}
          onChange={(window) => setValue('window', window)}
        />
        <p className={formStyles.hint}>La entrega queda acordada cuando te confirmemos el pedido.</p>
      </fieldset>

      {form.new_customer && (
        <fieldset className={formStyles.fieldset}>
          <legend className={formStyles.legend}>Tus datos</legend>
          <Field id={fieldId('name')} name="name" label="Nombre" required error={error('name')}>
            {(control) => (
              <input
                {...control}
                type="text"
                autoComplete="name"
                enterKeyHint="next"
                maxLength={120}
                value={values.name}
                onChange={(event) => setValue('name', event.target.value)}
                onBlur={() => blur('name')}
              />
            )}
          </Field>
          <Field
            id={fieldId('address')}
            name="address"
            label="Dirección"
            required
            hint="Calle y número. Por ejemplo: Av. Alemania 0123, depto. 45"
            error={error('address')}
          >
            {(control) => (
              <input
                {...control}
                type="text"
                autoComplete="address-line1"
                enterKeyHint="done"
                maxLength={200}
                value={values.address}
                onChange={(event) => setValue('address', event.target.value)}
                onBlur={() => blur('address')}
              />
            )}
          </Field>
          <CommuneField
            id={fieldId('commune')}
            name="commune"
            value={values.commune}
            error={error('commune')}
            onChange={(commune) => setValue('commune', commune)}
          />
          <label className={formStyles.checkbox}>
            <input
              type="checkbox"
              name="notices"
              checked={values.notices}
              onChange={(event) => setValue('notices', event.target.checked)}
            />
            Quiero recibir avisos cuando llegue un cargamento
          </label>
        </fieldset>
      )}

      <section className={styles.receipt} aria-label="Total del pedido">
        <dl>
          {ordered.map(({ product, count }) => (
            <div key={product.id}>
              <dt>
                {bagsText(count)} de {product.label}
              </dt>
              <dd>{formatCLP(product.unit_price * count)}</dd>
            </div>
          ))}
          <div>
            <dt>Despacho</dt>
            <dd>{formatCLP(form.delivery_fee)}</dd>
          </div>
          {form.adjustment !== 0 && (
            <div>
              <dt>{form.adjustment < 0 ? 'Descuento' : 'Recargo'}</dt>
              <dd>{formatCLP(form.adjustment)}</dd>
            </div>
          )}
          <div className={styles.receiptTotal}>
            <dt>Total</dt>
            <dd>{ordered.length > 0 ? formatCLP(products + form.delivery_fee + form.adjustment) : '—'}</dd>
          </div>
        </dl>
        <p role="alert" className={styles.alert}>
          {offline && OFFLINE}
        </p>
        <Button type="submit" busy={sending} busyLabel="Enviando…" block>
          {offline ? 'Reintentar' : correction ? 'Guardar cambios' : 'Enviar pedido'}
        </Button>
      </section>
    </form>
  )
}
