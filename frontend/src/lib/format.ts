/**
 * Formato de montos, fechas y horas para Chile (es-CL).
 * Las fechas de entrega llegan como "AAAA-MM-DD" y las horas como "HH:MM:SS".
 */

const TIME_ZONE = 'America/Santiago'

const clp = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP' })
const integer = new Intl.NumberFormat('es-CL', { maximumFractionDigits: 0 })
const weight = new Intl.NumberFormat('es-CL', { maximumFractionDigits: 2 })
const shortDate = new Intl.DateTimeFormat('es-CL', { weekday: 'short', day: 'numeric', month: 'short' })
const longDate = new Intl.DateTimeFormat('es-CL', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
const plainDate = new Intl.DateTimeFormat('es-CL', { day: 'numeric', month: 'long', year: 'numeric' })
const dayMonth = new Intl.DateTimeFormat('es-CL', { day: 'numeric', month: 'short' })
const dateTime = new Intl.DateTimeFormat('es-CL', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
  timeZone: TIME_ZONE,
})

/** $69.500 · -$3.000 */
export function formatCLP(amount: number): string {
  // ICU escribe "$-3.000" en es-CL; el signo se antepone para leerlo como descuento.
  return amount < 0 ? `-${clp.format(-amount)}` : clp.format(amount)
}

/** 1.250 */
export function formatInteger(value: number): string {
  return integer.format(value)
}

/** 15 kg · 15,5 kg */
export function formatWeight(kg: number): string {
  return `${weight.format(kg)} kg`
}

/** 10 km/l · 7,5 km/l */
export function formatKmPerLiter(value: number | string): string {
  return `${weight.format(Number(value))} km/l`
}

/** 38,4 km (desde metros) */
export function formatKm(meters: number): string {
  return `${new Intl.NumberFormat('es-CL', { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(meters / 1000)} km`
}

/** "10,5" o "10.5" → 10.5; null si no es un número decimal positivo o cero. */
export function parseDecimal(text: string): number | null {
  const normalized = text.trim().replace(',', '.')
  if (!/^\d+(\.\d+)?$/.test(normalized)) return null
  return Number(normalized)
}

/** "2026-12-17" como fecha local (sin el corrimiento de zona horaria de `new Date(iso)`). */
export function parseISODate(iso: string): Date {
  const [year, month, day] = iso.split('-').map(Number)
  return new Date(year, month - 1, day)
}

/** Fecha local como "AAAA-MM-DD". */
export function toISODate(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/** jue, 17 dic */
export function formatShortDate(iso: string): string {
  return shortDate.format(parseISODate(iso))
}

/** jueves, 17 de diciembre de 2026 */
export function formatLongDate(iso: string): string {
  return longDate.format(parseISODate(iso))
}

/** 13 de diciembre de 2025 (sin el día de la semana, para frases) */
export function formatDate(iso: string): string {
  return plainDate.format(parseISODate(iso))
}

/** 12 dic */
export function formatDayMonth(iso: string): string {
  return dayMonth.format(parseISODate(iso))
}

/** 1,1 · 0,85 (hasta dos decimales) */
export function formatDecimal(value: number): string {
  return weight.format(value)
}

/** "18:00:00" → "18:00" */
export function formatTime(time: string): string {
  return time.slice(0, 5)
}

/** 18:00–21:00 */
export function formatWindow(from: string | null, to: string | null): string {
  if (!from || !to) return ''
  return `${formatTime(from)}–${formatTime(to)}`
}

/** 10 dic 2026, 18:05 — instante (historial, entrega real) en la hora de Chile y reloj de 24 horas. */
export function formatDateTime(iso: string): string {
  return dateTime.format(new Date(iso))
}

/**
 * Lee un monto entero escrito por la persona: "2.000", "$ 2000" o "-3.000".
 * Devuelve null si no es un entero (por ejemplo "2,5" o "dos mil").
 */
export function parseAmount(text: string): number | null {
  const cleaned = text.replace(/[\s$.]/g, '')
  if (!/^-?\d+$/.test(cleaned)) return null
  return Number(cleaned)
}

/** "1 bolsa" · "1.250 bolsas" */
export const bagsText = (n: number) => (Math.abs(n) === 1 ? `${formatInteger(n)} bolsa` : `${formatInteger(n)} bolsas`)

/** "+250 bolsas" · "−3 bolsas" (con el signo menos tipográfico). */
export function signedBags(difference: number): string {
  const sign = difference > 0 ? '+' : difference < 0 ? '−' : ''
  return `${sign}${bagsText(Math.abs(difference))}`
}
