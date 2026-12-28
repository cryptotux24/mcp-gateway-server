"""Profiles-Router: MCP-Profile und Nav-Profile (C1-Modularisierung von webapp.py).

Aus webapp.py ausgelagert: api_profiles(), api_create_profile(),
api_update_profile(), api_profile_token(), api_regenerate_profile_token(),
api_delete_profile(), _nav_profile_to_dict(), _validate_nav_profile_payload(),
api_nav_profiles(), api_create_nav_profile(), api_update_nav_profile(),
api_delete_nav_profile(), api_nav_profile_token(),
api_regenerate_nav_profile_token(), _validate_profile_payload().
Shared-State bleibt lazy über das gateway-Modul aufgelöst.
"""
from __future__ import annotations

import re
import secrets

from fastapi import APIRouter, HTTPException, Request

import agent_settings
from routes.common import _gw, _audit, _audit_for, get_gateway, require_admin, require_admin_or_403

router = APIRouter()


# -- Profile ---------------------------------------------------------

@router.get("/api/profiles")
async def api_profiles(request: Request):
    """Profile + Client-Zuordnung + alle verfügbaren Tools (nur Admin).

    Tokens werden NICHT im Klartext zurückgegeben (nur masked).
    """
    require_admin_or_403(request)
    gateway = get_gateway(request)
    # Alle Tools (auch search-only) für den Wizard
    all_tools = []
    for up_name, up in gateway.upstreams.items():
        for t in up.tools:
            all_tools.append({
                "name": t.name,
                "upstream": up_name,
                "description": t.description or "",
                "global_state": ("disabled" if t.name in up.config.disabled_tools
                                 else ("search" if t.name in up.config.search_tools else "active")),
            })

    # Profile ohne Token (oder mit masked Token)
    profiles_out = []
    for name, p in gateway.config.profiles.items():
        profile_copy = {k: v for k, v in p.items() if k != "token"}
        # Token masked anzeigen (nur die letzten 4 Zeichen)
        token = p.get("token", "")
        if token:
            profile_copy["token_masked"] = "*" * (len(token) - 4) + token[-4:]
        profiles_out.append({"name": name, **profile_copy})

    return {
        "profiles": profiles_out,
        "clients": [
            {"client": name, "profile": name}  # Name ist der Key
            for name in gateway.config.profiles.keys()
        ],
        "tools": [
            {"name": exposed, "upstream": up_name}
            for exposed, (up_name, _t) in gateway.direct_tools.items()
        ],
        "all_tools": all_tools,
        "upstreams": [u.name for u in gateway.config.upstreams],
    }


@router.post("/api/profiles")
async def api_create_profile(payload: dict, request: Request):
    if not require_admin(request):
        raise HTTPException(status_code=403, detail="Admin-Zugriff erforderlich")
    gateway = get_gateway(request)
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(400, "name required")
    if not re.match(r"^[A-Za-z0-9_-]{1,64}$", name):
        raise HTTPException(400, "name must be 1-64 chars: letters, numbers, dash, underscore")
    if name in gateway.config.profiles:
        raise HTTPException(409, f"profile {name} already exists")
    profile = _validate_profile_payload(gateway, payload)
    # Token generieren
    token = secrets.token_urlsafe(24)
    gateway.config.profiles[name] = {**profile, "token": token}
    from config import save; save(gateway.config)
    _audit_for(gateway, "profile_create", name, None, profile)
    return {"ok": True, "name": name, "token": token}


@router.put("/api/profiles/{name}")
async def api_update_profile(name: str, payload: dict, request: Request):
    if not require_admin(request):
        raise HTTPException(status_code=403, detail="Admin-Zugriff erforderlich")
    gateway = get_gateway(request)
    p = gateway.config.profiles.get(name)
    if not p:
        raise HTTPException(404, "not found")
    old_profile = dict(p)
    profile = _validate_profile_payload(gateway, payload)
    p.update(profile)
    from config import save; save(gateway.config)
    _audit_for(gateway, "profile_update", name, old_profile, profile)
    return {"ok": True, "name": name}


@router.get("/api/profiles/{name}/token")
async def api_profile_token(name: str, request: Request):
    """Klartext-Token eines Profils (nur Admin). Für die URL-Anzeige
    /mcp/<token> — der Token wird nicht in /api/profiles zurückgegeben."""
    require_admin_or_403(request)
    gateway = get_gateway(request)
    p = gateway.config.profiles.get(name)
    if not p:
        raise HTTPException(404, "not found")
    _audit_for(gateway, "profile_token_reveal", name, None, None)
    return {"token": p.get("token", "")}


