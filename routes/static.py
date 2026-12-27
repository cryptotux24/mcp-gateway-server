"""Static-Router: statische Dateien und Web-UI (C1-Modularisierung von webapp.py).

Aus webapp.py ausgelagert: index(), serve_echarts(), serve_app_js(),
serve_markdown_js(), serve_app_css(), serve_theme_init_js(),
serve_login_init_js(), serve_setup_init_js(), serve_release_notes(),
serve_locale().
Shared-State bleibt lazy über das gateway-Modul aufgelöst.
"""
from __future__ import annotations


from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, FileResponse

from routes.common import _gw

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def index():
    return _gw().WEB_UI


@router.get("/static/echarts.min.js")
async def serve_echarts():
    """Serve ECharts library from templates directory."""
    g = _gw()
    echarts_path = g.BASE_DIR / "templates" / "echarts.min.js"
    if not echarts_path.exists():
        raise HTTPException(404, "ECharts library not found")
    return FileResponse(echarts_path, media_type="application/javascript")


@router.get("/static/app.js")
async def serve_app_js():
    """Serve ausgelagertes Web-UI-JS (Phase 6.6) aus static/."""
    g = _gw()
    app_js_path = g.BASE_DIR / "static" / "app.js"
    if not app_js_path.exists():
        raise HTTPException(404, "app.js not found")
    return FileResponse(app_js_path, media_type="application/javascript")


@router.get("/static/markdown.js")
async def serve_markdown_js():
    """Serve Markdown-Renderer (Chat) aus static/."""
    g = _gw()
    markdown_js_path = g.BASE_DIR / "static" / "markdown.js"
    if not markdown_js_path.exists():
        raise HTTPException(404, "markdown.js not found")
    return FileResponse(markdown_js_path, media_type="application/javascript")


@router.get("/static/app.css")
async def serve_app_css():
    """Serve zentrales Stylesheet (Phase 7) aus static/."""
    g = _gw()
    app_css_path = g.BASE_DIR / "static" / "app.css"
    if not app_css_path.exists():
        raise HTTPException(404, "app.css not found")
    return FileResponse(app_css_path, media_type="text/css")


@router.get("/static/css/{name}.css")
async def serve_css_module(name: str):
    """Serve CSS-Module aus static/css/ (C3-Modularisierung von app.css).

    Nur Dateien direkt unter static/css/ mit Endung .css werden
    ausgeliefert. Pfad-Traversal (z.B. ../) wird abgelehnt.
    """
    g = _gw()
    css_dir = (g.BASE_DIR / "static" / "css").resolve()
    css_path = (css_dir / f"{name}.css").resolve()
    if not css_path.is_relative_to(css_dir) or css_path.suffix != ".css" or not css_path.is_file():
        raise HTTPException(404, "CSS module not found")
    return FileResponse(css_path, media_type="text/css")


@router.get("/static/theme-init.js")
async def serve_theme_init_js():
    """Serve Theme-Initialisierung (Phase 7) aus static/."""
    g = _gw()
    theme_init_path = g.BASE_DIR / "static" / "theme-init.js"
    if not theme_init_path.exists():
        raise HTTPException(404, "theme-init.js not found")
    return FileResponse(theme_init_path, media_type="application/javascript")


@router.get("/static/login-init.js")
async def serve_login_init_js():
    """Serve Login-Fehlerübersetzung (Phase 7) aus static/."""
    g = _gw()
    login_init_path = g.BASE_DIR / "static" / "login-init.js"
    if not login_init_path.exists():
        raise HTTPException(404, "login-init.js not found")
    return FileResponse(login_init_path, media_type="application/javascript")


@router.get("/static/setup-init.js")
async def serve_setup_init_js():
    """Serve First-Run-Setup-Maske (Erststart-Setup) aus static/."""
    g = _gw()
    setup_init_path = g.BASE_DIR / "static" / "setup-init.js"
    if not setup_init_path.exists():
        raise HTTPException(404, "setup-init.js not found")
    return FileResponse(setup_init_path, media_type="application/javascript")


@router.get("/static/js/{name}.js")
async def serve_js_module(name: str):
    """Serve ES-Module aus static/js/ (C2-Modularisierung von app.js).

    Nur Dateien direkt unter static/js/ mit Endung .js werden
    ausgeliefert. Pfad-Traversal (z.B. ../) wird abgelehnt.
    """
    g = _gw()
    js_dir = (g.BASE_DIR / "static" / "js").resolve()
    # Das Pfad-Template {name}.js übergibt "name" ohne Endung; die .js
    # wird hier ergänzt, damit die Datei gefunden wird.
    js_path = (js_dir / f"{name}.js").resolve()
    if not js_path.is_relative_to(js_dir) or js_path.suffix != ".js" or not js_path.is_file():
        raise HTTPException(404, "JS module not found")
    return FileResponse(js_path, media_type="application/javascript")


@router.get("/static/RELEASE_NOTES.md")
async def serve_release_notes():
    """Serve Release Notes (Markdown) aus static/."""
    g = _gw()
    notes_path = g.BASE_DIR / "static" / "RELEASE_NOTES.md"
    if not notes_path.exists():
        raise HTTPException(404, "RELEASE_NOTES.md not found")
    return FileResponse(notes_path, media_type="text/markdown")


@router.get("/locales/{lang}.json")
async def serve_locale(lang: str):
    """Serve locale JSON files from templates/locales directory."""
    g = _gw()
    locale_path = g.BASE_DIR / "templates" / "locales" / f"{lang}.json"
    if not locale_path.exists():
        raise HTTPException(404, "Locale file not found")
    response = FileResponse(locale_path, media_type="application/json")
    # Cache-Control: Locale-Dateien immer neu laden (kein Caching)
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response