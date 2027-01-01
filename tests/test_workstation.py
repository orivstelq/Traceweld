import pytest
from fastapi.testclient import TestClient
from traceweld.offline.core import dump, import_data, load
from traceweld.offline.examples import example

from traceweld.workbench.__main__ import workstation


def test_opt_in(tmp_path):
    for part in ("evidence", "brand", "_next"):
        (tmp_path / part).mkdir()
    (tmp_path / "evidence/index.html").write_text("test")
    url = "/api/engineering/bundle"
    with TestClient(workstation(tmp_path)) as client:
        assert client.get(url).status_code == 204
    path = tmp_path / "bundle"
    for which in ("incomplete", "native"):
        raw, _ = example(which)
        bundle = import_data(raw, "native" if which == "native" else "otlp")
        path.write_bytes(dump(bundle))
        with TestClient(workstation(tmp_path, path)) as client:
            assert client.get("/").url.path == "/evidence/"
            assert client.get("/api/engineering/replay/0").status_code == 200
            assert client.get(url, headers={"host": "invalid.example"}).status_code == 400
            assert client.post(url).status_code == 405
            response = client.get(url)
            assert response.headers["cache-control"] == "no-store"
            assert load(response.content) == bundle
            assert response.headers["cross-origin-resource-policy"] == "same-origin"
    path.write_bytes(b"{}")
    with pytest.raises(ValueError):
        workstation(tmp_path, path)
