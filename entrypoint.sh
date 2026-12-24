#!/bin/sh
# Starts as root only to fix ownership of the data folder, then drops to PUID:PGID.
set -e
PUID="${PUID:-1000}"
PGID="${PGID:-1000}"
DATA_DIR="${DATA_DIR:-/app/data}"

if [ "$(id -u)" = "0" ]; then
  mkdir -p "$DATA_DIR"
  if [ "$(stat -c %u:%g "$DATA_DIR")" != "$PUID:$PGID" ]; then
    chown -R "$PUID:$PGID" "$DATA_DIR" || echo "Could not change ownership of $DATA_DIR; carrying on." >&2
  fi
  exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups "$@"
fi
# Started with 'user:' in compose: already unprivileged.
exec "$@"
