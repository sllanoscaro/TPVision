import { ArrowClockwise, WifiSlash } from '@phosphor-icons/react'
import styles from './StatusScreen.module.css'

/** Estado de carga mientras se consulta la sesión. */
export function LoadingScreen() {
  return (
    <div className={styles.screen} role="status">
      <progress className={styles.spinner} aria-label="Cargando" />
      <p className={styles.muted}>Cargando…</p>
    </div>
  )
}

/** Error de conexión con opción de reintentar, en lugar de una pantalla en blanco. */
export function ConnectionErrorScreen({ onRetry }: { onRetry: () => void }) {
  return (
    <div className={styles.screen}>
      <div className={styles.card} role="alert">
        <WifiSlash className={styles.icon} aria-hidden="true" />
        <h1 className={styles.title}>No se pudo conectar con el servidor</h1>
        <p className={styles.muted}>Revisa que el sistema esté en marcha e inténtalo de nuevo.</p>
      </div>
      <button type="button" className={styles.retry} onClick={onRetry}>
        <ArrowClockwise aria-hidden="true" />
        Reintentar
      </button>
    </div>
  )
}
