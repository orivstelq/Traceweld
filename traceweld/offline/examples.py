"""Local file exporters. Only the instrumented demo measures real work."""

from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from secrets import token_hex
from time import sleep, time_ns

from traceweld.research.contracts import Row, encode
from traceweld.workbench.simulator import simulate


def resource(service: str, spans: list[Row]) -> Row:
    return {
        "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": service}}]},
        "scopeSpans": [{"scope": {"name": "traceweld.demo"}, "spans": spans}],
    }


def instrument() -> bytes:
    trace = token_hex(16)
    spans: list[Row] = []

    @contextmanager
    def operation(name: str, parent: str = "") -> Iterator[str]:
        ref = token_hex(8)
        start = time_ns()
        try:
            yield ref
        finally:
            spans.append(
                {
                    "traceId": trace,
                    "spanId": ref,
                    "parentSpanId": parent,
                    "name": name,
                    "kind": 1,
                    "startTimeUnixNano": str(start),
                    "endTimeUnixNano": str(time_ns()),
                }
            )

    with operation("checkout") as root, operation("catalog", root):
        sleep(0.025)
    return encode({"resourceSpans": [resource("demo-shop", spans)]})


def example(which: str) -> tuple[bytes, bytes | None]:
    if which == "instrumented":
        return instrument(), None
    if which == "incomplete":
        return encode(
            {
                "resourceSpans": [
                    resource(
                        "demo-shop",
                        [
                            {
                                "traceId": "1" * 32,
                                "spanId": "2" * 16,
                                "parentSpanId": "3" * 16,
                                "name": "catalog",
                                "kind": 1,
                                "startTimeUnixNano": "1700000000000000001",
                                "endTimeUnixNano": "1700000000025000001",
                                "droppedAttributesCount": 1,
                            }
                        ],
                    )
                ]
            }
        ), None
    c = simulate(21, "holder")
    if which == "native":
        return encode(c), None
    bindings = []
    groups: dict[str, list[Row]] = {}
    for s in c.window.records:
        binding = {"traceId": "00000000" + str(s.trace), "spanId": s.ref[:16]}
        bindings.append(dict(ref=s.ref, **binding))
        groups.setdefault(s.service, []).append(
            dict(
                **binding,
                parentSpanId=(s.parent or "")[:16],
                name=s.operation,
                kind=1,
                status={"code": 1},
                startTimeUnixNano=str(int(s.at) * 10**6),
                endTimeUnixNano=str(int(s.at + s.ms) * 10**6),
            )
        )
    raw = encode({"resourceSpans": [resource(k, v) for k, v in groups.items()]})
    return raw, encode(
        {
            "version": "checkout-bridge-1",
            "unit": "ms",
            "clock": "unix",
            "cutoff_ms": int(c.window.cutoff),
            "export_sha256": sha256(raw).hexdigest(),
            "bindings": bindings,
            "capture": c.model_dump(mode="json"),
        }
    )
