#!/usr/bin/env bash
# Lint: Fuegt alle in templates/web_ui.html eingebundenen eigenen JS-Dateien
# in Ladereihenfolge zusammen und prueft sie mit ESLint (no-undef, no-redeclare).
# Globals: Browser (env), echarts.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

HTML="templates/web_ui.html"
if [ ! -f "$HTML" ]; then
    echo "Fehler: $HTML nicht gefunden." >&2
    exit 1
fi

# JS-Einbindungen in Ladereihenfolge extrahieren (nur eigene Dateien,
# keine externen/third-party-Dateien wie echarts.min.js).
mapfile -t FILES < <(grep -o 'src="/static/[^"]*\.js[^"]*"' "$HTML" \
    | sed 's|^src="/||; s|\.js.*|\.js|' \
    | grep -v '^static/echarts\.min\.js$')

if [ "${#FILES[@]}" -eq 0 ]; then
    echo "Fehler: keine JS-Einbindungen in $HTML gefunden." >&2
    exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

CONCAT="$TMP/bundle.js"
: > "$CONCAT"
for f in "${FILES[@]}"; do
    if [ ! -f "$f" ]; then
        echo "Fehler: eingebundene Datei fehlt: $f" >&2
        exit 1
    fi
    {
        echo "// --- $f ---"
        cat "$f"
    } >> "$CONCAT"
done

echo "Pruefe ${#FILES[@]} JS-Dateien (Ladereihenfolge aus $HTML):"
printf '  %s\n' "${FILES[@]}"

npx eslint --no-eslintrc --config .eslintrc.json "$CONCAT"
echo "ESLint OK."