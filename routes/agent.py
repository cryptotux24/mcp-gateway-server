"""Agent-Router: Agent-Settings, LLM-Profile, LLM-Probe (C1-Modularisierung von webapp.py).

Aus webapp.py ausgelagert: api_agent_settings(), api_agent_settings_update(),
api_llm_profiles(), api_llm_profile_create(), api_llm_profile_update(),
api_llm_profile_delete(), api_llm_profile_test(), api_llm_probe().
Shared-State bleibt lazy über das gateway-Modul aufgelöst.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

import agent_settings
from routes.common import _gw, _audit, require_admin_or_403
from routes.auth import get_user_from_session

router = APIRouter()


@router.get("/api/agent/settings")
async def api_agent_settings(request: Request):
    require_admin_or_403(request)
    return {"values": agent_settings.public_settings(), "schema": agent_settings.ui_schema()}


@router.put("/api/agent/settings")
async def api_agent_settings_update(request: Request):
    require_admin_or_403(request)
    body = await request.json()
    user = get_user_from_session(request) or {}
    try:
        version, errors = agent_settings.save_settings(body, user.get("username", "admin"))
    except agent_settings.SecretKeyError as e:
        # API-Key kann nicht verschlüsselt werden (Key fehlt/ungültig).
        # Kein Klartext-Fallback — mit verständlicher Meldung ablehnen.
        raise HTTPException(503, {"error": str(e)})
    if errors:
        raise HTTPException(422, {"error": "Einige Eingaben sind ungueltig.", "fields": errors})
    _audit("agent_settings_update", "agent_settings", None, body)
    return {"version": version}


@router.get("/api/agent/llm-profiles")
async def api_llm_profiles(request: Request):
    require_admin_or_403(request)
    return {"profiles": agent_settings.list_profiles()}


@router.post("/api/agent/llm-profiles")
async def api_llm_profile_create(request: Request):
    require_admin_or_403(request)
    body = await request.json()
    try:
        pid, errors = agent_settings.create_profile(body)
    except agent_settings.SecretKeyError as e:
        raise HTTPException(503, {"error": str(e)})
    if errors:
        raise HTTPException(422, {"error": "Ungueltige Eingaben.", "fields": errors})
    _audit("llm_profile_create", str(pid), None, body)
    return {"id": pid}


@router.put("/api/agent/llm-profiles/{pid}")
async def api_llm_profile_update(request: Request, pid: int):
    require_admin_or_403(request)
    body = await request.json()
    try:
        ok, errors = agent_settings.update_profile(pid, body)
    except agent_settings.SecretKeyError as e:
        raise HTTPException(503, {"error": str(e)})
    if not ok:
        raise HTTPException(404 if "id" in errors else 422,
                            {"error": "Aenderung fehlgeschlagen.", "fields": errors})
    _audit("llm_profile_update", str(pid), None, body)
    return {"ok": True}


@router.delete("/api/agent/llm-profiles/{pid}")
async def api_llm_profile_delete(request: Request, pid: int):
    require_admin_or_403(request)
    ok, errors = agent_settings.delete_profile(pid)
    if not ok:
        code = 409 if "Gebrauch" in errors.get("error", "") else 404
        raise HTTPException(code, errors)
    _audit("llm_profile_delete", str(pid), None, None)
    return {"ok": True}


@router.post("/api/agent/llm-profiles/{pid}/test")
async def api_llm_profile_test(request: Request, pid: int):
    require_admin_or_403(request)
    # Blockierende agent_settings-Aufrufe über run_in_threadpool ausführen
    ok, result = await run_in_threadpool(agent_settings.test_profile, pid)
    if not ok:
        raise HTTPException(404, result)
    return {"steps": result}


@router.post("/api/agent/llm-probe")
async def api_llm_probe(request: Request):
    """Schritt 1 des 2-Schritt-Prozesses: Server unter base_url testen
    und verfuegbare Modelle fuer Schritt 2 auflisten."""
    require_admin_or_403(request)
    body = await request.json()
    base_url = str(body.get("base_url", "")).strip()
    api_key = str(body.get("api_key", ""))
    if not base_url:
        raise HTTPException(422, {"error": "base_url erforderlich.", "fields": {"base_url": "Adresse erforderlich."}})
    # Blockierende agent_settings-Aufrufe über run_in_threadpool ausführen
    result = await run_in_threadpool(agent_settings.probe_server, base_url, api_key)
    return result