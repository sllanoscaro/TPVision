#!/bin/sh
# Arranque de producción: migra y deja a Gunicorn como proceso principal.
# Si una migración falla, el contenedor termina y no queda sano (ver
# deploy/publish.sh).
set -e

python manage.py migrate --noinput

# 3 workers sincrónicos alcanzan para 2 vCPU compartidas con PostgreSQL. El
# timeout de 60 s cubre el cálculo de rutas con Google. Sin socket de control
# (gunicornc): no se usa y el usuario sin privilegios no tiene HOME.
exec gunicorn config.wsgi \
    --bind 0.0.0.0:8000 \
    --workers 3 \
    --timeout 60 \
    --no-control-socket \
    --access-logfile - \
    --error-logfile -