@router.post("/api/profiles/{name}/regenerate-token")
async def api_regenerate_profile_token(name: str, request: Request):
    if not require_admin(request):
        raise HTTPException(status_code=403, detail="Admin-Zugriff erforderlich")
    gateway = get_gateway(request)
    p = gateway.config.profiles.get(name)
    if not p:
        raise HTTPException(404, "not found")
    p["token"] = secrets.token_urlsafe(24)
    from config import save; save(gateway.config)
    _audit_for(gateway, "profile_token_regenerate", name, None, {"token": p["token"]})
    return {"ok": True, "token": p["token"]}


@router.delete("/api/profiles/{name}")
async def api_delete_profile(name: str, request: Request):
    if not require_admin(request):
        raise HTTPException(status_code=403, detail="Admin-Zugriff erforderlich")
    gateway = get_gateway(request)
    if name not in gateway.config.profiles:
        raise HTTPException(404, "not found")
    old_profile = dict(gateway.config.profiles[name])
    del gateway.config.profiles[name]
    from config import save; save(gateway.config)
    _audit_for(gateway, "profile_delete", name, old_profile, None)
    return {"ok": True}


# ----------------------------------------------------------------------
# Nav-Profile (Navigation + LLM-Zuordnung) — getrennt von /api/profiles
# ----------------------------------------------------------------------
def _nav_profile_to_dict(np) -> dict:
    # Token nur maskiert (letzte 4 Zeichen); Klartext nur über
    # /api/nav-profiles/<name>/token (Admin).
    token = getattr(np, "token", "") or ""
    token_masked = "" if not token else "*" * max(len(token) - 4, 0) + token[-4:]
    return {
        "name": np.name,
        "upstreams": list(np.upstreams),
        "chat_profile_id": np.chat_profile_id,
        "analysis_profile_id": np.analysis_profile_id,
        "tool_states": dict(getattr(np, "tool_states", {}) or {}),
        "icon": getattr(np, "icon", "i-star") or "i-star",
        "system_prompt": getattr(np, "system_prompt", "") or "",
        "skill_server": getattr(np, "skill_server", "") or "",
        "token_masked": token_masked,
        "has_token": bool(token),
    }


def _validate_nav_profile_payload(gateway, payload: dict) -> dict:
    """Validiert ein Nav-Profil-Payload. Gibt (upstreams, chat_pid,
    analysis_pid) oder HTTPException zurueck.

    Validierung: upstreams nur bekannte Upstream-Namen;
    chat_profile_id/analysis_profile_id nur existierende, enabled
    LLM-Profile.
    """
    known_upstreams = {u.name for u in gateway.config.upstreams}
    ups_raw = payload.get("upstreams", []) or []
    if not isinstance(ups_raw, list):
        raise HTTPException(422, {"error": "upstreams muss eine Liste sein."})
    upstreams = []
    for u in ups_raw:
        u = str(u).strip()
        if u not in known_upstreams:
            raise HTTPException(422, {"error": f"Unbekannter Upstream: '{u}'."})
        upstreams.append(u)

    def _check_llm_pid(raw, field):
        if raw is None or raw == "":
            return None
        try:
            pid = int(raw)
        except (TypeError, ValueError):
            raise HTTPException(422, {"error": f"{field} muss eine Zahl sein."})
        profiles = agent_settings.list_profiles()
        p = next((x for x in profiles if x["id"] == pid), None)
        if p is None:
            raise HTTPException(422, {"error": f"{field}: LLM-Profil {pid} existiert nicht."})
        if not p["enabled"]:
            raise HTTPException(422, {"error": f"{field}: LLM-Profil {pid} ist deaktiviert."})
        return pid

    chat_pid = _check_llm_pid(payload.get("chat_profile_id"), "chat_profile_id")
    analysis_pid = _check_llm_pid(payload.get("analysis_profile_id"), "analysis_profile_id")
    # Icon: Symbol-ID aus dem Sprite; leer/unbekannt -> Default
    # (erstes Icon der Auswahl, damit nur 1x im Feld ein Icon steht)
    icon_raw = str(payload.get("icon") or "").strip()
    icon = icon_raw if icon_raw else "i-star"
    # Systemprompt: freier Text (max. 4000 Zeichen)
    sys_raw = payload.get("system_prompt")
    if sys_raw is not None and not isinstance(sys_raw, str):
        raise HTTPException(422, {"error": "system_prompt muss ein String sein."})
    system_prompt = (sys_raw or "")[:4000]
    # Skill-Server: Upstream-Name (Grundlage für den Optimierer); leer = keiner
    skill_server = str(payload.get("skill_server") or "").strip()
    if skill_server and skill_server not in known_upstreams:
        raise HTTPException(422, {"error": f"Unbekannter Skill-Server: '{skill_server}'."})
    # Tool-Zustände: "upstream:tool" -> active|search|disabled
    states_raw = payload.get("tool_states", {}) or {}
    if not isinstance(states_raw, dict):
        raise HTTPException(422, {"error": "tool_states muss ein Objekt sein."})
    known_tools = set()
    for up_name, up in gateway.upstreams.items():
        for t in up.tools:
            known_tools.add(f"{up_name}:{t.name}")
    tool_states = {}
    for key, val in states_raw.items():
        if not isinstance(key, str) or ":" not in key:
            raise HTTPException(422, {"error": "tool_states key muss 'upstream:tool' sein."})
        if val not in ("active", "search", "disabled"):
            raise HTTPException(422, {"error": f"tool_states value muss active|search|disabled sein, ist '{val}'."})
        if key in known_tools:
            tool_states[key] = val
    return {"upstreams": upstreams,
            "chat_profile_id": chat_pid,
            "analysis_profile_id": analysis_pid,
            "tool_states": tool_states,
            "icon": icon,
            "system_prompt": system_prompt,
            "skill_server": skill_server}


