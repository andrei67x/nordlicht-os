"""Zuverlässigkeit – läuft die Sitzung vollständig, reichen Platz und Speicher, kommt das System sauber hoch."""
import os
import re
import shutil
from pathlib import Path

from kern import Fund, pruefung


def laeuft(ktx, name):
    return ktx.lauf("pgrep", "-u", str(ktx.uid), "-x", name)[0] == 0


@pruefung("Sitzung vollständig", "zuverlaessigkeit")
def sitzung(ktx):
    if not os.environ.get("DISPLAY"):
        yield Fund("info", "Keine grafische Sitzung", "Lotse läuft ohne Anzeige – Fenster- und Oberflächen-"
                   "Prüfungen fallen aus.", kategorie="ui")
        return
    try:
        import x11
        anz = x11.Anzeige()
        wm, comp = anz.fenstermanager(), anz.compositor()
        anz.schliessen()
    except Exception:   # noqa: BLE001
        wm, comp = ("xfwm4" if laeuft(ktx, "xfwm4") else ""), None
    if not wm or not laeuft(ktx, "xfwm4"):
        yield Fund("kritisch", "Fenstermanager läuft nicht",
                   "Fenster öffnen sich oben links ohne Titelleiste und ohne rote/gelbe/grüne Knöpfe, es gibt keine "
                   "Transparenz, und die Widgets liegen über der Menüleiste.",
                   beleg=f"EWMH-Fenstermanager: {wm or 'keiner'}",
                   tipp="Sofort: xfwm4 & – dauerhaft: /usr/local/lib/nordlicht/sitzung-pruefen",
                   bereich="Desktop & Looks")
    elif comp is False:
        verlangt = ktx.xfconf("xfwm4", "/general/use_compositing")
        if verlangt != "false":
            yield Fund("hoch", "Compositor läuft nicht",
                       "Ohne ihn sind Schatten, Transparenz und abgerundete Ecken weg – Widgets stehen auf Schwarz.",
                       beleg=f"use_compositing = {verlangt}", tipp="xfwm4 --replace &", bereich="Desktop & Looks")
    teile = [("xfce4-panel", "Menüleiste", "hoch", "Menüleiste & Dock"),
             ("xfdesktop", "Schreibtisch (Hintergrund & Symbole)", "mittel", "Desktop & Looks")]
    dock_aus = "Hidden=true" in _lies(ktx.home / ".config/autostart/plank.desktop")
    if shutil.which("plank") and not dock_aus:
        teile.append(("plank", "Dock", "hoch", "Menüleiste & Dock"))
    for prozess, name, schwere, bereich in teile:
        if not laeuft(ktx, prozess):
            yield Fund(schwere, f"{name} läuft nicht", beleg=f"kein Prozess {prozess} für {ktx.benutzer}",
                       tipp="/usr/local/lib/nordlicht/sitzung-pruefen", bereich=bereich)
    if shutil.which("nordlicht-widgets"):
        status = ktx.text("nordlicht-widgets", "--status")
        an = re.search(r"^AN=(\S+)", _lies(ktx.home / ".config/nordlicht/widgets.conf"), re.M)
        if an and an.group(1).strip('"') == "true" and "läuft" not in status:
            yield Fund("mittel", "Widgets sind eingeschaltet, laufen aber nicht", beleg=status[:400],
                       tipp="nordlicht-widgets --neu", bereich="Widgets")

def _lies(p):
    try:
        return Path(p).read_text(errors="replace")
    except OSError:
        return ""


@pruefung("Speicherplatz", "zuverlaessigkeit")
def platz(ktx):
    gesehen = set()
    for ort, name in (("/", "Systemlaufwerk"), (str(ktx.home), "Home"), ("/tmp", "/tmp")):
        try:
            st = os.statvfs(ort)
        except OSError:
            continue
        geraet = os.stat(ort).st_dev
        if geraet in gesehen:
            continue
        gesehen.add(geraet)
        gesamt = st.f_blocks * st.f_frsize
        frei = st.f_bavail * st.f_frsize
        if gesamt <= 0:
            continue
        voll = 1 - frei / gesamt
        if ktx.live and ort == "/" and not ktx.persistenz:
            name = "Live-System (im Arbeitsspeicher)"
        beleg = f"{ort}: {frei / 2**30:.1f} GiB frei von {gesamt / 2**30:.1f} GiB ({voll:.0%} belegt)"
        if voll > 0.95 or frei < 300 * 2**20:
            yield Fund("hoch", f"{name} ist fast voll", "Updates, Downloads und Programme können mittendrin "
                       "scheitern.", beleg=beleg, tipp="Downloads/Papierkorb leeren; sudo apt clean")
        elif voll > 0.85:
            yield Fund("mittel", f"{name} wird knapp", beleg=beleg)


