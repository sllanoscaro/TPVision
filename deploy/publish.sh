#!/usr/bin/env bash
# Publica una versión en producción (ver README, "Publicar una versión").
# Uso: deploy/publish.sh [ref]
#   ref: rama de origin, origin/<rama> o un commit (p. ej. para volver atrás).
#   Por defecto, origin/main: la rama de producción.
# Pasos: respaldo previo, obtener el código, reconstruir y levantar, y esperar a
# que los servicios queden sanos. Si no quedan sanos, muestra sus logs y cómo
# volver a la versión anterior.
set -euo pipefail

# Todo va dentro de main: bash lee la función completa antes de ejecutarla, así
# que el `git checkout` que reemplaza este archivo no afecta la ejecución.
main() {
    local app_dir="${APP_DIR:-/opt/tpvision}"
    local ref="${1:-origin/main}"
    local wait_timeout="${WAIT_TIMEOUT:-300}"

    cd "$app_dir"

    if ! git diff --quiet || ! git diff --cached --quiet; then
        echo "ERROR: hay cambios sin commit en $app_dir. Nada se publicó." >&2
        git status --short >&2
        exit 1
    fi

    local previous
    previous="$(git rev-parse HEAD)"
    echo "Versión actual: $(git log -1 --format='%h %s')"

    echo "== 1/3 Respaldo previo"
    local backup_out backup_file
    if ! backup_out="$(deploy/backup.sh)"; then
        echo "ERROR: falló el respaldo previo. Nada se publicó." >&2
        exit 1
    fi
    echo "$backup_out"
    backup_file="$(sed -n 's/^Respaldo creado: \([^ ]*\).*/\1/p' <<<"$backup_out")"

    echo "== 2/3 Obteniendo $ref"
    git fetch --quiet --prune origin
    local target
    if git rev-parse --verify --quiet "origin/$ref^{commit}" >/dev/null; then
        target="$(git rev-parse "origin/$ref^{commit}")"
    else
        target="$(git rev-parse --verify "$ref^{commit}")"
    fi
    git checkout --quiet --detach "$target"
    echo "Nueva versión: $(git log -1 --format='%h %s')"

    echo "== 3/3 Reconstruyendo y levantando (plazo: ${wait_timeout}s)"
    if docker compose -f compose.prod.yaml up -d --build --quiet-pull --wait --wait-timeout "$wait_timeout" &&
        # El Caddyfile llega por una carpeta montada: si cambió, `up` no recrea
        # web. La recarga es sin cortes y no hace nada si no hubo cambios.
        docker compose -f compose.prod.yaml exec -T web caddy reload --config /etc/caddy/Caddyfile; then
        docker compose -f compose.prod.yaml ps --format '{{.Service}}: {{.Status}}'
        echo "Publicación terminada: $(git log -1 --format='%h %s')"
        return 0
    fi

    echo >&2
    echo "ERROR: algún servicio no quedó sano." >&2
    docker compose -f compose.prod.yaml ps --all --format '{{.Service}}: {{.Status}}' >&2
    local service
    for service in backend worker web db; do
        echo "--- Últimos logs de $service" >&2
        docker compose -f compose.prod.yaml logs --no-color --tail 25 "$service" >&2 || true
    done
    cat >&2 <<MSG

Para volver a la versión anterior:
  deploy/publish.sh $previous
Si la versión fallida aplicó migraciones que no se pueden revertir, restaurar
además el respaldo previo:
  deploy/restore.sh $backup_file
MSG
    exit 1
}

main "$@"
