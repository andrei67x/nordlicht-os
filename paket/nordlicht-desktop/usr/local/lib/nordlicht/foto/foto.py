"""nordlicht-foto – Bildschirmfotos und Bildschirmaufnahmen für Nordlicht OS.

  nordlicht-foto --leiste                Werkzeugleiste (⇧⌘5) – stoppt auch eine laufende Aufnahme
  nordlicht-foto --bereich               Bereich wählen (⇧⌘4); Klick ohne Ziehen = Fenster darunter
  nordlicht-foto --fenster               aktives Fenster
  nordlicht-foto --bildschirm            ganzer Bildschirm (⇧⌘3)
  nordlicht-foto --letzter               derselbe Bereich wie beim letzten Mal
  nordlicht-foto … --bearbeiten          danach gleich in den Editor (wie Greenshot; Druck-Taste)
  nordlicht-foto … --timer SEKUNDEN      mit Selbstauslöser
  nordlicht-foto --bearbeiten DATEI      vorhandenes Bild markieren und beschriften
  nordlicht-foto --aufnahme-bereich      Video von einem Bereich
  nordlicht-foto --aufnahme-bildschirm   Video vom ganzen Bildschirm
  nordlicht-foto --aufnahme-stopp        laufende Aufnahme beenden

Ohne --bearbeiten gilt die Einstellung „Nach dem Foto“ der Werkzeugleiste: Standard ist wie beim
Mac – sichern (Bilder/Bildschirmfotos), in die Zwischenablage legen und unten rechts eine Vorschau
zeigen (Klick darauf = bearbeiten, ziehen = in andere Programme)."""
import os
import sys

sys.path.insert(0, "/usr/local/lib/nordlicht/foto")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gemeinsam import (Vorschau, abgerundet, aktives_fenster, ausschnitt, bildschirm_bild,  # noqa: E402
                       konf_lesen, konf_schreiben, kopieren, sichern)
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango, PangoCairo  # noqa: E402

import aufnahme  # noqa: E402

MODI = {"--leiste", "--bereich", "--fenster", "--bildschirm", "--letzter",
        "--aufnahme-bereich", "--aufnahme-bildschirm", "--aufnahme-stopp"}


def ende(*_):
    Gtk.main_quit()
    return False


class Countdown(Gtk.Window):
    """Selbstauslöser: große Zahl in der Bildschirmmitte, danach geht es weiter."""

    def __init__(self, sekunden, weiter):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.n, self.weiter = sekunden, weiter
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis is not None:
            self.set_visual(vis)
        self.set_default_size(160, 160)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.connect("draw", self.zeichnen)
        self.show_all()
        GLib.timeout_add(1000, self.tick)

    def zeichnen(self, _w, cr):
        import cairo
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        abgerundet(cr, 0, 0, 160, 160, 36)
        cr.set_source_rgba(0.05, 0.10, 0.18, 0.82)
        cr.fill()
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Space Grotesk Bold 64px"))
        lay.set_text(str(self.n), -1)
        tw, th = lay.get_pixel_size()
        cr.move_to(80 - tw / 2, 80 - th / 2)
        cr.set_source_rgb(1, 1, 1)
        PangoCairo.show_layout(cr, lay)
        return True

    def tick(self):
        self.n -= 1
        if self.n <= 0:
            self.destroy()
            GLib.timeout_add(250, lambda: (self.weiter(), False)[1])
            return False
        self.queue_draw()
        return True


