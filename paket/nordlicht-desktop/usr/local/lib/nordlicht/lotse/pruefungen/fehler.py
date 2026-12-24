"""Fehler – Protokolle, Abstürze, kaputte Dienste, Skripte und Starter."""
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

from kern import Fund, pruefung

# Programme, die zu Nordlicht gehören oder die Oberfläche tragen – deren Fehler wiegen schwerer.
# Geprüft wird der Programmname (SYSLOG_IDENTIFIER), nie die ganze Zeile: sonst passt z.B. der
# Rechnername „nordlicht-mac“ immer.
NORDLICHT = re.compile(r"^(nordlicht.*|plank|xfwm4|xfce4-panel|xfdesktop|xfce4-session|thunar|lightdm-gtk-greeter|"
                       r"Xorg|nordlicht-widgets|nordlicht-apps)$", re.I)

# Bekannte, harmlose Meldungen: (Programm-Muster, Text-Muster, Erklärung). Sie werden nicht versteckt,
# sondern als ein gemeinsamer Hinweis gezeigt – so bleibt der Bericht ehrlich, aber ruhig.
BEKANNT = [
    (r"kernel", r"Driver 'pcspkr' is already registered",
     "PC-Lautsprecher doppelt angemeldet (pcspkr/snd-pcsp) – ohne Folgen."),
    (r"kernel", r"wl_notify_scan_status|wl_cfg80211|ERROR @wl_",
     "Broadcom-WLAN-Treiber (wl) meldet Abbrüche bei der Netzsuche – normal, das WLAN läuft."),
    (r"kernel", r"ACPI (BIOS )?Error|ACPI Error|AE_NOT_FOUND|ucsi|firmware.*(failed|direct-loading)|"
                r"Bluetooth: hci\d|applesmc|thunderbolt.*(timeout|failed)",
     "Mac-Firmware/ACPI-Eigenheiten beim Start – bekannt bei Macs unter Linux, ohne Folgen."),
    (r"lightdm", r"pam_systemd.*Failed to release session",
     "Anmeldebildschirm räumt seine Sitzung auf, nachdem sie schon weg ist – ohne Folgen."),
    (r"obexd", r"evolution|Unable to acquire registry",
     "Bluetooth-Dateiübertragung sucht ein Adressbuch (Evolution), das nicht installiert ist – ohne Folgen."),
    (r"systemd-udevd", r"alsa-?restore\.rules.*has no matching label",
     "Fehler in einer Debian-Regeldatei von ALSA (Ton) – wird ignoriert, Ton funktioniert."),
    (r"wpa_supplicant", r"bgscan simple: Failed to enable signal strength monitoring",
     "Der WLAN-Treiber kann keine Signalstärke im Hintergrund melden – nur etwas seltenerer Netzwechsel."),
    (r"sudo", r"a password is required.*COMMAND=/usr/bin/true",
     "Ein Programm (z.B. Updates oder der Lotse) hat nur nachgesehen, ob sudo ein Passwort braucht."),
    (r"lightdm|login|xfce4-session", r"gkr-pam: unable to locate daemon control file",
     "Der Schlüsselbund wird beim Anmelden gesucht, bevor er läuft – er startet danach normal."),
    (r"gkr-pam|pam_systemd_home|at-spi|dbus-daemon|pulseaudio|pipewire", r".",
     "Übliche Startmeldungen von Schlüsselbund, Barrierefreiheit, D-Bus oder Ton – ohne Folgen."),
    (r"bluetoothd", r"Failed to set mode|sap-server|profiles/",
     "Bluetooth-Dienst meldet nicht unterstützte Profile – ohne Folgen."),
]


def einheit_protokoll(ktx, einheit):
    """Die letzten eigenen Zeilen eines Dienstes (erst Sitzung, dann System) – ohne systemds Start/Stopp-Meldungen."""
    for art in (["--user"], []):
        _, aus = ktx.lauf("journalctl", *art, "-b", "-u", einheit if "." in einheit else einheit + ".service",
                          "-n", "40", "-o", "cat", "--no-pager", timeout=10)
        zeilen = [z for z in aus.splitlines() if z.strip() and not z.startswith(("Starting ", "Started ", "Stopped ",
                  "Failed to start ", "Stopping ", "-- ")) and "Main process exited" not in z
                  and "Failed with result" not in z and "Scheduled restart job" not in z]
        if zeilen:
            return "\n".join(z[:200] for z in zeilen[-8:])
    return ""


