import { useEffect, useId, useRef } from 'react'
import type { ReactNode, SyntheticEvent } from 'react'
import styles from './Dialog.module.css'

type Props = {
  open: boolean
  title: string
  description?: ReactNode
  /** Se llama al cerrarse por cualquier vía, con el valor del botón usado ('' si fue con Esc). */
  onClose: (returnValue: string) => void
  children: ReactNode
}

/**
 * `<dialog>` nativo abierto como modal: el navegador vuelve inerte la página,
 * contiene el foco, cierra con Esc o el gesto atrás y devuelve el foco al botón
 * que lo abrió. Al abrir, el foco va al elemento con `data-autofocus`.
 */
export function Dialog({ open, title, description, onClose, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const descriptionId = useId()

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) {
      dialog.showModal()
      dialog.querySelector<HTMLElement>('[data-autofocus]')?.focus()
    } else if (!open && dialog.open) {
      dialog.close()
    }
  }, [open])

  const handleClose = (event: SyntheticEvent<HTMLDialogElement>) => {
    // React propaga `close` por el árbol de componentes: el cierre de un
    // diálogo anidado (una confirmación) no debe cerrar este.
    if (event.target !== event.currentTarget) return
    const value = event.currentTarget.returnValue
    // Esc no fija un valor y algunos navegadores conservan el anterior.
    event.currentTarget.returnValue = ''
    onClose(value)
  }

  return (
    <dialog
      ref={ref}
      className={styles.dialog}
      aria-labelledby={titleId}
      aria-describedby={description ? descriptionId : undefined}
      onClose={handleClose}
    >
      <h1 id={titleId} className={styles.title}>
        {title}
      </h1>
      {description && (
        <div id={descriptionId} className={styles.description}>
          {description}
        </div>
      )}
      {open && children}
    </dialog>
  )
}

type ConfirmProps = {
  open: boolean
  title: string
  children?: ReactNode
  confirmLabel: string
  cancelLabel?: string
  /** "danger" para acciones que no se pueden deshacer: el foco parte en la opción segura. */
  tone?: 'primary' | 'danger'
  onConfirm: () => void
  onCancel: () => void
}

export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  cancelLabel = 'Volver',
  tone = 'primary',
  onConfirm,
  onCancel,
}: ConfirmProps) {
  const danger = tone === 'danger'
  return (
    <Dialog
      open={open}
      title={title}
      description={children}
      onClose={(value) => (value === 'confirm' ? onConfirm() : onCancel())}
    >
      <form method="dialog" className={styles.actions}>
        <button
          type="submit"
          value="cancel"
          className={`${styles.button} ${styles.secondary}`}
          data-autofocus={danger || undefined}
        >
          {cancelLabel}
        </button>
        <button
          type="submit"
          value="confirm"
          className={`${styles.button} ${danger ? styles.danger : styles.primary}`}
          data-autofocus={!danger || undefined}
        >
          {confirmLabel}
        </button>
      </form>
    </Dialog>
  )
}
