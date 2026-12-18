import { CheckCircle } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import styles from './Flash.module.css'

/**
 * Mensaje breve de éxito tras guardar (llega en el estado de la navegación,
 * ver lib/flash). Se quita del historial para que no reaparezca al volver atrás.
 *
 * `resetKey`: datos de la pantalla. Si cambian por una acción posterior (por
 * ejemplo, otro cambio de estado), el mensaje anterior ya no aplica y se quita.
 */
export function Flash({ resetKey }: { resetKey?: unknown }) {
  const location = useLocation()
  const navigate = useNavigate()
  const incoming = (location.state as { flash?: string } | null)?.flash
  const [message, setMessage] = useState(incoming)
  if (incoming && incoming !== message) setMessage(incoming)
  const [seenKey, setSeenKey] = useState(resetKey)
  if (resetKey !== seenKey) {
    setSeenKey(resetKey)
    // La primera carga de los datos no cuenta como un cambio.
    if (seenKey !== undefined && !incoming) setMessage(undefined)
  }

  useEffect(() => {
    if (incoming) navigate(location.pathname + location.search, { replace: true, state: null })
  }, [incoming, navigate, location.pathname, location.search])

  return (
    <p className={styles.flash} role="status">
      {message && (
        <>
          <CheckCircle weight="bold" aria-hidden="true" />
          <span>{message}</span>
        </>
      )}
    </p>
  )
}
