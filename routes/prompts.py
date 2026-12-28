"""Prompts-Router: Prompts und Resources (Phase 8, C1-Modularisierung von webapp.py).

Aus webapp.py ausgelagert: _pr_cache, _pr_lock, _fetch_prompt_list(),
_fetch_resource_lists(), _refresh_prompts_resources(), api_prompts(),
api_prompt_get(), api_resources(), api_resource_read().
Shared-State bleibt lazy über das gateway-Modul aufgelöst.
"""
from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, HTTPException, Request

from routes.common import get_gateway, require_admin_or_403

router = APIRouter()

# -- Prompts & Resources (Phase 8) -------------------------------------
#
# Metadaten werden im Gateway-Modul zwischengespeichert (gateway.py
# bleibt unverändert — Cache lebt hier in webapp.py). Beim ersten
# Aufruf (oder per Refresh-Button) werden prompts/list, resources/list
# und resources/templates/list für alle verbundenen Upstreams abgerufen.
# Inhalte (prompts/get, resources/read) werden NIE automatisch geladen.

_pr_cache: dict = {"prompts": [], "templates": [], "errors": [], "updated_at": None}
_pr_lock = asyncio.Lock()


async def _fetch_prompt_list(gateway, up) -> list[dict]:
    try:
        timeout = getattr(gateway.config, 'tool_call_timeout', 60.0)
        result = await asyncio.wait_for(up.session.list_prompts(), timeout=timeout)
        out = []
        for p in result.prompts:
            args = [{"name": a.name, "description": a.description or "",
                     "required": bool(a.required)} for a in (p.arguments or [])]
            out.append({"name": p.name, "title": p.title or "",
                        "description": p.description or "",
                        "arguments": args, "server": up.config.name})
        return out
    except Exception:
        return []


async def _fetch_resource_lists(gateway, up) -> tuple[list[dict], list[dict]]:
    resources, templates = [], []
    try:
        timeout = getattr(gateway.config, 'tool_call_timeout', 60.0)
        result = await asyncio.wait_for(up.session.list_resources(), timeout=timeout)
        for r in result.resources:
            resources.append({
                "name": r.name, "title": r.title or "", "uri": r.uri,
                "description": r.description or "",
                "mime_type": r.mime_type or "",
                "size": r.size,
                "annotations": (r.annotations.model_dump() if r.annotations else {}),
                "meta": r.meta or {},
                "server": up.config.name,
            })
    except Exception:
        pass  # resources/list nicht unterstützt -> keine Einträge
    try:
        timeout = getattr(gateway.config, 'tool_call_timeout', 60.0)
        result = await asyncio.wait_for(up.session.list_resource_templates(), timeout=timeout)
        for t in (getattr(result, "resource_templates", None) or
                  getattr(result, "resourceTemplates", None) or []):
            templates.append({
                "name": t.name, "title": t.title or "",
                "uri_template": t.uri_template,
                "description": t.description or "",
                "mime_type": t.mime_type or "",
                "annotations": (t.annotations.model_dump() if t.annotations else {}),
                "meta": t.meta or {},
                "server": up.config.name,
            })
    except Exception:
        pass  # resources/templates/list nicht unterstützt -> keine Einträge
    return resources, templates


async def _refresh_prompts_resources(gateway, force: bool = False) -> dict:
    """Prompts/Resources/Templates für alle verbundenen Upstreams
    neu abrufen und cachen. Nicht verbundene Server liefern
    keine Einträge (Fehler werden nicht synthetisiert)."""
    async with _pr_lock:
        prompts, resources, templates, errors = [], [], [], []
        for name, up in gateway.upstreams.items():
            if not up or not up.session or up.status != "connected":
                continue
            try:
                prompts.extend(await _fetch_prompt_list(gateway, up))
            except Exception as e:
                errors.append({"server": name, "error": str(e)})
            try:
                r, t = await _fetch_resource_lists(gateway, up)
                resources.extend(r)
                templates.extend(t)
            except Exception as e:
                errors.append({"server": name, "error": str(e)})
        prompts.sort(key=lambda p: (p["server"], p["name"]))
        resources.sort(key=lambda r: (r["server"], r["name"]))
        templates.sort(key=lambda t: (t["server"], t["name"]))
        _pr_cache["prompts"] = prompts
        _pr_cache["resources"] = resources
        _pr_cache["templates"] = templates
        _pr_cache["errors"] = errors
        _pr_cache["updated_at"] = time.time()
        return {"prompts": prompts, "resources": resources,
                "templates": templates, "errors": errors,
                "updated_at": _pr_cache["updated_at"]}


