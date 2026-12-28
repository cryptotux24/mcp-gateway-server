"""Stats-Router: Metriken, Statistik, Audit-Log (C1-Modularisierung von webapp.py).

Aus webapp.py ausgelagert: _metrics_cache, METRICS_CACHE_TTL, _stats_cache,
STATS_CACHE_TTL, metrics(), api_stats(), api_audit().
Shared-State bleibt lazy über das gateway-Modul aufgelöst.
"""
from __future__ import annotations

import asyncio
import datetime
import json
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from routes.common import _gw, _entry_level, get_gateway, require_admin_or_403

router = APIRouter()

# Metrics-Cache: 15-30s Cache statt 90-MB-Log-Scan bei jedem Request
_metrics_cache: dict[str, tuple[float, str]] = {}  # key -> (timestamp, text)
METRICS_CACHE_TTL = 20.0  # 20 Sekunden
# Stats-Cache: 15 s (aggregate_audit liest den kompletten Audit-Log)
_stats_cache: dict[tuple, tuple[float, dict]] = {}
STATS_CACHE_TTL = 15.0


@router.get("/metrics")
async def metrics(request: Request):
    """Prometheus-Export der Audit-Statistiken für einen Statistik-Server.

    Mit Cache: 20s TTL, um teure Log-Scans zu vermeiden.
    """
    g = _gw()
    gateway = get_gateway(request)
    # Cache-Check
    cache_key = "metrics"
    now = time.time()
    if cache_key in _metrics_cache:
        cached_time, cached_text = _metrics_cache[cache_key]
        if now - cached_time < METRICS_CACHE_TTL:
            return Response(content=cached_text, media_type="text/plain; version=0.0.4; charset=utf-8")

    # Tool-Zustände aus tool_state.json für das state-Label
    tool_states: dict[str, str] = {}
    try:
        if g.TOOL_STATE_PATH.exists():
            state = json.loads(g.TOOL_STATE_PATH.read_text())
            for up_name, st in state.items():
                for t in st.get("disabled_tools", []):
                    tool_states[f"{up_name}:{t}"] = "disabled"
                for t in st.get("search_tools", []):
                    tool_states[f"{up_name}:{t}"] = "search"
    except Exception as e:
        g.log.warning("metrics: could not load tool states: %s", e)

    # Registrierte Tools pro Upstream zählen + Zustands-Verteilung
    registered_tools: dict[str, int] = {}
    tool_states_by_upstream: dict[str, dict[str, int]] = {}
    for up_name, up in gateway.upstreams.items():
        # Auch für nicht-verbundene Upstreams Zähler anzeigen (Fake-Daten für Tests)
        registered_tools[up_name] = len(up.tools)
        disabled = set(up.config.disabled_tools)
        search = set(up.config.search_tools)
        counts = {"active": 0, "search": 0, "disabled": 0}
        for t in up.tools:
            if t.name in disabled:
                counts["disabled"] += 1
            elif t.name in search:
                counts["search"] += 1
            else:
                counts["active"] += 1
        tool_states_by_upstream[up_name] = counts

    text = g._prometheus_text(g.aggregate_audit(), tool_states=tool_states,
                              registered_tools=registered_tools,
                              tool_states_by_upstream=tool_states_by_upstream)

    # Cache aktualisieren
    _metrics_cache[cache_key] = (now, text)

    return Response(content=text, media_type="text/plain; version=0.0.4; charset=utf-8")


