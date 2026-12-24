"""Logik & Doppeltes – Apps, die dasselbe tun, Dienste, die sich in die Quere kommen, und Einstellungen,
die sich widersprechen (z.B. http- und https-Links in verschiedenen Browsern). Still, ändert nichts."""
import os
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from kern import Fund, pruefung

L = "logik"

# Aufgabe → (Erkennung über Desktop-Kategorien, MIME-Typ als Prüfstein für die Standard-App)
def _video(m):
    return any(x.startswith("video/") for x in m)


def _audio(m):
    return any(x.startswith("audio/") for x in m)


FUNKTIONEN = [
    # Code-Editoren/IDEs (Development) zählen nicht als zweiter Texteditor
    ("Texteditoren", lambda k, m: "TextEditor" in k and "Development" not in k and "IDE" not in k, "text/plain"),
    ("Dateimanager", lambda k, m: "FileManager" in k, "inode/directory"),
    ("Terminals", lambda k, m: "TerminalEmulator" in k, None),
    ("Webbrowser", lambda k, m: "WebBrowser" in k, "x-scheme-handler/https"),
    ("E-Mail-Programme", lambda k, m: "Email" in k, "x-scheme-handler/mailto"),
    # Browser und Grafikprogramme können PDF öffnen, sind aber keine PDF-Betrachter
    ("PDF-Betrachter", lambda k, m: "application/pdf" in m and "Viewer" in k and "WebBrowser" not in k,
     "application/pdf"),
    ("Bildbetrachter", lambda k, m: "Viewer" in k and "Graphics" in k and "WebBrowser" not in k
     and any(x.startswith("image/") for x in m) and "application/pdf" not in m, "image/jpeg"),
    ("Musikplayer", lambda k, m: "Player" in k and _audio(m) and not _video(m), "audio/mpeg"),
    ("Videoplayer", lambda k, m: "Player" in k and _video(m), "video/mp4"),
    ("Packprogramme", lambda k, m: "Archiving" in k or "Compression" in k, "application/zip"),
    ("Taschenrechner", lambda k, m: "Calculator" in k, None),
    ("Systemmonitore", lambda k, m: "Monitor" in k and "System" in k, None),
    ("Textverarbeitungen", lambda k, m: "WordProcessor" in k, None),
    ("Brennprogramme", lambda k, m: "DiscBurning" in k, None),
]

# Nordlicht-Werkzeug → Desktop-IDs, die dasselbe anbieten (dann gibt es zwei Wege zum selben Ziel)
NORDLICHT_GEGENSTUECKE = {
    "nordlicht-look.desktop": ("Looks", ["xfce-ui-settings", "xfce4-appearance-settings"]),
    "nordlicht-anzeige.desktop": ("Anzeige", ["xfce-display-settings", "arandr"]),
    "nordlicht-foto.desktop": ("Bildschirmfoto", ["screenshooter", "flameshot", "gnome-screenshot", "spectacle"]),
    "nordlicht-apps.desktop": ("Launchpad", ["appfinder", "rofi", "ulauncher", "albert"]),
    "nordlicht-heimnetz.desktop": ("Heimnetz/Firewall", ["gufw", "firewall-config"]),
    "nordlicht-kontor.desktop": ("Apps holen", ["org.gnome.software", "gnome-software", "plasma-discover",
                                                    "mintinstall"]),
    "nordlicht-aktualisieren.desktop": ("Updates", ["update-manager", "software-properties-gtk", "mintupdate"]),
    "nordlicht-widgets.desktop": ("Widgets", ["conky-manager", "gnome-extensions"]),
}

