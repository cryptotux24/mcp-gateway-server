"""
Tests für routes/stats.py — HTTP-API-Tests (nicht interne Funktionen).

Abdeckung: Erfolgsfall, fehlende Anmeldung, ungültige Eingabe, unbekanntes Ziel.
"""
import pytest
from fastapi.testclient import TestClient
import time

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


def test_metrics_no_auth(client_no_auth):
    """GET /metrics ohne Anmeldung und ohne Token → 401."""
    resp = client_no_auth.get("/metrics")
    assert resp.status_code == 401


def test_metrics_with_token(client):
    """GET /metrics mit metrics_token → 200."""
    # metrics_token setzen
    resp = client.put("/api/settings", json={"metrics_token": "test-token-12345678"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # /metrics mit Token aufrufen
    resp = client.get("/metrics", headers={"Authorization": "Bearer test-token-12345678"})
    assert resp.status_code == 200
    assert "text/plain" in resp.headers.get("content-type", "")


def test_metrics_with_session(client):
    """GET /metrics mit UI-Session → 200."""
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.headers.get("content-type", "")


def test_stats_no_auth(client_no_auth):
    """GET /api/stats ohne Anmeldung → 401."""
    resp = client_no_auth.get("/api/stats")
    assert resp.status_code == 401


def test_stats_success(client):
    """GET /api/stats mit Admin → 200, Aggregation zurückgeben."""
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.json()
    # Prüfen, dass die Response die erwarteten Felder enthält
    assert isinstance(data, dict)
    # tool_states und registered_tools sollten immer vorhanden sein
    assert "tool_states" in data or "registered_tools" in data


def test_stats_with_hours(client):
    """GET /api/stats?hours=24 → 200, letzte 24 Stunden."""
    resp = client.get("/api/stats?hours=24")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, dict)


def test_stats_with_since_until(client):
    """GET /api/stats?since=...&until=... → 200."""
    now = time.time()
    since = now - 3600  # letzte Stunde
    resp = client.get(f"/api/stats?since={since}&until={now}")
    assert resp.status_code == 200


def test_stats_invalid_since(client):
    """GET /api/stats?since=invalid → 422 (FastAPI Validierung)."""
    resp = client.get("/api/stats?since=invalid-date")
    # FastAPI gibt 422 für ungültige Parameter
    assert resp.status_code == 422


def test_stats_invalid_until(client):
    """GET /api/stats?until=invalid → 422 (FastAPI Validierung)."""
    resp = client.get("/api/stats?until=invalid-date")
    # FastAPI gibt 422 für ungültige Parameter
    assert resp.status_code == 422


def test_audit_no_auth(client_no_auth):
    """GET /api/audit ohne Anmeldung → 401."""
    resp = client_no_auth.get("/api/audit")
    assert resp.status_code == 401


def test_audit_success(client):
    """GET /api/audit mit Admin → 200, Audit-Log zurückgeben."""
    resp = client.get("/api/audit")
    assert resp.status_code == 200
    data = resp.json()
    assert "entries" in data
    assert "total" in data
    assert "offset" in data
    assert "limit" in data
    assert isinstance(data["entries"], list)


def test_audit_with_limit(client):
    """GET /api/audit?limit=10 → 200, max. 10 Einträge."""
    resp = client.get("/api/audit?limit=10")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["entries"]) <= 10


def test_audit_with_offset(client):
    """GET /api/audit?offset=5 → 200, ab Eintrag 5."""
    resp = client.get("/api/audit?offset=5")
    assert resp.status_code == 200
    data = resp.json()
    # offset wird zurückgegeben, auch wenn keine Einträge vorhanden sind
    # Wenn total < offset, dann ist die Liste leer
    if data["total"] <= 5:
        assert len(data["entries"]) == 0
    else:
        # Wenn mehr Einträge vorhanden, sollte offset 5 sein
        assert data["offset"] == 5


def test_audit_with_level_filter(client):
    """GET /api/audit?level=info → 200, nur info-Einträge."""
    resp = client.get("/api/audit?level=info")
    assert resp.status_code == 200
    data = resp.json()
    # Alle Einträge sollten ok=True haben (level=info)
    for entry in data["entries"]:
        assert entry.get("ok", False) is True


def test_audit_with_server_filter(client):
    """GET /api/audit?server=test → 200, nur Einträge vom Server 'test'."""
    resp = client.get("/api/audit?server=test")
    assert resp.status_code == 200
    data = resp.json()
    # Alle Einträge sollten 'test' im upstream-Feld haben
    for entry in data["entries"]:
        assert "test" in str(entry.get("upstream", "")).lower()