def bekannt(ident, text):
    for prog, muster, erklaerung in BEKANNT:
        if re.search(prog, ident or "", re.I) and re.search(muster, text or "", re.I):
            return erklaerung   # None = Sonderfall, normal weiter bewerten
    return None


def kamera_firmware_da():
    return any(Path(d, "facetimehd/firmware.bin").exists() for d in ("/lib/firmware", "/usr/lib/firmware"))


def einheit_aus(text):
    m = re.search(r"Failed to start ([\w@.\-]+?)\.service|Failed to start ([\w@.\-]+)", text or "")
    return (m.group(1) or m.group(2)) if m else None


def normalisieren(z):
    """Zahlen, Adressen und IDs ausblenden, damit gleiche Meldungen zusammenfallen."""
    z = re.sub(r"\[\d+\]", "", z)
    z = re.sub(r"0x[0-9a-f]+|\b\d+(\.\d+)*\b", "#", z, flags=re.I)
    return z.strip()[:180]


def journal(ktx, *extra):
    """Liste von (zeit, programm, text) seit dem Start – System-Journal, sonst das eigene."""
    import datetime
    import json
    for nutzer in ([], ["--user"]):
        rc, aus = ktx.lauf("journalctl", *nutzer, "-b", "--no-pager", "-q", "-o", "json",
                           "--output-fields=SYSLOG_IDENTIFIER,_COMM,MESSAGE,__REALTIME_TIMESTAMP", *extra,
                           timeout=25)
        if rc != 0 or not aus.lstrip().startswith("{"):
            continue
        zeilen = []
        for z in aus.splitlines():
            try:
                e = json.loads(z)
            except ValueError:
                continue
            text = e.get("MESSAGE")
            if isinstance(text, list):   # Binärdaten als Bytefolge
                text = bytes(x for x in text if isinstance(x, int)).decode("utf-8", "replace")
            ident = e.get("SYSLOG_IDENTIFIER") or e.get("_COMM") or "?"
            try:
                zeit = datetime.datetime.fromtimestamp(int(e.get("__REALTIME_TIMESTAMP", 0)) / 1e6)
            except (ValueError, OverflowError, OSError):
                zeit = None
            zeilen.append((zeit, str(ident), str(text or "")))
        return zeilen
    return []


def zeile_zeigen(zeit, ident, text):
    return f"{zeit:%d.%m. %H:%M:%S} {ident}: {text}" if zeit else f"{ident}: {text}"


