#!/usr/bin/env bash
# Baut Nordlicht OS in einem Debian-Container.
# Funktioniert auf Linux und auf macOS (Docker Desktop, OrbStack, Colima).
#
#   ./build-docker.sh
#   EXTRAS="flatpak office" ./build-docker.sh
#   T2_KERNEL=mainline ./build-docker.sh
#
# Der eigentliche Build läuft in einem Docker-Volume (case-sensitiv) –
# nur das fertige ISO landet in ./out. So gibt's keine Probleme mit APFS.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODENAME="${DEBIAN_CODENAME:-trixie}"
VOLUME="${BUILD_VOLUME:-nordlicht-build}"

command -v docker >/dev/null || { echo "Docker fehlt (Docker Desktop, OrbStack oder Colima installieren)."; exit 1; }
mkdir -p "$ROOT/out"

DOCKER_TTY=()
[[ -t 1 ]] && DOCKER_TTY=(-t)

docker run --rm "${DOCKER_TTY[@]}" --privileged \
  -v "$ROOT":/src:ro \
  -v "$ROOT/out":/out \
  -v "$VOLUME":/work \
  -e EXTRAS="${EXTRAS:-}" \
  -e T2_KERNEL="${T2_KERNEL:-lts}" \
  -e DEBIAN_CODENAME="$CODENAME" \
  -e WORKDIR=/work/build \
  -e OUTDIR=/out \
  -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
  "debian:$CODENAME" \
  bash -c 'set -e
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends live-build curl ca-certificates \
      arc-theme python3 python3-pil libglib2.0-bin libglib2.0-dev-bin dpkg-dev >/dev/null
    rm -rf /work/src && mkdir -p /work/src
    tar -C /src --exclude=./out --exclude=./build -cf - . | tar -C /work/src -xf -
    /work/src/build.sh'

echo
echo "ISO liegt in: $ROOT/out"
echo "Build-Cache aufräumen: docker volume rm $VOLUME"
