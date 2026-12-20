"""Editor für Bildschirmfotos – markieren, beschriften, verpixeln, zuschneiden.

Werkzeuge: Auswählen/Verschieben, Rechteck, Ellipse, Pfeil, Linie, Stift, Text, Marker,
Verpixeln, Nummern und Zuschneiden. ⇧ beim Zeichnen: Quadrat/Kreis bzw. 45°-Winkel.
Kürzel: ⌘/Strg+Z rückgängig, ⇧+Strg+Z wiederholen, Entf löscht die Auswahl, Strg+C kopiert,
Strg+S sichert, Esc hebt die Auswahl auf. Gespeichert wird immer in voller Auflösung."""
import copy
import math
from pathlib import Path

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango, PangoCairo

from gemeinsam import AKZENT, abgerundet, kopieren, melden, neuer_name, bild_ordner, sichern

FARBEN = [("#e5304a", "Rot"), ("#f59e0b", "Orange"), ("#facc15", "Gelb"), ("#22c55e", "Grün"),
          ("#2f7fe0", "Blau"), ("#111827", "Schwarz"), ("#ffffff", "Weiß")]
STAERKEN = [(2, "Dünn"), (4, "Mittel"), (8, "Dick")]
WERKZEUGE = [
    ("zeiger", "Auswählen und verschieben (V)", "v"),
    ("rechteck", "Rechteck (R)", "r"),
    ("ellipse", "Ellipse (E)", "e"),
    ("pfeil", "Pfeil (A)", "a"),
    ("linie", "Linie (L)", "l"),
    ("stift", "Stift (P)", "p"),
    ("text", "Text (T)", "t"),
    ("marker", "Marker – hebt hervor (H)", "h"),
    ("pixel", "Verpixeln – macht unkenntlich (B)", "b"),
    ("nummer", "Nummern 1, 2, 3 … (N)", "n"),
    ("zuschnitt", "Zuschneiden (C)", "c"),
]


def rgb(hexfarbe):
    h = hexfarbe.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return (0.9, 0.19, 0.29)


# ------------------------------------------------------------------ Formen ---
def form_rahmen(f):
    """Umriss (x, y, w, h) einer Form in Bildpixeln – für Treffer und Auswahl."""
    t = f["typ"]
    if t == "stift":
        xs, ys = [p[0] for p in f["punkte"]], [p[1] for p in f["punkte"]]
        return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    if t in ("text", "nummer"):
        return f.get("rahmen", (f["x"], f["y"], 10, 10))
    x1, y1, x2, y2 = f["a"] + f["b"]
    return min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)


def verschieben(f, dx, dy):
    if f["typ"] == "stift":
        f["punkte"] = [(x + dx, y + dy) for x, y in f["punkte"]]
    elif f["typ"] in ("text", "nummer"):
        f["x"] += dx
        f["y"] += dy
        if "rahmen" in f:
            x, y, w, h = f["rahmen"]
            f["rahmen"] = (x + dx, y + dy, w, h)
    else:
        f["a"] = (f["a"][0] + dx, f["a"][1] + dy)
        f["b"] = (f["b"][0] + dx, f["b"][1] + dy)


def pfeilspitze(cr, x1, y1, x2, y2, breite):
    winkel = math.atan2(y2 - y1, x2 - x1)
    laenge = 10 + breite * 3
    for d in (-0.45, 0.45):
        cr.move_to(x2, y2)
        cr.line_to(x2 - laenge * math.cos(winkel + d), y2 - laenge * math.sin(winkel + d))
    cr.stroke()


