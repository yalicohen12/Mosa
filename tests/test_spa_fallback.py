from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import SPAFiles, is_client_route


def _client(tmp_path):
    (tmp_path / "index.html").write_text('<div id="root"></div>')
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app-1.js").write_text("console.log(1)")
    app = FastAPI()

    @app.get("/api/health")
    def health():
        return {"ok": True}

    app.mount("/", SPAFiles(directory=tmp_path, html=True), name="web")
    return TestClient(app)


def test_client_routes_serve_index(tmp_path):
    c = _client(tmp_path)
    for url in ("/", "/c/AAPL/dcf", "/c/BRK.B/summary", "/c/BF.B"):
        r = c.get(url)
        assert r.status_code == 200 and '<div id="root"' in r.text, url
    assert c.get("/assets/app-1.js").text == "console.log(1)"


def test_missing_assets_and_api_stay_404(tmp_path):
    c = _client(tmp_path)
    assert c.get("/assets/CompanyPage-old.js").status_code == 404
    assert c.get("/assets/whatever").status_code == 404
    assert c.get("/favicon.png").status_code == 404
    assert c.get("/api/nope").status_code == 404


def test_is_client_route():
    assert is_client_route("") and is_client_route("c/AAPL/summary") and is_client_route("c/BRK.B")
    assert not is_client_route("assets/x.js") and not is_client_route("api/x") and not is_client_route("robots.txt")


def test_hashed_assets_are_immutable_and_html_revalidates(tmp_path):
    c = _client(tmp_path)
    assert c.get("/assets/app-1.js").headers["cache-control"] == "public, max-age=31536000, immutable"
    for url in ("/", "/index.html", "/c/AAPL/dcf"):
        assert c.get(url).headers["cache-control"] == "no-cache", url
