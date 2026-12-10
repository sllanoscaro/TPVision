import { parseISODate } from './format'

/** Horario habitual del cliente: días laborales (lunes a viernes) y fin de semana. */
export type UsualSchedule = {
  weekday_from: string | null
  weekday_to: string | null
  weekend_from: string | null
  weekend_to: string | null
}

export type TimeWindow = { from: string; to: string }

/** Sábado o domingo. Los feriados cuentan como días laborales. */
export function isWeekend(isoDate: string): boolean {
  const day = parseISODate(isoDate).getDay()
  return day === 0 || day === 6
}

/**
 * Franja habitual del cliente para la fecha elegida, o null si no tiene una
 * para ese tipo de día. Es solo una sugerencia: el administrador la confirma
 * o la cambia, y el backend valida la franja final.
 */
export function suggestWindow(customer: UsualSchedule, isoDate: string): TimeWindow | null {
  if (!isoDate) return null
  const [from, to] = isWeekend(isoDate)
    ? [customer.weekend_from, customer.weekend_to]
    : [customer.weekday_from, customer.weekday_to]
  if (!from || !to) return null
  return { from: from.slice(0, 5), to: to.slice(0, 5) }
}