class Foto:
    def __init__(self, bearbeiten=False, timer=None):
        self.konf = konf_lesen()
        self.bearbeiten = bearbeiten or self.konf.get("nach_foto") == "bearbeiten"
        self.timer = int(self.konf.get("timer") or 0) if timer is None else timer

    # ------------------------------------------------------------------ Fotos
    def los(self, modus):
        if self.timer > 0 and modus != "letzter-sofort":
            Countdown(self.timer, lambda: self.aufnehmen(modus))
        else:
            self.aufnehmen(modus)

    def aufnehmen(self, modus):
        bild = bildschirm_bild()
        if bild is None:
            ende()
            return
        if modus == "bildschirm":
            self.ergebnis(bild)
        elif modus == "fenster":
            g = aktives_fenster()
            if g is None:
                self.waehlen(bild)
            else:
                self.ergebnis(ausschnitt(bild, *g) or bild)
        elif modus == "letzter" and self.konf.get("letzter_bereich"):
            self.ergebnis(ausschnitt(bild, *self.konf["letzter_bereich"]) or bild)
        else:
            self.waehlen(bild)

    def waehlen(self, bild):
        from auswahl import Auswahl

        def fertig(r):
            if r is None:
                ende()
                return
            self.konf["letzter_bereich"] = list(r)
            konf_schreiben(self.konf)
            self.ergebnis(ausschnitt(bild, *r) or bild)
        Auswahl(bild, fertig)

    def ergebnis(self, pb):
        if self.bearbeiten:
            from editor import Editor
            Editor(pb, None, fertig=ende)
        else:
            pfad = sichern(pb)
            kopieren(pfad)
            Vorschau(pfad, bild=pb, fertig=ende)

    # -------------------------------------------------------------- Aufnahmen
    def aufnahme(self, modus):
        if aufnahme.stoppen():
            ende()
            return

        def starten(r):
            if r is None:
                ende()
                return
            a = aufnahme.Aufnahme(r, self.konf, fertig=ende)
            if self.timer > 0:
                Countdown(self.timer, lambda: a.los() or ende())
            elif not a.los():
                ende()

        bild = bildschirm_bild()
        if modus == "aufnahme-bildschirm":
            starten((0, 0, bild.get_width(), bild.get_height()))
        else:
            from auswahl import Auswahl
            Auswahl(bild, starten, aufnahme=True)


def main():
    args = sys.argv[1:]
    if not args or "-h" in args or "--help" in args:
        if not args:
            args = ["--leiste"]
        else:
            print(__doc__)
            return 0
    timer = None
    if "--timer" in args:
        i = args.index("--timer")
        try:
            timer = max(0, min(60, int(args[i + 1])))
        except (IndexError, ValueError):
            print("--timer braucht Sekunden", file=sys.stderr)
            return 2
        del args[i:i + 2]
    bearbeiten = "--bearbeiten" in args
    datei = None
    if bearbeiten:
        i = args.index("--bearbeiten")
        if i + 1 < len(args) and not args[i + 1].startswith("--"):
            datei = args[i + 1]
            del args[i + 1]
        args.remove("--bearbeiten")
    modus = next((a for a in args if a in MODI), None)
    unbekannt = [a for a in args if a not in MODI]
    if unbekannt:
        print(f"Unbekannte Option: {' '.join(unbekannt)}", file=sys.stderr)
        return 2

    if datei:
        from editor import Editor
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file(datei)
        except GLib.Error as e:
            print(f"Bild lässt sich nicht öffnen: {e.message}", file=sys.stderr)
            return 1
        Editor(pb, datei, fertig=ende)
        Gtk.main()
        return 0

    if modus == "--aufnahme-stopp":
        return 0 if aufnahme.stoppen() else 1

    f = Foto(bearbeiten=bearbeiten, timer=timer)
    if modus == "--leiste" or modus is None:
        if aufnahme.stoppen():     # ⇧⌘5 während einer Aufnahme = Stopp (wie beim Mac)
            return 0
        from leiste import Leiste
        weiter = {"ja": False}

        def waehlen(art, konf):
            weiter["ja"] = True
            f.konf = konf
            f.bearbeiten = bearbeiten or konf.get("nach_foto") == "bearbeiten"
            f.timer = int(konf.get("timer") or 0) if timer is None else timer
            # kurz warten, bis die Leiste vom Bildschirm ist
            if art.startswith("aufnahme"):
                GLib.timeout_add(200, lambda: (f.aufnahme(art), False)[1])
            else:
                GLib.timeout_add(200, lambda: (f.los(art), False)[1])
        leiste = Leiste(waehlen)
        leiste.connect("destroy", lambda *_: weiter["ja"] or ende())
    elif modus.startswith("--aufnahme"):
        f.aufnahme(modus[2:])
    else:
        f.los(modus[2:])
    Gtk.main()
    return 0


if __name__ == "__main__":
    Gdk.set_program_class("nordlicht-foto")
    sys.exit(main())