# Rollen in der Sitzung – zwei gleichzeitig kommen sich in die Quere
ROLLEN = {
    "Mitteilungsdienste": ["nordlicht-mitteilungen", "xfce4-notifyd", "dunst", "notification-daemon", "mako", "notify-osd", "swaync"],
    "Passwort-Abfragen (Polkit)": ["polkit-mate-authentication-agent-1", "polkit-gnome-authentication-agent-1",
                                   "lxpolkit", "xfce-polkit", "polkit-kde-authentication-agent-1"],
    "Energieverwaltungen": ["xfce4-power-manager", "mate-power-manager", "gnome-power-manager"],
    "Zwischenablage-Verwalter": ["xfce4-clipman", "clipman", "parcellite", "copyq", "diodon", "clipit", "greenclip"],
    "Bildschirmsperren": ["light-locker", "xscreensaver", "xfce4-screensaver", "xss-lock"],
    "Docks": ["plank", "docky", "cairo-dock", "latte-dock"],
    "Netzwerk-Symbole": ["nm-applet", "nm-tray"],
    "Lautstärke-Symbole": ["pasystray", "volumeicon", "pnmixer"],
    "Bluetooth-Symbole": ["blueman-applet", "blueberry-tray"],
    "Compositoren": ["picom", "compton", "xcompmgr"],
}
# Menüleisten-Erweiterungen, von denen eine reicht
EINMALIG = {"clock": "Uhr", "systray": "Statusbereich", "pulseaudio": "Lautstärke", "power-manager-plugin": "Akku",
            "battery": "Akku", "notification-plugin": "Mitteilungen", "weather": "Wetter",
            "applicationsmenu": "Anwendungsmenü", "whiskermenu": "Anwendungsmenü"}
GLEICHE_AUFGABE = [({"power-manager-plugin", "battery"}, "Akku-Anzeigen"),
                   ({"applicationsmenu", "whiskermenu"}, "Anwendungsmenüs")]


def gio():
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
        return Gio
    except (ImportError, ValueError):
        return None


def sichtbare_apps():
    Gio = gio()
    if Gio is None:
        return []
    return [a for a in Gio.AppInfo.get_all() if a.should_show() and isinstance(a, Gio.DesktopAppInfo)]


def app_da(Gio, desktop_id):
    """PyGObject wirft bei unbekannter ID statt None zurückzugeben."""
    try:
        return Gio.DesktopAppInfo.new(desktop_id) is not None
    except (TypeError, ValueError):
        return False


def paket_von(app):
    pfad = app.get_filename() or ""
    if not pfad:
        return ""
    try:
        import subprocess
        aus = subprocess.run(["dpkg", "-S", pfad], capture_output=True, text=True, timeout=10).stdout
        return aus.split(":")[0].strip() if aus else ("Flatpak" if "flatpak" in pfad else "")
    except (OSError, subprocess.SubprocessError):
        return ""


def standard(ktx, mime):
    """Desktop-ID der Standard-App für einen MIME-Typ – direkt aus mimeapps.list über Gio (braucht kein xdg-mime).
    Zeigt der Eintrag auf eine App, die es nicht mehr gibt, kommt der rohe Name zurück."""
    Gio = gio()
    if Gio is None:
        return ""
    try:
        if mime.startswith("x-scheme-handler/"):
            app = Gio.AppInfo.get_default_for_uri_scheme(mime.split("/", 1)[1])
        else:
            app = Gio.AppInfo.get_default_for_type(mime, False)
    except Exception:  # noqa: BLE001 – Gio wirft je nach Version unterschiedlich
        app = None
    if app is not None:
        return app.get_id() or ""
    return roher_standard(ktx, mime)


def roher_standard(ktx, mime):
    """Eintrag aus [Default Applications] – auch wenn die App fehlt (Gio verschweigt das)."""
    import configparser
    for pfad in [ktx.home / ".config/mimeapps.list", ktx.home / ".local/share/applications/mimeapps.list"]:
        cp = configparser.ConfigParser(interpolation=None, strict=False)
        cp.optionxform = str
        try:
            cp.read(pfad, encoding="utf-8")
        except (OSError, configparser.Error):
            continue
        if cp.has_option("Default Applications", mime):
            return cp.get("Default Applications", mime).split(";")[0].strip()
    return ""


def eigene_prozesse(uid):
    """Basisnamen der Programme, die unter diesem Konto laufen (aus der Befehlszeile, nicht kürzbar)."""
    namen = set()
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            if os.stat(f"/proc/{p}").st_uid != uid:
                continue
            teile = [t.decode(errors="replace") for t in Path(f"/proc/{p}/cmdline").read_bytes().split(b"\0") if t]
        except OSError:
            continue
        if not teile:
            continue
        name = os.path.basename(teile[0])
        if re.match(r"python3?(\.\d+)?$", name):   # Python-Programme: das Skript zählt, nicht python3
            skript = next((t for t in teile[1:] if not t.startswith("-")), "")
            name = os.path.basename(skript) or name
        namen.add(name)
    return namen


