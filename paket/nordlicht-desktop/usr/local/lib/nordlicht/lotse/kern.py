"""Lotse – Kern: Funde, Prüf-Register, Kontext und Ablauf.

Eine Prüfung ist eine Funktion `fn(ktx)`, die Funde liefert (yield oder Liste) und mit
@pruefung(...) angemeldet wird. Der Ablauf ruft alle Prüfungen nacheinander auf – jede mit
eigenem Zeitlimit, und eine abstürzende Prüfung reißt die anderen nicht mit.
"""
import hashlib
import os
import pwd
import signal
import subprocess
import time
import traceback
from dataclasses import asdict, dataclass
from pathlib import Path

KATEGORIEN = {
    "sicherheit": ("Sicherheit", "security-high"),
    "fehler": ("Fehler", "dialog-error"),
    "zuverlaessigkeit": ("Zuverlässigkeit", "emblem-synchronizing"),
    "konsistenz": ("Konsistenz", "preferences-desktop-theme"),
    "ui": ("Oberfläche", "preferences-system-windows"),
    "ux": ("Bedienung", "input-mouse"),
}
SCHWERE = {          # Rang, Anzeige
    "kritisch": (0, "Kritisch"),
    "hoch": (1, "Hoch"),
    "mittel": (2, "Mittel"),
    "niedrig": (3, "Niedrig"),
    "info": (4, "Hinweis"),
}
# Bereiche wie in „Fehler melden“ (ui/fehlerbericht.py)
BEREICH_STANDARD = {
    "sicherheit": "Anderes", "fehler": "Anderes", "zuverlaessigkeit": "Anderes",
    "konsistenz": "Desktop & Looks", "ui": "Desktop & Looks", "ux": "Desktop & Looks",
}


@dataclass
class Fund:
    schwere: str
    titel: str
    text: str = ""          # was nicht stimmt und warum es stört
    beleg: str = ""         # Messwerte, Ausgaben, Pfade (wird gekürzt angezeigt)
    tipp: str = ""          # was man tun kann
    bild: str = ""          # Pfad zu einem Bildschirmfoto (optional)
    kategorie: str = ""     # leer = Kategorie der Prüfung
    bereich: str = ""       # Bereich für „Fehler melden“
    pruefung: str = ""

    @property
    def id(self):
        return hashlib.sha1(f"{self.pruefung}|{self.titel}".encode()).hexdigest()[:10]

    def als_dict(self):
        d = asdict(self)
        d["id"] = self.id
        return d


class Zeitueberschreitung(Exception):
    pass


PRUEFUNGEN = []


def pruefung(name, kategorie, aktiv=False, dauer=40):
    """Prüfung anmelden. aktiv=True: öffnet Fenster/übernimmt den Bildschirm (nur mit Erlaubnis)."""
    def deko(fn):
        PRUEFUNGEN.append({"name": name, "kategorie": kategorie, "fn": fn, "aktiv": aktiv, "dauer": dauer})
        return fn
    return deko


def lies_kv(pfad):
    """KEY=wert-Dateien (Looks, os-release, nordlicht-release)."""
    werte = {}
    try:
        for z in Path(pfad).read_text(encoding="utf-8", errors="replace").splitlines():
            z = z.strip()
            if z and not z.startswith("#") and "=" in z:
                k, v = z.split("=", 1)
                werte[k.strip()] = v.strip().strip('"')
    except OSError:
        pass
    return werte