@router.get("/api/prompts")
async def api_prompts(request: Request, refresh: bool = False):
    """Gecachte Prompt-Liste (nur Admin). refresh=true ruft
    prompts/list für alle verbundenen Server neu ab."""
    require_admin_or_403(request)
    gateway = get_gateway(request)
    if refresh or _pr_cache["updated_at"] is None:
        return await _refresh_prompts_resources(gateway, force=refresh)
    return {"prompts": _pr_cache["prompts"], "resources": _pr_cache["resources"],
            "templates": _pr_cache["templates"], "errors": _pr_cache["errors"],
            "updated_at": _pr_cache["updated_at"]}


@router.post("/api/prompts/get")
async def api_prompt_get(payload: dict, request: Request):
    """prompts/get ausführen (nur Admin). Keine Tool-Ausführung,
    keine Weiterleitung an ein LLM — nur die Nachrichten werden
    zurückgegeben."""
    require_admin_or_403(request)
    gateway = get_gateway(request)
    server = payload.get("server", "")
    name = payload.get("name", "")
    arguments = payload.get("arguments", {}) or {}
    if not server or not name:
        raise HTTPException(400, "server and name required")
    up = gateway.upstreams.get(server)
    if not up or not up.session or up.status != "connected":
        raise HTTPException(503, f"server {server} not connected")
    try:
        timeout = getattr(gateway.config, 'tool_call_timeout', 60.0)
        result = await asyncio.wait_for(
            up.session.get_prompt(name, arguments), timeout=timeout)
    except Exception as e:
        raise HTTPException(502, f"prompts/get fehlgeschlagen: {e}")
    messages = []
    for m in (result.messages or []):
        role = getattr(m.role, "value", str(m.role)) if m.role else ""
        content = m.content
        ctype = getattr(content, "type", None)
        if ctype == "text":
            messages.append({"role": role, "type": "text", "text": content.text})
        elif ctype == "image":
            messages.append({"role": role, "type": "image",
                             "mime_type": content.mime_type,
                             "data": content.data})
        elif ctype == "audio":
            messages.append({"role": role, "type": "audio",
                             "mime_type": content.mime_type,
                             "data": content.data})
        elif ctype == "resource":
            inner = content.resource
            if getattr(inner, "text", None) is not None:
                messages.append({"role": role, "type": "resource",
                                 "uri": inner.uri,
                                 "mime_type": inner.mime_type,
                                 "text": inner.text})
            else:
                messages.append({"role": role, "type": "resource",
                                 "uri": inner.uri,
                                 "mime_type": inner.mime_type,
                                 "blob": inner.blob})
        else:
            messages.append({"role": role, "type": str(ctype),
                             "data": str(content)})
    return {"description": result.description or "",
            "messages": messages,
            "result_type": getattr(result, "result_type", None)}


@router.get("/api/resources")
async def api_resources(request: Request, refresh: bool = False):
    """Gecachte Resource- und Template-Listen (nur Admin)."""
    require_admin_or_403(request)
    gateway = get_gateway(request)
    if refresh or _pr_cache["updated_at"] is None:
        return await _refresh_prompts_resources(gateway, force=refresh)
    return {"prompts": _pr_cache["prompts"], "resources": _pr_cache["resources"],
            "templates": _pr_cache["templates"], "errors": _pr_cache["errors"],
            "updated_at": _pr_cache["updated_at"]}


@router.post("/api/resources/read")
async def api_resource_read(payload: dict, request: Request):
    """resources/read ausführen (nur Admin) — erst bei explizitem
    Aufruf, nie automatisch für alle Listeneinträge."""
    require_admin_or_403(request)
    gateway = get_gateway(request)
    server = payload.get("server", "")
    uri = payload.get("uri", "")
    if not server or not uri:
        raise HTTPException(400, "server and uri required")
    up = gateway.upstreams.get(server)
    if not up or not up.session or up.status != "connected":
        raise HTTPException(503, f"server {server} not connected")
    try:
        timeout = getattr(gateway.config, 'tool_call_timeout', 60.0)
        result = await asyncio.wait_for(
            up.session.read_resource(uri), timeout=timeout)
    except Exception as e:
        raise HTTPException(502, f"resources/read fehlgeschlagen: {e}")
    contents = []
    for c in (result.contents or []):
        mime = getattr(c, "mime_type", None)
        text = getattr(c, "text", None)
        blob = getattr(c, "blob", None)
        if text is not None:
            contents.append({"uri": c.uri, "mime_type": mime,
                             "type": "text", "text": text})
        elif blob is not None:
            contents.append({"uri": c.uri, "mime_type": mime,
                             "type": "blob", "blob": blob})
        else:
            contents.append({"uri": getattr(c, "uri", ""),
                             "mime_type": mime, "type": "unknown",
                             "text": str(c)})
    return {"contents": contents,
            "result_type": getattr(result, "result_type", None)}