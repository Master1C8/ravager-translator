#!/bin/sh
set -eu
RESOURCES="$(cd "$(dirname "$0")/../Resources" && pwd)"
PYTHON="$RESOURCES/python/$(uname -m)/python/bin/python3.12"
if [ -x "$PYTHON" ]; then
    exec "$PYTHON" -I -B -c 'import runpy, sys; from pathlib import Path; sys.argv = sys.argv[1:]; sys.path.insert(0, str(Path(sys.argv[0]).parent)); runpy.run_path(sys.argv[0], run_name="__main__")' "$RESOURCES/start.py" "$@"
fi
/usr/bin/osascript -e 'display alert "Ravager Translator" message "The bundled translator runtime is missing. Extract the complete macOS archive again." as critical'