KEINE_KONKURRENZ = {"conky.desktop"}


def _im_terminal(app):
    try:
        return bool(app.get_boolean("Terminal"))
    except (AttributeError, TypeError):
        return False


@pruefung("Apps mit gleicher Aufgabe", L)
def gleiche_aufgabe(ktx):
    # Kommandozeilen-Werkzeuge (htop, btop, mc …) laufen im Terminal und machen den grafischen Apps keine
    # Konkurrenz; conky ist die Widget-Technik und kein Systemmonitor zum Öffnen
    # Von Nordlicht ausgeblendete Apps (Mousepad nach 0.9.4, Xfce-Helfer) stehen nirgends – keine Konkurrenz
    try:
        sys.path.insert(0, "/usr/local/lib/nordlicht/ui")
        import appsorte
        versteckt = appsorte.ausgeblendet
    except ImportError:
        versteckt = lambda _a: False  # noqa: E731
    apps = [a for a in sichtbare_apps() if not _im_terminal(a) and a.get_id() not in KEINE_KONKURRENZ
            and not versteckt(a)]
    for name, erkennen, mime in FUNKTIONEN:
        treffer = []
        for a in apps:
            kat = set((a.get_categories() or "").split(";"))
            mimes = set(a.get_supported_types() or [])
            if erkennen(kat, mimes):
                treffer.append(a)
        if len(treffer) < 2:
            continue
        std = standard(ktx, mime) if mime else ""
        zeilen = [f"{a.get_display_name()} ({a.get_id()}"
                  + (f", Paket {paket_von(a)}" if paket_von(a) else "") + ")"
                  + ("  ← Standard" if std and a.get_id() == std else "") for a in treffer]
        yield Fund("info" if name in ("Webbrowser", "Terminals") else "niedrig",
                   f"{len(treffer)} {name}: " + ", ".join(a.get_display_name() for a in treffer[:4]),
                   "Mehrere Apps für dieselbe Aufgabe – im Launchpad und bei „Öffnen mit“ weiß man nicht, welche "
                   "gemeint ist, und Updates kosten doppelt Platz.", beleg="\n".join(zeilen),
                   tipp="Die überflüssige unter Einstellungen → Apps holen entfernen (oder mit sudo apt remove PAKET).",
                   bereich="Kontor & Apps")


def kontor_pakete():
    """Pakete aus dem Katalog von „Apps holen“ – wer sie dort holt, will sie bewusst zusätzlich."""
    raus = set()
    try:
        with open("/usr/share/nordlicht/kontor/katalog.tsv", encoding="utf-8") as f:
            for z in f:
                t = z.rstrip("\n").split("\t")
                if len(t) > 5 and t[4] == "apt":
                    raus.update(t[5].split())
    except OSError:
        pass
    return raus


@pruefung("Zwei Wege zum selben Ziel", L)
def nordlicht_doppelt(ktx):
    ids = {(a.get_id() or "").lower(): a for a in sichtbare_apps()}
    angebot = kontor_pakete()
    for nl_id, (aufgabe, andere) in NORDLICHT_GEGENSTUECKE.items():
        if nl_id not in ids:
            continue
        doppelt = [a for i, a in ids.items() if i != nl_id and any(x in i for x in andere)
                   and paket_von(a) not in angebot]
        if doppelt:
            yield Fund("niedrig", f"{aufgabe}: Nordlicht-Werkzeug und {doppelt[0].get_display_name()} nebeneinander",
                       "Beide sind sichtbar und tun im Kern dasselbe. Was man im einen einstellt, kann das andere "
                       "wieder überschreiben.", beleg="\n".join([f"{ids[nl_id].get_display_name()} ({nl_id})"]
                                                               + [f"{a.get_display_name()} ({a.get_id()})" for a in doppelt]),
                       tipp="Das Gegenstück ausblenden (Starter mit NoDisplay=true nach ~/.local/share/applications "
                       "kopieren) – so wie Nordlicht es schon mit dem Xfce-Bildschirmfoto macht.",
                       kategorie=L, bereich="Kontor & Apps")


