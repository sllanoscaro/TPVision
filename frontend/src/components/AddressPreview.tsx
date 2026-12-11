import { CheckCircle, MapPin, MapPinLine, WarningCircle } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { ServerUnavailableError } from '../lib/api'
import type { Commune } from '../lib/customers'
import { UNAVAILABLE_MESSAGE, previewLocation } from '../lib/geo'
import type { LocationPreview, Located, PreviewFailureCode } from '../lib/geo'
import { locationUrl } from '../lib/maps'
import styles from './AddressPreview.module.css'
import { Button } from './Button'
import { MapsLink } from './MapsLink'
import { currentDecision } from '../lib/locationDecision'
import type { LocationDecision } from '../lib/locationDecision'

type Props = {
  /** Prefijo de los ids; el botón de previsualizar es `${id}` (destino del resumen de errores). */
  id: string
  /** Id del campo de dirección, para volver a editarlo. */
  addressInputId: string
  address: string
  commune: Commune | ''
  decision: LocationDecision | null
  onDecision: (decision: LocationDecision | null) => void
  /** Hay que ubicar la dirección: es nueva o cambió la dirección o la comuna. */
  required: boolean
  /** Ubicación guardada, para mostrarla mientras la dirección no cambie. */
  saved?: Located
  error?: string
  disabled?: boolean
  /** Ofrecer "Guardar con ubicación pendiente" si Google no la ubica (no en el origen). */
  allowPending?: boolean
}

type Phase =
  | { name: 'idle' }
  | { name: 'loading' }
  | { name: 'preview'; preview: LocationPreview; address: string; commune: Commune }
  | { name: 'failure'; code: PreviewFailureCode; message: string; address: string; commune: Commune }

/**
 * Previsualización de una dirección con Google antes de guardarla: muestra cómo
 * la entendió Google, con el enlace para revisarla en Google Maps, y deja
 * confirmarla o volver a editarla. Si Google no la encuentra, la ubica en otra
 * comuna o no responde, ofrece guardarla con ubicación pendiente.
 */
