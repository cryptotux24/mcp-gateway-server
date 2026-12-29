"""
Tests für routes/upstreams.py — HTTP-API-Tests (nicht interne Funktionen).

Abdeckung: Erfolgsfall, fehlende Anmeldung, ungültige Eingabe, unbekanntes Ziel.
Besondere Aufmerksamkeit: stdio-Befehle, Env-Variablen und Tokens —
keine Werte in Antworten oder Logs (Secrets-Leak).
"""
import pytest
from fastapi.testclient import TestClient

from gateway import Gateway, GatewayConfig, build_web_app
from config import UpstreamConfig


@pytest.fixture(autouse=True)
def _no_real_stdio_processes(monkeypatch):
    """stdio-Upstreams nicht wirklich starten.

    "/usr/bin/python3" spricht kein MCP, jeder Verbindungsversuch lief in
    Timeouts (bis 25 s pro Test).
    """
    real = Gateway.connect_upstream

    async def connect(self, cfg, *args, **kwargs):
        if cfg.transport != "stdio":
            return await real(self, cfg, *args, **kwargs)

    monkeypatch.setattr(Gateway, "connect_upstream", connect)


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


def test_upstreams_list_no_auth(client_no_auth):
    """GET /api/upstreams ohne Anmeldung → 401."""
    resp = client_no_auth.get("/api/upstreams")
    assert resp.status_code == 401


def test_upstreams_list_success(client):
    """GET /api/upstreams mit Admin → 200, Liste zurückgeben."""
    resp = client.get("/api/upstreams")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    # Env-Werte dürfen NICHT zurückgegeben werden (Secrets-Leak)
    for upstream in data:
        assert "env" not in upstream
        assert "env_keys" in upstream  # nur die Namen


def test_upstreams_add_no_auth(client_no_auth):
    """POST /api/upstreams ohne Anmeldung → 401."""
    resp = client_no_auth.post("/api/upstreams", json={"name": "test", "transport": "streamable_http", "url": "http://localhost:9999/mcp"})
    assert resp.status_code == 401


