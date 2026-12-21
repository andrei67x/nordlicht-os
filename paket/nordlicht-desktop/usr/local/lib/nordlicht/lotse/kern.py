"""Lotse – Kern: Funde, Prüf-Register, Kontext und Ablauf.

Eine Prüfung ist eine Funktion `fn(ktx)`, die Funde liefert (yield oder Liste) und mit
@pruefung(...) angemeldet wird. Der Ablauf ruft alle Prüfungen nacheinander auf – jede mit
eigenem Zeitlimit, und eine abstürzende Prüfung reißt die anderen nicht mit.
"""
import hashlib
import os
import pwd
import random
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
    "hardware": ("Hardware", "computer"),
    "logik": ("Logik & Doppeltes", "edit-copy"),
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
    "hardware": "T2-Mac & Hardware",
    "logik": "Kontor & Apps",
}

# Testgruppen – frei kombinierbar. bildschirm=True: übernimmt den Bildschirm (das Lotse-Fenster
# blendet sich dafür aus). Reihenfolge = Reihenfolge im Lauf.
GRUPPEN = {
    "basis": ("Schnellcheck", "Sicherheit, Fehler, Zuverlässigkeit, Konsistenz, Bedienung und Logik (doppelte "
              "Apps, widersprüchliche Einstellungen) – still im Hintergrund, fasst nichts an", "~30 s", False),
    "hardware": ("Hardware", "Sensoren & Lüfter, Akku, Laufwerk, Speicher, Grafik, WLAN & Bluetooth, Kamera, Ton, "
                 "Tastatur & Trackpad, Helligkeit, Ruhezustand, Treiber & Firmware", "~20 s", False),
    "last": ("Belastung", "CPU-Stresstest mit Temperatur- und Lüfterkurve, Arbeitsspeicher-Muster, "
             "Laufwerkstempo – die Lüfter drehen hoch", "~2 min", False),
    "ui": ("Oberfläche", "Öffnet Apps, misst Startzeit, Titelleiste, Lage, Lesbarkeit, Hell/Dunkel – "
           "fotografiert alles und schließt es wieder", "~1 min", True),
    "zufall": ("Zufallstests", "Chaos mit System: zufällige Apps, Fenster schubsen, Hell/Dunkel-Wirbel, "
               "Start/Stopp-Stress, Mitteilungsflut – wiederholbar per Startwert", "1–3 min", True),
    "interaktiv": ("Mitmachen", "Bildschirmfarben, Lautsprecher links/rechts, Mikrofon, Funktionstasten, "
                   "Kamera – du wirst jeweils kurz gefragt", "~2 min", True),
}
PROFILE = {
    "schnell": ("Schnell", ["basis", "hardware"]),
    "gruendlich": ("Gründlich", ["basis", "hardware", "ui", "zufall"]),
    "alles": ("Alles", list(GRUPPEN)),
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


def pruefung(name, kategorie, aktiv=False, dauer=40, gruppe=None):
    """Prüfung anmelden. gruppe: siehe GRUPPEN (Standard: „ui“ wenn aktiv, sonst „basis“)."""
    gruppe = gruppe or ("ui" if aktiv else "basis")

    def deko(fn):
        PRUEFUNGEN.append({"name": name, "kategorie": kategorie, "fn": fn, "gruppe": gruppe,
                           "aktiv": GRUPPEN[gruppe][3], "dauer": dauer})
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
    def __init__(self, ordner, ui=False, gruppen=None, seed=None, runden=2):
        self.ordner = Path(ordner)
        self.bilder = self.ordner / "bilder"
        self.bilder.mkdir(parents=True, exist_ok=True)
        self.gruppen = set(gruppen) if gruppen else ({"basis", "ui"} if ui else {"basis"})
        self.ui = "ui" in self.gruppen
        # Zufall: ein Startwert für den ganzen Lauf – steht im Bericht, mit --seed wiederholbar
        self.seed = seed if seed is not None else random.SystemRandom().randrange(1, 1_000_000)
        self.zufall = random.Random(self.seed)
        self.runden = max(1, min(5, int(runden)))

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
        self.geraet = self.steckbrief()
        self.look_daten()

    def steckbrief(self):
        """Kurzer Geräte-Steckbrief für Bericht und Hardware-Prüfungen."""
        def lies(p):
            try:
                return Path(p).read_text(errors="replace").strip()
            except OSError:
                return ""
        cpu, kerne = "", 0
        for z in lies("/proc/cpuinfo").splitlines():
            if z.startswith("model name") and not cpu:
                cpu = " ".join(z.split(":", 1)[1].replace("(R)", "").replace("(TM)", "").replace("CPU", "").split())
            if z.startswith("processor"):
                kerne += 1
        ram = 0
        for z in lies("/proc/meminfo").splitlines():
            if z.startswith("MemTotal:"):
                ram = round(int(z.split()[1]) / 1024 / 1024)
        pci = {}
        for d in Path("/sys/bus/pci/devices").glob("*"):
            pci[d.name] = (lies(d / "vendor")[2:], lies(d / "device")[2:], lies(d / "class")[2:])
        hersteller = lies("/sys/class/dmi/id/sys_vendor")
        return {
            "hersteller": hersteller, "modell": lies("/sys/class/dmi/id/product_name"),
            "cpu": cpu, "kerne": kerne, "ram_gb": ram, "kernel": os.uname().release,
            "mac": hersteller.lower().startswith("apple"),
            "t2": any(v == "106b" and dev == "1801" for v, dev, _ in pci.values()),
            "pci": pci,
        }

    def geraet_text(self):
        g = self.geraet
        teile = [g["modell"] or "Unbekanntes Gerät", g["cpu"], f"{g['ram_gb']} GB RAM" if g["ram_gb"] else ""]
        return " · ".join(t for t in teile if t) + (" · T2" if g["t2"] else "")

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

    def zufall_fuer(self, name):
        """Eigener Zufallsgenerator je Test – aus Startwert und Testname. So wählt ein Test bei gleichem
        Startwert immer dasselbe, egal welche anderen Gruppen vorher liefen."""
        return random.Random(f"{self.seed}:{name}")

    def look_datei(self, name):
        for d in (self.home / ".local/share/nordlicht/looks", Path("/usr/share/nordlicht/looks")):
            f = d / f"{name}.look"
            if f.is_file():
                return lies_kv(f)
        return {}


def ausfuehren(ktx, ereignis, nur=None):
    """Alle (passenden) Prüfungen ausführen. ereignis(dict) meldet Fortschritt und Funde."""
    funde, protokoll = [], []
    reihenfolge = list(GRUPPEN)
    liste = [p for p in PRUEFUNGEN if p["gruppe"] in ktx.gruppen and (not nur or p["kategorie"] in nur)]
    liste.sort(key=lambda p: reihenfolge.index(p["gruppe"]))   # stabil: innerhalb der Gruppe wie angemeldet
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
        ereignis({"typ": "start", "name": p["name"], "kategorie": p["kategorie"], "gruppe": p["gruppe"],
                  "nr": nr, "von": len(liste)})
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
        protokoll.append({"name": p["name"], "kategorie": p["kategorie"], "gruppe": p["gruppe"], "status": status,
                          "dauer": dauer, "funde": len(neue)})
        ereignis({"typ": "ende", "name": p["name"], "status": status, "dauer": dauer})
    if ui_an:
        ereignis({"typ": "ui_ende"})
    funde.sort(key=lambda f: (SCHWERE[f.schwere][0], list(KATEGORIEN).index(f.kategorie), f.titel))
    return funde, protokoll
