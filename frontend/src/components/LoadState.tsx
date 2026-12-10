import { ArrowClockwise, WarningCircle, WifiSlash } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { ApiError } from '../lib/api'
import type { Resource } from '../lib/useResource'
import { Button } from './Button'
import styles from './LoadState.module.css'

/** Carga en curso dentro de una pantalla (la navegación sigue visible). */
export function LoadingState({ label = 'Cargando…' }: { label?: string }) {
  return (
    <div className={styles.box} role="status">
      <progress className={styles.spinner} aria-label="Cargando" />
      <p className={styles.muted}>{label}</p>
    </div>
  )
}

/** Error al cargar, con la causa y la opción de reintentar. */
export function LoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const isApiError = error instanceof ApiError
  const Icon = isApiError ? WarningCircle : WifiSlash
  return (
    <div className={styles.box}>
      <div className={styles.card} role="alert">
        <Icon className={styles.icon} aria-hidden="true" />
        <p className={styles.title}>{isApiError ? 'No se pudo cargar la información' : 'No se pudo conectar con el servidor'}</p>
        <p className={styles.muted}>
          {isApiError ? error.message : 'Revisa que el sistema esté en marcha e inténtalo de nuevo.'}
        </p>
      </div>
      <Button onClick={onRetry}>
        <ArrowClockwise aria-hidden="true" />
        Reintentar
      </Button>
    </div>
  )
}

/** Muestra la carga o el error del recurso y, con datos, el contenido. */
export function LoadState<T>({ resource, children }: { resource: Resource<T>; children: (data: T) => ReactNode }) {
  if (resource.data !== undefined && resource.status !== 'error') return children(resource.data)
  if (resource.status === 'error') return <LoadError error={resource.error} onRetry={resource.reload} />
  return <LoadingState />
}
