#!/bin/sh
# Arranque de producción: migra y deja a Gunicorn como proceso principal.
# Si una migración falla, el contenedor termina y no queda sano (ver
# deploy/publish.sh).
set -e

python manage.py migrate --noinput

# 3 workers sincrónicos alcanzan para 2 vCPU compartidas con PostgreSQL. El
# timeout de 60 s cubre el cálculo de rutas con Google.
exec gunicorn config.wsgi \
    --bind 0.0.0.0:8000 \
    --workers 3 \
    --timeout 60 \
    --access-logfile - \
    --error-logfile -
