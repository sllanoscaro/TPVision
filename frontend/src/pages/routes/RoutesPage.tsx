import { CalendarPlus, GearSix, MapTrifold } from '@phosphor-icons/react'
import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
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
import { ApiError, FORM_ERRORS } from '../../lib/api'
import type { FieldErrors } from '../../lib/api'
import { DispatchConflict, generateRoute, getDispatchSettings, listRoutes, missingSetup } from '../../lib/dispatch'
import type { RouteSummary } from '../../lib/dispatch'
import { flash } from '../../lib/flash'
import { formatCLP, formatInteger, formatLongDate, formatShortDate, toISODate } from '../../lib/format'
import { summaryItems, useForm } from '../../lib/useForm'
import { useResource } from '../../lib/useResource'
import listStyles from '../List.module.css'
import styles from './Routes.module.css'
import { costText, differenceText, kmText, stopsText } from './routeFormat'
import { RouteStatusBadge } from './routeText'

const today = () => toISODate(new Date())
const tomorrow = () => {
  const date = new Date()
  date.setDate(date.getDate() + 1)
  return toISODate(date)
}

const MISSING_TEXT = { origin: 'la dirección de origen', diesel_price: 'el precio del diésel' }

/** `/rutas`: la ruta de hoy, generar la de una fecha y la lista de rutas. */
export function RoutesPage() {
  const load = useCallback(() => Promise.all([listRoutes(), getDispatchSettings()]), [])
  const data = useResource(load)
  const [generating, setGenerating] = useState<string | null>(null)

  return (
    <div className={listStyles.page}>
      <PageHeader
        title="Rutas"
        actions={
          <>
            <ButtonLink to="/rutas/configuracion" variant="secondary">
              <GearSix aria-hidden="true" />
              Configuración
            </ButtonLink>
            {data.data && missingSetup(data.data[1]).length === 0 && (
              <Button onClick={() => setGenerating(tomorrow())}>
                <CalendarPlus aria-hidden="true" />
                Generar ruta
              </Button>
            )}
          </>
        }
      />
      <Flash />

      <LoadState resource={data}>
        {([routes, settings]) => {
          const missing = missingSetup(settings)
          const day = today()
          const todays = routes.find((route) => route.date === day)
          const upcoming = routes.filter((route) => route.date > day).sort((a, b) => a.date.localeCompare(b.date))
          const past = routes.filter((route) => route.date < day).sort((a, b) => b.date.localeCompare(a.date))
          return (
            <>
              {missing.length > 0 ? (
                <EmptyState
                  icon={MapTrifold}
                  title="Configura las rutas para empezar"
                  action={
                    <ButtonLink to="/rutas/configuracion">
                      <GearSix aria-hidden="true" />
                      Ir a la configuración
                    </ButtonLink>
                  }
                >
                  Para generar rutas y estimar su costo falta {missing.map((key) => MISSING_TEXT[key]).join(' y ')}.
                </EmptyState>
              ) : (
                <TodayCard route={todays} day={day} onGenerate={() => setGenerating(day)} />
              )}
              {missing.length > 0 && todays && <TodayCard route={todays} day={day} />}
              {upcoming.length > 0 && <RouteTable title="Próximas rutas" routes={upcoming} />}
              {past.length > 0 && <RouteTable title="Rutas anteriores" routes={past} />}
            </>
          )
        }}
      </LoadState>

      <Dialog open={generating !== null} title="Generar ruta" onClose={() => setGenerating(null)}>
        {generating && <GenerateForm initial={generating} onCancel={() => setGenerating(null)} />}
      </Dialog>
    </div>
  )
}

function TodayCard({ route, day, onGenerate }: { route?: RouteSummary; day: string; onGenerate?: () => void }) {
  return (
    <section className={styles.block} aria-labelledby="today-title">
      <h2 id="today-title" className={styles.blockTitle}>
        Hoy, {formatShortDate(day)}
      </h2>
      {route ? (
        <Link to={`/rutas/${route.date}`} className={`${listStyles.card} ${styles.todayLink}`}>
          <span className={listStyles.cardTop}>
            <span className={listStyles.cardTitle}>
              Ruta de hoy{route.vehicle ? ` · ${route.vehicle.name}` : ''}
            </span>
            <RouteStatusBadge status={route.status} />
          </span>
          <span className={listStyles.meta}>
            <span>{stopsText(route.stop_count)}</span>
            {route.status === 'IN_PROGRESS' && <span>{formatInteger(route.pending_count)} pendientes</span>}
            <span>{kmText(route)}</span>
          </span>
        </Link>
      ) : (
        <div className={styles.todayEmpty}>
          <p className={styles.muted}>Hoy no hay ruta.</p>
          {onGenerate && (
            <Button variant="secondary" onClick={onGenerate}>
              <CalendarPlus aria-hidden="true" />
              Generar la ruta de hoy
            </Button>
          )}
        </div>
      )}
    </section>
  )
}

