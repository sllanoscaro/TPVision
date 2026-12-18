#!/usr/bin/env bash
# Respaldo de la base de producción (ver README, "Respaldos"). Lo ejecuta todos
# los días el timer tpvision-backup; también se puede ejecutar a mano.
# El respaldo se escribe en un temporal y se renombra solo si pg_dump terminó
# bien. Si algo falla, sale con error ANTES de borrar respaldos antiguos.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/tpvision}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/tpvision}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

compose() { docker compose --project-directory "$APP_DIR" -f "$APP_DIR/compose.prod.yaml" "$@"; }

# Tras un arranque (Persistent=true), la base puede tardar en quedar lista.
for _ in $(seq 1 24); do
    if compose exec -T db sh -c 'pg_isready -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"' 2>/dev/null; then
        break
    fi
    sleep 5
done

stamp="$(TZ=America/Santiago date +%Y-%m-%d_%H%M%S)"
final="$BACKUP_DIR/tpvision-$stamp.dump"
tmp="$(mktemp "$BACKUP_DIR/.tpvision-$stamp.XXXXXX")"
trap 'rm -f "$tmp"' EXIT

if ! compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$tmp"; then
    echo "ERROR: falló pg_dump. No se borró ningún respaldo anterior." >&2
    exit 1
fi
if [ ! -s "$tmp" ]; then
    echo "ERROR: el respaldo quedó vacío. No se borró ningún respaldo anterior." >&2
    exit 1
fi

chmod 600 "$tmp"
mv "$tmp" "$final"
trap - EXIT
echo "Respaldo creado: $final ($(du -h "$final" | cut -f1))"

# Retención: se borran los de 14 días o más (-mtime +13 cuenta días completos).
find "$BACKUP_DIR" -maxdepth 1 -type f -name 'tpvision-*.dump' -mtime +"$((RETENTION_DAYS - 1))" \
    -print -delete | sed 's/^/Borrado por antigüedad: /'
