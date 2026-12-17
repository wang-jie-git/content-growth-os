#!/bin/bash
# Dev-only launcher for the CGOS API used during manual verification.
# NOTE: the key below is a local throwaway value, not a production secret.
set -e
cd /Users/mac/内容运营中心/content-growth-os/apps/api
export WORKSPACE_PROVIDER_SECRET_KEY="dev-local-only-connector-key"
export WORKSPACE_PROVIDER_ALLOWED_HOSTS="api.open-meteo.com,open.er-api.com,geocoding-api.open-meteo.com"
echo "launched with key length: ${#WORKSPACE_PROVIDER_SECRET_KEY}" > /tmp/dev-api-env.txt
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
