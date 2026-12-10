# TPVision

Plataforma de gestión de ventas, inventario y despachos para un negocio de venta de pellets (proyecto ICC718). Contexto completo en [`contexto_inicial.md`](contexto_inicial.md).

| Parte | Tecnología |
| :---- | :--------- |
| Frontend | React 19 + TypeScript, Vite 8, React Router |
| Backend | Django 6.1 + Django REST Framework, gestionado con UV (Python 3.14) |
| Autenticación | django-allauth (modo headless) con Google OAuth |
| Base de datos | PostgreSQL 19 |
| Entorno | Docker Compose (solo local) |

## Qué incluye

- **Acceso** con la cuenta de Google, limitado a los correos de `ALLOWED_EMAILS`.
- **Clientes:** registro con celular chileno único (se normaliza a `+569XXXXXXXX`), dirección, comuna (Temuco o Padre Las Casas) y horario habitual de entrega; búsqueda por nombre o celular; desactivación de clientes con pedidos.
- **Inventario:** catálogo de productos (marca, peso por bolsa y precio). El control de stock llegará en un change posterior.
- **Pedidos:** líneas de productos con el precio del momento, cargo por despacho configurable y ajuste; estados Pendiente → Confirmado → En reparto → Entregado → Finalizado (más Cancelado y Reprogramado), pago independiente del estado, finalización automática al quedar entregado y pagado, e historial de cada cambio.
- Rutas y Proyección aparecen en la navegación como "próximamente".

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

Las migraciones se aplican al arrancar el backend. Si llegan migraciones nuevas con los servicios ya levantados (por ejemplo, al cambiar de rama), aplicarlas con:

```bash
docker compose exec backend uv run python manage.py migrate
```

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

# Verificar los artefactos de OpenSpec: todo (specs y changes activos), o un change en curso
openspec validate --all --strict
openspec validate <nombre-del-change> --strict
```

El frontend también puede probarse y compilarse fuera de Docker, desde `frontend/`, con `npm install`, `npm test` y `npm run build`.

## Estructura

```
backend/
  config/           Configuración del proyecto Django y rutas de la API (/api/...)
  accounts/         Acceso con Google y lista de correos autorizados
  customers/        Clientes: normalización del celular, búsqueda y API
  products/         Catálogo de productos y API
  orders/           Pedidos: modelos, reglas de estado (services.py), historial y API
  conftest.py       Datos y clientes de prueba compartidos por pytest
frontend/src/
  auth/             Sesión del usuario y protección de las rutas
  components/       Componentes compartidos (botones, campos, diálogos, insignias de estado…)
  lib/              Llamadas a la API, formatos (montos, fechas) y hooks
  pages/            Pantallas: customers/, inventory/ y orders/
  styles/           Tokens de diseño (colores, espacios, tipografía) y estilos globales
  test/             Utilidades de prueba (backend simulado, datos de ejemplo)
openspec/           Especificaciones y changes de OpenSpec
compose.yaml        Servicios db, backend y frontend
.env.example        Variables de entorno documentadas (copiar a .env)
```

Las reglas de negocio de los pedidos viven en el backend (`orders/services.py`): la API informa en cada pedido las transiciones permitidas (`allowed_transitions`) y los campos editables (`editable_fields`), y el frontend muestra las acciones a partir de ellos.
