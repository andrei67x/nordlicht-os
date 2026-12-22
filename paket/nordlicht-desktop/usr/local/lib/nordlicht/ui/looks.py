"""Nordlicht Looks – Auswahlfenster (Leuchtsignal-Stil). Aufgerufen von `nordlicht-look` ohne Option.
Angewendet wird über die Kommandozeile von nordlicht-look (--anwenden, --speichern, --importieren)."""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/usr/local/lib/nordlicht/ui")
import nlui  # noqa: E402
from nlui import GdkPixbuf_laden, GLib, Gtk  # noqa: E402

SYS = Path("/usr/share/nordlicht/looks")
EIGEN = Path.home() / ".local/share/nordlicht/looks"
STATE = Path.home() / ".config/nordlicht"


def lies_look(f):
    werte = {}
    for z in f.read_text(encoding="utf-8", errors="replace").splitlines():
        z = z.strip()
        if not z or z.startswith("#") or "=" not in z:
            continue
        k, v = z.split("=", 1)
        werte[k.strip()] = v.strip().strip('"')
    return werte


def theme_da(name):
    return bool(name) and any((d / name).is_dir() for d in (Path("/usr/share/themes"), Path.home() / ".themes",
                                                           Path.home() / ".local/share/themes"))


def looks():
    alle = {}
    for d in (SYS, EIGEN):   # eigene überschreiben gleichnamige
        if d.is_dir():
            for f in d.glob("*.look"):
                w = lies_look(f)
                if w.get("VERSTECKT", "").lower() in ("1", "true", "ja"):
                    alle.pop(f.stem, None)
                    continue
                w["_eigen"] = d == EIGEN
                alle[f.stem] = w
    liste = [(k, w) for k, w in alle.items() if theme_da(w.get("GTK_THEME", ""))]

    def rang(e):
        try:
            return (0, int(e[1].get("REIHENFOLGE", "")), e[0])
        except ValueError:
            return (1, 0, e[0])
    return sorted(liste, key=rang)


def aktiv():
    try:
        return (STATE / "look").read_text().strip() or "hanse"
    except OSError:
        return "hanse"


def modus():
    try:
        m = (STATE / "look-modus").read_text().strip()
        return m if m in ("hell", "dunkel", "auto") else "dunkel"
    except OSError:
        return "dunkel"


# Icon-Stile: (id, Name, Icon-Theme mit den Motiven). Tag/Nacht folgt dem Look, nordlicht-look --icons wählt.
ICON_STILE = [("leuchtsignal", "Leuchtsignal", "Nordlicht"), ("glanz", "Glanz", "Nordlicht-Glanz"),
              ("werkbank", "Werkbank", "Nordlicht-Werkbank"), ("speicherstadt", "Speicherstadt", "Nordlicht-Speicherstadt")]
ICON_PROBEN = ["org.xfce.filemanager", "org.xfce.terminal", "nordlicht-kontor"]


def icon_stil():
    try:
        s = (STATE / "icon-stil").read_text().strip()
    except OSError:
        s = ""
    return s if s in {i for i, _n, _t in ICON_STILE} else "leuchtsignal"


def ist_dunkel():
    """Aktuelle Phase des Looks (nordlicht-look merkt sie sich), sonst der gewählte Modus."""
    try:
        return (Path.home() / ".cache/nordlicht/look-phase").read_text().strip().endswith(":dunkel")
    except OSError:
        return modus() == "dunkel"


def icon_probe(theme, name, nacht, groesse=26):
    if nacht and theme != "Nordlicht":
        theme += "-Nacht"
    pfad = Path("/usr/share/icons") / theme / "scalable/apps" / f"{name}.svg"
    try:
        return nlui.GdkPixbuf.Pixbuf.new_from_file_at_size(str(pfad), groesse, groesse) if pfad.exists() else None
    except GLib.Error:
        return None


