import { House } from '@phosphor-icons/react'
import { ButtonLink } from '../components/ButtonLink'
import type { Section } from '../sections'
import styles from './Page.module.css'

/** Sección aún no implementada: indica que estará disponible próximamente. */
export function SectionPage({ section }: { section: Section }) {
  const SectionIcon = section.icon
  return (
    <div className={styles.page}>
      <div className={styles.heading}>
        <h1 className={styles.title} tabIndex={-1}>
          {section.label}
        </h1>
      </div>
      <div className={styles.notice}>
        <SectionIcon className={styles.noticeIcon} aria-hidden="true" />
        <p className={styles.noticeText}>Esta sección estará disponible próximamente.</p>
        <ButtonLink to="/" variant="secondary">
          <House aria-hidden="true" />
          Volver a Inicio
        </ButtonLink>
      </div>
    </div>
  )
}