@pruefung("Fehler im Systemprotokoll", "fehler")
def protokoll(ktx):
    start = getattr(ktx, "sitzung_start", None)
    gruppen, letzt, aktuell, harmlos = Counter(), {}, Counter(), Counter()
    kamera_ohne_fw = None
    for zeit, ident, text in journal(ktx, "-p", "err"):
        # FaceTime-Kamera: Fehler -2 heißt „Datei fehlt“ – die Firmware, die erst bei Apple geladen wird
        if ident == "kernel" and re.search(r"facetimehd.*probe with driver facetimehd failed with error -2", text):
            if kamera_firmware_da():
                harmlos[(ident, "Kamera-Firmware fehlte beim Start – inzwischen eingerichtet, die Meldung "
                                "verschwindet nach dem nächsten Neustart.")] += 1
            else:
                kamera_ohne_fw = zeile_zeigen(zeit, ident, text)
            continue
        erkl = bekannt(ident, text)
        if erkl:
            harmlos[(ident, erkl)] += 1
            continue
        einheit = einheit_aus(text) if ident == "systemd" else None
        k = (ident, f"Failed to start {einheit}" if einheit else normalisieren(text))
        gruppen[k] += 1
        letzt[k] = zeile_zeigen(zeit, ident, text)          # jüngstes Beispiel zeigen
        if start is None or (zeit and zeit >= start):
            aktuell[k] += 1
    for (ident, norm), n in gruppen.most_common(8):
        ist_nl = bool(NORDLICHT.match(ident))
        einheit = einheit_aus(norm) if ident == "systemd" else None
        titel = f"Dienst {einheit} ließ sich nicht starten" if einheit else f"Fehlermeldung von {ident}"
        zahl = (f" ({n}×)" if n > 1 else "")
        beleg = letzt[(ident, norm)]
        if einheit:   # was der Dienst selbst dazu sagt – meist steht dort der eigentliche Grund
            eigen = einheit_protokoll(ktx, einheit)
            if eigen:
                beleg += "\n\nDer Dienst selbst:\n" + eigen
        if start is not None:
            beleg += (f"\n\n{aktuell[(ident, norm)]}× seit der Anmeldung um {start:%H:%M}, {n}× seit dem Start")
            if not aktuell[(ident, norm)]:
                yield Fund("info", f"{titel} – nur vor der aktuellen Anmeldung{zahl}",
                           "Ist seit dem letzten Ab- und Anmelden nicht mehr aufgetreten. Steht bis zum nächsten "
                           "Neustart noch im Protokoll.", beleg=beleg, kategorie="fehler")
                continue
        if einheit == "bamfdaemon":
            yield Fund("niedrig", titel + zahl, "BAMF ordnet Fenster ihren Apps zu – das Dock braucht ihn für die "
                       "Punkte unter laufenden Apps. Er startet nicht, wenn die Anzeige (DISPLAY, XAUTHORITY) beim "
                       "Hintergrund-Dienst nicht stimmt – „Der Dienst selbst“ unten zeigt den Grund.", beleg=beleg,
                       tipp="systemctl --user status bamfdaemon", bereich="Menüleiste & Dock", kategorie="fehler")
            continue
        yield Fund("mittel" if ist_nl else "niedrig", titel + zahl,
                   "Seit dem letzten Start im Systemprotokoll (Priorität „Fehler“)."
                   + ("" if ist_nl else " Kommt nicht von Nordlicht selbst – meist ein Treiber oder Debian-Dienst."),
                   beleg=beleg, tipp=f"journalctl -b -p err -t {ident}", kategorie="fehler")
    if kamera_ohne_fw:
        yield Fund("niedrig", "Kamera wartet auf ihre Firmware",
                   "Der Kamera-Treiber ist da, aber die Firmware fehlt noch (Fehler -2 = Datei fehlt). Apple "
                   "liefert sie nur mit macOS aus – die Kamera-App lädt sie mit einem Klick direkt bei Apple.",
                   beleg=kamera_ohne_fw, tipp="Kamera-App öffnen → „Kamera einrichten“", bereich="Hardware",
                   kategorie="fehler")
    if harmlos:
        yield Fund("info", f"{sum(harmlos.values())} bekannte, harmlose Meldungen im Protokoll",
                   "Diese Meldungen tauchen bei Macs unter Linux bzw. Debian immer auf und haben keine Folgen.",
                   beleg="\n".join(f"{ident} ({n}×): {erkl}" for (ident, erkl), n in harmlos.most_common()),
                   kategorie="fehler")


@pruefung("Abstürze", "fehler")
def abstuerze(ktx):
    treffer, zeilen, oom = Counter(), {}, []
    for zeit, ident, text in journal(ktx, "-p", "warning"):
        if "Out of memory: Killed process" in text or "oom-kill" in text:
            oom.append(zeile_zeigen(zeit, ident, text))
            continue
        m = re.search(r"(\S+)\[\d+\]: segfault|Process \d+ \((\S+)\) of user \d+ dumped core", text)
        name = next((g for g in m.groups() if g), None) if m else None
        if not name and re.search(r"Segmentation fault|core dumped|Aborted \(core", text):
            name = ident
        if name:
            treffer[name] += 1
            zeilen.setdefault(name, zeile_zeigen(zeit, ident, text))
    for name, n in treffer.most_common(6):
        wichtig = NORDLICHT.match(name) or name in ("Xorg", "lightdm", "xfce4-session")
        yield Fund("hoch" if wichtig else "mittel", f"{name} ist abgestürzt" + (f" ({n}×)" if n > 1 else ""),
                   "Seit dem letzten Start. Bei Fenstermanager oder Leiste sieht man das als fehlende "
                   "Titelleisten oder eine leere Menüleiste.", beleg=zeilen[name],
                   tipp="coredumpctl info " + name if Path("/usr/bin/coredumpctl").exists() else "")
    if oom:
        yield Fund("hoch", f"Speicher voll – {len(oom)} Programm(e) zwangsbeendet",
                   "Der Kernel musste Programme beenden, weil der Arbeitsspeicher ausging (im Live-System "
                   "liegen auch Updates und neue Dateien im RAM).", beleg="\n".join(oom[-5:]),
                   kategorie="zuverlaessigkeit")


