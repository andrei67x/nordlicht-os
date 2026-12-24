#!/usr/bin/env bash
# Nordlicht OS – baut ein Live-ISO (Debian + XFCE + T2-Kernel) mit live-build.
#
# Läuft auf Debian 13 (oder in Docker, siehe build-docker.sh) als root.
#
# Umgebungsvariablen:
#   EXTRAS="flatpak office"   Zusatzmodule aus ./extras (Leerzeichen-getrennt)
#   T2_KERNEL=lts|mainline    T2-Kernel-Zweig (Standard: lts)
#   DEBIAN_CODENAME=trixie    Debian-Version (trixie = Debian 13)
#   WORKDIR=...               Arbeitsordner (muss case-sensitiv sein, NICHT macOS-APFS)
#   OUTDIR=...                Wohin das fertige ISO kommt (Standard: ./out)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OS_NAME="nordlicht-os"
OS_VERSION="$(cat "$ROOT/VERSION")"

DEBIAN_CODENAME="${DEBIAN_CODENAME:-trixie}"
T2_KERNEL="${T2_KERNEL:-lts}"
EXTRAS="${EXTRAS:-}"
WORKDIR="${WORKDIR:-$ROOT/build}"
OUTDIR="${OUTDIR:-$ROOT/out}"
MIRROR="${MIRROR:-http://deb.debian.org/debian/}"
T2_REPO_COMMON="https://adityagarg8.github.io/t2-ubuntu-repo"
T2_REPO_RELEASE="https://github.com/AdityaGarg8/t2-ubuntu-repo/releases/download/${DEBIAN_CODENAME}"

log()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31mFehler:\033[0m %s\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || fail "Bitte als root starten (sudo ./build.sh) – oder ./build-docker.sh nutzen."
command -v lb   >/dev/null || fail "live-build fehlt: apt install live-build"
command -v curl >/dev/null || fail "curl fehlt: apt install curl"
command -v dpkg-deb >/dev/null && [[ -d /usr/share/themes/Arc ]] && command -v glib-compile-resources >/dev/null \
  || fail "Fürs Nordlicht-Paket fehlt: apt install arc-theme python3 python3-pil libglib2.0-bin libglib2.0-dev-bin dpkg-dev"

# --- 1. T2-Kernel festlegen ---------------------------------------------------
# Datei KERNEL bestimmt den Kernel (derselbe, den "Nordlicht aktualisieren" ausliefert).
# Fehlt sie, nimmt der Build den neuesten aus dem t2linux-Repo.
case "$T2_KERNEL" in
  lts)      KMETA="linux-t2-lts" ;;
  mainline) KMETA="linux-t2" ;;
  *) fail "T2_KERNEL muss 'lts' oder 'mainline' sein" ;;
esac

log "Lese T2-Paketliste für $DEBIAN_CODENAME …"
PKGS="$(curl -fsSL "$T2_REPO_RELEASE/Packages")" || fail "T2-Repo nicht erreichbar"
KFLAVOUR="t2-${DEBIAN_CODENAME}"
KERNEL_VER=""; KERNEL_REV=1
if [[ -f "$ROOT/KERNEL" ]]; then
  read -r KERNEL_VER KERNEL_REV _ < "$ROOT/KERNEL" || true
  KERNEL_REV="${KERNEL_REV:-1}"
fi
if [[ -n "$KERNEL_VER" ]]; then
  KIMAGE="linux-image-${KERNEL_VER}-${KFLAVOUR}"
  grep -qx "Package: $KIMAGE" <<<"$PKGS" || fail "$KIMAGE (aus Datei KERNEL) gibt es im T2-Repo nicht"
else
  KDEPS="$(awk -v p="$KMETA" '
    $0=="Package: "p {f=1; next}
    f && /^Version:/ {v=$2}
    f && /^Depends:/ {d=$0}
    f && /^$/ {print v"|"d; f=0}' <<<"$PKGS" | sort -t'|' -k1,1V | tail -1)"
  [[ -n "$KDEPS" ]] || fail "Kein $KMETA im Repo gefunden"
  KIMAGE="$(grep -oE 'linux-image-[^ ,]+' <<<"$KDEPS" | head -1)"   # z.B. linux-image-6.18.67-1-t2-trixie
