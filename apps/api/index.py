import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.main import create_app

try:
    app = create_app()
except Exception as exc:
    _err = f"{type(exc).__name__}: {exc}"
    app = FastAPI(title="RECLAIM (misconfigured)")

    @app.api_route("/{path:path}", methods=["GET", "POST", "PATCH", "OPTIONS"])
    async def _misconfigured(path: str):
        return JSONResponse(
            {"code": "configuration_error", "message": _err},
            status_code=503,
            headers={"Cache-Control": "no-store"},
        )
