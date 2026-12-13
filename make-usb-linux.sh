#!/usr/bin/env bash
# Schreibt das Nordlicht-ISO unter Linux auf einen USB-Stick
# und legt direkt die Persistenz-Partition an.
#
#   sudo ./make-usb-linux.sh out/nordlicht-os-0.1.0-amd64.iso /dev/sdX [--size 16G]

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PERSIST="$ROOT/config/includes.chroot_after_packages/usr/local/sbin/nordlicht-persistenz"

ISO="${1:-}"; DEV="${2:-}"; shift 2 || true
[[ -f "$ISO" && -n "$DEV" ]] || { echo "Aufruf: sudo $0 nordlicht.iso /dev/sdX [--size 16G]"; exit 1; }
[[ $EUID -eq 0 ]] || { echo "Bitte mit sudo starten."; exit 1; }
[[ -b "$DEV" ]] || { echo "$DEV ist kein Laufwerk."; exit 1; }
[[ "$(lsblk -dno TYPE "$DEV")" == "disk" ]] || { echo "$DEV ist eine Partition – bitte das ganze Laufwerk angeben (z.B. /dev/sdb)."; exit 1; }
[[ "$(lsblk -dno RM "$DEV")" == "1" || "$(lsblk -dno TRAN "$DEV")" == "usb" ]] \
  || { echo "$DEV sieht nicht nach einem USB-Stick aus – Abbruch zur Sicherheit."; exit 1; }
if findmnt -rno SOURCE | grep -q "^$DEV"; then
  echo "Hänge Partitionen von $DEV aus …"
  for p in $(lsblk -lnpo NAME "$DEV" | tail -n +2); do umount "$p" 2>/dev/null || true; done
fi

if [[ -f "$ISO.sha256" ]]; then
  (cd "$(dirname "$ISO")" && sha256sum -c "$(basename "$ISO").sha256") || { echo "Prüfsumme falsch!"; exit 1; }
fi

lsblk -o NAME,SIZE,MODEL,TRAN "$DEV"
echo
echo "⚠️  ALLES auf $DEV wird gelöscht!"
read -rp "Zum Bestätigen 'JA' tippen: " OK
[[ "$OK" == "JA" ]] || { echo "Abgebrochen."; exit 1; }

echo "Schreibe ISO …"
dd if="$ISO" of="$DEV" bs=4M conv=fsync oflag=direct status=progress
partprobe "$DEV" 2>/dev/null || true
sleep 2

echo "Lege Persistenz an …"
bash "$PERSIST" --device "$DEV" --yes "$@"
sync

echo
echo "✅ Stick ist fertig – inklusive Persistenz. Am Mac mit gedrückter Option-Taste (⌥) starten."