def form_zeichnen(cr, f, basis, pixel_cache):
    t = f["typ"]
    r, g, b = rgb(f.get("farbe", "#e5304a"))
    w = f.get("breite", 4)
    cr.new_path()   # sonst verbindet cairo die Form mit dem Ende der vorigen (Text, Nummer)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_width(w)
    if t in ("rechteck", "ellipse", "marker", "pixel", "zuschnitt"):
        x, y, bw, bh = form_rahmen(f)
        if bw < 1 or bh < 1:
            return
    if t == "rechteck":
        abgerundet(cr, x, y, bw, bh, min(6, bw / 4, bh / 4) + w / 2)
        cr.set_source_rgb(r, g, b)
        cr.stroke()
    elif t == "ellipse":
        cr.save()
        cr.translate(x + bw / 2, y + bh / 2)
        cr.scale(max(bw, 1) / 2, max(bh, 1) / 2)
        cr.arc(0, 0, 1, 0, 2 * math.pi)
        cr.restore()
        cr.set_source_rgb(r, g, b)
        cr.stroke()
    elif t in ("linie", "pfeil"):
        (x1, y1), (x2, y2) = f["a"], f["b"]
        cr.set_source_rgb(r, g, b)
        cr.move_to(x1, y1)
        cr.line_to(x2, y2)
        cr.stroke()
        if t == "pfeil" and math.hypot(x2 - x1, y2 - y1) > 4:
            pfeilspitze(cr, x1, y1, x2, y2, w)
    elif t == "stift":
        pts = f["punkte"]
        if len(pts) > 1:
            cr.move_to(*pts[0])
            for p in pts[1:]:
                cr.line_to(*p)
            cr.set_source_rgb(r, g, b)
            cr.stroke()
    elif t == "marker":
        cr.rectangle(x, y, bw, bh)
        cr.set_source_rgba(r, g, b, 0.38)
        cr.fill()
    elif t == "pixel":
        schluessel = (int(x), int(y), int(bw), int(bh), id(basis))
        flaeche = pixel_cache.get(schluessel)
        if flaeche is None:
            sx, sy = max(0, int(x)), max(0, int(y))
            sw = min(int(bw), basis.get_width() - sx)
            sh = min(int(bh), basis.get_height() - sy)
            if sw < 2 or sh < 2:
                return
            block = max(6, round(min(sw, sh) / 10), round(max(basis.get_width(), basis.get_height()) / 180))
            klein = basis.new_subpixbuf(sx, sy, sw, sh).scale_simple(
                max(1, sw // block), max(1, sh // block), GdkPixbuf.InterpType.BILINEAR)
            gross = klein.scale_simple(sw, sh, GdkPixbuf.InterpType.NEAREST)
            flaeche = (gross, sx, sy)
            pixel_cache[schluessel] = flaeche
        gross, sx, sy = flaeche
        Gdk.cairo_set_source_pixbuf(cr, gross, sx, sy)
        cr.paint()
    elif t == "nummer":
        groesse = f.get("groesse", 16)
        cr.arc(f["x"], f["y"], groesse, 0, 2 * math.pi)
        cr.set_source_rgb(r, g, b)
        cr.fill_preserve()
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(max(2, groesse / 8))
        cr.stroke()
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription(f"Inter Bold {groesse * 0.8:.1f}px"))
        lay.set_text(str(f["n"]), -1)
        tw, th = lay.get_pixel_size()
        hell = sum(rgb(f.get("farbe", "#e5304a"))) > 2.2
        cr.set_source_rgb(*((0.1, 0.1, 0.1) if hell else (1, 1, 1)))
        cr.move_to(f["x"] - tw / 2, f["y"] - th / 2)
        PangoCairo.show_layout(cr, lay)
        f["rahmen"] = (f["x"] - groesse, f["y"] - groesse, 2 * groesse, 2 * groesse)
    elif t == "text":
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription(f"Inter Bold {f.get('groesse', 22):.1f}px"))
        lay.set_text(f["text"], -1)
        tw, th = lay.get_pixel_size()
        f["rahmen"] = (f["x"], f["y"], tw, th)
        # heller bzw. dunkler Rand, damit Text auf jedem Untergrund lesbar bleibt
        hell = sum(rgb(f.get("farbe", "#e5304a"))) > 2.2
        cr.move_to(f["x"], f["y"])
        PangoCairo.layout_path(cr, lay)
        cr.set_source_rgba(*((0.05, 0.05, 0.05, 0.85) if hell else (1, 1, 1, 0.9)))
        cr.set_line_width(max(3, f.get("groesse", 22) / 6))
        cr.stroke()
        cr.move_to(f["x"], f["y"])
        cr.set_source_rgb(r, g, b)
        PangoCairo.show_layout(cr, lay)


