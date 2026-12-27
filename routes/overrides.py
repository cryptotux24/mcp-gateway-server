"""Overrides-Router: Vorschläge und Tool-Overrides (C1-Modularisierung von webapp.py).

Aus webapp.py ausgelagert: api_proposals(), api_proposal_status(),
api_tool_overrides(), api_tool_override_get(), api_tool_override_set(),
api_tool_override_delete().
Shared-State bleibt lazy über das gateway-Modul aufgelöst.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

import skills_agent
from routes.common import _gw, _audit, require_admin_or_403

router = APIRouter()


@router.get("/api/agent/proposals")
async def api_proposals(request: Request, status: str = "", limit: int = 50, offset: int = 0):
    require_admin_or_403(request)
    return skills_agent.list_proposals(status=status, limit=min(limit, 100), offset=offset)


@router.post("/api/agent/proposals/{pid}/status")
async def api_proposal_status(request: Request, pid: int):
    require_admin_or_403(request)
    body = await request.json()
    ok, errors = skills_agent.set_proposal_status(pid, str(body.get("status", "")))
    if not ok:
        code = 404 if "nicht gefunden" in errors.get("error", "") else 422
        raise HTTPException(code, errors)
    _audit("proposal_status", str(pid), None, {"status": body.get("status")})
    return {"ok": True}


# Tool-Overrides verwalten
@router.get("/api/agent/tool-overrides")
async def api_tool_overrides(request: Request):
    """Liste alle Tool-Overrides (nur Admin)."""
    require_admin_or_403(request)
    return {"overrides": skills_agent.list_tool_overrides()}


@router.get("/api/agent/tool-overrides/{upstream}/{tool_name}")
async def api_tool_override_get(request: Request, upstream: str, tool_name: str):
    """Hole einen einzelnen Tool-Override (nur Admin)."""
    require_admin_or_403(request)
    override = skills_agent.get_tool_override(upstream, tool_name)
    if not override:
        raise HTTPException(404, {"error": "Override nicht gefunden."})
    return override


@router.post("/api/agent/tool-overrides")
async def api_tool_override_set(request: Request):
    """Setze oder aktualisiere einen Tool-Override (nur Admin).

    Ungueltige Werte (zu lang, falscher Typ) -> 422.
    """
    require_admin_or_403(request)
    body = await request.json()
    upstream = str(body.get("upstream", "")).strip()
    tool_name = str(body.get("tool_name", "")).strip()
    description = str(body.get("description", "")).strip()
    param_overrides = body.get("param_overrides", {})
    if not upstream or not tool_name:
        raise HTTPException(422, {"error": "upstream und tool_name erforderlich."})
    old_override = skills_agent.get_tool_override(upstream, tool_name)
    try:
        skills_agent.set_tool_override(upstream, tool_name, description, param_overrides)
    except skills_agent.OverrideValidationError as e:
        raise HTTPException(422, {"error": str(e)})
    _audit("tool_override_set", f"{upstream}:{tool_name}", old_override,
           {"description": description, "param_overrides": param_overrides})
    return {"ok": True}


@router.delete("/api/agent/tool-overrides/{upstream}/{tool_name}")
async def api_tool_override_delete(request: Request, upstream: str, tool_name: str):
    """Loesche einen Tool-Override (nur Admin)."""
    require_admin_or_403(request)
    old_override = skills_agent.get_tool_override(upstream, tool_name)
    ok = skills_agent.delete_tool_override(upstream, tool_name)
    if not ok:
        raise HTTPException(404, {"error": "Override nicht gefunden."})
    _audit("tool_override_delete", f"{upstream}:{tool_name}", old_override, None)
    return {"ok": True}