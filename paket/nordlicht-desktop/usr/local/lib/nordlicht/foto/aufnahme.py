"""Bildschirmaufnahme mit ffmpeg (x11grab) – als MP4 (H.264) oder GIF, optional mit Ton.

Während der Aufnahme zeigt die Menüleiste einen roten Punkt mit der Laufzeit (Klick = Stopp).
Ein zweites „nordlicht-foto --leiste“ bzw. „--aufnahme-stopp“ (⇧⌘5) beendet sie ebenfalls.
Danach erscheint die Vorschau-Kachel unten rechts."""
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from gi.repository import GLib, Gtk

from gemeinsam import AUFNAHME_STATUS, Vorschau, melden, neuer_name, video_ordner


def laeuft():
    """PID einer laufenden Aufnahme oder None."""
    try:
        pid = int(json.loads(AUFNAHME_STATUS.read_text())["pid"])
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError, KeyError):
        return None


def stoppen():
    pid = laeuft()
    if pid:
        os.kill(pid, signal.SIGUSR1)
        return True
    return False


def roter_punkt(groesse=44):
    """Aufnahme-Symbol für die Menüleiste: roter Punkt mit hellem Ring."""
    import cairo
    from gi.repository import Gdk
    fl = cairo.ImageSurface(cairo.FORMAT_ARGB32, groesse, groesse)
    cr = cairo.Context(fl)
    m = groesse / 2
    cr.arc(m, m, groesse * 0.36, 0, 6.2832)
    cr.set_source_rgb(0.94, 0.27, 0.27)
    cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, 0.9)
    cr.set_line_width(groesse * 0.07)
    cr.stroke()
    return Gdk.pixbuf_get_from_surface(fl, 0, 0, groesse, groesse)