class Looks(nlui.Fenster):
    def __init__(self):
        super().__init__("Welcher Look darf's sein?", "nordlicht-looks",
                         "Farben, Fenster, Dock und Hintergrund – mit einem Klick.", breite=820, hoehe=680,
                         wmname="nordlicht-looks", fenstertitel="Nordlicht Looks", rollen=False)
        self.gewaehlt = aktiv()
        self.raster = nlui.klassen(Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                               max_children_per_line=3, min_children_per_line=2,
                                               column_spacing=12, row_spacing=12), "nl-raster")
        self.inhalt.pack_start(self.scroll(self.raster, 420), True, True, 0)

        self.modus_zeile = Gtk.Box(spacing=10, margin_top=6)
        self.modus_zeile.pack_start(nlui.label("Fenster:", "nl-zeile-titel", umbruch=False), False, False, 0)
        self.modus_knoepfe = {}
        erster = None
        for m, text in (("hell", "☀️ Hell"), ("dunkel", "🌙 Dunkel"), ("auto", "🌗 Automatisch")):
            b = Gtk.RadioButton.new_with_label_from_widget(erster, text)
            b.set_mode(False)
            erster = erster or b
            self.modus_zeile.pack_start(b, False, False, 0)
            self.modus_knoepfe[m] = b
        self.modus_knoepfe[modus()].set_active(True)
        self.modus_zeile.pack_start(nlui.label("Automatisch: abends dunkel, morgens hell", "nl-klein", umbruch=False),
                                    False, False, 6)
        self.modus_zeile.set_no_show_all(True)
        self.inhalt.pack_start(self.modus_zeile, False, False, 0)

        # Icon-Stil – unabhängig vom Look, wird sofort angewendet
        self.icon_zeile = Gtk.Box(spacing=8, margin_top=4)
        self.icon_zeile.pack_start(nlui.label("Icons:", "nl-zeile-titel", umbruch=False), False, False, 0)
        self.icon_knoepfe = {}
        erster = None
        nacht = ist_dunkel()
        for sid, name, theme in ICON_STILE:
            if not (Path("/usr/share/icons") / theme).is_dir():
                continue
            b = Gtk.RadioButton.new_from_widget(erster)
            b.set_mode(False)
            b.set_tooltip_text(f"Icon-Stil {name}")
            erster = erster or b
            inhalt = Gtk.Box(spacing=3)
            for probe in ICON_PROBEN:
                pb = icon_probe(theme, probe, nacht)
                if pb is not None:
                    inhalt.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            inhalt.pack_start(nlui.label(name, umbruch=False), False, False, 4)
            b.add(inhalt)
            self.icon_zeile.pack_start(b, False, False, 0)
            self.icon_knoepfe[sid] = b
        if icon_stil() in self.icon_knoepfe:
            self.icon_knoepfe[icon_stil()].set_active(True)
        for sid, b in self.icon_knoepfe.items():
            b.connect("toggled", self._icon_stil, sid)
        if len(self.icon_knoepfe) > 1:
            self.inhalt.pack_start(self.icon_zeile, False, False, 0)

        self.knopf("Importieren …", self.importieren, links=True)
        self.knopf("Aktuellen speichern …", self.speichern, links=True)
        self.knopf("Schließen", self.close)
        self.anwenden_knopf = self.knopf("Anwenden", self.anwenden, haupt=True)
        self.spinner = Gtk.Spinner()
        self.knoepfe.pack_start(self.spinner, False, False, 0)
        self.knoepfe.reorder_child(self.spinner, 0)
        self.fuellen()

    def fuellen(self):
        for k in self.raster.get_children():
            self.raster.remove(k)
        self.karten = {}
        akt = aktiv()
        for lid, w in looks():
            karte = nlui.klassen(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6), "nl-karte")
            bild = Gtk.Image()
            pb = GdkPixbuf_laden(w.get("VORSCHAU", ""), 232, 145)
            if pb is not None:
                bild.set_from_pixbuf(pb)
            else:
                bild = nlui.icon("nordlicht-looks", 96)
                bild.set_size_request(232, 145)
            karte.pack_start(bild, False, False, 0)
            kopf = Gtk.Box(spacing=6)
            kopf.pack_start(nlui.label(w.get("NAME", lid), "nl-zeile-titel", umbruch=False), False, False, 0)
            if lid == akt:
                kopf.pack_end(nlui.pille("aktiv", "ok"), False, False, 0)
            elif w.get("_eigen"):
                kopf.pack_end(nlui.pille("eigener"), False, False, 0)
            karte.pack_start(kopf, False, False, 0)
            karte.pack_start(nlui.label(w.get("BESCHREIBUNG", ""), "nl-zeile-text", breite=30), False, False, 0)
            ev = Gtk.EventBox()
            ev.add(karte)
            ev.connect("button-press-event", self._klick, lid)
            self.raster.add(ev)
            self.karten[lid] = (karte, w)
        if self.gewaehlt not in self.karten and self.karten:
            self.gewaehlt = next(iter(self.karten))
        self.raster.show_all()
        self.markieren()

    def _icon_stil(self, knopf, sid):
        if not knopf.get_active():
            return
        name = next(n for i, n, _t in ICON_STILE if i == sid)
        self.untertitel(f"Icons „{name}“ werden angewendet …")
        nlui.hintergrund(lambda: subprocess.run(["nordlicht-look", "--icons", sid], capture_output=True, text=True,
                                                timeout=60), self._icons_fertig)

    def _icons_fertig(self, erg):
        if isinstance(erg, Exception) or erg.returncode != 0:
            fehler = str(erg) if isinstance(erg, Exception) else (erg.stderr or erg.stdout).strip()[-300:]
            self.melden("Das hat nicht geklappt", GLib.markup_escape_text(fehler), "dialog-error")
            self.untertitel("Farben, Fenster, Dock und Hintergrund – mit einem Klick.")
        else:
            self.untertitel(erg.stdout.strip().splitlines()[-1] if erg.stdout.strip() else "Icons umgestellt.")
        return False

    def _klick(self, _w, ev, lid):
        self.gewaehlt = lid
        self.markieren()
        if ev.type == nlui.Gdk.EventType._2BUTTON_PRESS:
            self.anwenden()

    def markieren(self):
        for lid, (karte, w) in self.karten.items():
            ctx = karte.get_style_context()
            (ctx.add_class if lid == self.gewaehlt else ctx.remove_class)("gewaehlt")
        hat_dunkel = bool(self.karten.get(self.gewaehlt, (None, {}))[1].get("DUNKEL_VARIANTE"))
        self.modus_zeile.set_visible(hat_dunkel)
        if hat_dunkel:
            self.modus_zeile.show_all()

    def anwenden(self):
        lid = self.gewaehlt
        _karte, w = self.karten[lid]
        if w.get("DUNKEL_VARIANTE"):
            m = next(k for k, b in self.modus_knoepfe.items() if b.get_active())
            STATE.mkdir(parents=True, exist_ok=True)
            (STATE / "look-modus").write_text(m + "\n")
        self.anwenden_knopf.set_sensitive(False)
        self.spinner.start()
        self.untertitel(f"„{w.get('NAME', lid)}“ wird angewendet …")
        nlui.hintergrund(lambda: subprocess.run(["nordlicht-look", "--anwenden", lid], capture_output=True, text=True,
                                                timeout=120), self._fertig)

    def _fertig(self, erg):
        self.spinner.stop()
        self.anwenden_knopf.set_sensitive(True)
        if isinstance(erg, Exception) or erg.returncode != 0:
            fehler = str(erg) if isinstance(erg, Exception) else (erg.stderr or erg.stdout).strip()[-300:]
            self.melden("Das hat nicht geklappt", GLib.markup_escape_text(fehler), "dialog-error")
        self.untertitel("Farben, Fenster, Dock und Hintergrund – mit einem Klick.")
        self.fuellen()
        return False

    def speichern(self):
        name = self.eingabe("Look speichern", "Wie soll dein Look heißen?", "Mein Look")
        if name:
            p = subprocess.run(["nordlicht-look", "--speichern", name], capture_output=True, text=True)
            self.melden("Gespeichert" if p.returncode == 0 else "Nicht gespeichert",
                        GLib.markup_escape_text((p.stdout or p.stderr).strip()[-300:]))
            self.fuellen()

    def importieren(self):
        dlg = Gtk.FileChooserDialog(title="Look importieren", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons("Abbrechen", Gtk.ResponseType.CANCEL, "Importieren", Gtk.ResponseType.OK)
        f = Gtk.FileFilter()
        f.set_name("Nordlicht-Looks (*.look)")
        f.add_pattern("*.look")
        dlg.add_filter(f)
        datei = dlg.get_filename() if dlg.run() == Gtk.ResponseType.OK else None
        dlg.destroy()
        if datei:
            p = subprocess.run(["nordlicht-look", "--importieren", datei], capture_output=True, text=True)
            self.melden("Look importiert" if p.returncode == 0 else "Import fehlgeschlagen",
                        GLib.markup_escape_text((p.stdout + p.stderr).strip()[-300:]))
            self.fuellen()


if __name__ == "__main__":
    os.environ.setdefault("NL_LOOK_GUI", "1")
    nlui.starten(Looks())
