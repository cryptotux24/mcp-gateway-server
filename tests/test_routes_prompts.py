"""
Tests für routes/prompts.py — HTTP-API-Tests (nicht interne Funktionen).

Abdeckung: Erfolgsfall, fehlende Anmeldung, ungültige Eingabe, unbekanntes Ziel.
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, MagicMock

from gateway import Gateway, GatewayConfig, build_web_app
from config import UpstreamConfig


@pytest.fixture
def client():
    """TestClient mit Admin-Login (CSRF: Origin-Header nötig)."""
    cfg = GatewayConfig()
    gw = Gateway(cfg)
    app = build_web_app(gw)
    with TestClient(app) as c:
        c.post("/login", data={"username": "admin", "password": "changeme"},
               headers={"Origin": "http://testserver"})
        # Gateway-Referenz für Tests verfügbar machen
        c.app.state.gateway = gw
        yield c


@pytest.fixture
def client_no_auth():
    """TestClient ohne Anmeldung."""
    cfg = GatewayConfig()
    gw = Gateway(cfg)
    app = build_web_app(gw)
    with TestClient(app) as c:
        yield c


def test_prompts_list_no_auth(client_no_auth):
    """GET /api/prompts ohne Anmeldung → 401."""
    resp = client_no_auth.get("/api/prompts")
    assert resp.status_code == 401


def test_prompts_list_success(client):
    """GET /api/prompts mit Admin → 200, leere Liste wenn keine Upstreams."""
    resp = client.get("/api/prompts")
    assert resp.status_code == 200
    data = resp.json()
    assert "prompts" in data
    assert "resources" in data
    assert "templates" in data
    assert isinstance(data["prompts"], list)


def test_prompts_list_refresh(client):
    """GET /api/prompts?refresh=true → 200, ruft neu ab."""
    resp = client.get("/api/prompts?refresh=true")
    assert resp.status_code == 200
    data = resp.json()
    assert "updated_at" in data


def test_resources_list_no_auth(client_no_auth):
    """GET /api/resources ohne Anmeldung → 401."""
    resp = client_no_auth.get("/api/resources")
    assert resp.status_code == 401


def test_resources_list_success(client):
    """GET /api/resources mit Admin → 200."""
    resp = client.get("/api/resources")
    assert resp.status_code == 200
    data = resp.json()
    assert "resources" in data
    assert "templates" in data


def test_prompt_get_no_auth(client_no_auth):
    """POST /api/prompts/get ohne Anmeldung → 401."""
    resp = client_no_auth.post("/api/prompts/get", json={"server": "test", "name": "test"})
    assert resp.status_code == 401


def test_prompt_get_missing_fields(client):
    """POST /api/prompts/get ohne server/name → 400."""
    resp = client.post("/api/prompts/get", json={}, headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "server and name required" in resp.text


def test_prompt_get_unknown_server(client):
    """POST /api/prompts/get mit unbekanntem Server → 503."""
    resp = client.post("/api/prompts/get", json={"server": "unknown", "name": "test"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 503
    assert "not connected" in resp.text


def test_resource_read_no_auth(client_no_auth):
    """POST /api/resources/read ohne Anmeldung → 401."""
    resp = client_no_auth.post("/api/resources/read", json={"server": "test", "uri": "test"})
    assert resp.status_code == 401


def test_resource_read_missing_fields(client):
    """POST /api/resources/read ohne server/uri → 400."""
    resp = client.post("/api/resources/read", json={}, headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "server and uri required" in resp.text


def test_resource_read_unknown_server(client):
    """POST /api/resources/read mit unbekanntem Server → 503."""
    resp = client.post("/api/resources/read", json={"server": "unknown", "uri": "file:///test"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 503
    assert "not connected" in resp.text


def test_prompts_with_connected_upstream(client):
    """GET /api/prompts mit verbundenem Upstream → Prompt-Liste."""
    # Upstream zur Config hinzufügen
    gateway = client.app.state.gateway
    gateway.config.upstreams.append(UpstreamConfig(
        name="test-http",
        transport="streamable_http",
        url="http://localhost:9999/mcp"
    ))
    
    # Prompts abrufen (refresh, damit Cache neu gebaut wird)
    resp = client.get("/api/prompts?refresh=true")
    assert resp.status_code == 200
    # Keine Fehler, auch wenn keine Prompts verfügbar sind
    data = resp.json()
    assert isinstance(data.get("errors", []), list)


def test_prompt_get_with_mock_session(client):
    """POST /api/prompts/get mit gemockter Session → 200."""
    from unittest.mock import AsyncMock, MagicMock
    
    gateway = client.app.state.gateway
    # Mock-Upstream mit Session
    mock_session = AsyncMock()
    mock_session.get_prompt = AsyncMock(return_value=MagicMock(
        messages=[MagicMock(role="user", content=MagicMock(type="text", text="Test"))],
        description="Test Prompt",
        result_type=None
    ))
    
    mock_upstream = MagicMock()
    mock_upstream.session = mock_session
    mock_upstream.status = "connected"
    gateway.upstreams["test-server"] = mock_upstream
    
    resp = client.post("/api/prompts/get", json={"server": "test-server", "name": "test-prompt"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert "messages" in data
    assert "description" in data


def test_resource_read_with_mock_session(client):
    """POST /api/resources/read mit gemockter Session → 200."""
    from unittest.mock import AsyncMock, MagicMock
    
    gateway = client.app.state.gateway
    # Mock-Upstream mit Session
    mock_session = AsyncMock()
    mock_session.read_resource = AsyncMock(return_value=MagicMock(
        contents=[MagicMock(uri="file:///test", mime_type="text/plain", text="Test Content")],
        result_type=None
    ))
    
    mock_upstream = MagicMock()
    mock_upstream.session = mock_session
    mock_upstream.status = "connected"
    gateway.upstreams["test-server"] = mock_upstream
    
    resp = client.post("/api/resources/read", json={"server": "test-server", "uri": "file:///test"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert "contents" in data


def test_prompts_list_with_mock_prompts(client):
    """GET /api/prompts mit gemockten Prompts → 200, Prompt-Liste."""
    from unittest.mock import AsyncMock, MagicMock
    
    gateway = client.app.state.gateway
    # Mock-Upstream mit Session und Prompts
    mock_session = AsyncMock()
    mock_session.list_prompts = AsyncMock(return_value=MagicMock(
        prompts=[MagicMock(name="test-prompt", title="Test", description="Desc", arguments=[])]
    ))
    mock_session.list_resources = AsyncMock(side_effect=Exception("not supported"))
    mock_session.list_resource_templates = AsyncMock(side_effect=Exception("not supported"))
    
    mock_upstream = MagicMock()
    mock_upstream.session = mock_session
    mock_upstream.status = "connected"
    mock_upstream.config.name = "test-server"
    gateway.upstreams["test-server"] = mock_upstream
    
    resp = client.get("/api/prompts?refresh=true")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["prompts"]) >= 1


def test_resources_list_with_mock_resources(client):
    """GET /api/resources mit gemockten Resources → 200, Resource-Liste."""
    from unittest.mock import AsyncMock, MagicMock
    
    gateway = client.app.state.gateway
    # Mock-Upstream mit Session und Resources
    mock_session = AsyncMock()
    mock_session.list_prompts = AsyncMock(side_effect=Exception("not supported"))
    mock_session.list_resources = AsyncMock(return_value=MagicMock(
        resources=[MagicMock(name="test-resource", title="Test", uri="file:///test", 
                           description="Desc", mime_type="text/plain", size=100,
                           annotations=None, meta={})]
    ))
    mock_session.list_resource_templates = AsyncMock(return_value=MagicMock(
        resource_templates=[MagicMock(name="test-template", title="Test", uri_template="file:///{path}",
                                     description="Desc", mime_type="text/plain",
                                     annotations=None, meta={})]
    ))
    
    mock_upstream = MagicMock()
    mock_upstream.session = mock_session
    mock_upstream.status = "connected"
    mock_upstream.config.name = "test-server"
    gateway.upstreams["test-server"] = mock_upstream
    
    resp = client.get("/api/resources?refresh=true")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["resources"]) >= 1
    assert len(data["templates"]) >= 1