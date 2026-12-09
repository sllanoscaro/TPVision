# Tasks

## 1. Entorno base

- [ ] 1.1 Crear la rama `feature/base-proyecto` desde `develop` (Gitflow); verificar con `git branch --show-current`
- [ ] 1.2 Agregar `.gitignore` y `.env.example` con las variables del diseño; verificar que `git check-ignore .env` coincide y que el ejemplo no contiene secretos
- [ ] 1.3 Crear el proyecto Django en `backend/` con UV, configuración por variables de entorno y su Dockerfile; verificar que `uv run python manage.py check` termina sin errores
- [ ] 1.4 Crear la app React con TypeScript en `frontend/` con Vite, proxy hacia el backend y su Dockerfile; verificar que `npm run build` termina sin errores
- [ ] 1.5 Escribir `compose.yaml` con `db`, `backend` y `frontend`; verificar que `docker compose up` deja los tres activos, aplica las migraciones en PostgreSQL y sirve `http://localhost:5173`
- [ ] 1.6 Documentar en `README.md` la puesta en marcha y las pruebas; verificar siguiendo los pasos desde volúmenes vacíos

## 2. Autenticación (backend)

- [ ] 2.1 Configurar django-allauth headless con Google, solo cuentas sociales, y sus rutas; verificar con una prueba que el inicio del flujo redirige a Google con la URI de retorno en `localhost:5173`
- [ ] 2.2 Implementar el adaptador con `ALLOWED_EMAILS`; verificar con pruebas: correo autorizado, mayúsculas distintas, no autorizado, no verificado y lista vacía (sin crear usuario en los rechazos)
- [ ] 2.3 Implementar el permiso por defecto de DRF y `/api/me/`; verificar con pruebas: sin sesión, sesión autorizada y correo retirado de la lista
- [ ] 2.4 Documentar en `README.md` la creación del cliente OAuth en Google Cloud Console y la URI de retorno; verificar creando las credenciales con esos pasos

## 3. Interfaz (usar ui-ux-pro-max y modern-web-guidance)

- [ ] 3.1 Definir variables de color, tipografía Outfit local e iconos Phosphor; verificar que los pares de texto y fondo cumplen contraste 4.5:1
- [ ] 3.2 Crear la pantalla de ingreso con "Continuar con Google" y sus mensajes de error; verificar con pruebas de cuenta no autorizada y autorización cancelada
- [ ] 3.3 Implementar la protección de rutas, el estado de carga, el error con reintento y el cierre de sesión; verificar con pruebas de Vitest para sin sesión, con sesión, sesión expirada, cierre y servidor caído
- [ ] 3.4 Implementar la estructura con barra superior e inferior, las seis secciones (Proyección accesible desde Inicio en móvil) y la página inexistente; verificar con pruebas de rutas y revisión a 360, 768, 1024 y 1440 px sin desplazamiento horizontal
- [ ] 3.5 Revisar accesibilidad de ingreso y navegación; verificar recorriendo con teclado que el foco es visible y los controles tienen nombre accesible

## 4. Integración

- [ ] 4.1 Probar con credenciales reales: ingreso autorizado, rechazo de otra cuenta, recarga y cierre de sesión; registrar el resultado de cada caso
- [ ] 4.2 Ejecutar todas las pruebas y `openspec validate base-proyecto --strict`; verificar que todo pasa

## Workflow follow-up

- Integrar `feature/base-proyecto` en `develop` tras la revisión.
- Archivar el change.
