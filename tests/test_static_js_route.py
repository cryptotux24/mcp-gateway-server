"""Tests für den /static/js/{name}.js Handler (C2-Modularisierung).

Prüft, dass ES-Module aus static/js/ ausgeliefert werden, nur .js-Dateien
direkt unter static/js/ akzeptiert werden und Pfad-Traversal abgelehnt wird.
"""

import pytest
from fastapi.testclient import TestClient
from pathlib import Path

import gateway
import webapp
from gateway import Gateway, GatewayConfig
from gateway import hash_password


@pytest.fixture
def app(tmp_path):
    users_file = tmp_path / "users.json"
    users_file.write_text(__import__("json").dumps({
        "admin": {"password_hash": hash_password("test-pass-123")}
    }))
    (tmp_path / "sessions.json").write_text("{}")
    (tmp_path / "tool_state.json").write_text("{}")
    (tmp_path / "audit.json").write_text("[]")
    (tmp_path / "config.json").write_text("{}")

    old = (gateway.USERS_PATH, gateway.SESSION_PATH, gateway.TOOL_STATE_PATH,
           gateway.AUDIT_PATH, gateway.CONFIG_PATH)
    gateway.USERS_PATH = users_file
    gateway.SESSION_PATH = tmp_path / "sessions.json"
    gateway.TOOL_STATE_PATH = tmp_path / "tool_state.json"
    gateway.AUDIT_PATH = tmp_path / "audit.json"
    gateway.CONFIG_PATH = tmp_path / "config.json"

    gw = Gateway(GatewayConfig())
    app = webapp.build_web_app(gw)

    yield app

    (gateway.USERS_PATH, gateway.SESSION_PATH, gateway.TOOL_STATE_PATH,
     gateway.AUDIT_PATH, gateway.CONFIG_PATH) = old


def test_serves_js_module(app):
    import routes.static as rs
    # BASE_DIR comes from the gateway module used by the route.
    # Achtung: eine eindeutige Datei verwenden — "core.js" ist ein
    # echtes Modul und darf nicht ueberschrieben/geloescht werden.
    g = rs._gw()
    js_dir = Path(g.BASE_DIR) / "static" / "js"
    js_dir.mkdir(parents=True, exist_ok=True)
    test_file = js_dir / "_test_route_module.js"
    test_file.write_text("// test module")
    try:
        with TestClient(app) as client:
            resp = client.get("/static/js/_test_route_module.js")
            assert resp.status_code == 200
            assert resp.headers["content-type"].startswith("application/javascript")
            assert resp.text == "// test module"
    finally:
        test_file.unlink()


def test_rejects_non_js(app):
    with TestClient(app) as client:
        resp = client.get("/static/js/core.txt")
        assert resp.status_code == 404


def test_rejects_missing(app):
    with TestClient(app) as client:
        resp = client.get("/static/js/does_not_exist.js")
        assert resp.status_code == 404


def test_rejects_traversal(app):
    with TestClient(app) as client:
        # ..%2F decodiert zu ../ → muss abgelehnt werden
        resp = client.get("/static/js/..%2Fapp.js")
        assert resp.status_code == 404