"""اختبارات الـ HTTP API."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from api import registry  # noqa: E402
from api.main import create_app  # noqa: E402
from ecp203 import design_beam  # noqa: E402

EXAMPLES = sorted(p for p in (ROOT / "examples").glob("*.json"))


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("API_KEY", raising=False)
    return TestClient(create_app())


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_elements_lists_every_type(client):
    kinds = {e["type"] for e in client.get("/elements").json()}
    assert kinds == set(registry.FUNCS)
    assert {"beam", "floor_pt", "pt_section"} <= kinds


def test_element_detail_has_params_and_example(client):
    d = client.get("/elements/beam").json()
    names = {p["name"]: p for p in d["params"]}
    assert names["b"]["required"] and not names["Qu"]["required"]
    assert d["example"]["b"] == 250 and d["code"] == "ECP 203-2020"
    assert client.get("/elements/pt_section").json()["code"] == "ACI 318-19"
    assert client.get("/elements/nope").status_code == 404


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_every_example_runs(client, path):
    r = client.post("/design", json=_load(path))
    assert r.status_code == 200, r.text
    body = r.json()
    assert isinstance(body["ok"], bool) and body["disclaimer"]
    first = body["reports"][0] if "reports" in body else body
    assert first["steps"] and first["title"]


def test_design_matches_library(client):
    args = dict(b=250, h=600, fcu=30, fy=400, Mu_pos=180, Mu_neg=220, Qu=210)
    body = client.post("/design/beam", json=args).json()
    rep = design_beam(**args)
    assert body["ok"] == rep.ok
    assert len(body["checks"]) == len(rep.checks)
    assert body["checks"][0]["demand"] == pytest.approx(rep.checks[0].demand)
    assert body["checks"][0]["ref"]["clause"] == rep.checks[0].ref.clause


def test_markdown_format(client):
    r = client.post("/design/beam?format=markdown", json=dict(b=250, h=600, fcu=30, fy=400, Mu_pos=180))
    assert r.headers["content-type"].startswith("text/markdown")
    assert r.text.startswith("# ")


def test_batch(client):
    items = [_load(ROOT / "examples" / "beam.json"), _load(ROOT / "examples" / "column.json")]
    body = client.post("/design", json=items).json()
    assert body["count"] == 2 and len(body["reports"]) == 2


def test_bad_inputs(client):
    assert client.post("/design/nope", json={}).status_code == 404
    assert client.post("/design/beam", json={"b": 250}).status_code == 422          # ناقص
    assert client.post("/design/beam", json={"b": 250, "h": 600, "fcu": 30, "fy": 400, "zzz": 1}).status_code == 422
    assert client.post("/design/beam", json={"b": "x", "h": 600, "fcu": 30, "fy": 400, "Mu_pos": 5}).status_code == 422
    assert client.post("/design", json={"b": 250}).status_code == 422                # من غير type
    assert client.post("/design", json=[]).status_code == 422
    r = client.post("/design", json=[{"type": "beam", "b": 250}])
    assert r.status_code == 422 and "رقم 0" in r.json()["detail"]


def test_batch_limit(monkeypatch):
    monkeypatch.setenv("MAX_ITEMS", "1")
    c = TestClient(create_app())
    item = _load(ROOT / "examples" / "beam.json")
    assert c.post("/design", json=[item, item]).status_code == 413


def test_api_key(monkeypatch):
    monkeypatch.setenv("API_KEY", "s3cret")
    c = TestClient(create_app())
    args = dict(b=250, h=600, fcu=30, fy=400, Mu_pos=180)
    assert c.post("/design/beam", json=args).status_code == 401
    assert c.post("/design/beam", json=args, headers={"X-API-Key": "wrong"}).status_code == 401
    assert c.post("/design/beam", json=args, headers={"X-API-Key": "s3cret"}).status_code == 200
    assert c.get("/health").status_code == 200
