import { ClipboardText, Truck } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { Button } from '../../components/Button'
import { ConfirmDialog } from '../../components/Dialog'
import { EmptyState } from '../../components/EmptyState'
import { LoadState } from '../../components/LoadState'
import { Tag } from '../../components/StatusBadge'
import { ApiError } from '../../lib/api'
import { bagsText, formatDateTime, formatInteger, formatShortDate, signedBags } from '../../lib/format'
import { listMovements, MOVEMENTS_PAGE, voidAdjustment, voidShipment } from '../../lib/inventory'
import type { Movement } from '../../lib/inventory'
import { useResource } from '../../lib/useResource'
import styles from './Inventory.module.css'

/** "11 dic" desde un instante (la fecha y hora de una anulación). */
const voidedDay = (iso: string) => formatDateTime(iso).replace(/ \d{4},.*$/, '')

function title(movement: Movement): string {
  return movement.type === 'shipment'
    ? `Cargamento · ${formatShortDate(movement.date)}`
    : `Ajuste · ${formatDateTime(movement.created_at)}`
}

/** Nombre de lo que se anula, para el diálogo y los avisos. */
function subject(movement: Movement): string {
  return movement.type === 'shipment'
    ? `el cargamento del ${formatShortDate(movement.date)}`
    : `el ajuste de ${movement.product} del ${formatShortDate(movement.date)}`
}

/** Efecto concreto de anular en el stock. */
function voidEffect(movement: Movement): string {
  if (movement.type === 'shipment')
    return movement.lines.map((line) => `${line.product} dejará de sumar ${bagsText(line.quantity)}.`).join(' ')
  return movement.difference < 0
    ? `${movement.product} volverá a sumar ${bagsText(-movement.difference)} en bodega.`
    : `${movement.product} dejará de sumar ${bagsText(movement.difference)} en bodega.`
}

/**
 * Cargamentos y ajustes, del más reciente al más antiguo. Un movimiento mal
 * ingresado se anula (queda a la vista, marcado) y se vuelve a registrar.
 * `version` cambia cuando otra acción de la página registra un movimiento.
 */
export function Movements({
  version,
  onChanged,
  onCount,
}: {
  version: number
  onChanged: (message: string) => void
  onCount: () => void
}) {
  const [limit, setLimit] = useState(MOVEMENTS_PAGE)
  const movements = useResource(() => listMovements({ limit }), `${version}-${limit}`)
  const [voiding, setVoiding] = useState<Movement | null>(null)
  const [problem, setProblem] = useState('')
  const headingRef = useRef<HTMLHeadingElement>(null)
  /** Tras "Mostrar más", el foco pasa al primer movimiento nuevo. */
  const focusIndex = useRef<number | null>(null)
  const itemRefs = useRef<(HTMLLIElement | null)[]>([])

  useEffect(() => {
    const index = focusIndex.current
    if (index === null || movements.refreshing || !movements.data) return
    focusIndex.current = null
    itemRefs.current[index]?.focus()
  }, [movements.data, movements.refreshing])

  const confirmVoid = async () => {
    const movement = voiding
    setVoiding(null)
    if (!movement) return
    setProblem('')
    try {
      await (movement.type === 'shipment' ? voidShipment(movement.id) : voidAdjustment(movement.id))
      onChanged(`Se anuló ${subject(movement)}.`)
    } catch (failure) {
      setProblem(failure instanceof ApiError ? failure.message : 'No se pudo conectar con el servidor. Inténtalo de nuevo.')
      onChanged('')
    }
    // El botón "Anular" desaparece: el foco vuelve al título de la sección.
    requestAnimationFrame(() => headingRef.current?.focus())
  }

  return (
    <section className={styles.section} aria-labelledby="inventory-movements">
      <h2 id="inventory-movements" ref={headingRef} tabIndex={-1} className={styles.sectionTitle}>
        Movimientos
      </h2>
      <p role="alert" className={styles.note}>
        {problem}
      </p>
      <LoadState resource={movements}>
        {(page) =>
          page.results.length === 0 ? (
            <EmptyState
              icon={ClipboardText}
              title="Aún no hay movimientos"
              action={
                <Button variant="secondary" onClick={onCount}>
                  Ajustar stock
                </Button>
              }
            >
              Empieza contando las bolsas que tienes hoy en bodega: ese conteo es el stock inicial de cada producto.
            </EmptyState>
          ) : (
            <>
              <ul className={styles.movements} aria-labelledby="inventory-movements">
                {page.results.map((movement, index) => (
                  <li
                    key={`${movement.type}-${movement.id}`}
                    ref={(element) => {
                      itemRefs.current[index] = element
                    }}
                    tabIndex={-1}
                    className={[styles.movement, movement.voided_at && styles.voided].filter(Boolean).join(' ')}
                  >
                    <span className={styles.movementIcon}>
                      {movement.type === 'shipment' ? (
                        <Truck weight="bold" aria-hidden="true" />
                      ) : (
                        <ClipboardText weight="bold" aria-hidden="true" />
                      )}
                    </span>
                    <div className={styles.movementBody}>
                      <div className={styles.movementTop}>
                        <span className={styles.movementTitle}>{title(movement)}</span>
                        {movement.voided_at ? (
                          <Tag>{`Anulado el ${voidedDay(movement.voided_at)}`}</Tag>
                        ) : (
                          <Button variant="secondary" onClick={() => setVoiding(movement)}>
                            Anular{' '}<span className="visually-hidden">{subject(movement)}</span>
                          </Button>
                        )}
                      </div>
                      {movement.type === 'shipment' ? (
                        <>
                          <ul className={styles.movementLines}>
                            {movement.lines.map((line) => (
                              <li key={line.product_id}>
                                {line.product}: +{bagsText(line.quantity)}
                              </li>
                            ))}
                          </ul>
                          {(!movement.voided_at || movement.has_notices) && (
                            <Link className={styles.noticeLink} to={`/inventario/cargamentos/${movement.id}/aviso`}>
                              {movement.voided_at ? 'Ver avisos enviados' : 'Avisar a los clientes'}{' '}
                              <span className="visually-hidden">del cargamento del {formatShortDate(movement.date)}</span>
                            </Link>
                          )}
                        </>
                      ) : (
                        <>
                          <p className={styles.movementLines}>
                            {movement.product}: {signedBags(movement.difference)} (contadas{' '}
                            {formatInteger(movement.counted)} de {formatInteger(movement.expected)})
                          </p>
                          {movement.note && <p className={styles.note}>“{movement.note}”</p>}
                        </>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
              {page.has_more && (
                <Button
                  variant="secondary"
                  className={styles.more}
                  busy={movements.refreshing}
                  busyLabel="Cargando…"
                  onClick={() => {
                    focusIndex.current = page.results.length
                    setLimit((current) => current + MOVEMENTS_PAGE)
                  }}
                >
                  Mostrar más
                </Button>
              )}
            </>
          )
        }
      </LoadState>

      {voiding && (
        <ConfirmDialog
          open
          tone="danger"
          title={`¿Anular ${subject(voiding)}?`}
          confirmLabel={voiding.type === 'shipment' ? 'Anular cargamento' : 'Anular ajuste'}
          cancelLabel="No anular"
          onConfirm={() => void confirmVoid()}
          onCancel={() => setVoiding(null)}
        >
          <p>{voidEffect(voiding)}</p>
          <p>Seguirá en la lista, marcado como anulado. No se puede deshacer.</p>
        </ConfirmDialog>
      )}
    </section>
  )
}