fi
KHEADERS="${KIMAGE/linux-image-/linux-headers-}"
KPREFIX="${KIMAGE%-"$KFLAVOUR"}"                                   # z.B. linux-image-6.18.67-1
[[ "$KPREFIX" != "$KIMAGE" ]] || fail "Unerwarteter Kernel-Paketname: $KIMAGE"
KERNEL_VER="${KPREFIX#linux-image-}"
log "Kernel: $KIMAGE"

# --- 2. Arbeitsordner + live-build-Konfiguration ---------------------------
mkdir -p "$WORKDIR" "$OUTDIR"
cd "$WORKDIR"
if [[ -d config ]]; then
  log "Räume alten Build auf (Paket-Cache bleibt erhalten) …"
  lb clean --purge >/dev/null 2>&1 || true
  rm -rf config
fi

BOOTAPPEND="boot=live components persistence persistence-encryption=none,lukslabel quiet \
locales=de_DE.UTF-8 keyboard-layouts=de keyboard-variants=mac timezone=Europe/Berlin \
hostname=nordlicht username=nordlicht user-fullname=Nordlicht \
intel_iommu=on iommu=pt pm_async=off"

log "Erzeuge live-build-Konfiguration …"
lb config \
  --mode debian \
  --distribution "$DEBIAN_CODENAME" \
  --architectures amd64 \
  --archive-areas "main contrib non-free non-free-firmware" \
  --mirror-bootstrap "$MIRROR" --mirror-chroot "$MIRROR" \
  --mirror-binary "https://deb.debian.org/debian/" \
  --mirror-binary-security "https://security.debian.org/debian-security/" \
  --debootstrap-options "--include=ca-certificates" \
  --apt-recommends false \
  --linux-packages "$KPREFIX" \
  --linux-flavours "$KFLAVOUR" \
  --firmware-chroot false \
  --firmware-binary false \
  --bootloaders "grub-efi syslinux" \
  --bootappend-live "$BOOTAPPEND" \
  --chroot-squashfs-compression-type zstd \
  --debian-installer none \
  --memtest none \
  --iso-application "Nordlicht OS" \
  --iso-publisher "Nordlicht OS" \
  --iso-volume "NORDLICHT" \
  --image-name "$OS_NAME" \
  --cache-packages true

# Eigene Konfiguration drüberlegen
cp -a "$ROOT/config/." config/

# T2-Paketquellen (während des Builds + im fertigen System)
cat > config/archives/t2.list.chroot <<EOF
deb $T2_REPO_COMMON ./
deb $T2_REPO_RELEASE ./
EOF
cp config/archives/t2.list.chroot config/archives/t2.list.binary

# Nordlicht selbst als Paket (Looks, Themes, Widgets, Kontor, Updater …).
# Dieselbe Paketquelle liefert später Updates (siehe paket/ und README → Updates).
log "Baue Paket nordlicht-desktop …"
mkdir -p config/packages.chroot
BUILD_NR="${BUILD_NR:-0}" bash "$ROOT/paket/build-deb.sh" config/packages.chroot

