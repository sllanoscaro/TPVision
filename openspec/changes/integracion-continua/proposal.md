# Proposal

## Why

Hoy las pruebas y los chequeos se corren a mano en el entorno local. Nada impide integrar en `develop`, o hacer un release a `main`, con una prueba rota, un error de tipos o una imagen de producción que no compila. Un error de tipos en el frontend recién aparece al publicar, cuando `deploy/publish.sh` construye la imagen en el servidor.

Ahora conviene, porque `main` ya es producción y los tres changes de WhatsApp que siguen tocan pedidos, webhooks públicos y el Caddyfile. Una verificación automática y repetible en GitHub da una señal objetiva antes de cada merge y cada release.

## What Changes

- **Verificación automática con GitHub Actions** en cada pull request hacia `develop` o `main` y en cada push a esas dos ramas. También se puede lanzar a mano desde GitHub.
- **Backend:** corre la suite de pytest contra un PostgreSQL de servicio en el runner, con la misma versión mayor que usa el proyecto, y la versión de Python y las dependencias bloqueadas en `uv.lock`.
- **Frontend:**
  - corre la suite de Vitest;
  - revisa los tipos con `tsc`;
  - corre el lint con oxlint.
- **OpenSpec:** valida las specs con `openspec validate --specs --strict`.
  - Hoy `--all --strict` falla en los changes que todavía solo tienen `proposal.md`, como los tres de WhatsApp. El diseño decide cómo validar los changes en curso sin bloquear propuestas a medio planificar.
- **Imágenes de producción:** se construyen `backend/Dockerfile.prod` y `frontend/Dockerfile.prod`, sin publicarlas en ningún registro. Así se detectan antes del release los errores que hoy solo aparecen en el servidor.
- **Sin CD:** el flujo no se conecta al servidor, no usa secretos de producción y no publica nada. La publicación sigue siendo manual con `deploy/publish.sh`.
- **Prueba inestable conocida:** se corrige la de `frontend/src/pages/routes/DraftRoute.test.tsx` que documenta el README. En un runner compartido, más lento que el PC, fallaría más seguido.
  - Al implementar se vio que la causa es un bug real de accesibilidad: al iniciar el reparto, el foco puede perderse si la vista En curso tarda en montarse. Se corrige en la app; el usuario lo aprobó el 2026-12-17.
- **Documentación:** el README explica qué verifica la CI, cómo ver el resultado y cómo correr lo mismo en local.

Fuera de alcance:

- Despliegue automático a producción.
- Reglas de protección de ramas en GitHub, que el usuario configura a mano si las quiere. El diseño puede recomendar qué chequeos exigir.
- Pruebas de punta a punta con navegador y medición de cobertura.

## Capabilities

### New Capabilities
- `continuous-integration`: verificación automática del repositorio: qué eventos la disparan, qué chequeos corre (pruebas, tipos, lint, specs e imágenes de producción), que corre sin secretos ni servicios externos, y que nunca publica en producción.

### Modified Capabilities

Ninguna.

- `deployment` no cambia: la publicación sigue siendo manual desde `main`, con el mismo procedimiento. La CI solo da una señal antes del release.

## Impact

- **Archivos nuevos:** un workflow en `.github/workflows/` y el script `scripts/validate-openspec.sh`.
- **Frontend:** la corrección del foco al iniciar el reparto (`DraftRoute.tsx`, `ActiveRoute.tsx` y `RouteDetailPage.tsx`) y un ajuste en `DraftRoute.test.tsx`. No cambia otro código de la aplicación.
- **Pruebas sin servicios externos:** la suite no debe llamar a Google Maps, a Google OAuth ni a Meta. Si alguna prueba depende de una variable de entorno o de un secreto, se corrige o se le da un valor falso en el workflow; nunca se cargan secretos reales en GitHub.
- **Dependencias:** ninguna en la aplicación. El workflow usa acciones oficiales de GitHub y de las herramientas que ya usa el proyecto (uv, Node, Docker), y el CLI de OpenSpec instalado por npm. Las versiones se fijan en el diseño, consultando Context7.
- **Costo:** el repositorio es público, así que los minutos de GitHub Actions no tienen costo.
- **Entorno local y producción:** sin cambios. `compose.yaml`, `compose.prod.yaml` y `deploy/` no se tocan.
- **README:** una sección sobre la CI, junto a "Pruebas" y "Ramas y entornos".
