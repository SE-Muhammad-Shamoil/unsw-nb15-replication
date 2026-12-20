#!/bin/sh
# Create the SQLite schema and the demo users (idempotent), then start the web server.
set -e
php /app/bin/migrate.php
exec "$@"