@router.get("/api/stats")
async def api_stats(request: Request, since: float | None = None, until: float | None = None, hours: float = 720):
    """JSON-Aggregation des Audit-Logs (nur Admin). Default: letzte 30 Tage.

    Parameter: since/until als UNIX-Zeitstempel oder ISO-Datum,
    hours als Alternative (wenn since nicht gesetzt).

    Die Aggregation liest den kompletten Audit-Log (blockierende I/O):
    Ergebnis wird 15 s gecacht und in to_thread ausgeführt.
    """
    require_admin_or_403(request)
    g = _gw()
    gateway = get_gateway(request)
    if since is None:
        since = time.time() - hours * 3600
    elif isinstance(since, str):
        try:
            since = datetime.datetime.fromisoformat(since).timestamp()
        except ValueError:
            raise HTTPException(400, "since muss ein UNIX-Zeitstempel oder ISO-Datum sein")
    if until is not None and isinstance(until, str):
        try:
            until = datetime.datetime.fromisoformat(until).timestamp()
        except ValueError:
            raise HTTPException(400, "until muss ein UNIX-Zeitstempel oder ISO-Datum sein")

    # Audit-Statistiken (15 s Cache + to_thread gegen blockierende I/O)
    cache_key = (since, until)
    now = time.time()
    cached = _stats_cache.get(cache_key)
    if cached and now - cached[0] < STATS_CACHE_TTL:
        stats = cached[1]
    else:
        stats = await asyncio.to_thread(g.aggregate_audit, since, until)
        _stats_cache[cache_key] = (now, stats)
        # Cache begrenzen (max. 50 Einträge)
        if len(_stats_cache) > 50:
            for old_key in sorted(_stats_cache, key=lambda k: _stats_cache[k][0])[:10]:
                _stats_cache.pop(old_key, None)

    # Tool-Zustände aus tool_state.json
    tool_states: dict[str, str] = {}
    try:
        if g.TOOL_STATE_PATH.exists():
            state = json.loads(g.TOOL_STATE_PATH.read_text())
            for up_name, st in state.items():
                for t in st.get("disabled_tools", []):
                    tool_states[f"{up_name}:{t}"] = "disabled"
                for t in st.get("search_tools", []):
                    tool_states[f"{up_name}:{t}"] = "search"
    except Exception as e:
        g.log.warning("stats: could not load tool states: %s", e)

    # Registrierte Tools pro Upstream zählen + Zustands-Verteilung
    registered_tools: dict[str, int] = {}
    tool_states_by_upstream: dict[str, dict[str, int]] = {}
    for up_name, up in gateway.upstreams.items():
        # Auch für nicht-verbundene Upstreams Zähler anzeigen (Fake-Daten für Tests)
        registered_tools[up_name] = len(up.tools)
        disabled = set(up.config.disabled_tools)
        search = set(up.config.search_tools)
        counts = {"active": 0, "search": 0, "disabled": 0}
        for t in up.tools:
            if t.name in disabled:
                counts["disabled"] += 1
            elif t.name in search:
                counts["search"] += 1
            else:
                counts["active"] += 1
        tool_states_by_upstream[up_name] = counts

    # Statistik-Daten mit Tool-Zuständen anreichern
    stats["tool_states"] = tool_states
    stats["registered_tools"] = registered_tools
    stats["tool_states_by_upstream"] = tool_states_by_upstream

    return stats


@router.get("/api/audit")
async def api_audit(request: Request, limit: int = 50, offset: int = 0,
                    level: str = "", server: str = "", query: str = ""):
    """Audit-Log (nur Admin — enthält Tool-Argumente).

    Phase 4: Filter (level, server, query) und Pagination (offset, limit).
    level: "" (alle) | "info" | "warn" | "error"
    server: Upstream-Name (partial match)
    query: Freitext-Suche in tool/error
    """
    require_admin_or_403(request)
    g = _gw()
    if not g.AUDIT_PATH.exists():
        return {"entries": [], "total": 0, "offset": 0, "limit": limit}

    def _read_all():
        with g.AUDIT_PATH.open("r") as f:
            return list(f)
    lines = await asyncio.to_thread(_read_all)

    # Alle Einträge parsen
    all_entries = []
    for l in lines:
        l = l.strip()
        if not l:
            continue
        try:
            entry = json.loads(l)
            all_entries.append(entry)
        except json.JSONDecodeError:
            continue

    # Neueste zuerst
    all_entries.reverse()

    # Filter anwenden
    filtered = all_entries
    if level:
        level_lower = level.lower()
        filtered = [e for e in filtered if _entry_level(e) == level_lower]
    if server:
        server_lower = server.lower()
        filtered = [e for e in filtered if server_lower in str(e.get("upstream", "")).lower()]
    if query:
        query_lower = query.lower()
        filtered = [e for e in filtered if
                    query_lower in str(e.get("tool", "")).lower() or
                    query_lower in str(e.get("error", "")).lower() or
                    query_lower in str(e.get("upstream", "")).lower()]

    total = len(filtered)
    # Pagination
    page = filtered[offset:offset + limit]

    return {"entries": page, "total": total, "offset": offset, "limit": limit}