@pruefung("Dienste, die sich in die Quere kommen", L)
def rollen(ktx):
    laufend = eigene_prozesse(ktx.uid)
    for rolle, programme in ROLLEN.items():
        an = [p for p in programme if p in laufend]
        if len(an) >= 2:
            yield Fund("mittel", f"Zwei {rolle} laufen gleichzeitig: {', '.join(an)}",
                       "Sie streiten sich um dieselbe Aufgabe – doppelte Fenster, Symbole oder Abfragen, oder mal "
                       "der eine, mal der andere.", beleg=", ".join(an),
                       tipp="Den überflüssigen aus dem Autostart nehmen (Einstellungen → Sitzung und Startverhalten).",
                       bereich="Menüleiste & Dock")
    if ktx.xfconf("xfwm4", "/general/use_compositing") != "false" and any(p in laufend for p in ROLLEN["Compositoren"]):
        yield Fund("mittel", "Zwei Compositoren: xfwm4 und " + next(p for p in ROLLEN["Compositoren"] if p in laufend),
                   "Doppelte Schatten, Flackern oder schwarze Flächen.", tipp="Einen davon ausschalten.",
                   bereich="Desktop & Looks")


@pruefung("Menüleiste: doppelte Elemente", L)
def leiste_doppelt(ktx):
    rc, aus = ktx.lauf("xfconf-query", "-c", "xfce4-panel", "-p", "/plugins", "-l", "-v")
    if rc != 0:
        return
    art = {m.group(1): m.group(2).strip() for z in aus.splitlines()
           for m in [re.match(r"/plugins/plugin-(\d+)\s+(\S+)", z)] if m}
    # nur Elemente zählen, die wirklich in einer Leiste stecken (alte Einträge bleiben sonst liegen)
    rc, panels = ktx.lauf("xfconf-query", "-c", "xfce4-panel", "-l")
    ids = []
    for prop in panels.splitlines():
        if re.match(r"/panels/panel-\d+/plugin-ids$", prop.strip()):
            rc, werte = ktx.lauf("xfconf-query", "-c", "xfce4-panel", "-p", prop.strip())
            ids += re.findall(r"^\s*(\d+)\s*$", werte, re.M)
    typen = [art[i] for i in ids if i in art] if ids else list(art.values())
    zaehler = defaultdict(int)
    for t in typen:
        zaehler[t] += 1
    doppelt = [f"{EINMALIG[t]} ({t}) {n}×" for t, n in zaehler.items() if t in EINMALIG and n > 1]
    for gruppe, name in GLEICHE_AUFGABE:
        da = [t for t in gruppe if zaehler.get(t)]
        if len(da) > 1:
            doppelt.append(f"{name}: {', '.join(da)}")
    laufend = eigene_prozesse(ktx.uid)
    if zaehler.get("pulseaudio") and any(p in laufend for p in ROLLEN["Lautstärke-Symbole"]):
        doppelt.append("Lautstärke: Menüleisten-Regler und " + next(p for p in ROLLEN["Lautstärke-Symbole"] if p in laufend))
    if doppelt:
        yield Fund("niedrig", "Menüleiste zeigt manches doppelt",
                   "Zwei Uhren, zwei Akku- oder Lautstärke-Anzeigen kosten Platz und verwirren.",
                   beleg="\n".join(doppelt), tipp="Rechtsklick auf die Menüleiste → Leiste → Elemente.",
                   bereich="Menüleiste & Dock")


@pruefung("Dock: doppelte Kacheln", L)
def dock_doppelt(ktx):
    ordner = ktx.home / ".config/plank/dock1/launchers"
    ziele = defaultdict(list)
    for f in ordner.glob("*.dockitem"):
        m = re.search(r"Launcher=file://(\S+)", f.read_text(errors="replace"))
        if m:
            ziele[Path(m.group(1)).name].append(f.name)
    doppelt = [f"{z}: {', '.join(v)}" for z, v in ziele.items() if len(v) > 1]
    if doppelt:
        yield Fund("niedrig", "Dieselbe App liegt mehrfach im Dock", beleg="\n".join(doppelt),
                   tipp="Eine der Kacheln aus dem Dock ziehen.", bereich="Menüleiste & Dock")


