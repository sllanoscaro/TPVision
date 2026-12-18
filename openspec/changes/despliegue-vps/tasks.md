# Tasks

## 1. Preparación

- [x] 1.1 Trabajar en la rama `feature/despliegue-vps`, creada desde `develop` según Gitflow. Verificar con `git branch --show-current`

## 2. Modo producción en el backend

- [x] 2.1 Agregar `gunicorn` a las dependencias de `backend/pyproject.toml` y actualizar `uv.lock`. Verificar con `uv lock --check` y con `uv run gunicorn --version` dentro del contenedor de desarrollo
- [x] 2.2 En `config/settings.py`, con `DJANGO_DEBUG` falso:
  - exigir `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` y `PUBLIC_HOST`, con un error que nombre solo la variable que falta;
  - `ALLOWED_HOSTS = [PUBLIC_HOST]` y `CSRF_TRUSTED_ORIGINS` con `https://PUBLIC_HOST`;
  - `SECURE_PROXY_SSL_HEADER`;
  - cookies de sesión y CSRF `Secure`;
  - un `LOGGING` que mande a la consola `django.request` desde ERROR y `django.security` desde WARNING.

  Verificar con pruebas pytest que cargan la configuración en un subproceso con variables controladas:
  - falta cada variable obligatoria y el mensaje no incluye valores de otros secretos;
  - un Host distinto de `PUBLIC_HOST` recibe 400;
  - las cookies salen con `Secure`;
  - un error 500 responde sin traza y queda en el log;
  - sin `DJANGO_DEBUG`, la configuración de desarrollo queda igual que antes.
- [x] 2.3 Crear `.env.prod.example` con los nombres de las variables de producción y una línea de explicación por cada una, sin valores secretos. Verificar con `git check-ignore` que `.env` sigue ignorado y que `.env.prod.example` no lo está
- [x] 2.4 Verificar que todo el backend pasa con `docker compose exec backend uv run pytest`

## 3. Imágenes y compose de producción

- [x] 3.1 Crear `backend/Dockerfile.prod`:
  - `uv sync --locked --no-dev`, sin montajes y con un usuario sin privilegios;
  - un script de entrada que ejecute `migrate --noinput` y luego `exec gunicorn config.wsgi` con 3 workers, timeout de 60 s y logs a stdout y stderr;
  - un `.dockerignore` para `backend/` que deje fuera `.venv`, `__pycache__` y `data/`.

  Verificar con `docker build -f backend/Dockerfile.prod backend` y con `docker run --rm <imagen> id -u` distinto de 0
- [x] 3.2 Crear `frontend/Dockerfile.prod`: una etapa `node:24-slim` con `npm ci` y `npm run build`, y una etapa `caddy:2` con `dist/` en `/srv`. Agregar un `.dockerignore` que deje fuera `node_modules`, `dist` y `coverage`. Verificar con `docker build -f frontend/Dockerfile.prod frontend` y que `/srv/index.html` y `/srv/assets/` existen en la imagen
- [x] 3.3 Crear `deploy/caddy/Caddyfile` según el diseño:
  - el sitio `{$PUBLIC_HOST}`;
  - `encode`;
  - el matcher `@backend` para `/api/*`, `/_allauth/*` y `/accounts/*`;
  - el sitio estático con `try_files {path} /index.html`;
  - encabezados de seguridad, HSTS de un año y caché de `/assets/*` e `index.html`.

  Verificar con `docker run --rm -v ./deploy/caddy/Caddyfile:/etc/caddy/Caddyfile -e PUBLIC_HOST=example.com caddy:2 caddy validate --config /etc/caddy/Caddyfile`
- [x] 3.4 Crear `compose.prod.yaml`:
  - `name: tpvision-prod` y los servicios `web`, `backend` y `db`;
  - solo `web` publica 80 y 443 (TCP);
  - `restart: unless-stopped` y healthchecks en los tres; el de `backend` envía `Host: $PUBLIC_HOST`;
  - `DJANGO_DEBUG: "false"` fijo en `environment`;
  - los volúmenes `db-data`, `caddy-data` y `caddy-config`;
  - `depends_on` con `service_healthy`.

  Verificar con `docker compose -f compose.prod.yaml config`, que debe terminar sin errores y sin puertos publicados en `backend` ni `db`, sin mostrar los valores del `.env`
