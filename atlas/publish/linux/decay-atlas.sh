#!/bin/sh
# Decay Atlas - offline copy for Linux. Serves the map to this computer only and opens it in the browser.
#   ./decay-atlas.sh             start it (close the terminal or press Ctrl+C to stop)
#   ./decay-atlas.sh --shortcut  add Decay Atlas to your applications menu
HERE="$(cd "$(dirname "$0")" && pwd)"
case "$(uname -m)" in
  aarch64|arm64) BIN="$HERE/bin/atlas-serve-arm64" ;;
  *) BIN="$HERE/bin/atlas-serve-amd64" ;;
esac
if [ "$1" = "--shortcut" ]; then
  D="${XDG_DATA_HOME:-$HOME/.local/share}/applications"; mkdir -p "$D"
  cat > "$D/decay-atlas.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Decay Atlas
Comment=Offline map of abandoned and closed places
Exec="$HERE/decay-atlas.sh"
Icon=$HERE/www/icon-512.png
Terminal=true
Categories=Education;Geography;
DESK
  echo "Added Decay Atlas to the applications menu ($D/decay-atlas.desktop)."; exit 0
fi
if [ -x "$BIN" ]; then exec "$BIN" "$HERE/www"; fi
echo "The bundled server did not start; trying Python instead."
cd "$HERE/www" && (sleep 1; xdg-open http://localhost:8765/ >/dev/null 2>&1 &) && exec python3 -m http.server 8765 --bind 127.0.0.1