def gerade(n):
    return max(2, int(n) // 2 * 2)


class Aufnahme:
    def __init__(self, bereich, konf, fertig):
        self.konf, self.fertig_cb = konf, fertig
        x, y, w, h = bereich
        self.x, self.y, self.w, self.h = int(x), int(y), gerade(w), gerade(h)
        self.format = konf.get("format", "mp4")
        ordner = video_ordner()
        ordner.mkdir(parents=True, exist_ok=True)
        self.ziel = neuer_name(ordner, "Bildschirmaufnahme", "gif" if self.format == "gif" else "mp4")
        self.video = (Path(tempfile.mkstemp(prefix="nordlicht-aufnahme-", suffix=".mp4")[1])
                      if self.format == "gif" else self.ziel)
        self.start = time.monotonic()
        self.proc = None
        self.symbol = None
        self.pille = None

    def befehl(self):
        anzeige = os.environ.get("DISPLAY", ":0")
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
               "-f", "x11grab", "-draw_mouse", "1" if self.konf.get("zeiger", True) else "0",
               "-framerate", "30", "-video_size", f"{self.w}x{self.h}",
               "-thread_queue_size", "512", "-i", f"{anzeige}+{self.x},{self.y}"]
        ton = self.konf.get("ton", "aus") if self.format == "mp4" else "aus"
        if ton in ("mikrofon", "system"):
            quelle = "default" if ton == "mikrofon" else "@DEFAULT_MONITOR@"
            cmd += ["-f", "pulse", "-thread_queue_size", "1024", "-i", quelle]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"]
        if ton in ("mikrofon", "system"):
            cmd += ["-c:a", "aac", "-b:a", "160k"]
        cmd += ["-movflags", "+faststart", str(self.video)]
        return cmd

    def los(self):
        if not shutil.which("ffmpeg"):
            melden("Aufnahme nicht möglich", "ffmpeg fehlt – bitte Nordlicht aktualisieren.", "dialog-error")
            return False
        self.log = open(tempfile.mkstemp(prefix="nordlicht-aufnahme-", suffix=".log")[1], "w")
        self.proc = subprocess.Popen(self.befehl(), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=self.log)
        AUFNAHME_STATUS.write_text(json.dumps({"pid": os.getpid(), "ziel": str(self.ziel)}))
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.stopp)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self.stopp)
        self.anzeigen()
        GLib.timeout_add(500, self.ticken)
        return True

    # -------------------------------------------------- Anzeige während der Aufnahme
    def anzeigen(self):
        # roter Punkt in der Menüleiste (Systray); ohne Systray eine kleine Pille oben
        self.symbol = Gtk.StatusIcon.new_from_pixbuf(roter_punkt())
        self.symbol.set_tooltip_text("Bildschirmaufnahme läuft – Klick beendet sie")
        self.symbol.connect("activate", lambda *_: self.stopp())
        self.symbol.connect("popup-menu", lambda *_: self.stopp())
        GLib.timeout_add(1500, self.pille_falls_noetig)
        melden("Bildschirmaufnahme läuft", "Beenden: roter Punkt oben in der Menüleiste oder ⇧⌘5", "media-record")

    def pille_falls_noetig(self):
        if self.proc is None or (self.symbol is not None and self.symbol.is_embedded()):
            return False
        w = Gtk.Window(type=Gtk.WindowType.TOPLEVEL, title="Aufnahme")
        w.set_decorated(False)
        w.set_keep_above(True)
        w.set_skip_taskbar_hint(True)
        w.set_skip_pager_hint(True)
        w.set_accept_focus(False)
        w.stick()
        box = Gtk.Box(spacing=8, margin=6)
        self.pillen_text = Gtk.Label(label="● 0:00")
        box.pack_start(self.pillen_text, False, False, 4)
        b = Gtk.Button(label="Stopp")
        b.get_style_context().add_class("destructive-action")
        b.connect("clicked", lambda *_: self.stopp())
        box.pack_start(b, False, False, 0)
        w.add(box)
        w.show_all()
        # nicht in den aufgenommenen Bereich legen, wenn es sich vermeiden lässt
        sw = w.get_screen().get_width()
        wx, wy = sw // 2 - 70, 40
        if self.y <= wy <= self.y + self.h and self.x <= wx <= self.x + self.w:
            wy = self.y + self.h + 12 if self.y + self.h + 60 < w.get_screen().get_height() else max(0, self.y - 50)
        w.move(wx, wy)
        self.pille = w
        return False

    def ticken(self):
        if self.proc is None:
            return False
        s = int(time.monotonic() - self.start)
        text = f"{s // 60}:{s % 60:02d}"
        if self.symbol is not None:
            self.symbol.set_tooltip_text(f"Bildschirmaufnahme läuft ({text}) – Klick beendet sie")
        if self.pille is not None:
            self.pillen_text.set_markup(f'<span foreground="#ef4444">●</span> {text}')
        if self.proc.poll() is not None:   # ffmpeg von selbst beendet → Fehler
            self.stopp()
            return False
        return True

    # ----------------------------------------------------------------- Stopp
    def stopp(self, *_):
        if self.proc is None:
            return False
        proc, self.proc = self.proc, None
        if self.symbol is not None:
            self.symbol.set_visible(False)
        if self.pille is not None:
            self.pille.destroy()
        try:
            proc.stdin.write(b"q")
            proc.stdin.flush()
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        try:
            AUFNAHME_STATUS.unlink()
        except OSError:
            pass
        self.log.close()
        if not self.video.exists() or self.video.stat().st_size < 1000:
            fehler = Path(self.log.name).read_text(errors="replace").strip().splitlines()[-1:] or ["unbekannt"]
            melden("Aufnahme fehlgeschlagen", fehler[0][:200], "dialog-error")
            self.fertig_cb()
            return False
        if self.format == "gif":
            melden("GIF wird erstellt …", self.ziel.name)
            filt = ("fps=12,scale='min(960,iw)':-2:flags=lanczos,split[a][b];"
                    "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a")
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(self.video),
                            "-vf", filt, str(self.ziel)], stdin=subprocess.DEVNULL)
            self.video.unlink(missing_ok=True)
        os.unlink(self.log.name)
        bild = self.standbild()
        melden("Bildschirmaufnahme gesichert", f"{self.ziel.parent.name}/{self.ziel.name}", "media-record")
        Vorschau(self.ziel, video=True, bild=bild, fertig=self.fertig_cb)
        return False

    def standbild(self):
        try:
            from gi.repository import GdkPixbuf
            tmp = Path(tempfile.mkstemp(prefix="nordlicht-standbild-", suffix=".png")[1])
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", "0.3", "-i", str(self.ziel),
                            "-frames:v", "1", "-vf", "scale=480:-2", str(tmp)], stdin=subprocess.DEVNULL, timeout=20)
            pb = GdkPixbuf.Pixbuf.new_from_file(str(tmp))
            tmp.unlink(missing_ok=True)
            return pb
        except Exception:  # noqa: BLE001 – ohne Standbild zeigt die Kachel eine Fläche
            return None
