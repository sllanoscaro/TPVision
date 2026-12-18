#!/usr/bin/env bash
# Restaura la base de producción desde un respaldo (ver README, "Respaldos").
# Uso: deploy/restore.sh /var/backups/tpvision/tpvision-AAAA-MM-DD_HHMMSS.dump
# Reemplaza TODOS los datos actuales. La restauración es una sola transacción:
# si falla, la base queda como estaba. Al terminar, bien o mal, vuelve a
# levantar los servicios.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/tpvision}"
file="${1:?Uso: deploy/restore.sh /var/backups/tpvision/tpvision-AAAA-MM-DD_HHMMSS.dump}"

compose() { docker compose --project-directory "$APP_DIR" -f "$APP_DIR/compose.prod.yaml" "$@"; }

if [ ! -s "$file" ]; then
    echo "ERROR: no existe o está vacío: $file" >&2
    exit 1
fi

echo "Se reemplazarán TODOS los datos de producción por los del respaldo:"
echo "  $file"
read -r -p "Escribe RESTAURAR para continuar: " answer
if [ "$answer" != "RESTAURAR" ]; then
    echo "Cancelado. No se cambió nada."
    exit 1
fi

restart() {
    echo "Levantando los servicios..."
    compose up -d --wait --wait-timeout 180
    compose ps --format '{{.Service}}: {{.Status}}'
}
trap restart EXIT

# Sin backend ni web, nadie escribe en la base mientras se restaura.
compose stop web backend
compose exec -T db sh -c \
    'pg_restore --clean --if-exists --no-owner --single-transaction -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
    < "$file"
echo "Restauración terminada."
