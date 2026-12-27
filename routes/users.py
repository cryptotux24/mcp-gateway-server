"""Users-Router: Benutzer-Verwaltung (C1-Modularisierung von webapp.py).

Aus webapp.py ausgelagert: get_me(), update_password().
Shared-State bleibt lazy über das gateway-Modul aufgelöst.
"""
from __future__ import annotations

import asyncio
import re
import secrets
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from mcp_server import GATEWAY_VERSION
from routes.common import _gw, _audit
from routes.auth import get_user_from_session, sessions, save_sessions, _admin_must_change_password

router = APIRouter()


@router.get("/api/me")
async def get_me(request: Request):
    """Aktuellen Benutzer zurückgeben.

    must_change_password: Flag des First-Run-Setups (erzwungene
    Passwortänderung). Das Flag ist Teil der Ausnahmeliste der
    Zugriffssperre und bleibt während des Setups abrufbar.
    """
    user = get_user_from_session(request)
    if not user:
        raise HTTPException(status_code=401, detail="Nicht authentifiziert")
    users = _gw().load_users()
    udata = users.get(user["username"], {})
    return {"username": user["username"],
            "must_change_password": bool(udata.get("must_change_password", False)),
            "version": GATEWAY_VERSION}


@router.put("/api/users/{name}/password")
async def update_password(name: str, request: Request):
    """Passwort ändern (mit Mindestlänge-Validierung, min. 8 Zeichen).

    PBKDF2 läuft über asyncio.to_thread (blockiert den Event-Loop nicht).
    must_change_password wird nach erfolgreichem Wechsel cleared.

    Die Passwortbestätigung (confirm_password) wird serverseitig geprüft,
    damit die Änderung auch bei direkten API-Aufrufen abgesichert ist.
    """
    g = _gw()
    user = get_user_from_session(request)
    if not user:
        # First-Run-Setup: ohne Session nur erlaubt, solange
        # must_change_password=true (kein Einmalpasswort nötig).
        # Ausserhalb des Setups bleibt der Endpunkt authentifiziert.
        if not _admin_must_change_password():
            raise HTTPException(status_code=401, detail="Nicht authentifiziert")

    # Nur das admin-Konto kann sein Passwort ändern
    if name != "admin":
        raise HTTPException(status_code=403, detail="Nur das admin-Konto kann sein Passwort ändern")

    data = await request.json()
    new_password = data.get("new_password")
    confirm_password = data.get("confirm_password")
    if not new_password:
        raise HTTPException(status_code=400, detail="new_password erforderlich")

    # Passwort-Anforderungen (serverseitig, identisch zur Setup-Maske):
    # - mindestens 8 Zeichen
    # - Gross- und Kleinschreibung
    # - mindestens eine Zahl
    # - mindestens ein Sonderzeichen
    if len(new_password) < 8:
        raise HTTPException(status_code=400, detail="password must be at least 8 characters")
    if not (re.search(r"[a-z]", new_password) and re.search(r"[A-Z]", new_password)):
        raise HTTPException(status_code=400,
                            detail="Passwort muss Gross- und Kleinschreibung enthalten")
    if not re.search(r"\d", new_password):
        raise HTTPException(status_code=400,
                            detail="Passwort muss mindestens eine Zahl enthalten")
    if not re.search(r"[^A-Za-z0-9]", new_password):
        raise HTTPException(status_code=400,
                            detail="Passwort muss mindestens ein Sonderzeichen enthalten")

    # Passwortbestätigung: wenn mitgeschickt, muss sie übereinstimmen.
    # Fehlt der Wert, wird er als Abweichung gewertet (die Setup-Maske
    # sendet ihn immer).
    if confirm_password != new_password:
        raise HTTPException(status_code=400, detail="Passwörter stimmen nicht überein")

    users = g.load_users()
    if "admin" not in users:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")

    users["admin"]["password_hash"] = await asyncio.to_thread(g.hash_password, new_password)
    # Passwortwechsel erzwungen? Flag cleared. Das Flag wird erst dann
    # dauerhaft false, wenn save_users erfolgreich ist — bei einem
    # Speicherfehler bleibt must_change_password=true gesetzt und der
    # Setup-Modus läuft weiter.
    users["admin"].pop("must_change_password", None)
    try:
        g.save_users(users)
    except Exception as e:
        # Speicherfehler: kein Passwort im Log (nur Typname), Session
        # bleibt gültig, Setup-Modus wird NICHT versehentlich beendet.
        g.log.error("password change failed to save (%s)", type(e).__name__)
        raise HTTPException(status_code=500, detail="Passwortänderung fehlgeschlagen")
    _audit("password_change", "admin", None, None)

    # Alle Sessions des Benutzers ungültig machen
    tokens_to_remove = [token for token, session_data in sessions.items()
                        if session_data.get("username") == "admin"]
    for token in tokens_to_remove:
        sessions.pop(token, None)
        g._ACTIVE_SESSIONS.pop(token, None)
        g._SESSION_USER.pop(token, None)
    save_sessions()
    g.log.info("invalidated %d sessions for user admin after password change", len(tokens_to_remove))

    # Auto-Login: nach dem Passwortwechsel wird der Benutzer immer
    # direkt mit dem neuen Passwort angemeldet — auch wenn bereits
    # eine Session existierte (z.B. erneuter Absenden der Setup-Maske
    # nach einem Reload). Sonst würde die alte Session invalidiert
    # und der Browser landete auf der Login-Maske.
    token = secrets.token_urlsafe(32)
    expiry = time.time() + 12 * 3600
    sessions[token] = {"expiry": expiry, "username": "admin"}
    g._SESSION_USER[token] = "admin"
    save_sessions()
    secure = request.url.scheme == 'https'
    return JSONResponse({"success": True, "auto_login": True},
                        status_code=200,
                        headers={"Set-Cookie": f"gw_session={token}; Path=/; HttpOnly; SameSite=Strict" + ("; Secure" if secure else "") + f"; Max-Age={12*3600}"})