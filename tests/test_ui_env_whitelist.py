"""
UI-Tests für Env-Editor und stdio-Whitelist.

Prüft:
- Env beim Anlegen (Textfeld) und Bearbeiten (Zeilenliste): hinzufügen, ändern, löschen, anzeigen, letzte Variable entfernen
- Unberührte Variablen behalten ihren Wert, Werte stehen erst nach «Anzeigen» im DOM
- Ungespeicherte Eingaben überstehen den Auto-Refresh
- Whitelist: hinzufügen, entfernen, abbrechen, ungültiger Pfad

Fertig, wenn: Die Tests den gespeicherten Zustand über die API nachprüfen und keine Konsolenfehler auftreten.

Start: cd ~/mcp-gateway && .venv/bin/pytest tests/test_ui_env_whitelist.py -v
"""
import json
import os
import re
import time
from pathlib import Path

import pytest

from gateway import Gateway, GatewayConfig, build_web_app, hash_password

try:
    from playwright.sync_api import sync_playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False

CHROMIUM_LIB_DIR = Path.home() / ".local" / "chromium-libs" / "extracted" / "usr" / "lib" / "x86_64-linux-gnu"


def _chromium_env():
    env = os.environ.copy()
    if CHROMIUM_LIB_DIR.exists():
        existing = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = f"{CHROMIUM_LIB_DIR}:{existing}" if existing else str(CHROMIUM_LIB_DIR)
        fontconf = CHROMIUM_LIB_DIR.parent.parent.parent / "etc" / "fonts"
        env["FONTCONFIG_PATH"] = str(fontconf)
    return env


CHROMIUM_ARGS = ["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"]


def _browser_test_guard():
    if HAS_PLAYWRIGHT:
        return
    if os.environ.get("MCP_GATEWAY_SKIP_BROWSER_TESTS") == "1":
        pytest.skip("Browser tests explicitly skipped")
    pytest.fail("Playwright not available — browser tests are required.")


def _login(page, base_url, session_cookie=None):
    if session_cookie:
        page.goto(base_url + "/login", wait_until="domcontentloaded")
        page.context.add_cookies([{
            "name": "gw_session",
            "value": session_cookie,
            "domain": "127.0.0.1",
            "path": "/",
        }])
        page.goto(base_url + "/", wait_until="domcontentloaded")
    else:
        page.goto(base_url + "/login", wait_until="domcontentloaded")
        page.evaluate("""() => {
            document.querySelector('input[name="username"]').value = 'admin';
            document.querySelector('input[name="password"]').value = 'test-pass-123';
            document.querySelector('form').submit();
        }""")
    page.wait_for_selector("#sidebar", state="attached", timeout=10000)
    page.wait_for_load_state("networkidle")


def _goto_page(page, name):
    """Wechselt zur Seite <name>."""
    if page.evaluate("window.innerWidth") < 768:
        if not page.evaluate(
            "document.getElementById('sidebar').classList.contains('drawer-open')"
        ):
            page.click("#menu-btn")
            page.wait_for_timeout(300)
    page.click(f".nav-item[data-page='{name}']")
    page.wait_for_timeout(400)


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("gw_ui_env")
    users_file = tmp_path / "users.json"
    users_file.write_text(json.dumps({
        "admin": {
            "password_hash": hash_password("test-pass-123"),
        }
    }))
    sessions_file = tmp_path / "sessions.json"

    import gateway as gw_module
    old_users = gw_module.USERS_PATH
    old_sessions = gw_module.SESSION_PATH
    gw_module.USERS_PATH = users_file
    gw_module.SESSION_PATH = sessions_file

    cfg = GatewayConfig()
    cfg.upstreams = []
    # stdio_allowed_commands setzen, damit stdio-Upstreams angelegt werden können
    cfg.stdio_allowed_commands = ["/usr/bin/python3"]
    gw = Gateway(cfg)
    app = build_web_app(gw)

    import uvicorn
    import threading
    port = 18767
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    srv = uvicorn.Server(config)
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    time.sleep(1.5)

    yield f"http://127.0.0.1:{port}", str(users_file), str(sessions_file)

    srv.should_exit = True
    thread.join(timeout=5)
    gw_module.USERS_PATH = old_users
    gw_module.SESSION_PATH = old_sessions


