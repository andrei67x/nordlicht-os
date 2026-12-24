"""appauswahl – Apps holen und wieder entfernen, als Kacheln (0.9.4, löst das Kontor ab).

Wird an drei Stellen benutzt:
  * Ersteinrichtung (nordlicht-einrichtung): nur auswählen, installiert wird am Ende der Einrichtung
  * Willkommen (nordlicht-willkommen) und Einstellungen → System → Apps: auswählen und gleich installieren
    bzw. entfernen, mit Fortschrittsbalken (pkexec nordlicht-kontor-install --fortschritt)

Katalog: /usr/share/nordlicht/kontor/katalog.tsv (Startpakete J/K/L wie bisher).
"""
import os
import shutil
import subprocess
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

KATALOG = Path("/usr/share/nordlicht/kontor/katalog.tsv")
INSTALL = "/usr/local/sbin/nordlicht-kontor-install"
PAKETE = [  # Kürzel im Katalog, Name, Beschreibung
    ("J", "⛵ Jolle", "Das Nötigste: PDF, Passwörter, Video, Dateien ans Handy"),
    ("K", "🚤 Kutter", "Alltag: dazu Mail, Office, Fotos, Signal"),
    ("L", "🧭 Lotse", "IT & Admins: Fernwartung, Netzwerk, Code, Container"),
]

CSS = """
.nl-aa-karte { border-radius: 14px; padding: 12px 12px 10px 12px; background-color: alpha(@theme_fg_color, 0.045);
               border: 1px solid transparent; }
.nl-aa-karte:hover { background-color: alpha(@theme_fg_color, 0.085); }
.nl-aa-karte.an { border-color: @theme_selected_bg_color; background-color: alpha(@theme_selected_bg_color, 0.13); }
.nl-aa-karte.weg { border-color: #e01b24; background-color: alpha(#e01b24, 0.10); }
.nl-aa-name { font-weight: 700; }
.nl-aa-text { font-size: 9pt; opacity: 0.72; }
.nl-aa-chip { border-radius: 999px; padding: 2px 12px; min-height: 22px; }
.nl-aa-paket { border-radius: 12px; padding: 8px 12px; }
.nl-aa-paket-text { font-size: 8.5pt; opacity: 0.7; }
.nl-aa-pille { border-radius: 999px; padding: 1px 9px; font-size: 8.5pt; font-weight: 700; }
.nl-aa-pille.ok { background-color: alpha(#2fb57c, 0.18); color: #1f9d6a; }
.nl-aa-pille.warn { background-color: alpha(#f0a020, 0.20); color: #b9720a; }
.nl-aa-pille.flat { background-color: alpha(@theme_fg_color, 0.08); }
.nl-aa-zahl { font-size: 9.5pt; opacity: 0.8; }
flowbox.nl-aa-raster flowboxchild { padding: 0; outline: none; background-color: transparent; background-image: none; }
/* helle Karte der Ersteinrichtung: feste Farben, unabhängig vom (evtl. dunklen) Look */
.nl-aa-hell .nl-aa-karte { background-color: #eef2f6; }
.nl-aa-hell .nl-aa-karte:hover { background-color: #e3e9ef; }
.nl-aa-hell .nl-aa-karte.an { border-color: #1f6fb2; background-color: #dcebf8; }
.nl-aa-hell label { color: #102a43; }
.nl-aa-hell .nl-aa-text, .nl-aa-hell .nl-aa-paket-text { color: #486581; opacity: 1; }
.nl-aa-hell .nl-aa-pille.flat { background-color: #dde5ed; }
.nl-aa-hell button { background-image: none; background-color: #e3e9ef; border: 1px solid #c9d4df; box-shadow: none;
                     text-shadow: none; }
.nl-aa-hell button:hover { background-color: #d5dee7; }
.nl-aa-hell button.suggested-action, .nl-aa-hell .nl-aa-chip:checked { background-color: #1f6fb2; border-color: #1f6fb2; }
.nl-aa-hell button.suggested-action label, .nl-aa-hell .nl-aa-chip:checked label { color: #ffffff; }
.nl-aa-hell entry { background-image: none; background-color: #ffffff; color: #102a43; border: 1px solid #c9d4df; }
.nl-aa-hell entry image { color: #627d98; }
.nl-aa-hell scrollbar slider { background-color: #9fb3c8; }
"""
_css_da = False


