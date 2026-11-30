#!/bin/sh
set -e
mkdir -p /app/data/vault /app/data/profiles /app/data/logs
exec supervisord -c /app/scripts/supervisord.conf
