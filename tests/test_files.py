import pytest
from fastapi.testclient import TestClient
from traceweld.offline.core import dump, load
from traceweld.offline.examples import example
from traceweld.offline.io import INPUT, OUTPUT

from traceweld.research.contracts import encode
from traceweld.workbench.__main__ import workstation
from traceweld.workbench.api import render

URL = "/api/engineering/open"
H = {"origin": "http://127.0.0.1", "content-type": "application/json", "x-traceweld-file": "json"}


@pytest.fixture
def web(tmp_path):
    for part in ["evidence", "brand", "_next"]:
        (tmp_path / part).mkdir()
    return tmp_path


def client(web, peer="127.0.0.1"):
    return TestClient(workstation(web), base_url="http://127.0.0.1", client=(peer, 12345))


def test_boundaries(web):
    raw = example("incomplete")[0]
    with client(web) as c:
        for header, expected in [
            ({}, 403),
            ({**H, "origin": "null"}, 403),
            ({**H, "origin": "http://127.0.0.1:9"}, 403),
            ({**H, "sec-fetch-site": "cross-site"}, 403),
            ({**H, "content-type": "text/plain"}, 415),
            ({**H, "content-encoding": "gzip"}, 415),
        ]:
            assert c.post(URL, headers=header, content=raw).status_code == expected
        assert c.post(URL, headers=H, content=b"x" * (INPUT + 1)).status_code == 413
        assert c.post(URL, headers=H, content=iter([b"x" * INPUT, b"x"])).status_code == 413
        assert (
            c.post(
                URL, headers={**H, "x-traceweld-file": "bundle"}, content=b"x" * (OUTPUT + 1)
            ).status_code
            == 413
        )
        assert c.get(URL).status_code == 405
        assert c.get("/unknown").status_code == 404
        assert c.get("/api/engineering/bundle?path=/any").status_code == 204
    with client(web, "192.0.2.1") as remote:
        assert remote.post(URL, headers=H, content=raw).status_code == 403


def test_stateless_round_trip(web):
    with client(web) as c:
        for case in ("incomplete", "native", "demo"):
            raw = example(case)[0] if case != "demo" else b""
            h = H if raw else {**H, "x-traceweld-file": "demo"}
            r = c.post(URL, headers=h, content=raw)
            assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
            packets = r.json()["packets"]
            assert len(packets) == (3 if case == "native" else 1)
            for packet in packets:
                b = load(packet.encode())
                assert (b.report is None) == (case != "native")
                assert dump(b) == packet.encode()
                opened = c.post(URL, headers=H, content=packet).json()
                assert opened["packets"] == packets and opened["selected"] == b.mode
            assert c.get("/api/engineering/bundle").status_code == 204
        canary = b"CANARY-NEVER-EXPORT"
        for body in (
            canary,
            b'{"version":"traceweld-summary-1"}',
            b'{"resourceSpans":["CANARY-NEVER-EXPORT"]}',
        ):
            rejected = c.post(URL, headers=H, content=body)
            assert rejected.status_code == 422 and canary not in rejected.content
        valid = example("incomplete")[0].replace(b"catalog", canary)
        assert canary not in c.post(URL, headers=H, content=valid).content


def test_immutable_replays(web):
    import json

    with client(web) as c:
        for index in range(18):
            for mode in ("deterministic", "learned", "combined"):
                replay = json.loads(render(index, mode))
                packet = {"version": "traceweld-replay-1", "index": index, "replay": replay}
                r = c.post(URL, headers=H, content=encode(packet))
                assert r.json() == {"version": "traceweld-open-1", "index": index, "selected": mode}
                replay["report"]["complete"] = not replay["report"]["complete"]
                assert c.post(URL, headers=H, content=encode(packet)).status_code == 422
