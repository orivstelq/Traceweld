"""Run the isolated workstation without starting the operational stack."""

import argparse
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Response
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from traceweld.offline.core import dump, load
from traceweld.offline.io import OUTPUT, read

from .api import router
from .files import router as files_router


def workstation(web: Path, bundle: Path | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.include_router(router)
    app.include_router(files_router)

    payload = dump(load(read(bundle, OUTPUT))) if bundle is not None else None

    @app.get("/api/engineering/bundle")
    def local_bundle() -> Response:
        return Response(
            payload,
            status_code=200 if payload else 204,
            media_type="application/json",
            headers={
                "Cache-Control": "no-store",
                "Cross-Origin-Resource-Policy": "same-origin",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.get("/")
    def home() -> RedirectResponse:
        return RedirectResponse("/evidence/")

    for part in ("_next", "brand", "evidence"):
        app.mount("/" + part, StaticFiles(directory=web / part, html=True))
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path)
    args = parser.parse_args()
    try:
        app = workstation(Path(__file__).resolve().parents[2] / "apps/web/out", args.bundle)
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        parser.exit(2, "Cannot open or reproduce local bundle.\n")
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=4172,
        access_log=False,
        proxy_headers=False,
        limit_concurrency=16,
    )
