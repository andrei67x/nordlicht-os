#!/bin/bash
# repo-bauen.sh – baut aus .deb-Dateien eine signierte apt-Paketquelle.
#
#   paket/repo-bauen.sh ZIELORDNER PAKET.deb [PAKET.deb …]
#
# Der private Schlüssel muss im GnuPG-Schlüsselbund liegen (in GitHub Actions
# aus dem Secret NORDLICHT_GPG_KEY importiert). Signiert wird mit dem Schlüssel
# aus paketquelle.conf (FINGERPRINT) – passt er nicht, bricht das Skript ab.
#
# Ergebnis (für GitHub Pages):
#   ZIEL/index.html, ZIEL/nordlicht-archive-keyring.asc
#   ZIEL/apt/dists/stable/{Release,InRelease,Release.gpg,main/binary-amd64/Packages{,.gz}}
#   ZIEL/apt/pool/main/*.deb
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"
ZIEL="${1:?Zielordner fehlt}"; shift
(( $# )) || { echo "Keine .deb-Dateien angegeben" >&2; exit 1; }
# shellcheck disable=SC1091
. "$HIER/paketquelle.conf"
FPR="${NORDLICHT_GPG_FPR:-$FINGERPRINT}"
SUITE="${SUITE:-stable}"; KOMPONENTE="${KOMPONENTE:-main}"

if ! gpg --batch --list-secret-keys "$FPR" >/dev/null 2>&1; then
  echo "Privater Schlüssel $FPR nicht gefunden – Secret NORDLICHT_GPG_KEY prüfen." >&2
  exit 1
fi

APT="$ZIEL/apt"
mkdir -p "$APT/pool/$KOMPONENTE" "$APT/dists/$SUITE/$KOMPONENTE/binary-amd64"
cp "$@" "$APT/pool/$KOMPONENTE/"

cd "$APT"
apt-ftparchive packages "pool" > "dists/$SUITE/$KOMPONENTE/binary-amd64/Packages"
gzip -9 -k -f "dists/$SUITE/$KOMPONENTE/binary-amd64/Packages"
apt-ftparchive \
  -o APT::FTPArchive::Release::Origin="Nordlicht OS" \
  -o APT::FTPArchive::Release::Label="Nordlicht OS" \
  -o APT::FTPArchive::Release::Suite="$SUITE" \
  -o APT::FTPArchive::Release::Codename="$SUITE" \
  -o APT::FTPArchive::Release::Architectures="amd64" \
  -o APT::FTPArchive::Release::Components="$KOMPONENTE" \
  -o APT::FTPArchive::Release::Description="Updates für Nordlicht OS" \
  release "dists/$SUITE" > "dists/$SUITE/Release"
gpg --batch --yes --digest-algo SHA512 --local-user "$FPR" --clearsign -o "dists/$SUITE/InRelease" "dists/$SUITE/Release"
gpg --batch --yes --digest-algo SHA512 --local-user "$FPR" -abs -o "dists/$SUITE/Release.gpg" "dists/$SUITE/Release"
cd - >/dev/null

cp "$HIER/nordlicht-archive-keyring.asc" "$ZIEL/nordlicht-archive-keyring.asc"
VERS="$(dpkg-deb -f "$1" Version)"
cat > "$ZIEL/index.html" <<EOF
<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nordlicht OS – Paketquelle</title>
<style>body{font:16px/1.55 system-ui,sans-serif;max-width:42rem;margin:3rem auto;padding:0 1rem;color:#122b45}
code,pre{background:#eef1f3;border-radius:6px;padding:.1rem .35rem}pre{padding:.8rem;overflow:auto}h1{font-size:1.6rem}</style></head>
<body><h1>⚓ Nordlicht OS – Paketquelle</h1>
<p>Updates für Looks, Widgets, Kontor &amp; Co. Aktuelle Version: <b>nordlicht-desktop $VERS</b>.</p>
<p>Nordlicht OS ab 0.6.0 hat diese Quelle schon eingetragen. Aktualisieren:
Startmenü → <i>Nordlicht aktualisieren</i> oder</p>
<pre>sudo apt update &amp;&amp; sudo apt full-upgrade</pre>
<p>Signaturschlüssel: <a href="nordlicht-archive-keyring.asc">nordlicht-archive-keyring.asc</a><br>
Fingerprint: <code>$FPR</code></p>
</body></html>
EOF
echo "==> Paketquelle in $ZIEL (nordlicht-desktop $VERS)"
