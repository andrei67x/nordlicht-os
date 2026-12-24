#!/bin/bash
# build-deb.sh – baut das Paket nordlicht-desktop (alles, was Nordlicht OS ausmacht:
# Looks, Themes, Widgets, Kontor, Willkommen, Updater …) als .deb.
#
#   paket/build-deb.sh [ZIELORDNER]          Standard: ./out
#   BUILD_NR=42 paket/build-deb.sh           Paketversion = VERSION-BUILD_NR
#
# Braucht (Debian 13): arc-theme python3 python3-pil libglib2.0-bin libglib2.0-dev-bin dpkg-dev
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HIER")"
ZIEL="${1:-$ROOT/out}"
NR="${BUILD_NR:-0}"
VERSION="$(tr -d '[:space:]' < "$ROOT/VERSION")-$NR"
PAKET=nordlicht-desktop

for t in python3 dpkg-deb glib-compile-resources gresource; do
  command -v "$t" >/dev/null || { echo "Fehlt: $t (siehe Kopf von build-deb.sh)" >&2; exit 1; }
done
[[ -d /usr/share/themes/Arc ]] || { echo "Fehlt: arc-theme" >&2; exit 1; }

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp -a "$HIER/$PAKET/." "$STAGE/"

echo "==> Themes Kai & Seezeichen (aus Arc umgefärbt)"
python3 -I "$STAGE/usr/local/lib/nordlicht/themes/theme-gen.py" \
  "$STAGE"/usr/share/nordlicht/themes/*/preset.json --dest "$STAGE/usr/share/themes"

echo "==> Designsprachen Kai & Seezeichen (GTK, Fensterleisten, Dock, Mitteilungen)"
python3 -I "$STAGE/usr/local/lib/nordlicht/design/sprachen-gen.py" "$STAGE/usr/share/themes" \
  --rollen "$STAGE/usr/share/nordlicht/designsprache/rollen.json" --plank "$STAGE/usr/share/plank/themes"

echo "==> Icon-Packs Kai & Seezeichen (Tag & Nacht, je Look)"
python3 -I "$STAGE/usr/local/lib/nordlicht/design/icon-pakete.py" "$STAGE/usr/share/icons" \
  --rollen "$STAGE/usr/share/nordlicht/designsprache/rollen.json" \
  --logo "$STAGE/usr/share/icons/hicolor/scalable/apps/nordlicht.svg"

echo "==> Paketquelle"
if [[ -f "$HIER/paketquelle.conf" && -f "$HIER/nordlicht-archive-keyring.asc" ]]; then
  # shellcheck disable=SC1091
  . "$HIER/paketquelle.conf"
  install -Dm644 "$HIER/nordlicht-archive-keyring.asc" "$STAGE/usr/share/keyrings/nordlicht-archive-keyring.asc"
  # Nur als Vorlage – eingetragen wird die Quelle beim Systemstart (nordlicht-paketquelle.service)
  # bzw. vom Updater. So stört sie keinen ISO-Build, solange die Quelle noch nicht online ist.
  mkdir -p "$STAGE/usr/share/nordlicht/apt"
  cat > "$STAGE/usr/share/nordlicht/apt/nordlicht.sources" <<EOF
# Nordlicht OS – Updates für Looks, Widgets, Kontor & Co. (Paket nordlicht-desktop)
Types: deb
URIs: $URL
Suites: ${SUITE:-stable}
Components: ${KOMPONENTE:-main}
Signed-By: /usr/share/keyrings/nordlicht-archive-keyring.asc
EOF
  echo "    $URL"
else
  echo "    (keine paketquelle.conf – Paket ohne Update-Quelle)"
fi

# Dienst, der die Quelle einträgt (fehlt sie, z.B. frisch vom ISO)
mkdir -p "$STAGE/usr/lib/systemd/system" "$STAGE/etc/systemd/system/multi-user.target.wants"
cat > "$STAGE/usr/lib/systemd/system/nordlicht-paketquelle.service" <<'EOF'
[Unit]
Description=Nordlicht OS: Update-Paketquelle eintragen
ConditionPathExists=/usr/share/nordlicht/apt/nordlicht.sources
ConditionPathExists=!/etc/apt/sources.list.d/nordlicht.sources

[Service]
Type=oneshot
ExecStart=/usr/bin/install -m 0644 /usr/share/nordlicht/apt/nordlicht.sources /etc/apt/sources.list.d/nordlicht.sources

[Install]
WantedBy=multi-user.target
EOF
ln -sf /usr/lib/systemd/system/nordlicht-paketquelle.service \
  "$STAGE/etc/systemd/system/multi-user.target.wants/nordlicht-paketquelle.service"

# Sicherheits-Grundeinstellungen bei jedem Start (T2-Quelle, HTTPS, ntfs-3g, Bluetooth)
cat > "$STAGE/usr/lib/systemd/system/nordlicht-haerten.service" <<'EOF'
[Unit]
Description=Nordlicht OS: Sicherheits-Grundeinstellungen
Before=apt-daily.service apt-daily-upgrade.service bluetooth.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/nordlicht-haerten

[Install]
WantedBy=multi-user.target
EOF
ln -sf /usr/lib/systemd/system/nordlicht-haerten.service \
  "$STAGE/etc/systemd/system/multi-user.target.wants/nordlicht-haerten.service"

# Firewall: eingehend zu, ausgehend offen (Regeln: /usr/share/nordlicht/firewall.nft)
mkdir -p "$STAGE/etc/nordlicht/firewall.d" "$STAGE/etc/systemd/system/sysinit.target.wants"
cat > "$STAGE/etc/nordlicht/firewall.d/LIESMICH.txt" <<'EOF'
Eigene Firewall-Freigaben als *.nft-Dateien hier ablegen, z.B. ssh.nft:
  add rule inet nordlicht_firewall eingang tcp dport 22 accept
Danach: sudo systemctl restart nordlicht-firewall
LocalSend/Syncthing-Freigaben fürs Heimnetz setzt nordlicht-heimnetz (nicht hier eintragen).
Firewall ganz aus (nicht empfohlen): sudo systemctl disable --now nordlicht-firewall
EOF
cat > "$STAGE/usr/lib/systemd/system/nordlicht-firewall.service" <<'EOF'
[Unit]
Description=Nordlicht OS: Firewall (eingehend zu)
DefaultDependencies=no
Before=network-pre.target shutdown.target
Wants=network-pre.target
Conflicts=shutdown.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /usr/share/nordlicht/firewall.nft
ExecStartPost=-/usr/local/sbin/nordlicht-heimnetz-root aktualisieren
ExecReload=/usr/sbin/nft -f /usr/share/nordlicht/firewall.nft
ExecReload=-/usr/local/sbin/nordlicht-heimnetz-root aktualisieren
ExecStop=/usr/sbin/nft delete table inet nordlicht_firewall

[Install]
WantedBy=sysinit.target
EOF
ln -sf /usr/lib/systemd/system/nordlicht-firewall.service \
  "$STAGE/etc/systemd/system/sysinit.target.wants/nordlicht-firewall.service"

# Stick: Boot-Partition (NLBOOT) nach jedem Start bestätigen & abgleichen, und bei jeder
# Kernel-/initramfs-Änderung neu befüllen (siehe nordlicht-bootpartition)
mkdir -p "$STAGE/etc/systemd/system/timers.target.wants"
cat > "$STAGE/usr/lib/systemd/system/nordlicht-bootpartition.service" <<'EOF'
[Unit]
Description=Nordlicht OS: Boot-Partition des Sticks bestätigen und abgleichen
ConditionPathIsDirectory=/run/live/medium
After=graphical.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/nordlicht-bootpartition --bestaetigen --sync --leise
EOF
cat > "$STAGE/usr/lib/systemd/system/nordlicht-bootpartition.timer" <<'EOF'
[Unit]
Description=Nordlicht OS: Boot-Partition nach dem Start prüfen
ConditionPathIsDirectory=/run/live/medium

[Timer]
OnBootSec=90s
AccuracySec=10s

[Install]
WantedBy=timers.target
EOF
ln -sf /usr/lib/systemd/system/nordlicht-bootpartition.timer \
  "$STAGE/etc/systemd/system/timers.target.wants/nordlicht-bootpartition.timer"
# Update-Modus (0.9.3.1): systemd startet system-update.target, wenn /system-update existiert –
# dann installiert nordlicht-update-modus das vorbereitete Update, bevor der Desktop lädt
mkdir -p "$STAGE/usr/lib/systemd/system/system-update.target.wants"
cat > "$STAGE/usr/lib/systemd/system/nordlicht-update-modus.service" <<'EOF'
[Unit]
Description=Nordlicht OS: Updates installieren (Update-Modus)
DefaultDependencies=no
Requires=sysinit.target
After=sysinit.target local-fs.target systemd-journald.socket systemd-udev-trigger.service
Before=shutdown.target system-update.target
ConditionPathIsSymbolicLink=/system-update

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/nordlicht-update-modus
TimeoutStartSec=infinity
FailureAction=reboot
EOF
ln -sf ../nordlicht-update-modus.service \
  "$STAGE/usr/lib/systemd/system/system-update.target.wants/nordlicht-update-modus.service"

for d in kernel/postinst.d kernel/postrm.d initramfs/post-update.d; do
  mkdir -p "$STAGE/etc/$d"
  cat > "$STAGE/etc/$d/zz-nordlicht-boot" <<'EOF'
#!/bin/sh
# Nordlicht: neue Kernel auf die Boot-Partition des Sticks legen (ohne Stick: nichts)
[ -x /usr/local/sbin/nordlicht-bootpartition ] || exit 0
/usr/local/sbin/nordlicht-bootpartition --sync --leise || true
exit 0
EOF
  chmod 0755 "$STAGE/etc/$d/zz-nordlicht-boot"
done

# Aufräumen & Rechte
find "$STAGE" -name '__pycache__' -prune -exec rm -rf {} +
find "$STAGE" -type d -exec chmod 0755 {} +
find "$STAGE" -type f -exec chmod 0644 {} +
# Hilfsskripte mit #! ausführbar machen – eine feste Liste vergisst neue (0.9.3.5: luefter-pruefen fehlte)
# (if statt „&&“: sonst endet die Schleife mit Status 1, wenn die letzte Datei kein Skript ist, und
#  „set -e“ bricht den Bau still ab – so im ISO-Bau zu 0.9.4 passiert)
while read -r f; do
  if [ "$(head -c 2 "$f")" = '#!' ]; then chmod 0755 "$f"; fi
done < <(find "$STAGE/usr/local/lib/nordlicht" -type f -size -2M)
chmod 0755 "$STAGE"/usr/local/bin/* "$STAGE"/usr/local/sbin/* "$STAGE"/etc/kernel/*/zz-nordlicht-boot "$STAGE"/etc/initramfs/post-update.d/zz-nordlicht-boot \
  "$STAGE"/usr/local/lib/nordlicht/gsk-renderer "$STAGE"/usr/local/lib/nordlicht/design/*.py \
  "$STAGE"/usr/local/lib/nordlicht/themes/* "$STAGE"/usr/local/lib/nordlicht/widgets/daten.py \
  "$STAGE"/etc/NetworkManager/dispatcher.d/50-nordlicht-heimnetz "$STAGE"/usr/local/lib/nordlicht/panel-neustart "$STAGE"/usr/local/lib/nordlicht/sitzung-pruefen "$STAGE"/usr/local/lib/nordlicht/claude-starter "$STAGE"/usr/local/lib/nordlicht/originale-verknuepfen "$STAGE"/usr/local/lib/nordlicht/update-bildschirm "$STAGE"/usr/local/lib/nordlicht/umgebung-weitergeben "$STAGE"/usr/local/lib/nordlicht/dock-starten \
  "$STAGE"/usr/share/initramfs-tools/hooks/* "$STAGE"/usr/share/initramfs-tools/scripts/init-premount/*

# Lizenzhinweise
mkdir -p "$STAGE/usr/share/doc/$PAKET"
cat > "$STAGE/usr/share/doc/$PAKET/copyright" <<'EOF'
Nordlicht OS – nordlicht-desktop

Die Themes Nordlicht-* werden aus arc-theme (GPL-3.0-or-later,
https://github.com/jnsh/arc-theme) erzeugt und stehen daher ebenfalls unter GPL-3.0.
Schrift Rubik (/usr/share/fonts/truetype/rubik): SIL Open Font License 1.1,
Copyright 2015 The Rubik Project Authors – siehe /usr/share/doc/fonts-rubik/OFL.txt.
Wetterdaten: Open-Meteo.com (CC BY 4.0) bzw. MET Norway (CC BY 4.0).
Pegeldaten: Wasserstraßen- und Schifffahrtsverwaltung des Bundes, PEGELONLINE (DL-DE->Zero-2.0).
EOF

echo "==> Steuerdateien"
mkdir -p "$STAGE/DEBIAN"
( cd "$STAGE" && find etc -type f 2>/dev/null | sed 's|^|/|' ) > "$STAGE/DEBIAN/conffiles"
[[ -s "$STAGE/DEBIAN/conffiles" ]] || rm -f "$STAGE/DEBIAN/conffiles"
GROESSE="$(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PAKET
Version: $VERSION
Architecture: all
Maintainer: Nordlicht OS <andrei67x@users.noreply.github.com>
Section: x11
Priority: optional
Installed-Size: $GROESSE
Depends: bash, python3, yad, xfconf, x11-xserver-utils, fontconfig, plank, arc-theme, papirus-icon-theme, fonts-inter, xfce4-weather-plugin, xfce4-systemload-plugin, x11-utils, dconf-cli, nftables, mate-polkit, python3-gi, gir1.2-gtk-3.0, xinput, x11-xkb-utils, python3-gi-cairo, gir1.2-pango-1.0, gnome-keyring, libpam-gnome-keyring, seahorse, libsecret-tools, ffmpeg, xclip, gir1.2-wnck-3.0, dpkg-repack, xserver-xorg-core, wireless-regdb, gir1.2-gstreamer-1.0, gir1.2-gst-plugins-base-1.0, gstreamer1.0-plugins-base, gstreamer1.0-plugins-good, gstreamer1.0-gtk3, curl, xz-utils, cpio, mbpfan, gir1.2-gtksource-4
Recommends: network-manager, libnotify-bin, flatpak, spice-vdagent
Homepage: https://github.com/andrei67x/nordlicht-os
Description: Nordlicht OS – Desktop, Looks, Widgets und Werkzeuge
 Alles, was Nordlicht OS ausmacht: die Designsprachen Kai und Seezeichen,
 Widget-Seitenleiste (Uhr, Wetter, Kalender, Tide St. Pauli),
 Kontor (App-Auswahl), Willkommen-Fenster und der Updater.
EOF
cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
  for t in /usr/share/icons/hicolor /usr/share/icons/Nordlicht /usr/share/icons/Nordlicht-*; do
    case "$t" in */Nordlicht-Originale) continue ;; esac   # zeigt live auf hicolor – kein Cache
    [ -d "$t" ] && gtk-update-icon-cache -f -q "$t" 2>/dev/null || true
  done
  # Original-Icons von Flatpak-Apps vor Papirus (siehe icon-pakete.py)
  /usr/local/lib/nordlicht/originale-verknuepfen /var/lib/flatpak/exports/share/icons || true
  update-desktop-database -q /usr/share/applications 2>/dev/null || true
  fc-cache -s >/dev/null 2>&1 || true
  # /etc/nordlicht-release: VERSION folgt dem installierten Paket, der ISO-Stand bleibt als ISO_VERSION
  R=/etc/nordlicht-release
  V="$(dpkg-query -W -f='${Version}' nordlicht-desktop 2>/dev/null | sed 's/-.*//')"
  if [ -f "$R" ] && [ -n "$V" ]; then
    grep -q '^ISO_VERSION=' "$R" || sed -n 's/^VERSION=/ISO_VERSION=/p' "$R" >> "$R"
    sed -i "s/^VERSION=.*/VERSION=$V/" "$R"
  fi
  # Im laufenden System sofort wirksam (beim ISO-Bau gibt es kein laufendes systemd)
  if [ -d /run/systemd/system ]; then
    systemctl daemon-reload || true
    # neu laden, nicht nur starten – sonst gälten neue Regeln erst nach dem Neustart
    systemctl reload-or-restart nordlicht-firewall.service >/dev/null 2>&1 || true
    /usr/local/sbin/nordlicht-haerten >/dev/null 2>&1 || true
    # 0.8.6.1: Kernel-Härtung sofort setzen (sonst erst beim nächsten Start)
    sysctl -e -q -p /etc/sysctl.d/90-nordlicht.conf >/dev/null 2>&1 || true
    nmcli general reload conf >/dev/null 2>&1 || true
    # 0.9.4: Auf einem fest installierten System den Starter „Auf die Mac-SSD installieren“ ausblenden
    # (nur im laufenden System, nicht beim ISO-Bau – und nie auf dem Stick)
    if [ ! -d /run/live/medium ] && [ ! -e /usr/local/share/applications/nordlicht-installieren.desktop ]; then
      mkdir -p /usr/local/share/applications
      printf '[Desktop Entry]\nType=Application\nName=Auf die Mac-SSD installieren\nHidden=true\n' \
        > /usr/local/share/applications/nordlicht-installieren.desktop
    fi
    # 0.9.4: Startbild auch für schon installierte Macs (der Installer setzt es erst ab 0.9.4)
    if [ ! -d /run/live/medium ] && [ -f /etc/default/grub ] && ! grep -q '^GRUB_BACKGROUND=' /etc/default/grub \
       && [ -f /usr/share/backgrounds/nordlicht/grub.png ] && command -v update-grub >/dev/null; then
      echo 'GRUB_BACKGROUND="/usr/share/backgrounds/nordlicht/grub.png"' >> /etc/default/grub
      update-grub >/dev/null 2>&1 || true
    fi
    # 0.9.3.4: Lüfterregelung (mbpfan) – die Bedingung entscheidet, ob sie auf diesem Mac läuft
    systemctl restart mbpfan.service >/dev/null 2>&1 || true
    # 0.8.5.5/0.8.5.9: T2-Tastatur und Grafiktreiber im initramfs – einmalig neu bauen
    # (auf dem Stick legt der Hook zz-nordlicht-boot es danach auf die Boot-Partition)
    if [ -n "$2" ] && dpkg --compare-versions "$2" lt 0.8.5.9 && command -v update-initramfs >/dev/null; then
      echo "Nordlicht: Startdateien (initramfs) werden neu erzeugt …"
      update-initramfs -u -k all >/dev/null 2>&1 || echo "Nordlicht: initramfs konnte nicht neu erzeugt werden." >&2
    fi
  fi
  # Anmeldebildschirm: kein Rechnername oben links, kein „de_DE.utf8“ (Sprache gilt pro Konto)
  # (nur wenn die Zeile noch der alten Vorgabe entspricht – eigene Änderungen bleiben)
  G=/etc/lightdm/lightdm-gtk-greeter.conf
  # 0.9.0: Anmeldebildschirm in Kai (dunkel), falls noch der frühere Hanse-Look eingetragen ist
  if [ -f "$G" ]; then
    sed -i 's|^background=/usr/share/backgrounds/nordlicht/elbnacht.jpg$|background=/usr/share/backgrounds/nordlicht/kai-dunkel.jpg|;
            s|^theme-name=Nordlicht-Hanse-Dunkel$|theme-name=Nordlicht-Kai-Dunkel|;
            s|^icon-theme-name=Nordlicht-Hanse-Dunkel$|icon-theme-name=Nordlicht-Kai-Dunkel|;
            s|^font-name=Inter 11$|font-name=IBM Plex Sans 11|' "$G"
  fi
  if [ -f "$G" ] && grep -qx 'indicators=~host;~spacer;~clock;~spacer;~session;~language;~a11y;~power' "$G"; then
    sed -i 's/^indicators=.*/indicators=~spacer;~clock;~spacer;~a11y;~power/' "$G"
  fi
fi
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postinst"

mkdir -p "$ZIEL"
DEB="$ZIEL/${PAKET}_${VERSION}_all.deb"
dpkg-deb --root-owner-group -Zxz --build "$STAGE" "$DEB" >/dev/null
echo "==> $DEB ($(du -h "$DEB" | cut -f1))"