@pruefung("Standard-Apps passen zusammen", L)
def standard_apps(ktx):
    Gio = gio()
    if Gio is None:
        return
    paare = [("x-scheme-handler/http", "x-scheme-handler/https", "http- und https-Links öffnen in verschiedenen Browsern",
              "mittel"),
             ("image/jpeg", "image/png", "JPG- und PNG-Bilder öffnen in verschiedenen Programmen", "niedrig"),
             ("text/plain", "text/markdown", "Text- und Markdown-Dateien öffnen in verschiedenen Editoren", "info"),
             ("video/mp4", "video/x-matroska", "MP4- und MKV-Videos öffnen in verschiedenen Playern", "niedrig")]
    for a, b, titel, schwere in paare:
        sa, sb = standard(ktx, a), standard(ktx, b)
        if sa and sb and sa != sb:
            yield Fund(schwere, titel, "Für ähnliche Dateien sind unterschiedliche Standard-Apps eingestellt – "
                       "das wirkt zufällig.", beleg=f"{a} → {sa}\n{b} → {sb}",
                       tipp="Einstellungen → Standardanwendungen.", bereich="Kontor & Apps")
    tot = []
    for mime in ("text/plain", "inode/directory", "application/pdf", "image/jpeg", "x-scheme-handler/https",
                 "audio/mpeg", "video/mp4", "application/zip"):
        s = roher_standard(ktx, mime)  # Gio würde still auf eine andere App ausweichen
        if s and not app_da(Gio, s):
            tot.append(f"{mime} → {s} (nicht installiert)")
    if tot:
        yield Fund("mittel", f"{len(tot)} Standard-App(s) gibt es nicht mehr",
                   "Ein Doppelklick auf solche Dateien öffnet nichts oder fragt jedes Mal neu.",
                   beleg="\n".join(tot), tipp="Einstellungen → Standardanwendungen neu wählen.", bereich="Kontor & Apps")
    ordner = standard(ktx, "inode/directory")
    if ordner and "thunar" not in ordner.lower() and "nautilus" not in ordner.lower() \
            and "nemo" not in ordner.lower() and "pcmanfm" not in ordner.lower():
        yield Fund("mittel", f"Ordner öffnen sich in {ordner.replace('.desktop', '')}",
                   "Ein anderes Programm (oft ein Code-Editor oder Archivprogramm) hat sich als Standard für Ordner "
                   "eingetragen – „Ordner öffnen“ landet dann nicht im Dateimanager.",
                   beleg=f"inode/directory → {ordner}", tipp="xdg-mime default thunar.desktop inode/directory",
                   bereich="Kontor & Apps")


