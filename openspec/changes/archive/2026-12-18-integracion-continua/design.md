# Design

## Context

La motivación está en `proposal.md`, y los requisitos en `specs/continuous-integration/spec.md`. Lo que condiciona el diseño:

- **Repositorio:** `sllanoscaro/TPVision` en GitHub, público, sin `.github/` todavía. Los minutos de Actions no tienen costo.
- **Backend:** Python 3.14 (`backend/.python-version`), dependencias con uv y `uv.lock`; los Dockerfiles usan uv de la serie 0.11.
  - pytest con pytest-django necesita PostgreSQL: `config/settings.py` siempre usa el motor `postgresql`, configurado por `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` y `POSTGRES_PORT`.
  - `DJANGO_DEBUG` vale `true` por defecto, así que las pruebas no exigen los secretos de producción.
  - `conftest.py` pone una key de Maps falsa, y las pruebas de geocodificación simulan a Google.
- **Frontend:** Node 24 (`frontend/Dockerfile`), `package-lock.json`, TypeScript 7 con tres tsconfig referenciados (`app`, `node` y `test`), Vitest y oxlint.
  - `tsc -b` y `oxlint` pasan hoy. oxlint da 5 advertencias y 0 errores, y termina con código 0.
  - `npm run build` corre `tsc -b && vite build`, y `frontend/Dockerfile.prod` lo ejecuta.
- **OpenSpec:** el CLI local es la versión 2.3.0; el paquete npm es `@fission-ai/openspec`.
  - `openspec validate --specs --strict` pasa con las 11 specs.
  - `--all --strict` falla en los 3 changes de WhatsApp, que solo tienen `proposal.md`.
- **Imágenes de producción:** `backend/Dockerfile.prod` y `frontend/Dockerfile.prod`, con contexto en sus carpetas. Usan `RUN --mount=type=cache`, así que requieren BuildKit.

## Goals / Non-Goals

**Goals:**
- Un único workflow fácil de leer, con un chequeo separado por parte del proyecto, para que el pull request muestre qué falló.
- Que la CI corra los mismos comandos que se usan en local, para reproducir las fallas.
- Tiempos cortos con caché de dependencias y de capas de Docker.

**Non-Goals:**
- Correr la CI dentro de `compose.yaml`: ese entorno es para desarrollar, con recarga automática y montajes.
- Probar varias versiones de Python o de Node: el proyecto usa una sola.
- Actualizar las acciones automáticamente con Dependabot. Se puede agregar después sin tocar el diseño.

## Decisions

### 1. Un workflow, cuatro jobs en paralelo

Todo queda en `.github/workflows/ci.yml`, con cuatro jobs independientes:

- `backend`;
- `frontend`;
- `openspec`;
- `imagenes`, con una matriz de dos entradas, `backend` y `frontend`.

Cada job aparece como un chequeo propio en el pull request. La matriz de imágenes produce dos chequeos, `imagenes (backend)` e `imagenes (frontend)`.

- **Alternativa descartada: un solo job secuencial.** Es más simple, pero una falla temprana oculta las demás, y el resultado no dice qué parte falló.
- **Alternativa descartada: un workflow por parte.** Habría eventos y permisos repetidos en cuatro archivos, sin ganar nada.

### 2. Eventos, concurrencia y permisos

- **Eventos:**
  - `pull_request` con `branches: [develop, main]`;
  - `push` con `branches: [develop, main]`;
  - `workflow_dispatch`, para correrlo a mano.
- **Concurrencia:** el grupo es `ci-${{ github.workflow }}-${{ github.ref }}`, con `cancel-in-progress` solo para pull requests.
  - Un push nuevo a un PR cancela la corrida anterior, que ya no sirve.
  - Los push a `develop` y `main` no se cancelan, para que cada release quede con su resultado.
- **Permisos:** `permissions: contents: read` a nivel del workflow.
  - Se usa `pull_request` y no `pull_request_target`. Así, un PR desde un fork corre sin secretos y con un token de solo lectura, como pide la spec.

### 3. Backend en el runner, con PostgreSQL como servicio

El job `backend`:

1. levanta un contenedor de servicio `postgres:19`, la misma imagen que `compose.yaml` y `compose.prod.yaml`, con health check `pg_isready` y el puerto 5432 publicado en el runner;
2. instala uv con `astral-sh/setup-uv@v10.4.2`, con la versión fija en la serie 0.11 de los Dockerfiles y la caché activada;
3. instala Python 3.14 desde `.python-version`; uv lo descarga si hace falta;
4. corre `uv sync --locked`, que falla si `uv.lock` no coincide con `pyproject.toml`, como pide la spec;
5. corre `uv run pytest`.

