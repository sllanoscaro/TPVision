# Design

## Context

Repositorio sin código. El stack viene definido en `contexto_inicial.md` (React, Django con UV, PostgreSQL, Docker local). El objetivo es una demo local el 21-12-2026, no un despliegue. Ver proposal.md - Why.

## Goals / Non-Goals

**Goals:**
- Levantar todo con `docker compose up`.
- Que los changes siguientes solo agreguen una app Django y una pantalla React.

**Non-Goals:**
- Imágenes de producción, HTTPS, CI y caché.
- Modelos de negocio.

## Decisions

### 1. Estructura y servicios

Monorepo con `backend/` y `frontend/`. Compose define tres servicios: `db`, `backend` (servidor de desarrollo de Django) y `frontend` (servidor de Vite). El código se monta en los contenedores para recargar al guardar. `db` tiene healthcheck y `backend` aplica migraciones al arrancar.

*Alternativa:* compilar React y servirlo desde Django con Nginx. Se descarta: más configuración sin valor para una demo local.

### 2. Versiones

Versiones estables vigentes al 09-12-2026, fijadas en los lockfiles: Django 6.1, Django REST Framework 3.18, django-allauth 65.23, React 19.3, Vite 8.4, PostgreSQL 19, Python 3.14 y Node 24. Frontend en TypeScript, con React Router.

PostgreSQL 19.0 tiene menos de un mes. Si aparece una incompatibilidad, se baja a 18.

### 3. Un solo origen mediante el proxy de Vite

El navegador usa solo `http://localhost:5173`. Vite reenvía `/api`, `/_allauth` y `/accounts` a Django conservando el encabezado `Host`, para que la URI de retorno de Google apunte al mismo origen: `http://localhost:5173/accounts/google/login/callback/`.

*Alternativa:* dos orígenes con CORS. Se descarta porque complica cookies y CSRF.

### 4. Autenticación con django-allauth en modo headless

Flujo de redirección OAuth con el proveedor Google, solo cuentas sociales (sin contraseñas) y sesión de Django en cookie `HttpOnly` con CSRF. React consulta y cierra la sesión mediante `/_allauth/browser/v1/auth/session`.

*Alternativas:* JWT (obliga a guardar tokens en el navegador) o verificar a mano el token de Google (más código sensible propio).

### 5. Lista de correos autorizados

`ALLOWED_EMAILS` en `.env`. Se valida en dos puntos:
- Un adaptador de allauth rechaza el ingreso antes de crear el usuario si el correo no está verificado o no está en la lista.
- Un permiso por defecto de DRF y el endpoint `/api/me/` vuelven a comprobar la lista en cada solicitud, de modo que retirar un correo corta las sesiones abiertas. El frontend decide el acceso con `/api/me/`.

Todo endpoint de negocio queda protegido por defecto.

### 6. Configuración y secretos

Variables en `.env` (ignorado por git), documentadas en `.env.example`: credenciales de PostgreSQL, `DJANGO_SECRET_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` y `ALLOWED_EMAILS`. Las variables de WhatsApp se agregan en su propio change.

### 7. Interfaz

Definida con ui-ux-pro-max y elegida sobre maquetas: estilo de tarjetas tipo bento, solo tema oscuro.

- **Colores** como variables CSS: fondo `#17130F`, tarjeta `#231D18`, borde `#3A3129`, texto `#F7F2EC`, texto secundario `#C0B5A9`, primario brasa `#FB923C` (con texto `#17130F`). Los estados combinan color y texto.
- **Tipografía:** Outfit para todo, con cifras tabulares en montos y cantidades; empaquetada con la app para no depender de la red.
- **Iconos:** Phosphor, un solo grosor.
- **Estilos:** CSS Modules y variables, sin framework. *Alternativa:* Tailwind con shadcn/ui; aporta componentes, pero suma configuración que hoy no se necesita.
- **Navegación:** barra superior desde 1024 px con las 6 secciones; bajo ese ancho, barra inferior con 5 y acceso a Proyección desde Inicio. "Cerrar sesión" va separado, a la derecha del encabezado.
- **Enlaces a otras secciones:** con forma de botón, nunca texto subrayado.
- **Tarjetas de Inicio:** título y cifra, sin subtítulos. La tarjeta de siguiente entrega encabeza la pantalla cuando exista el módulo de rutas; no se implementa en este change.
- **Ingreso:** tarjeta centrada con el nombre del producto, un único botón "Continuar con Google" y el mensaje de error junto a él.
- **Controles:** objetivos táctiles de al menos 44 px, texto base de 16 px y botón deshabilitado mientras redirige.

### 8. Pruebas

`pytest` con `pytest-django` para autorización y permisos; Vitest con Testing Library para la protección de rutas. El flujo real con Google se prueba a mano.

## Risks / Trade-offs

- Google exige crear credenciales y agregar usuarios de prueba → hacerlo el primer día, siguiendo el README.
- La demo necesita internet para iniciar sesión → ingresar antes de presentar; la sesión persiste. No habrá acceso alternativo, para no abrir una puerta sin contraseña.
- `localhost` y `127.0.0.1` son orígenes distintos → usar siempre `localhost`.
- El ingreso desde un teléfono contra una IP local no sirve con Google OAuth → la vista móvil se muestra con el modo responsivo del navegador.
- La imagen de PostgreSQL desde la versión 18 cambió la ruta de datos → montar el volumen en `/var/lib/postgresql`.