def starter_ohne_programm(ktx):
    """Starter, deren Programm fehlt. Gio und das Xfce-Menü (garcon prüft TryExec und Exec) blenden sie
    stillschweigend aus – darum die .desktop-Dateien selbst lesen (eigene zuerst, die verdecken gleichnamige
    Systemstarter). Liefert (Name, Programm, Datei)."""
    ordner = [ktx.home / ".local/share/applications"]
    ordner += [Path(d) / "applications" for d in
               (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if d]
    ordner += [Path("/var/lib/flatpak/exports/share/applications")]
    gesehen = set()
    for o in ordner:
        for f in sorted(o.glob("*.desktop")) if o.is_dir() else []:
            if f.name in gesehen:
                continue
            gesehen.add(f.name)
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            kopf = text.split("[Desktop Action", 1)[0]
            werte = dict(re.findall(r"^([A-Za-z]+)=(.*)$", kopf, re.M))
            if werte.get("Type", "Application") != "Application" \
                    or werte.get("NoDisplay", "").lower() == "true" or werte.get("Hidden", "").lower() == "true":
                continue
            probe = werte.get("TryExec") or (werte.get("Exec") or "").strip()
            teile = [t for t in probe.split() if "=" not in t or t.startswith("/")]  # env FOO=bar … überspringen
            if teile and teile[0] == "env":
                teile = [t for t in teile[1:] if "=" not in t]
            exe = teile[0].strip('"') if teile else ""
            if not exe or exe in ("sh", "bash", "flatpak") or exe.startswith("%"):
                continue
            if not shutil.which(exe) and not Path(exe).exists():
                yield werte.get("Name", f.stem), exe, f


# Xfce-Standardkürzel für Programme, die Nordlicht bewusst nicht mitliefert – keine Fehler
STANDARD_OHNE_PROGRAMM = {"orca"}


@pruefung("Starter und Kürzel ohne Ziel", L)
def ohne_ziel(ktx):
    eigene, reste = [], []
    for name, exe, f in starter_ohne_programm(ktx):
        # Nordlicht-Starter und eigene Starter sollten funktionieren; liegengebliebene Debian-Starter
        # (z.B. vim.desktop ohne vim) sind nur Überbleibsel – Launchpad, Dock und Xfce-Menü zeigen sie nicht
        if f.name.startswith("nordlicht") or ktx.home in f.parents:
            eigene.append(f"{name}: {exe}  ({f})")
        else:
            reste.append(f"{name}: {exe}")
    if eigene:
        yield Fund("niedrig", f"{len(eigene)} Starter ohne Programm",
                   "Das Programm dahinter fehlt. Launchpad, Dock und Xfce-Menü blenden den Starter deshalb aus – "
                   "die App ist so nicht erreichbar.",
                   beleg="\n".join(eigene[:15]), tipp="Paket neu installieren oder den Starter entfernen.",
                   bereich="Kontor & Apps")
    if reste:
        yield Fund("info", f"{len(reste)} übrig gebliebene Starter (werden ausgeblendet)",
                   "Ein Paket liefert einen Starter für ein Programm mit, das nicht installiert ist. Launchpad, Dock "
                   "und Xfce-Menü zeigen ihn nicht an – ohne Folgen.", beleg="\n".join(reste[:15]),
                   bereich="Kontor & Apps")
    rc, aus = ktx.lauf("xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-l", "-v")
    kaputt = []
    for z in aus.splitlines():
        teile = z.split(None, 1)
        if len(teile) < 2 or not teile[0].startswith("/commands/custom/") or teile[0].endswith("override"):
            continue
        befehl = teile[1].split()[0] if teile[1].split() else ""
        if befehl and befehl not in STANDARD_OHNE_PROGRAMM and not shutil.which(befehl) \
                and not Path(befehl).exists():
            kaputt.append(f"{teile[0].rsplit('/', 1)[-1]} → {teile[1]}")
    if kaputt:
        yield Fund("mittel", f"{len(kaputt)} Tastenkürzel ruf{'en' if len(kaputt) > 1 else 't'} fehlende Programme",
                   "Die Taste tut nichts – meist nach dem Entfernen einer App.", beleg="\n".join(kaputt[:12]),
                   tipp="Einstellungen → Tastatur → Tastenkürzel.", kategorie=L)


@pruefung("Launchpad-Ordnung", L)
def launchpad_ordnung(ktx):
    Gtk = None
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
    except (ImportError, ValueError):
        pass
    thema = Gtk.IconTheme.get_default() if Gtk else None
    ohne_kat, ohne_symbol = [], []
    allgemein = {"", "GTK", "GNOME", "Qt", "KDE", "XFCE", "X-XFCE", "Utility"}
    for a in sichtbare_apps():
        kat = {k for k in (a.get_categories() or "").split(";") if k}
        if not kat - allgemein:
            ohne_kat.append(a.get_display_name())
        icon = a.get_icon()
        if thema and icon is not None:
            namen = icon.get_names() if hasattr(icon, "get_names") else []
            if namen and not any(thema.has_icon(n) for n in namen) and not any(Path(n).exists() for n in namen):
                ohne_symbol.append(f"{a.get_display_name()} ({namen[0]})")
        elif icon is None:
            ohne_symbol.append(f"{a.get_display_name()} (kein Symbol angegeben)")
    if len(ohne_kat) >= 3:
        yield Fund("niedrig", f"{len(ohne_kat)} Apps landen unter „Sonstiges“",
                   "Ohne passende Kategorie lassen sie sich im Launchpad schwer finden.",
                   beleg=", ".join(sorted(ohne_kat)[:25]), kategorie="ux", bereich="Kontor & Apps")
    if ohne_symbol:
        yield Fund("niedrig", f"{len(ohne_symbol)} App(s) ohne Symbol im Launchpad",
                   "Sie erscheinen mit einem leeren Platzhalter – sieht kaputt aus.",
                   beleg="\n".join(ohne_symbol[:15]), kategorie=L, bereich="Kontor & Apps")