@pruefung("Fehlgeschlagene Dienste", "fehler")
def dienste(ktx):
    for nutzer in (False, True):
        cmd = ["systemctl"] + (["--user"] if nutzer else []) + ["--failed", "--no-legend", "--plain", "--no-pager"]
        rc, aus = ktx.lauf(*cmd)
        if rc != 0:
            continue   # kein systemd/keine Sitzungs-Instanz erreichbar
        for z in aus.splitlines():
            einheit = z.split()[0] if z.split() else ""
            if not einheit:
                continue
            status = ktx.lauf("systemctl", *(["--user"] if nutzer else []), "status", "--no-pager", "-n", "8",
                              einheit)[1]
            seit = _ausfall(ktx, einheit, nutzer)
            start = getattr(ktx, "sitzung_start", None)
            if nutzer and start and seit and seit <= start:
                yield Fund("info", f"Dienst {einheit} wurde beim Abmelden beendet",
                           f"Ist um {seit:%H:%M} mit der alten Sitzung ausgegangen (Anmeldung {start:%H:%M}). Startet "
                           "von selbst neu, sobald ihn ein Programm braucht.", beleg=status[-800:],
                           tipp=f"systemctl --user reset-failed {einheit}", kategorie="fehler")
                continue
            yield Fund("mittel" if "nordlicht" in einheit else "niedrig",
                       f"Dienst {einheit} ist fehlgeschlagen" + (" (Sitzung)" if nutzer else ""),
                       beleg=status[-1500:], kategorie="fehler",
                       tipp=f"systemctl {'--user ' if nutzer else ''}status {einheit}")


def _ausfall(ktx, einheit, nutzer):
    """Zeitpunkt, seit dem die Einheit ausgefallen ist (datetime) oder None."""
    import datetime
    rc, aus = ktx.lauf("systemctl", *(["--user"] if nutzer else []), "show", "-p",
                       "InactiveEnterTimestampMonotonic", "--value", einheit)
    try:
        mono = int(aus.strip()) / 1e6
        uptime = float(Path("/proc/uptime").read_text().split()[0])
    except (ValueError, OSError, IndexError):
        return None
    if mono <= 0:
        return None
    return datetime.datetime.now() - datetime.timedelta(seconds=uptime - mono)


@pruefung("Sitzungsprotokoll (.xsession-errors)", "fehler")
def xsession(ktx):
    datei = ktx.home / ".xsession-errors"
    try:
        zeilen = datei.read_text(errors="replace").splitlines()[-4000:]
    except OSError:
        return
    traces, kritisch = Counter(), Counter()
    beispiel = {}
    for i, z in enumerate(zeilen):
        if z.startswith("Traceback (most recent call last)"):
            ende = next((j for j in range(i + 1, min(i + 60, len(zeilen))) if not zeilen[j].startswith(" ")), i)
            block = "\n".join(zeilen[i:ende + 1])
            datei_m = re.findall(r'File "([^"]+)"', block)
            k = (datei_m[-1] if datei_m else "?") + " · " + (zeilen[ende] if ende < len(zeilen) else "")[:120]
            traces[k] += 1
            beispiel.setdefault(k, block)
        elif "-CRITICAL" in z or "-ERROR" in z:
            k = normalisieren(z)
            kritisch[k] += 1
            beispiel.setdefault(k, z)
    for k, n in traces.most_common(6):
        ist_nl = "nordlicht" in k
        yield Fund("hoch" if ist_nl else "mittel",
                   f"Python-Absturz: {k.split(' · ')[1] or 'Ausnahme'}" + (f" ({n}×)" if n > 1 else ""),
                   f"In {k.split(' · ')[0]} – das Programm hat dabei vermutlich etwas nicht getan.",
                   beleg=beispiel[k][-1800:])
    for k, n in kritisch.most_common(4):
        prog = re.match(r"\(([^:)]+)", beispiel[k])
        eigen = bool(prog and NORDLICHT.match(prog.group(1)))
        yield Fund("niedrig" if eigen else "info",
                   f"GTK/GLib-Warnung von {prog.group(1) if prog else 'einem Programm'} ({n}×)",
                   "" if eigen else "Kommt nicht von Nordlicht – meist harmlos, solange das Programm funktioniert.",
                   beleg=beispiel[k][:600])


