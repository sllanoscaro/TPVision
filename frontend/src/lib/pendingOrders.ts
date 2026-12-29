import { useEffect, useState } from 'react'
import { apiRequest } from './api'

const REFRESH_MS = 60_000
const CHANGED = 'tpvision:orders-changed'

/** Avisa que un pedido cambió de estado, para actualizar el contador del menú. */
export function ordersChanged() {
  window.dispatchEvent(new Event(CHANGED))
}

/**
 * Pedidos hechos por WhatsApp que siguen Pendientes. Se consulta al entrar, al
 * cambiar de sección, tras cambiar un pedido, al volver a la pestaña y cada
 * minuto con la pestaña a la vista. Si falla, conserva el último valor.
 */
export function usePendingWhatsAppOrders(pathname: string): number {
  const [count, setCount] = useState(0)

  useEffect(() => {
    let latest = 0
    let timer: ReturnType<typeof setInterval> | undefined

    const refresh = async () => {
      const request = ++latest
      try {
        const { count: next } = await apiRequest<{ count: number }>('/api/orders/whatsapp-pending/')
        // Una respuesta atrasada no pisa a una más reciente.
        if (request === latest) setCount(next)
      } catch {
        // Es un dato de apoyo: se mantiene el último valor y se reintenta después.
      }
    }
    const pause = () => {
      clearInterval(timer)
      timer = undefined
    }
    const resume = () => {
      pause()
      if (document.visibilityState !== 'visible') return
      void refresh()
      timer = setInterval(() => void refresh(), REFRESH_MS)
    }

    resume()
    document.addEventListener('visibilitychange', resume)
    window.addEventListener(CHANGED, refresh)
    return () => {
      latest = -1
      pause()
      document.removeEventListener('visibilitychange', resume)
      window.removeEventListener(CHANGED, refresh)
    }
  }, [pathname])

  return count
}