@router.get("/api/nav-profiles")
async def api_nav_profiles(request: Request):
    """Nav-Profile auflisten (nur Admin)."""
    require_admin_or_403(request)
    gateway = get_gateway(request)
    return {"profiles": [_nav_profile_to_dict(np) for np in gateway.config.nav_profiles]}


@router.post("/api/nav-profiles")
async def api_create_nav_profile(payload: dict, request: Request):
    require_admin_or_403(request)
    gateway = get_gateway(request)
    # Vorbedingung: mindestens ein Upstream konfiguriert
    if not gateway.config.upstreams:
        raise HTTPException(422, {"error": "Bitte zuerst einen Tool-Server in System → Tool-Server konfigurieren"})
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(422, {"error": "Name erforderlich."})
    if len(name) > 20:
        raise HTTPException(422, {"error": "Name darf höchstens 20 Zeichen haben."})
    if not re.match(r"^[A-Za-z0-9_-]{1,64}$", name):
        raise HTTPException(422, {"error": "Name muss 1-64 Zeichen haben: Buchstaben, Zahlen, Bindestrich, Unterstrich"})
    if any(np.name == name for np in gateway.config.nav_profiles):
        raise HTTPException(409, f"nav-profile {name} already exists")
    validated = _validate_nav_profile_payload(gateway, payload)
    from config import NavProfile
    # Eigenes MCP-Token generieren (für /mcp/<token>)
    token = secrets.token_urlsafe(24)
    gateway.config.nav_profiles.append(NavProfile(
        name=name,
        upstreams=validated["upstreams"],
        chat_profile_id=validated["chat_profile_id"],
        analysis_profile_id=validated["analysis_profile_id"],
        tool_states=validated["tool_states"],
        icon=validated["icon"],
        system_prompt=validated["system_prompt"],
        skill_server=validated["skill_server"],
        token=token,
    ))
    from config import save; save(gateway.config)
    _audit_for(gateway, "nav_profile_create", name, None, validated)
    return {"ok": True, "name": name, "token": token}


@router.put("/api/nav-profiles/{name}")
async def api_update_nav_profile(name: str, payload: dict, request: Request):
    require_admin_or_403(request)
    gateway = get_gateway(request)
    np = next((x for x in gateway.config.nav_profiles if x.name == name), None)
    if np is None:
        raise HTTPException(404, "not found")
    old_np = _nav_profile_to_dict(np)
    validated = _validate_nav_profile_payload(gateway, payload)
    np.upstreams = validated["upstreams"]
    np.chat_profile_id = validated["chat_profile_id"]
    np.analysis_profile_id = validated["analysis_profile_id"]
    np.tool_states = validated["tool_states"]
    np.icon = validated["icon"]
    np.system_prompt = validated["system_prompt"]
    np.skill_server = validated["skill_server"]
    from config import save; save(gateway.config)
    _audit_for(gateway, "nav_profile_update", name, old_np, validated)
    return {"ok": True, "name": name}