def werkzeug_icon(art, groesse=20):
    """Werkzeug-Symbole selbst gezeichnet – sehen in jedem Look gleich aus."""
    s = groesse * 2
    flaeche = cairo.ImageSurface(cairo.FORMAT_ARGB32, s, s)
    cr = cairo.Context(flaeche)
    cr.scale(2, 2)
    cr.set_line_width(1.8)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_source_rgb(0.2, 0.25, 0.32)
    g = groesse
    if art == "zeiger":
        cr.move_to(5, 3)
        cr.line_to(5, 16)
        cr.line_to(8.5, 12.5)
        cr.line_to(11, 17)
        cr.line_to(13, 16)
        cr.line_to(10.5, 11.5)
        cr.line_to(15, 11.5)
        cr.close_path()
        cr.fill()
    elif art == "rechteck":
        abgerundet(cr, 3, 5, 14, 10, 2)
        cr.stroke()
    elif art == "ellipse":
        cr.save()
        cr.translate(10, 10)
        cr.scale(7.5, 5.5)
        cr.arc(0, 0, 1, 0, 2 * math.pi)
        cr.restore()
        cr.stroke()
    elif art in ("pfeil", "linie"):
        cr.move_to(4, 16)
        cr.line_to(16, 4)
        cr.stroke()
        if art == "pfeil":
            pfeilspitze(cr, 4, 16, 16, 4, 0.6)
    elif art == "stift":
        cr.move_to(3, 14)
        cr.curve_to(6, 4, 9, 18, 12, 9)
        cr.curve_to(13.5, 5, 16, 7, 17, 5)
        cr.stroke()
    elif art == "text":
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Inter Bold 15px"))
        lay.set_text("T", -1)
        tw, th = lay.get_pixel_size()
        cr.move_to((g - tw) / 2, (g - th) / 2)
        PangoCairo.show_layout(cr, lay)
    elif art == "marker":
        cr.set_source_rgba(0.98, 0.80, 0.08, 0.9)
        cr.rectangle(2, 7, 16, 7)
        cr.fill()
        cr.set_source_rgb(0.2, 0.25, 0.32)
        cr.move_to(4, 10.5)
        cr.line_to(16, 10.5)
        cr.stroke()
    elif art == "pixel":
        for i in range(4):
            for j in range(4):
                cr.set_source_rgba(0.2, 0.25, 0.32, 0.25 + 0.6 * ((i * 3 + j * 5) % 4) / 3)
                cr.rectangle(3 + i * 3.6, 3 + j * 3.6, 3.4, 3.4)
                cr.fill()
    elif art == "nummer":
        cr.arc(10, 10, 7.5, 0, 2 * math.pi)
        cr.fill()
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Inter Bold 10px"))
        lay.set_text("1", -1)
        tw, th = lay.get_pixel_size()
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(10 - tw / 2, 10 - th / 2)
        PangoCairo.show_layout(cr, lay)
    elif art == "zuschnitt":
        cr.move_to(6, 2)
        cr.line_to(6, 14)
        cr.line_to(18, 14)
        cr.move_to(2, 6)
        cr.line_to(14, 6)
        cr.line_to(14, 18)
        cr.stroke()
    pb = Gdk.pixbuf_get_from_surface(flaeche, 0, 0, s, s)
    img = Gtk.Image()
    img.set_from_surface(Gdk.cairo_surface_create_from_pixbuf(pb, 2, None))
    return img


