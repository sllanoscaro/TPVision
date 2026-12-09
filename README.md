# TPVision

Plataforma de gestión de ventas, inventario y despachos para un negocio de venta de pellets (proyecto ICC718). Contexto completo en [`contexto_inicial.md`](contexto_inicial.md).

| Parte | Tecnología |
| :---- | :--------- |
| Frontend | React 19 + TypeScript, Vite 8, React Router |
| Backend | Django 6.1 + Django REST Framework, gestionado con UV (Python 3.14) |
| Autenticación | django-allauth (modo headless) con Google OAuth |
| Base de datos | PostgreSQL 19 |
| Entorno | Docker Compose (solo local) |

## Requisitos

- Docker con Docker Compose v2.
- Conexión a internet para iniciar sesión con Google.
- Opcional, para trabajar fuera de los contenedores: [uv](https://docs.astral.sh/uv/) y Node 24.

## Puesta en marcha

1. Crear el archivo de variables a partir del ejemplo:

   ```bash
   cp .env.example .env
   ```

2. Completar `.env`:
   - `POSTGRES_PASSWORD`: cualquier clave para la base de datos local.
   - `DJANGO_SECRET_KEY`: generar una con
     `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`.
   - `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET`: ver [Credenciales de Google](#credenciales-de-google).
   - `ALLOWED_EMAILS`: correos de Google con acceso, separados por coma. Si queda vacío, nadie puede ingresar.

3. Levantar los servicios:

   ```bash
   docker compose up --build
   ```

   Se inician tres contenedores: `db` (PostgreSQL), `backend` (Django, que aplica las migraciones al arrancar) y `frontend` (Vite).

4. Abrir **http://localhost:5173**. Usar siempre `localhost`, no `127.0.0.1`: son orígenes distintos para el navegador y para Google.

El código de `backend/` y `frontend/` se monta en los contenedores, así que los cambios se recargan al guardar. Si cambian las dependencias (`uv.lock` o `package-lock.json`), reconstruir con `docker compose up --build`.

### Comandos útiles

```bash
docker compose down              # detener
docker compose down -v           # detener y borrar la base de datos (volumen)
docker compose logs -f backend   # ver registros de un servicio
docker compose exec backend uv run python manage.py <comando>
```

### Cómo se comunican las partes

El navegador usa un único origen, `http://localhost:5173`. El servidor de Vite reenvía `/api`, `/_allauth` y `/accounts` a Django conservando el encabezado `Host`, por lo que la sesión (cookie `HttpOnly`) y la protección CSRF funcionan sin CORS, y Google devuelve al usuario a `http://localhost:5173/accounts/google/login/callback/`. El puerto de Django no se publica fuera de Docker.

## Credenciales de Google

El ingreso usa la cuenta de Google de la persona. Se necesita un cliente OAuth propio, creado una vez en Google Cloud Console:

1. Entrar a [console.cloud.google.com](https://console.cloud.google.com/) y crear un proyecto (por ejemplo, "TPVision").
2. Abrir **Google Auth Platform** (buscarlo en la barra superior; en versiones antiguas de la consola aparece como *APIs y servicios > Pantalla de consentimiento de OAuth*) y pulsar **Comenzar**:
   - Nombre de la aplicación: `TPVision`; correo de asistencia: el propio.
   - Público: **Externo**.
   - Datos de contacto: el propio correo. Aceptar la política y crear.
3. En **Público** (*Audience*), dejar el estado de publicación en **Prueba** y, en **Usuarios de prueba**, agregar cada correo que irá en `ALLOWED_EMAILS`. Mientras la app esté en prueba, Google solo deja continuar a esos usuarios.
4. En **Clientes** (*Clients*), pulsar **Crear cliente**:
   - Tipo de aplicación: **Aplicación web**.
   - Orígenes autorizados de JavaScript: `http://localhost:5173`
   - URI de redireccionamiento autorizados: `http://localhost:5173/accounts/google/login/callback/` (exactamente así, con `localhost` y la barra final).
   - Crear y copiar el **ID de cliente** y el **secreto del cliente**. El secreto se muestra completo solo al crearlo: descargar el JSON o copiarlo en ese momento.
5. Pegar los valores en `.env` y completar la lista de correos:

   ```dotenv
   GOOGLE_CLIENT_ID=xxxxxxxx.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=xxxxxxxx
   ALLOWED_EMAILS=persona@gmail.com
   ```

6. Recrear el backend para que lea las variables nuevas:

   ```bash
   docker compose up -d --force-recreate backend
   ```

Los permisos solicitados son solo `openid`, `email` y `profile`, que Google no considera sensibles, así que no hace falta verificar la aplicación.

**Quitar el acceso a alguien:** sacar su correo de `ALLOWED_EMAILS` y recrear el backend. Pierde el acceso de inmediato, incluso si tenía la sesión abierta.

### Problemas comunes

| Mensaje | Causa |
| :------ | :---- |
| `Error 400: redirect_uri_mismatch` (en Google) | La URI de redireccionamiento no coincide exactamente. Revisar `localhost` (no `127.0.0.1`), el puerto `5173` y la barra final. |
| `Error 403: access_denied` (en Google) | La app está en prueba y el correo no está entre los usuarios de prueba. |
| "Esta cuenta de Google no tiene acceso" (en TPVision) | El correo no está en `ALLOWED_EMAILS`, o no se recreó el backend tras editar `.env`. |

## Pruebas

Con los servicios levantados:

```bash
# Backend: pytest + pytest-django (usa una base de datos de prueba en PostgreSQL)
docker compose exec backend uv run pytest

# Frontend: Vitest + Testing Library
docker compose exec frontend npm test

# Verificar los artefactos de OpenSpec
openspec validate base-proyecto --strict
```

El frontend también puede probarse y compilarse fuera de Docker, desde `frontend/`, con `npm install`, `npm test` y `npm run build`.

## Estructura

```
backend/            Proyecto Django (config/) y app de cuentas (accounts/)
frontend/           Aplicación React (src/)
openspec/           Especificaciones y changes de OpenSpec
compose.yaml        Servicios db, backend y frontend
.env.example        Variables de entorno documentadas (copiar a .env)
```
