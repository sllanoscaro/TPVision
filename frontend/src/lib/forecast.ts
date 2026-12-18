import { apiRequest } from './api'
import { bagsText, formatDate, formatDayMonth, formatDecimal, formatInteger } from './format'

/** Período de días, con fechas "AAAA-MM-DD" incluidas. */
type Span = { from: string; to: string }

/** Respuesta de `GET /api/forecast/`: solo cifras; los textos se arman aquí. */
export type Forecast = {
  /** Los 30 días proyectados, desde hoy. */
  window: Span
  /** Bolsas proyectadas: el mayor entre el estimado y el comprometido. */
  projection: number
  /** Solo cuando existen ambos estimados, nunca por debajo del comprometido. */
  range: { low: number; high: number } | null
  /** Pedidos Confirmados y Reprogramados con entrega hasta el fin de la ventana. */
  committed: { bags: number; orders: number }
  /** `null`: no hay datos suficientes para estimar. */
  estimate: { bags: number; method: 'last_year' | 'recent' } | null
  /** Mismos 30 días de hace 52 semanas. `bags` ya incluye el factor; `sold`, no. */
  last_year: (Span & { bags: number; sold: number; growth_factor: number | null }) | null
  /** Últimas 6 semanas. `bags` es el promedio diario por 30. */
  recent: (Span & { bags: number; sold: number }) | null
  /** `difference` = proyección − en bodega: positivo faltan bolsas; negativo sobran. */
  stock: { in_warehouse: number; difference: number; stale: boolean }
}

export function getForecast() {
  return apiRequest<Forecast>('/api/forecast/')
}

const between = ({ from, to }: Span) => `entre el ${formatDate(from)} y el ${formatDate(to)}`

/** "12 dic – 10 ene" */
export function windowText({ from, to }: Span): string {
  return `${formatDayMonth(from)} – ${formatDayMonth(to)}`
}

/** "80 bolsas en 5 pedidos" */
export function committedText({ bags, orders }: Forecast['committed']): string {
  return `${bagsText(bags)} en ${orders === 1 ? '1 pedido' : `${formatInteger(orders)} pedidos`}`
}

/** Explicación en palabras del criterio usado, del período en que se basa y del factor. */
export function explanationText(forecast: Forecast): string {
  const { estimate, last_year: lastYear, recent, committed } = forecast
  if (!estimate) {
    return (
      'Todavía no hay datos suficientes para estimar las ventas: no hay registro de las mismas fechas del año ' +
      'anterior ni de las últimas 6 semanas completas. Por eso la cifra muestra solo las bolsas comprometidas en ' +
      'pedidos. La proyección mejorará a medida que se registren entregas.'
    )
  }

  const parts: string[] = []
  if (estimate.method === 'last_year' && lastYear) {
    parts.push(
      `Se basa en lo vendido en las mismas fechas del año anterior, ${between(lastYear)}: ${bagsText(lastYear.sold)}.`,
    )
    parts.push(
      lastYear.growth_factor === null
        ? 'El crecimiento todavía no se puede medir, porque no hay ventas de las mismas 13 semanas del año ' +
            'anterior para comparar, así que se usa el mismo volumen.'
        : `Esa cifra se multiplica por ${formatDecimal(lastYear.growth_factor)}, el crecimiento de las ventas ` +
            'de las últimas 13 semanas comparadas con las mismas semanas del año anterior.',
    )
    if (recent) {
      parts.push(
        `Según el ritmo de las últimas 6 semanas serían ${bagsText(recent.bags)}: por eso se muestra el rango.`,
      )
    }
  } else if (recent) {
    parts.push(
      `Se basa en las ventas de las últimas 6 semanas, ${between(recent)}: ${bagsText(recent.sold)}, ` +
        `es decir, ${formatDecimal(recent.sold / 42)} por día durante 30 días.`,
    )
    parts.push('No hay ventas del mismo período del año anterior para comparar.')
  }
  if (committed.bags > estimate.bags) {
    parts.push('Los pedidos comprometidos superan lo estimado, así que la proyección es igual a lo comprometido.')
  }
  return parts.join(' ')
}

export type StockStatus = { kind: 'short' | 'surplus' | 'exact'; text: string }

/** Cuántas bolsas faltarían o sobrarían con el stock en bodega. */
export function stockText({ difference }: Forecast['stock']): StockStatus {
  const verb = (plural: string) => (Math.abs(difference) === 1 ? plural.slice(0, -1) : plural)
  if (difference > 0) return { kind: 'short', text: `${verb('Faltarían')} ${bagsText(difference)}` }
  if (difference < 0) return { kind: 'surplus', text: `${verb('Sobrarían')} ${bagsText(-difference)}` }
  return { kind: 'exact', text: 'Alcanza justo para la proyección' }
}
