"""Auth-Router: Login, Sessions, Auth-Middleware (C1-Modularisierung von webapp.py).

Aus webapp.py ausgelagert: _admin_must_change_password(), load_sessions(),
save_sessions(), check_auth(), get_user_from_session(), auth_middleware
(als Factory), login_page(), login(), logout(), health().

Shared-State (Pfade, Logger, _ACTIVE_SESSIONS) wird lazy über das
gateway-Modul aufgelöst, damit Tests, die gateway.USERS_PATH / SESSION_PATH
patchen, weiterhin wirken.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

from routes.common import _gw, get_gateway, origin_ok
import skills_agent

router = APIRouter()

# --------------------------------------------------------------------------
# Templates (eigenständig, um zirkulären Import zu webapp.py zu vermeiden)
# --------------------------------------------------------------------------

def _load_template(name: str) -> str:
    """Template-Datei aus templates/ laden."""
    template_path = Path(__file__).parent.parent / "templates" / name
    if template_path.exists():
        return template_path.read_text()
    raise FileNotFoundError(f"Template {name} not found")


LOGIN_HTML = _load_template("login.html")
SETUP_HTML = _load_template("setup.html")

# --------------------------------------------------------------------------
# Shared-State (zur Laufzeit über gateway-Modul aufgelöst)
# --------------------------------------------------------------------------

# active sessions: token -> expiry timestamp (persisted across restarts)
sessions: dict[str, dict] = {}
# Rate limiting for login attempts: key -> (count, first_attempt_time)
# Dict-Begrenzung: max 10000 Einträge, um Speicher-Leak zu vermeiden
login_attempts: dict[str, list[float]] = {}
LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 300  # 5 minutes
LOGIN_MAX_KEYS = 10000  # Maximale Anzahl an Rate-Limit-Keys


def _admin_must_change_password() -> bool:
    """First-Run-Setup: Zustand des Admin-Benutzers (must_change_password).

    Wird zur Laufzeit aufgelöst, damit Tests, die gateway.USERS_PATH
    patchen, weiterhin wirken.
    """
    users = _gw().load_users()
    return bool(users.get("admin", {}).get("must_change_password", False))


def load_sessions() -> None:
    """Sessions aus sessions.json laden (robust: leer/defekt -> Default).

    Werte sind Dicts mit 'expiry'-Key, nicht direkte Timestamps.
    Defekte Datei wird als *.broken gesichert, Warnung geloggt,
    mit Default weitergestartet (kein Abbruch des Starts).

    Abgelaufene Sessions werden beim Start entfernt.
    """
    g = _gw()
    raw = g.load_json_tolerant(g.SESSION_PATH, {})
    if not isinstance(raw, dict):
        g.log.warning("sessions.json enthält kein Objekt — starte mit Default")
        return
    now = time.time()
    # Filter: nur Sessions mit gültigem expiry in der Zukunft
    for token, data in raw.items():
        if isinstance(data, dict) and data.get("expiry", 0) > now:
            sessions[token] = data
            # Auch in _ACTIVE_SESSIONS eintragen, damit
            # _metrics_auth nach einem Neustart funktioniert.
            g._ACTIVE_SESSIONS[token] = data["expiry"]
            if data.get("username"):
                g._SESSION_USER[token] = data["username"]
    # Abgelaufene Sessions entfernen
    expired = [token for token, data in sessions.items() if data.get("expiry", 0) <= now]
    if expired:
        for token in expired:
            sessions.pop(token, None)
            g._ACTIVE_SESSIONS.pop(token, None)
            g._SESSION_USER.pop(token, None)
        save_sessions()
        g.log.info("removed %d expired sessions at startup", len(expired))


def save_sessions() -> None:
    g = _gw()
    try:
        # Atomares Schreiben mit 0600-Rechten
        tmp = g.SESSION_PATH.with_suffix('.tmp')
        tmp.write_text(json.dumps(sessions))
        os.chmod(tmp, 0o600)
        os.replace(tmp, g.SESSION_PATH)
    except Exception as e:
        g.log.warning("could not save sessions: %s", e)
    # _ACTIVE_SESSIONS / _SESSION_USER aktualisieren
    now = time.time()
    for token, session_data in sessions.items():
        if session_data.get("expiry", 0) > now:
            g._ACTIVE_SESSIONS[token] = session_data["expiry"]
            if session_data.get("username"):
                g._SESSION_USER[token] = session_data["username"]


def check_auth(request: Request) -> bool:
    g = _gw()
    token = request.cookies.get("gw_session")
    if token and token in sessions:
        session_data = sessions[token]
        if session_data.get("expiry", 0) > time.time():
            g._ACTIVE_SESSIONS[token] = session_data["expiry"]
            return True
        else:
            # Token expired, remove it
            sessions.pop(token, None)
            g._ACTIVE_SESSIONS.pop(token, None)
            g._SESSION_USER.pop(token, None)
            save_sessions()
    return False


def get_user_from_session(request: Request) -> dict:
    """Benutzer aus Session abrufen.

    Das Gateway hat ein Konto (admin) und keine Rollen.
    """
    token = request.cookies.get("gw_session")
    if token and token in sessions:
        session_data = sessions[token]
        if session_data.get("expiry", 0) > time.time():
            username = session_data.get("username")
            users = _gw().load_users()
            if username in users:
                return {
                    "username": username
                }
            return None
    return None


def make_auth_middleware(gateway):
    """Factory: Auth-Middleware gebunden an die Gateway-Instanz.

    Ersetzt die Closure in build_web_app(); verhält sich identisch.
    """
    async def auth_middleware(request: Request, call_next):
        # /login, /logout, /health, /static and /locales are public
        if request.url.path in ("/login", "/logout", "/health") or request.url.path.startswith("/static/") or request.url.path.startswith("/locales/"):
            response = await call_next(request)
            # Prevent caching of login/logout pages
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
            return response
        # /mcp wird in MCPApp authentifiziert (Router fängt es vorher ab)
        if request.url.path == "/mcp" or request.url.path.startswith("/mcp/"):
            return await call_next(request)
        # /metrics: eigene Auth (metrics_token oder UI-Session)
        if request.url.path == "/metrics":
            if not _gw()._metrics_auth(request, gateway):
                return JSONResponse(status_code=401, content={"detail": "unauthorized"})
            return await call_next(request)
        # must_change_password-Sperre (Punkt 2): solange das Flag gesetzt ist,
        # sind alle Endpunkte außer /api/me, PUT /api/users/{eigenes}/password,
        # /logout, /login, /health und statische Dateien mit 403 gesperrt.
        # Die Sperre greift serverseitig — auch bei direkten HTTP-Aufrufen.
        # WebSocket-Routen existieren nicht; /mcp nutzt eine eigene
        # Bearer-Token-Authentifizierung (unverändertes Verhalten).
        if request.url.path.startswith("/api/"):
            user = get_user_from_session(request)
            if user:
                users = _gw().load_users()
                udata = users.get(user["username"], {})
                if udata.get("must_change_password"):
                    allowed = (
                        request.url.path == "/api/me"
                        or (request.method == "PUT"
                            and re.fullmatch(r"/api/users/[A-Za-z0-9_-]{1,64}/password",
                                             request.url.path)
                            and request.url.path == f"/api/users/{user['username']}/password")
                    )
                    if not allowed:
                        return JSONResponse(status_code=403,
                                            content={"detail": "password change required"})
        # First-Run-Setup: der Passwortwechsel-Endpunkt ist auch ohne
        # Session erreichbar, solange must_change_password=true — der
        # Benutzer muss das Einmalpasswort niemals verwenden. Der Zugang
        # ist auf den eigenen Passwortwechsel-Endpunkt beschränkt und
        # bleibt durch die Origin-Prüfung (CSRF) abgesichert.
        if (request.method == "PUT"
                and request.url.path == "/api/users/admin/password"
                and _admin_must_change_password()):
            if not origin_ok(request):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "cross-origin request blocked"}
                )
            return await call_next(request)

        if not check_auth(request):
            # Für API-Pfade: 401 JSON zurückgeben (nicht Redirect)
            if request.url.path.startswith("/api/"):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "unauthorized"}
                )
            # Für Web-UI: Redirect zu /login
            return RedirectResponse(url="/login", status_code=303)

        # CSRF protection via Origin check for unsafe methods
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if not origin_ok(request):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "cross-origin request blocked"}
                )

        return await call_next(request)

    return auth_middleware


# Feste Fehlercodes für die Login-Seite (kein Freitext aus der URL —
# login.html übersetzt die Codes lokal)
_LOGIN_ERROR_CODES = frozenset({"invalid", "missing", "rate"})


@router.get("/login")
async def login_page(request: Request):
    # First-Run-Setup: solange must_change_password=true gilt, wird die
    # alternative Setup-Maske statt der normalen Login-Maske ausgeliefert.
    # Der Zustand kommt immer vom Backend (users.json) — kein lokaler
    # Frontend-Wert. Der Wechsel wirkt unmittelbar im laufenden Betrieb
    # (kein Serverneustart).
    if _admin_must_change_password():
        resp = HTMLResponse(SETUP_HTML)
    else:
        error = request.query_params.get("error", "")
        # Nur feste Codes zulassen; alles andere wird verworfen
        if error in _LOGIN_ERROR_CODES:
            error_html = f'<div class="error" data-error-code="{error}"></div>'
        else:
            error_html = ""
        resp = HTMLResponse(LOGIN_HTML.replace("__ERROR_PLACEHOLDER__", error_html))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


@router.post("/login")
async def login(request: Request):
    """Login mit Benutzernamen und Passwort.

    PBKDF2 (600k Iterationen, ~0,3 s) läuft über asyncio.to_thread,
    damit der Event-Loop nicht blockiert. Rate-Limit zusätzlich pro IP
    (nicht nur ip:username). Hash-Migration: alte Hashes werden beim
    erfolgreichen Login in das neue Format geschrieben.
    """
    g = _gw()
    # Form-Data verarbeiten (für HTML-Form)
    form = await request.form()
    username = form.get("username")
    password = form.get("password")

    accept_header = request.headers.get("accept", "")
    is_html = "text/html" in accept_header
    if not username or not password:
        if is_html:
            return RedirectResponse(url="/login?error=missing", status_code=303)
        return JSONResponse({"error": "username und password erforderlich"}, status_code=400)

    # Rate-Limiting: pro ip:username UND zusätzlich pro IP
    now = time.time()
    client_ip = request.client.host if request.client else "unknown"
    key = f"{client_ip}:{username}"
    ip_key = f"ip:{client_ip}"

    # Dict-Begrenzung: alte Einträge entfernen wenn zu viele
    if len(login_attempts) >= LOGIN_MAX_KEYS:
        # Älteste Einträge entfernen (rough cleanup)
        for old_key in list(login_attempts.keys())[:1000]:
            del login_attempts[old_key]

    def _check_limit(k: str) -> bool:
        login_attempts.setdefault(k, [])
        login_attempts[k] = [t for t in login_attempts[k] if now - t < LOGIN_WINDOW_SECONDS]
        return len(login_attempts[k]) < LOGIN_MAX_ATTEMPTS

    if not _check_limit(key) or not _check_limit(ip_key):
        if is_html:
            return RedirectResponse(url="/login?error=rate", status_code=303)
        return JSONResponse({"error": "Zu viele Anmeldeversuche"}, status_code=429)

    login_attempts[key].append(now)
    login_attempts[ip_key].append(now)

    # Benutzer in users.json prüfen (PBKDF2 in to_thread — Event-Loop frei)
    users = g.load_users()
    if username not in users:
        # Fehlversuch als Security-Event auditieren (rate-limitiert
        # pro IP über gateway.audit — kein Log-Flood).
        get_gateway(request).audit("login_failed", "", {"username": username}, False,
                                   "unknown user", kind="security", client_ip=client_ip)
        if is_html:
            return RedirectResponse(url="/login?error=invalid", status_code=303)
        return JSONResponse({"error": "Ungültige Anmeldedaten"}, status_code=401)

    user_data = users[username]
    ok = await asyncio.to_thread(g.verify_password, password, user_data["password_hash"])
    if not ok:
        get_gateway(request).audit("login_failed", "", {"username": username}, False,
                                   "invalid password", kind="security", client_ip=client_ip)
        if is_html:
            return RedirectResponse(url="/login?error=invalid", status_code=303)
        return JSONResponse({"error": "Ungültige Anmeldedaten"}, status_code=401)

    # Hash-Migration: alte Hashes (salt$hash) beim erfolgreichen Login
    # in das neue Format (pbkdf2_sha256$iter$salt$hash) schreiben.
    if g.needs_hash_migration(user_data.get("password_hash", "")):
        user_data["password_hash"] = await asyncio.to_thread(g.hash_password, password)
        g.save_users(users)

    # Session erstellen
    token = secrets.token_urlsafe(32)
    expiry = now + 12 * 3600  # 12 Stunden

    sessions[token] = {
        "expiry": expiry,
        "username": username
    }
    g._SESSION_USER[token] = username  # für /metrics-Admin-Fallback

    # Maximal 10 Sessions pro Benutzer — älteste fliegt raus
    user_sessions = [(t, s) for t, s in sessions.items() if s.get("username") == username]
    if len(user_sessions) > 10:
        # Sortiere nach expiry (älteste zuerst) und entferne die ältesten
        user_sessions.sort(key=lambda x: x[1].get("expiry", 0))
        to_remove = user_sessions[:-10]  # Behalte die 10 neuesten
        for old_token, _ in to_remove:
            sessions.pop(old_token, None)
            g._ACTIVE_SESSIONS.pop(old_token, None)
            g._SESSION_USER.pop(old_token, None)
        g.log.info("removed %d old sessions for user %s (max 10 per user)", len(to_remove), username)

    save_sessions()

    # Check if this is an HTML form submission or API request
    # secure-Flag nur wenn HTTPS (request.url.scheme == 'https')
    secure = request.url.scheme == 'https'
    if is_html:
        # HTML form: redirect to main UI
        response = RedirectResponse(url="/", status_code=303)
        response.set_cookie("gw_session", token, httponly=True, samesite="strict", secure=secure, max_age=12*3600)
        return response
    else:
        # API request: return JSON
        response = JSONResponse({"success": True, "username": username,
                                 "must_change_password": bool(user_data.get("must_change_password", False))})
        response.set_cookie("gw_session", token, httponly=True, samesite="strict", secure=secure, max_age=12*3600)
        return response


@router.get("/logout")
async def logout(request: Request):
    g = _gw()
    token = request.cookies.get("gw_session")
    if token:
        sessions.pop(token, None)
        g._ACTIVE_SESSIONS.pop(token, None)  # Auch aus aktiven Sessions entfernen
        g._SESSION_USER.pop(token, None)
        save_sessions()
    resp = RedirectResponse(url="/login", status_code=303)
    resp.delete_cookie("gw_session")
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


@router.get("/health")
async def health():
    # Minimal health info: only status, no upstream details
    return {"status": "ok"}


# --------------------------------------------------------------------------
# Cleanup-Tasks (für _lifespan in build_web_app())
# --------------------------------------------------------------------------

async def _log_cleanup():
    """Periodic cleanup of old skill logs (every 24 hours)."""
    try:
        skills_agent.cleanup_old_logs()
        skills_agent.cleanup_docs_gaps()
    except Exception as e:
        _gw().log.warning("log cleanup failed: %s", e)
    while True:
        await asyncio.sleep(86400)  # 24 Stunden
        try:
            skills_agent.cleanup_old_logs()
            skills_agent.cleanup_docs_gaps()
        except Exception as e:
            _gw().log.warning("log cleanup failed: %s", e)


async def _session_cleanup():
    """Periodic cleanup of expired sessions (every 5 minutes)."""
    while True:
        await asyncio.sleep(300)  # 5 minutes
        now = time.time()
        expired = [token for token, session_data in sessions.items() if session_data.get("expiry", 0) <= now]
        if expired:
            for token in expired:
                sessions.pop(token, None)
                _gw()._ACTIVE_SESSIONS.pop(token, None)
                _gw()._SESSION_USER.pop(token, None)
            save_sessions()
            _gw()._ACTIVE_SESSIONS.clear()
            _gw()._ACTIVE_SESSIONS.update({k: v["expiry"] for k, v in sessions.items() if v.get("expiry", 0) > now})
            _gw()._SESSION_USER.clear()
            _gw()._SESSION_USER.update({k: v["username"] for k, v in sessions.items()
                                      if v.get("expiry", 0) > now and v.get("username")})
            _gw().log.info("cleaned up %d expired sessions", len(expired))