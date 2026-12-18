#!/usr/bin/env bash
# Build, smoke-test on Python 3.11 (the Apps runtime), deploy the bundle and start the app.
#   PROFILE=<profile> scripts/deploy.sh --var warehouse_id=<id> --var write_schema=<catalog.schema> --var search_catalogs=<catalog>
#   Or keep your workspace's values in a gitignored *.local.yml target (DEPLOY.md) and set TARGET to it.
set -euo pipefail
cd "$(dirname "$0")/.."
PROFILE="${PROFILE:-DEFAULT}"
TARGET="${TARGET:-dev}"

echo "== build frontend"
(cd app/frontend && npm run build >/dev/null)
test -f app/frontend/dist/index.html

echo "== import smoke on Python $(.venv/bin/python -c 'import sys; print(sys.version.split()[0])')"
.venv/bin/python -c "import sys; sys.path.insert(0, 'app/backend'); import geocanvas.main as m; from geocanvas.catalog import get_catalog; paths = set(m.app.openapi()['paths']); need = {'/api/runs', '/api/compile', '/api/agent/turn', '/api/workflows/{wf_id}/revisions'}; assert need <= paths, need - paths; print(len(get_catalog()), 'transformers; agent, runs, compile and save routes present')"

echo "== bundle deploy ($TARGET via profile $PROFILE)"
databricks bundle validate -t "$TARGET" -p "$PROFILE" "$@" >/dev/null
databricks bundle deploy -t "$TARGET" -p "$PROFILE" "$@"
databricks bundle run geocanvas -t "$TARGET" -p "$PROFILE" "$@" | tail -2