- [x] 3.5 Verificar que el entorno local no cambió: `compose.yaml` sin diferencias respecto de `develop`, los contenedores de desarrollo siguen respondiendo en `http://localhost:5173` y por Tailscale, y la recarga automática del frontend sigue funcionando. No detener los contenedores de desarrollo durante esta tarea

## 4. Preparación del servidor

- [x] 4.1 Crear un swap de 2 GB en `/swapfile`, persistente en `/etc/fstab`. Verificar con `swapon --show` y que sigue activo tras el reinicio de la tarea 8.1
- [x] 4.2 Instalar Docker Engine y el plugin de Compose desde el repositorio apt oficial de Docker, e instalar `git`. Habilitar el servicio `docker`, agregar `sllanoscaro` al grupo `docker` y limitar los logs en `/etc/docker/daemon.json` a 3 archivos de 10 MB. Verificar con `docker run --rm hello-world` sin `sudo`, con `systemctl is-enabled docker` y con `docker info` mostrando el límite de logs
- [x] 4.3 Subir `feature/despliegue-vps` a origin y clonar el repositorio por HTTPS en `/opt/tpvision`, con dueño `sllanoscaro`, en la rama `feature/despliegue-vps`. Verificar con `git -C /opt/tpvision log -1`

## 5. Primer despliegue con HTTPS

- [x] 5.1 Crear `/opt/tpvision/.env` a partir de `.env.prod.example`, con permisos `600`:
  - generar en el servidor la clave de Django y la de PostgreSQL;
  - copiar del `.env` local las credenciales de Google y `GOOGLE_MAPS_API_KEY_PRODUCTION`, esta última como `GOOGLE_MAPS_API_KEY`, sin mostrarlas en el chat ni en logs;
  - `PUBLIC_HOST=tpvision.duckdns.org` y `ALLOWED_EMAILS` con los correos actuales.

  Verificar con `stat -c %a .env` (debe dar `600`) y que `docker compose -f compose.prod.yaml config` no reporta variables faltantes
- [x] 5.2 Levantar con `docker compose -f compose.prod.yaml up -d --build`. Verificar que los tres servicios quedan `healthy` y que los logs de Caddy muestran el certificado obtenido para `tpvision.duckdns.org`
- [x] 5.3 Verificar desde este PC:
  - `https://tpvision.duckdns.org/` responde con un certificado válido de Let's Encrypt (`curl -v`);
  - `http://tpvision.duckdns.org/pedidos` redirige con 308 a HTTPS;
  - los encabezados HSTS, `nosniff` y de caché están presentes;
  - una solicitud con otro Host (`curl --resolve`) no llega a la aplicación;
  - los puertos 5432 y 8000 de `34.176.208.88` no responden (`nc -zv`).
- [x] 5.4 El usuario agrega en Google Cloud la URI de redirección `https://tpvision.duckdns.org/accounts/google/login/callback/` y el origen `https://tpvision.duckdns.org`. Verificar que el usuario inicia sesión en producción con un correo autorizado, que un correo no autorizado es rechazado y que las cookies `sessionid` y `csrftoken` tienen `Secure` (herramientas del navegador)
- [x] 5.5 Verificar con Playwright en producción:
  - la pantalla de ingreso carga sin errores de consola;
  - recargar una ruta interna, como `/pedidos`, lleva a la pantalla de ingreso y no a un 404;
  - `/api/me/` sin sesión responde 401 o 403.
- [x] 5.6 Verificar que la base de producción parte vacía: sin productos, clientes, pedidos ni movimientos, con `manage.py shell` en el contenedor y en la interfaz tras iniciar sesión. Luego crear un cliente de prueba con dirección, comprobar que queda ubicado en el mapa y borrarlo
- [x] 5.7 Documentar en el README, sección "Producción":
  - la arquitectura;
  - la preparación del servidor;
  - el `.env` de producción;
  - el primer despliegue;
  - la configuración de Google OAuth y de la key de Maps;
  - los comandos útiles: logs, estado y `manage.py`.

  Verificar que los comandos documentados coinciden con los ejecutados en las tareas 4 y 5

## 6. Respaldos y restauración

- [x] 6.1 Crear `deploy/backup.sh`:
  - `pg_dump -Fc` hacia un temporal en `/var/backups/tpvision/`, que se renombra a `tpvision-AAAA-MM-DD_HHMMSS.dump` solo si termina bien;
  - después borra los `.dump` de más de 14 días;
  - sale con error sin borrar nada si `pg_dump` falla.

  Verificar en el servidor:
  - una ejecución crea el archivo;
  - un `.dump` con fecha de 15 días (`touch -d`) se borra y uno de 13 días se conserva;
  - con `db` detenido, el script sale con error y no borra los respaldos existentes.
