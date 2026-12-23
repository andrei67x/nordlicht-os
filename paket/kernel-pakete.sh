#!/bin/bash
# kernel-pakete.sh – baut die Kernel-Pakete von Nordlicht OS:
#
#   nordlicht-kernel           Metapaket: zieht genau den T2-Kernel aus der Datei KERNEL
#                              und den dazu passenden WLAN-Treiber
#   nordlicht-wl-<kernel>      Broadcom-"wl" (MacBook Air 2013–2017, MacBook Pro 2012–2015),
#                              fertig gebaut für genau diesen Kernel – dazu der klassische
#                              applesmc (applesmc_klassisch) für Macs ohne T2 (Tastaturlicht)
#                              und facetimehd (FaceTime-Kamera 2013–2017; Firmware holt
#                              nordlicht-kamera-firmware auf dem Mac selbst bei Apple)
#
# So kommt ein neuer Kernel nur dann zu den Macs, wenn sein WLAN-Treiber mitgebaut wurde.
# Neuen Kernel ausliefern = Datei KERNEL ändern und pushen (siehe README → Updates).
#
#   paket/kernel-pakete.sh ZIELORDNER [--installieren]
#
# Läuft als root in einer Wegwerf-Umgebung mit Debian 13 (Docker-Container in GitHub
# Actions oder der live-build-chroot). Compiler und Header werden danach wieder entfernt.
# Datei KERNEL: "<T2-Kernelversion> [<Nordlicht-Revision>]", z.B. "6.18.67-1 1".
# Die Revision nur erhöhen, wenn derselbe Kernel neu ausgeliefert werden soll (z.B. wl-Fix).
# Umgebungsvariablen: NL_KERNEL / NL_KERNEL_REV (statt Datei KERNEL).
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"
ZIEL="${1:?Zielordner fehlt}"
INSTALLIEREN="${2:-}"
CODENAME="${DEBIAN_CODENAME:-trixie}"
K_DATEI="" R_DATEI=""
[[ -f "$HIER/../KERNEL" ]] && { read -r K_DATEI R_DATEI _ < "$HIER/../KERNEL" || true; }
KERNEL="${NL_KERNEL:-${K_DATEI:-}}"
REV="${NL_KERNEL_REV:-${R_DATEI:-1}}"
[[ "$REV" =~ ^[0-9]+$ ]] || { echo "Ungültige Revision: '$REV'" >&2; exit 1; }
[[ "$KERNEL" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?-[0-9]+$ ]] || { echo "Ungültige Kernel-Version: '$KERNEL'" >&2; exit 1; }
KVER="$KERNEL-t2-$CODENAME"
PVER="$KERNEL+nl$REV"
T2_KEY="${T2_KEY:-$HIER/nordlicht-desktop/usr/share/keyrings/nordlicht-t2-archive.asc}"
export DEBIAN_FRONTEND=noninteractive

[[ $EUID -eq 0 ]] || { echo "Bitte als root starten." >&2; exit 1; }
mkdir -p "$ZIEL"; ZIEL="$(cd "$ZIEL" && pwd)"
echo "==> Kernel-Pakete für $KVER (Paketversion $PVER)"

QUELLEN=/etc/apt/sources.list.d/nordlicht-kernelbau.sources
PIN=/etc/apt/preferences.d/nordlicht-kernelbau
STAGE="$(mktemp -d)"
TEMP=""
aufraeumen() {
  # shellcheck disable=SC2086
  [[ -n "$TEMP" ]] && apt-get purge -y -qq $TEMP >/dev/null 2>&1 || true
  apt-get autoremove --purge -y -qq >/dev/null 2>&1 || true
  rm -f "$QUELLEN" "$PIN" /usr/share/keyrings/nordlicht-kernelbau-t2.asc
  apt-get update -qq >/dev/null 2>&1 || true
  rm -rf "$STAGE"
}
trap aufraeumen EXIT

# --- Paketquellen: Debian forky (nur broadcom-sta, repariert für neue Kernel) + ggf. T2 ---
cat > "$QUELLEN" <<EOF
Types: deb
URIs: http://deb.debian.org/debian
Suites: forky
Components: non-free
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
EOF
printf 'Package: *\nPin: release n=forky\nPin-Priority: 100\n' > "$PIN"
apt-get update -qq
if ! apt-cache show "linux-headers-$KVER" >/dev/null 2>&1; then
  install -m 0644 "$T2_KEY" /usr/share/keyrings/nordlicht-kernelbau-t2.asc
  cat >> "$QUELLEN" <<EOF

