def test_foreign_host_is_rejected(client):
    r = client.get("/api/health", headers={"Host": "evil.example.com"})
    assert r.status_code == 421


def test_ip_host_redirects_to_localhost(client):
    r = client.get("/m/ping?x=1", headers={"Host": "127.0.0.1:47800"}, follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "http://localhost:47800/m/ping?x=1"
    r = client.post("/api/backups", json={}, headers={"Host": "127.0.0.1:47800"})
    assert r.status_code == 403


def test_cross_origin_post_is_rejected(client):
    r = client.post("/api/backups", json={}, headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 403


def test_post_without_origin_is_rejected(client):
    headers = {k: v for k, v in client.headers.items() if k.lower() != "origin"}
    r = client.post("/api/backups", json={}, headers={**headers, "Origin": ""})
    assert r.status_code == 403


def test_cross_site_fetch_metadata_is_rejected(client):
    r = client.post("/api/backups", json={}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


def test_non_json_content_type_is_rejected(client):
    r = client.post(
        "/api/backups", content="x=1", headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    assert r.status_code == 403
    r = client.post("/api/backups", content="{}", headers={"Content-Type": "text/plain"})
    assert r.status_code == 403


def test_get_does_not_change_state(client):
    before = client.get("/api/m/ping/summary").json()
    assert client.get("/api/m/ping/sessions/1/export").status_code in (404, 405)
    assert client.get("/api/m/ping/sessions/1/baseline").status_code in (404, 405)
    assert client.get("/api/m/ping/summary").json() == before


def test_security_headers_and_csp_hash(client):
    r = client.get("/")
    csp = r.headers["content-security-policy"]
    assert "script-src 'self' 'sha256-" in csp
    assert "frame-ancestors 'self'" in csp and "object-src 'none'" in csp
    assert "unsafe-eval" not in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/health").headers["cache-control"] == "no-store"


def test_dev_mode_accepts_extra_hosts(cfg):
    from conftest import make_client

    cfg.dev = True
    cfg.extra_hosts = ["192.0.2.50", "devbox.example.com:47800"]
    with make_client(cfg) as c:
        assert c.get("/api/health", headers={"Host": "192.0.2.50:47800"}).status_code == 200
        assert c.get("/api/health", headers={"Host": "devbox.example.com:47800"}).status_code == 200
        assert c.get("/api/health", headers={"Host": "evil.example.com"}).status_code == 421


def test_proxy_headers_are_ignored(client):
    r = client.get(
        "/api/health", headers={"Host": "evil.example.com", "X-Forwarded-Host": "localhost:47800"}
    )
    assert r.status_code == 421


def test_csp_hashes_cover_inline_scripts_in_any_case(tmp_path):
    import base64
    import hashlib

    from netdeck.security import script_hashes

    index = tmp_path / "index.html"
    index.write_text(
        '<SCRIPT>a()</SCRIPT><script src="x.js"></script><Script type="module">b()</script >',
        encoding="utf-8",
    )

    def digest(code: str) -> str:
        return "'sha256-" + base64.b64encode(hashlib.sha256(code.encode()).digest()).decode() + "'"

    assert script_hashes(index) == [digest("a()"), digest("b()")]


def test_every_answer_has_the_security_headers(cfg, fake_network):
    from fastapi.testclient import TestClient

    from netdeck.app import create_app

    app = create_app(cfg)

    @app.get("/api/broken")
    async def broken():
        raise RuntimeError("test")

    app.router.routes.insert(0, app.router.routes.pop())
    host = "http://localhost:47800"
    with TestClient(app, base_url=host, raise_server_exceptions=False) as c:
        answers = {
            200: c.get("/"),
            307: c.get("/", headers={"Host": "127.0.0.1:47800"}, follow_redirects=False),
            403: c.post("/api/backups", json={}),
            404: c.get("/api/nope"),
            421: c.get("/", headers={"Host": "evil.example.com"}),
            500: c.get("/api/broken"),
        }
    for status, r in answers.items():
        assert r.status_code == status
        assert "default-src 'self'" in r.headers["content-security-policy"], status
        assert r.headers["x-content-type-options"] == "nosniff", status
        assert r.headers["referrer-policy"] == "no-referrer", status
    assert answers[403].headers["cache-control"] == "no-store"