def _css():
    global _css_da
    if _css_da:
        return
    prov = Gtk.CssProvider()
    prov.load_from_data(CSS.encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
    _css_da = True


def katalog():
    apps = []
    try:
        zeilen = KATALOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        return apps
    for z in zeilen:
        if not z.strip() or z.startswith("#"):
            continue
        t = (z.split("\t") + [""] * 7)[:7]
        aid, kat, name, text, quelle, pakete, presets = t
        apps.append(dict(id=aid, kat=kat, name=name, text=text, quelle=quelle, pakete=pakete, presets=presets))
    return apps


def installierte():
    try:
        roh = subprocess.run(["dpkg-query", "-W", "-f=${Package} ${Status}\n"], capture_output=True, text=True,
                             timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        roh = ""
    apt = {z.split()[0] for z in roh.splitlines() if z.endswith("ok installed")}
    flat = set()
    if shutil.which("flatpak"):
        try:
            flat = set(subprocess.run(["flatpak", "list", "--app", "--columns=application"], capture_output=True,
                                      text=True, timeout=30).stdout.split())
        except (OSError, subprocess.SubprocessError):
            pass
    return apt, flat


def ist_da(app, apt, flat):
    if app["quelle"] == "flatpak":
        return app["pakete"] in flat
    if app["id"] in ("claude-desktop", "claude-code"):
        return app["id"] in apt
    erstes = app["pakete"].split()[0] if app["pakete"] else ""
    return bool(erstes) and erstes in apt


def icon_fuer(app):
    theme = Gtk.IconTheme.get_default()
    for n in (app["id"], app["pakete"].split()[0] if app["pakete"] else "",
              app["pakete"] if app["quelle"] == "flatpak" else "", app["id"].replace("-", "")):
        if n and theme.has_icon(n):
            return n
    return "application-x-executable"


def speichert():
    """Bleiben installierte Apps nach dem Neustart? (SSD ja, Stick nur mit Persistenz)"""
    if not os.path.isdir("/run/live/medium"):
        return True
    try:
        return any(os.scandir("/run/live/persistence"))
    except OSError:
        return False


def _label(text, *kl, xalign=0.0, zeilen=None):
    lab = Gtk.Label(label=text, xalign=xalign)
    for k in kl:
        lab.get_style_context().add_class(k)
    if zeilen:
        lab.set_line_wrap(True)
        lab.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lab.set_lines(zeilen)
        lab.set_ellipsize(Pango.EllipsizeMode.END)
        lab.set_max_width_chars(26)
    return lab


class AppAuswahl(Gtk.Box):
    """Kachelraster aller Katalog-Apps.

    verwalten=False: nur auswählen (Ersteinrichtung); True: installierte Apps lassen sich zum Entfernen markieren.
    bei_aenderung(auswahl:set, entfernen:set) wird nach jeder Änderung aufgerufen."""

    def __init__(self, gewaehlt=(), hell=False, verwalten=False, bei_aenderung=None, hoehe=320):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        _css()
        if hell:
            self.get_style_context().add_class("nl-aa-hell")
        self.verwalten = verwalten
        self.bei_aenderung = bei_aenderung
        self.apps = katalog()
        self.apt, self.flat = installierte()
        self.an = set(gewaehlt)
        self.weg = set()
        self.kategorie = None
        self.karten = {}

        # Startpakete
        pakete = Gtk.Box(spacing=8, homogeneous=True)
        for kz, name, text in PAKETE:
            b = Gtk.Button()
            b.get_style_context().add_class("nl-aa-paket")
            inhalt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            inhalt.pack_start(_label(name, "nl-aa-name"), False, False, 0)
            inhalt.pack_start(_label(text, "nl-aa-paket-text", zeilen=2), False, False, 0)
            b.add(inhalt)
            b.set_tooltip_text(f"Startpaket „{name[2:]}“ dazunehmen")
            b.connect("clicked", lambda _b, kz=kz: self.paket(kz))
            pakete.pack_start(b, True, True, 0)
        self.pack_start(pakete, False, False, 0)

        # Suche + Kategorien
        zeile = Gtk.Box(spacing=6)
        self.suche = Gtk.SearchEntry(placeholder_text="Apps suchen …", width_chars=18)
        self.suche.connect("search-changed", lambda *_: self.raster.invalidate_filter())
        zeile.pack_start(self.suche, False, False, 0)
        chips = Gtk.Box(spacing=4)
        erste = None
        for kat in [None] + list(dict.fromkeys(a["kat"] for a in self.apps)):
            titel = "Alle" if kat is None else kat.split(" ", 1)[-1]
            c = Gtk.RadioButton.new_with_label_from_widget(erste, titel)
            c.set_mode(False)
            c.get_style_context().add_class("nl-aa-chip")
            c.connect("toggled", lambda b, k=kat: b.get_active() and self._kategorie(k))
            erste = erste or c
            chips.pack_start(c, False, False, 0)
        chips_sw = Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER, hscrollbar_policy=Gtk.PolicyType.AUTOMATIC)
        chips_sw.add(chips)
        chips_sw.set_propagate_natural_height(True)
        zeile.pack_start(chips_sw, True, True, 0)
        self.pack_start(zeile, False, False, 0)

        # Raster
        self.raster = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=2,
                                  max_children_per_line=4, column_spacing=8, row_spacing=8, valign=Gtk.Align.START)
        self.raster.get_style_context().add_class("nl-aa-raster")
        self.raster.set_filter_func(self._filter)
        for app in self.apps:
            self.raster.add(self._karte(app))
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        sw.set_min_content_height(hoehe)
        sw.add(self.raster)
        self.pack_start(sw, True, True, 0)
        self.zahl = _label("", "nl-aa-zahl")
        self.pack_start(self.zahl, False, False, 0)
        self._zeigen()

    # ------------------------------------------------------------ Karten
    def _karte(self, app):
        da = ist_da(app, self.apt, self.flat)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.get_style_context().add_class("nl-aa-karte")
        kopf = Gtk.Box(spacing=10)
        kopf.pack_start(Gtk.Image.new_from_icon_name(icon_fuer(app), Gtk.IconSize.DND), False, False, 0)
        name = _label(app["name"], "nl-aa-name")
        name.set_ellipsize(Pango.EllipsizeMode.END)
        kopf.pack_start(name, True, True, 0)
        box.pack_start(kopf, False, False, 0)
        box.pack_start(_label(app["text"], "nl-aa-text", zeilen=2), False, False, 0)
        fuss = Gtk.Box(spacing=6)
        if da:
            fuss.pack_start(self._pille("Installiert", "ok"), False, False, 0)
        elif app["quelle"] == "claude":
            fuss.pack_start(self._pille("nicht Open Source", "warn"), False, False, 0)
        elif app["quelle"] == "flatpak":
            fuss.pack_start(self._pille("Flathub", "flat"), False, False, 0)
        knopf = Gtk.Button(halign=Gtk.Align.END)
        if da and not self.verwalten:
            knopf.set_no_show_all(True)
        knopf.connect("clicked", lambda *_: self.umschalten(app["id"]))
        fuss.pack_end(knopf, False, False, 0)
        box.pack_end(fuss, False, False, 0)
        ev = Gtk.EventBox()
        ev.add(box)
        ev.connect("button-release-event", lambda _w, e: e.button == 1 and self.umschalten(app["id"]))
        ev.app, ev.da, ev.box, ev.knopf = app, da, box, knopf
        self.karten[app["id"]] = ev
        return ev

    @staticmethod
    def _pille(text, art):
        p = _label(text, "nl-aa-pille", art)
        p.set_valign(Gtk.Align.CENTER)
        return p

    def umschalten(self, aid):
        ev = self.karten[aid]
        if ev.da:
            if not self.verwalten:
                return False
            self.weg ^= {aid}
        else:
            self.an ^= {aid}
        self._zeigen()
        return True

    def paket(self, kz):
        for a in self.apps:
            if kz in a["presets"] and not self.karten[a["id"]].da:
                self.an.add(a["id"])
        self._zeigen()

    def _zeigen(self):
        for aid, ev in self.karten.items():
            ctx = ev.box.get_style_context()
            an, weg = aid in self.an, aid in self.weg
            (ctx.add_class if an else ctx.remove_class)("an")
            (ctx.add_class if weg else ctx.remove_class)("weg")
            k = ev.knopf
            kctx = k.get_style_context()
            for c in ("suggested-action", "destructive-action"):
                kctx.remove_class(c)
            if ev.da:
                k.set_label("Wird entfernt" if weg else "Entfernen")
                if weg:
                    kctx.add_class("destructive-action")
            else:
                k.set_label("✓ Ausgewählt" if an else "Holen")
                if an:
                    kctx.add_class("suggested-action")
        n, m = len(self.an), len(self.weg)
        teile = []
        if n:
            teile.append(f"{n} App{'s' if n != 1 else ''} ausgewählt")
        if m:
            teile.append(f"{m} wird entfernt" if m == 1 else f"{m} werden entfernt")
        self.zahl.set_text(" · ".join(teile) or "Tippe auf eine Kachel, um sie auszuwählen – oder nimm ein Startpaket.")
        if self.bei_aenderung:
            self.bei_aenderung(set(self.an), set(self.weg))

    # ------------------------------------------------------------ Filter
    def _kategorie(self, kat):
        self.kategorie = kat
        self.raster.invalidate_filter()

    def _filter(self, kind):
        ev = kind.get_child()
        a = ev.app
        if self.kategorie and a["kat"] != self.kategorie:
            return False
        q = self.suche.get_text().strip().casefold()
        return not q or all(w in (a["name"] + " " + a["text"] + " " + a["kat"]).casefold() for w in q.split())

    def auswahl(self):
        return sorted(self.an)

    def entfernen(self):
        return sorted(self.weg)


