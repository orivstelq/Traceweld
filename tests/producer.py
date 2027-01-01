"""Isolated OpenTelemetry Python SDK producer, protobuf JSON with OTLP hex IDs."""

import base64
import json
import sys
import time
from pathlib import Path

from google.protobuf.json_format import MessageToDict
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

sink = InMemorySpanExporter()
provider = TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(sink))
tracer = provider.get_tracer("local-fixture")
with tracer.start_as_current_span("checkout"), tracer.start_as_current_span("catalog") as child:
    child.add_event("lookup")
    time.sleep(0.012)
message = MessageToDict(encode_spans(sink.get_finished_spans()), use_integers_for_enums=True)
for resource in message["resourceSpans"]:
    for scope in resource["scopeSpans"]:
        for s in scope["spans"]:
            for field in ("spanId", "parentSpanId", "traceId"):
                if field in s:
                    s[field] = base64.b64decode(s[field]).hex()
with Path(sys.argv[1]).open("x") as out:
    json.dump(message, out, separators=(",", ":"))
provider.shutdown()
