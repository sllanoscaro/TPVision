import { CheckCircle, WarningCircle } from '@phosphor-icons/react'
import { useCallback, useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import flashStyles from '../../components/Flash.module.css'
import { LoadState } from '../../components/LoadState'
import { PageHeader } from '../../components/PageHeader'
import { ApiError } from '../../lib/api'
import { getRoute, listVehicles } from '../../lib/dispatch'
import type { RouteDetail } from '../../lib/dispatch'
import { formatShortDate } from '../../lib/format'
import { useResource } from '../../lib/useResource'
import listStyles from '../List.module.css'
import { NotFoundPage } from '../NotFoundPage'
import { ActiveRoute } from './ActiveRoute'
import { DraftRoute } from './DraftRoute'
import styles from './Routes.module.css'
import { RouteStatusBadge } from './routeText'

const SERVER_DOWN = 'No se pudo conectar con el servidor. Inténtalo de nuevo.'

/** Mensajes de las acciones de la ruta: avisos en `role="status"` y problemas en `role="alert"`. */
export type Feedback = {
  announce: (message: string) => void
  fail: (failure: unknown) => void
}

/** `/rutas/:fecha`: la ruta de un día, en Borrador, En curso o Terminada. */
export function RouteDetailPage() {
  const { fecha = '' } = useParams()
  if (!/^\d{4}-\d{2}-\d{2}$/.test(fecha)) return <NotFoundPage />
  return <RouteDetail key={fecha} date={fecha} />
}

function RouteDetail({ date }: { date: string }) {
  const load = useCallback(() => Promise.all([getRoute(date), listVehicles({ active: true })]), [date])
  const data = useResource(load, date)
  // Una sola región de estado: parte con el aviso que trae la navegación (p. ej., "Se generó la ruta…").
  const location = useLocation()
  const navigate = useNavigate()
  const incoming = (location.state as { flash?: string } | null)?.flash
  const [message, setMessage] = useState(incoming ?? '')
  const [problem, setProblem] = useState('')
  // La ruta pasó de Borrador a En curso en esta pantalla: la vista nueva recibe el foco.
  const [started, setStarted] = useState(false)
  useEffect(() => {
    // Se quita del historial para que no reaparezca al volver atrás.
    if (incoming) navigate(location.pathname, { replace: true, state: null })
  }, [incoming, navigate, location.pathname])

  const feedback: Feedback = {
    announce: (text) => {
      setProblem('')
      setMessage(text)
    },
    fail: (failure) => {
      setMessage('')
      setProblem(failure instanceof ApiError ? failure.message : SERVER_DOWN)
    },
  }

  return (
    <div className={listStyles.page}>
      <PageHeader
        title={
          <span className={styles.titleRow}>
            Ruta del {formatShortDate(date)}
            {data.data && <RouteStatusBadge status={data.data[0].status} />}
          </span>
        }
        back={{ to: '/rutas', label: 'Rutas' }}
      />
      <p className={flashStyles.flash} role="status">
        {message && (
          <>
            <CheckCircle weight="bold" aria-hidden="true" />
            <span>{message}</span>
          </>
        )}
      </p>
      <p className={styles.problem} role="alert">
        {problem && (
          <>
            <WarningCircle weight="bold" aria-hidden="true" />
            <span>{problem}</span>
          </>
        )}
      </p>

      <LoadState resource={data}>
        {([route, vehicles]) => {
          const update = (next: RouteDetail) => {
            if (route.status === 'DRAFT' && next.status !== 'DRAFT') setStarted(true)
            data.setData([next, vehicles])
          }
          return route.status === 'DRAFT' ? (
            <DraftRoute route={route} vehicles={vehicles} onChange={update} onReload={data.reload} {...feedback} />
          ) : (
            <ActiveRoute route={route} onChange={update} focusProgress={started} {...feedback} />
          )
        }}
      </LoadState>
    </div>
  )
}
