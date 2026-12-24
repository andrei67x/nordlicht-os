"""Zufallstests – Chaos mit System. Alles hängt am Startwert ktx.seed (steht im Bericht):
derselbe Wert wiederholt denselben Ablauf. Keine Maus- oder Tastatureingaben, alles läuft über den
Fenstermanager; der Look-Modus und die Sitzung werden hinterher wiederhergestellt.
ktx.runden (1–5) bestimmt, wie viel passiert."""
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from kern import Fund, pruefung

from .oberflaeche import (_fenster_pruefen, anzeige, beenden, foto, hauptfenster, mitteilungsfenster,
                          nebenfenster, Pixel, warte_neues_fenster)

Z = "zufall"
SITZUNG = "/usr/local/lib/nordlicht/sitzung-pruefen"

# Nie zufällig starten: braucht root, meldet ab, sperrt, installiert, startet neu, nimmt auf …
TABU_EXEC = re.compile(r"conky|plank|xfdesktop|xfce4-panel|nordlicht-widgets|nordlicht-tray|redshift|picom|"
                       r"compton|xscreensaver|pkexec|\bsudo\b|gksu|su-to-root|session-logout|systemctl|shutdown|reboot|poweroff|"
                       r"xflock|light-locker|dm-tool|loginctl|installieren|kontor-install|nordlicht-lotse|"
                       r"fehler-melden|ssd-protokoll|gparted|screenshooter|nordlicht-foto|claude|"
                       r"nordlicht-einrichtung|xfce4-session|xdg-open|\bsh -c\b", re.I)
TABU_NAME = re.compile(r"abmeld|ausschalt|neustart|neu starten|sperr|lock|log ?out|shut ?down|install|"
                       r"bildschirmfoto|screenshot|aufnahme|ruhezustand|suspend", re.I)


def mitteilungsdienst_da():
    """Hält gerade irgendein Dienst den D-Bus-Namen für Mitteilungen?"""
    try:
        r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path", "/",
                            "--method", "org.freedesktop.DBus.NameHasOwner", "org.freedesktop.Notifications"],
                           capture_output=True, text=True, timeout=5)
        return "true" in r.stdout
    except (OSError, subprocess.SubprocessError):
        return laeuft("xfce4-notifyd")


def _warten(proz, frist=3):
    """Bis der Prozess wirklich weg ist – sonst stolpert der nächste Start über seine Reste."""
    try:
        proz.wait(timeout=frist)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proz.pid, 9)
            proz.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            pass


def laeuft(name):
    return subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", name], capture_output=True).returncode == 0


def pids():
    return {int(p) for p in os.listdir("/proc") if p.isdigit()}


def rss(name):
    """Speicher (MiB) eines eigenen Prozesses nach Name, sonst None."""
    r = subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "-o", name], capture_output=True, text=True)
    if not r.stdout.strip():
        return None
    try:
        for z in Path(f"/proc/{r.stdout.split()[0]}/status").read_text().splitlines():
            if z.startswith("VmRSS:"):
                return int(z.split()[1]) / 1024
    except OSError:
        pass
    return None


def sitzung_retten(ktx, wo):
    """Fehlt etwas nach einem Zufallstest? Melden und die Sitzung wiederherstellen."""
    weg = [n for n, p in (("Fenstermanager", "xfwm4"), ("Menüleiste", "xfce4-panel")) if not laeuft(p)]
    if shutil.which("plank") and not laeuft("plank"):
        weg.append("Dock")
    if not weg:
        return None
    if Path(SITZUNG).exists():
        subprocess.run([SITZUNG], timeout=60, capture_output=True)
    return Fund("hoch" if "Fenstermanager" in weg else "mittel", f"{' und '.join(weg)} abgestürzt bei: {wo}",
                f"Nach dem Zufallstest lief {', '.join(weg)} nicht mehr. Der Lotse hat die Sitzung wiederhergestellt.",
                beleg=f"Startwert {ktx.seed}, Runden {ktx.runden}",
                tipp=f"Nachstellen: nordlicht-lotse --cli --gruppen zufall --seed {ktx.seed} --runden {ktx.runden}",
                kategorie="zuverlaessigkeit", bereich="Desktop & Looks")


