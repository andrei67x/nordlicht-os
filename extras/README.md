# Extras – Module für Nordlicht OS

Jedes Unterverzeichnis ist ein Modul. Einbinden beim Build:

    EXTRAS="flatpak office" ./build-docker.sh

Ein Modul kann enthalten (alles optional):

| Datei/Ordner     | Wirkung                                                          |
|------------------|------------------------------------------------------------------|
| `packages.list`  | Debian-Pakete, eins pro Zeile (`#` = Kommentar)                  |
| `hook.chroot`    | Shell-Skript, läuft im fertigen System während des Builds        |
| `includes/`      | Dateien, die 1:1 ins System kopiert werden (z.B. `includes/etc/…`) |
| `BESCHREIBUNG`   | Einzeiler für die Übersicht                                      |

Platzhalter in `packages.list`: `@T2_HEADERS@` → Kernel-Header passend zum T2-Kernel (für DKMS-Treiber).

## Eigenes Modul anlegen

    mkdir extras/meinmodul
    echo "vlc" > extras/meinmodul/packages.list
    EXTRAS="meinmodul" ./build-docker.sh
