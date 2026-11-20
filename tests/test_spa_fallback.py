from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_client_route_serves_index_but_api_miss_stays_404():
    if not any(getattr(r, "name", "") == "web" for r in app.routes):
        return  # web/dist not built in this checkout
    r = client.get("/c/AAPL/dcf")
    assert r.status_code == 200 and "<div id=\"root\"" in r.text
    assert client.get("/api/nope").status_code == 404