@pruefung("Nordlicht-Skripte", "fehler")
def skripte(ktx):
    kaputt = []
    for ordner in ("/usr/local/bin", "/usr/local/sbin", "/usr/local/lib/nordlicht"):
        for wurzel, _, dateien in os.walk(ordner):
            for name in dateien:
                p = Path(wurzel, name)
                if "__pycache__" in wurzel or p.is_symlink():
                    continue
                try:
                    kopf = p.read_bytes()[:200]
                except OSError:
                    continue
                if name.endswith(".py") or kopf.startswith(b"#!/usr/bin/env python") or kopf.startswith(b"#!/usr/bin/python"):
                    try:
                        compile(p.read_text(errors="replace"), str(p), "exec")
                    except SyntaxError as e:
                        kaputt.append(f"{p}:{e.lineno}: {e.msg}")
                elif kopf.startswith(b"#!/usr/bin/env bash") or kopf.startswith(b"#!/bin/bash") or name.endswith(".sh"):
                    try:
                        r = subprocess.run(["bash", "-n", str(p)], capture_output=True, text=True, timeout=10)
                    except (OSError, subprocess.SubprocessError):
                        continue
                    if r.returncode != 0:
                        kaputt.append(r.stderr.strip().splitlines()[0] if r.stderr.strip() else str(p))
    if kaputt:
        yield Fund("hoch", f"{len(kaputt)} Nordlicht-Skript{'e haben' if len(kaputt) > 1 else ' hat'} Syntaxfehler",
                   "So ein Skript bricht sofort ab – die Funktion dahinter geht gar nicht.",
                   beleg="\n".join(kaputt[:20]))


@pruefung("Paketverwaltung", "fehler")
def pakete(ktx):
    rc, aus = ktx.lauf("dpkg", "--audit", timeout=30)
    if aus.strip():
        yield Fund("hoch", "Halb installierte Pakete",
                   "Eine Installation oder ein Update wurde unterbrochen – weitere Updates können scheitern.",
                   beleg=aus[:1500], tipp="sudo dpkg --configure -a && sudo apt -f install", bereich="Updates")
    rc, aus = ktx.lauf("dpkg-query", "-W", "-f=${db:Status-Abbrev} ${Package}\n", timeout=30)
    halb = [z.split()[-1] for z in aus.splitlines() if z[:2] not in ("ii", "rc", "un", "pn") and z.strip()]
    if halb:
        yield Fund("mittel", f"{len(halb)} Paket(e) in einem Zwischenzustand", beleg=" ".join(halb[:40]),
                   tipp="sudo dpkg --configure -a", bereich="Updates")


@pruefung("Starter und Autostart", "fehler")
def starter(ktx):
    tot = []
    orte = [Path("/usr/share/applications"), ktx.home / ".local/share/applications",
            ktx.home / ".config/autostart", Path("/etc/xdg/autostart")]
    pfad = os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin").split(":") + ["/usr/local/sbin", "/usr/sbin"]
    for ort in orte:
        if not ort.is_dir():
            continue
        for f in ort.glob("*.desktop"):
            if ort == Path("/usr/share/applications") and not f.name.startswith("nordlicht"):
                continue
            werte = {}
            try:
                for z in f.read_text(errors="replace").splitlines():
                    if z.startswith("[") and werte:
                        break
                    if "=" in z:
                        k, v = z.split("=", 1)
                        werte.setdefault(k.strip(), v.strip())
            except OSError:
                continue
            if werte.get("Hidden", "").lower() == "true":
                continue
            befehl = werte.get("TryExec") or (werte.get("Exec", "").split() or [""])[0]
            if befehl in ("env", "sh", "bash") and len(werte.get("Exec", "").split()) > 1:
                continue
            if not befehl:
                continue
            da = Path(befehl).exists() if "/" in befehl else any(Path(d, befehl).exists() for d in pfad)
            if not da:
                tot.append(f"{f}: {befehl}")
    if tot:
        yield Fund("mittel", f"{len(tot)} Starter zeig{'en' if len(tot) > 1 else 't'} auf fehlende Programme",
                   "Ein Klick darauf (oder der Autostart) tut nichts.", beleg="\n".join(tot[:20]),
                   kategorie="fehler", bereich="Kontor & Apps")
    rc, aus = ktx.lauf("desktop-file-validate", *[str(p) for p in Path("/usr/share/applications").glob("nordlicht-*.desktop")])
    fehler = [z for z in aus.splitlines() if ": error:" in z]
    if fehler:
        yield Fund("niedrig", f"{len(fehler)} Formfehler in Nordlicht-Startern", beleg="\n".join(fehler[:15]),
                   kategorie="konsistenz", bereich="Kontor & Apps")