# Kernel-Pakete (nordlicht-kernel + passender Broadcom-wl) im chroot bauen und
# einspielen – dasselbe Skript baut sie in GitHub Actions für die Update-Paketquelle.
{
  echo '#!/bin/bash'
  echo '# Erzeugt von build.sh aus paket/kernel-pakete.sh'
  echo 'set -e'
  printf 'export NL_KERNEL=%q NL_KERNEL_REV=%q DEBIAN_CODENAME=%q\n' "$KERNEL_VER" "$KERNEL_REV" "$DEBIAN_CODENAME"
  echo "cat > /tmp/kernel-pakete.sh <<'NORDLICHT_KERNEL_SKRIPT'"
  cat "$ROOT/paket/kernel-pakete.sh"
  echo 'NORDLICHT_KERNEL_SKRIPT'
  # Quellen, die kernel-pakete.sh neben sich erwartet (applesmc_klassisch, facetimehd, T2-Schlüssel) –
  # im chroot gibt es das Repo nicht, darum als Archiv im Hook (seit 0.9.3.2 fehlten sie im ISO-Bau)
  echo "base64 -d <<'NORDLICHT_QUELLEN' | tar -xz -C /tmp"
  tar -czf - -C "$ROOT/paket" quellen/applesmc-klassisch quellen/facetimehd \
    nordlicht-desktop/usr/share/keyrings/nordlicht-t2-archive.asc | base64
  echo 'NORDLICHT_QUELLEN'
  echo 'bash /tmp/kernel-pakete.sh /tmp/nordlicht-kernel-out --installieren'
  echo 'rm -rf /tmp/kernel-pakete.sh /tmp/nordlicht-kernel-out /tmp/quellen /tmp/nordlicht-desktop'
  echo '# Der Kernel des ISOs bleibt immer installiert: Das Bootmenü des Sticks bietet ihn als Rückfall an.'
  printf 'apt-mark manual %q >/dev/null\n' "$KIMAGE"
} > config/hooks/normal/0150-nordlicht-kernel.hook.chroot
chmod 0755 config/hooks/normal/0150-nordlicht-kernel.hook.chroot

# --- 3. Extras einbinden ----------------------------------------------------
for extra in $EXTRAS; do
  dir="$ROOT/extras/$extra"
  [[ -d "$dir" ]] || fail "Extra '$extra' gibt es nicht (siehe ./extras)"
  log "Extra: $extra"
  if [[ -f "$dir/packages.list" ]]; then cp "$dir/packages.list" "config/package-lists/extra-$extra.list.chroot"; fi
  if [[ -f "$dir/hook.chroot" ]]; then install -m 0755 "$dir/hook.chroot" "config/hooks/normal/0500-extra-$extra.hook.chroot"; fi
  if [[ -d "$dir/includes" ]]; then cp -a "$dir/includes/." config/includes.chroot_after_packages/; fi
done

# Platzhalter ersetzen (z.B. passende Kernel-Header für DKMS-Extras)
{ grep -rl '@T2_HEADERS@' config/package-lists 2>/dev/null || true; } | xargs -r sed -i "s/@T2_HEADERS@/$KHEADERS/g"

# Build-Infos ins System schreiben
mkdir -p config/includes.chroot_after_packages/etc
cat > config/includes.chroot_after_packages/etc/nordlicht-release <<EOF
NAME="Nordlicht OS"
VERSION="$OS_VERSION"
DEBIAN="$DEBIAN_CODENAME"
KERNEL="$KIMAGE"
EXTRAS="$EXTRAS"
BUILD_DATE="$(date -u +%Y-%m-%d)"
EOF

# --- 4. Bauen ---------------------------------------------------------------
# xorriso ohne Apple Partition Map (sonst zeigt der Mac "EFI Boot" doppelt)
mkdir -p "$WORKDIR/.nordlicht-bin"
install -m 0755 "$ROOT/config/nordlicht-xorriso" "$WORKDIR/.nordlicht-bin/xorriso"
export PATH="$WORKDIR/.nordlicht-bin:$PATH"

log "Baue das ISO – das dauert ein Weilchen ☕"
lb build 2>&1 | tee build.log

ISO="$(ls -1 "$WORKDIR"/*.iso 2>/dev/null | head -1)"
[[ -n "$ISO" ]] || fail "Kein ISO entstanden – siehe $WORKDIR/build.log"

TARGET="$OUTDIR/${OS_NAME}-${OS_VERSION}-amd64.iso"
mv -f "$ISO" "$TARGET"
(cd "$OUTDIR" && sha256sum "$(basename "$TARGET")" > "$(basename "$TARGET").sha256")
if [[ -n "${HOST_UID:-}" ]]; then chown "${HOST_UID}:${HOST_GID:-$HOST_UID}" "$TARGET" "$TARGET.sha256"; fi

log "Fertig: $TARGET ($(du -h "$TARGET" | cut -f1))"