# Eigene Nordlicht-Apps nur, wenn sie beim Öffnen nichts tun (Updates, Installer, Firewall … nie)
NORDLICHT_ERLAUBT = {"nordlicht-anzeige", "nordlicht-kontor", "nordlicht-look", "nordlicht-neuigkeiten",
                     "nordlicht-willkommen"}


def sichere_apps():
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
    except (ImportError, ValueError):
        return []
    apps = []
    for a in Gio.AppInfo.get_all():
        if not a.should_show() or not isinstance(a, Gio.DesktopAppInfo):
            continue
        cmd = a.get_commandline() or ""
        programm = os.path.basename((cmd.split() or [""])[0].strip('"'))
        if programm.startswith("nordlicht") and programm not in NORDLICHT_ERLAUBT:
            continue
        if (TABU_EXEC.search(cmd) or TABU_NAME.search(a.get_display_name() or "") or a.get_boolean("Terminal")
                or "Screensaver" in (a.get_categories() or "")):
            continue
        apps.append(a)
    apps.sort(key=lambda a: a.get_id() or "")   # feste Reihenfolge → Startwert bestimmt die Auswahl
    return apps


@pruefung("Zufall: Apps quer durch", "ui", gruppe=Z, dauer=240)
def zufaellige_apps(ktx):
    z = ktx.zufall_fuer("zufaellige_apps")
    if not os.environ.get("DISPLAY"):
        return
    apps = sichere_apps()
    if not apps:
        return
    wahl = z.sample(apps, min(len(apps), 2 + 2 * ktx.runden))
    anz = anzeige()
    try:
        for app in wahl:
            if ktx.abgebrochen():
                return
            name = app.get_display_name()
            vorher, vorher_pids = set(anz.fenster_liste()), pids()
            t0 = time.monotonic()
            try:
                ok = app.launch([], None)
            except Exception as e:   # noqa: BLE001 – GLib-Fehler beim Start
                yield Fund("mittel", f"{name} startet nicht", beleg=f"{app.get_id()}: {e}", kategorie="fehler",
                           bereich="Kontor & Apps")
                continue
            w, dauer = warte_neues_fenster(anz, vorher, frist=15) if ok else (None, time.monotonic() - t0)
            if w is None:
                yield Fund("mittel", f"{name}: kein Fenster nach {dauer:.0f} s",
                           "Zufällig ausgewählt und gestartet – aber es erschien nichts (Absturz beim Start oder "
                           "die App läuft nur im Hintergrund).", beleg=f"{app.get_id()}\n{app.get_commandline()}",
                           kategorie="fehler", bereich="Kontor & Apps")
                continue
            if dauer > 6:
                yield Fund("niedrig", f"{name} braucht {dauer:.1f} s bis zum Fenster", kategorie="ux",
                           bereich="Kontor & Apps")
            ktx.schlafen(1.5)
            # Startdialoge (Willkommen, Tipps, Update-Hinweis) zuerst wegklicken – wie ein Mensch auch.
            # Sonst misst der Test den Dialog statt der App, und das Hauptfenster lässt sich nicht schließen.
            w = hauptfenster(anz, vorher, w)
            dialoge = nebenfenster(anz, vorher, w)
            for d in dialoge:
                anz.schliessen_bitten(d)
            if dialoge:
                t1 = time.monotonic()
                while time.monotonic() - t1 < 3 and any(d in anz.fenster_liste() for d in dialoge):
                    time.sleep(0.1)
                ktx.schlafen(0.8)
                anz.aktivieren(w)   # der Fokus springt nach dem Dialog nicht bei jeder App zurück
                ktx.schlafen(0.3)
            # Hell/Dunkel nur bei Nordlicht-/Xfce-Apps prüfen – Bildbetrachter, Browser & Co. zeigen Inhalte
            eigene = re.match(r"(nordlicht|org\.xfce|xfce|thunar|mousepad)", (app.get_id() or "").lower())
            yield from _fenster_pruefen(ktx, anz, w, name, "Kontor & Apps", bool(eigene))
            pid = anz.pid(w)
            anz.schliessen_bitten(w)
            t1 = time.monotonic()
            while time.monotonic() - t1 < 5 and w in anz.fenster_liste():
                time.sleep(0.1)
            if w in anz.fenster_liste():
                # Fragt die App beim Schließen nach (Dialog davor)? Dann ist das Absicht, kein Hänger.
                nachfrage = [x for x in anz.fenster_liste() if anz.transient_fuer(x) == w and anz.sichtbar(x)]
                if nachfrage:
                    yield Fund("info", f"{name} fragt beim Schließen nach",
                               "Statt zu schließen kam ein Dialog – z.B. „Wirklich beenden?“. Kein Fehler.",
                               beleg=anz.name(nachfrage[0]) or "", kategorie="zuverlaessigkeit",
                               bereich="Kontor & Apps")
                else:
                    yield Fund("mittel", f"{name} lässt sich nicht schließen", kategorie="zuverlaessigkeit",
                               bereich="Kontor & Apps")
            if pid and pid not in vorher_pids:   # nur eigene, neu gestartete Prozesse beenden
                time.sleep(1)
                try:
                    os.kill(pid, 15)
                except OSError:
                    pass
            f = sitzung_retten(ktx, f"App {name}")
            if f:
                yield f
    finally:
        anz.schliessen()