/** Tarjetas en el teléfono; tabla con cifras tabulares desde 768 px. */
function RouteTable({ title, routes }: { title: string; routes: RouteSummary[] }) {
  const id = title === 'Próximas rutas' ? 'upcoming-title' : 'past-title'
  return (
    <section className={styles.listSection} aria-labelledby={id}>
      <h2 id={id} className={styles.blockTitle}>
        {title}
      </h2>
      <table className={styles.table}>
        <caption className="visually-hidden">{title}</caption>
        <thead>
          <tr>
            <th scope="col">Fecha</th>
            <th scope="col">Estado</th>
            <th scope="col">Vehículo</th>
            <th scope="col" className={styles.end}>
              Paradas
            </th>
            <th scope="col" className={styles.end}>
              Km
            </th>
            <th scope="col" className={styles.end}>
              Costo
            </th>
            <th scope="col" className={styles.end}>
              Cobrado
            </th>
            <th scope="col" className={styles.end}>
              Diferencia
            </th>
          </tr>
        </thead>
        <tbody>
          {routes.map((route) => (
            <tr key={route.date} className={styles.row}>
              <td className={styles.date}>
                <Link to={`/rutas/${route.date}`} className={styles.link}>
                  {formatShortDate(route.date)}
                </Link>
              </td>
              <td className={styles.status}>
                <RouteStatusBadge status={route.status} />
              </td>
              <td className={styles.vehicle}>{route.vehicle?.name ?? 'Sin vehículo'}</td>
              <td className={`${styles.stopCount} ${styles.end}`}>{stopsText(route.stop_count)}</td>
              <td className={`${styles.km} ${styles.end}`}>{kmText(route)}</td>
              <td className={`${styles.money} ${styles.end}`} data-label="Costo">
                {costText(route)}
              </td>
              <td className={`${styles.money} ${styles.end}`} data-label="Cobrado">
                {formatCLP(route.collected)}
              </td>
              <td className={`${styles.money} ${styles.end}`} data-label="Diferencia">
                <span className={route.difference !== null && route.difference < 0 ? styles.negative : undefined}>
                  {differenceText(route.difference)}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

type GenerateValues = { date: string }

function validateDate(values: GenerateValues): FieldErrors {
  return values.date ? {} : { date: ['Elige la fecha de la ruta.'] }
}

function GenerateForm({ initial, onCancel }: { initial: string; onCancel: () => void }) {
  const navigate = useNavigate()
  const form = useForm<GenerateValues>({ date: initial }, validateDate)
  const { values, setValue, error } = form
  const [saving, setSaving] = useState(false)
  const [needsSetup, setNeedsSetup] = useState(false)

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    setNeedsSetup(false)
    if (!form.check()) return
    setSaving(true)
    try {
      const route = await generateRoute(values.date)
      navigate(
        `/rutas/${route.date}`,
        flash(`Se generó la ruta del ${formatLongDate(route.date)} con ${stopsText(route.stops.length)}.`),
      )
    } catch (failure) {
      // La fecha ya tiene ruta: no se crea otra y se abre la existente.
      if (failure instanceof DispatchConflict && failure.code === 'route_exists') {
        const date = failure.date ?? values.date
        navigate(`/rutas/${date}`, flash(`Ya existía la ruta del ${formatLongDate(date)}: se abrió esa en vez de generar otra.`))
        return
      }
      setSaving(false)
      if (failure instanceof DispatchConflict) {
        if (failure.code === 'origin_required') setNeedsSetup(true)
        form.setServerErrors({ date: [failure.message] })
      } else {
        form.setServerErrors({
          [FORM_ERRORS]: [failure instanceof ApiError ? failure.message : 'No se pudo conectar con el servidor. Inténtalo de nuevo.'],
        })
      }
    }
  }

  return (
    <form className={formStyles.form} noValidate onSubmit={onSubmit} aria-label="Generar ruta">
      <ErrorSummary ref={form.summaryRef} items={summaryItems(form.summaryErrors, ['date'], () => 'route-date')} />
      <Field
        id="route-date"
        name="date"
        label="Fecha de la ruta"
        required
        hint="Toma los pedidos Confirmados para esa fecha y los ordena por franja y cercanía."
        error={error('date')}
      >
        {(control) => (
          <input
            {...control}
            type="date"
            data-autofocus
            value={values.date}
            onChange={(event) => setValue('date', event.target.value)}
          />
        )}
      </Field>
      {needsSetup && (
        <ButtonLink to="/rutas/configuracion" variant="secondary">
          <GearSix aria-hidden="true" />
          Ir a la configuración
        </ButtonLink>
      )}
      <div className={formStyles.actions}>
        <Button type="submit" busy={saving} busyLabel="Generando…">
          <CalendarPlus aria-hidden="true" />
          Generar ruta
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </form>
  )
}
