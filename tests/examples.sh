#!/bin/sh
# Run with a new, local output directory. Leave artifacts for inspection.
set -eu
D=${1:?provide a new output directory}
mkdir -p "$D"
tw() { .venv/bin/python -m traceweld.offline "$@"; }
for kind in instrumented incomplete; do
  origin=synthetic
  if [ "$kind" = instrumented ]; then origin=instrumented-demo; fi
  tw example "$kind" --out "$D/$kind.otlp.json"
  tw import "$D/$kind.otlp.json" --origin "$origin" --out "$D/$kind.bundle.json"
done
tw example native --out "$D/native.capture.json"
tw import "$D/native.capture.json" --format native --origin synthetic --out "$D/native.bundle.json"
tw example bridge --out "$D/bridge.otlp.json" --sidecar "$D/bridge.capture.json"
tw import "$D/bridge.otlp.json" --sidecar "$D/bridge.capture.json" --origin synthetic --out "$D/bridge.bundle.json"
for kind in instrumented incomplete native bridge; do
  tw inspect "$D/$kind.bundle.json" >/dev/null
  tw replay "$D/$kind.bundle.json" >/dev/null
done
tw replay "$D/native.bundle.json" --mode learned >/dev/null
tw replay "$D/native.bundle.json" --mode combined >/dev/null
tw evaluate --out "$D/development.results.json"
