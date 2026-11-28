#!/bin/sh
# Starts as root only to make the SQLite volume writable for the app user
# (volumes created by older root images keep root ownership), then drops
# privileges for good before exec'ing gunicorn.
set -eu
DATA_DIR=/app/cashflow_game/instance
if [ "$(id -u)" = "0" ]; then
    mkdir -p "$DATA_DIR"
    chown -R cashflow:cashflow "$DATA_DIR"
    export HOME=/home/cashflow
    exec setpriv --reuid=cashflow --regid=cashflow --init-groups --no-new-privs "$@"
fi
exec "$@"
