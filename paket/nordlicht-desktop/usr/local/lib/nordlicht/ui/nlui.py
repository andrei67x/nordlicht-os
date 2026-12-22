"""nlui – gemeinsame Bausteine für Nordlicht-Fenster (GTK 3) in der Designsprache des Looks.

Farben kommen aus dem aktiven Look (GTK-Theme), Formen aus der Designsprache:
  Kai        – IBM Plex Sans, Radius 10, Karten mit Kaikante (dunklere Unterkante)
  Seezeichen – Rubik, Radius 16, Pillen, weiche Schatten
Kopf mit großem Icon und Titel, Karten-Listen, Status-Pillen, Hinweis-Banner und Knopfleiste unten rechts.
"""
import os
from pathlib import Path
import shlex
import subprocess

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

CSS = """
.nl-kopf { padding: 22px 26px 10px 26px; }
.nl-titel { font-family: "@TITEL@", "Inter", sans-serif; font-size: 19pt; font-weight: 600; }
.nl-unter { font-size: 10.5pt; opacity: 0.72; }
.nl-abschnitt { font-family: "@TITEL@", "Inter", sans-serif; font-weight: 600; font-size: 9pt;
                letter-spacing: 0.08em; opacity: 0.55; margin: 10px 4px 2px 4px; }
list.nl-liste { background-color: transparent; }
list.nl-liste row { border-radius: @RADIUS@; margin: 3px 0; padding: 10px 12px;
                    background-color: alpha(@theme_fg_color, 0.045); outline: none; }
list.nl-liste row:hover { background-color: alpha(@theme_fg_color, 0.085); }
list.nl-liste row:selected, list.nl-liste row:selected:hover {
                    background-color: alpha(@theme_selected_bg_color, 0.16); color: @theme_fg_color;
                    box-shadow: inset 0 0 0 2px alpha(@theme_selected_bg_color, 0.85); background-image: none; }
list.nl-liste row:selected label { color: @theme_fg_color; }
.nl-zeile-titel { font-weight: 700; font-size: 10.5pt; }
.nl-zeile-text { font-size: 9.5pt; opacity: 0.7; }
.nl-pille { border-radius: 999px; padding: 2px 10px; font-size: 8.5pt; font-weight: 700;
            background-color: alpha(@theme_fg_color, 0.08); }
.nl-pille.ok { background-color: alpha(#2fb57c, 0.18); color: #1f9d6a; }
.nl-pille.warn { background-color: alpha(#f0a020, 0.20); color: #b9720a; }
.nl-pille.akzent { background-color: alpha(@theme_selected_bg_color, 0.18); }
.nl-hinweis { border-radius: @RADIUS@; padding: 12px 14px; background-color: alpha(@theme_selected_bg_color, 0.10); }
.nl-hinweis.warn { background-color: alpha(#f0a020, 0.16); }
.nl-hinweis-titel { font-weight: 700; }
.nl-fuss { padding: 12px 22px 18px 22px; }
.nl-karte { border-radius: @RADIUS@; padding: 10px; background-color: alpha(@theme_fg_color, 0.045); }
.nl-karte:hover { background-color: alpha(@theme_fg_color, 0.085); }
.nl-karte.gewaehlt { box-shadow: inset 0 0 0 2px @theme_selected_bg_color; background-color: alpha(@theme_selected_bg_color, 0.12); }
.nl-klein { font-size: 9pt; opacity: 0.65; }
flowbox.nl-raster flowboxchild { padding: 0; border-radius: @RADIUS@; outline: none; background-color: transparent; }
flowbox.nl-raster flowboxchild:selected { background-color: transparent; background-image: none; }
"""

_stil_da = False


def sprache():
    """Designsprache des aktiven Looks: „kai“ oder „seezeichen“ (frühere Looks zählen als Kai)."""
    try:
        lid = (Path.home() / ".config/nordlicht/look").read_text().strip()
    except OSError:
        lid = ""
    return "seezeichen" if lid.startswith(("seezeichen", "hafen", "sorbet", "polarnacht", "speicherstadt")) else "kai"


def sprach_css():
    if sprache() == "seezeichen":
        titel, radius = "Rubik", "16px"
        extra = ".nl-karte, list.nl-liste row { box-shadow: 0 4px 14px alpha(black, 0.10); }\n" \
                "button.text-button { border-radius: 999px; }\n"
    else:
        titel, radius = "IBM Plex Sans", "10px"
        extra = ".nl-karte, list.nl-liste row { box-shadow: 0 2px alpha(@theme_fg_color, 0.16); }\n"
    return (CSS.replace("@TITEL@", titel).replace("@RADIUS@", radius) + extra).encode()


def stil():
    global _stil_da
    if _stil_da:
        return
    prov = Gtk.CssProvider()
    prov.load_from_data(sprach_css())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    _stil_da = True


def klassen(widget, *namen):
    ctx = widget.get_style_context()
    for n in namen:
        if n:
            ctx.add_class(n)
    return widget


