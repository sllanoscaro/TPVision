# TPVision

Plataforma de gestión de ventas, inventario y despachos para un negocio de venta de pellets (proyecto ICC718). Contexto completo en [`contexto_inicial.md`](contexto_inicial.md).

| Parte | Tecnología |
| :---- | :--------- |
| Frontend | React 19 + TypeScript, Vite 8, React Router |
| Backend | Django 6.1 + Django REST Framework, gestionado con UV (Python 3.14) |
| Autenticación | django-allauth (modo headless) con Google OAuth |
| Base de datos | PostgreSQL 19 |
| Entorno | Docker Compose: local (`compose.yaml`) y producción con Caddy y Gunicorn (`compose.prod.yaml`) |

## Qué incluye

- **Acceso** con la cuenta de Google, limitado a los correos de `ALLOWED_EMAILS`.
- **Clientes:** registro con celular chileno único (se normaliza a `+569XXXXXXXX`), dirección, comuna (Temuco o Padre Las Casas) y horario habitual de entrega; búsqueda por nombre o celular; desactivación de clientes con pedidos. La dirección se ubica con Google y se confirma con una previsualización antes de guardarla; si Google no la encuentra, queda con ubicación pendiente y se puede filtrar para corregirla.
- **Inventario:** catálogo de productos (marca, peso por bolsa y precio) y control de stock en bolsas. Cada producto muestra cuántas bolsas hay en bodega, cuántas comprometen los pedidos Confirmados y Reprogramados, y cuántas quedan disponibles. El stock sube con los cargamentos, se corrige con ajustes por conteo y baja cuando un pedido sale a reparto. Confirmar un pedido sin stock suficiente avisa cuántas bolsas faltan y permite confirmar igual, y el historial del pedido lo registra.
- **Pedidos:** líneas de productos con el precio del momento, cargo por despacho configurable y ajuste; estados Pendiente → Confirmado → En reparto → Entregado → Finalizado (más Cancelado y Reprogramado), pago independiente del estado, finalización automática al quedar entregado y pagado, e historial de cada cambio.
- **Rutas:** origen de los despachos, precio del diésel y vehículos (capacidad y rendimiento); generación de la ruta de un día con los pedidos Confirmados, ordenados por franja y cercanía; sugerencia de vehículo según la carga; reordenar, quitar y agregar paradas; kilómetros y costo de combustible estimados; reparto con enlaces a Google Maps, marca de entregado o no entregado por parada, y al terminar, costo, cobrado y diferencia.
- **Proyección:** cuántas bolsas se venderían en los próximos 30 días, con su rango, el desglose entre lo comprometido en pedidos y lo estimado según el historial, una explicación del criterio usado y la comparación con las bolsas en bodega (cuántas faltarían o sobrarían). El historial previo al sistema se carga una vez desde un CSV; después, las entregas registradas lo alimentan solas.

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
   - `GOOGLE_MAPS_API_KEY` (opcional): ver [Google Maps](#google-maps). Sin ella el resto de la aplicación funciona, pero las direcciones quedan con ubicación pendiente y no se pueden generar rutas, porque el origen necesita estar ubicado.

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

## Acceso remoto (Tailscale)

Para entrar desde otro dispositivo sin dejar la aplicación abierta a internet. [Tailscale](https://tailscale.com/) une tus dispositivos en una red privada y `tailscale serve` publica `localhost:5173` solo dentro de ella, por HTTPS y con un nombre fijo. Los contenedores siguen corriendo en este equipo, con la misma recarga automática.

1. Instalar Tailscale en este equipo e iniciar sesión:

   ```bash
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up
   ```

   Instalarlo también en el dispositivo desde el que se va a entrar (celular o notebook), con la misma cuenta.

2. En la [consola de Tailscale](https://login.tailscale.com/admin/dns), sección **DNS**, dejar activado **MagicDNS** y activar **HTTPS Certificates**.

3. Publicar Vite dentro de la red privada (queda activo en segundo plano, también tras reiniciar):

   ```bash
   sudo tailscale serve --bg 5173
   ```

   El comando muestra la dirección, del tipo `https://mi-pc.tail1234.ts.net`. Para verla de nuevo: `tailscale serve status`. Para dejar de publicar: `sudo tailscale serve --https=443 off`.

4. Poner ese nombre, sin `https://` ni barra, en `.env` y recrear los servicios:

   ```bash
   REMOTE_HOST=mi-pc.tail1234.ts.net
   ```

   ```bash
   docker compose up -d
   ```

   Con esto Vite acepta ese host, Django lo admite en `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS`, y la URI de retorno de Google se arma con `https`.

5. En el cliente OAuth de Google Cloud Console (ver [Credenciales de Google](#credenciales-de-google)) agregar, sin borrar los de `localhost`:
   - Orígenes autorizados de JavaScript: `https://mi-pc.tail1234.ts.net`
   - URI de redireccionamiento autorizados: `https://mi-pc.tail1234.ts.net/accounts/google/login/callback/`

   Google puede tardar unos minutos en aplicar el cambio.

El equipo tiene que quedar encendido y sin suspenderse. Si Google responde `redirect_uri_mismatch` con una URI que empieza con `http://`, `REMOTE_HOST` no coincide con el host por el que se entra o no se recrearon los servicios.

## Google Maps

Las direcciones se ubican con **Geocoding API** y los kilómetros de las rutas se calculan con **Routes API** (`computeRouteMatrix`). Las llamadas las hace el backend con una key de servidor; el navegador nunca la recibe. Los enlaces "Ver en Google Maps" y "Abrir en Google Maps" usan Maps URLs, que no necesitan key ni tienen costo.

Para obtener la key, en el mismo proyecto de Google Cloud de las credenciales de Google (los nombres de menús y botones son los de la consola en inglés):

1. Asociar una cuenta de facturación al proyecto: Google Maps Platform la exige. No hay un crédito mensual general; cada servicio trae su propio uso mensual sin costo (por ejemplo, 10.000 eventos al mes en los servicios "Essentials" de Routes, como Compute Route Matrix). Los montos vigentes están en la lista de precios de Google Maps Platform.
2. Abrir la página de **Geocoding API** y la de **Routes API** en la consola y hacer clic en **Enable** en cada una (si dice **Manage**, ya estaba habilitada).
3. En **Google Maps Platform > Keys & Credentials**, hacer clic en **Create credentials > API key** y, en **Select API restrictions**, dejar solo **Geocoding API** y **Routes API**. Luego **Create**.
   - Restricción de aplicación: Google recomienda restringir las keys de servidor por **IP addresses**, con la IP pública con que el servidor sale a internet. En un servidor con IP fija, usarla siempre. En desarrollo local con una IP que cambia, se puede dejar sin restricción de aplicación, pero entonces la key solo queda protegida por la restricción de API y las cuotas del paso 4: cualquier uso indebido se cobra al proyecto, así que no debe salir del `.env`.
4. Limitar el gasto:
   - En **Google Maps Platform > Quotas**, elegir cada API, la cuota por día, **Edit**, un valor bajo y **Submit request**. Las cuotas diarias se reinician a medianoche, hora del Pacífico. Esto es lo que corta el uso.
   - En **Facturación**, crear un presupuesto bajo con alerta por correo. El presupuesto solo avisa: no detiene el uso.
5. Agregar la key a `.env` sin que quede a la vista ni en el historial (zsh; en bash, `read -rsp "Pega la API key: " KEY`), y recrear el backend:

   ```zsh
   read -rs "KEY?Pega la API key: " && printf '\nGOOGLE_MAPS_API_KEY=%s\n' "$KEY" >> .env && unset KEY
   docker compose up -d --force-recreate backend
   ```

6. Probar la key con una solicitud hecha a mano desde el contenedor del backend (no trae `curl`; la key se lee del entorno del contenedor). Debe imprimir `OK` y la dirección encontrada; con `REQUEST_DENIED`, el mensaje que la acompaña indica el motivo (API sin habilitar, key restringida o facturación):

   ```bash
   docker compose exec backend uv run python -c "import os,json,urllib.request,urllib.parse; q=urllib.parse.urlencode({'address':'Av. Alemania 0671, Temuco','components':'country:CL','language':'es','key':os.environ['GOOGLE_MAPS_API_KEY']}); r=json.load(urllib.request.urlopen('https://maps.googleapis.com/maps/api/geocode/json?'+q,timeout=10)); print(r['status'], r.get('error_message',''), [x['formatted_address'] for x in r.get('results',[])][:1])"
   ```

   Y con el código de la aplicación (si falta la key o Google la rechaza, muestra `MapsUnavailable` con el motivo):

   ```bash
   docker compose exec backend uv run python manage.py shell -c "from geo.google import geocode; print(geocode('Av. Alemania 0671', 'Temuco'))"
   ```

### Clientes que ya existían

Los clientes registrados antes de esta versión quedan con ubicación pendiente. Para ubicarlos una vez (y copiar la ubicación a sus pedidos Pendientes y Confirmados con la misma dirección):

```bash
docker compose exec backend uv run python manage.py geocode_pending_customers
```

El comando no acepta resultados de otra comuna: los que Google no logra ubicar siguen pendientes y se corrigen desde **Clientes**, con el filtro "Solo con ubicación pendiente". Si Google no responde, se puede volver a ejecutar sin problemas.

## Stock

**Primer uso:** al instalar esta versión, el valor en bodega parte de cero menos las bolsas de los pedidos que ya salieron a reparto, así que puede verse negativo. Lo primero es contar las bolsas que hay en bodega y registrar el conteo de cada producto con **Inventario → Ajustar stock** (o "Contar" en su tarjeta): el ajuste guarda la diferencia entre lo contado y lo que esperaba el sistema, y deja el valor en bodega igual a lo contado.

Las cifras se calculan en cada consulta, nunca se guardan:

- **En bodega** = cargamentos + ajustes − bolsas de los pedidos En reparto, Entregado y Finalizado.
- **Comprometido** = bolsas de los pedidos Confirmados y Reprogramados.
- **Disponible** = en bodega − comprometido. Puede ser negativo.

Los cargamentos y ajustes no se editan ni se borran: uno mal ingresado se anula y se vuelve a registrar. Un producto con pedidos o movimientos de stock no se puede eliminar, solo desactivar.

API (app `inventory`, requiere sesión):

| Método y ruta | Uso |
| :------------ | :-- |
| `GET /api/inventory/stock/` | Cifras de cada producto: `in_warehouse`, `committed`, `available` y `dispatched` (bolsas que salieron en pedidos) |
| `POST /api/inventory/shipments/` | Registrar un cargamento: `arrival_date` (no futura) y `lines` con `product` y `quantity` |
| `POST /api/inventory/shipments/<id>/void/` | Anular un cargamento |
| `POST /api/inventory/adjustments/` | Registrar un conteo: `product`, `counted`, `expected` (lo que se mostraba en bodega) y `note` opcional. Responde 409 `stock_changed` si el stock cambió mientras se contaba |
| `POST /api/inventory/adjustments/<id>/void/` | Anular un ajuste |
| `GET /api/inventory/movements/?limit=20&offset=0` | Cargamentos y ajustes, del más reciente al más antiguo, con `has_more` |

En pedidos, confirmar (`POST /api/orders/<id>/transition/`) o guardar más bolsas (`PATCH /api/orders/<id>/`) sin stock suficiente responde 409 `insufficient_stock` con los faltantes por producto (`shortages`); repetir la operación con `"allow_shortage": true` la completa. `GET /api/orders/?product=<id>` filtra los pedidos que incluyen un producto.

## Proyección de ventas

La sección **Proyección** estima cuántas bolsas se venderán en los próximos 30 días (desde hoy, incluido, en hora de Chile). Es un cálculo por niveles, sin modelos de IA, en `backend/forecast/projection.py`.

### Historial previo al sistema

Las ventas anteriores al sistema se cargan una vez, como totales por período, desde un CSV que se arma con el administrador (planilla y registros de compras). Solo se guardan totales: ni clientes ni ventas individuales.

Formato (UTF-8, con o sin BOM; separador coma; fechas `AAAA-MM-DD`, ambas incluidas):

```csv
desde,hasta,bolsas,nota
2026-01-20,2026-02-14,1368,Lote 1
2026-02-15,2026-03-10,900,Lote 2
2026-03-11,2026-03-31,0,Sin ventas
```

- Una fila por período, con las bolsas vendidas en total entre ambas fechas. La nota es opcional; si lleva comas, va entre comillas.
- Los períodos deben quedar contiguos: sin traslapes ni días sin cubrir entre la primera y la última fecha. Un período sin ventas se indica con 0 bolsas.
- La fecha `hasta` debe ser anterior a hoy. La última fecha del historial es la **fecha de corte**: hasta ese día manda el historial y, desde el día siguiente, los pedidos del sistema. El CSV debe llegar hasta el día anterior al uso real del sistema, y antes de ese uso hay que eliminar o cancelar los pedidos de prueba posteriores al corte.
- El archivo se guarda en `backend/data/` (ignorada por git: contiene cifras del negocio), que en el contenedor es `/app/data/`.

```bash
# Revisar sin guardar: valida y muestra las bolsas por mes
docker compose exec backend uv run python manage.py import_sales_history /app/data/historial.csv --dry-run

# Cargar: reemplaza todo el historial anterior
docker compose exec backend uv run python manage.py import_sales_history /app/data/historial.csv
```

Si el archivo tiene errores, el comando los informa todos, con su número de fila (el encabezado es la fila 1), y no modifica el historial. Corregir el CSV y volver a cargarlo da siempre el mismo resultado.

### Cómo se calcula

1. **Bolsas vendidas por día.** Hasta la fecha de corte, cada período del historial se reparte en partes iguales entre sus días. Después, cuentan las bolsas de los pedidos Entregados y Finalizados, según el día real de entrega. La serie empieza en la primera fecha del historial o, sin historial, en la primera entrega. Un período tiene datos solo si todos sus días son anteriores a hoy y posteriores o iguales al inicio de la serie.
2. **Comprometido:** bolsas de los pedidos Confirmados y Reprogramados con entrega hasta el último día de la ventana, incluidos los atrasados. Los Pendientes no cuentan.
3. **Estimado según el año anterior:** lo vendido en los 30 días que empiezan 52 semanas antes de hoy, multiplicado por el factor de crecimiento: las ventas de las 13 semanas que terminan ayer divididas por las de esas mismas semanas un año antes. Si no se puede medir (sin datos o sin ventas un año antes), el factor es 1.
4. **Estimado según el ritmo reciente:** el promedio diario de las 6 semanas que terminan ayer, por 30.
5. **Proyección:** se usa el estimado del año anterior si existe y, si no, el del ritmo reciente. La proyección es el mayor entre ese estimado y el comprometido. Si existen ambos estimados, se muestran como rango (nunca por debajo del comprometido). Sin ningún estimado, la proyección es solo el comprometido y la pantalla avisa que no hay datos suficientes.
6. **Stock:** la proyección se compara con la suma de las bolsas **en bodega** (no con el disponible, porque la proyección ya incluye lo comprometido). Si algún producto tiene bolsas en bodega negativas, se advierte que el stock no está al día.

Parámetros (constantes en `projection.py`): ventana de 30 días, año anterior a 364 días (52 semanas, para comparar los mismos días de la semana), ritmo reciente de 42 días y factor de crecimiento sobre 91 días. Los cálculos usan fracciones exactas; solo se redondean las cifras informadas, hacia arriba en ,5 (2,5 → 3).

**Limitaciones:** el historial reconstruido aplana los picos dentro de cada período; con menos de un año de datos solo hay ritmo reciente, que no anticipa la temporada; las ventas que no se registren como entregas en el sistema no cuentan; y un pedido comprometido puede cancelarse. Con al menos dos temporadas de datos (alrededor de 2028) se podría pasar a un modelo estacional, como Holt-Winters, reemplazando solo `project()`.

API (app `forecast`, requiere sesión):

| Método y ruta | Uso |
| :------------ | :-- |
| `GET /api/forecast/` | Ventana (`window`), `projection`, `range` (o `null`), `committed` (`bags`, `orders`), `estimate` (`bags`, `method`: `last_year` o `recent`, o `null`), el detalle de cada criterio (`last_year` con `growth_factor`, `recent`: bolsas estimadas, vendidas y período, o `null`) y `stock` (`in_warehouse`, `difference` = proyección − en bodega, `stale`) |

## Producción

La aplicación de producción corre en una instancia de Compute Engine en GCP (e2-medium, Ubuntu 26.04, zona `southamerica-west1-b`, IP estática `34.176.208.88`), en **https://tpvision.duckdns.org**. El dominio es un subdominio gratuito de [DuckDNS](https://www.duckdns.org/) que apunta a esa IP; como la IP es estática, no necesita el actualizador de DuckDNS.

### Arquitectura

`compose.prod.yaml` (proyecto `tpvision-prod`, separado del de desarrollo) levanta tres servicios:

| Servicio | Qué hace | Puertos publicados |
| :------- | :------- | :----------------- |
| `web` | Caddy: saca y renueva solo el certificado de Let's Encrypt, redirige HTTP a HTTPS, sirve el frontend compilado y reenvía `/api`, `/_allauth` y `/accounts` al backend (`deploy/caddy/Caddyfile`) | 80 y 443 |
| `backend` | Django con Gunicorn (`backend/Dockerfile.prod`). Aplica las migraciones al arrancar | ninguno |
| `db` | PostgreSQL 19, con los datos en el volumen `tpvision-prod_db-data` | ninguno |

- Los tres se reinician solos (`restart: unless-stopped`) y tienen healthcheck. El servicio `docker` arranca con el servidor, así que todo vuelve tras un reinicio.
- `DJANGO_DEBUG` queda fijo en `false` en `compose.prod.yaml`. En ese modo, Django exige `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` y `PUBLIC_HOST` (si falta alguna, no arranca y el log dice cuál), acepta solo `PUBLIC_HOST`, emite cookies `Secure` y registra los errores 500 en `docker compose logs`.
- El firewall de GCP deja pasar solo 22, 80 y 443. La base de datos y Gunicorn no son alcanzables desde internet.
- El código vive en `/opt/tpvision` (clon del repositorio por HTTPS) y los secretos en `/opt/tpvision/.env` (permisos `600`, fuera de git).

### Preparación del servidor (una vez)

Por SSH, con el usuario administrador de la VM:

```bash
# Swap de 2 GB (para compilar el frontend y absorber picos)
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo "/swapfile none swap sw 0 0" | sudo tee -a /etc/fstab

# Docker Engine y Compose desde el repositorio oficial de Docker, y git
sudo apt-get update && sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources <<FIN
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
FIN
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# Logs de contenedores limitados a 3 archivos de 10 MB
echo '{ "log-driver": "json-file", "log-opts": { "max-size": "10m", "max-file": "3" } }' | sudo tee /etc/docker/daemon.json
sudo systemctl enable --now docker && sudo systemctl restart docker
sudo usermod -aG docker "$USER"     # cerrar y abrir la sesión SSH para que tome el grupo

# Código
sudo install -d -o "$USER" -g "$USER" /opt/tpvision
git clone https://github.com/sllanoscaro/TPVision.git /opt/tpvision
```

### El `.env` de producción

```bash
cd /opt/tpvision
cp .env.prod.example .env && chmod 600 .env
```

Completarlo según los comentarios de `.env.prod.example`:

- `POSTGRES_PASSWORD` y `DJANGO_SECRET_KEY`: claves nuevas, generadas en el servidor y distintas de las locales, por ejemplo con `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`.
- `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET`: las del cliente OAuth de siempre.
- `GOOGLE_MAPS_API_KEY`: la key **de producción** (ver abajo), no la de desarrollo.
- `ALLOWED_EMAILS`: los correos con acceso.

Editarlo con `nano .env`, para que los secretos no queden en el historial de la terminal.

### Google OAuth y Maps en producción

- **OAuth:** en el mismo cliente web de [Credenciales de Google](#credenciales-de-google), agregar el origen `https://tpvision.duckdns.org` y la URI de redireccionamiento `https://tpvision.duckdns.org/accounts/google/login/callback/` (con la barra final). Las de `localhost` y Tailscale se mantienen para desarrollar. Cada correo de `ALLOWED_EMAILS` debe estar también entre los usuarios de prueba.
- **Maps:** producción usa una key propia, restringida a **Geocoding API** y **Routes API** y, en *Application restrictions*, a la IP `34.176.208.88`. La key de desarrollo queda aparte y sin restricción por IP, para no romper el entorno local. Las cuotas y el presupuesto del proyecto cubren a ambas.

### Primer despliegue

```bash
cd /opt/tpvision
docker compose -f compose.prod.yaml up -d --build
docker compose -f compose.prod.yaml ps          # los tres deben quedar "healthy"
docker compose -f compose.prod.yaml logs web | grep "certificate obtained"
```

Caddy obtiene el certificado en unos segundos, validando por el puerto 80: el DNS debe apuntar ya a la IP y el puerto 80 debe estar libre. El certificado queda en el volumen `tpvision-prod_caddy-data`, que no se debe borrar (pedirlo muchas veces choca con los límites de Let's Encrypt).

La base parte vacía: los productos, los clientes y el historial de ventas se cargan en producción. Los datos de prueba del entorno local no se migran.

Luego instalar los respaldos (ver [Respaldos](#respaldos)).

### Comandos útiles

En `/opt/tpvision`:

```bash
docker compose -f compose.prod.yaml ps                      # estado y salud
docker compose -f compose.prod.yaml logs -f --tail 100 backend
docker compose -f compose.prod.yaml exec backend python manage.py <comando>
docker compose -f compose.prod.yaml restart backend         # p. ej. tras editar .env
```

Tras editar `.env`, recrear el servicio afectado para que lea los valores nuevos: `docker compose -f compose.prod.yaml up -d backend`.

### Publicar una versión

```bash
cd /opt/tpvision
deploy/publish.sh                 # publica origin/main (lo normal)
deploy/publish.sh 2b6f927         # un commit: sirve para volver atrás
```

Producción publica solo `main`. Una versión llega ahí con un release: un merge de `develop` en `main` (o un `hotfix/*`), y después se ejecuta `deploy/publish.sh` en el servidor. El despliegue es manual: no hay CD. Ver [Ramas y entornos](#ramas-y-entornos).

El script:

1. se niega a seguir si hay cambios sin commit en `/opt/tpvision`;
2. hace un respaldo previo y aborta si falla;
3. trae el código (`git fetch`) y se ubica en el commit pedido (`checkout --detach`);
4. reconstruye y levanta (`up -d --build --wait`), lo que aplica las migraciones al arrancar el backend, y espera hasta 5 minutos (`WAIT_TIMEOUT`, en segundos) a que los tres servicios queden sanos;
5. recarga Caddy, por si cambió `deploy/caddy/Caddyfile`: la carpeta se monta en el contenedor y un cambio en ella no provoca que se recree `web`.

Si alguno no queda sano, muestra el estado, los últimos logs de cada servicio y los dos comandos para volver: `deploy/publish.sh <commit anterior>` y, si la versión fallida aplicó migraciones que no se pueden revertir, `deploy/restore.sh <respaldo del paso 2>`.

`publish.sh` se ejecuta tal como estaba antes de publicar: si la versión publicada lo modifica, el cambio rige desde la publicación siguiente. Si el servidor está en una versión que todavía no tiene `deploy/publish.sh`, traerlo una vez con `git pull`.

### Respaldos

- **Qué y cuándo:** `deploy/backup.sh` hace un `pg_dump` (formato custom, comprimido) todos los días a las **04:00 de Chile**, con un timer de systemd (`tpvision-backup.timer`). Si el servidor estaba apagado a esa hora, se ejecuta al arrancar. `publish.sh` también respalda antes de cada publicación.
- **Dónde:** `/var/backups/tpvision/tpvision-AAAA-MM-DD_HHMMSS.dump`, solo legible por el administrador. Se escriben primero en un temporal y se renombran solo si `pg_dump` terminó bien.
- **Retención:** se borran los de 14 días o más, siempre después de un respaldo exitoso. Si un respaldo falla, no se borra nada y la falla queda en el journal.

Instalación (una vez):

```bash
cd /opt/tpvision
sudo install -d -o "$USER" -g "$USER" -m 700 /var/backups/tpvision
sudo install -m 644 deploy/systemd/tpvision-backup.service deploy/systemd/tpvision-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now tpvision-backup.timer
```

El servicio corre como `sllanoscaro` (`User=` en `tpvision-backup.service`); si el administrador es otro, cambiarlo antes de instalar.

Revisión:

```bash
systemctl list-timers tpvision-backup.timer       # próxima ejecución (en UTC: 07:00 en verano, 08:00 en invierno)
journalctl -u tpvision-backup -n 20               # resultado de las últimas ejecuciones
sudo systemctl start tpvision-backup.service       # respaldar ahora (o deploy/backup.sh)
ls -lh /var/backups/tpvision
```

**Restaurar** (reemplaza todos los datos actuales):

```bash
cd /opt/tpvision
deploy/restore.sh /var/backups/tpvision/tpvision-AAAA-MM-DD_HHMMSS.dump
```

Pide escribir `RESTAURAR`, detiene `web` y `backend`, restaura en una sola transacción (si falla, la base queda como estaba) y vuelve a levantar los servicios esperando a que queden sanos.

**Copia al PC.** Los respaldos solo están en el disco de la VM: si se pierde la VM, se pierden con ella. Conviene bajarlos de vez en cuando:

```bash
scp -i ~/dev/ICC718/GCP/gcp 'sllanoscaro@34.176.208.88:/var/backups/tpvision/*.dump' ~/respaldos-tpvision/
```

Opcional y recomendado: programar **snapshots del disco** de la VM en GCP (*Compute Engine → Snapshots → Snapshot schedules*). No requieren detener la VM ni cambiar permisos, y protegen ante la pérdida del disco.

### Historial de ventas en producción

El CSV de [Historial previo al sistema](#historial-previo-al-sistema) no va en la imagen. Se copia al contenedor y se carga igual que en local:

```bash
scp -i ~/dev/ICC718/GCP/gcp backend/data/historial.csv sllanoscaro@34.176.208.88:/tmp/
# en el servidor:
cd /opt/tpvision
docker compose -f compose.prod.yaml cp /tmp/historial.csv backend:/tmp/historial.csv
docker compose -f compose.prod.yaml exec backend python manage.py import_sales_history /tmp/historial.csv --dry-run
docker compose -f compose.prod.yaml exec backend python manage.py import_sales_history /tmp/historial.csv
rm /tmp/historial.csv
```

## Ramas y entornos

| Rama | Para qué | Entorno |
| :--- | :------- | :------ |
| `feature/<change>` | Implementar un change de OpenSpec. Sale de `develop` y vuelve a `develop` con merge `--no-ff` | Local (`compose.yaml`) |
| `develop` | Integración: lo terminado y verificado | Local |
| `main` | Producción: solo recibe releases desde `develop` y `hotfix/*`, siempre con merge `--no-ff` | https://tpvision.duckdns.org |
| `hotfix/<tema>` | Arreglo urgente de producción. Sale de `main` y vuelve a `main` y a `develop` | Local, luego producción |

- Antes del merge de una feature a `develop`, corre en local los chequeos de la CI (ver "Integración continua"): la CI no corre en `feature/*` y recién verifica el push a `develop`.
- El release (`develop` → `main`) lo decide el administrador del proyecto. Conviene hacerlo con la CI de `develop` en verde. Después se publica a mano en el servidor con `deploy/publish.sh`.
- **Protección de ramas (opcional):** en GitHub, **Settings** → **Rules** → **Rulesets**, se puede exigir que pasen los chequeos `backend`, `frontend`, `openspec`, `imagenes (backend)` e `imagenes (frontend)` antes de actualizar `develop` y `main`. Ojo: con la regla activa, GitHub rechaza un push directo cuyo commit no tenga ya los chequeos en verde, como un merge local recién hecho. Habría que integrar por pull request o darse permiso de saltar la regla, lo que cambia el flujo actual.
- Las ramas integradas se borran en local. Las remotas, a mano desde GitHub.
- **WhatsApp (Meta):** en local, un emisor falso y webhooks simulados firmados (`X-Hub-Signature-256`) cubren la lógica sin llamar a Meta. Para probar de punta a punta en local se usa el número de prueba de Meta, con su webhook apuntando a `localhost` publicado con Tailscale Funnel mediante un override de webhook por número. El chip real solo se usa en producción, con una prueba de humo después de cada release.

## Pruebas

Con los servicios levantados:

```bash
# Backend: pytest + pytest-django (usa una base de datos de prueba en PostgreSQL)
docker compose exec backend uv run pytest

# Frontend: Vitest + Testing Library
docker compose exec frontend npm test

# Verificar los artefactos de OpenSpec: specs y changes que ya tienen specs (como la CI), o un change en curso
scripts/validate-openspec.sh
openspec validate <nombre-del-change> --strict
```

El frontend también puede probarse y compilarse fuera de Docker, desde `frontend/`, con `npm install`, `npm test` y `npm run build`.

## Integración continua

GitHub Actions verifica el proyecto con el workflow `.github/workflows/ci.yml`. Solo verifica: no usa secretos, no se conecta al servidor y no publica nada. La publicación en producción sigue siendo manual (ver "Publicar una versión").

**Cuándo corre:**

- en cada pull request hacia `develop` o `main`;
- en cada push a `develop` o `main`;
- a mano, desde la pestaña **Actions** de GitHub (**CI** → **Run workflow**). GitHub muestra ese botón solo cuando el workflow ya está en `main`, la rama por defecto.

No corre en push a `feature/*`: las features se integran con un merge local, así que antes del merge a `develop` hay que correr en local los chequeos de abajo (ver "Ramas y entornos").

**Chequeos:** cada uno aparece por separado en el commit o el pull request, y basta que falle uno para que la CI quede fallida.

| Chequeo | Qué hace | Equivalente local |
| :------ | :------- | :---------------- |
| `backend` | `uv sync --locked`, que falla si `uv.lock` no coincide con `pyproject.toml`, y pytest contra PostgreSQL 19 | `docker compose exec backend uv lock --check` y `docker compose exec backend uv run pytest` |
| `frontend` | Tipos (`tsc -b`, incluidas las pruebas), lint con oxlint y Vitest. El lint falla solo con errores; las advertencias quedan en el registro | `docker compose exec frontend npx tsc -b`, `docker compose exec frontend npm run lint` y `docker compose exec frontend npm test` |
| `openspec` | `scripts/validate-openspec.sh` con el CLI `@fission-ai/openspec@2.3.0`: todas las specs vigentes y los changes en curso que ya tienen specs, en modo estricto. Los changes con solo la propuesta se omiten | `scripts/validate-openspec.sh` |
| `imagenes (backend)` e `imagenes (frontend)` | Construye `backend/Dockerfile.prod` y `frontend/Dockerfile.prod`, sin publicarlas | `docker build -f backend/Dockerfile.prod backend` y `docker build -f frontend/Dockerfile.prod frontend`; las imágenes sin nombre que quedan se borran con `docker image prune` |

**El resultado** se ve en el pull request, en el ícono junto a cada commit en GitHub o en la pestaña **Actions**. Con el CLI de GitHub: `gh run list` y `gh run view <id> --log-failed`.

Si actualizas el CLI de OpenSpec en tu equipo, cambia también la versión en `ci.yml`, para que la CI valide igual que en local.

## Estructura

```
backend/
  config/           Configuración del proyecto Django y rutas de la API (/api/...)
  accounts/         Acceso con Google y lista de correos autorizados
  customers/        Clientes: normalización del celular, búsqueda y API
  products/         Catálogo de productos y API
  inventory/        Stock: cargamentos, ajustes por conteo, cálculo de cifras (stock.py) y API
  forecast/         Proyección: historial de ventas, comando import_sales_history, cálculo (projection.py) y API
  orders/           Pedidos: modelos, reglas de estado (services.py), historial y API
  geo/              Google Maps: ubicación de direcciones, previsualización y caché de distancias
  dispatch/         Rutas: vehículos, configuración, generación, orden de paradas, costo y API
  conftest.py       Datos y clientes de prueba compartidos por pytest
frontend/src/
  auth/             Sesión del usuario y protección de las rutas
  components/       Componentes compartidos (botones, campos, diálogos, insignias de estado…)
  lib/              Llamadas a la API, formatos (montos, fechas) y hooks
  pages/            Pantallas: customers/, inventory/, orders/, projection/ y routes/
  styles/           Tokens de diseño (colores, espacios, tipografía) y estilos globales
  test/             Utilidades de prueba (backend simulado, datos de ejemplo)
deploy/             Producción: Caddyfile, respaldos, restauración, publicación y timer de systemd
openspec/           Especificaciones y changes de OpenSpec
compose.yaml        Entorno local: servicios db, backend y frontend
compose.prod.yaml   Producción: servicios web (Caddy), backend (Gunicorn) y db
.env.example        Variables de entorno locales documentadas (copiar a .env)
.env.prod.example   Variables de producción documentadas (copiar a .env en el servidor)
```

Las reglas de negocio de los pedidos viven en el backend (`orders/services.py`): la API informa en cada pedido las transiciones permitidas (`allowed_transitions`) y los campos editables (`editable_fields`), y el frontend muestra las acciones a partir de ellos. Las rutas siguen el mismo criterio (`dispatch/services.py` y `allowed_actions`).