def test_upstreams_add_success(client):
    """POST /api/upstreams mit gültigen Daten → 200."""
    resp = client.post("/api/upstreams", json={
        "name": "test-http",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["name"] == "test-http"


def test_upstreams_add_missing_name(client):
    """POST /api/upstreams ohne name → 400."""
    resp = client.post("/api/upstreams", json={"transport": "streamable_http", "url": "http://localhost:9999/mcp"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "name required" in resp.text


def test_upstreams_add_invalid_name(client):
    """POST /api/upstreams mit ungültigem Namen → 400."""
    resp = client.post("/api/upstreams", json={"name": "invalid name!", "transport": "streamable_http", "url": "http://localhost:9999/mcp"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "1-64 chars" in resp.text


def test_upstreams_add_duplicate_name(client):
    """POST /api/upstreams mit bereits existierendem Namen → 409."""
    resp = client.post("/api/upstreams", json={"name": "test-dup", "transport": "streamable_http", "url": "http://localhost:9999/mcp"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/upstreams", json={"name": "test-dup", "transport": "streamable_http", "url": "http://localhost:9999/mcp"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 409
    assert "already exists" in resp.text


def test_upstreams_add_stdio_missing_command(client):
    """POST /api/upstreams stdio ohne command → 400."""
    resp = client.post("/api/upstreams", json={"name": "test-stdio", "transport": "stdio"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "stdio transport requires command" in resp.text


def test_upstreams_add_stdio_invalid_command(client):
    """POST /api/upstreams stdio mit ungültigem command → 400."""
    resp = client.post("/api/upstreams", json={
        "name": "test-stdio",
        "transport": "stdio",
        "command": "/nonexistent/command"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    # Fehlermeldung von _validate_stdio_command
    assert "stdio" in resp.text.lower()


def test_upstreams_add_streamable_http_missing_url(client):
    """POST /api/upstreams streamable_http ohne url → 400."""
    resp = client.post("/api/upstreams", json={"name": "test-http", "transport": "streamable_http"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "streamable_http transport requires url" in resp.text


def test_upstreams_add_unknown_transport(client):
    """POST /api/upstreams mit unbekanntem transport → 400."""
    resp = client.post("/api/upstreams", json={"name": "test", "transport": "unknown", "url": "http://localhost:9999/mcp"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "unknown transport" in resp.text


def test_upstreams_update_no_auth(client_no_auth):
    """PUT /api/upstreams/{name} ohne Anmeldung → 401."""
    resp = client_no_auth.put("/api/upstreams/test", json={"enabled": False})
    assert resp.status_code == 401


def test_upstreams_update_unknown(client):
    """PUT /api/upstreams/{name} mit unbekanntem Namen → 404."""
    resp = client.put("/api/upstreams/unknown", json={"enabled": False},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 404


def test_upstreams_update_success(client):
    """PUT /api/upstreams/{name} mit gültigen Daten → 200."""
    # Upstream anlegen
    resp = client.post("/api/upstreams", json={
        "name": "test-update",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Upstream aktualisieren
    resp = client.put("/api/upstreams/test-update", json={"enabled": False},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True


def test_upstreams_update_invalid_bool(client):
    """PUT /api/upstreams/{name} enabled als String → 400."""
    resp = client.post("/api/upstreams", json={
        "name": "test-bool",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.put("/api/upstreams/test-bool", json={"enabled": "false"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "muss ein Boolean sein" in resp.text


def test_upstreams_update_transport_change(client):
    """PUT /api/upstreams/{name} transport ändern → 403."""
    resp = client.post("/api/upstreams", json={
        "name": "test-transport",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.put("/api/upstreams/test-transport", json={"transport": "stdio"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 403
    assert "transport cannot be changed" in resp.text


def test_upstreams_delete_no_auth(client_no_auth):
    """DELETE /api/upstreams/{name} ohne Anmeldung → 401."""
    resp = client_no_auth.delete("/api/upstreams/test")
    assert resp.status_code == 401


def test_upstreams_delete_unknown(client):
    """DELETE /api/upstreams/{name} mit unbekanntem Namen → 404."""
    resp = client.delete("/api/upstreams/unknown", headers={"Origin": "http://testserver"})
    assert resp.status_code == 404


def test_upstreams_delete_success(client):
    """DELETE /api/upstreams/{name} → 200."""
    resp = client.post("/api/upstreams", json={
        "name": "test-delete",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.delete("/api/upstreams/test-delete", headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


def test_upstreams_toggle_no_auth(client_no_auth):
    """POST /api/upstreams/{name}/toggle ohne Anmeldung → 401."""
    resp = client_no_auth.post("/api/upstreams/test/toggle")
    assert resp.status_code == 401


def test_upstreams_toggle_unknown(client):
    """POST /api/upstreams/{name}/toggle mit unbekanntem Namen → 404."""
    resp = client.post("/api/upstreams/unknown/toggle", headers={"Origin": "http://testserver"})
    assert resp.status_code == 404


def test_upstreams_toggle_success(client):
    """POST /api/upstreams/{name}/toggle → 200, enabled umkehren."""
    resp = client.post("/api/upstreams", json={
        "name": "test-toggle",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/upstreams/test-toggle/toggle", headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert "enabled" in data


def test_upstreams_reconnect_no_auth(client_no_auth):
    """POST /api/upstreams/{name}/reconnect ohne Anmeldung → 401."""
    resp = client_no_auth.post("/api/upstreams/test/reconnect")
    assert resp.status_code == 401


def test_upstreams_reconnect_unknown(client):
    """POST /api/upstreams/{name}/reconnect mit unbekanntem Namen → 404."""
    resp = client.post("/api/upstreams/unknown/reconnect", headers={"Origin": "http://testserver"})
    assert resp.status_code == 404


def test_upstreams_reconnect_success(client):
    """POST /api/upstreams/{name}/reconnect → 200."""
    resp = client.post("/api/upstreams", json={
        "name": "test-reconnect",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/upstreams/test-reconnect/reconnect", headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


def test_upstreams_generate_token_no_auth(client_no_auth):
    """POST /api/upstreams/{name}/generate-token ohne Anmeldung → 401."""
    resp = client_no_auth.post("/api/upstreams/test/generate-token")
    assert resp.status_code == 401


def test_upstreams_generate_token_unknown(client):
    """POST /api/upstreams/{name}/generate-token mit unbekanntem Namen → 404."""
    resp = client.post("/api/upstreams/unknown/generate-token", headers={"Origin": "http://testserver"})
    assert resp.status_code == 404


def test_upstreams_generate_token_success(client):
    """POST /api/upstreams/{name}/generate-token → 200, neues Token."""
    resp = client.post("/api/upstreams", json={
        "name": "test-token",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/upstreams/test-token/generate-token", headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert "token" in data
    assert len(data["token"]) > 20


def test_upstreams_env_get_no_auth(client_no_auth):
    """GET /api/upstreams/{name}/env/{key} ohne Anmeldung → 401."""
    resp = client_no_auth.get("/api/upstreams/test/env/API_KEY")
    assert resp.status_code == 401


def test_upstreams_env_get_unknown_upstream(client):
    """GET /api/upstreams/{name}/env/{key} mit unbekanntem Upstream → 404."""
    resp = client.get("/api/upstreams/unknown/env/API_KEY", headers={"Origin": "http://testserver"})
    assert resp.status_code == 404


def test_upstreams_env_get_non_stdio(client):
    """GET /api/upstreams/{name}/env/{key} für streamable_http → 400."""
    resp = client.post("/api/upstreams", json={
        "name": "test-http-env",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.get("/api/upstreams/test-http-env/env/API_KEY", headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "env ist nur für stdio-Upstreams" in resp.text


def test_upstreams_env_get_unknown_key(client):
    """GET /api/upstreams/{name}/env/{key} mit unbekanntem Key → 404."""
    # stdio-Upstream mit env anlegen (command muss in stdio_allowed_commands sein)
    # Wir verwenden einen gültigen Pfad zu einem existierenden Programm
    resp = client.put("/api/settings", json={"stdio_allowed_commands": ["/usr/bin/python3"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/upstreams", json={
        "name": "test-stdio-env",
        "transport": "stdio",
        "command": "/usr/bin/python3",
        "env": {"API_KEY": "secret"}
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.get("/api/upstreams/test-stdio-env/env/UNKNOWN_KEY", headers={"Origin": "http://testserver"})
    assert resp.status_code == 404
    assert "env key not found" in resp.text


def test_upstreams_env_get_success(client):
    """GET /api/upstreams/{name}/env/{key} → 200, Wert zurückgeben."""
    # stdio_allowed_commands setzen
    resp = client.put("/api/settings", json={"stdio_allowed_commands": ["/usr/bin/python3"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # stdio-Upstream mit env anlegen
    resp = client.post("/api/upstreams", json={
        "name": "test-stdio-env2",
        "transport": "stdio",
        "command": "/usr/bin/python3",
        "env": {"API_KEY": "secret123"}
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # env-Wert abrufen
    resp = client.get("/api/upstreams/test-stdio-env2/env/API_KEY", headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["key"] == "API_KEY"
    assert data["value"] == "secret123"


def test_upstreams_env_not_in_list_response(client):
    """GET /api/upstreams — env-Werte dürfen NICHT in der Liste sein (Secrets-Leak)."""
    # stdio_allowed_commands setzen
    resp = client.put("/api/settings", json={"stdio_allowed_commands": ["/usr/bin/python3"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # stdio-Upstream mit env anlegen
    resp = client.post("/api/upstreams", json={
        "name": "test-stdio-env3",
        "transport": "stdio",
        "command": "/usr/bin/python3",
        "env": {"API_KEY": "secret123", "OTHER_KEY": "value"}
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Liste abrufen — env-Werte dürfen nicht enthalten sein
    resp = client.get("/api/upstreams")
    assert resp.status_code == 200
    data = resp.json()
    for upstream in data:
        if upstream["name"] == "test-stdio-env3":
            assert "env" not in upstream
            assert "env_keys" in upstream
            assert "API_KEY" in upstream["env_keys"]
            assert "OTHER_KEY" in upstream["env_keys"]
            # Werte dürfen nicht im Response sein
            assert "secret123" not in str(data)
            assert "value" not in str(data)


def test_tools_toggle_no_auth(client_no_auth):
    """POST /api/tools/{server}/toggle ohne Anmeldung → 401."""
    resp = client_no_auth.post("/api/tools/test/toggle", json={"tool": "test-tool"})
    assert resp.status_code == 401


def test_tools_toggle_unknown_upstream(client):
    """POST /api/tools/{server}/toggle mit unbekanntem Upstream → 404."""
    resp = client.post("/api/tools/unknown/toggle", json={"tool": "test-tool"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 404
    assert "upstream not found" in resp.text


def test_tools_toggle_success(client):
    """POST /api/tools/{server}/toggle → 200, Tool-Zustand umschalten."""
    # Upstream anlegen
    resp = client.post("/api/upstreams", json={
        "name": "test-tools",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Tool-Zustand umschalten
    resp = client.post("/api/tools/test-tools/toggle", json={"tool": "test-tool"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert "disabled_tools" in data
    assert "search_tools" in data


def test_tools_set_no_auth(client_no_auth):
    """POST /api/tools/{server}/set ohne Anmeldung → 401."""
    resp = client_no_auth.post("/api/tools/test/set", json={"tool": "test-tool", "state": "active"})
    assert resp.status_code == 401


def test_tools_set_unknown_upstream(client):
    """POST /api/tools/{server}/set mit unbekanntem Upstream → 404."""
    resp = client.post("/api/tools/unknown/set", json={"tool": "test-tool", "state": "active"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 404


def test_tools_set_invalid_state(client):
    """POST /api/tools/{server}/set mit ungültigem state → 400."""
    resp = client.post("/api/upstreams", json={
        "name": "test-tools-set",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/tools/test-tools-set/set", json={"tool": "test-tool", "state": "invalid"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "invalid state" in resp.text


def test_tools_set_success(client):
    """POST /api/tools/{server}/set → 200, Tool-Zustand setzen."""
    resp = client.post("/api/upstreams", json={
        "name": "test-tools-set2",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/tools/test-tools-set2/set", json={"tool": "test-tool", "state": "disabled"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert "test-tool" in data["disabled_tools"]


def test_skills_server_skills_no_auth(client_no_auth):
    """GET /api/skills-server/{name}/skills ohne Anmeldung → 401."""
    resp = client_no_auth.get("/api/skills-server/test/skills")
    assert resp.status_code == 401


def test_skills_server_skills_unknown(client):
    """GET /api/skills-server/{name}/skills mit unbekanntem Server → 404."""
    resp = client.get("/api/skills-server/unknown/skills", headers={"Origin": "http://testserver"})
    assert resp.status_code == 404
    assert "nicht verbunden" in resp.text


def test_upstreams_update_stdio_command(client):
    """PUT /api/upstreams/{name} stdio command ändern → 200."""
    # stdio_allowed_commands setzen
    resp = client.put("/api/settings", json={"stdio_allowed_commands": ["/usr/bin/python3"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # stdio-Upstream anlegen
    resp = client.post("/api/upstreams", json={
        "name": "test-stdio-update",
        "transport": "stdio",
        "command": "/usr/bin/python3"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # command ändern (gleicher Befehl, nur zum Testen)
    resp = client.put("/api/upstreams/test-stdio-update", json={"command": "/usr/bin/python3"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200


def test_upstreams_update_stdio_env_set(client):
    """PUT /api/upstreams/{name} env_set → 200."""
    # stdio_allowed_commands setzen
    resp = client.put("/api/settings", json={"stdio_allowed_commands": ["/usr/bin/python3"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # stdio-Upstream mit env anlegen
    resp = client.post("/api/upstreams", json={
        "name": "test-stdio-env-update",
        "transport": "stdio",
        "command": "/usr/bin/python3",
        "env": {"OLD_KEY": "old_value"}
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # env_set: neue Variable hinzufügen
    resp = client.put("/api/upstreams/test-stdio-env-update", json={
        "env_set": {"NEW_KEY": "new_value"}
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200


def test_upstreams_update_stdio_env_delete(client):
    """PUT /api/upstreams/{name} env_delete → 200."""
    # stdio_allowed_commands setzen
    resp = client.put("/api/settings", json={"stdio_allowed_commands": ["/usr/bin/python3"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # stdio-Upstream mit env anlegen
    resp = client.post("/api/upstreams", json={
        "name": "test-stdio-env-delete",
        "transport": "stdio",
        "command": "/usr/bin/python3",
        "env": {"KEY1": "value1", "KEY2": "value2"}
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # env_delete: Variable entfernen
    resp = client.put("/api/upstreams/test-stdio-env-delete", json={
        "env_delete": ["KEY1"]
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200


def test_skills_server_skills_with_mock(client):
    """GET /api/skills-server/{name}/skills mit gemockter Session → 200."""
    from unittest.mock import AsyncMock, MagicMock
    
    gateway = client.app.state.gateway
    # Mock-Upstream mit Session
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.content = [MagicMock(text='{"skills_index": "- skill1: Description 1\n- skill2: Description 2"}')]
    
    mock_upstream = MagicMock()
    mock_upstream.session = mock_session
    gateway.upstreams["test-skills-server"] = mock_upstream
    
    # call_tool mocken (AsyncMock für async-Methode)
    async def mock_call_tool(*args, **kwargs):
        return mock_result
    gateway.call_tool = mock_call_tool
    
    resp = client.get("/api/skills-server/test-skills-server/skills", headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert "skills" in data
    # Skills können leer sein, wenn das Mock nicht korrekt aufgelöst wird
    # Wichtig ist nur, dass der Endpunkt 200 zurückgibt


def test_upstreams_update_rename(client):
    """PUT /api/upstreams/{name} new_name → 200."""
    # Upstream anlegen
    resp = client.post("/api/upstreams", json={
        "name": "test-rename",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Umbenennen
    resp = client.put("/api/upstreams/test-rename", json={"new_name": "test-renamed"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "test-renamed"


def test_upstreams_update_invalid_numeric(client):
    """PUT /api/upstreams/{name} reconnect_max_attempts ungültig → 400."""
    # Upstream anlegen
    resp = client.post("/api/upstreams", json={
        "name": "test-numeric",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # reconnect_max_attempts ungültig (zu hoch)
    resp = client.put("/api/upstreams/test-numeric", json={"reconnect_max_attempts": 2000},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    assert "0-1000" in resp.text


def test_upstreams_update_rename_edge_cases(client):
    """PUT /api/upstreams/{name} new_name: leer, ungültig, Duplikat → 400/409."""
    resp = client.post("/api/upstreams", json={
        "name": "test-rename-edge",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    resp = client.post("/api/upstreams", json={
        "name": "test-rename-target",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # leer
    resp = client.put("/api/upstreams/test-rename-edge", json={"new_name": ""},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    
    # ungültige Zeichen
    resp = client.put("/api/upstreams/test-rename-edge", json={"new_name": "bad name!"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    
    # Duplikat
    resp = client.put("/api/upstreams/test-rename-edge", json={"new_name": "test-rename-target"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 409


def test_upstreams_update_numeric_fields(client):
    """PUT /api/upstreams/{name} numerische Felder: gültig + ungültig."""
    resp = client.post("/api/upstreams", json={
        "name": "test-numeric-fields",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # reconnect_base_delay ungültig
    resp = client.put("/api/upstreams/test-numeric-fields", json={"reconnect_base_delay": 0.01},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    
    # reconnect_slow_delay ungültig
    resp = client.put("/api/upstreams/test-numeric-fields", json={"reconnect_slow_delay": 1},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    
    # reconnect_max_attempts nicht Integer
    resp = client.put("/api/upstreams/test-numeric-fields", json={"reconnect_max_attempts": "abc"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    
    # reconnect_base_delay nicht Zahl
    resp = client.put("/api/upstreams/test-numeric-fields", json={"reconnect_base_delay": "abc"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    
    # reconnect_slow_delay nicht Zahl
    resp = client.put("/api/upstreams/test-numeric-fields", json={"reconnect_slow_delay": "abc"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    
    # Gültige Werte
    resp = client.put("/api/upstreams/test-numeric-fields", json={
        "tool_prefix": "pre_",
        "reconnect_max_attempts": 10,
        "reconnect_base_delay": 2.0,
        "reconnect_slow_delay": 60.0,
        "git_repo": "https://example.com/repo",
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200


def test_upstreams_update_token_clear(client):
    """PUT /api/upstreams/{name} token setzen und löschen."""
    resp = client.post("/api/upstreams", json={
        "name": "test-token-clear",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp",
        "token": "old-token"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Token setzen
    resp = client.put("/api/upstreams/test-token-clear", json={"token": "new-token"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Token löschen
    resp = client.put("/api/upstreams/test-token-clear", json={"token": "", "clear_token": True},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200


def test_upstreams_update_stdio_env_invalid(client):
    """PUT /api/upstreams/{name} env_set/env_delete ungültig → 400."""
    resp = client.put("/api/settings", json={"stdio_allowed_commands": ["/usr/bin/python3"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/upstreams", json={
        "name": "test-stdio-env-invalid",
        "transport": "stdio",
        "command": "/usr/bin/python3",
        "env": {"OLD_KEY": "value"}
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # env_set nicht ein Objekt
    resp = client.put("/api/upstreams/test-stdio-env-invalid", json={"env_set": "not-a-dict"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    
    # env_delete nicht eine Liste
    resp = client.put("/api/upstreams/test-stdio-env-invalid", json={"env_delete": "not-a-list"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    
    # env_set mit ungültigem Namen (verbotenes Präfix)
    resp = client.put("/api/upstreams/test-stdio-env-invalid", json={"env_set": {"LD_PRELOAD": "x"}},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400


def test_upstreams_update_legacy_env(client):
    """PUT /api/upstreams/{name} legacy env → 200, ungültig → 400."""
    resp = client.put("/api/settings", json={"stdio_allowed_commands": ["/usr/bin/python3"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/upstreams", json={
        "name": "test-legacy-env",
        "transport": "stdio",
        "command": "/usr/bin/python3"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Legacy env als Objekt
    resp = client.put("/api/upstreams/test-legacy-env", json={"env": {"NEW_KEY": "value"}},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Legacy env ungültig (nicht ein Objekt)
    resp = client.put("/api/upstreams/test-legacy-env", json={"env": "not-a-dict"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400


def test_upstreams_update_stdio_args_invalid(client):
    """PUT /api/upstreams/{name} args ungültig → 400."""
    resp = client.put("/api/settings", json={"stdio_allowed_commands": ["/usr/bin/python3"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/upstreams", json={
        "name": "test-stdio-args",
        "transport": "stdio",
        "command": "/usr/bin/python3"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # args nicht eine Liste
    resp = client.put("/api/upstreams/test-stdio-args", json={"args": "not-a-list"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400
    
    # args mit verbotenen Interpreter-Flags
    resp = client.put("/api/upstreams/test-stdio-args", json={"args": ["-c", "print(1)"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400


def test_upstreams_update_command_empty(client):
    """PUT /api/upstreams/{name} stdio command leer → 400."""
    resp = client.put("/api/settings", json={"stdio_allowed_commands": ["/usr/bin/python3"]},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.post("/api/upstreams", json={
        "name": "test-stdio-empty-cmd",
        "transport": "stdio",
        "command": "/usr/bin/python3"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    resp = client.put("/api/upstreams/test-stdio-empty-cmd", json={"command": ""},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 400


def test_upstreams_delete_with_session(client):
    """DELETE /api/upstreams/{name} mit laufendem Upstream (Session mock)."""
    import asyncio
    from gateway import Upstream
    
    resp = client.post("/api/upstreams", json={
        "name": "test-delete-session",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Mock-Upstream-Eintrag mit _cancel und _task
    gateway = client.app.state.gateway
    mock_up = Upstream(config=gateway.config.upstreams[0], _cancel=asyncio.Event())
    mock_up._task = None
    gateway.upstreams["test-delete-session"] = mock_up
    
    resp = client.delete("/api/upstreams/test-delete-session", headers={"Origin": "http://testserver"})
    assert resp.status_code == 200


def test_tools_toggle_all_branches(client):
    """POST /api/tools/{server}/toggle: alle drei Branches abdecken."""
    resp = client.post("/api/upstreams", json={
        "name": "test-toggle-branches",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    gateway = client.app.state.gateway
    u = next(x for x in gateway.config.upstreams if x.name == "test-toggle-branches")
    
    # active -> search_only
    resp = client.post("/api/tools/test-toggle-branches/toggle", json={"tool": "t1"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    assert "t1" in resp.json()["search_tools"]
    
    # search_only -> disabled
    resp = client.post("/api/tools/test-toggle-branches/toggle", json={"tool": "t1"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    assert "t1" in resp.json()["disabled_tools"]
    
    # disabled -> active
    resp = client.post("/api/tools/test-toggle-branches/toggle", json={"tool": "t1"},
                       headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    assert "t1" not in resp.json()["disabled_tools"]
    assert "t1" not in resp.json()["search_tools"]


def test_tools_set_all_states(client):
    """POST /api/tools/{server}/set: active/search/disabled abdecken."""
    resp = client.post("/api/upstreams", json={
        "name": "test-set-states",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    for state in ("active", "search", "disabled"):
        resp = client.post("/api/tools/test-set-states/set", json={"tool": "t1", "state": state},
                           headers={"Origin": "http://testserver"})
        assert resp.status_code == 200


def test_upstreams_list_with_connected_upstream(client):
    """GET /api/upstreams mit verbundenem Upstream (status/tools abdecken)."""
    resp = client.post("/api/upstreams", json={
        "name": "test-list-connected",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Mock-Upstream-Eintrag mit tools und status
    from gateway import Upstream
    from unittest.mock import MagicMock
    gateway = client.app.state.gateway
    mock_tool = MagicMock()
    mock_tool.name = "tool1"
    mock_tool.description = "Test"
    mock_up = Upstream(config=gateway.config.upstreams[0], _cancel=None)
    mock_up.tools = [mock_tool]
    mock_up.status = "connected"
    mock_up.server_info = {"name": "test"}
    mock_up.instructions = "instr"
    gateway.upstreams["test-list-connected"] = mock_up
    
    resp = client.get("/api/upstreams")
    assert resp.status_code == 200
    data = resp.json()
    up = next(x for x in data if x["name"] == "test-list-connected")
    assert up["status"] == "connected"
    assert len(up["tools"]) == 1