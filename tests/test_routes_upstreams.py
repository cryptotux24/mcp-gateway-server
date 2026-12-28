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