# ------------------------------------------------------------------ Editor ---
class Editor(Gtk.Window):
    def __init__(self, bild, pfad=None, fertig=None, uebernehmen=None, werkzeug="pfeil", hinweis=None):
        """uebernehmen: statt zu sichern wird das Ergebnis an diese Funktion gegeben
        (z.B. „Fehler melden“: Bildschirmfoto vor dem Anhängen verpixeln)."""
        super().__init__(title="Bildschirmfoto bearbeiten")
        self.uebernehmen_cb = uebernehmen
        self.set_icon_name("nordlicht-foto")
        self.set_wmclass("nordlicht-foto", "nordlicht-foto")
        self.basis, self.pfad, self.fertig_cb = bild, (Path(pfad) if pfad else None), fertig
        self.formen, self.auswahl = [], None
        self.verlauf, self.zukunft = [], []
        self.werkzeug, self.farbe, self.breite = "pfeil", FARBEN[0][0], 4
        self.neu = None
        self.ziehen_von = None
        self.zoom, self.ox, self.oy = 1.0, 0, 0
        self.pixel_cache = {}
        self.geaendert = pfad is None and uebernehmen is None
        self.gesichert_pfad = None
        self.s = self.get_scale_factor()

        aussen = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(aussen)
        aussen.pack_start(self.werkzeugleiste(), False, False, 0)
        if hinweis:
            leiste = Gtk.Box(spacing=10, margin_start=12, margin_end=12, margin_bottom=6)
            bild_hinweis = Gtk.Image.new_from_icon_name("dialog-information", Gtk.IconSize.LARGE_TOOLBAR)
            leiste.pack_start(bild_hinweis, False, False, 0)
            lab = Gtk.Label(xalign=0, wrap=True)
            lab.set_markup(hinweis)
            leiste.pack_start(lab, True, True, 0)
            aussen.pack_start(leiste, False, False, 0)
        self.flaeche = Gtk.DrawingArea(can_focus=True)
        self.flaeche.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                                | Gdk.EventMask.POINTER_MOTION_MASK)
        self.flaeche.connect("draw", self.zeichnen)
        self.flaeche.connect("button-press-event", self.druck)
        self.flaeche.connect("button-release-event", self.los)
        self.flaeche.connect("motion-notify-event", self.bewegt)
        aussen.pack_start(self.flaeche, True, True, 0)
        self.connect("key-press-event", self.taste)
        self.connect("delete-event", self.schliessen_fragen)

        wa = Gdk.Display.get_default().get_primary_monitor() or Gdk.Display.get_default().get_monitor(0)
        geo = wa.get_workarea()
        bw, bh = bild.get_width() / self.s, bild.get_height() / self.s
        self.set_default_size(int(min(max(bw + 40, 760), geo.width * 0.9)),
                              int(min(max(bh + 120, 420), geo.height * 0.9)))
        self.set_position(Gtk.WindowPosition.CENTER)
        self.werkzeug_setzen(werkzeug)
        self.show_all()
        self.flaeche.grab_focus()

    # ---------------------------------------------------------- Werkzeugleiste
    def werkzeugleiste(self):
        leiste = Gtk.Box(spacing=4, margin=8)
        self.knoepfe = {}
        gruppe = None
        for art, tipp, _taste in WERKZEUGE:
            b = Gtk.RadioButton.new_from_widget(gruppe)
            gruppe = gruppe or b
            b.set_mode(False)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_tooltip_text(tipp)
            b.add(werkzeug_icon(art))
            b.connect("toggled", lambda k, a=art: k.get_active() and self.werkzeug_setzen(a, von_knopf=True))
            self.knoepfe[art] = b
            leiste.pack_start(b, False, False, 0)
            if art in ("zeiger", "stift", "nummer"):
                leiste.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL, margin_start=4, margin_end=4),
                                  False, False, 0)
        self.farbknoepfe = []
        for hexf, name in FARBEN:
            b = Gtk.Button(relief=Gtk.ReliefStyle.NONE, tooltip_text=name)
            d = Gtk.DrawingArea()
            d.set_size_request(18, 18)
            d.connect("draw", self.farbpunkt, hexf)
            b.add(d)
            b.connect("clicked", lambda _b, f=hexf: self.farbe_setzen(f))
            self.farbknoepfe.append(d)
            leiste.pack_start(b, False, False, 0)
        self.staerke = Gtk.ComboBoxText(tooltip_text="Strichstärke")
        for wert, name in STAERKEN:
            self.staerke.append(str(wert), name)
        self.staerke.set_active_id("4")
        self.staerke.connect("changed", lambda c: self.staerke_setzen(int(c.get_active_id())))
        leiste.pack_start(self.staerke, False, False, 6)

        zurueck = Gtk.Button.new_from_icon_name("edit-undo-symbolic", Gtk.IconSize.BUTTON)
        zurueck.set_tooltip_text("Rückgängig (Strg+Z)")
        zurueck.connect("clicked", lambda *_: self.rueckgaengig())
        leiste.pack_start(zurueck, False, False, 0)
        vor = Gtk.Button.new_from_icon_name("edit-redo-symbolic", Gtk.IconSize.BUTTON)
        vor.set_tooltip_text("Wiederholen (⇧+Strg+Z)")
        vor.connect("clicked", lambda *_: self.wiederholen())
        leiste.pack_start(vor, False, False, 0)

        if self.uebernehmen_cb is not None:
            ueb = Gtk.Button(label="Übernehmen")
            ueb.get_style_context().add_class("suggested-action")
            ueb.set_tooltip_text("Bearbeitetes Bild übernehmen und schließen")
            ueb.connect("clicked", lambda *_: self.uebernehmen())
            leiste.pack_end(ueb, False, False, 0)
            return leiste
        fertig = Gtk.Button(label="Fertig")
        fertig.get_style_context().add_class("suggested-action")
        fertig.set_tooltip_text("Sichern, in die Zwischenablage legen und schließen")
        fertig.connect("clicked", lambda *_: self.fertig())
        leiste.pack_end(fertig, False, False, 0)
        unter = Gtk.Button(label="Sichern unter …")
        unter.connect("clicked", lambda *_: self.sichern_unter())
        leiste.pack_end(unter, False, False, 0)
        kopie = Gtk.Button(label="Kopieren")
        kopie.set_tooltip_text("In die Zwischenablage (Strg+C)")
        kopie.connect("clicked", lambda *_: self.kopieren())
        leiste.pack_end(kopie, False, False, 0)
        return leiste

    def farbpunkt(self, d, cr, hexf):
        w, h = d.get_allocated_width(), d.get_allocated_height()
        cr.arc(w / 2, h / 2, 8, 0, 2 * math.pi)
        cr.set_source_rgb(*rgb(hexf))
        cr.fill_preserve()
        cr.set_source_rgba(0, 0, 0, 0.25)
        cr.set_line_width(1)
        cr.stroke()
        if hexf == self.farbe:
            cr.arc(w / 2, h / 2, 10.5, 0, 2 * math.pi)
            cr.set_source_rgb(*AKZENT)
            cr.set_line_width(2)
            cr.stroke()
        return True

    def werkzeug_setzen(self, art, von_knopf=False):
        self.werkzeug = art
        if not von_knopf and art in self.knoepfe:
            self.knoepfe[art].set_active(True)
        if art != "zeiger":
            self.auswahl = None
        name = {"zeiger": "default", "text": "text"}.get(art, "crosshair")
        win = self.flaeche.get_window()
        if win is not None:
            win.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), name))
        self.flaeche.queue_draw()

    def farbe_setzen(self, f):
        self.farbe = f
        if self.auswahl is not None and "farbe" in self.auswahl:
            self.merken()
            self.auswahl["farbe"] = f
        for d in self.farbknoepfe:
            d.queue_draw()
        self.flaeche.queue_draw()

    def staerke_setzen(self, w):
        self.breite = w
        if self.auswahl is not None and self.auswahl["typ"] in ("rechteck", "ellipse", "pfeil", "linie", "stift"):
            self.merken()
            self.auswahl["breite"] = self.strich()
        self.flaeche.queue_draw()

    def strich(self):
        """Strichstärke in Bildpixeln – auf Retina doppelt, damit es gleich dick aussieht."""
        return self.breite * self.bildskala()

    def bildskala(self):
        return max(1, round(max(self.basis.get_width(), self.basis.get_height()) / 1600)) if self.s == 1 else self.s

    # ---------------------------------------------------------------- Verlauf
    def merken(self):
        self.verlauf.append((self.basis, copy.deepcopy(self.formen)))
        self.verlauf = self.verlauf[-60:]
        self.zukunft.clear()
        self.geaendert = True

    def rueckgaengig(self):
        if self.verlauf:
            self.zukunft.append((self.basis, copy.deepcopy(self.formen)))
            self.basis, self.formen = self.verlauf.pop()
            self.auswahl = None
            self.flaeche.queue_draw()

    def wiederholen(self):
        if self.zukunft:
            self.verlauf.append((self.basis, copy.deepcopy(self.formen)))
            self.basis, self.formen = self.zukunft.pop()
            self.auswahl = None
            self.flaeche.queue_draw()

    # ------------------------------------------------------------ Koordinaten
    def bildpunkt(self, ev):
        return (ev.x - self.ox) / self.zoom, (ev.y - self.oy) / self.zoom

    def eingepasst(self):
        aw, ah = self.flaeche.get_allocated_width(), self.flaeche.get_allocated_height()
        bw, bh = self.basis.get_width(), self.basis.get_height()
        rand = 24
        self.zoom = min(1 / self.s, (aw - 2 * rand) / bw, (ah - 2 * rand) / bh)
        self.zoom = max(self.zoom, 0.02)
        self.ox = (aw - bw * self.zoom) / 2
        self.oy = (ah - bh * self.zoom) / 2

    # ---------------------------------------------------------------- Zeichnen
    def zeichnen(self, _w, cr):
        self.eingepasst()
        ctx = self.flaeche.get_style_context()
        Gtk.render_background(ctx, cr, 0, 0, self.flaeche.get_allocated_width(), self.flaeche.get_allocated_height())
        cr.set_source_rgba(0, 0, 0, 0.06)
        cr.paint()
        bw, bh = self.basis.get_width(), self.basis.get_height()
        cr.save()
        cr.translate(self.ox, self.oy)
        cr.scale(self.zoom, self.zoom)
        # Schatten unter dem Bild
        cr.rectangle(2, 6, bw, bh)
        cr.set_source_rgba(0, 0, 0, 0.18)
        cr.fill()
        self.bild_malen(cr, mit_neu=True)
        if self.auswahl is not None:
            x, y, w, h = form_rahmen(self.auswahl)
            pad = 6 / self.zoom
            cr.set_source_rgb(*AKZENT)
            cr.set_line_width(1.5 / self.zoom)
            cr.set_dash([5 / self.zoom, 4 / self.zoom])
            cr.rectangle(x - pad, y - pad, w + 2 * pad, h + 2 * pad)
            cr.stroke()
            cr.set_dash([])
        if self.neu is not None and self.neu["typ"] == "zuschnitt":
            x, y, w, h = form_rahmen(self.neu)
            cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            cr.rectangle(0, 0, bw, bh)
            cr.rectangle(x, y, w, h)
            cr.set_source_rgba(0, 0, 0, 0.5)
            cr.fill()
            cr.set_fill_rule(cairo.FILL_RULE_WINDING)
            cr.rectangle(x, y, w, h)
            cr.set_source_rgb(1, 1, 1)
            cr.set_line_width(2 / self.zoom)
            cr.stroke()
        cr.restore()
        return True

    def bild_malen(self, cr, mit_neu=False):
        Gdk.cairo_set_source_pixbuf(cr, self.basis, 0, 0)
        if self.zoom < 1:
            cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint()
        # Verpixeln zuerst (liegt „im“ Bild), dann alles andere
        formen = list(self.formen) + ([self.neu] if mit_neu and self.neu is not None
                                       and self.neu["typ"] != "zuschnitt" else [])
        for f in sorted(formen, key=lambda f: f["typ"] != "pixel"):
            form_zeichnen(cr, f, self.basis, self.pixel_cache)

    def ergebnis(self):
        bw, bh = self.basis.get_width(), self.basis.get_height()
        fl = cairo.ImageSurface(cairo.FORMAT_ARGB32, bw, bh)
        cr = cairo.Context(fl)
        alt = self.zoom
        self.zoom = 1
        self.bild_malen(cr)
        self.zoom = alt
        return Gdk.pixbuf_get_from_surface(fl, 0, 0, bw, bh)

    # -------------------------------------------------------------- Maus
    def treffer(self, x, y):
        for f in reversed(self.formen):
            fx, fy, fw, fh = form_rahmen(f)
            pad = 8 / self.zoom
            if fx - pad <= x <= fx + fw + pad and fy - pad <= y <= fy + fh + pad:
                return f
        return None

    def druck(self, _w, ev):
        self.flaeche.grab_focus()
        if ev.button != 1:
            return False
        x, y = self.bildpunkt(ev)
        t = self.werkzeug
        if t == "zeiger":
            self.auswahl = self.treffer(x, y)
            if self.auswahl is not None:
                self.merken()
                self.ziehen_von = (x, y)
        elif t == "text":
            self.text_eingeben(x, y)
        elif t == "nummer":
            self.merken()
            n = 1 + max([f["n"] for f in self.formen if f["typ"] == "nummer"], default=0)
            self.formen.append({"typ": "nummer", "x": x, "y": y, "n": n, "farbe": self.farbe,
                                "groesse": 13 * self.bildskala() + self.breite * self.bildskala()})
        elif t == "stift":
            self.neu = {"typ": "stift", "punkte": [(x, y)], "farbe": self.farbe, "breite": self.strich()}
        else:
            self.neu = {"typ": t, "a": (x, y), "b": (x, y), "farbe": self.farbe, "breite": self.strich()}
            if t == "marker":
                self.neu["farbe"] = self.farbe if self.farbe != FARBEN[0][0] else "#facc15"
        self.flaeche.queue_draw()
        return True

    def bewegt(self, _w, ev):
        x, y = self.bildpunkt(ev)
        if self.ziehen_von is not None and self.auswahl is not None:
            verschieben(self.auswahl, x - self.ziehen_von[0], y - self.ziehen_von[1])
            self.ziehen_von = (x, y)
            self.pixel_cache.clear()
        elif self.neu is not None:
            if self.neu["typ"] == "stift":
                self.neu["punkte"].append((x, y))
            else:
                ax, ay = self.neu["a"]
                if ev.state & Gdk.ModifierType.SHIFT_MASK:
                    dx, dy = x - ax, y - ay
                    if self.neu["typ"] in ("linie", "pfeil"):
                        w = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
                        lg = math.hypot(dx, dy)
                        x, y = ax + lg * math.cos(w), ay + lg * math.sin(w)
                    else:
                        m = max(abs(dx), abs(dy))
                        x, y = ax + math.copysign(m, dx), ay + math.copysign(m, dy)
                self.neu["b"] = (x, y)
        else:
            return False
        self.flaeche.queue_draw()
        return True

    def los(self, _w, ev):
        if ev.button != 1:
            return False
        if self.ziehen_von is not None:
            self.ziehen_von = None
            return True
        f, self.neu = self.neu, None
        if f is None:
            return True
        x, y, w, h = form_rahmen(f)
        if f["typ"] == "zuschnitt":
            if w >= 8 and h >= 8:
                self.zuschneiden(x, y, w, h)
        elif f["typ"] == "stift" and len(f["punkte"]) > 1 or w >= 3 or h >= 3:
            self.merken()
            self.formen.append(f)
        self.flaeche.queue_draw()
        return True

    def zuschneiden(self, x, y, w, h):
        x, y = max(0, int(x)), max(0, int(y))
        w = min(int(w), self.basis.get_width() - x)
        h = min(int(h), self.basis.get_height() - y)
        if w < 2 or h < 2:
            return
        self.merken()
        # Formen ins Bild „einbrennen“, dann zuschneiden – so bleibt nichts außerhalb hängen
        voll = self.ergebnis()
        self.basis = voll.new_subpixbuf(x, y, w, h).copy()
        self.formen = []
        self.pixel_cache.clear()
        self.werkzeug_setzen("pfeil")

    def text_eingeben(self, x, y):
        dlg = Gtk.Dialog(title="Text", transient_for=self, modal=True)
        dlg.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
        ok = dlg.add_button("Einfügen", Gtk.ResponseType.OK)
        ok.get_style_context().add_class("suggested-action")
        dlg.set_default_response(Gtk.ResponseType.OK)
        e = Gtk.Entry(activates_default=True, width_chars=36, margin=14)
        dlg.get_content_area().pack_start(e, False, False, 0)
        dlg.show_all()
        antwort = dlg.run()
        text = e.get_text().strip()
        dlg.destroy()
        if antwort == Gtk.ResponseType.OK and text:
            self.merken()
            self.formen.append({"typ": "text", "x": x, "y": y, "text": text, "farbe": self.farbe,
                                "groesse": (14 + self.breite * 2.5) * self.bildskala()})
            self.flaeche.queue_draw()

    # ------------------------------------------------------------------ Tasten
    def taste(self, _w, ev):
        strg = ev.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.MOD4_MASK)
        k = Gdk.keyval_to_lower(ev.keyval)
        if strg:
            if k == Gdk.KEY_z and ev.state & Gdk.ModifierType.SHIFT_MASK or k == Gdk.KEY_y:
                self.wiederholen()
            elif k == Gdk.KEY_z:
                self.rueckgaengig()
            elif k == Gdk.KEY_c:
                self.kopieren()
            elif k == Gdk.KEY_s:
                self.sichern_unter() if ev.state & Gdk.ModifierType.SHIFT_MASK else self.fertig()
            elif k == Gdk.KEY_w:
                self.schliessen_fragen()
            else:
                return False
            return True
        if k in (Gdk.KEY_Delete, Gdk.KEY_BackSpace) and self.auswahl is not None:
            self.merken()
            self.formen = [f for f in self.formen if f is not self.auswahl]
            self.auswahl = None
            self.flaeche.queue_draw()
            return True
        if k == Gdk.KEY_Escape:
            if self.auswahl is not None or self.neu is not None:
                self.auswahl = self.neu = None
                self.flaeche.queue_draw()
            else:
                self.schliessen_fragen()
            return True
        for art, _tipp, buchstabe in WERKZEUGE:
            if k == Gdk.keyval_from_name(buchstabe):
                self.werkzeug_setzen(art)
                return True
        return False

    # ---------------------------------------------------------------- Ergebnis
    def kopieren(self):
        pb = self.ergebnis()
        ziel = self.gesichert_pfad or self.pfad
        if ziel is not None and not self.geaendert:
            kopieren(ziel)
        else:
            import tempfile
            tmp = Path(tempfile.mkstemp(prefix="nordlicht-foto-", suffix=".png")[1])
            pb.savev(str(tmp), "png", [], [])
            kopieren(tmp)
        melden("In die Zwischenablage kopiert", "Mit Strg+V einfügen")

    def uebernehmen(self):
        self.uebernehmen_cb(self.ergebnis())
        self.geaendert = False
        self.schliessen()

    def fertig(self):
        if self.uebernehmen_cb is not None:
            self.uebernehmen()
            return
        pb = self.ergebnis()
        pfad = sichern(pb, self.pfad)
        kopieren(pfad)
        melden("Bildschirmfoto gesichert", f"{pfad.parent.name}/{pfad.name} · auch in der Zwischenablage")
        self.geaendert = False
        self.schliessen()

    def sichern_unter(self):
        dlg = Gtk.FileChooserDialog(title="Bildschirmfoto sichern", transient_for=self,
                                    action=Gtk.FileChooserAction.SAVE)
        dlg.add_buttons("Abbrechen", Gtk.ResponseType.CANCEL, "Sichern", Gtk.ResponseType.OK)
        dlg.set_do_overwrite_confirmation(True)
        ordner = (self.pfad.parent if self.pfad else bild_ordner())
        ordner.mkdir(parents=True, exist_ok=True)
        dlg.set_current_folder(str(ordner))
        dlg.set_current_name(self.pfad.name if self.pfad else neuer_name(ordner, "Bildschirmfoto", "png").name)
        for name, muster in (("PNG", "*.png"), ("JPEG", "*.jpg")):
            fl = Gtk.FileFilter()
            fl.set_name(name)
            fl.add_pattern(muster)
            dlg.add_filter(fl)
        if dlg.run() == Gtk.ResponseType.OK:
            ziel = Path(dlg.get_filename())
            if ziel.suffix.lower() not in (".png", ".jpg", ".jpeg"):
                ziel = ziel.with_suffix(".png")
            self.gesichert_pfad = sichern(self.ergebnis(), ziel)
            self.geaendert = False
            melden("Bildschirmfoto gesichert", str(self.gesichert_pfad.name))
        dlg.destroy()

    def schliessen_fragen(self, *_):
        if self.uebernehmen_cb is not None:
            if self.geaendert:
                dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                        buttons=Gtk.ButtonsType.NONE, text="Änderungen übernehmen?")
                dlg.format_secondary_text("Sonst wird das Bildschirmfoto so angehängt, wie es war.")
                dlg.add_button("Verwerfen", Gtk.ResponseType.REJECT)
                dlg.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
                dlg.add_button("Übernehmen", Gtk.ResponseType.OK).get_style_context().add_class("suggested-action")
                antwort = dlg.run()
                dlg.destroy()
                if antwort == Gtk.ResponseType.OK:
                    self.uebernehmen()
                    return True
                if antwort != Gtk.ResponseType.REJECT:
                    return True
            self.schliessen()
            return True
        if self.geaendert and (self.formen or self.verlauf or self.pfad is None):
            dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                    buttons=Gtk.ButtonsType.NONE, text="Bildschirmfoto sichern?")
            dlg.format_secondary_text("Sonst gehen das Bild und deine Markierungen verloren.")
            dlg.add_button("Verwerfen", Gtk.ResponseType.REJECT).get_style_context().add_class("destructive-action")
            dlg.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
            dlg.add_button("Sichern", Gtk.ResponseType.OK).get_style_context().add_class("suggested-action")
            antwort = dlg.run()
            dlg.destroy()
            if antwort == Gtk.ResponseType.OK:
                self.fertig()
                return True
            if antwort != Gtk.ResponseType.REJECT:
                return True
        self.schliessen()
        return True

    def schliessen(self):
        self.destroy()
        if self.fertig_cb:
            GLib.idle_add(self.fertig_cb)
