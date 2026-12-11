import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Sin `globals`, Testing Library no limpia el DOM por sí solo.
afterEach(() => {
  cleanup()
  document.cookie = 'csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT'
  sessionStorage.clear()
})

// jsdom no implementa la apertura ni el cierre de <dialog>: se simula lo
// necesario (atributo open, returnValue, evento close y <form method="dialog">).
if (!HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute('open', '')
    this.querySelector<HTMLElement>('[autofocus]')?.focus()
  }
  HTMLDialogElement.prototype.show = HTMLDialogElement.prototype.showModal
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement, returnValue?: string) {
    if (!this.hasAttribute('open')) return
    if (returnValue !== undefined) this.returnValue = returnValue
    this.removeAttribute('open')
    this.dispatchEvent(new Event('close'))
  }
  document.addEventListener('submit', (event) => {
    const form = event.target as HTMLFormElement
    if (form.getAttribute('method') !== 'dialog') return
    event.preventDefault()
    const submitter = (event as SubmitEvent).submitter as HTMLButtonElement | null
    form.closest('dialog')?.close(submitter?.value ?? '')
  })
  // Esc cierra el diálogo modal abierto más reciente, como en el navegador.
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return
    const open = [...document.querySelectorAll<HTMLDialogElement>('dialog[open]')].at(-1)
    if (open && open.dispatchEvent(new Event('cancel', { cancelable: true }))) open.close()
  })
}
