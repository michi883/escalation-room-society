from fastapi.testclient import TestClient

from backend.api import app


def test_browser_rendering_is_inline():
    client = TestClient(app)
    resp = client.get("/")

    assert resp.status_code == 200
    assert resp.headers["content-disposition"] == "inline"
