"""Build a separate static preview from synthetic fixtures only."""

import json
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

from release import INPUTS, ROOT, WEB, build, revision, validate

sys.path.insert(0, str(ROOT))

from traceweld.offline.core import dump, import_data
from traceweld.offline.examples import resource
from traceweld.workbench.files import MODES

from traceweld.research.contracts import encode
from traceweld.workbench.api import REPLAYS, render

# Detached digest of the nine-file v0.2.0 delivery. Keep this outside the ZIPs.
RELEASE_PIN = "e9affcda997e305479a8d99bd8583c4f1b6329f344129e35e53044a2d6817e11"


def emit(dest):
    validate(ROOT)
    site = dest / "traceweld"
    recordings = site / "recordings"
    recordings.mkdir(parents=True)
    files = {}

    def write(key, data):
        raw = encode(data)
        (recordings / (key + ".json")).write_bytes(raw)
        files[key] = sha256(raw).hexdigest()

    for i in range(len(REPLAYS)):
        write(str(i), [render(i, m).decode() for m in MODES])
    spans = [
        {
            "traceId": "a" * 32,
            "spanId": str(i + 1) * 16,
            "parentSpanId": "1" * 16 if i else "",
            "name": op,
            "startTimeUnixNano": str(10**18 + i),
            "endTimeUnixNano": str(10**18 + 25000004 - i),
            "kind": 1,
        }
        for i, op in enumerate(["checkout", "catalog"])
    ]
    sample = import_data(encode({"resourceSpans": [resource("demo-shop", spans)]}), origin="synthetic")
    write("trace", [dump(sample).decode()])
    manifest = encode({"version": "public-1", "revision": revision(), "files": files})
    (recordings / "index.json").write_bytes(manifest)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for k in [
            *WEB,
            "REVISION",
            *(
                p.relative_to(ROOT).as_posix()
                for p in (ROOT / "notices").rglob("*")
                if p.is_file() and p.relative_to(ROOT).as_posix() in INPUTS
            ),
        ]:
            path = root / k
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((ROOT / k).read_bytes())
        build(root, preview=sha256(manifest).hexdigest())
        out = root / "apps/web/out"
        for key in ("brand", "_next", "evidence"):
            for p in (out / key).rglob("*"):
                if p.is_file():
                    target = site / p.relative_to(out)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(p.read_bytes())
    data = json.loads(render(2, "deterministic"))
    r = data["report"]
    bars = ""
    for name, v in [
        ("Baseline", r["features"][0]["normal_ms"]),
        *((str(i + 1), f["elapsed_ms"]) for i, f in enumerate(r["features"]) if f["symptom"]),
    ]:
        bars += f'<div class="row">{name}<i style="--w:{100 * v / 322:.2f}%"></i>{v:g} ms</div>'
    witnesses = "<br>".join(
        p["mechanism"].title() + " · " + " / ".join(t[:8] for t in p["evidence"]["witnesses"])
        for p in r["accepted"]
    )
    html = (ROOT / "website/index.html").read_text()
    w = data["capture"]["window"]
    for key, value in [
        ("BARS", bars),
        ("PIN", RELEASE_PIN),
        ("REV", revision()),
        ("WINDOW", str((w["cutoff"] - w["start"]) / 1000)),
        ("WITNESSES", witnesses),
    ]:
        html = html.replace("@@" + key + "@@", value)
    (site / "index.html").write_text(html)
    (site / "brand/favicon.svg").write_bytes((ROOT / "apps/web/public/icon.svg").read_bytes())
    (site / "LICENSE.txt").write_bytes((ROOT / "LICENSE").read_bytes())
    (site / "NOTICE.txt").write_bytes(
        b"\n".join((ROOT / k).read_bytes() for k in INPUTS if k == "NOTICE" or k.startswith("notices/"))
    )

    # Keep the qualified demo at its original subpath on the custom domain.
    # The root page also preserves the original public license and icon paths.
    (dest / "index.html").write_text(html.replace('href="evidence/', 'href="traceweld/evidence/'))
    for key in ("LICENSE.txt", "NOTICE.txt", "brand/favicon.svg", "brand/apple-touch-icon.png"):
        target = dest / key
        target.parent.mkdir(exist_ok=True)
        target.write_bytes((site / key).read_bytes())
    (dest / "lucide.txt").write_bytes((ROOT / "notices/lucide-react/LICENSE").read_bytes())
    (dest / "404.html").write_text(
        '<!doctype html><html lang="en"><title>Traceweld · Page unavailable</title>'
        '<h1>Page unavailable</h1><a href="/">Return to Traceweld</a></html>'
    )


if __name__ == "__main__":
    emit(Path(sys.argv[1]))
