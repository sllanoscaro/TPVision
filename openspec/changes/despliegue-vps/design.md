# Design

## Context

La motivación está en `proposal.md` y el comportamiento, en `specs/deployment/spec.md`. Lo que condiciona el diseño:

- **El servidor ya existe:**
  - instancia de Compute Engine en GCP, zona `southamerica-west1-b` (Santiago);
  - e2-medium con 2 vCPU, 3,8 GB de RAM, 48 GB de disco y sin swap;
  - Ubuntu 26.04 LTS, con actualizaciones automáticas de seguridad activas;
  - IP externa estática `34.176.208.88`;
  - el firewall de GCP permite solo 22, 80 y 443;
  - el usuario administrador es `sllanoscaro`, con `sudo` y entrada solo por llave SSH;
  - no tiene Docker ni git; Apache, que estaba instalado para pruebas, ya se desinstaló.
- **El dominio es `tpvision.duckdns.org`** y apunta a la IP estática. Como la IP no cambia, no hace falta el actualizador de DuckDNS. `duckdns.org` está en la Public Suffix List, así que el subdominio cuenta como dominio propio para Let's Encrypt y para Google.
- **El repositorio en GitHub es público.** El servidor lo clona por HTTPS sin credenciales.
- **Lo que hay hoy en el código:**
  - `compose.yaml` y los `Dockerfile` de `backend/` y `frontend/` son solo de desarrollo: código montado, `runserver` y servidor de Vite;
  - `config/settings.py` usa `DEBUG` verdadero por defecto y exige `DJANGO_SECRET_KEY` solo cuando `DEBUG` es falso;
  - `REMOTE_HOST` agrega un host HTTPS detrás de un proxy, para Tailscale;
  - el frontend llama a la API con rutas relativas (`/api`, `/_allauth`, `/accounts`), así que funciona igual detrás de cualquier proxy que sirva el mismo origen;
  - el backend no tiene `django.contrib.admin` y DRF solo entrega JSON, así que **no hay archivos estáticos de Django que servir**;
  - la key de Google Maps solo la usa el backend (`geo/google.py`).
- **Respaldos:** el usuario eligió guardarlos solo en el disco de la VM, más una copia manual a su PC cuando quiera. La cuenta de servicio de la VM no tiene permiso de escritura en Cloud Storage, y no se cambia.

## Goals / Non-Goals

**Goals:**
- Que todo lo de producción quede versionado en el repositorio, salvo los secretos, y que reconstruir el servidor desde cero sea seguir el README.
- Publicar una versión con un solo comando, que respalde la base antes de tocar nada.
- Dejar el proxy listo para que los changes de WhatsApp agreguen su webhook con una sola regla.

**Non-Goals:**
- Copias de los respaldos fuera de la VM de forma automática. La copia al PC es manual y está documentada.
- Imágenes precompiladas en un registro: se construyen en el servidor.
- Un entorno de staging.
- HTTP/3: necesita UDP 443, que el firewall de GCP no abre.

## Decisions

### 1. Un `compose.prod.yaml` independiente

Un archivo aparte en la raíz, con `name: tpvision-prod`, que se usa con `docker compose -f compose.prod.yaml`. El nombre es distinto del proyecto de desarrollo (`tpvision`), así que nunca comparten volúmenes, ni siquiera si se levantan en el mismo equipo. Tiene tres servicios:

| Servicio | Imagen | Puertos publicados | Volúmenes |
|---|---|---|---|
| `web` | Caddy con el frontend compilado dentro | 80 y 443 (TCP) | `caddy-data`, `caddy-config` |
| `backend` | Django con Gunicorn | ninguno | — |
| `db` | `postgres:19` | ninguno | `db-data` |

- Todos usan `restart: unless-stopped` y tienen healthcheck.
- `backend` espera a que `db` esté sana, y `web` espera a `backend`.
- `DJANGO_DEBUG: "false"` se fija en el `environment` del servicio y no se lee del `.env`. Así, un `.env` incompleto no puede encender la depuración en producción.

**Alternativas descartadas:**
- **Un override sobre `compose.yaml`.** El de desarrollo monta el código y publica el 5173. Anular eso con un override es frágil, y el spec exige que el entorno local no cambie.
- **Un contenedor de frontend aparte, con nginx.** Sería un servicio más solo para servir archivos estáticos, cuando Caddy ya hace de proxy y también los sirve.