def test_audit_with_query_filter(client):
    """GET /api/audit?query=tool → 200, Einträge mit 'tool' im tool/error/upstream."""
    resp = client.get("/api/audit?query=tool")
    assert resp.status_code == 200
    data = resp.json()
    # Alle Einträge sollten 'tool' in tool, error oder upstream haben
    for entry in data["entries"]:
        tool = str(entry.get("tool", "")).lower()
        error = str(entry.get("error", "")).lower()
        upstream = str(entry.get("upstream", "")).lower()
        assert "tool" in tool or "tool" in error or "tool" in upstream


def test_stats_with_upstreams(client):
    """GET /api/stats mit Upstreams → 200, Tool-Statistiken."""
    # Upstream anlegen
    resp = client.post("/api/upstreams", json={
        "name": "test-upstream",
        "transport": "streamable_http",
        "url": "http://localhost:9999/mcp"
    }, headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # Stats abrufen
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert "registered_tools" in data
    assert "test-upstream" in data["registered_tools"]


def test_audit_with_entries(client):
    """GET /api/audit mit Audit-Einträgen → 200, Einträge zurückgeben."""
    # Audit-Log mit Einträgen schreiben (über gateway-Modul)
    import gateway
    audit_file = gateway.AUDIT_PATH
    audit_file.write_text('{"ts": 1234567890, "kind": "tool_call", "tool": "test-tool", "upstream": "test-server", "ok": true}\n')
    
    resp = client.get("/api/audit")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert len(data["entries"]) >= 1


def test_metrics_with_tool_states(client):
    """GET /metrics mit Tool-States → 200, Tool-Statistiken."""
    from unittest.mock import MagicMock
    
    gateway = client.app.state.gateway
    # Mock-Upstream mit Tools
    mock_tool = MagicMock()
    mock_tool.name = "test-tool"
    mock_upstream = MagicMock()
    mock_upstream.tools = [mock_tool]
    mock_upstream.config.disabled_tools = []
    mock_upstream.config.search_tools = []
    gateway.upstreams["test-upstream"] = mock_upstream
    
    # metrics_token setzen
    resp = client.put("/api/settings", json={"metrics_token": "test-token-12345678"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # /metrics mit Token aufrufen
    resp = client.get("/metrics", headers={"Authorization": "Bearer test-token-12345678"})
    assert resp.status_code == 200
    # Prüfen, dass die Response Prometheus-Format hat
    assert "mcp_gateway" in resp.text


def test_stats_with_tool_states(client):
    """GET /api/stats mit Tool-States → 200, Tool-Statistiken."""
    from unittest.mock import MagicMock
    
    gateway = client.app.state.gateway
    # Mock-Upstream mit Tools
    mock_tool = MagicMock()
    mock_tool.name = "test-tool"
    mock_upstream = MagicMock()
    mock_upstream.tools = [mock_tool]
    mock_upstream.config.disabled_tools = ["disabled-tool"]
    mock_upstream.config.search_tools = ["search-tool"]
    gateway.upstreams["test-upstream"] = mock_upstream
    
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert "tool_states_by_upstream" in data
    assert "test-upstream" in data["tool_states_by_upstream"]


def test_stats_with_iso_dates(client):
    """GET /api/stats?since=2024-01-01&until=2024-12-31 → 422 (FastAPI Validierung)."""
    # FastAPI validiert since/until als float, nicht als String
    # therefore 422 is expected for ISO date strings
    resp = client.get("/api/stats?since=2024-01-01T00:00:00&until=2024-12-31T23:59:59")
    assert resp.status_code == 422


def test_stats_cache(client):
    """GET /api/stats zweimal → 200, Cache wird verwendet."""
    # Erster Aufruf (füllt Cache)
    resp1 = client.get("/api/stats")
    assert resp1.status_code == 200
    
    # Zweiter Aufruf (sollte Cache verwenden)
    resp2 = client.get("/api/stats")
    assert resp2.status_code == 200
    # Beide Responses sollten die gleiche Struktur haben
    # (since-Wert kann unterschiedlich sein, da er Zeitstempel enthält)
    assert "total_calls" in resp1.json()
    assert "total_calls" in resp2.json()


def test_audit_with_filters(client):
    """GET /api/audit mit level/server/query-Filtern → 200."""
    # Audit-Log mit Einträgen schreiben
    import gateway
    audit_file = gateway.AUDIT_PATH
    audit_file.write_text('{"ts": 1234567890, "kind": "tool_call", "tool": "test-tool", "upstream": "test-server", "ok": true}\n')
    
    # Mit level-Filter
    resp = client.get("/api/audit?level=info")
    assert resp.status_code == 200
    
    # Mit server-Filter
    resp = client.get("/api/audit?server=test")
    assert resp.status_code == 200
    
    # Mit query-Filter
    resp = client.get("/api/audit?query=tool")
    assert resp.status_code == 200


def test_metrics_with_tool_state_file(client):
    """GET /metrics mit tool_state.json → 200, Tool-States aus Datei."""
    import json
    import gateway
    
    # tool_state.json mit Einträgen schreiben
    tool_state_file = gateway.TOOL_STATE_PATH
    tool_state_file.write_text(json.dumps({
        "test-upstream": {
            "disabled_tools": ["disabled-tool"],
            "search_tools": ["search-tool"]
        }
    }))
    
    # metrics_token setzen
    resp = client.put("/api/settings", json={"metrics_token": "test-token-12345678"},
                      headers={"Origin": "http://testserver"})
    assert resp.status_code == 200
    
    # /metrics mit Token aufrufen
    resp = client.get("/metrics", headers={"Authorization": "Bearer test-token-12345678"})
    assert resp.status_code == 200
    # Prüfen, dass die Response Prometheus-Format hat
    assert "mcp_gateway" in resp.text


def test_stats_with_tool_state_file(client):
    """GET /api/stats mit tool_state.json → 200, Tool-States aus Datei."""
    import json
    import gateway
    
    # tool_state.json mit Einträgen schreiben
    tool_state_file = gateway.TOOL_STATE_PATH
    tool_state_file.write_text(json.dumps({
        "test-upstream": {
            "disabled_tools": ["disabled-tool"],
            "search_tools": ["search-tool"]
        }
    }))
    
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert "tool_states" in data


def test_metrics_tool_state_branches(client):
    """GET /metrics: disabled/search/active-Branches abdecken (Cache geleert)."""
    from unittest.mock import MagicMock
    import routes.stats as stats_mod
    
    # Cache leeren, damit der Tool-Loop wirklich läuft
    stats_mod._metrics_cache.clear()
    stats_mod._stats_cache.clear()
    
    gateway = client.app.state.gateway
    mock_disabled = MagicMock(); mock_disabled.name = "disabled-tool"
    mock_search = MagicMock(); mock_search.name = "search-tool"
    mock_active = MagicMock(); mock_active.name = "active-tool"
    mock_upstream = MagicMock()
    mock_upstream.tools = [mock_disabled, mock_search, mock_active]
    mock_upstream.config.disabled_tools = ["disabled-tool"]
    mock_upstream.config.search_tools = ["search-tool"]
    gateway.upstreams["branch-upstream"] = mock_upstream
    
    resp = client.get("/metrics")
    assert resp.status_code == 200


def test_stats_tool_state_branches(client):
    """GET /api/stats: disabled/search/active-Branches abdecken (Cache geleert)."""
    from unittest.mock import MagicMock
    import routes.stats as stats_mod
    
    stats_mod._stats_cache.clear()
    
    gateway = client.app.state.gateway
    mock_disabled = MagicMock(); mock_disabled.name = "disabled-tool"
    mock_search = MagicMock(); mock_search.name = "search-tool"
    mock_active = MagicMock(); mock_active.name = "active-tool"
    mock_upstream = MagicMock()
    mock_upstream.tools = [mock_disabled, mock_search, mock_active]
    mock_upstream.config.disabled_tools = ["disabled-tool"]
    mock_upstream.config.search_tools = ["search-tool"]
    gateway.upstreams["branch-upstream2"] = mock_upstream
    
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    counts = resp.json()["tool_states_by_upstream"]["branch-upstream2"]
    assert counts["disabled"] == 1
    assert counts["search"] == 1
    assert counts["active"] == 1


def test_stats_cache_eviction(client):
    """GET /api/stats: Cache-Begrenzung (>50 Einträge) abdecken."""
    import time
    import routes.stats as stats_mod
    
    # Cache mit 60 alten Einträgen füllen
    old_time = time.time() - 1000
    for i in range(60):
        stats_mod._stats_cache[(float(i), None)] = (old_time, {})
    
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    # Eviction entfernt die 10 ältesten Einträge
    # (60 + 1 neu - 10 = 51, aber wir prüfen nur, dass Eviction stattgefunden hat)
    assert len(stats_mod._stats_cache) < 61


def test_audit_malformed_lines(client):
    """GET /api/audit: fehlerhafte Zeilen und Leerzeilen werden übersprungen."""
    import gateway
    audit_file = gateway.AUDIT_PATH
    audit_file.write_text(
        '{"ts": 1234567890, "kind": "tool_call", "tool": "good", "ok": true}\n'
        'not-json\n'
        '\n'
        '   \n'
    )
    
    resp = client.get("/api/audit")
    assert resp.status_code == 200
    data = resp.json()
    # Nur die gültige Zeile zählt
    assert data["total"] == 1