Variables del job: `POSTGRES_HOST=localhost`, más usuario, clave y base con valores de prueba escritos en el workflow, sin secretos. pytest-django crea la base `test_<nombre>`, así que el usuario necesita permiso para crear bases; el usuario que crea la imagen oficial lo tiene.

- **Alternativa descartada: construir la imagen de desarrollo y correr pytest dentro.** Se parece más al entorno local, pero es más lento y agrega la red de Docker al diagnóstico de fallas.
- **Alternativa descartada: SQLite en la CI.** Rompería la paridad con producción, y `settings.py` no lo admite.

### 4. Frontend: tipos, lint y pruebas en un solo job

El job `frontend`, con `working-directory: frontend`:

1. instala Node 24 con `actions/setup-node@v7` y caché de npm, usando `cache-dependency-path: frontend/package-lock.json`;
2. corre `npm ci`;
3. corre `npx tsc -b`, que revisa los tres tsconfig e incluye las pruebas;
4. corre `npm run lint`: oxlint falla solo con errores, y las advertencias quedan en el registro;
5. corre `npm test`.

Un solo job evita instalar `node_modules` tres veces. Los pasos van en un orden que deja ver todos los problemas: con `if: ${{ !cancelled() }}` en lint y pruebas, un error de tipos no oculta un error de lint o una prueba rota.

- **Alternativa descartada: `--deny-warnings` en oxlint.** Hoy hay 5 advertencias, y varias piden refactorizar efectos de React, lo que está fuera de alcance. Se puede endurecer en otro change.

### 5. OpenSpec: specs siempre, changes solo si ya tienen specs

El job `openspec` instala Node 24 y `@fission-ai/openspec@2.3.0`, la misma versión que se usa en local, fijada para que una versión nueva del CLI no cambie el resultado sin aviso. Después corre el script `scripts/validate-openspec.sh`:

1. `openspec validate --specs --strict`;
2. para cada carpeta de `openspec/changes/` salvo `archive/`: si tiene algún `specs/**/spec.md` o su `.openspec.yaml` declara `skip_specs: true`, corre `openspec validate <change> --strict`; si no, lo informa como "solo propuesta, se omite";
3. termina con error si alguna validación falló, después de correrlas todas.

El script vive en el repositorio y no dentro del YAML, para que en local se corra lo mismo con `scripts/validate-openspec.sh`.

- **Alternativa descartada: `openspec validate --all --strict`.** Hoy falla por los changes que solo tienen propuesta, y obligaría a escribir specs antes de tiempo o a no subir propuestas.
- **Alternativa descartada: validar solo las specs.** Un change con specs mal escritas llegaría a `develop` sin aviso y fallaría recién al archivarlo.

### 6. Imágenes de producción con Buildx, sin publicar

El job `imagenes` usa `docker/setup-buildx-action@v4` y `docker/build-push-action@v7`. Para cada entrada de la matriz:

- `context: backend` o `context: frontend`;
- `file: <carpeta>/Dockerfile.prod`;
- `push: false`, sin `load` ni tags hacia un registro;
- caché `type=gha` con `scope` por imagen y `mode=max`.

La imagen del frontend vuelve a correr `tsc -b` dentro del build. Es redundante con el job `frontend`, pero garantiza que se prueba lo mismo que construye el servidor.

- **Alternativa descartada: `docker compose -f compose.prod.yaml build`.** Exige un `.env` de producción, por las variables con `:?`, y no usa la caché de GitHub tan fácilmente.

### 7. Versiones de las acciones

Cada acción se fija en su versión mayor más reciente, confirmada con los releases de GitHub el 2026-12-17:

- `actions/checkout@v7`;
- `actions/setup-node@v7`;
- `astral-sh/setup-uv@v10.4.2`: esta acción no publica una etiqueta móvil `v10`, y la primera corrida falló por eso, así que se fija la versión completa;
- `docker/setup-buildx-action@v4`;
- `docker/build-push-action@v7`.

Se usan tags de versión mayor en vez de SHA. Con permisos de solo lectura y sin secretos, el riesgo de una acción comprometida es bajo, y los tags se mantienen solos con las correcciones menores.

### 8. Prueba inestable de `DraftRoute.test.tsx` y foco al iniciar el reparto

En "iniciar el reparto pide confirmación y pasa la ruta a En curso", la comprobación del título `En curso` pasa a esperar con `await waitFor(...)`, igual que la del foco.