class Kontext:
    def __init__(self, ordner, ui=False):
        self.ordner = Path(ordner)
        self.bilder = self.ordner / "bilder"
        self.bilder.mkdir(parents=True, exist_ok=True)
        self.ui = ui
        self.abbruch_datei = self.ordner / ".abbrechen"
        self.home = Path.home()
        self.uid = os.getuid()
        self.benutzer = pwd.getpwuid(self.uid).pw_name
        self.live = Path("/run/live/medium").is_dir()
        self.persistenz = self.live and any(Path("/run/live/persistence").glob("*")) \
            if Path("/run/live/persistence").is_dir() else False
        virt = self.text("systemd-detect-virt", "--vm")
        self.vm = "" if virt in ("", "none") else virt
        self.release = lies_kv("/etc/nordlicht-release")
        self.version = self.text("dpkg-query", "-W", "-f=${Version}", "nordlicht-desktop")
        self.sitzung_start = self.anmeldung()
        self.look_daten()

    def anmeldung(self):
        """Startzeit der aktuellen Sitzung (xfce4-session) als datetime – trennt Meldungen von vor dem
        letzten Ab-/Anmelden (die bleiben bis zum Neustart im Protokoll) von aktuellen."""
        import datetime
        pid = self.text("pgrep", "-u", str(self.uid), "-x", "-o", "xfce4-session").split()
        if not pid:
            return None
        try:
            felder = Path(f"/proc/{pid[0]}/stat").read_text().rsplit(")", 1)[1].split()
            ticks = int(felder[19])            # Feld 22 (starttime), nach „pid (name)“ Index 19
            btime = next(int(z.split()[1]) for z in Path("/proc/stat").read_text().splitlines()
                         if z.startswith("btime"))
            return datetime.datetime.fromtimestamp(btime + ticks / os.sysconf("SC_CLK_TCK"))
        except (OSError, ValueError, IndexError, StopIteration):
            return None

    # ---------------------------------------------------------------- Hilfen
    def lauf(self, *cmd, timeout=15, eingabe=None, env=None):
        """(Rückgabewert, Ausgabe) – nie eine Ausnahme; fehlt das Programm: (127, '')."""
        try:
            p = subprocess.run(list(cmd), capture_output=True, text=True, timeout=timeout, input=eingabe,
                               env=env, stdin=None if eingabe is not None else subprocess.DEVNULL)
            return p.returncode, (p.stdout + ("\n" + p.stderr if p.stderr and not p.stdout else "")).strip()
        except FileNotFoundError:
            return 127, ""
        except subprocess.TimeoutExpired:
            return 124, ""
        except OSError as e:
            return 126, str(e)

    def text(self, *cmd, timeout=15):
        rc, aus = self.lauf(*cmd, timeout=timeout)
        return aus if rc == 0 else ""

    def xfconf(self, kanal, eigenschaft):
        rc, aus = self.lauf("xfconf-query", "-c", kanal, "-p", eigenschaft)
        return aus if rc == 0 else None

    def gsetting(self, schema, schluessel):
        rc, aus = self.lauf("gsettings", "get", schema, schluessel)
        return aus if rc == 0 else None

    def abgebrochen(self):
        return self.abbruch_datei.exists()

    def schlafen(self, sek):
        """Warten, aber bei Abbruch sofort zurück."""
        ende = time.monotonic() + sek
        while time.monotonic() < ende:
            if self.abgebrochen():
                return False
            time.sleep(min(0.2, max(0.0, ende - time.monotonic())))
        return True

    # ---------------------------------------------------------------- Look
    def look_daten(self):
        st = self.home / ".config/nordlicht"
        try:
            self.look = (st / "look").read_text().strip() or "hanse"
        except OSError:
            self.look = "hanse"
        try:
            m = (st / "look-modus").read_text().strip()
        except OSError:
            m = ""
        self.modus = m if m in ("hell", "dunkel", "auto") else "dunkel"
        cache = Path(os.environ.get("XDG_CACHE_HOME") or self.home / ".cache")
        try:
            phase = (cache / "nordlicht/look-phase").read_text().strip().split(":", 1)[1]
        except (OSError, IndexError):
            phase = ""
        self.L_basis = self.look_datei(self.look)
        eff = self.look
        variante = self.L_basis.get("DUNKEL_VARIANTE", "")
        if variante:
            dunkel = phase == "dunkel" if self.modus == "auto" and phase else self.modus == "dunkel"
            if dunkel:
                eff = variante
        self.look_eff = eff
        self.L = self.look_datei(eff) or self.L_basis
        self.dunkel = self.L.get("DUNKEL", "false") == "true"

    def look_datei(self, name):
        for d in (self.home / ".local/share/nordlicht/looks", Path("/usr/share/nordlicht/looks")):
            f = d / f"{name}.look"
            if f.is_file():
                return lies_kv(f)
        return {}


def ausfuehren(ktx, ereignis, nur=None):
    """Alle (passenden) Prüfungen ausführen. ereignis(dict) meldet Fortschritt und Funde."""
    funde, protokoll = [], []
    liste = [p for p in PRUEFUNGEN
             if (ktx.ui or not p["aktiv"]) and (not nur or p["kategorie"] in nur)]
    ui_an = False

    def alarm(*_):
        raise Zeitueberschreitung()
    signal.signal(signal.SIGALRM, alarm)

    for nr, p in enumerate(liste, 1):
        if ktx.abgebrochen():
            ereignis({"typ": "abbruch"})
            break
        if p["aktiv"] and not ui_an:
            ui_an = True
            ereignis({"typ": "ui_start"})
            time.sleep(1.5)   # dem Fenster Zeit geben, sich auszublenden (sonst ist es auf den Fotos)
        elif not p["aktiv"] and ui_an:
            ui_an = False
            ereignis({"typ": "ui_ende"})
        ereignis({"typ": "start", "name": p["name"], "kategorie": p["kategorie"], "nr": nr, "von": len(liste)})
        t0 = time.monotonic()
        neue, status = [], "ok"
        signal.alarm(p["dauer"])
        try:
            for f in p["fn"](ktx) or []:
                f.pruefung = p["name"]
                f.kategorie = f.kategorie or p["kategorie"]
                f.bereich = f.bereich or BEREICH_STANDARD.get(f.kategorie, "Anderes")
                neue.append(f)
                ereignis({"typ": "fund", **f.als_dict()})
            status = "funde" if neue else "ok"
        except Zeitueberschreitung:
            status = "zeit"
            f = Fund("info", f"Prüfung „{p['name']}“ nach {p['dauer']} s abgebrochen",
                     "Ein Befehl hat nicht rechtzeitig geantwortet – das System war dabei sehr langsam "
                     "oder etwas hängt.", kategorie="zuverlaessigkeit", pruefung=p["name"])
            neue.append(f)
            ereignis({"typ": "fund", **f.als_dict()})
        except Exception:   # noqa: BLE001 – eine kaputte Prüfung soll den Lauf nicht beenden
            status = "absturz"
            f = Fund("info", f"Lotse: Prüfung „{p['name']}“ ist abgestürzt",
                     "Das ist ein Fehler im Lotsen selbst, nicht im geprüften System.",
                     beleg=traceback.format_exc()[-1500:], kategorie="fehler", bereich="Anderes",
                     pruefung=p["name"])
            neue.append(f)
            ereignis({"typ": "fund", **f.als_dict()})
        finally:
            signal.alarm(0)
        dauer = round(time.monotonic() - t0, 2)
        funde.extend(neue)
        protokoll.append({"name": p["name"], "kategorie": p["kategorie"], "status": status,
                          "dauer": dauer, "funde": len(neue)})
        ereignis({"typ": "ende", "name": p["name"], "status": status, "dauer": dauer})
    if ui_an:
        ereignis({"typ": "ui_ende"})
    funde.sort(key=lambda f: (SCHWERE[f.schwere][0], list(KATEGORIEN).index(f.kategorie), f.titel))
    return funde, protokoll
