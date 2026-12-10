/**
 * Opciones de navegación con un mensaje de éxito para la pantalla de destino
 * (ver <Flash />). `focus`: id del campo que debe recibir el foco al llegar.
 */
export function flash(message: string, options: { focus?: string } = {}) {
  return { state: { flash: message, ...options } }
}
