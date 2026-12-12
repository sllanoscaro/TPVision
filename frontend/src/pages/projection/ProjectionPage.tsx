import { CheckCircle, Info, Package, WarningCircle } from '@phosphor-icons/react'
import { ButtonLink } from '../../components/ButtonLink'
import { LoadState } from '../../components/LoadState'
import { PageHeader } from '../../components/PageHeader'
import { bagsText, formatInteger } from '../../lib/format'
import { committedText, explanationText, getForecast, stockText, windowText } from '../../lib/forecast'
import type { Forecast } from '../../lib/forecast'
import { useResource } from '../../lib/useResource'
import listStyles from '../List.module.css'
import styles from './Projection.module.css'

const METHOD = { last_year: 'según el año anterior', recent: 'según las últimas 6 semanas' } as const

/** Proyección de las bolsas de los próximos 30 días y su comparación con el stock. */
export function ProjectionPage() {
  const forecast = useResource(() => getForecast())
  const data = forecast.data

  return (
    <div className={listStyles.page}>
      <PageHeader title="Proyección">
        <p className={listStyles.count}>
          Bolsas que se venderían en los próximos 30 días{data ? `: ${windowText(data.window)}` : ''}.
        </p>
      </PageHeader>
      <LoadState resource={forecast}>{(result) => <ForecastView forecast={result} />}</LoadState>
    </div>
  )
}

function ForecastView({ forecast }: { forecast: Forecast }) {
  const { estimate, range, committed } = forecast
  return (
    <div className={styles.layout}>
      <section className={`${styles.card} ${styles.main}`} aria-labelledby="forecast-total">
        <h2 id="forecast-total" className={styles.cardTitle}>
          Ventas proyectadas
        </h2>
        <p className={styles.total}>
          <span className={styles.figure}>{formatInteger(forecast.projection)}</span>{' '}
          {forecast.projection === 1 ? 'bolsa' : 'bolsas'}
        </p>
        {range && (
          <p className={styles.muted}>
            Entre {formatInteger(range.low)} y {bagsText(range.high)}, según el criterio.
          </p>
        )}
        {!estimate && (
          <p className={styles.notice}>
            <Info aria-hidden="true" />
            <span>
              No hay datos suficientes para estimar. La cifra muestra solo lo comprometido en pedidos y mejorará a
              medida que se registren entregas.
            </span>
          </p>
        )}
        <dl className={styles.breakdown}>
          <div>
            <dt>Comprometido</dt>
            <dd>{committedText(committed)}</dd>
          </div>
          <div>
            <dt>Estimado</dt>
            <dd>{estimate ? `${bagsText(estimate.bags)}, ${METHOD[estimate.method]}` : 'Sin datos suficientes'}</dd>
          </div>
        </dl>
      </section>

      <section className={`${styles.card} ${styles.explanation}`} aria-labelledby="forecast-how">
        <h2 id="forecast-how" className={styles.cardTitle}>
          Cómo se calculó
        </h2>
        <p className={styles.prose}>{explanationText(forecast)}</p>
      </section>

      <StockCard forecast={forecast} />
    </div>
  )
}

function StockCard({ forecast }: { forecast: Forecast }) {
  const { stock } = forecast
  const status = stockText(stock)
  const StatusIcon = status.kind === 'short' ? WarningCircle : CheckCircle
  return (
    <section className={`${styles.card} ${styles.stock}`} aria-labelledby="forecast-stock">
      <h2 id="forecast-stock" className={styles.cardTitle}>
        Comparación con el stock
      </h2>
      <p>
        En bodega: <span className={styles.number}>{bagsText(stock.in_warehouse)}</span>
      </p>
      <p className={status.kind === 'short' ? styles.short : styles.enough}>
        <StatusIcon weight="bold" aria-hidden="true" />
        <span>{status.text}</span>
      </p>
      {stock.stale && (
        <div className={styles.stale} role="note">
          <p className={styles.staleText}>
            <WarningCircle weight="bold" aria-hidden="true" />
            <span>
              El stock no está al día: hay productos con bolsas en bodega negativas. Haz un conteo en Inventario para
              corregirlo.
            </span>
          </p>
          <ButtonLink to="/inventario" variant="secondary">
            <Package aria-hidden="true" />
            Ir a Inventario
          </ButtonLink>
        </div>
      )}
    </section>
  )
}
