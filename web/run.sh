#!/usr/bin/env sh
# Start the web app on http://127.0.0.1:8000
set -e
cd "$(dirname "$0")/.."
exec python3 -m web.server
