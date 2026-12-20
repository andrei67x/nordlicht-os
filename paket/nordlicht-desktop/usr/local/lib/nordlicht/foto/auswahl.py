"""Bereich wählen – über dem eingefrorenen Bildschirm.

Ziehen = Bereich · Klick = Fenster unter dem Zeiger · Leertaste = ganzer Bildschirm ·
Pfeiltasten = Auswahl um 1 Pixel verschieben (mit ⇧ vergrößern) · Enter = übernehmen · Esc = abbrechen.
Eine Lupe zeigt die Pixel unter dem Zeiger, die Größe steht an der Auswahl.
Alle Maße intern in echten Bildschirmpixeln (Retina: doppelt so viele wie logische Punkte)."""
import cairo
from gi.repository import Gdk, GdkPixbuf, Gtk, Pango, PangoCairo

from gemeinsam import AKZENT, abgerundet, fenster_liste

DUNKEL = 0.42
LUPE_R, LUPE_ZOOM, LUPE_PIX = 64, 8, 15


class Auswahl(Gtk.Window):
    def __init__(self, bild, fertig, aufnahme=False, bereich=None):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.bild, self.fertig, self.aufnahme = bild, fertig, aufnahme
        self.s = self.get_scale_factor()
        root = Gdk.get_default_root_window()
        self.set_default_size(root.get_width(), root.get_height())
        self.move(0, 0)
        self.set_app_paintable(True)
        self.quelle = None                    # Cairo-Fläche des Bildschirmfotos (in Pixeln)
        self.fenster = fenster_liste()
        self.start = self.ende = None         # Ziehen (Pixel)
        self.auswahl = tuple(bereich) if bereich else None
        self.zeiger = None
        self.schwebend = None
        self.zieht = False
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self.zeichnen)
        self.connect("button-press-event", self.druck)
        self.connect("button-release-event", self.los)
        self.connect("motion-notify-event", self.bewegt)
        self.connect("key-press-event", self.taste)
        self.connect("map-event", self.gezeigt)
        self.show_all()

    # ---------------------------------------------------------------- Hilfen
    def px(self, ev):
        return int(ev.x * self.s), int(ev.y * self.s)

    def gezeigt(self, *_):
        win = self.get_window()
        win.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), "crosshair"))
        seat = self.get_display().get_default_seat()
        for _ in range(20):   # Tastatur & Maus fangen (klappt manchmal erst im zweiten Anlauf)
            if seat.grab(win, Gdk.SeatCapabilities.ALL, True, None, None, None, None) == Gdk.GrabStatus.SUCCESS:
                break
        self.present()
        return False

    def beenden(self, bereich):
        seat = self.get_display().get_default_seat()
        seat.ungrab()
        self.hide()
        self.destroy()
        # Ein Moment, damit das Auswahl-Fenster sicher weg ist (für Aufnahmen wichtig)
        from gi.repository import GLib
        GLib.timeout_add(60, lambda: (self.fertig(bereich), False)[1])

    def rechteck(self):
        if self.start and self.ende:
            (x1, y1), (x2, y2) = self.start, self.ende
            return min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)
        return self.auswahl

    def fenster_bei(self, x, y):
        for fx, fy, fw, fh, _n in reversed(self.fenster):
            if fx <= x < fx + fw and fy <= y < fy + fh:
                bx, by = max(0, fx), max(0, fy)
                return bx, by, min(fx + fw, self.bild.get_width()) - bx, min(fy + fh, self.bild.get_height()) - by
        return None

    def ganz(self):
        return 0, 0, self.bild.get_width(), self.bild.get_height()

    # -------------------------------------------------------------- Ereignisse
    def druck(self, _w, ev):
        if ev.button == 3:
            self.beenden(None)
            return True
        if ev.button == 1:
            self.start = self.ende = self.px(ev)
            self.zieht = True
        return True

    def los(self, _w, ev):
        if ev.button != 1 or not self.zieht:
            return True
        self.zieht = False
        x, y, w, h = self.rechteck()
        if w < 4 or h < 4:   # nur geklickt → Fenster darunter (oder alles)
            self.beenden(self.fenster_bei(*self.px(ev)) or self.ganz())
        else:
            self.beenden((x, y, w, h))
        return True

    def bewegt(self, _w, ev):
        self.zeiger = self.px(ev)
        if self.zieht:
            self.ende = self.zeiger
        else:
            self.schwebend = self.fenster_bei(*self.zeiger)
        self.queue_draw()
        return True

    def taste(self, _w, ev):
        k = ev.keyval
        if k == Gdk.KEY_Escape:
            self.beenden(None)
        elif k == Gdk.KEY_space:
            self.beenden(self.ganz())
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            r = self.rechteck() or self.schwebend or self.ganz()
            self.beenden(r)
        elif k in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down) and self.rechteck():
            x, y, w, h = self.rechteck()
            dx = {Gdk.KEY_Left: -1, Gdk.KEY_Right: 1}.get(k, 0)
            dy = {Gdk.KEY_Up: -1, Gdk.KEY_Down: 1}.get(k, 0)
            if ev.state & Gdk.ModifierType.SHIFT_MASK:
                w, h = max(4, w + dx), max(4, h + dy)
            else:
                x, y = x + dx, y + dy
            self.start, self.ende = (x, y), (x + w, y + h)
            self.queue_draw()
        return True

    # ---------------------------------------------------------------- Zeichnen
    def zeichnen(self, _w, cr):
        if self.quelle is None:
            self.quelle = Gdk.cairo_surface_create_from_pixbuf(self.bild, self.s, self.get_window())
        cr.set_source_surface(self.quelle, 0, 0)
        cr.paint()
        breite, hoehe = self.bild.get_width() / self.s, self.bild.get_height() / self.s

        r = self.rechteck() if (self.zieht or self.auswahl) else None
        hervor = r or self.schwebend
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.rectangle(0, 0, breite, hoehe)
        if hervor:
            x, y, w, h = (v / self.s for v in hervor)
            cr.rectangle(x, y, w, h)
        cr.set_source_rgba(0.02, 0.05, 0.10, DUNKEL)
        cr.fill()
        cr.set_fill_rule(cairo.FILL_RULE_WINDING)

        if hervor:
            x, y, w, h = (v / self.s for v in hervor)
            rot = self.aufnahme
            farbe = (0.94, 0.27, 0.27) if rot else AKZENT
            cr.set_line_width(2 if r else 3)
            if not r:
                cr.set_dash([])
            cr.rectangle(x - 1, y - 1, w + 2, h + 2)
            cr.set_source_rgb(*farbe)
            cr.stroke()
            if r:
                for gx, gy in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)):
                    cr.arc(gx, gy, 4.5, 0, 6.2832)
                    cr.set_source_rgb(1, 1, 1)
                    cr.fill_preserve()
                    cr.set_source_rgb(*farbe)
                    cr.set_line_width(1.5)
                    cr.stroke()
            pw, ph = hervor[2], hervor[3]
            self.etikett(cr, f"{pw} × {ph}", x + w, y + h + 8, rechts=True, unten_grenze=hoehe)

        self.hinweis(cr, breite)
        if self.zeiger and not self.aufnahme:
            self.lupe(cr, breite, hoehe)
        return True

    def etikett(self, cr, text, x, y, rechts=False, unten_grenze=None):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Inter Bold 9"))
        lay.set_text(text, -1)
        tw, th = lay.get_pixel_size()
        bx = x - tw - 16 if rechts else x
        by = y if unten_grenze is None or y + th + 8 < unten_grenze else y - th - 30
        bx = max(4, bx)
        abgerundet(cr, bx, by, tw + 16, th + 8, (th + 8) / 2)
        cr.set_source_rgba(0.05, 0.10, 0.18, 0.88)
        cr.fill()
        cr.move_to(bx + 8, by + 4)
        cr.set_source_rgb(1, 1, 1)
        PangoCairo.show_layout(cr, lay)

    def hinweis(self, cr, breite):
        if self.zieht:
            return
        text = ("Bereich für die Aufnahme aufziehen" if self.aufnahme else "Bereich aufziehen") + \
            "  ·  Klick = Fenster  ·  Leertaste = alles  ·  Esc = abbrechen"
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Inter 10"))
        lay.set_text(text, -1)
        tw, th = lay.get_pixel_size()
        x, y = (breite - tw) / 2 - 14, 46
        abgerundet(cr, x, y, tw + 28, th + 14, (th + 14) / 2)
        cr.set_source_rgba(0.05, 0.10, 0.18, 0.85)
        cr.fill()
        cr.move_to(x + 14, y + 7)
        cr.set_source_rgb(1, 1, 1)
        PangoCairo.show_layout(cr, lay)

    def lupe(self, cr, breite, hoehe):
        zx, zy = self.zeiger
        sub = None
        half = LUPE_PIX // 2
        sx, sy = zx - half, zy - half
        if 0 <= sx and 0 <= sy and sx + LUPE_PIX <= self.bild.get_width() and sy + LUPE_PIX <= self.bild.get_height():
            sub = self.bild.new_subpixbuf(sx, sy, LUPE_PIX, LUPE_PIX).scale_simple(
                LUPE_PIX * LUPE_ZOOM, LUPE_PIX * LUPE_ZOOM, GdkPixbuf.InterpType.NEAREST)
        lx, ly = zx / self.s + 28, zy / self.s + 28
        if lx + 2 * LUPE_R > breite:
            lx = zx / self.s - 28 - 2 * LUPE_R
        if ly + 2 * LUPE_R + 24 > hoehe:
            ly = zy / self.s - 28 - 2 * LUPE_R - 24
        cx, cy = lx + LUPE_R, ly + LUPE_R
        cr.save()
        cr.arc(cx, cy, LUPE_R, 0, 6.2832)
        cr.clip()
        cr.set_source_rgb(0.1, 0.1, 0.1)
        cr.paint()
        if sub is not None:
            g = LUPE_PIX * LUPE_ZOOM
            Gdk.cairo_set_source_pixbuf(cr, sub, cx - g / 2, cy - g / 2)
            cr.get_source().set_filter(cairo.FILTER_NEAREST)
            cr.paint()
        cr.set_source_rgba(*AKZENT, 0.9)
        cr.set_line_width(1)
        cr.rectangle(cx - LUPE_ZOOM / 2, cy - LUPE_ZOOM / 2, LUPE_ZOOM, LUPE_ZOOM)
        cr.stroke()
        cr.restore()
        cr.arc(cx, cy, LUPE_R, 0, 6.2832)
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(3)
        cr.stroke()
        self.etikett(cr, f"{zx}, {zy}", cx - 30, cy + LUPE_R + 6)