Types: deb
URIs: https://adityagarg8.github.io/t2-ubuntu-repo https://github.com/AdityaGarg8/t2-ubuntu-repo/releases/download/$CODENAME
Suites: ./
Signed-By: /usr/share/keyrings/nordlicht-kernelbau-t2.asc
EOF
  apt-get update -qq
fi
apt-cache show "linux-headers-$KVER" >/dev/null 2>&1 \
  || { echo "linux-headers-$KVER gibt es im T2-Repo nicht (mehr)." >&2; exit 1; }

# --- wl bauen ------------------------------------------------------------------
for p in "linux-headers-$KVER" gcc make libc6-dev libelf1t64 binutils xz-utils dkms broadcom-sta-dkms; do
  dpkg -s "$p" >/dev/null 2>&1 || TEMP="$TEMP $p"
done
apt-get install -y -qq --no-install-recommends "linux-headers-$KVER" gcc make libc6-dev \
  libelf1t64 binutils xz-utils dkms broadcom-sta-dkms/forky >/dev/null
BV="$(dpkg-query -W -f='${Version}' broadcom-sta-dkms)"
BV="${BV#*:}"; BV="${BV%-*}"
dkms build -m broadcom-sta -v "$BV" -k "$KVER" >/dev/null 2>&1 || true
KO="$(find "/var/lib/dkms/broadcom-sta/$BV/$KVER" -name 'wl.ko*' 2>/dev/null | head -n1)"
if [[ -z "$KO" ]]; then
  echo "wl-Treiber ließ sich für $KVER nicht bauen:" >&2
  cat /var/lib/dkms/broadcom-sta/"$BV"/build/make.log >&2 2>/dev/null || true
  exit 1
fi
MODNAME="$(basename "$KO")"
echo "    wl $BV gebaut: $MODNAME"

# --- applesmc_klassisch bauen (Macs ohne T2: Tastaturlicht, Lüfter, Sensoren) -------
# Die T2-Fassung von applesmc nimmt auf älteren Macs Befehle an, ohne dass das Tastaturlicht
# reagiert (MacBook Air 7,2). Der unveränderte Treiber aus Linux funktioniert dort.
SMC="$STAGE/applesmc"
cp -r "$HIER/quellen/applesmc-klassisch" "$SMC"
sed -i '/^MODULE_DEVICE_TABLE(/d' "$SMC/applesmc.c"   # nie von selbst laden – nur über applesmc-laden
if ! make -s -C "/lib/modules/$KVER/build" M="$SMC" modules >"$SMC/make.log" 2>&1; then
  echo "applesmc_klassisch ließ sich für $KVER nicht bauen:" >&2
  cat "$SMC/make.log" >&2
  exit 1
fi
echo "    applesmc_klassisch gebaut (Linux v6.18)"

# --- facetimehd bauen (FaceTime-HD-Kamera, Broadcom 14e4:1570, Macs 2013–2017) ---------
FTH="$STAGE/facetimehd"
cp -r "$HIER/quellen/facetimehd" "$FTH"
if ! make -s -C "/lib/modules/$KVER/build" M="$FTH" modules >"$FTH/make.log" 2>&1; then
  echo "facetimehd ließ sich für $KVER nicht bauen:" >&2
  cat "$FTH/make.log" >&2
  exit 1
fi
echo "    facetimehd gebaut ($(sed -n 's/.*Stand \([0-9a-f]*\).*/\1/p' "$HIER/quellen/facetimehd/HERKUNFT"))"

# --- Paket nordlicht-wl-<kernel> ---------------------------------------------
W="$STAGE/wl"
install -d "$W/DEBIAN" "$W/lib/modules/$KVER/updates/nordlicht" "$W/usr/share/doc/nordlicht-wl-$KVER"
cp "$KO" "$W/lib/modules/$KVER/updates/nordlicht/"
for ko in "$SMC/applesmc_klassisch.ko" "$FTH/facetimehd.ko"; do
  install -m 0644 "$ko" "$W/lib/modules/$KVER/updates/nordlicht/"
  strip --strip-debug "$W/lib/modules/$KVER/updates/nordlicht/$(basename "$ko")"
  xz --check=crc32 --lzma2=dict=1MiB -f "$W/lib/modules/$KVER/updates/nordlicht/$(basename "$ko")"
