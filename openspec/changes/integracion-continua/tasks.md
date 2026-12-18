# Tasks

## 1. Preparación

- [x] 1.1 Trabajar en la rama `feature/integracion-continua`, creada desde `develop` según Gitflow. Verificar con `git branch --show-current`

## 2. Prueba inestable del frontend

- [x] 2.1 En `frontend/src/pages/routes/DraftRoute.test.tsx`, prueba "iniciar el reparto pide confirmación y pasa la ruta a En curso", esperar el título `En curso` con `waitFor`. Corregir también el foco al iniciar el reparto, como se explica en la decisión 8 del diseño:
  - `ActiveRoute` lleva el foco a su avance al montarse cuando recibe `focusProgress`;
  - `RouteDetailPage` se lo pasa cuando la ruta acaba de dejar Borrador;
  - se quita el `requestAnimationFrame` de `DraftRoute`.

  Verificar con `tsc -b`, oxlint sin errores y la suite completa del frontend 20 veces seguidas sin fallas, en un contenedor desechable con la imagen `tpvision-frontend` para no cargar la app en uso
- [x] 2.2 Quitar la sección "Prueba inestable conocida" del README. Verificar que no queden referencias a ella con `grep -n "inestable" README.md`

## 3. Validación de OpenSpec

- [x] 3.1 Crear `scripts/validate-openspec.sh`, ejecutable:
  - `openspec validate --specs --strict`;
  - para cada change en curso con algún `specs/**/spec.md` o con `skip_specs: true` en su `.openspec.yaml`, `openspec validate <change> --strict`;
  - para los que solo tienen propuesta, una línea "solo propuesta, se omite";
  - corre todas las validaciones y termina con error si alguna falló.

  Verificar en local:
  - termina con código 0 con el estado actual: valida `integracion-continua` y omite los 3 changes de WhatsApp;
  - termina con error y nombra el problema si se rompe temporalmente un escenario de una spec vigente, y también si se rompe uno de `integracion-continua`;
  - después se restauran ambos archivos y `git status` queda limpio.

## 4. Workflow de GitHub Actions

- [x] 4.1 Crear `.github/workflows/ci.yml` con:
  - los eventos `pull_request` y `push` a `develop` y `main`, y `workflow_dispatch`;
  - la concurrencia por ref, que cancela solo en pull requests;
  - `permissions: contents: read`.

  Verificar la sintaxis con `actionlint` en un contenedor desechable (`rhysd/actionlint`)
- [x] 4.2 Agregar el job `backend`:
  - servicio `postgres:19` con health check;
  - `astral-sh/setup-uv@v10.4.2` con uv en la serie 0.11 y caché;
  - `uv sync --locked` y `uv run pytest` en `backend/`;
  - variables `POSTGRES_*` con valores de prueba escritos en el workflow, sin secretos.

  Verificar en local la misma secuencia con un contenedor `postgres:19` desechable en una red propia, y uv en un contenedor `python:3.14-slim` con el código montado: la suite pasa sin `.env`, sin las claves de Google ni las de Meta
- [x] 4.3 Agregar el job `frontend`:
  - `actions/setup-node@v7` con Node 24 y caché de npm sobre `frontend/package-lock.json`;
  - `npm ci`, `npx tsc -b`, `npm run lint` y `npm test`;
  - lint y pruebas con `if: ${{ !cancelled() }}`, para que corran aunque fallen los tipos.

  Verificar en local la misma secuencia en un contenedor `node:24-slim` desechable con el código montado y `--user "$(id -u):$(id -g)"`: pasa, y oxlint muestra sus advertencias con código 0
- [x] 4.4 Agregar el job `openspec`: Node 24, `npm install -g @fission-ai/openspec@2.3.0` y `scripts/validate-openspec.sh`. Verificar en local que el script pasa con esa versión del CLI instalada con npm en un contenedor desechable
- [x] 4.5 Agregar el job `imagenes`:
  - matriz `backend` y `frontend`;
  - `docker/setup-buildx-action@v4` y `docker/build-push-action@v7`;
  - `context: <carpeta>`, `file: <carpeta>/Dockerfile.prod` y `push: false`;
  - caché `type=gha` con `scope` por imagen y `mode=max`.

  Verificar en local que `docker build -f backend/Dockerfile.prod backend` y su equivalente del frontend terminan sin errores, con tags temporales que se borran al terminar
- [x] 4.6 Revisar el workflow completo con `actionlint` y confirmar los criterios de la spec: no usa `secrets.*`, no usa `pull_request_target`, no tiene pasos de `push`, `ssh` ni publicación, y fija las versiones mayores del diseño (checkout v7, setup-node v7, setup-uv v10.4.2, setup-buildx v4 y build-push v7)

## 5. Documentación

- [x] 5.1 Agregar al README una sección "Integración continua", junto a "Pruebas":
  - qué eventos la disparan, incluido que no corre en push a `feature/*`, por decisión del usuario;
  - los cinco chequeos y qué hace cada uno;
  - dónde ver el resultado en GitHub;
  - el comando local equivalente de cada chequeo, incluido `scripts/validate-openspec.sh`;
  - la versión del CLI de OpenSpec que fija la CI;
  - que el botón manual aparece cuando el workflow llega a `main`.

  Verificar ejecutando en local cada comando tal como está escrito
- [x] 5.2 En "Ramas y entornos" del README:
  - recordar correr los chequeos locales antes del merge a `develop`;
  - agregar la nota opcional sobre la protección de ramas, con los cinco chequeos que convendría exigir.

  Verificar que los nombres de los chequeos coinciden con los jobs de `ci.yml`

## 6. Verificación en GitHub

- [ ] 6.1 Con permiso del usuario, hacer push de la rama y abrir un PR temporal de `feature/integracion-continua` hacia `develop`. Verificar con `gh pr checks` que corren y pasan los cinco chequeos. Si el usuario prefiere no abrir el PR, esta verificación pasa a la tarea 6.3
- [ ] 6.2 En el PR temporal, subir un commit que rompa a propósito una prueba del frontend. Verificar que falla solo el chequeo `frontend` y que el registro muestra qué prueba falló. Revertir con un commit nuevo y verificar que vuelven a pasar los cinco. Cerrar el PR sin merge
- [ ] 6.3 Merge `--no-ff` local a `develop` y push, con permiso del usuario. Verificar con `gh run list --branch develop` que la corrida del push termina con éxito

## Workflow follow-up

- Verificar el change con `openspec-verify-change` antes de archivarlo.
- Archivar el change, lo que crea la spec `continuous-integration` en `openspec/specs/`.
- Borrar la rama local `feature/integracion-continua`; la de origin la borra el usuario.
- La primera corrida en `main` y el botón de ejecución manual llegan con el próximo release, cuando lo pida el usuario.
- Opcional, a cargo del usuario: activar la protección de ramas en GitHub con los cinco chequeos.
