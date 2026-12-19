#!/bin/sh
set -eu

# Migrazioni e statici una tantum, fail-fast, prima di avviare Gunicorn.
python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec "$@"