done
if [[ "$MODNAME" == *.ko ]]; then
  # wie DKMS: Debug-Infos weg, xz-komprimiert (der T2-Kernel lädt .ko.xz)
  strip --strip-debug "$W/lib/modules/$KVER/updates/nordlicht/$MODNAME"
  xz --check=crc32 --lzma2=dict=1MiB -f "$W/lib/modules/$KVER/updates/nordlicht/$MODNAME"
  MODNAME="$MODNAME.xz"
fi
cat > "$W/usr/share/doc/nordlicht-wl-$KVER/copyright" <<EOF
Broadcom 802.11 Linux STA driver (wl), Version $BV, gebaut für $KVER.
Quelle: Debian-Paket broadcom-sta-dkms (non-free). Lizenz: Broadcom-Lizenz,
siehe /usr/share/doc/broadcom-sta-dkms/copyright im Debian-Archiv.

applesmc_klassisch: drivers/hwmon/applesmc.c aus Linux v6.18, unverändert
(GPL-2.0-only; Copyright (C) 2007 Nicolas Boichat, (C) 2010 Henrik Rydberg u.a.).
Quelle: https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git

facetimehd: https://github.com/patjak/facetimehd (GPL-2.0), unverändert gebaut.
Die Kamera-Firmware ist NICHT enthalten (Apple erlaubt keine Weitergabe) – sie lädt
nordlicht-kamera-firmware auf dem Mac selbst bei Apple.
EOF
for s in postinst postrm; do
  printf '#!/bin/sh\nset -e\n[ -d /lib/modules/%s ] && depmod -a %s || true\nexit 0\n' "$KVER" "$KVER" > "$W/DEBIAN/$s"
  chmod 0755 "$W/DEBIAN/$s"
done
cat > "$W/DEBIAN/control" <<EOF
Package: nordlicht-wl-$KVER
Version: $PVER
Architecture: amd64
Maintainer: Nordlicht OS <noreply@users.noreply.github.com>
Section: non-free/kernel
Priority: optional
Depends: linux-image-$KVER
Installed-Size: $(du -sk --exclude=DEBIAN "$W" | cut -f1)
Description: Treiber für ältere Macs (wl, applesmc) zum Nordlicht-Kernel $KVER
 Fertig gebautes wl-Modul (broadcom-sta $BV) für ältere Intel-Macs mit
 Broadcom-WLAN. T2-Macs nutzen brcmfmac und brauchen es nicht.
 Dazu applesmc_klassisch: Tastaturlicht, Lüfter und Sensoren auf Macs ohne T2,
 und facetimehd für die FaceTime-HD-Kamera (Firmware: nordlicht-kamera-firmware).
EOF

