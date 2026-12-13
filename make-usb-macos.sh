#!/usr/bin/env bash
# Schreibt das Nordlicht-ISO unter macOS auf einen USB-Stick.
#
#   ./make-usb-macos.sh out/nordlicht-os-0.1.0-amd64.iso
#
# Die Persistenz richtest du danach beim ersten Start direkt im Live-System ein
# (Willkommen-Fenster -> "Persistenz einrichten"), weil macOS kein ext4 kann.

set -euo pipefail

ISO="${1:-}"
[[ -f "$ISO" ]] || { echo "Aufruf: $0 pfad/zum/nordlicht-os.iso"; exit 1; }
[[ "$(uname -s)" == "Darwin" ]] || { echo "Dieses Skript ist für macOS. Unter Linux: make-usb-linux.sh"; exit 1; }

if [[ -f "$ISO.sha256" ]]; then
  echo "Prüfe Prüfsumme …"
  (cd "$(dirname "$ISO")" && shasum -a 256 -c "$(basename "$ISO").sha256") || { echo "Prüfsumme falsch!"; exit 1; }
fi

echo
echo "Externe Laufwerke:"
diskutil list external physical
echo
read -rp "Welches Laufwerk ist der USB-Stick? (z.B. disk4): " DISK
DISK="${DISK#/dev/}"
[[ "$DISK" =~ ^disk[0-9]+$ ]] || { echo "Ungültig: $DISK"; exit 1; }

# Sicherheitscheck: nur externe, nicht-interne Laufwerke
INFO="$(diskutil info "$DISK")"
grep -qE 'Device Location:\s+External|Removable Media:\s+Removable' <<<"$INFO" \
  || { echo "/dev/$DISK sieht nicht nach einem externen Stick aus – Abbruch."; exit 1; }
grep -qE 'Internal:\s+Yes' <<<"$INFO" && { echo "/dev/$DISK ist intern – Abbruch."; exit 1; }

SIZE="$(awk -F'[()]' '/Disk Size/ {print $1}' <<<"$INFO" | sed 's/.*Size: *//')"
echo
echo "⚠️  ALLES auf /dev/$DISK ($SIZE) wird gelöscht!"
read -rp "Zum Bestätigen 'JA' tippen: " OK
[[ "$OK" == "JA" ]] || { echo "Abgebrochen."; exit 1; }

diskutil unmountDisk "/dev/$DISK"
echo "Schreibe ISO … (Fortschritt: Ctrl+T drücken)"
sudo dd if="$ISO" of="/dev/r$DISK" bs=4m
sync
diskutil eject "/dev/$DISK" || true

cat <<'EOF'

✅ Fertig! Falls macOS meckert, dass der Stick nicht lesbar ist: "Ignorieren" klicken.

So startest du Nordlicht OS:
  1. Mac ausschalten, Stick einstecken
  2. Einschalten und sofort die Option-Taste (⌥) gedrückt halten
  3. "EFI Boot" auswählen

T2-Macs (2018–2020) brauchen einmalig in der macOS-Wiederherstellung (Cmd+R beim Start)
unter Dienstprogramme > Startsicherheitsdienstprogramm:
  - Sicherer Start: "Keine Sicherheit"
  - Externes Starten: "Starten von externen Medien erlauben"
EOF
