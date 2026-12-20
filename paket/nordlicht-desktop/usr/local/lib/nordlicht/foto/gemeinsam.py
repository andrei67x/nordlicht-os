"""Gemeinsames für Nordlicht Bildschirmfoto: Einstellungen, Aufnehmen, Sichern, Zwischenablage,
Fensterliste und die kleine Vorschau-Kachel unten rechts (wie beim Mac)."""
import datetime
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

try:
    gi.require_version("Wnck", "3.0")
    from gi.repository import Wnck  # noqa: E402
except (ValueError, ImportError):
    Wnck = None

KONF = Path.home() / ".config/nordlicht/foto.json"
STANDARD = {
    "nach_foto": "vorschau",   # vorschau = sichern + kopieren + Kachel · bearbeiten = gleich in den Editor
    "timer": 0,
    "ton": "aus",              # aus · mikrofon · system
    "format": "mp4",           # mp4 · gif
    "zeiger": True,
    "letzter_bereich": None,
}
AKZENT = (0.31, 0.61, 0.88)      # Leuchtsignal-Blau für Rahmen und Griffe
LAUF = Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir())
AUFNAHME_STATUS = LAUF / "nordlicht-aufnahme.json"


# --------------------------------------------------------------- Einstellungen ---
def konf_lesen():
    k = dict(STANDARD)
    try:
        k.update({a: b for a, b in json.loads(KONF.read_text()).items() if a in STANDARD})
    except (OSError, ValueError):
        pass
    return k


def konf_schreiben(k):
    try:
        KONF.parent.mkdir(parents=True, exist_ok=True)
        KONF.write_text(json.dumps({a: k.get(a) for a in STANDARD}, indent=1))
    except OSError:
        pass


# -------------------------------------------------------------------- Ordner ---
def xdg_ordner(art, ersatz):
    try:
        p = subprocess.run(["xdg-user-dir", art], capture_output=True, text=True, timeout=3).stdout.strip()
        if p and p != str(Path.home()):
            return Path(p)
    except (OSError, subprocess.SubprocessError):
        pass
    return Path.home() / ersatz


def bild_ordner():
    return xdg_ordner("PICTURES", "Bilder") / "Bildschirmfotos"


def video_ordner():
    return xdg_ordner("VIDEOS", "Videos") / "Bildschirmaufnahmen"


def neuer_name(ordner, vorsilbe, endung):
    jetzt = datetime.datetime.now()
    basis = f"{vorsilbe} {jetzt:%Y-%m-%d} um {jetzt:%H.%M.%S}"
    pfad = ordner / f"{basis}.{endung}"
    n = 2
    while pfad.exists():
        pfad = ordner / f"{basis} ({n}).{endung}"
        n += 1
    return pfad


# ------------------------------------------------------------------ Aufnehmen ---
def skala():
    try:
        return max(1, Gdk.get_default_root_window().get_scale_factor())
    except (AttributeError, TypeError):
        return 1


def bildschirm_bild():
    """Ganzer Bildschirm (alle Monitore) in echten Pixeln."""
    root = Gdk.get_default_root_window()
    return Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height())


def ausschnitt(pb, x, y, w, h):
    x, y = max(0, int(x)), max(0, int(y))
    w = min(int(w), pb.get_width() - x)
    h = min(int(h), pb.get_height() - y)
    if w < 1 or h < 1:
        return None
    return pb.new_subpixbuf(x, y, w, h).copy()


def fenster_liste():
    """Sichtbare Fenster der aktuellen Arbeitsfläche, oberstes zuletzt: [(x, y, w, h, name)] in Pixeln."""
    if Wnck is None:
        return []
    try:
        scr = Wnck.Screen.get_default()
        scr.force_update()
        ws = scr.get_active_workspace()
        aus = []
        for w in scr.get_windows_stacked():
            if w.get_window_type() in (Wnck.WindowType.DESKTOP, Wnck.WindowType.DOCK, Wnck.WindowType.SPLASHSCREEN):
                continue
            if w.is_minimized() or (ws is not None and not w.is_visible_on_workspace(ws)):
                continue
            if w.get_pid() == os.getpid():
                continue
            x, y, bw, bh = w.get_geometry()
            if bw > 20 and bh > 20:
                aus.append((x, y, bw, bh, w.get_name() or ""))
        return aus
    except Exception:  # noqa: BLE001 – ohne Fensterliste geht es trotzdem
        return []


def aktives_fenster():
    if Wnck is not None:
        try:
            scr = Wnck.Screen.get_default()
            scr.force_update()
            w = scr.get_active_window()
            if w is not None and w.get_window_type() not in (Wnck.WindowType.DESKTOP, Wnck.WindowType.DOCK):
                return w.get_geometry()
        except Exception:  # noqa: BLE001
            pass
    return None


# ------------------------------------------------------------ Sichern & teilen ---
def sichern(pb, pfad=None):
    if pfad is None:
        ordner = bild_ordner()
        ordner.mkdir(parents=True, exist_ok=True)
        pfad = neuer_name(ordner, "Bildschirmfoto", "png")
    pfad = Path(pfad)
    endung = pfad.suffix.lower().lstrip(".")
    typ = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png"}.get(endung, "png")
    pb.savev(str(pfad), typ, ["quality"] if typ == "jpeg" else [], ["92"] if typ == "jpeg" else [])
    return pfad


