"""Stateless, same-origin file admission. Never accept a server path."""

from ipaddress import ip_address
from typing import cast

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from traceweld.offline.core import Bundle, dump, import_data, load, replay
from traceweld.offline.examples import instrument
from traceweld.offline.io import INPUT, OUTPUT, Invalid, bounded, parse, require
from traceweld.research.contracts import Row, encode

from .api import REPLAYS, Mode, Replay, render

router = APIRouter()
MODES: tuple[Mode, ...] = ("deterministic", "learned", "combined")
HEADERS = {
    "Cache-Control": "no-store",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}


def opened(b: Bundle) -> Row:
    versions = [b] if b.level == "observation" else [replay(b.source, b.facts, m) for m in MODES]
    return {
        "version": "traceweld-open-1",
        "selected": b.mode,
        "packets": [dump(v).decode() for v in versions],
    }


def decode(raw: bytes, only_bundle: bool) -> Row:
    if only_bundle:
        return opened(load(raw))
    doc = parse(raw)
    if "bundle" in doc:
        return opened(load(raw))
    if doc.get("version") == "traceweld-replay-1":
        i = doc.get("index")
        require(type(i) is int and 0 <= i < len(REPLAYS))
        result = Replay.model_validate_json(encode(doc.get("replay")))
        require(
            set(doc) == {"version", "index", "replay"}
            and result == Replay.model_validate_json(render(cast(int, i), result.mode)),
            "Synthetic packet differs from the installed replay.",
        )
        return {"version": "traceweld-open-1", "index": i, "selected": result.mode}
    if doc.get("version") == "traceweld-summary-1":
        raise Invalid("Summary only. Open the full local bundle to reproduce.")
    if "resourceSpans" in doc:
        return opened(import_data(raw))
    if doc.get("source") == "checkout-b1":
        return opened(import_data(raw, "native"))
    raise Invalid("Expected OTLP JSON, checkout-b1 or a full Traceweld bundle.")


def problem(message: str, status: int = 422) -> Response:
    return JSONResponse(
        {"error": message, "version": "traceweld-error-1"}, status_code=status, headers=HEADERS
    )


@router.post("/api/engineering/open")
async def open_capture(request: Request) -> Response:
    try:
        peer = request.client
        if not peer or not ip_address(peer.host).is_loopback:
            return problem("Local connections only.", 403)
    except ValueError:
        return problem("Local connections only.", 403)
    if (
        request.url.hostname not in ("localhost", "127.0.0.1")
        or request.headers.get("origin") != f"http://{request.headers['host']}"
        or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
    ):
        return problem("Open the workstation on this machine.", 403)
    kind = request.headers.get("x-traceweld-file")
    if (
        kind not in ("json", "bundle", "demo")
        or request.headers.get("content-type") != "application/json"
        or "content-encoding" in request.headers
    ):
        return problem("Use uncompressed JSON.", 415)
    limit = OUTPUT if kind == "bundle" else INPUT
    size = request.headers.get("content-length", "0")
    if not size.isdecimal() or len(size) > 10 or int(size) > limit:
        return problem("File exceeds the import limit.", 413)
    data = bytearray()
    try:
        async for part in request.stream():
            if len(data) + len(part) > limit:
                return problem("File exceeds the import limit.", 413)
            data.extend(part)
        if kind == "demo":
            require(not data)
            raw = await run_in_threadpool(instrument)
            result = opened(import_data(raw, origin="instrumented-demo"))
        else:
            result = await run_in_threadpool(decode, bytes(data), kind == "bundle")
        return Response(bounded(result), media_type="application/json", headers=HEADERS)
    except ClientDisconnect:
        return problem("Import cancelled.", 400)
    except Invalid as error:
        return problem(str(error))
    except (ValueError, KeyError, TypeError, OverflowError):
        return problem("Invalid fields or receipts. Check the file format and export the full window.")
