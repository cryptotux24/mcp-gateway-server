"""Gemeinsame Hilfsfunktionen für die Router-Module (C1-Modularisierung).

Enthält die aus webapp.py ausgelagerten Helfer, die von mehreren Router-
Modulen gebraucht werden: lazy gateway-Zugriff, Admin-Prüfung und
Audit-Protokollierung.
"""
from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from fastapi import HTTPException, Request


def _gw():
    """Das gateway-Modul (lazy, um den zirkulären Import zu vermeiden)."""
    import gateway as _gateway_module
    return _gateway_module


def _entry_level(entry: dict) -> str:
    """Level aus Audit-Eintrag ableiten: ok=True -> info, ok=False -> error."""
    if entry.get("ok", False):
        return "info"
    err = str(entry.get("error", "")).lower()
    if "timeout" in err or "warn" in err:
        return "warn"
    return "error"


def require_admin(request: Request) -> bool:
    """Prüfen, ob der Benutzer admin ist (das Gateway hat nur ein Konto)."""
    from routes.auth import get_user_from_session
    user = get_user_from_session(request)
    return bool(user) and user.get("username") == "admin"


def require_admin_or_403(request: Request) -> None:
    """Zentraler Helper: Admin-Zugriff erforderlich, sonst 403.

    Wird von allen lesenden und mutierenden Admin-Endpunkten genutzt
    (statt mehrfach kopierter Prüfungen).
    """
    if not require_admin(request):
        raise HTTPException(status_code=403, detail="Admin-Zugriff erforderlich")


def _audit(action: str, target: str, old=None, new=None) -> None:
    """Admin-Aktion protokollieren (kind="admin").

    Schreibt über audit_admin() in gateway.py, das die Maskierung
    nach Feldnamen übernimmt und über _enqueue_audit/_ensure_audit_writer
    einreiht. Fehler werden geschluckt (Protokollierung darf den
    Request nicht abbrechen).
    """
    try:
        _gw().audit_admin(action, target, old, new)
    except Exception as e:
        _gw().log.warning("audit_admin failed: %s", e)


def origin_ok(request: Request) -> bool:
    """Check if request origin matches host (CSRF protection).

    X-Forwarded-Host wird NUR ausgewertet, wenn trust_proxy gesetzt ist
    UND der direkte Client in trusted_proxies liegt (gleiche Logik wie
    die IP-Allowlist im MCP-Endpunkt — kein XFH-Spoofing).
    """
    gw_mod = _gw()
    gateway = gw_mod._gateway_instance
    src = request.headers.get("origin") or request.headers.get("referer") or ""
    if not src:
        return False
    src_netloc = urlparse(src).netloc
    host = request.headers.get("host", "")
    # X-Forwarded-Host nur von vertrauenswürdigen Proxys
    if gateway.config.trust_proxy and getattr(gateway, '_trusted_proxy_nets', None):
        client_ip = request.client.host if request.client else None
        trusted = False
        if client_ip:
            try:
                ip = ipaddress.ip_address(client_ip)
                trusted = any(ip in n for n in gateway._trusted_proxy_nets)
            except ValueError:
                trusted = False
        if trusted:
            host = request.headers.get("x-forwarded-host") or host
    return src_netloc == host