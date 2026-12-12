import { WarningCircle } from '@phosphor-icons/react'
import { shortageText } from '../lib/orders'
import type { Shortage } from '../lib/orders'
import { Dialog } from './Dialog'
import dialogStyles from './Dialog.module.css'
import styles from './ShortageDialog.module.css'

type Props = {
  /** Faltantes del 409 `insufficient_stock`; `null` cierra el diálogo. */
  shortages: Shortage[] | null
  /** "confirm": confirmar un pedido; "edit": guardar un cambio de bolsas. */
  action: 'confirm' | 'edit'
  onProceed: () => void
  onCancel: () => void
}

/**
 * Aviso de stock insuficiente con salida explícita. "Volver" recibe el foco:
 * la opción segura es la predeterminada, y Esc también vuelve.
 */
export function ShortageDialog({ shortages, action, onProceed, onCancel }: Props) {
  const proceedLabel = action === 'confirm' ? 'Confirmar igual' : 'Guardar igual'
  return (
    <Dialog
      open={shortages !== null}
      title="No hay stock suficiente"
      description={
        <>
          <ul className={styles.list}>
            {(shortages ?? []).map((item) => (
              <li key={item.product_id} className={styles.item}>
                <WarningCircle weight="bold" aria-hidden="true" className={styles.icon} />
                <span>{shortageText(item, action)}</span>
              </li>
            ))}
          </ul>
          <p>Si sigues, el disponible quedará negativo y el historial del pedido lo registrará.</p>
        </>
      }
      onClose={(value) => (value === 'proceed' ? onProceed() : onCancel())}
    >
      <form method="dialog" className={dialogStyles.actions}>
        <button type="submit" value="cancel" className={`${dialogStyles.button} ${dialogStyles.secondary}`} data-autofocus>
          Volver
        </button>
        <button type="submit" value="proceed" className={`${dialogStyles.button} ${dialogStyles.primary}`}>
          {proceedLabel}
        </button>
      </form>
    </Dialog>
  )
}
