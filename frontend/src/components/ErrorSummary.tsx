import { WarningCircle } from '@phosphor-icons/react'
import { useId } from 'react'
import type { MouseEvent, Ref } from 'react'
import styles from './Form.module.css'

/** Error del resumen; sin `id` es un error general (no enlaza a un campo). */
export type SummaryItem = { id?: string; message: string }

/**
 * Resumen de errores tras un envío fallido. Recibe el foco (el formulario lo
 * enfoca con `ref`) y enlaza cada error con su campo; los errores siguen
 * también bajo cada campo.
 */
export function ErrorSummary({ items, ref }: { items: SummaryItem[]; ref?: Ref<HTMLDivElement> }) {
  const titleId = useId()
  if (items.length === 0) return null
  const goTo = (fieldId: string) => (event: MouseEvent) => {
    const field = document.getElementById(fieldId)
    if (!field) return
    event.preventDefault()
    field.focus()
  }
  return (
    <div ref={ref} className={styles.summary} role="alert" tabIndex={-1} aria-labelledby={titleId}>
      <h2 id={titleId} className={styles.summaryTitle}>
        <WarningCircle weight="bold" aria-hidden="true" />
        {items.length === 1 ? 'Revisa este dato' : `Revisa estos ${items.length} datos`}
      </h2>
      <ul className={styles.summaryList}>
        {items.map((item) => (
          <li key={`${item.id}-${item.message}`}>
            {item.id ? (
              <a href={`#${item.id}`} onClick={goTo(item.id)}>
                {item.message}
              </a>
            ) : (
              item.message
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