class Installation(Gtk.Box):
    """Fortschritt beim Holen/Entfernen – startet pkexec nordlicht-kontor-install --fortschritt."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8, valign=Gtk.Align.CENTER)
        _css()
        self.balken = Gtk.ProgressBar()
        self.text = _label("", "nl-aa-name")
        self.detail = _label("", "nl-aa-text")
        self.detail.set_ellipsize(Pango.EllipsizeMode.END)
        for w in (self.text, self.balken, self.detail):
            self.pack_start(w, False, False, 0)
        self._puls = 0

    def starten(self, holen, entfernen, fertig):
        """fertig(ok:bool, text:str) läuft im GTK-Hauptfaden."""
        cmd = ["pkexec", INSTALL, "--fortschritt"]
        if entfernen:
            cmd += ["--entfernen", *entfernen, "--"]
        cmd += list(holen)
        self.text.set_text("Warte auf dein Passwort …")
        self.detail.set_text("")
        self.balken.set_fraction(0.0)
        self._puls = GLib.timeout_add(120, lambda: self.balken.pulse() or True)

        def lauf():
            ok, ende, letzte = False, "", ""
            try:
                p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            except OSError as e:
                GLib.idle_add(self._fertig, fertig, False, f"Konnte nicht starten: {e}")
                return
            for zeile in p.stdout:
                zeile = zeile.rstrip()
                if zeile.startswith("@nl schritt "):
                    GLib.idle_add(self.text.set_text, zeile[12:])
                elif zeile.startswith("@nl ende "):
                    art, _, rest = zeile[9:].partition(" ")
                    ok, ende = art == "ok", rest
                elif zeile.strip():
                    letzte = zeile.strip()[:160]
                    GLib.idle_add(self.detail.set_text, letzte)
            rc = p.wait()
            if rc in (126, 127) and not ende:   # pkexec: abgebrochen bzw. nicht erlaubt
                GLib.idle_add(self._fertig, fertig, False, "Abgebrochen – ohne Passwort geht es nicht.")
                return
            GLib.idle_add(self._fertig, fertig, ok and rc == 0, ende or letzte or f"Fehlercode {rc}")

        threading.Thread(target=lauf, daemon=True).start()

    def _fertig(self, fertig, ok, text):
        if self._puls:
            GLib.source_remove(self._puls)
            self._puls = 0
        self.balken.set_fraction(1.0 if ok else 0.0)
        self.text.set_text("Fertig ✅" if ok else "Hat nicht ganz geklappt")
        self.detail.set_text(text)
        fertig(ok, text)
        return False
