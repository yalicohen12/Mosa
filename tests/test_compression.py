"""Compression (#75): pre-encoded assets chosen by Accept-Encoding, gzip for API JSON, small bodies left alone."""
import gzip
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import SPAFiles
from app.main import app as mosa

JS = "console.log('x');" * 200  # 3.4 kB


def _client(tmp_path):
    (tmp_path / "index.html").write_text('<div id="root"></div>')
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "app-1.js").write_text(JS)
    (assets / "app-1.js.br").write_bytes(b"BR" * 10)  # content is opaque to the server: only size and headers matter
    (assets / "app-1.js.gz").write_bytes(gzip.compress(JS.encode()))
    (assets / "plain-2.css").write_text("a{}")  # below the precompress threshold: no variants
    app = FastAPI()
    app.mount("/", SPAFiles(directory=tmp_path, html=True), name="web")
    return TestClient(app)


def _raw(c: TestClient, url: str, accept: str) -> tuple[dict[str, str], bytes]:
    with c.stream("GET", url, headers={"accept-encoding": accept}) as r:
        return dict(r.headers), b"".join(r.iter_raw())


def test_brotli_preferred_then_gzip_then_identity(tmp_path):
    c = _client(tmp_path)
    h, body = _raw(c, "/assets/app-1.js", "gzip, deflate, br")
    assert h["content-encoding"] == "br" and body == b"BR" * 10
    assert h["content-type"].startswith("text/javascript") and h["vary"] == "Accept-Encoding"
    assert h["cache-control"] == "public, max-age=31536000, immutable"
    h, body = _raw(c, "/assets/app-1.js", "gzip")
    assert h["content-encoding"] == "gzip" and gzip.decompress(body).decode() == JS
    h, body = _raw(c, "/assets/app-1.js", "identity")
    assert "content-encoding" not in h and body.decode() == JS


def test_full_app_identity_asset_has_a_single_vary(tmp_path):
    from starlette.middleware.gzip import GZipMiddleware
    c = _client(tmp_path)
    wrapped = TestClient(GZipMiddleware(c.app, minimum_size=1024, compresslevel=6))
    h, _ = _raw(wrapped, "/assets/app-1.js", "identity")
    assert h["vary"] == "Accept-Encoding"


def test_assets_without_variants_and_missing_assets(tmp_path):
    c = _client(tmp_path)
    h, body = _raw(c, "/assets/plain-2.css", "br, gzip")
    assert "content-encoding" not in h and body == b"a{}"
    assert c.get("/assets/gone-9.js", headers={"accept-encoding": "br"}).status_code == 404


def test_api_json_is_gzipped_and_small_bodies_are_not():
    c = TestClient(mosa)
    big = c.get("/openapi.json", headers={"accept-encoding": "gzip"})
    assert big.headers["content-encoding"] == "gzip" and "Accept-Encoding" in big.headers["vary"]
    assert json.loads(big.content)["info"]["title"] == "Mosa"  # httpx decodes it transparently
    small = c.get("/api/health", headers={"accept-encoding": "gzip"})
    assert "content-encoding" not in small.headers
