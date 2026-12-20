"""Werkzeugleiste für Bildschirmfotos und -aufnahmen (⇧⌘5) – unten in der Mitte, wie beim Mac.

[Bildschirm] [Fenster] [Bereich] | [● Bildschirm] [● Bereich] | Optionen ▾ | ✕"""
import math

import cairo
from gi.repository import Gdk, Gtk

from gemeinsam import abgerundet, arbeitsflaeche, konf_lesen, konf_schreiben

MODI = [
    ("bildschirm", "Ganzer Bildschirm", "Foto vom ganzen Bildschirm (⇧⌘3)"),
    ("fenster", "Fenster", "Foto eines Fensters – danach auf das Fenster klicken"),
    ("bereich", "Bereich", "Foto von einem Bereich (⇧⌘4)"),
    ("aufnahme-bildschirm", "Bildschirm aufnehmen", "Video vom ganzen Bildschirm"),
    ("aufnahme-bereich", "Bereich aufnehmen", "Video von einem Bereich"),
]


def symbol(art, groesse=28):
    s = groesse * 2
    fl = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s)
    cr = cairo.Context(fl)
    cr.scale(2, 2)
    g = groesse
    cr.set_line_width(1.8)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    farbe = (0.92, 0.95, 0.98)
    cr.set_source_rgb(*farbe)
    aufnahme = art.startswith("aufnahme")
    if art in ("bildschirm", "aufnahme-bildschirm"):
        abgerundet(cr, 3, 6, g - 6, g - 12, 3)
        cr.stroke()
    elif art == "fenster":
        abgerundet(cr, 4, 6, g - 8, g - 12, 3)
        cr.stroke()
        cr.rectangle(4, 6, g - 8, 4)
        cr.fill()
    elif art in ("bereich", "aufnahme-bereich"):
        cr.set_dash([3, 2.5])
        abgerundet(cr, 4, 7, g - 8, g - 14, 2)
        cr.stroke()
        cr.set_dash([])
    if aufnahme:
        cr.arc(g / 2, g / 2, 4.2, 0, 2 * math.pi)
        cr.set_source_rgb(0.94, 0.27, 0.27)
        cr.fill()
    from gi.repository import Gdk as G
    pb = G.pixbuf_get_from_surface(fl, 0, 0, s, s)
    img = Gtk.Image()
    img.set_from_surface(G.cairo_surface_create_from_pixbuf(pb, 2, None))
    return img


CSS = b"""
.nl-foto-leiste { background-color: rgba(18, 28, 44, 0.94); border-radius: 16px; padding: 6px 8px; }
.nl-foto-leiste button { background-image: none; background-color: transparent; border: none; box-shadow: none;
                         color: #eef2f7; border-radius: 10px; padding: 4px 8px; min-height: 0; }
.nl-foto-leiste button:hover { background-color: rgba(255, 255, 255, 0.12); }
.nl-foto-leiste button.aktiv { background-color: rgba(79, 155, 224, 0.35); }
.nl-foto-leiste label { color: #eef2f7; font-size: 8.5pt; }
.nl-foto-leiste separator { background-color: rgba(255, 255, 255, 0.18); min-width: 1px; margin: 6px 6px; }
"""


class Leiste(Gtk.Window):
    def __init__(self, waehlen):
        super().__init__(title="Bildschirmfoto")
        self.waehlen = waehlen
        self.konf = konf_lesen()
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_resizable(False)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis is not None:
            self.set_visual(vis)
        self.connect("draw", self.hintergrund)
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov, 900)

        box = Gtk.Box(spacing=2)
        box.get_style_context().add_class("nl-foto-leiste")
        for i, (art, name, tipp) in enumerate(MODI):
            if i == 3:
                box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
            b = Gtk.Button(tooltip_text=tipp)
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            inner.pack_start(symbol(art), False, False, 0)
            inner.pack_start(Gtk.Label(label=name), False, False, 0)
            b.add(inner)
            b.connect("clicked", lambda _b, a=art: self.los(a))
            box.pack_start(b, False, False, 0)
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        optionen = Gtk.MenuButton(label="Optionen", tooltip_text="Timer, Ton, Format …")
        optionen.set_popover(self.optionen())
        box.pack_start(optionen, False, False, 0)
        zu = Gtk.Button(label="✕", tooltip_text="Schließen (Esc)")
        zu.connect("clicked", lambda *_: self.destroy())
        box.pack_start(zu, False, False, 0)
        self.add(box)
        self.connect("key-press-event", lambda _w, ev: ev.keyval == Gdk.KEY_Escape and (self.destroy() or True))
        self.connect("realize", self.platzieren)
        self.show_all()

    def hintergrund(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        return False

    def platzieren(self, *_):
        wa = arbeitsflaeche()
        if wa is None:
            return
        breite = self.get_preferred_size()[1].width
        self.move(wa.x + (wa.width - breite) // 2, wa.y + wa.height - 130)

    def optionen(self):
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin=10)

        def gruppe(titel, schluessel, werte):
            lab = Gtk.Label(xalign=0)
            lab.set_markup(f"<b>{titel}</b>")
            box.pack_start(lab, False, False, 4)
            erste = None
            for wert, text in werte:
                r = Gtk.RadioButton.new_with_label_from_widget(erste, text)
                erste = erste or r
                r.set_active(self.konf.get(schluessel) == wert)
                r.connect("toggled", lambda k, w=wert: k.get_active() and self.setzen(schluessel, w))
                box.pack_start(r, False, False, 0)

        gruppe("Nach dem Foto", "nach_foto", [("vorschau", "Sichern, kopieren, Vorschau zeigen"),
                                               ("bearbeiten", "Gleich bearbeiten")])
        gruppe("Timer", "timer", [(0, "Keiner"), (5, "5 Sekunden"), (10, "10 Sekunden")])
        gruppe("Ton bei Aufnahmen", "ton", [("aus", "Ohne Ton"), ("mikrofon", "Mikrofon"),
                                            ("system", "Ton vom Mac (Wiedergabe)")])
        gruppe("Format für Aufnahmen", "format", [("mp4", "Video (MP4)"), ("gif", "Animiertes GIF (ohne Ton)")])
        zeiger = Gtk.CheckButton(label="Mauszeiger zeigen", active=bool(self.konf.get("zeiger", True)))
        zeiger.connect("toggled", lambda k: self.setzen("zeiger", k.get_active()))
        box.pack_start(zeiger, False, False, 6)
        box.show_all()
        pop.add(box)
        return pop

    def setzen(self, schluessel, wert):
        self.konf[schluessel] = wert
        konf_schreiben(self.konf)

    def los(self, art):
        self.hide()
        self.waehlen(art, self.konf)
        self.destroy()