- [x] 6.2 Crear `deploy/systemd/tpvision-backup.service` y `tpvision-backup.timer`, con `OnCalendar=*-*-* 04:00:00 America/Santiago` y `Persistent=true`, e instalarlos en el servidor. Verificar con `systemctl list-timers`, que debe mostrar la próxima ejecución a las 04:00 de Chile, y con `systemctl start tpvision-backup.service`, que debe crear un respaldo y registrarlo en `journalctl -u tpvision-backup`
- [x] 6.3 Crear `deploy/restore.sh <archivo>`:
  1. pide confirmación;
  2. detiene `backend` y `web`;
  3. ejecuta `pg_restore --clean --if-exists --no-owner`;
  4. vuelve a levantar los servicios y espera a que estén sanos.

  Verificar en el servidor:
  1. cargar datos de verificación, por ejemplo un producto;
  2. respaldar;
  3. borrarlos o modificarlos;
  4. restaurar y comprobar en la interfaz que volvieron;
  5. dejar la base vacía otra vez.
- [x] 6.4 Documentar en el README los respaldos: dónde quedan, la retención, cómo revisar el timer, la restauración paso a paso, la copia manual al PC con `scp` y la recomendación opcional de snapshots del disco en GCP. Verificar que los comandos documentados son los usados en 6.1 a 6.3

## 7. Publicación de versiones

- [x] 7.1 Crear `deploy/publish.sh [ref]`, con `origin/main` por defecto (al principio era `origin/develop`; cambió cuando `main` pasó a ser la rama de producción):
  1. anota el commit actual;
  2. ejecuta `backup.sh` y aborta si falla;
  3. `git fetch` y `checkout --detach <ref>`;
  4. `up -d --build`;
  5. espera con un plazo a que los servicios estén `healthy`.

  Si alguno no queda sano, muestra sus últimos logs y el comando para volver al commit anotado. Verificar en el servidor:
  - publicar un commit nuevo de `feature/despliegue-vps` deja los servicios sanos y los datos intactos;
  - publicar el commit anterior vuelve atrás;
  - con un plazo artificialmente corto, o con el backend forzado a fallar, el script informa la falla y el comando de vuelta.
- [x] 7.2 Documentar en el README la publicación de versiones y la vuelta atrás, incluido el caso de una migración que no se puede revertir, que se resuelve restaurando el respaldo previo. Verificar que coincide con el comportamiento de 7.1

## 8. Verificación integral

- [x] 8.1 Reiniciar la VM (`sudo reboot`). Verificar que, sin intervención, la aplicación vuelve a responder por HTTPS, los tres servicios quedan `healthy`, el swap está activo y el timer de respaldos sigue programado
- [x] 8.2 Matar desde el host el proceso principal del contenedor `backend` (`kill -9` del PID de `docker inspect`). Verificar que el contenedor se vuelve a levantar solo y queda `healthy`
- [x] 8.3 El usuario crea una key de Google Maps solo para producción, restringida a Geocoding API, Routes API y la IP `34.176.208.88`, y la deja en el `.env` local como `GOOGLE_MAPS_API_KEY_PRODUCTION`. Verificar que desde el servidor responden Geocoding (`OK`) y Routes (`ROUTE_EXISTS`), y que desde otra IP Google la rechaza con `REQUEST_DENIED`. La ubicación de un cliente en la interfaz de producción se prueba en la tarea 5.6
- [x] 8.4 Verificar que el entorno local sigue funcionando con `docker compose exec backend uv run pytest` y `docker compose exec frontend npm test`, y que `openspec validate despliegue-vps --strict` pasa

## Workflow follow-up

- Integrar `feature/despliegue-vps` en `develop`, hacer el primer release a `main` y, en el servidor, publicar `origin/main` con `deploy/publish.sh`.
- Archivar el change `despliegue-vps` y verificar que se crea la spec `deployment`.
- Con el administrador, cargar en producción los productos, los clientes y el historial de ventas de REQ-05 (`import_sales_history --dry-run` y luego la carga real).
- Seguir con el change `avisos-de-pedidos-whatsapp`, que agrega `/webhooks/*` al matcher `@backend` del Caddyfile.