@router.delete("/api/nav-profiles/{name}")
async def api_delete_nav_profile(name: str, request: Request):
    require_admin_or_403(request)
    gateway = get_gateway(request)
    idx = next((i for i, np in enumerate(gateway.config.nav_profiles) if np.name == name), None)
    if idx is None:
        raise HTTPException(404, "not found")
    old_np = _nav_profile_to_dict(gateway.config.nav_profiles[idx])
    gateway.config.nav_profiles.pop(idx)
    from config import save; save(gateway.config)
    _audit_for(gateway, "nav_profile_delete", name, old_np, None)
    return {"ok": True}


@router.get("/api/nav-profiles/{name}/token")
async def api_nav_profile_token(name: str, request: Request):
    """Klartext-Token eines Nav-Profils (nur Admin). Für die
    Verbindungs-URL /mcp/<token> — der Token wird nicht in
    /api/nav-profiles zurückgegeben."""
    require_admin_or_403(request)
    gateway = get_gateway(request)
    np = next((x for x in gateway.config.nav_profiles if x.name == name), None)
    if np is None:
        raise HTTPException(404, "not found")
    _audit_for(gateway, "nav_profile_token_reveal", name, None, None)
    return {"token": getattr(np, "token", "") or ""}


@router.post("/api/nav-profiles/{name}/regenerate-token")
async def api_regenerate_nav_profile_token(name: str, request: Request):
    """Neues MCP-Token für ein Nav-Profil generieren (nur Admin)."""
    require_admin_or_403(request)
    gateway = get_gateway(request)
    np = next((x for x in gateway.config.nav_profiles if x.name == name), None)
    if np is None:
        raise HTTPException(404, "not found")
    new_token = secrets.token_urlsafe(24)
    np.token = new_token
    from config import save; save(gateway.config)
    _audit_for(gateway, "nav_profile_token_regenerate", name, None, {"token": new_token})
    return {"ok": True, "token": new_token}


def _validate_profile_payload(gateway, payload: dict) -> dict:
    profile: dict = {}
    desc = str(payload.get("description", "")).strip()
    if desc:
        profile["description"] = desc[:200]
    deny_all = bool(payload.get("deny_all", False))
    profile["deny_all"] = deny_all
    # Systemprompt fuer den Chat (optional)
    system_prompt = str(payload.get("system_prompt", "")).strip()
    if system_prompt:
        profile["system_prompt"] = system_prompt[:8000]
    # Skill-Server: Auswahl aus konfigurierten Servern (optional)
    skill_server = str(payload.get("skill_server", "")).strip()
    if skill_server:
        # Nur bekannte Server erlauben
        known_servers = {u.name for u in gateway.config.upstreams}
        if skill_server not in known_servers:
            raise HTTPException(400, f"skill_server '{skill_server}' ist kein bekannter Server")
        profile["skill_server"] = skill_server
    # Server-Abschaltung im Profil (nur bekannte Server behalten)
    ups_disabled = payload.get("upstreams_disabled", []) or []
    if not isinstance(ups_disabled, list):
        raise HTTPException(400, "upstreams_disabled must be a list")
    known = {u.name for u in gateway.config.upstreams}
    profile["upstreams_disabled"] = [s for s in ups_disabled if s in known]
    # Tool-Zustände im Profil: "upstream:tool" -> active|search|disabled
    # Nur existierende Tools behalten (Bereinigung bei weggefallenen Tools)
    states = payload.get("tool_states", {}) or {}
    if not isinstance(states, dict):
        raise HTTPException(400, "tool_states must be an object")
    known_tools = set()
    for up_name, up in gateway.upstreams.items():
        for t in up.tools:
            known_tools.add(f"{up_name}:{t.name}")
    clean_states = {}
    for key, val in states.items():
        if not isinstance(key, str) or ":" not in key:
            raise HTTPException(400, "tool_states key must be 'upstream:tool'")
        if val not in ("active", "search", "disabled"):
            raise HTTPException(400, f"tool_states value must be active|search|disabled, got '{val}'")
        if key in known_tools:
            clean_states[key] = val
    profile["tool_states"] = clean_states
    for field in ("allow", "deny"):
        items = payload.get(field, []) or []
        if not isinstance(items, list):
            raise HTTPException(400, f"{field} must be a list of patterns")
        cleaned = []
        for item in items:
            s = str(item).strip()
            if not s:
                continue
            if not re.match(r"^[A-Za-z0-9_*:?\[\].-]{1,128}$", s):
                raise HTTPException(400, f"ungültiges Muster: '{s}'")
            cleaned.append(s)
        profile[field] = cleaned
    if deny_all and not profile.get("allow") and not profile.get("tool_states"):
        raise HTTPException(400, "deny_all braucht mindestens ein allow-Muster oder tool_states")
    return profile