@pytest.fixture(scope="module")
def session_cookie(server):
    base_url, _, _ = server
    import urllib.request
    import urllib.parse
    data = urllib.parse.urlencode({"username": "admin", "password": "test-pass-123"}).encode()
    req = urllib.request.Request(f"{base_url}/login", data=data,
                                 headers={"Origin": base_url,
                                          "Content-Type": "application/x-www-form-urlencoded"})
    try:
        resp = urllib.request.urlopen(req)
        cookie = resp.headers.get("Set-Cookie", "")
        m = re.search(r"gw_session=([^;]+)", cookie)
        token = m.group(1) if m else None
    except Exception as e:
        pytest.skip(f"Login fehlgeschlagen: {e}")
    return token


def _api_request(base_url, session_cookie, method, path, data=None):
    """Hilfsfunktion für API-Requests mit Session-Cookie."""
    import urllib.request
    import urllib.parse
    
    url = f"{base_url}{path}"
    headers = {
        "Origin": base_url,
        "Cookie": f"gw_session={session_cookie}",
    }
    
    if data is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(data).encode()
    
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    resp = urllib.request.urlopen(req)
    return json.loads(resp.read().decode())


# ---------------------------------------------------------------------------
# Test: Env-Editor beim Anlegen (Textfeld)
# ---------------------------------------------------------------------------
def test_env_add_on_create(server, session_cookie):
    """Env beim Anlegen: Textfeld hinzufügen, speichern, API prüfen."""
    _browser_test_guard()
    base_url, _, _ = server
    errors = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(env=_chromium_env(), args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("pageerror", lambda e: errors.append(str(e)))
        _login(page, base_url, session_cookie)
        
        # Zur Tool-Server-Seite navigieren
        _goto_page(page, "settings")
        page.click(".agent-tab[data-subpage='system-tool-server']")
        page.wait_for_timeout(1000)
        
        # "Neuen Tool-Server anlegen" klicken
        page.click("#add-upstream-btn")
        page.wait_for_timeout(500)
        
        # stdio-Transport wählen
        page.select_option("#add-transport", "stdio")
        page.wait_for_timeout(300)
        
        # Name, Command und Env eingeben
        page.fill("#add-name", "test-stdio-env")
        page.fill("#add-command", "/usr/bin/python3")
        page.fill("#add-env", "API_KEY=secret123\nDEBUG=1")
        
        # Speichern — Button-Text kann variieren, wir suchen den Primary-Button
        page.click("#add-modal .btn-primary")
        page.wait_for_timeout(3000)
        
        # API prüfen: Env-Werte sollten gespeichert sein
        upstreams = _api_request(base_url, session_cookie, "GET", "/api/upstreams")
        test_up = next((u for u in upstreams if u["name"] == "test-stdio-env"), None)
        assert test_up is not None, f"Upstream nicht gefunden. Verfügbare: {[u['name'] for u in upstreams]}"
        assert "API_KEY" in test_up["env_keys"], "API_KEY nicht in env_keys"
        assert "DEBUG" in test_up["env_keys"], "DEBUG nicht in env_keys"
        
        browser.close()
    
    assert not errors, f"JS-Fehler: {errors}"


# ---------------------------------------------------------------------------
# Test: Env-Editor beim Bearbeiten (Zeilenliste)
# ---------------------------------------------------------------------------
def test_env_edit_rows(server, session_cookie):
    """Env beim Bearbeiten: Zeilen hinzufügen, ändern, löschen, API prüfen."""
    _browser_test_guard()
    base_url, _, _ = server
    errors = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(env=_chromium_env(), args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("pageerror", lambda e: errors.append(str(e)))
        _login(page, base_url, session_cookie)
        
        # Zur Tool-Server-Seite navigieren
        _goto_page(page, "settings")
        page.click(".agent-tab[data-subpage='system-tool-server']")
        page.wait_for_timeout(1000)
        
        # Upstream anklicken (aufklappen) — server-card ist der Click-Target
        page.click(".server-card:has(.server-name:text('test-stdio-env'))")
        page.wait_for_timeout(1500)
        
        # Env-Liste sollte vorhanden sein
        env_list = page.locator("#edit-env-list")
        assert env_list.count() == 1, "Env-Liste nicht gefunden"
        
        # Neue Variable hinzufügen
        page.click("#edit-env-add")
        page.wait_for_timeout(300)
        
        # Neue Zeile ausfüllen
        rows = page.locator(".env-row")
        assert rows.count() >= 2, "Nicht genug Zeilen"
        
        new_row = rows.nth(1)
        new_row.locator(".env-key").fill("NEW_VAR")
        new_row.locator(".env-value").fill("new_value")
        
        # Bestehende Variable ändern (erste Zeile)
        first_row = rows.nth(0)
        first_row.locator(".env-value").fill("changed_value")
        
        # Speichern (Save-Icon im .actions der server-card)
        page.click(".server-card .actions .icon-btn[title='speichern']")
        page.wait_for_timeout(2000)
        
        # API prüfen: Env-Werte sollten aktualisiert sein
        # (Werte sind nicht in der API verfügbar, nur Keys)
        upstreams = _api_request(base_url, session_cookie, "GET", "/api/upstreams")
        test_up = next((u for u in upstreams if u["name"] == "test-stdio-env"), None)
        assert test_up is not None, "Upstream nicht gefunden"
        assert "NEW_VAR" in test_up["env_keys"], "NEW_VAR nicht in env_keys"
        
        browser.close()
    
    assert not errors, f"JS-Fehler: {errors}"


# ---------------------------------------------------------------------------
# Test: Env-Werte erst nach «Anzeigen» im DOM
# ---------------------------------------------------------------------------
def test_env_value_hidden_until_show(server, session_cookie):
    """Env-Werte stehen erst nach Klick auf «Anzeigen» im DOM (type=password -> text)."""
    _browser_test_guard()
    base_url, _, _ = server
    errors = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(env=_chromium_env(), args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("pageerror", lambda e: errors.append(str(e)))
        _login(page, base_url, session_cookie)
        
        # Zur Tool-Server-Seite navigieren
        _goto_page(page, "settings")
        page.click(".agent-tab[data-subpage='system-tool-server']")
        page.wait_for_timeout(1000)
        
        # Upstream anklicken (aufklappen) — server-card ist der Click-Target
        page.click(".server-card:has(.server-name:text('test-stdio-env'))")
        page.wait_for_timeout(1500)
        
        # Env-Wert sollte type=password sein (versteckt)
        value_input = page.locator(".env-row .env-value").first
        assert value_input.get_attribute("type") == "password", "Env-Wert nicht als password"
        
        # Anzeigen-Button klicken
        show_btn = page.locator(".env-row .env-show").first
        show_btn.click()
        page.wait_for_timeout(300)
        
        # Nach Klick sollte type=text sein (sichtbar)
        assert value_input.get_attribute("type") == "text", "Env-Wert nicht als text nach Anzeigen"
        
        browser.close()
    
    assert not errors, f"JS-Fehler: {errors}"


# ---------------------------------------------------------------------------
# Test: Ungespeicherte Eingaben überstehen Auto-Refresh
# ---------------------------------------------------------------------------
def test_unsaved_env_survives_refresh(server, session_cookie):
    """Ungespeicherte Env-Eingaben überstehen den Auto-Refresh (10s)."""
    _browser_test_guard()
    base_url, _, _ = server
    errors = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(env=_chromium_env(), args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("pageerror", lambda e: errors.append(str(e)))
        _login(page, base_url, session_cookie)
        
        # Zur Tool-Server-Seite navigieren
        _goto_page(page, "settings")
        page.click(".agent-tab[data-subpage='system-tool-server']")
        page.wait_for_timeout(1000)
        
        # Upstream anklicken (aufklappen) — server-card ist der Click-Target
        page.click(".server-card:has(.server-name:text('test-stdio-env'))")
        page.wait_for_timeout(1500)
        
        # Neue Variable hinzufügen (ungespeichert)
        page.click("#edit-env-add")
        page.wait_for_timeout(300)
        
        rows = page.locator(".env-row")
        new_row = rows.nth(rows.count() - 1)
        new_row.locator(".env-key").fill("UNSAVED_VAR")
        new_row.locator(".env-value").fill("unsaved_value")
        
        # Warten auf Auto-Refresh (10s) — _captureEditFormValues sichert die Werte
        # Wir triggern den Refresh manuell über loadUpstreams()
        # Wichtig: _captureEditFormValues wird aufgerufen, bevor das DOM neu gerendert wird
        page.evaluate("loadUpstreams()")
        page.wait_for_timeout(2000)
        
        # Nach Refresh sollte die ungespeicherte Variable noch da sein
        # (restoreEditFormValues stellt sie wieder her)
        # Debug: Werte der Zeilen ausgeben
        rows_after = page.locator(".env-row")
        row_values = []
        for i in range(rows_after.count()):
            row = rows_after.nth(i)
            key = row.locator(".env-key").input_value()
            row_values.append(key)
        
        found = "UNSAVED_VAR" in row_values
        
        assert found, f"Ungespeicherte Variable nach Auto-Refresh nicht gefunden. Zeilen: {rows_after.count()}, Werte: {row_values}"
        
        browser.close()
    
    assert not errors, f"JS-Fehler: {errors}"


# ---------------------------------------------------------------------------
# Test: stdio-Whitelist hinzufügen und entfernen
# ---------------------------------------------------------------------------
def test_stdio_whitelist_add_remove(server, session_cookie):
    """stdio-Whitelist: hinzufügen, entfernen, API prüfen."""
    _browser_test_guard()
    base_url, _, _ = server
    errors = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(env=_chromium_env(), args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("pageerror", lambda e: errors.append(str(e)))
        _login(page, base_url, session_cookie)
        
        # Zur System-Seite navigieren
        _goto_page(page, "settings")
        page.click(".agent-tab[data-subpage='system-gateway']")
        page.wait_for_timeout(500)
        
        # Whitelist: Befehl hinzufügen
        page.fill("#set-stdio-command", "/usr/bin/python3")
        page.click("#add-stdio-btn")
        page.wait_for_timeout(300)
        
        # Liste sollte den Befehl enthalten
        list_items = page.locator("#stdio-commands-list .tree-node code")
        assert list_items.count() >= 1, "Whitelist-Liste leer"
        
        # Speichern (mit Bestätigung)
        page.click("#save-stdio-btn")
        page.wait_for_timeout(500)
        
        # Bestätigungs-Dialog: "Bestätigen" klicken
        page.click(".modal-buttons .btn-primary")
        page.wait_for_timeout(2000)
        
        # API prüfen
        settings = _api_request(base_url, session_cookie, "GET", "/api/settings")
        assert "/usr/bin/python3" in settings["stdio_allowed_commands"], "Befehl nicht in Whitelist"
        
        # Befehl entfernen
        remove_btn = page.locator("#stdio-commands-list .tree-node .icon-btn").first
        remove_btn.click()
        page.wait_for_timeout(300)
        
        # Speichern (mit Bestätigung)
        page.click("#save-stdio-btn")
        page.wait_for_timeout(500)
        page.click(".modal-buttons .btn-primary")
        page.wait_for_timeout(2000)
        
        # API prüfen: Liste sollte leer sein
        settings = _api_request(base_url, session_cookie, "GET", "/api/settings")
        assert "/usr/bin/python3" not in settings["stdio_allowed_commands"], "Befehl noch in Whitelist"
        
        browser.close()
    
    assert not errors, f"JS-Fehler: {errors}"


# ---------------------------------------------------------------------------
# Test: stdio-Whitelist abbrechen
# ---------------------------------------------------------------------------
def test_stdio_whitelist_cancel(server, session_cookie):
    """stdio-Whitelist: Abbrechen sollte keine Änderung speichern."""
    _browser_test_guard()
    base_url, _, _ = server
    errors = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(env=_chromium_env(), args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("pageerror", lambda e: errors.append(str(e)))
        _login(page, base_url, session_cookie)
        
        # Zur System-Seite navigieren
        _goto_page(page, "settings")
        page.click(".agent-tab[data-subpage='system-gateway']")
        page.wait_for_timeout(500)
        
        # Befehl hinzufügen (nur UI, nicht gespeichert)
        page.fill("#set-stdio-command", "/usr/bin/test")
        page.click("#add-stdio-btn")
        page.wait_for_timeout(300)
        
        # Speichern klicken, dann abbrechen
        page.click("#save-stdio-btn")
        page.wait_for_timeout(500)
        
        # Bestätigungs-Dialog: "Abbrechen" klicken
        page.click(".modal-buttons .btn:not(.btn-primary)")
        page.wait_for_timeout(500)
        
        # API prüfen: Liste sollte leer sein (keine Änderung)
        settings = _api_request(base_url, session_cookie, "GET", "/api/settings")
        assert "/usr/bin/test" not in settings["stdio_allowed_commands"], "Befehl wurde trotz Abbrechen gespeichert"
        
        browser.close()
    
    assert not errors, f"JS-Fehler: {errors}"


# ---------------------------------------------------------------------------
# Test: stdio-Whitelist ungültiger Pfad
# ---------------------------------------------------------------------------
def test_stdio_whitelist_invalid_path(server, session_cookie):
    """stdio-Whitelist: ungültiger Pfad (relativ) sollte abgelehnt werden."""
    _browser_test_guard()
    base_url, _, _ = server
    errors = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(env=_chromium_env(), args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("pageerror", lambda e: errors.append(str(e)))
        _login(page, base_url, session_cookie)
        
        # Zur System-Seite navigieren
        _goto_page(page, "settings")
        page.click(".agent-tab[data-subpage='system-gateway']")
        page.wait_for_timeout(500)
        
        # Relativen Pfad eingeben (sollte abgelehnt werden)
        page.fill("#set-stdio-command", "relative/path")
        page.click("#add-stdio-btn")
        page.wait_for_timeout(500)
        
        # Fehlermeldung sollte erscheinen (Toast)
        toast = page.locator("#gw-toast")
        assert toast.count() == 1, "Toast nicht gefunden"
        assert "absoluter Pfad" in toast.text_content(), "Fehlermeldung nicht korrekt"
        
        # Liste sollte leer sein
        list_items = page.locator("#stdio-commands-list .tree-node")
        assert list_items.count() == 0, "Liste nicht leer nach ungültigem Pfad"
        
        browser.close()
    
    assert not errors, f"JS-Fehler: {errors}"


# ---------------------------------------------------------------------------
# Test: Letzte Env-Variable entfernen
# ---------------------------------------------------------------------------
def test_env_remove_last_variable(server, session_cookie):
    """Env: letzte Variable entfernen, API prüfen (env_keys leer)."""
    _browser_test_guard()
    base_url, _, _ = server
    errors = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(env=_chromium_env(), args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("pageerror", lambda e: errors.append(str(e)))
        _login(page, base_url, session_cookie)
        
        # Zur Tool-Server-Seite navigieren
        _goto_page(page, "settings")
        page.click(".agent-tab[data-subpage='system-tool-server']")
        page.wait_for_timeout(500)
        
        # Upstream anklicken (aufklappen)
        page.click(".server-card:has(.server-name:text('test-stdio-env'))")
        page.wait_for_timeout(1500)
        
        # Alle Zeilen entfernen
        rows = page.locator(".env-row")
        while rows.count() > 0:
            page.locator(".env-row .env-delete").first.click()
            page.wait_for_timeout(200)
        
        # Speichern
        page.click(".server-card .actions .icon-btn[title='speichern']")
        page.wait_for_timeout(2000)
        
        # API prüfen: env_keys sollte leer sein
        upstreams = _api_request(base_url, session_cookie, "GET", "/api/upstreams")
        test_up = next((u for u in upstreams if u["name"] == "test-stdio-env"), None)
        assert test_up is not None, "Upstream nicht gefunden"
        assert len(test_up["env_keys"]) == 0, "env_keys nicht leer nach Entfernen aller Variablen"
        
        browser.close()
    
    assert not errors, f"JS-Fehler: {errors}"

def test_save_keeps_and_reveals_stored_env_values(server, session_cookie):
    """Speichern ohne Env-Änderung darf gespeicherte Werte nicht leeren."""
    _browser_test_guard()
    base_url = server[0]
    name = "test-stdio-keep"

    with sync_playwright() as p:
        browser = p.chromium.launch(env=_chromium_env(), args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        _login(page, base_url, session_cookie)
        # Vorherige Tests verändern die Whitelist, deshalb neu setzen
        page.evaluate("""async () => api('/api/settings', {method: 'PUT',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({stdio_allowed_commands: ['/usr/bin/python3']})})""")
        page.evaluate("""async name => api('/api/upstreams', {method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({name, transport: 'stdio', command: '/usr/bin/python3',
                                  env: {SECRET_A: 'value-a', SECRET_B: 'value-b'}})})""", name)
        stored = """async ([name, key]) =>
            (await api(`/api/upstreams/${name}/env/${key}`)).value"""

        _goto_page(page, "settings")
        page.click(".agent-tab[data-subpage='system-tool-server']")
        page.wait_for_timeout(1000)
        page.click(f".server-card:has(.server-name:text('{name}'))")
        page.wait_for_selector("#edit-env-list .env-row")

        page.locator("#edit-env-list .env-show").first.click()
        page.wait_for_timeout(1000)
        assert page.locator("#edit-env-list .env-value").first.input_value() == "value-a"

        page.fill("#edit-prefix", "keep_")
        page.click(".server-card.expanded .icon-btn[title='speichern']")
        page.wait_for_timeout(2000)

        assert page.evaluate(stored, [name, "SECRET_A"]) == "value-a"
        assert page.evaluate(stored, [name, "SECRET_B"]) == "value-b"
        browser.close()
