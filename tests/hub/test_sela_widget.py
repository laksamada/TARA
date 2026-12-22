"""The Sela shop with and without the Tara widget, and without the older practice portal."""
import httpx
import pytest
from fastapi.testclient import TestClient

from shop.main import create_app, script_policy, settings_for

ORIGIN, KEY = "https://lapor.example", "pk_0123456789abcdef"
PAGE = "<!doctype html><html><head><title>Sela</title></head><body><main>Toko</main><script>boot()</script></body></html>"
TAG = f'<script src="{ORIGIN}/widget/v1.js" data-site="{KEY}" crossorigin async></script>'


@pytest.fixture
def shop(tmp_path, monkeypatch):
    def block(*args, **kwargs):
        pytest.fail("These tests cannot read credentials or use the network")
    monkeypatch.setattr("shop.main.dotenv_values", block)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", block)
    web = tmp_path / "out"
    web.mkdir()
    (web / "index.html").write_text(PAGE, encoding="utf-8")
    (web / "404.html").write_text(PAGE.replace("Toko", "Tidak ada"), encoding="utf-8")
    (web / "app.js").write_text("// </body>", encoding="utf-8")

    def build(**env):
        app = create_app(tmp_path, settings=settings_for(tmp_path, {}, background=False), web=web, env=env, background=False)
        return TestClient(app)
    build.web = web
    return build


def test_defaults_are_unchanged(shop):
    client = shop()
    page = client.get("/")
    assert page.text == PAGE and "etag" in page.headers
    assert page.headers["content-security-policy"] == script_policy(shop.web / "index.html")
    assert client.get("/", headers={"If-None-Match": page.headers["etag"]}).status_code == 304


def test_widget_in_every_storefront_page(shop):
    client = shop(TARA_WIDGET_ORIGIN=ORIGIN + "/", TARA_SITE_KEY=KEY)
    for path, status in (("/", 200), ("/index.html", 200), ("/tidak-ada", 404)):
        page = client.get(path)
        assert page.status_code == status and page.text.endswith(TAG + "</body></html>") and page.text.count(TAG) == 1
        assert int(page.headers["content-length"]) == len(page.content) and "etag" not in page.headers
        policy = dict(part.strip().split(" ", 1) for part in page.headers["content-security-policy"].split(";"))
        assert policy["script-src"].endswith(f" {ORIGIN}/widget/") and "'sha256-" in policy["script-src"]
        assert policy["frame-src"] == f"{ORIGIN}/frame/" and policy["frame-ancestors"] == "'none'"
        assert policy["connect-src"] == "'self'" and "unsafe-inline" not in policy["script-src"]
        assert page.headers["x-frame-options"] == "DENY" and page.headers["cache-control"] == "no-cache"
    assert client.head("/").status_code == 200
    # A browser that still holds the page from before the widget gets the new one.
    assert client.get("/", headers={"If-Modified-Since": "Fri, 01 Jan 2100 00:00:00 GMT", "Range": "bytes=0-5"}).text.count(TAG) == 1
    assert client.get("/app.js").text == "// </body>"
    assert client.get("/health").json() == {"ok": True, "service": "sela"}


@pytest.mark.parametrize("origin, key", [
    ("https://lapor.example", ""), ("", KEY), ("http://lapor.example", KEY), ("https://lapor.example/x", KEY),
    ("https://a.example; script-src *", KEY), ('https://a.example"><script>', KEY), (ORIGIN, 'pk_"><script>alert(1)</script>'),
    (ORIGIN, "sk_0123456789abcdef")])
def test_wrong_settings_stop_the_start(shop, origin, key):
    with pytest.raises(ValueError, match="TARA_WIDGET_ORIGIN"):
        shop(TARA_WIDGET_ORIGIN=origin, TARA_SITE_KEY=key)


def test_practice_portal_can_be_left_out(shop):
    with shop() as client:
        assert client.get("/api/tara/session").status_code == 200
    with shop(TARA_PRACTICE="off") as client:
        for path in ("/api/tara/session", "/tara/", "/tara"):
            assert client.get(path).status_code == 404, path
        assert client.get("/health").json()["ok"] and client.get("/").text == PAGE


def test_local_tara_is_allowed_for_development(shop):
    page = shop(TARA_WIDGET_ORIGIN="http://127.0.0.1:8080", TARA_SITE_KEY=KEY).get("/")
    assert "frame-src http://127.0.0.1:8080/frame/" in page.headers["content-security-policy"]