@pruefung("Arbeitsspeicher", "zuverlaessigkeit")
def speicher(ktx):
    werte = {}
    for z in _lies("/proc/meminfo").splitlines():
        k, _, v = z.partition(":")
        try:
            werte[k] = int(v.split()[0]) * 1024
        except (ValueError, IndexError):
            pass
    gesamt, frei = werte.get("MemTotal", 0), werte.get("MemAvailable", 0)
    if not gesamt:
        return
    beleg = f"verfügbar {frei / 2**30:.1f} GiB von {gesamt / 2**30:.1f} GiB, Swap {werte.get('SwapTotal', 0) / 2**30:.1f} GiB"
    if frei / gesamt < 0.10:
        yield Fund("hoch", "Arbeitsspeicher fast voll",
                   "Programme werden langsam oder vom Kernel beendet (im Live-System zählen auch Updates "
                   "und neue Dateien dazu).", beleg=beleg)
    elif gesamt < 4 * 2**30 and not werte.get("SwapTotal"):
        yield Fund("info", "Wenig Arbeitsspeicher und kein Swap",
                   "Bei großen Updates oder vielen Browser-Tabs kann der Speicher ausgehen.", beleg=beleg)


@pruefung("Systemstart", "zuverlaessigkeit")
def systemstart(ktx):
    rc, aus = ktx.lauf("systemd-analyze", timeout=15)
    m = re.search(r"=\s*(?:(\d+)min\s*)?([\d.]+)s", aus)
    if not m:
        return
    sek = int(m.group(1) or 0) * 60 + float(m.group(2))
    if sek > 90:
        blame = "\n".join(ktx.text("systemd-analyze", "blame", "--no-pager").splitlines()[:6])
        yield Fund("mittel" if sek > 150 else "niedrig", f"Start dauert {sek:.0f} s",
                   "Bis zum Anmeldebildschirm. Die langsamsten Dienste stehen unten.",
                   beleg=aus.splitlines()[0] + "\n\n" + blame, kategorie="ux")


@pruefung("Zeit, Netz & Neustart", "zuverlaessigkeit")
def zeit_netz(ktx):
    sync = ktx.text("timedatectl", "show", "-p", "NTPSynchronized", "--value")
    netz = ktx.text("nmcli", "-t", "-f", "CONNECTIVITY", "general")
    if sync == "no" and netz == "full":
        yield Fund("niedrig", "Uhrzeit wird nicht abgeglichen",
                   "Trotz Internet. Falsche Uhrzeit stört HTTPS, Kalender und Updates.",
                   tipp="sudo timedatectl set-ntp true")
    if netz in ("none", "limited", "portal"):
        yield Fund("info", f"Netzwerk: {netz}", "Prüfungen, die Internet brauchen, sind nur eingeschränkt "
                   "aussagekräftig.", bereich="Netzwerk & Bluetooth")
    if Path("/run/reboot-required").exists():
        pakete = _lies("/run/reboot-required.pkgs").split()
        yield Fund("niedrig", "Neustart ausstehend", "Ein Update (meist Kernel) wirkt erst nach dem Neustart.",
                   beleg=", ".join(pakete[:20]), bereich="Updates")


@pruefung("Live-System & Persistenz", "zuverlaessigkeit")
def live(ktx):
    if ktx.live and not ktx.persistenz:
        yield Fund("info", "Live-System ohne Persistenz",
                   "Alles, was du änderst – auch installierte Updates – ist nach dem Neustart weg. "
                   "Umstellungen nach einem Update greifen nur in dieser Sitzung.",
                   tipp="Persistenz einrichten (Willkommen) oder auf die SSD installieren.",
                   bereich="Installation & SSD")


@pruefung("Akku", "zuverlaessigkeit")
def akku(ktx):
    geraete = [z for z in ktx.text("upower", "-e").splitlines() if "battery_BAT" in z]
    for g in geraete[:1]:
        info = ktx.text("upower", "-i", g)
        m = re.search(r"capacity:\s*([\d.,]+)%", info)
        if m:
            kap = float(m.group(1).replace(",", "."))
            if kap < 70:
                yield Fund("niedrig" if kap >= 50 else "mittel", f"Akku hat nur noch {kap:.0f} % seiner Kapazität",
                           beleg="\n".join(z.strip() for z in info.splitlines()
                                           if any(k in z for k in ("capacity", "energy-full", "model"))),
                           bereich="T2-Mac & Hardware")
