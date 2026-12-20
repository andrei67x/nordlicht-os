"""Fehler – Protokolle, Abstürze, kaputte Dienste, Skripte und Starter."""
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

from kern import Fund, pruefung

NORDLICHT = re.compile(r"nordlicht|plank|xfwm4|xfce4-panel|thunar|xfdesktop|lightdm|t2|apple", re.I)
LAERM = re.compile(r"(Gdk-Message|dbus-daemon.*activat|pulseaudio.*Failed to load module|"
                   r"bluetoothd.*(Failed to set mode|sap-server)|ACPI (BIOS )?Error|"
                   r"kernel: .*(firmware|ucsi|Bluetooth: hci0)|gkr-pam|pam_systemd_home|"
                   r"at-spi|AT-SPI|Couldn't connect to accessibility bus)")


def normalisieren(z):
    """Zahlen, Adressen und IDs ausblenden, damit gleiche Meldungen zusammenfallen."""
    z = re.sub(r"^\S+\s+\S+\s+\S+\s+", "", z)          # Zeitstempel + Rechner (short-Format)
    z = re.sub(r"\[\d+\]", "", z)
    z = re.sub(r"0x[0-9a-f]+|\b\d+(\.\d+)*\b", "#", z, flags=re.I)
    return z.strip()[:180]


def journal(ktx, *extra):
    rc, aus = ktx.lauf("journalctl", "-b", "--no-pager", "-q", "-o", "short", *extra, timeout=25)
    if rc != 0 or "insufficient permissions" in aus or "No journal files" in aus or not aus:
        rc, aus = ktx.lauf("journalctl", "--user", "-b", "--no-pager", "-q", "-o", "short", *extra, timeout=25)
    return aus if rc == 0 else ""


@pruefung("Fehler im Systemprotokoll", "fehler")
def protokoll(ktx):
    aus = journal(ktx, "-p", "err")
    gruppen = Counter()
    beispiel = {}
    for z in aus.splitlines():
        if LAERM.search(z):
            continue
        k = normalisieren(z)
        gruppen[k] += 1
        beispiel.setdefault(k, z)
    for k, n in gruppen.most_common(8):
        ist_nl = bool(NORDLICHT.search(k))
        dienst = k.split(":")[0].strip()[:40] or "System"
        yield Fund("mittel" if ist_nl else "niedrig",
                   f"Fehlermeldung von {dienst}" + (f" ({n}×)" if n > 1 else ""),
                   "Seit dem letzten Start im Systemprotokoll (Priorität „Fehler“).",
                   beleg=beispiel[k], tipp="journalctl -b -p err", kategorie="fehler")


@pruefung("Abstürze", "fehler")
def abstuerze(ktx):
    aus = journal(ktx, "-p", "warning")
    treffer = Counter()
    zeilen = {}
    for z in aus.splitlines():
        m = re.search(r"(\S+)\[\d+\]: segfault|Process \d+ \((\S+)\) of user \d+ dumped core|"
                      r"(\S+)\[\d+\]:.*(Segmentation fault|core dumped|Aborted)", z)
        if m:
            name = next(g for g in m.groups() if g)
            treffer[name] += 1
            zeilen.setdefault(name, z)
    for name, n in treffer.most_common(6):
        wichtig = NORDLICHT.search(name) or name in ("Xorg", "lightdm", "xfce4-session")
        yield Fund("hoch" if wichtig else "mittel", f"{name} ist abgestürzt" + (f" ({n}×)" if n > 1 else ""),
                   "Seit dem letzten Start. Bei Fenstermanager oder Leiste sieht man das als fehlende "
                   "Titelleisten oder eine leere Menüleiste.", beleg=zeilen[name],
                   tipp="coredumpctl info " + name if Path("/usr/bin/coredumpctl").exists() else "")
    oom = [z for z in aus.splitlines() if "Out of memory: Killed process" in z or "oom-kill" in z]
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
            yield Fund("mittel" if "nordlicht" in einheit else "niedrig",
                       f"Dienst {einheit} ist fehlgeschlagen" + (" (Sitzung)" if nutzer else ""),
                       beleg=status[-1500:], kategorie="fehler",
                       tipp=f"systemctl {'--user ' if nutzer else ''}status {einheit}")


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
        yield Fund("niedrig", f"GTK/GLib-Warnung ({n}×)", beleg=beispiel[k][:600])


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