def kopieren(pfad=None, pb=None):
    """Bild in die Zwischenablage. xclip bleibt im Hintergrund und liefert das Bild,
    auch wenn Nordlicht-Bildschirmfoto schon beendet ist."""
    if pfad and shutil.which("xclip"):
        try:
            subprocess.Popen(["xclip", "-selection", "clipboard", "-t", "image/png", "-i", str(pfad)],
                             start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError:
            pass
    if pb is None and pfad:
        pb = GdkPixbuf.Pixbuf.new_from_file(str(pfad))
    if pb is not None:
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_image(pb)
        cb.store()
        return True
    return False


def melden(titel, text="", icon="nordlicht-foto"):
    if shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", "Bildschirmfoto", "-i", icon, titel, text],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def oeffnen(pfad):
    subprocess.Popen(["xdg-open", str(pfad)], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def arbeitsflaeche():
    try:
        anz = Gdk.Display.get_default()
        mon = anz.get_primary_monitor() or anz.get_monitor(0)
        return mon.get_workarea()
    except (AttributeError, TypeError):
        return None


def abgerundet(cr, x, y, w, h, r):
    import math
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


# -------------------------------------------------------------- Vorschau-Kachel ---
class Vorschau(Gtk.Window):
    """Kleine Kachel unten rechts: Klick = bearbeiten (Foto) bzw. abspielen (Video),
    in andere Programme ziehbar, verschwindet nach ein paar Sekunden."""

    def __init__(self, pfad, video=False, bild=None, fertig=None):
        super().__init__(type=Gtk.WindowType.TOPLEVEL, title="Bildschirmfoto")
        self.pfad, self.video, self.fertig = Path(pfad), video, fertig
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis is not None:
            self.set_visual(vis)
        if bild is None and not video:
            bild = GdkPixbuf.Pixbuf.new_from_file(str(pfad))
        breite = 230
        if bild is not None:
            hoehe = max(60, min(170, round(breite * bild.get_height() / max(1, bild.get_width()))))
            s = self.get_scale_factor()
            self.klein = bild.scale_simple(breite * s, hoehe * s, GdkPixbuf.InterpType.BILINEAR)
        else:
            hoehe, self.klein = 130, None
        self.bw, self.bh = breite, hoehe
        self.set_default_size(breite + 16, hoehe + 16)
        self.connect("draw", self.zeichnen)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK
                        | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("button-release-event", self.klick)
        self.connect("enter-notify-event", lambda *_: self.verlaengern(True))
        self.connect("leave-notify-event", lambda *_: self.verlaengern(False))
        # Ziehen in Mail, Chat, Dateien … wie beim Mac
        self.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [], Gdk.DragAction.COPY)
        self.drag_source_add_uri_targets()
        self.connect("drag-data-get", lambda _w, _c, sel, *_: sel.set_uris([self.pfad.as_uri()]))
        self.connect("drag-end", lambda *_: self.schliessen())
        wa = arbeitsflaeche()
        if wa is not None:
            self.move(wa.x + wa.width - breite - 16 - 18, wa.y + wa.height - hoehe - 16 - 18)
        self.ueber = False
        self.zeit = GLib.timeout_add_seconds(7, self.schliessen)
        self.show_all()

    def verlaengern(self, drin):
        self.ueber = drin
        if self.zeit:
            GLib.source_remove(self.zeit)
        self.zeit = None if drin else GLib.timeout_add_seconds(4, self.schliessen)

    def zeichnen(self, _w, cr):
        import cairo
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        abgerundet(cr, 4, 6, self.bw + 8, self.bh + 8, 14)
        cr.set_source_rgba(0, 0, 0, 0.28)
        cr.fill()
        abgerundet(cr, 4, 4, self.bw + 8, self.bh + 8, 14)
        cr.set_source_rgb(1, 1, 1)
        cr.fill()
        abgerundet(cr, 8, 8, self.bw, self.bh, 10)
        cr.save()
        cr.clip()
        if self.klein is not None:
            s = self.get_scale_factor()
            cr.translate(8, 8)
            cr.scale(1 / s, 1 / s)
            Gdk.cairo_set_source_pixbuf(cr, self.klein, 0, 0)
            cr.paint()
        else:
            cr.set_source_rgb(0.08, 0.16, 0.27)
            cr.paint()
        cr.restore()
        if self.video:   # Abspiel-Dreieck
            mx, my = 8 + self.bw / 2, 8 + self.bh / 2
            cr.arc(mx, my, 24, 0, 6.2832)
            cr.set_source_rgba(0, 0, 0, 0.5)
            cr.fill()
            cr.move_to(mx - 8, my - 12)
            cr.line_to(mx + 13, my)
            cr.line_to(mx - 8, my + 12)
            cr.close_path()
            cr.set_source_rgb(1, 1, 1)
            cr.fill()
        return True

    def klick(self, _w, ev):
        if ev.button == 3:
            oeffnen(self.pfad.parent)
        elif self.video:
            oeffnen(self.pfad)
        else:
            subprocess.Popen(["nordlicht-foto", "--bearbeiten", str(self.pfad)], start_new_session=True)
        self.schliessen()
        return True

    def schliessen(self, *_):
        if self.zeit:
            GLib.source_remove(self.zeit)
            self.zeit = None
        self.destroy()
        if self.fertig:
            self.fertig()
        return False