# --- Metapaket nordlicht-kernel ----------------------------------------------
M="$STAGE/meta"
install -d "$M/DEBIAN" "$M/etc/modprobe.d" "$M/usr/share/doc/nordlicht-kernel" "$M/usr/lib/nordlicht"
# Macs ohne T2: „modprobe applesmc“ lädt den klassischen Treiber (Tastaturlicht), T2-Macs den eigenen
cat > "$M/etc/modprobe.d/nordlicht-applesmc.conf" <<'EOF'
# Nordlicht OS: welcher applesmc? Entscheidet /usr/lib/nordlicht/applesmc-laden
# (Macs ohne T2: applesmc_klassisch – mit der T2-Fassung bliebe das Tastaturlicht dunkel)
install applesmc /usr/lib/nordlicht/applesmc-laden $CMDLINE_OPTS
# FaceTime-HD-Kamera: bdc_pci (USB-Gerätecontroller) greift sonst dieselbe Broadcom-Kennung
blacklist bdc_pci
EOF
cat > "$M/usr/lib/nordlicht/applesmc-laden" <<'EOF'
#!/bin/sh
# Lädt den passenden applesmc (aufgerufen von modprobe, siehe /etc/modprobe.d/nordlicht-applesmc.conf)
t2=0
for d in /sys/bus/pci/devices/*; do
  [ "$(cat "$d/vendor" 2>/dev/null)" = 0x106b ] && [ "$(cat "$d/device" 2>/dev/null)" = 0x1801 ] && t2=1
done
if [ "$t2" = 0 ] && modinfo -k "$(uname -r)" applesmc_klassisch >/dev/null 2>&1; then
  exec /sbin/modprobe applesmc_klassisch "$@"
fi
exec /sbin/modprobe --ignore-install applesmc "$@"
EOF
chmod 0755 "$M/usr/lib/nordlicht/applesmc-laden"
if [[ -f /etc/modprobe.d/broadcom-sta-dkms.conf ]]; then
  cp /etc/modprobe.d/broadcom-sta-dkms.conf "$M/etc/modprobe.d/nordlicht-broadcom-wl.conf"
else
  printf 'blacklist b43\nblacklist b43legacy\nblacklist ssb\nblacklist bcm43xx\nblacklist brcm80211\nblacklist brcmsmac\nblacklist bcma\n' \
    > "$M/etc/modprobe.d/nordlicht-broadcom-wl.conf"
fi
printf '/etc/modprobe.d/nordlicht-broadcom-wl.conf\n/etc/modprobe.d/nordlicht-applesmc.conf\n' > "$M/DEBIAN/conffiles"
cat > "$M/usr/share/doc/nordlicht-kernel/copyright" <<'EOF'
Nordlicht OS – nordlicht-kernel (Metapaket), MIT-Lizenz.
Der Kernel selbst stammt von t2linux (GPL-2.0): https://t2linux.org
EOF
cat > "$M/DEBIAN/control" <<EOF
Package: nordlicht-kernel
Version: $PVER
Architecture: amd64
Maintainer: Nordlicht OS <noreply@users.noreply.github.com>
Section: kernel
Priority: optional
Depends: linux-image-$KVER, nordlicht-wl-$KVER (= $PVER)
Installed-Size: $(du -sk --exclude=DEBIAN "$M" | cut -f1)
Description: Kernel von Nordlicht OS (T2-Kernel $KERNEL mit WLAN-Treiber)
 Zieht den von Nordlicht freigegebenen T2-Kernel und den passend gebauten
 Broadcom-Treiber. Neue Kernel kommen über "Nordlicht aktualisieren".
EOF

for d in "$W" "$M"; do
  find "$d" -type d -exec chmod 0755 {} +
  find "$d" -type f ! -path '*/DEBIAN/post*' ! -name applesmc-laden -exec chmod 0644 {} +
done
dpkg-deb --root-owner-group -Zxz --build "$W" "$ZIEL/nordlicht-wl-${KVER}_${PVER}_amd64.deb" >/dev/null
dpkg-deb --root-owner-group -Zxz --build "$M" "$ZIEL/nordlicht-kernel_${PVER}_amd64.deb" >/dev/null
echo "    $(cd "$ZIEL" && ls nordlicht-wl-"$KVER"_*.deb nordlicht-kernel_*.deb | tr '\n' ' ')"

if [[ "$INSTALLIEREN" == --installieren ]]; then
  cp "$ZIEL"/nordlicht-wl-"${KVER}"_"${PVER}"_amd64.deb "$ZIEL"/nordlicht-kernel_"${PVER}"_amd64.deb "$STAGE/"
  # Erst Build-Werkzeuge loswerden, dann die fertigen Pakete einspielen
  trap - EXIT
  # shellcheck disable=SC2086
  [[ -n "$TEMP" ]] && apt-get purge -y -qq $TEMP >/dev/null
  apt-get autoremove --purge -y -qq >/dev/null
  rm -f "$QUELLEN" "$PIN" /usr/share/keyrings/nordlicht-kernelbau-t2.asc /etc/modprobe.d/broadcom-sta-dkms.conf
  apt-get update -qq >/dev/null 2>&1 || true
  dpkg -i "$STAGE"/nordlicht-wl-*.deb "$STAGE"/nordlicht-kernel_*.deb
  rm -rf "$STAGE"
  echo "    installiert: nordlicht-kernel $PVER"
fi
