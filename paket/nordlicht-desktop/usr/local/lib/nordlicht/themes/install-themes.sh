#!/bin/sh
# Erzeugt die Nordlicht-Themes aus arc-theme und legt die Plank-Themes ab.
# Wird vom Build-Hook und von install.sh aufgerufen (als root).
set -e
LIB=/usr/local/lib/nordlicht/themes
DATA=/usr/share/nordlicht/themes
/usr/bin/python3 "$LIB/theme-gen.py" "$DATA"/*/preset.json --dest /usr/share/themes
for p in "$DATA"/*/preset.json; do
  name=$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["name"])' "$p")
  dir=$(dirname "$p")
  if [ -f "$dir/plank/dock.theme" ]; then
    install -Dm644 "$dir/plank/dock.theme" "/usr/share/plank/themes/$name/dock.theme"
  fi
done
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
