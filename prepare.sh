#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  python3 - <<'PY'
import secrets
from pathlib import Path
Path('.env').write_text('DB_PASSWORD='+secrets.token_hex(24)+'\nBROKER_PASSWORD='+secrets.token_hex(24)+'\nDEMO_PASSWORD=metro-demo-2026\nMODEL_REVISION=614241f622f53c4eeff9890bdc4f31cfecc418b3\n',encoding='utf-8')
PY
fi
for service in api passenger staff; do
  docker compose build "$service"
done
docker compose up --no-build -d
printf '%s\n' 'Passenger: http://localhost:18090  Staff: http://localhost:18091'
