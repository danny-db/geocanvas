"""The FastAPI app: /api routes plus the built React app with an SPA fallback."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .routes import api
from .settings import SettingsError, load_settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("geocanvas")

app = FastAPI(title="GeoCanvas", version="1.0", docs_url="/api/docs", openapi_url="/api/openapi.json", separate_input_output_schemas=False)
app.include_router(api)

from .agent_routes import agent_api  # noqa: E402  (after the core routes, so /api/* order is stable)

app.include_router(agent_api)


@app.exception_handler(SettingsError)
def settings_error(_: Request, exc: SettingsError) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.on_event("startup")
def check_settings() -> None:
    s = load_settings()
    log.info("GeoCanvas on warehouse %s, writes to %s, model %s", s.warehouse_id, ".".join(s.write_schema), s.serving_endpoint)


DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str) -> FileResponse:
    candidate = DIST / path
    if path and candidate.is_file() and DIST in candidate.resolve().parents:
        return FileResponse(candidate)
    index = DIST / "index.html"
    if not index.is_file():
        return JSONResponse(status_code=503, content={"detail": "frontend not built; run npm run build in app/frontend"})  # type: ignore[return-value]
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