export function AddressPreview({
  id,
  addressInputId,
  address,
  commune,
  decision,
  onDecision,
  required,
  saved,
  error,
  disabled = false,
  allowPending = true,
}: Props) {
  const [phase, setPhase] = useState<Phase>({ name: 'idle' })
  const [missing, setMissing] = useState(false)
  const panelRef = useRef<HTMLDivElement>(null)
  const focusPanel = useRef(false)
  const trimmed = address.trim()
  const valid = currentDecision(decision, address, commune)
  const stale = decision !== null && valid === null
  // Una previsualización o un error de otra dirección ya no aplica.
  const phaseCurrent =
    (phase.name === 'preview' || phase.name === 'failure') && (phase.address !== trimmed || phase.commune !== commune)
      ? { name: 'idle' as const }
      : phase

  useEffect(() => {
    if (focusPanel.current) {
      focusPanel.current = false
      panelRef.current?.focus()
    }
  })

  const preview = async () => {
    if (!trimmed || !commune) {
      setMissing(true)
      return
    }
    setMissing(false)
    setPhase({ name: 'loading' })
    let next: Phase
    try {
      const result = await previewLocation(trimmed, commune)
      next = result.ok
        ? { name: 'preview', preview: result.preview, address: trimmed, commune }
        : { name: 'failure', code: result.code, message: result.message, address: trimmed, commune }
    } catch (failure) {
      const message =
        failure instanceof ServerUnavailableError
          ? UNAVAILABLE_MESSAGE
          : failure instanceof Error
            ? failure.message
            : UNAVAILABLE_MESSAGE
      next = { name: 'failure', code: 'UNAVAILABLE', message, address: trimmed, commune }
    }
    focusPanel.current = true
    setPhase(next)
  }

  const decide = (next: LocationDecision) => {
    focusPanel.current = true
    setPhase({ name: 'idle' })
    onDecision(next)
  }

  const backToEdit = () => {
    setPhase({ name: 'idle' })
    document.getElementById(addressInputId)?.focus()
  }

  const errorId = `${id}-error`
  const showError = error && !valid ? error : undefined

  const button = (label: string) => (
    <Button
      id={id}
      variant="secondary"
      disabled={disabled}
      busy={phaseCurrent.name === 'loading'}
      busyLabel="Buscando la dirección…"
      onClick={preview}
      aria-describedby={showError ? errorId : undefined}
    >
      <MapPinLine aria-hidden="true" />
      {label}
    </Button>
  )

  let body
  if (phaseCurrent.name === 'preview') {
    const { preview: found } = phaseCurrent
    body = (
      <div ref={panelRef} tabIndex={-1} className={styles.card} role="group" aria-labelledby={`${id}-found`}>
        <p id={`${id}-found`} className={styles.cardTitle}>
          <MapPin weight="fill" aria-hidden="true" />
          Google la entendió como:
        </p>
        <p className={styles.formatted}>{found.formatted_address}</p>
        <MapsLink href={found.maps_url} />
        <div className={styles.actions}>
          <Button
            onClick={() => decide({ kind: 'confirmed', address: trimmed, commune: commune as Commune, preview: found })}
          >
            <CheckCircle aria-hidden="true" />
            Confirmar ubicación
          </Button>
          <Button variant="ghost" onClick={backToEdit}>
            Volver a editar
          </Button>
        </div>
      </div>
    )
  } else if (phaseCurrent.name === 'failure') {
    body = (
      <div ref={panelRef} tabIndex={-1} className={`${styles.card} ${styles.problem}`} role="alert">
        <p className={styles.cardTitle}>
          <WarningCircle weight="bold" aria-hidden="true" />
          {phaseCurrent.code === 'UNAVAILABLE' ? 'No se pudo consultar la ubicación' : 'No se pudo ubicar la dirección'}
        </p>
        <p>{phaseCurrent.message}</p>
        <div className={styles.actions}>
          <Button variant="secondary" onClick={backToEdit}>
            Corregir la dirección
          </Button>
          {allowPending && (
            <Button
              variant="ghost"
              onClick={() => decide({ kind: 'pending', address: trimmed, commune: commune as Commune })}
            >
              Guardar con ubicación pendiente
            </Button>
          )}
        </div>
      </div>
    )
  } else if (valid?.kind === 'confirmed') {
    body = (
      <div ref={panelRef} tabIndex={-1} className={styles.status}>
        <p className={styles.ok}>
          <CheckCircle weight="bold" aria-hidden="true" />
          Ubicación confirmada: {valid.preview.formatted_address}
        </p>
        <div className={styles.actions}>
          <MapsLink href={valid.preview.maps_url} />
          {button('Previsualizar de nuevo')}
        </div>
      </div>
    )
  } else if (valid?.kind === 'pending') {
    body = (
      <div ref={panelRef} tabIndex={-1} className={styles.status}>
        <p className={styles.pending}>
          <WarningCircle weight="bold" aria-hidden="true" />
          Se guardará con ubicación pendiente: no entrará en una ruta hasta corregirla.
        </p>
        {button('Previsualizar ubicación')}
      </div>
    )
  } else if (!required && saved) {
    body =
      saved.location_status === 'LOCATED' && saved.latitude && saved.longitude ? (
        <div className={styles.status}>
          <p className={styles.ok}>
            <CheckCircle weight="bold" aria-hidden="true" />
            Ubicación confirmada{saved.formatted_address ? `: ${saved.formatted_address}` : ''}
          </p>
          <div className={styles.actions}>
            <MapsLink href={locationUrl(saved.latitude, saved.longitude)} />
            {button('Corregir la ubicación')}
          </div>
        </div>
      ) : (
        <div className={styles.status}>
          <p className={styles.pending}>
            <WarningCircle weight="bold" aria-hidden="true" />
            Ubicación pendiente: no entrará en una ruta hasta ubicarla.
          </p>
          {button('Previsualizar ubicación')}
        </div>
      )
  } else {
    body = (
      <div className={styles.status}>
        {stale && (
          <p className={styles.pending}>
            <WarningCircle weight="bold" aria-hidden="true" />
            Cambiaste la dirección después de confirmarla: vuelve a previsualizarla.
          </p>
        )}
        {button('Previsualizar ubicación')}
      </div>
    )
  }

  return (
    <div className={styles.preview}>
      {body}
      {missing && (
        <p className={styles.error} role="alert">
          <WarningCircle weight="bold" aria-hidden="true" />
          Escribe la dirección y elige la comuna antes de previsualizar.
        </p>
      )}
      {showError && (
        <p id={errorId} className={styles.error}>
          <WarningCircle weight="bold" aria-hidden="true" />
          {showError}
        </p>
      )}
    </div>
  )
}