@pruefung("Zufall: Fenster schubsen", "ui", gruppe=Z, dauer=120)
def fenster_schubsen(ktx):
    z = ktx.zufall_fuer("fenster_schubsen")
    befehl = next((c for c in (["nordlicht-text"], ["mousepad", "--disable-server"], ["xfce4-terminal", "--disable-server"])
                   if shutil.which(c[0])), None)
    if not befehl or not os.environ.get("DISPLAY"):
        return
    anz = anzeige()
    vorher = set(anz.fenster_liste())
    proz = subprocess.Popen(befehl, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        w, _ = warte_neues_fenster(anz, vorher)
        if w is None:
            return
        fl = anz.arbeitsflaeche() or (0, 0, 1280, 800)
        ax, ay, ab, ah = fl
        schritte = []
        for i in range(6 * ktx.runden):
            if ktx.abgebrochen():
                return
            art = z.choice(["verschieben", "verschieben", "groesse", "maximieren", "vollbild", "minimieren", "winzig"])
            if art == "verschieben":
                x, y = z.randint(ax - 300, ax + ab - 100), z.randint(ay - 50, ay + ah - 60)
                anz.verschieben(w, x, y, z.randint(300, ab), z.randint(200, ah))
            elif art == "groesse":
                anz.verschieben(w, z.randint(ax, ax + ab // 2), z.randint(ay, ay + ah // 2),
                                z.randint(200, int(ab * 1.4)), z.randint(150, int(ah * 1.4)))
            elif art == "winzig":
                anz.verschieben(w, z.randint(ax, ax + ab - 200), z.randint(ay, ay + ah - 200), 60, 40)
            elif art == "maximieren":
                anz.zustand(w, 2, "_NET_WM_STATE_MAXIMIZED_VERT", "_NET_WM_STATE_MAXIMIZED_HORZ")
            elif art == "vollbild":
                anz.zustand(w, 2, "_NET_WM_STATE_FULLSCREEN")
            elif art == "minimieren":
                anz.minimieren(w)
                time.sleep(z.uniform(0.2, 0.8))
                anz.aktivieren(w)
            schritte.append(art)
            time.sleep(z.uniform(0.1, 0.7))
            if not laeuft("xfwm4") or w not in anz.fenster_liste():
                break
        f = sitzung_retten(ktx, "Fenster schubsen (" + " → ".join(schritte[-5:]) + ")")
        if f:
            yield f
            return
        if w not in anz.fenster_liste():
            yield Fund("hoch", "App stürzt beim Verschieben/Größe ändern ab",
                       f"{befehl[0]} ist während der Zufallsbewegungen verschwunden.",
                       beleg=" → ".join(schritte) + f"\nStartwert {ktx.seed}", kategorie="zuverlaessigkeit")
            return
        # aufräumen: normal, sichtbar, mittig
        anz.zustand(w, 0, "_NET_WM_STATE_FULLSCREEN")
        anz.zustand(w, 0, "_NET_WM_STATE_MAXIMIZED_VERT", "_NET_WM_STATE_MAXIMIZED_HORZ")
        anz.aktivieren(w)
        anz.verschieben(w, ax + ab // 4, ay + ah // 6, ab // 2, ah // 2)
        ktx.schlafen(1.2)
        lage = anz.lage(w)
        if lage:
            pb, bild = foto(ktx, lage, "zufall-fenster")
            st = Pixel(pb).statistik() if pb else None
            if st and st["schwarz"] > 0.5:
                yield Fund("mittel", "Fenster bleibt nach Größenänderungen schwarz",
                           "Nach den Zufallsbewegungen zeichnet die App ihren Inhalt nicht neu.", bild=bild,
                           beleg=" → ".join(schritte), kategorie="ui")
            rahmen = anz.rahmen(w)
            if not rahmen or rahmen[2] < 8:
                yield Fund("mittel", "Titelleiste fehlt nach Vollbild/Maximieren",
                           "Nach dem Zurückschalten aus Vollbild/Maximiert hat das Fenster keinen Rahmen mehr.",
                           beleg=f"_NET_FRAME_EXTENTS = {rahmen or '–'}\n" + " → ".join(schritte), bild=bild, kategorie="ui")
        anz.schliessen_bitten(w)
        time.sleep(1)
    finally:
        beenden(proz)
        anz.schliessen()


def _look_stimmt(ktx):
    """Abweichungen zwischen erwartetem und eingestelltem Look (wie die Konsistenz-Prüfung)."""
    ktx.look_daten()
    L, dunkel = ktx.L, ktx.L.get("DUNKEL", "false") == "true"
    soll = {"xsettings /Net/ThemeName": L.get("GTK_THEME"), "xfwm4 /general/theme": L.get("WM_THEME"),
            "xfwm4 /general/button_layout": L.get("FENSTERKNOEPFE"),
            "xfce4-panel /panels/dark-mode": "true" if dunkel else "false"}
    if not os.path.exists("/usr/local/bin/nordlicht-mitteilungen"):   # bis 0.9.3: Banner von xfce4-notifyd
        soll["xfce4-notifyd /theme"] = L.get("GTK_THEME")
    ab = []
    for k, erwartet in soll.items():
        kanal, prop = k.split()
        ist = ktx.xfconf(kanal, prop)
        if erwartet and ist != erwartet:
            ab.append(f"{k}: „{ist}“ statt „{erwartet}“")
    return ab


@pruefung("Zufall: Hell/Dunkel-Wirbel", "konsistenz", gruppe=Z, dauer=200)
def hell_dunkel(ktx):
    z = ktx.zufall_fuer("hell_dunkel")
    if not shutil.which("nordlicht-look") or not os.environ.get("DISPLAY"):
        return
    ktx.look_daten()
    original = ktx.modus
    folge = []
    try:
        for _ in range(2 * ktx.runden + 1):
            if ktx.abgebrochen():
                break
            modus = z.choice([m for m in ("hell", "dunkel", "auto") if not folge or m != folge[-1]])
            folge.append(modus)
            subprocess.run(["nordlicht-look", "--modus", modus], timeout=45, capture_output=True)
            time.sleep(z.uniform(0.0, 1.2))
    finally:
        subprocess.run(["nordlicht-look", "--modus", original], timeout=45, capture_output=True)
    ktx.schlafen(3)
    f = sitzung_retten(ktx, "Hell/Dunkel-Wechsel " + " → ".join(folge))
    if f:
        yield f
    ab = _look_stimmt(ktx)
    if ab:
        yield Fund("mittel", "Nach schnellem Hell/Dunkel-Wechsel bleibt der Look gemischt",
                   f"Wechsel {' → '.join(folge)} → zurück auf „{original}“. Danach passen nicht mehr alle Teile.",
                   beleg="\n".join(ab) + f"\nStartwert {ktx.seed}", tipp=f"nordlicht-look --modus {original}",
                   bereich="Desktop & Looks")
    else:
        yield Fund("info", f"Hell/Dunkel-Wirbel überstanden ({len(folge)} Wechsel)", beleg=" → ".join(folge),
                   bereich="Desktop & Looks")


@pruefung("Zufall: Starten & Schließen im Takt", "zuverlaessigkeit", gruppe=Z, dauer=180)
def start_stopp(ktx):
    z = ktx.zufall_fuer("start_stopp")
    # Jede Instanz für sich (kein D-Bus-Einzelprozess): sonst übergibt ein neuer Start an die eben
    # abgewürgte Instanz, die ihren D-Bus-Namen noch hält, und endet mit Code 1 – ein Rennen im Test (0.9.3.4)
    kandidaten = [c for c in (["nordlicht-text"], ["thunar"], ["xfce4-terminal", "--disable-server"])
                  if shutil.which(c[0])]
    frueh = set()
    if not kandidaten or not os.environ.get("DISPLAY"):
        return
    vorher_rss = {n: rss(n) for n in ("xfwm4", "xfce4-panel", "plank")}
    vorher_pids = pids()
    anz = anzeige()
    abstuerze, fehlercodes, runden = [], [], 4 * ktx.runden
    try:
        for i in range(runden):
            if ktx.abgebrochen():
                break
            befehl = z.choice(kandidaten)
            vor = set(anz.fenster_liste())
            p = subprocess.Popen(befehl, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if z.random() < 0.3:
                time.sleep(z.uniform(0.05, 0.5))   # mittendrin wieder zu – noch vor dem Fenster
                beenden(p)
                frueh.add(p.pid)
                _warten(p)
                continue
            w, _ = warte_neues_fenster(anz, vor, frist=10)
            time.sleep(z.uniform(0.0, 0.6))
            if w:
                anz.schliessen_bitten(w)
            time.sleep(0.6)
            rc = p.poll()
            if rc is not None and rc < 0 and rc not in (-15, -9):     # durch ein Signal gestorben (SIGSEGV, SIGABRT …)
                abstuerze.append(f"{befehl[0]} starb an Signal {-rc}")
            elif rc not in (None, 0):
                fehlercodes.append(f"{befehl[0]} endete mit Code {rc}")
            beenden(p)
            _warten(p)
            if not laeuft("xfwm4"):
                break
    finally:
        anz.schliessen()
    time.sleep(2)
    f = sitzung_retten(ktx, f"Starten & Schließen ({runden}×)")
    if f:
        yield f
    if abstuerze:
        yield Fund("mittel", f"{len(abstuerze)} Absturz/Abstürze beim schnellen Öffnen und Schließen",
                   beleg="\n".join(abstuerze[:10]) + f"\nStartwert {ktx.seed}", kategorie="fehler")
    if fehlercodes:
        yield Fund("niedrig", f"{len(fehlercodes)}× mit Fehlercode beendet beim schnellen Öffnen und Schließen",
                   "Kein Absturz – das Programm hat sich selbst mit einem Fehler verabschiedet.",
                   beleg="\n".join(fehlercodes[:10]) + f"\nStartwert {ktx.seed}", kategorie="fehler")
    namen = {c[0] for c in kandidaten}
    reste = []
    for pid in pids() - vorher_pids:
        try:
            comm = Path(f"/proc/{pid}/comm").read_text().strip()
        except OSError:
            continue
        if comm in namen:
            if pid not in frueh:   # mitten im Start abgewürgt zählt nicht als „nach dem Schließen“
                reste.append(f"{comm} ({pid})")
            try:
                os.kill(pid, 15 if pid not in frueh else 9)
            except OSError:
                pass
    if reste:
        yield Fund("niedrig", "Prozesse bleiben nach dem Schließen hängen",
                   "Fenster zu, Programm läuft aber weiter – kostet Speicher.", beleg=", ".join(reste))
    gewachsen = []
    for n, vor in vorher_rss.items():
        nach = rss(n)
        if vor and nach and nach - vor > 15 and nach / vor > 1.25:
            gewachsen.append(f"{n}: {vor:.0f} → {nach:.0f} MiB")
    if gewachsen:
        yield Fund("niedrig", "Speicher der Oberfläche wächst beim Öffnen/Schließen",
                   "Mögliches Speicherleck – nach langer Laufzeit wird es zäh.", beleg="\n".join(gewachsen))


@pruefung("Zufall: Launchpad-Wirbel", "ui", gruppe=Z, dauer=90)
def launchpad_wirbel(ktx):
    z = ktx.zufall_fuer("launchpad_wirbel")
    if not shutil.which("nordlicht-apps") or not os.environ.get("DISPLAY"):
        return
    anz = anzeige()
    try:
        if anz.finde_klasse("nordlicht-apps"):
            return
        n = 3 + 2 * ktx.runden
        for _ in range(n):
            subprocess.run(["nordlicht-apps"], timeout=10, capture_output=True)
            time.sleep(z.uniform(0.05, 0.6))
        time.sleep(1.5)
        if anz.finde_klasse("nordlicht-apps"):   # ungerade Zahl an Aufrufen → offen
            subprocess.run(["nordlicht-apps"], timeout=10, capture_output=True)
            time.sleep(1.5)
        if anz.finde_klasse("nordlicht-apps"):
            yield Fund("mittel", "Launchpad bleibt nach schnellem Auf/Zu offen",
                       f"{n + 1} Aufrufe in schneller Folge – danach ließ es sich nicht mehr schließen.",
                       beleg=f"Startwert {ktx.seed}", kategorie="fehler", bereich="Menüleiste & Dock")
            for w in anz.finde_klasse("nordlicht-apps"):
                anz.schliessen_bitten(w)
        t0 = time.monotonic()
        subprocess.run(["nordlicht-apps"], timeout=10, capture_output=True)
        while time.monotonic() - t0 < 4 and not anz.finde_klasse("nordlicht-apps"):
            time.sleep(0.1)
        offen = bool(anz.finde_klasse("nordlicht-apps"))
        subprocess.run(["nordlicht-apps"], timeout=10, capture_output=True)
        if not offen:
            yield Fund("mittel", "Launchpad öffnet sich nach dem Wirbel nicht mehr",
                       beleg=f"{n} schnelle Aufrufe, Startwert {ktx.seed}", kategorie="fehler",
                       bereich="Menüleiste & Dock")
    finally:
        anz.schliessen()


@pruefung("Zufall: Mitteilungsflut", "ui", gruppe=Z, dauer=60)
def mitteilungsflut(ktx):
    z = ktx.zufall_fuer("mitteilungsflut")
    if not shutil.which("notify-send") or not os.environ.get("DISPLAY"):
        return
    anz = anzeige()
    try:
        n = 6 + 4 * ktx.runden
        for i in range(n):
            subprocess.run(["notify-send", "-a", "Lotse", "-t", "2500", f"Lotse-Flut {i + 1}/{n}",
                            z.choice(["Moin!", "Ahoi.", "Test läuft", "Kurz und knapp"])],
                           timeout=5, capture_output=True)
            time.sleep(z.uniform(0.0, 0.15))
        time.sleep(1)
        gleichzeitig = len(mitteilungsfenster(anz))
        if not mitteilungsdienst_da() and not mitteilungsfenster(anz):
            yield Fund("mittel", "Mitteilungsdienst stürzt bei vielen Mitteilungen ab",
                       beleg=f"{n} Mitteilungen in kurzer Folge, Startwert {ktx.seed}", kategorie="fehler",
                       bereich="Menüleiste & Dock")
            return
        t0 = time.monotonic()
        while time.monotonic() - t0 < 25 and mitteilungsfenster(anz):
            time.sleep(0.5)
        if mitteilungsfenster(anz):
            yield Fund("niedrig", "Mitteilungen bleiben nach einer Flut stehen",
                       "Nach 25 s waren noch nicht alle verschwunden (Zeitlimit war 2,5 s).",
                       beleg=f"{n} Mitteilungen", bereich="Menüleiste & Dock")
        if gleichzeitig > 8:
            yield Fund("info", f"{gleichzeitig} Mitteilungen gleichzeitig auf dem Bildschirm",
                       "Bei einer Flut stapeln sie sich – das verdeckt viel vom Bildschirm.", kategorie="ux",
                       bereich="Menüleiste & Dock")
    finally:
        anz.schliessen()