### 2. Caddy como proxy, con HTTPS automático

Caddy obtiene el certificado de Let's Encrypt validando por HTTP en el puerto 80. Lo renueva solo, unos 30 días antes de vencer, y redirige HTTP a HTTPS sin configuración extra. El certificado y la cuenta ACME viven en el volumen `caddy-data`, que sobrevive a las reconstrucciones. Esto evita pedir certificados de nuevo y chocar con los límites de Let's Encrypt.

El `Caddyfile` va en `deploy/caddy/Caddyfile`, y se monta la carpeta, no el archivo: un archivo montado fija su inode y no vería la versión nueva que deja `git checkout`.

```
{
	log default {
		exclude admin.api
	}
}

{$PUBLIC_HOST} {
	encode
	@backend path /api/* /_allauth/* /accounts/*
	handle @backend {
		reverse_proxy backend:8000
	}
	handle /assets/* {
		root * /srv
		file_server
	}
	handle {
		root * /srv
		try_files {path} /index.html
		file_server
	}
}
```

- El bloque global saca del log la API de administración de Caddy, que el healthcheck de `web` consulta cada 10 s.
- `try_files` con `/index.html` hace que recargar una ruta interna, como `/pedidos`, cargue la aplicación y no un 404.
- `/assets/*` tiene su propio `handle`, sin `try_files`: un archivo inexistente, por ejemplo de una versión anterior, da 404 en vez de `index.html`.
- Encabezados:
  - HSTS de un año, sin `includeSubDomains`, porque el dominio padre es de DuckDNS;
  - `X-Content-Type-Options: nosniff`;
  - `Referrer-Policy: strict-origin-when-cross-origin`;
  - `/assets/*` con caché larga e inmutable, porque Vite pone un hash en los nombres, y solo si el archivo existe;
  - `index.html` con `no-cache`.
- Sin `email` para ACME: Let's Encrypt dejó de enviar avisos de vencimiento por correo en 2025, y la renovación es automática.
- Los changes de WhatsApp agregarán `/webhooks/*` al matcher `@backend`.

**Alternativas descartadas:**
- **nginx con certbot.** Son dos piezas, más la renovación y la recarga que hay que programar a mano.
- **Traefik.** Su configuración por etiquetas es más de lo que necesita un solo sitio.

### 3. La imagen `web` compila el frontend

`frontend/Dockerfile.prod` es multietapa:
1. `node:24-slim` ejecuta `npm ci` y `npm run build`, que incluye `tsc -b`, así que un error de tipos detiene la publicación;
2. `caddy:2` recibe `dist/` en `/srv`.

El build se hace en el servidor. La e2-medium alcanza para compilar si tiene swap; ver la decisión 9.

### 4. El backend de producción corre con Gunicorn

- `backend/Dockerfile.prod`:
  - usa la misma base `python:3.14-slim` con uv;
  - instala con `uv sync --locked --no-dev`;
  - copia el código, sin montajes;
  - corre como un usuario sin privilegios.
- `gunicorn` se agrega como dependencia de producción en `pyproject.toml`. Se instala también en desarrollo, pero ahí no se usa.
- Arranque:
  1. el script de entrada ejecuta `python manage.py migrate --noinput`;
  2. luego `exec gunicorn config.wsgi`, con 3 workers, timeout de 60 s, sin socket de control (`--no-control-socket`) y logs a stdout y stderr.
- Con 2 vCPU y la RAM compartida con PostgreSQL, 3 workers sincrónicos bastan para una o dos personas. El timeout de 60 s cubre el cálculo de rutas con Google.
- Migrar al arrancar mantiene la misma conducta que en desarrollo y cumple el paso "aplicar las migraciones" del spec. Si una migración falla, el contenedor no queda sano y el script de publicación lo informa.
- No se ejecuta `collectstatic`, porque no hay estáticos de Django.

**Alternativa descartada:** uvicorn o ASGI. La aplicación es WSGI y no usa nada asíncrono.

### 5. El modo producción en `settings.py` depende de `DEBUG`

Cuando `DJANGO_DEBUG` es falso:

- **Variables obligatorias.** Se exigen `DJANGO_SECRET_KEY` (ya se exigía), `POSTGRES_PASSWORD` y `PUBLIC_HOST`. Si falta alguna, el backend no arranca y el error nombra la variable que falta, nunca su valor.
- **Hosts permitidos.** `ALLOWED_HOSTS = [PUBLIC_HOST]` y `CSRF_TRUSTED_ORIGINS = ["https://" + PUBLIC_HOST]`. El healthcheck interno envía `Host: PUBLIC_HOST`, así que no hace falta permitir `localhost`.
- **Detrás del proxy.** `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`. Es seguro porque el backend no publica puertos y solo Caddy, desde la red interna de Docker, le habla. Caddy envía `X-Forwarded-Proto` por defecto. Así allauth arma con `https` la URI de retorno de Google.
- **Cookies seguras.** `SESSION_COOKIE_SECURE` y `CSRF_COOKIE_SECURE` quedan activas.
- **Registro de errores.** Un `LOGGING` explícito manda a la consola `django.request` desde ERROR y `django.security` desde WARNING, y llegan a `docker compose logs`. Los 401 y 403 de quien no tiene sesión, incluido el healthcheck, no se registran como errores. Sin él, Django con `DEBUG=False` solo intenta enviar los errores por correo a `ADMINS`, que no existe. Los errores 500 muestran la respuesta genérica de Django, sin trazas.

El modo de desarrollo no cambia: los valores por defecto y `REMOTE_HOST` funcionan como hoy.

**Alternativa descartada:** un `settings_prod.py` aparte. Duplicaría la configuración, y la separación por variables de entorno es la que ya usa el proyecto.

### 6. El código vive en `/opt/tpvision`

- `git clone` por HTTPS del repositorio público, en `/opt/tpvision`, con dueño `sllanoscaro`.
- El `.env` de producción queda en `/opt/tpvision/.env`, con permisos `600`. Git ya lo ignora (`.env`).
- En el repositorio se agrega `.env.prod.example`, solo con los nombres de las variables:
  - `PUBLIC_HOST`;
  - `POSTGRES_*`;
  - `DJANGO_SECRET_KEY`;
  - `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET`;
  - `GOOGLE_MAPS_API_KEY`;
  - `ALLOWED_EMAILS`.
- La clave de Django y la de PostgreSQL se generan en el servidor.
- Las credenciales de Google se toman del `.env` local y se escriben directo en el `.env` del servidor, sin pasar por el chat. La key de Maps de producción está en el `.env` local como `GOOGLE_MAPS_API_KEY_PRODUCTION` y en el servidor queda como `GOOGLE_MAPS_API_KEY`.

### 7. Respaldos con un timer de systemd en el host

- **El script** es `deploy/backup.sh`:
  1. ejecuta `docker compose exec -T db pg_dump -Fc` hacia un archivo temporal en `/var/backups/tpvision/`;
  2. solo si termina bien, lo renombra a `tpvision-AAAA-MM-DD_HHMMSS.dump`;
  3. después borra los `.dump` de más de 14 días.
- **Si `pg_dump` falla,** el script sale con error antes del borrado. Así nunca se pierden respaldos viejos por un respaldo nuevo fallido, y la falla queda en `journalctl`.
- **La programación** está en `deploy/systemd/tpvision-backup.service` y `.timer`:
  - `OnCalendar=*-*-* 04:00:00 America/Santiago`, aunque el host esté en UTC;
  - `Persistent=true`, para que se ejecute al arrancar si la VM estaba apagada a esa hora.
- **Formato custom (`-Fc`).** Viene comprimido y permite `pg_restore --clean --if-exists`.
- **Restauración,** en `deploy/restore.sh` y documentada en el README:
  1. detener `backend` y `web`;
  2. `pg_restore --clean --if-exists --no-owner` desde el archivo elegido;
  3. volver a levantar los servicios.
- **Prueba.** Se prueba en el servidor antes de cargar datos reales. Mientras la base de producción solo tenga datos de verificación, se puede restaurar sin riesgo.
- **Copia al PC.** El README documenta cómo hacerla con `scp`.

**Alternativas descartadas:**
- **Un contenedor con cron.** Agrega una imagen y otra programación. systemd ya está en el host, registra en el journal y maneja zonas horarias.
- **Cloud Storage.** El usuario lo descartó (opción B).

### 8. Publicación con `deploy/publish.sh [ref]`

Por defecto publica `origin/main`: `main` es la rama de producción y solo recibe releases desde `develop` o hotfixes. El argumento permite publicar otra rama o un commit, sobre todo para volver atrás. Hace esto:

1. anota el commit actual, para poder volver;
2. ejecuta `deploy/backup.sh`; si falla, aborta;
3. `git fetch` y `git checkout --detach <ref>`;
4. `docker compose -f compose.prod.yaml up -d --build`;
5. espera a que los tres servicios estén `healthy`, con un plazo, y recarga Caddy, porque un cambio en la carpeta montada `deploy/caddy/` no provoca que se recree `web`;
6. si alguno no queda sano, lo informa con sus últimos logs y muestra el comando para volver al commit anotado.

Volver atrás también es `publish.sh <commit-anterior>`. Si la versión fallida aplicó una migración que no se puede revertir, se restaura el respaldo del paso 2. El README lo explica.

### 9. Preparación del host

- Docker Engine y el plugin de Compose desde el repositorio apt oficial de Docker, que soporta Ubuntu 26.04 "Resolute". El servicio `docker` queda habilitado en systemd: con `restart: unless-stopped`, eso cubre el arranque tras un reinicio.
- `sllanoscaro` entra al grupo `docker`.
- `/etc/docker/daemon.json` limita los logs de los contenedores a 3 archivos de 10 MB.
- Swap de 2 GB en `/swapfile`, persistente en `/etc/fstab`, para el build del frontend y para picos de memoria.
- `git` desde apt.
- No se usa `ufw`: el firewall de GCP ya limita a 22, 80 y 443, y ningún servicio interno publica puertos.

### 10. Configuración externa

- **Google OAuth:**
  - agregar la URI de redirección `https://tpvision.duckdns.org/accounts/google/login/callback/` y el origen `https://tpvision.duckdns.org`;
  - las de localhost y Tailscale se mantienen para desarrollo.
- **Google Maps:** producción usa una key propia, restringida a Geocoding API, Routes API y la IP `34.176.208.88`. Solo la usa el backend. La key de desarrollo sigue aparte y sin cambios, para no romper la ubicación de direcciones ni las rutas en el entorno local.

## Risks / Trade-offs

- **[Respaldos solo en el disco de la VM]** Si se pierde la VM o su disco, se pierden los datos y sus respaldos. → El README documenta la copia manual al PC. Además, se recomienda programar snapshots del disco en GCP, que no tocan la VM ni sus permisos; el usuario decide si los activa.
- **[DuckDNS es un servicio gratuito de terceros]** Si cae, el dominio deja de resolver. → La IP es estática y la aplicación sigue viva. Cambiar de dominio es cambiar `PUBLIC_HOST`, el DNS y las URIs de Google y Meta.
- **[Límites de Let's Encrypt]** Varios intentos fallidos o certificados repetidos pueden bloquear la emisión por horas. → El volumen `caddy-data` persiste los certificados. La primera emisión se hace con el DNS ya verificado y el puerto 80 libre.
- **[Compilar en el servidor]** Una publicación consume CPU y memoria mientras la aplicación atiende. → Hay swap de 2 GB. Con uno o dos usuarios, el impacto es breve.
- **[Migrar al arrancar]** Si una migración falla, el backend entra en un ciclo de reinicios. → `publish.sh` lo detecta por el healthcheck, muestra los logs e indica cómo volver. El respaldo previo cubre las migraciones que no se pueden revertir.
- **[HSTS de un año]** Si el sitio deja de servir HTTPS, los navegadores no aceptan volver a HTTP. → Es lo que se busca. Se usa sin `includeSubDomains` ni `preload`.

## Migration Plan

1. Preparar el host: swap, Docker, git y límites de logs.
2. Clonar en `/opt/tpvision` y crear el `.env` desde `.env.prod.example`.
3. `docker compose -f compose.prod.yaml up -d --build` y comprobar:
   - el certificado;
   - la redirección de HTTP;
   - que los puertos 5432 y 8000 estén cerrados desde afuera.
4. Registrar la URI de Google y probar el inicio de sesión.
5. Instalar el timer de respaldos. Probar un respaldo, la retención y una restauración con datos de verificación, y dejar la base vacía.
6. Probar un reinicio de la VM y la caída de un contenedor.
7. Cargar los datos reales con el administrador, lo que incluye el historial de REQ-05.

Para volver atrás en el primer despliegue: `docker compose -f compose.prod.yaml down`. No hay datos que proteger hasta el paso 7.