def label(text, *kl, xalign=0.0, markup=False, umbruch=True, breite=None):
    lab = Gtk.Label(xalign=xalign)
    lab.set_markup(text) if markup else lab.set_text(text)
    if umbruch:
        lab.set_line_wrap(True)
        lab.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if breite:
        lab.set_max_width_chars(breite)
    return klassen(lab, *kl)


def icon(name, groesse=36):
    bild = Gtk.Image.new_from_icon_name(name or "application-x-executable", Gtk.IconSize.DIALOG)
    bild.set_pixel_size(groesse)
    return bild


def GdkPixbuf_laden(pfad, breite, hoehe):
    """Bild auf breite×hoehe zuschneiden (füllend, mittig) – None, wenn es fehlt."""
    try:
        if not pfad or not os.path.isfile(pfad):
            return None
        pb = GdkPixbuf.Pixbuf.new_from_file(pfad)
        f = max(breite / pb.get_width(), hoehe / pb.get_height())
        w, h = max(breite, round(pb.get_width() * f)), max(hoehe, round(pb.get_height() * f))
        pb = pb.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
        return pb.new_subpixbuf((w - breite) // 2, (h - hoehe) // 2, breite, hoehe)
    except GLib.Error:
        return None


def pille(text, art=""):
    return klassen(label(text, umbruch=False), "nl-pille", art)


def abschnitt(text):
    return label(text.upper(), "nl-abschnitt", umbruch=False)


def liste(auswahl=Gtk.SelectionMode.SINGLE):
    lb = Gtk.ListBox(selection_mode=auswahl, activate_on_single_click=False)
    return klassen(lb, "nl-liste")


def zeile(icon_name, titel, text="", rechts=None, groesse=36):
    """Karten-Zeile: Icon · Titel/Text · rechts (Pille, Schalter, Knopf …)."""
    row = Gtk.ListBoxRow()
    box = Gtk.Box(spacing=14)
    if icon_name:
        b = icon(icon_name, groesse)
        b.set_valign(Gtk.Align.CENTER)
        box.pack_start(b, False, False, 0)
    texte = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
    texte.pack_start(label(titel, "nl-zeile-titel"), False, False, 0)
    if text:
        texte.pack_start(label(text, "nl-zeile-text"), False, False, 0)
    box.pack_start(texte, True, True, 0)
    if rechts is not None:
        rechts.set_valign(Gtk.Align.CENTER)
        box.pack_end(rechts, False, False, 0)
    row.add(box)
    return row


def hinweis(titel, text, art="", knopf=None):
    box = klassen(Gtk.Box(spacing=12), "nl-hinweis", art)
    b = icon("dialog-warning" if art == "warn" else "dialog-information", 28)
    b.set_valign(Gtk.Align.START)
    box.pack_start(b, False, False, 0)
    texte = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    texte.pack_start(label(titel, "nl-hinweis-titel"), False, False, 0)
    if text:
        texte.pack_start(label(text, "nl-zeile-text"), False, False, 0)
    box.pack_start(texte, True, True, 0)
    if knopf is not None:
        knopf.set_valign(Gtk.Align.CENTER)
        box.pack_end(knopf, False, False, 0)
    return box


def befehl(*args):
    """Programm unabhängig starten (Fenster darf danach zugehen)."""
    try:
        subprocess.Popen(list(args), start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def im_terminal(titel, *args, halten=True):
    """Befehl sichtbar im Terminal ausführen (Installationen, Firmware …)."""
    cmd = ["xfce4-terminal", "--title", titel]
    if halten:
        cmd.append("--hold")
    cmd += ["-x", *args]
    return befehl(*cmd)


def lies(*args, timeout=10):
    try:
        return subprocess.run(list(args), capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def hintergrund(fn, fertig=None):
    """fn() in einem Thread, fertig(ergebnis) danach im GTK-Thread."""
    import threading

    def lauf():
        try:
            erg = fn()
        except Exception as e:  # noqa: BLE001 – Fehler an die Oberfläche geben
            erg = e
        if fertig:
            GLib.idle_add(fertig, erg)
    threading.Thread(target=lauf, daemon=True).start()


def arbeitsflaeche_hoehe():
    """Nutzbare Höhe des Hauptbildschirms (ohne Menüleiste/Dock), sonst 768."""
    try:
        anz = Gdk.Display.get_default()
        mon = anz.get_primary_monitor() or anz.get_monitor(0)
        return mon.get_workarea().height
    except (AttributeError, TypeError):
        return 768


class Fenster(Gtk.Window):
    """Nordlicht-Fenster: Kopf (Icon, Titel, Untertitel), Inhalt, Knopfleiste."""

    def __init__(self, titel, icon_name="nordlicht", untertitel="", breite=620, hoehe=-1, wmname=None,
                 fenstertitel=None, rollen=True):
        super().__init__(title=fenstertitel or titel)
        stil()
        if wmname:
            GLib.set_prgname(wmname)
        self.set_icon_name(icon_name)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_default_size(breite, -1)
        self.connect("key-press-event", lambda w, e: (e.keyval == Gdk.KEY_Escape and self.close()) or False)
        haupt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(haupt)
        kopf = klassen(Gtk.Box(spacing=16), "nl-kopf")
        self.kopf_icon = icon(icon_name, 56)
        kopf.pack_start(self.kopf_icon, False, False, 0)
        texte = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        self.titel_lab = label(titel, "nl-titel")
        texte.pack_start(self.titel_lab, False, False, 0)
        self.unter_lab = label(untertitel, "nl-unter")
        texte.pack_start(self.unter_lab, False, False, 0)
        kopf.pack_start(texte, True, True, 0)
        self.kopf = kopf
        haupt.pack_start(kopf, False, False, 0)
        self.inhalt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_start=22, margin_end=22,
                              margin_top=6, margin_bottom=4)
        platz = arbeitsflaeche_hoehe()
        # harte Obergrenze: nie höher als die Arbeitsfläche (sonst hängen die Knöpfe unter dem Rand)
        # Titelleiste kommt noch dazu (wächst mit der Skalierung)
        try:
            faktor = max(1.0, (Gdk.Screen.get_default().get_resolution() or 96) / 96)
        except (AttributeError, TypeError):
            faktor = 1.0
        self.max_hoehe = max(300, platz - int(40 * faktor) - 12)
        g = Gdk.Geometry()
        g.max_width, g.max_height = 10000, self.max_hoehe
        self.set_geometry_hints(None, g, Gdk.WindowHints.MAX_SIZE)
        if hoehe > 0:
            self.set_default_size(breite, min(hoehe, self.max_hoehe))
        if rollen:
            # Nie höher als der Bildschirm: Inhalt rollt, Kopf und Knöpfe bleiben stehen
            sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
            sw.set_max_content_height(max(240, self.max_hoehe - 200))
            sw.add(self.inhalt)
            haupt.pack_start(sw, True, True, 0)
        else:
            haupt.pack_start(self.inhalt, True, True, 0)
        self.fuss = klassen(Gtk.Box(spacing=10), "nl-fuss")
        self.fuss_links = Gtk.Box(spacing=10)
        self.fuss.pack_start(self.fuss_links, False, False, 0)
        self.knoepfe = Gtk.Box(spacing=10)
        self.fuss.pack_end(self.knoepfe, False, False, 0)
        haupt.pack_end(self.fuss, False, False, 0)
        self.connect("destroy", lambda *_: Gtk.main_quit())

    def untertitel(self, text):
        self.unter_lab.set_text(text)

    def knopf(self, text, cb, haupt=False, gefahr=False, links=False):
        b = Gtk.Button(label=text)
        if haupt:
            klassen(b, "suggested-action")
        if gefahr:
            klassen(b, "destructive-action")
        b.connect("clicked", lambda *_: cb())
        (self.fuss_links if links else self.knoepfe).pack_start(b, False, False, 0)
        return b

    def scroll(self, kind, hoehe=360):
        """Rollbereich: möchte `hoehe` Pixel, gibt aber nach, wenn das Fenster an die Bildschirmkante stößt."""
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                min_content_height=min(hoehe, 140), max_content_height=hoehe, vexpand=True)
        sw.add(kind)
        return sw

    # ------------------------------------------------------------ Dialoge
    def frage(self, titel, text, ja="OK", nein="Abbrechen", gefahr=False, icon_name="dialog-question"):
        dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                buttons=Gtk.ButtonsType.NONE, text=titel)
        dlg.format_secondary_markup(text)
        if nein:
            dlg.add_button(nein, Gtk.ResponseType.CANCEL)
        b = dlg.add_button(ja, Gtk.ResponseType.OK)
        klassen(b, "destructive-action" if gefahr else "suggested-action")
        dlg.set_image(icon(icon_name, 48))
        dlg.show_all()
        antwort = dlg.run()
        dlg.destroy()
        return antwort == Gtk.ResponseType.OK

    def melden(self, titel, text="", icon_name="dialog-information"):
        self.frage(titel, text, ja="OK", nein=None, icon_name=icon_name)

    def eingabe(self, titel, text, vorgabe=""):
        dlg = Gtk.Dialog(title=titel, transient_for=self, modal=True)
        dlg.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
        klassen(dlg.add_button("OK", Gtk.ResponseType.OK), "suggested-action")
        dlg.set_default_response(Gtk.ResponseType.OK)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_border_width(16)
        box.pack_start(label(text), False, False, 0)
        e = Gtk.Entry(text=vorgabe, activates_default=True)
        box.pack_start(e, False, False, 0)
        dlg.show_all()
        antwort = dlg.run()
        wert = e.get_text().strip()
        dlg.destroy()
        return wert if antwort == Gtk.ResponseType.OK and wert else None


def starten(fenster):
    fenster.show_all()
    Gtk.main()


def q(*args):
    return " ".join(shlex.quote(a) for a in args)


def env_home(*teile):
    return os.path.join(os.path.expanduser("~"), *teile)
