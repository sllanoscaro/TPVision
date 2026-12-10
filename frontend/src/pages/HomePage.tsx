import { Link } from 'react-router'
import { useAuth } from '../auth/AuthContext'
import { HOME_SECTIONS } from '../sections'
import styles from './Page.module.css'

export function HomePage() {
  const { state } = useAuth()
  const firstName = state.status === 'authenticated' ? state.user.name.split(' ')[0] : ''

  return (
    <div className={styles.page}>
      <div className={styles.heading}>
        <h1 className={styles.title} tabIndex={-1}>
          Inicio
        </h1>
        <p className={styles.lead}>Hola, {firstName}.</p>
      </div>

      {/* Accesos a cada sección. En teléfono, Proyección se abre desde aquí. */}
      <ul className={styles.grid} aria-label="Accesos a las secciones">
        {HOME_SECTIONS.map((section) => {
          const SectionIcon = section.icon
          return (
            <li key={section.path}>
              <Link to={section.path} className={styles.tile}>
                <SectionIcon className={styles.tileIcon} aria-hidden="true" />
                <span className={styles.tileFooter}>
                  <span className={styles.tileTitle}>{section.label}</span>
                  {!section.implemented && (
                    <span className={styles.tag}>
                      {/* Separa el nombre accesible: "Rutas, próximamente". */}
                      <span className="visually-hidden">, </span>
                      Próximamente
                    </span>
                  )}
                </span>
              </Link>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