Eso no bastó: con la espera, la prueba siguió fallando 1 de cada 10 veces, ahora en el foco. La causa está en la app. `DraftRoute` movía el foco a "Avance del reparto" con un único `requestAnimationFrame`, y si React todavía no había montado `ActiveRoute` en ese cuadro, el título no existía y el foco quedaba en `<body>`. Le pasaría igual a alguien con teclado o lector de pantalla en un equipo lento, y contradice el requisito de foco coherente de `app-shell`.

Corrección, aprobada por el usuario el 2026-12-17:

- `RouteDetailPage` recuerda que la ruta pasó de Borrador a En curso en esa pantalla y se lo pasa a `ActiveRoute` como `focusProgress`;
- `ActiveRoute` mueve el foco a su avance al montarse, con el mismo efecto que ya usa para los demás focos;
- se quita el `requestAnimationFrame` de `DraftRoute`.

Si se abre directo una ruta En curso, el foco no se mueve, como antes. Se quita la sección "Prueba inestable conocida" del README. Para confirmar el arreglo, la suite completa se corre 20 veces seguidas en local sin fallas.

### 9. Documentación

En el README:

- una sección "Integración continua", cerca de "Pruebas", con qué corre cada chequeo, dónde ver el resultado y el comando local equivalente de cada uno, incluido `scripts/validate-openspec.sh`;
- una nota opcional en "Ramas y entornos": si el usuario activa la protección de ramas en GitHub, conviene exigir los cinco chequeos (`backend`, `frontend`, `openspec`, `imagenes (backend)` e `imagenes (frontend)`) para hacer merge a `develop` y `main`.

## Risks / Trade-offs

- **[Una prueba depende sin saberlo del entorno local, como zona horaria, idioma o una variable de `.env`]** → El runner parte limpio, así que lo va a revelar. Se corrige la prueba, o se fija el valor en el workflow si es configuración legítima. Nunca se agrega un secreto.
- **[Pruebas inestables en un runner más lento]** → Se corrige la conocida (decisión 8). Si aparece otra, se busca la causa, que puede estar en la app como en este caso; no se agregan reintentos automáticos, que esconderían el problema.
- **[El CLI de OpenSpec fijado queda atrás de la versión local]** → El README dice qué versión usa la CI. Al actualizar el CLI local, se actualiza también el workflow.
- **[`postgres:19` o la serie 0.11 de uv cambian de comportamiento en una versión menor]** → Es la misma imagen y la misma serie que usan desarrollo y producción, así que un cambio así afectaría a los tres entornos por igual.
- **[La caché `gha` llega al límite de 10 GB del repositorio]** → GitHub expulsa primero lo más antiguo, y con dos imágenes chicas es poco probable llegar.
- **[El build del frontend corre `tsc -b` dos veces]** → Se aceptan unos segundos extra a cambio de construir exactamente lo mismo que el servidor.

## Migration Plan

El usuario decidió el 2026-12-17 mantener el flujo actual: las features se integran con un merge `--no-ff` local, sin pull requests, y la CI no corre en push a `feature/*`. Una feature rota se detecta recién al hacer push a `develop`. Por eso los chequeos locales del README importan: son la señal antes del merge.

1. Implementar en `feature/integracion-continua`, y antes del merge correr en local los mismos chequeos que la CI.
2. **Prueba de punta a punta antes del merge:** abrir un PR temporal de `feature/integracion-continua` hacia `develop`. Un PR usa el workflow de su propia rama, así que la CI corre aunque el workflow todavía no esté en `develop`. En ese PR:
   - comprobar que pasan los cinco chequeos;
   - en un commit temporal, romper a propósito una prueba y verificar que falle solo su chequeo;
   - revertir y comprobar que todo vuelve a pasar.

   Después se cierra el PR sin merge desde GitHub y se integra como siempre. Si el usuario prefiere no abrir el PR, la primera corrida real es el push a `develop` del paso 3.
3. Merge `--no-ff` local a `develop`, push, y confirmar que la corrida del push pasa.
4. **Ejecución manual:** GitHub solo ofrece `workflow_dispatch` cuando el workflow está en la rama por defecto (`main`). El botón aparece con el próximo release, junto con la primera corrida en `main`, cuando lo decida el usuario.
5. **Vuelta atrás:** borrar o desactivar el workflow desde GitHub. No toca la aplicación ni producción.

## Open Questions

- Si el usuario quiere activar la protección de ramas en GitHub: es configuración a mano y no cambia este diseño.
