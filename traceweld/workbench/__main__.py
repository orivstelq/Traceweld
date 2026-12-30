"""Run the isolated workstation without starting the operational stack."""

from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api import router


def workstation(web: Path) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.include_router(router)

    @app.get("/")
    def home() -> RedirectResponse:
        return RedirectResponse("/evidence/")

    for part in ("_next", "brand", "evidence"):
        app.mount("/" + part, StaticFiles(directory=web / part, html=True))
    return app


if __name__ == "__main__":
    uvicorn.run(
        workstation(Path(__file__).resolve().parents[2] / "apps/web/out"),
        host="127.0.0.1",
        port=4172,
        access_log=False,
        limit_concurrency=16,
    )
