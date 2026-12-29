"""Auth-Store-Modul: Passwort-Hashing, Benutzer (users.json) und Sessions.

Aus gateway.py ausgelagert (T10-Modularisierung). gateway.py importiert die
Namen wieder (PBKDF2_ITERATIONS, hash_password, verify_password,
needs_hash_migration, load_users, save_users, _ADMIN_USER, _ACTIVE_SESSIONS,
_SESSION_USER), damit bestehende Aufrufer und Tests unverändert bleiben.

USERS_PATH, SESSION_PATH und PBKDF2_ITERATIONS bleiben in gateway.py
definiert (Tests patchen gateway.USERS_PATH / SESSION_PATH /
PBKDF2_ITERATIONS); die Funktionen hier lesen die Werte zur Laufzeit aus
dem gateway-Modul.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets

from config import load_json_tolerant

# System-Logger (derselbe Logger wie in gateway.py).
import logging
log = logging.getLogger("mcp-gateway")


def _gw():
    """Das gateway-Modul (lazy, um den zirkulären Import zu vermeiden)."""
    import gateway as _gateway_module
    return _gateway_module


# --------------------------------------------------------------------------
# Aktive UI-Sessions (von build_web_app befüllt)
# --------------------------------------------------------------------------

# Aktive UI-Sessions für /metrics-Auth (von build_web_app befüllt)
_ACTIVE_SESSIONS: dict[str, float] = {}
# Zuordnung Session-Token -> Benutzername (für den Admin-Fallback bei /metrics)
_SESSION_USER: dict[str, str] = {}


# --------------------------------------------------------------------------
# Passwort-Hashing (PBKDF2)
# --------------------------------------------------------------------------

# PBKDF2-Iterationen: ~600k für SHA-256 (empfohlen für Passwort-Hashing).
# Der Wert wird zur Laufzeit aus dem gateway-Modul gelesen (Tests patchen
# gateway.PBKDF2_ITERATIONS).
def _pbkdf2_iterations() -> int:
    return _gw().PBKDF2_ITERATIONS


def hash_password(password: str) -> str:
    """Passwort hashen mit PBKDF2 (SHA-256, 600k Iterationen).

    Neues Format: "pbkdf2_sha256$<iter>$salt$hash" (mit Iterationszahl).
    """
    iterations = _pbkdf2_iterations()
    salt = secrets.token_hex(16)
    password_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${password_hash.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Passwort gegen Hash überprüfen (Timing-Leak-fix: immer hashen).

    Unterstützt zwei Formate:
    - "pbkdf2_sha256$<iter>$salt$hash" (neu, mit Iterationszahl)
    - "salt$hash" (alt, ohne Iterationszahl) — wird mit 600000 geprüft;
      webapp.py migriert beim nächsten erfolgreichen Login auf das neue Format.
    """
    iterations = _pbkdf2_iterations()
    if stored_hash.startswith("pbkdf2_sha256$"):
        parts = stored_hash.split('$', 3)
        if len(parts) != 4:
            hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), b'invalid', iterations)
            return False
        _, iter_str, salt, hash_hex = parts
        try:
            stored_iterations = int(iter_str)
        except ValueError:
            stored_iterations = iterations
        password_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), stored_iterations)
        return secrets.compare_digest(password_hash.hex(), hash_hex)
    if '$' not in stored_hash:
        # Invalides Format — trotzdem hashen für Timing-Konsistenz
        hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), b'invalid', iterations)
        return False
    # Altformat: salt$hash ohne Iterationszahl — mit 600000 prüfen
    salt, hash_hex = stored_hash.split('$', 1)
    password_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), iterations)
    return secrets.compare_digest(password_hash.hex(), hash_hex)


def needs_hash_migration(stored_hash: str) -> bool:
    """True, wenn der Hash das alte Format (salt$hash) hat."""
    return bool(stored_hash) and '$' in stored_hash and not stored_hash.startswith("pbkdf2_sha256$")


# --------------------------------------------------------------------------
# Benutzer (users.json)
# --------------------------------------------------------------------------

# Ein Konto: nur "admin" zählt. Weitere Einträge in users.json werden
# ignoriert (nicht gelöscht) und einmal im Log gemeldet. Das Feld "role"
# wird nicht mehr ausgewertet.
_ADMIN_USER = "admin"
_warned_extra_users = False


def load_users() -> dict:
    """Benutzer aus users.json laden (robust: leer/defekt -> Default {}).

    Das Gateway hat genau ein Konto: "admin". Alle weiteren Einträge werden
    ignoriert (nicht gelöscht) und beim ersten Mal im Log gemeldet.
    """
    global _warned_extra_users
    users = load_json_tolerant(_gw().USERS_PATH, {})
    if not isinstance(users, dict):
        log.warning("users.json enthält kein Objekt — starte mit Default")
        return {}
    admin = users.get(_ADMIN_USER)
    if not isinstance(admin, dict):
        # Kein gültiger admin-Eintrag: leeres Dict (Bootstrap legt es an).
        return {}
    extra = [name for name in users if name != _ADMIN_USER]
    if extra and not _warned_extra_users:
        log.warning("users.json enthält weitere Einträge (%s) — werden ignoriert; "
                    "das Gateway hat nur das Konto 'admin'", ", ".join(sorted(extra)))
        _warned_extra_users = True
    return {_ADMIN_USER: admin}


def save_users(users: dict):
    """Benutzer in users.json speichern (atomar)"""
    users_path = _gw().USERS_PATH
    tmp = users_path.with_suffix('.tmp')
    with open(tmp, 'w') as f:
        json.dump(users, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, users_path)