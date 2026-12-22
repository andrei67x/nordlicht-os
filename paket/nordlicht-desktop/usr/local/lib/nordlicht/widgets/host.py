#!/usr/bin/python3
"""Nordlicht Widgets – frei platzierbare Karten auf dem Schreibtisch (Designsprachen Kai und Seezeichen).

Jedes Widget ist ein eigenes, rahmenloses Fenster unter allen anderen Fenstern. Es rastet in ein
Raster ein, lässt sich mit der Maus verschieben und an der Ecke rechts unten größer und kleiner
ziehen. Rechtsklick öffnet das Menü, das Zahnrad (erscheint beim Darüberfahren) die Anpassung.

  host.py            starten (normalerweise über nordlicht-widgets)
  host.py --vorschau DATEI.png BREITE HÖHE   alle Widgets in eine PNG zeichnen (Tests)

Einstellungen:  ~/.config/nordlicht/widgets.json   (Lage, Größe, Stil je Widget)
                ~/.config/nordlicht/widgets.conf   (Ort, Feiertage, an/aus – wie bisher)
Daten:          daten.py schreibt nach ~/.cache/nordlicht/widgets/*.txt
Signale:        SIGUSR1 = Look und Einstellungen neu laden
"""
import json
import math
import os
import signal
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402
import cairo  # noqa: E402

HOME = Path.home()
CONF_DIR = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "nordlicht"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", HOME / ".cache")) / "nordlicht" / "widgets"
JSON = CONF_DIR / "widgets.json"
CONF = CONF_DIR / "widgets.conf"
DATEN = Path(__file__).resolve().parent / "daten.py"
ROLLEN = Path("/usr/share/nordlicht/designsprache/rollen.json")
LOOKS = [HOME / ".local/share/nordlicht/looks", Path("/usr/share/nordlicht/looks")]

ZELLE = 20          # Rasterweite in Pixeln (logisch, HiDPI skaliert GTK selbst)
RAND = 10           # Platz um die Karte für den Schatten
BASIS_B = 300       # Entwurfsbreite der Karten (Inhalt skaliert mit)

ARTEN = {
    #  id         Name                   Breite Höhe  min. B/H  (in Rasterzellen)
    "uhr":      ("🕰️ Uhr & Datum",       15,    6,    (8, 4)),
    "wetter":   ("⛅ Wetter",             15,    10,   (11, 7)),
    "kalender": ("📅 Kalender",           15,    12,   (11, 9)),
    "tide":     ("🌊 Tide St. Pauli",     15,    11,   (12, 8)),
    "system":   ("📊 System",             15,    8,    (11, 6)),
    "spruch":   ("⚓ Moin-Spruch",         15,    5,    (9, 3)),
    "notiz":    ("📝 Notiz",               12,    8,    (6, 4)),
}
STILE = [("glas", "Glas"), ("flaeche", "Fläche"), ("leuchtend", "Leuchtend"), ("klar", "Ohne Karte")]
PALETTE = ["", "#3b82f6", "#06b6d4", "#10b981", "#84cc16", "#f59e0b", "#f97316", "#ef4444",
           "#ec4899", "#a855f7", "#6366f1", "#64748b"]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
          "Oktober", "November", "Dezember"]
WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
SPRUECHE = [
    "Moin! – reicht auch mittags und abends.", "Wat mutt, dat mutt.", "Butter bei die Fische!",
    "Nu mal nich so hektisch.", "Da nich für.", "Allns kloor?", "Is' keen Beinbruch.", "Kiek mol an.",
    "Schietwetter gibt's nicht – nur falsche Kleidung.", "Ruhig Blut, das wird schon.",
    "Nich lang schnacken, Kopp in' Nacken.", "Hummel, Hummel – Mors, Mors!", "Lütt aber oho.",
]


# ===================================================================== Hilfen ===
def hx(s, standard="#ffffff"):
    s = (s or "").strip().lstrip("#")
    if len(s) != 6:
        s = standard.lstrip("#")
    try:
        return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return (1, 1, 1)


def mische(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def lies_kv(pfad):
    werte = {}
    try:
        for z in Path(pfad).read_text(encoding="utf-8").splitlines():
            if "=" in z and not z.lstrip().startswith("#"):
                k, v = z.split("=", 1)
                werte[k.strip()] = v.strip().strip('"')
    except OSError:
        pass
    return werte


def iso_kw(d):
    return d.isocalendar()[1]


def ostern(j):
    a, b, c = j % 19, j // 100, j % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    monat = (h + l_ - 7 * m + 114) // 31
    tag = (h + l_ - 7 * m + 114) % 31 + 1
    return date(j, monat, tag)


_ft_cache = {}


def feiertage(j, an=True):
    if not an:
        return {}
    if j in _ft_cache:
        return _ft_cache[j]
    f = {date(j, 1, 1): "Neujahr", date(j, 5, 1): "Tag der Arbeit", date(j, 10, 3): "Tag der Deutschen Einheit",
         date(j, 10, 31): "Reformationstag", date(j, 12, 25): "1. Weihnachtstag", date(j, 12, 26): "2. Weihnachtstag"}
    o = ostern(j)
    for versatz, name in ((-2, "Karfreitag"), (1, "Ostermontag"), (39, "Christi Himmelfahrt"), (50, "Pfingstmontag")):
        f[o + timedelta(days=versatz)] = name
    _ft_cache[j] = f
    return f


# ====================================================================== Look ===
class Look:
    """Farben und Schrift aus dem aktiven Look (WIDGET_*-Schlüssel und Farbrollen)."""

    def __init__(self):
        self.laden()

    def laden(self):
        lid = (CONF_DIR / "look").read_text().strip() if (CONF_DIR / "look").exists() else "kai"
        modus = (CONF_DIR / "look-modus").read_text().strip() if (CONF_DIR / "look-modus").exists() else "dunkel"
        try:   # bei „automatisch“ merkt sich nordlicht-look die aktuelle Tageshälfte
            phase = (Path.home() / ".cache/nordlicht/look-phase").read_text().strip().rsplit(":", 1)[-1]
        except OSError:
            phase = ""
        nacht = modus == "dunkel" or (modus == "auto" and phase == "dunkel")

        def datei_fuer(i):
            for d in LOOKS:
                if (d / f"{i}.look").exists():
                    return d / f"{i}.look"
            return None
        datei = datei_fuer(lid) or datei_fuer("kai")
        lw = lies_kv(datei) if datei else {}
        if nacht and lw.get("DUNKEL_VARIANTE") and datei_fuer(lw["DUNKEL_VARIANTE"]):
            lw = lies_kv(datei_fuer(lw["DUNKEL_VARIANTE"]))   # Widget-Farben der dunklen Variante
        rollen, sprache = {}, {}
        try:
            alle = json.loads(ROLLEN.read_text(encoding="utf-8"))
            rollen = alle["looks"].get(lid) or alle["looks"].get("kai", {})
            if nacht and f"{lid}-dunkel" in alle["looks"]:
                rollen = alle["looks"][f"{lid}-dunkel"]
            sprache = alle.get("sprachen", {}).get(rollen.get("sprache", "kai"), {})
        except (OSError, ValueError, KeyError):
            pass
        self.karte = hx(lw.get("WIDGET_KARTE"), rollen.get("karte", "#122b45"))
        self.deckkraft = float(lw.get("WIDGET_DECKKRAFT") or 0.82)
        self.text = hx(lw.get("WIDGET_TEXT"), "#f5f6f7")
        self.leise = hx(lw.get("WIDGET_GEDAEMPFT"), "#9fb3c8")
        self.akzent = hx(lw.get("WIDGET_AKZENT"), rollen.get("akzent_hell", "#4f9be0"))
        self.akzent2 = hx(rollen.get("akzent", "#1f5f99"))
        self.linie = lw.get("WIDGET_LINIE", "")
        self.radius = float(lw.get("WIDGET_RADIUS") or 16)
        self.dunkel = sum(self.karte) / 3 < 0.5
        schrift = lw.get("WIDGET_SCHRIFT") or (lw.get("FONT") or "Inter 10").rsplit(" ", 1)[0]
        self.schrift = schrift or "Inter"
        self.titel_schrift = sprache.get("titel", "IBM Plex Sans")
        self.kaikante = bool(sprache.get("kaikante", True))
        self.warn = hx("#ef4444")


# ===================================================================== Daten ===
class Daten:
    def __init__(self):
        self.angefragt = {}

    def hole(self, art, intervall):
        d = lies_kv(CACHE / f"{art}.txt")
        jetzt = time.time()
        stand = float(d.get("stand") or 0)
        versuch = float(d.get("versuch") or 0)
        if jetzt - stand > intervall and jetzt - max(versuch, self.angefragt.get(art, 0)) > 120:
            self.angefragt[art] = jetzt
            try:
                subprocess.Popen([sys.executable, "-I", str(DATEN), art], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
            except OSError:
                pass
        return d


class SystemWerte:
    def __init__(self):
        self.cpu_alt = None
        self.cpu = 0.0

    def messen(self):
        try:
            teile = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
            leer, gesamt = teile[3] + teile[4], sum(teile)
            if self.cpu_alt:
                dl, dg = leer - self.cpu_alt[0], gesamt - self.cpu_alt[1]
                if dg > 0:
                    self.cpu = max(0.0, min(100.0, 100.0 * (1 - dl / dg)))
            self.cpu_alt = (leer, gesamt)
        except (OSError, ValueError, IndexError):
            pass

    @staticmethod
    def speicher():
        m = {}
        try:
            for z in Path("/proc/meminfo").read_text().splitlines():
                k, v = z.split(":", 1)
                m[k] = int(v.split()[0])
            return 100.0 * (1 - m["MemAvailable"] / m["MemTotal"])
        except (OSError, KeyError, ValueError, ZeroDivisionError):
            return 0.0

    @staticmethod
    def platte():
        try:
            s = os.statvfs("/")
            return 100.0 * (1 - s.f_bavail / s.f_blocks)
        except OSError:
            return 0.0

    @staticmethod
    def akku():
        for p in sorted(Path("/sys/class/power_supply").glob("BAT*")):
            try:
                return int((p / "capacity").read_text().strip()), (p / "status").read_text().strip() == "Charging"
            except (OSError, ValueError):
                pass
        return None, False

    @staticmethod
    def laufzeit():
        try:
            s = float(Path("/proc/uptime").read_text().split()[0])
        except (OSError, ValueError):
            return ""
        t, rest = divmod(int(s), 86400)
        h, rest = divmod(rest, 3600)
        return f"{t} T {h} h" if t else f"{h} h {rest // 60} min"


# ================================================================== Zeichnen ===
class Pinsel:
    """Kleine Zeichenhilfe über cairo + Pango (Koordinaten im Entwurfsmaß, s = Skalierung)."""

    def __init__(self, cr, look, farben):
        self.cr, self.look = cr, look
        self.f = farben   # dict: karte, text, leise, akzent

    def rgba(self, c, a=1.0):
        self.cr.set_source_rgba(c[0], c[1], c[2], a)

    def rrect(self, x, y, w, h, r):
        cr = self.cr
        r = max(0, min(r, w / 2, h / 2))
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()

    def layout(self, txt, groesse, gewicht=400, familie=None):
        lay = PangoCairo.create_layout(self.cr)
        fd = Pango.FontDescription()
        fd.set_family(familie or self.look.schrift)
        fd.set_absolute_size(groesse * Pango.SCALE)
        fd.set_weight(Pango.Weight(int(gewicht)))
        lay.set_font_description(fd)
        lay.set_text(str(txt), -1)
        return lay

    def text(self, x, y, txt, groesse, gewicht=400, farbe=None, ausr="l", alpha=1.0, maxb=None, familie=None):
        """y = Grundlinie. Zu lange Texte werden bis 72 % verkleinert, dann mit … gekürzt."""
        txt = str(txt if txt is not None else "")
        lay = self.layout(txt, groesse, gewicht, familie)
        b = lay.get_pixel_extents()[1].width
        if maxb and b > maxb > 0:
            faktor = max(0.72, maxb / b)
            lay = self.layout(txt, groesse * faktor, gewicht, familie)
            b = lay.get_pixel_extents()[1].width
            if b > maxb:
                lay.set_width(int(maxb * Pango.SCALE))
                lay.set_ellipsize(Pango.EllipsizeMode.END)
                b = maxb
        grund = lay.get_baseline() / Pango.SCALE
        if ausr == "r":
            x -= b
        elif ausr == "m":
            x -= b / 2
        self.rgba(farbe or self.f["text"], alpha)
        self.cr.move_to(x, y - grund)
        PangoCairo.show_layout(self.cr, lay)
        self.cr.new_path()   # Stift nicht am Text stehen lassen – sonst verbindet das nächste arc() dorthin
        return b

    def kopf(self, x, y, w, links, rechts=""):
        rb = 0
        if rechts:
            rb = self.text(x + w, y, rechts, 10.5, 500, self.f["leise"], "r", 1, w * 0.42) + 10
        lay = self.layout(links.upper(), 10.5, 700, self.look.titel_schrift)
        lay.set_spacing(0)
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_letter_spacing_new(int(1.1 * Pango.SCALE)))
        lay.set_attributes(attrs)
        lay.set_width(int(max(10, w - rb) * Pango.SCALE))
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        self.rgba(self.f["leise"])
        self.cr.move_to(x, y - lay.get_baseline() / Pango.SCALE)
        PangoCairo.show_layout(self.cr, lay)
        # kleiner Leuchtpunkt vor der Überschrift
        return rb

    # ---- Wettersymbole ----
    def sonne(self, cx, cy, r, c):
        cr = self.cr
        cr.new_path()   # sonst zieht arc() eine Linie vom letzten Textende hierher
        g = cairo.RadialGradient(cx, cy, 0, cx, cy, r * 1.1)
        g.add_color_stop_rgba(0, 1, 0.85, 0.35, 0.55)
        g.add_color_stop_rgba(1, 1, 0.75, 0.2, 0)
        cr.set_source(g)
        cr.arc(cx, cy, r * 1.1, 0, 2 * math.pi)
        cr.fill()
        self.rgba(c)
        cr.arc(cx, cy, r * 0.42, 0, 2 * math.pi)
        cr.fill()
        cr.set_line_width(r * 0.11)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for i in range(8):
            a = i * math.pi / 4
            cr.move_to(cx + math.cos(a) * r * 0.62, cy + math.sin(a) * r * 0.62)
            cr.line_to(cx + math.cos(a) * r * 0.88, cy + math.sin(a) * r * 0.88)
        cr.stroke()

    def mond(self, cx, cy, r, c):
        cr = self.cr
        cr.new_path()   # sonst zieht arc() eine Linie vom letzten Textende hierher
        self.rgba(c)
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.arc(cx, cy, r * 0.55, 0, 2 * math.pi)
        cr.new_sub_path()
        cr.arc(cx + r * 0.28, cy - r * 0.18, r * 0.45, 0, 2 * math.pi)
        cr.fill()
        cr.set_fill_rule(cairo.FILL_RULE_WINDING)

    def wolke(self, cx, cy, r, c, a=1.0):
        cr = self.cr
        self.rgba(c, a)
        cr.new_path()
        cr.arc(cx - r * 0.38, cy + r * 0.12, r * 0.30, 0, 2 * math.pi)
        cr.new_sub_path()
        cr.arc(cx + r * 0.02, cy - r * 0.10, r * 0.40, 0, 2 * math.pi)
        cr.new_sub_path()
        cr.arc(cx + r * 0.40, cy + r * 0.12, r * 0.30, 0, 2 * math.pi)
        self.rrect(cx - r * 0.68, cy + r * 0.05, r * 1.36, r * 0.37, r * 0.18)
        cr.fill()

    def wetter_symbol(self, art, cx, cy, r, tag="1"):
        cr = self.cr
        cr.new_path()
        hell = self.f["text"]
        gelb = (0.99, 0.79, 0.24)
        if art == "klar":
            (self.mond(cx, cy, r, hell) if tag == "0" else self.sonne(cx, cy, r, gelb))
        elif art in ("heiter", "wolkig"):
            if tag == "0":
                self.mond(cx - r * 0.3, cy - r * 0.3, r * 0.8, hell)
            else:
                self.sonne(cx - r * 0.3, cy - r * 0.3, r * 0.8, gelb)
            self.wolke(cx + r * 0.1, cy + r * 0.15, r * (0.7 if art == "heiter" else 0.85), hell, 0.95)
        elif art == "nebel":
            cr.set_line_width(r * 0.1)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            self.rgba(hell, 0.85)
            for i in (-1, 0, 1):
                cr.move_to(cx - r * 0.7 + (r * 0.15 if i == 0 else 0), cy + i * r * 0.3)
                cr.line_to(cx + r * 0.7, cy + i * r * 0.3)
            cr.stroke()
        else:
            self.wolke(cx, cy - r * 0.18, r, hell, 0.9 if art == "bedeckt" else 1)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            if art in ("regen", "schauer", "niesel"):
                self.rgba(self.f["akzent"])
                cr.set_line_width(r * (0.07 if art == "niesel" else 0.1))
                for i in (-1, 0, 1):
                    x0 = cx + i * r * 0.32
                    cr.move_to(x0, cy + r * 0.45)
                    cr.line_to(x0 - r * 0.1, cy + r * (0.62 if art == "niesel" else 0.78))
                cr.stroke()
            elif art == "schnee":
                self.rgba(hell)
                for i in (-1, 0, 1):
                    cr.arc(cx + i * r * 0.32, cy + r * 0.62, r * 0.08, 0, 2 * math.pi)
                    cr.fill()
            elif art == "gewitter":
                self.rgba(gelb)
                cr.new_path()
                for px, py in ((0.05, 0.3), (-0.18, 0.66), (0.02, 0.62), (-0.12, 0.95), (0.25, 0.5), (0.05, 0.54)):
                    cr.line_to(cx + r * px, cy + r * py)
                cr.close_path()
                cr.fill()


# ================================================================ Inhalte ===
def zahl(s):
    return str(s if s is not None else "").replace("-", "−")


def offline(p, x, y, w, d, was):
    if d.get("fehler"):
        p.text(x, y + 66, "Gerade offline", 15, 700, maxb=w)
        p.text(x, y + 88, was + " kommen automatisch,", 12, 400, p.f["leise"], maxb=w)
        p.text(x, y + 105, "sobald Internet da ist.", 12, 400, p.f["leise"], maxb=w)
    else:
        p.text(x, y + 66, "Lade " + was + " …", 13, 400, p.f["leise"], maxb=w)


def inhalt_uhr(p, w, h, opt, app):
    jetzt = datetime.now()
    pad = 16
    sek = opt.get("sekunden", False)
    zeit = jetzt.strftime("%H:%M:%S" if sek else "%H:%M") if opt.get("24h", True) else jetzt.strftime("%I:%M %p").lstrip("0")
    groesse = 46 if not sek else 38
    p.text(pad, 56, zeit, groesse, 700, maxb=w - 2 * pad - 54, familie=p.look.titel_schrift)
    p.text(w - pad, 26, f"KW {iso_kw(jetzt.date())}", 11, 700, p.f["akzent"], "r")
    if opt.get("datum", True):
        p.text(pad, 80, f"{WOCHENTAGE[jetzt.weekday()]}, {jetzt.day}. {MONATE[jetzt.month - 1]}", 13.5, 500, maxb=w - 2 * pad)
    wd = app.daten.hole("wetter", 900)
    if opt.get("sonne", True) and wd.get("aufgang") and h >= 112:
        sb = p.text(pad, 101, f"↑ {wd['aufgang']}   ↓ {wd['untergang']}", 11, 400, p.f["leise"])
        ft = feiertage(jetzt.year, app.feiertage_an).get(jetzt.date())
        if ft:
            p.text(w - pad, 101, ft, 11, 700, p.f["akzent"], "r", maxb=w - 2 * pad - sb - 10)


def inhalt_wetter(p, w, h, opt, app):
    d = app.daten.hole("wetter", 900)
    pad = 16
    p.kopf(pad, 24, w - 2 * pad, "Wetter · " + (d.get("ort") or app.ort), "offline" if d.get("fehler") else "")
    if not d.get("temp"):
        offline(p, pad, 0, w - 2 * pad, d, "Wetterdaten")
        return
    p.wetter_symbol(d.get("art"), pad + 28, 64, 28, d.get("tag", "1"))
    tb = p.text(pad + 68, 80, zahl(d["temp"]) + "°", 40, 700, familie=p.look.titel_schrift)
    rb = w - 2 * pad - 68 - tb - 12
    p.text(w - pad, 52, d.get("text", ""), 13, 700, ausr="r", maxb=rb)
    p.text(w - pad, 70, "gefühlt " + zahl(d.get("gefuehlt")) + "°", 11.5, 400, p.f["leise"], "r", maxb=rb)
    p.text(w - pad, 86, f"{d.get('wind', '–')} km/h {d.get('windrichtung', '')}", 11.5, 400, p.f["leise"], "r", maxb=rb)
    tage = int(opt.get("tage", 4))
    if tage <= 0 or h < 170:
        return
    p.rgba(p.f["leise"], 0.25)
    p.cr.rectangle(pad, 104, w - 2 * pad, 1)
    p.cr.fill()
    sw = (w - 2 * pad) / tage
    for i in range(tage):
        cx = pad + sw * i + sw / 2
        p.text(cx, 124, d.get(f"t{i}_name", ""), 11, 700 if i == 0 else 400, p.f["text"] if i == 0 else p.f["leise"], "m", maxb=sw - 4)
        p.wetter_symbol(d.get(f"t{i}_art"), cx, 142, 11)
        p.text(cx, 172, zahl(d.get(f"t{i}_max")) + "°", 11.5, 700, ausr="m")
        p.text(cx, 186, zahl(d.get(f"t{i}_min")) + "°", 10.5, 400, p.f["leise"], "m")


def inhalt_kalender(p, w, h, opt, app):
    heute = date.today()
    pad = 14
    p.kopf(pad + 2, 24, w - 2 * pad, f"{MONATE[heute.month - 1]} {heute.year}")
    kw = opt.get("kw", True)
    kw_b = 26 if kw else 0
    zw = (w - 2 * pad - kw_b) / 7
    zh = 25
    oben = 46
    if kw:
        p.text(pad + kw_b / 2, oben, "KW", 9.5, 700, p.f["leise"], "m", 0.7)
    for i, n in enumerate(["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]):
        p.text(pad + kw_b + zw * (i + 0.5), oben, n, 10, 700, p.f["akzent"] if i >= 5 else p.f["leise"], "m")
    erster = heute.replace(day=1)
    spalte, zeile = erster.weekday(), 0
    ft = feiertage(heute.year, app.feiertage_an)
    naechster = None
    tag = erster
    while tag.month == heute.month:
        cx = pad + kw_b + zw * (spalte + 0.5)
        cy = oben + zh * (zeile + 1)
        if kw and (spalte == 0 or tag.day == 1):
            p.text(pad + kw_b / 2, cy, iso_kw(tag), 9.5, 400, p.f["leise"], "m", 0.7)
        name = ft.get(tag)
        if tag == heute:
            g = cairo.LinearGradient(0, cy - 17, 0, cy + 6)
            a, b = p.f["akzent"], mische(p.f["akzent"], (0, 0, 0), 0.18)
            g.add_color_stop_rgb(0, *a)
            g.add_color_stop_rgb(1, *b)
            p.rrect(cx - 12.5, cy - 17, 25, 23, 11)
            p.cr.set_source(g)
            p.cr.fill()
            heute_text = p.f["karte"] if sum(a) / 3 > 0.8 else (1, 1, 1)
            p.text(cx, cy, tag.day, 12, 700, heute_text, "m")
        else:
            c = p.f["akzent"] if (spalte >= 5 or name) else p.f["text"]
            p.text(cx, cy, tag.day, 12, 700 if name else 400, c, "m", 0.5 if tag < heute else 1)
        if name:
            if tag >= heute and not naechster:
                naechster = (tag, name)
            p.rgba(p.f["akzent"])
            p.cr.arc(cx, cy + 5, 1.6, 0, 2 * math.pi)
            p.cr.fill()
        spalte += 1
        if spalte == 7:
            spalte, zeile = 0, zeile + 1
        tag += timedelta(days=1)
    if naechster and h >= 215:
        p.text(pad + 2, h - 12, f"{naechster[1]} · {naechster[0].day}. {MONATE[naechster[0].month - 1]}", 10.5, 400, p.f["leise"], maxb=w - 2 * pad - 4)


def _kurve(txt):
    return [int(v) for v in (txt or "").replace(",", " ").split() if v.lstrip("-").isdigit()]


def inhalt_tide(p, w, h, opt, app):
    d = app.daten.hole("tide", 300)
    pad = 16
    p.kopf(pad, 24, w - 2 * pad, "Tide · St. Pauli", ("Pegel " + d["messzeit"]) if d.get("messzeit") else "")
    if not d.get("wert"):
        offline(p, pad, 0, w - 2 * pad, d, "Pegeldaten")
        return
    wert = float(d["wert"])
    innen = w - 2 * pad
    wbr = p.text(pad, 62, f"{wert / 100:.2f}".replace(".", ",") + " m", 30, 700, maxb=innen * 0.55, familie=p.look.titel_schrift)
    pfeil, wort = "→", "Stauwasser"
    if d.get("trend") == "steigt":
        pfeil, wort = "↗", "Flut · auflaufend"
    elif d.get("trend") == "faellt":
        pfeil, wort = "↘", "Ebbe · ablaufend"
    pb = p.text(pad + wbr + 6, 62, pfeil, 22, 700, p.f["akzent"])
    p.text(w - pad, 56, wort, 12, 700, p.f["akzent"], "r", maxb=innen - wbr - pb - 18)
    jetzt = time.time()
    hw_e, nw_e = float(d.get("naechstes_hw_epoch") or 0), float(d.get("naechstes_nw_epoch") or 0)

    def bis(e):
        m = int((e - jetzt) // 60)
        if m < -20:
            return ""
        if m <= 20:
            return " (jetzt)"
        return f" (in {m // 60}:{m % 60:02d} h)"
    if hw_e > 0 and (nw_e == 0 or hw_e < nw_e):
        zeile = f"HW ca. {d.get('naechstes_hw', '–')}{bis(hw_e)} · danach NW {d.get('naechstes_nw', '–')}"
    else:
        zeile = f"NW ca. {d.get('naechstes_nw', '–')}{bis(nw_e)} · danach HW {d.get('naechstes_hw', '–')}"
    if d.get("sturmflut"):
        p.rrect(pad, 70, innen, 19, 6)
        p.rgba(p.look.warn)
        p.cr.fill()
        p.text(w / 2, 83.5, f"Achtung: {d['sturmflut']} (Messwert)", 11, 700, (1, 1, 1), "m", maxb=innen - 12)
    else:
        p.text(pad, 84, zeile, 11, 400, p.f["leise"], maxb=innen)
    if not opt.get("kurve", True) or h < 175:
        return
    gx, gy, gw, gh = pad, 98, innen, max(30.0, h - 98 - 42)
    alt, neu = _kurve(d.get("kurve_vergangen")), _kurve(d.get("kurve_prognose"))
    if len(alt) > 2 and len(neu) > 2:
        lo = min(float(d.get("mtnw") or 350), wert) - 40
        hi = max(float(d.get("mthw") or 710), wert) + 40
        for v in alt + neu:
            lo, hi = min(lo, v - 20), max(hi, v + 20)

        def py(v):
            return gy + gh - (v - lo) / (hi - lo) * gh
        mitte = gx + gw / 2
        cr = p.cr
        p.rgba(p.f["leise"], 0.35)
        for mw in (float(d.get("mthw") or 711), float(d.get("mtnw") or 347)):
            sx = gx
            while sx < gx + gw:
                cr.rectangle(sx, py(mw), 3, 1)
                sx += 6
        cr.fill()
        n = len(alt)
        cr.move_to(gx, py(alt[0]))
        for i in range(1, n):
            cr.line_to(gx + i / (n - 1) * gw / 2, py(alt[i]))
        cr.line_to(mitte, gy + gh)
        cr.line_to(gx, gy + gh)
        cr.close_path()
        g = cairo.LinearGradient(0, gy, 0, gy + gh)
        a = p.f["akzent"]
        g.add_color_stop_rgba(0, a[0], a[1], a[2], 0.45)
        g.add_color_stop_rgba(1, a[0], a[1], a[2], 0.02)
        cr.set_source(g)
        cr.fill()
        cr.move_to(gx, py(alt[0]))
        for i in range(1, n):
            cr.line_to(gx + i / (n - 1) * gw / 2, py(alt[i]))
        p.rgba(a)
        cr.set_line_width(2.2)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke()
        m = len(neu)
        p.rgba(p.f["text"], 0.55)
        for i in range(0, m, 2):
            cr.arc(mitte + i / (m - 1) * gw / 2, py(neu[i]), 1.2, 0, 2 * math.pi)
            cr.fill()
        p.rgba(p.f["text"], 0.3)
        cr.rectangle(mitte - 0.5, gy, 1, gh)
        cr.fill()
        # leuchtender Jetzt-Punkt
        gl = cairo.RadialGradient(mitte, py(alt[-1]), 0, mitte, py(alt[-1]), 10)
        gl.add_color_stop_rgba(0, a[0], a[1], a[2], 0.55)
        gl.add_color_stop_rgba(1, a[0], a[1], a[2], 0)
        cr.set_source(gl)
        cr.arc(mitte, py(alt[-1]), 10, 0, 2 * math.pi)
        cr.fill()
        p.rgba(a)
        cr.arc(mitte, py(alt[-1]), 4, 0, 2 * math.pi)
        cr.fill()
        p.rgba(p.f["karte"])
        cr.arc(mitte, py(alt[-1]), 1.8, 0, 2 * math.pi)
        cr.fill()
        p.text(gx, gy + gh + 14, "−12 h", 9.5, 400, p.f["leise"])
        p.text(mitte, gy + gh + 14, "jetzt", 9.5, 700, p.f["leise"], "m")
        p.text(gx + gw, gy + gh + 14, "+12 h ca.", 9.5, 400, p.f["leise"], "r")
    p.text(pad, h - 10, "WSV/PEGELONLINE · Schätzung, keine Navigationshilfe", 8.5, 400, p.f["leise"], alpha=0.75, maxb=w - 2 * pad)


def _balken(p, x, y, w, label, prozent, wert_txt=None):
    prozent = max(0.0, min(100.0, float(prozent or 0)))
    p.text(x, y, label, 11.5, 400, p.f["leise"])
    p.text(x + w, y, wert_txt or f"{round(prozent)} %", 11.5, 700, ausr="r", maxb=56)
    bx, bw = x + 84, w - 84 - 58
    p.rrect(bx, y - 7, bw, 6, 3)
    p.rgba(p.f["leise"], 0.22)
    p.cr.fill()
    if prozent > 0:
        c = p.look.warn if prozent > 90 else p.f["akzent"]
        g = cairo.LinearGradient(bx, 0, bx + bw, 0)
        g.add_color_stop_rgb(0, *mische(c, (1, 1, 1), 0.25))
        g.add_color_stop_rgb(1, *c)
        p.rrect(bx, y - 7, max(bw * prozent / 100, 6), 6, 3)
        p.cr.set_source(g)
        p.cr.fill()


def inhalt_system(p, w, h, opt, app):
    pad = 16
    lz = SystemWerte.laufzeit()
    p.kopf(pad, 24, w - 2 * pad, "System", ("läuft " + lz) if lz else "")
    zeilen = []
    if opt.get("cpu", True):
        zeilen.append(("Prozessor", app.sys.cpu, None))
    if opt.get("ram", True):
        zeilen.append(("Speicher", SystemWerte.speicher(), None))
    kap, laedt = SystemWerte.akku()
    if opt.get("akku", True) and kap is not None:
        zeilen.append(("Akku", kap, f"{kap} %" + (" · lädt" if laedt else "")))
    if opt.get("platte", True):
        zeilen.append(("Speicherpl.", SystemWerte.platte(), None))
    y = 50
    platz = h - (34 if opt.get("wlan", True) else 12)
    for label, wert, txt in zeilen:
        if y > platz:
            break
        _balken(p, pad, y, w - 2 * pad, label, wert, txt)
        y += 22
    if opt.get("wlan", True):
        wl = app.daten.hole("wlan", 45)
        ssid = wl.get("ssid") or "kein WLAN"
        p.text(pad, h - 14, "WLAN", 11.5, 400, p.f["leise"])
        p.text(pad + 84, h - 14, ssid, 11.5, 700, maxb=w - 2 * pad - 84 - 34)
        sig = float(wl.get("signal") or 0)
        for i in range(1, 5):
            bh = 3 + i * 3
            p.cr.rectangle(w - pad - (5 - i) * 6, h - 14 - bh, 4, bh)
            p.rgba(p.f["akzent"] if sig >= i * 22 else p.f["leise"], 1 if sig >= i * 22 else 0.3)
            p.cr.fill()


def _umbrechen(p, txt, maxb, groesse, gewicht):
    zeilen, z = [], ""
    for wort in txt.split():
        probe = (z + " " + wort).strip()
        if p.layout(probe, groesse, gewicht).get_pixel_extents()[1].width > maxb and z:
            zeilen.append(z)
            z = wort
        else:
            z = probe
    if z:
        zeilen.append(z)
    return zeilen


def inhalt_spruch(p, w, h, opt, app):
    pad = 16
    p.kopf(pad, 24, w - 2 * pad, "Moin · Spruch des Tages")
    s = SPRUECHE[date.today().timetuple().tm_yday % len(SPRUECHE)]
    max_z = max(1, int((h - 32) // 21))
    for i, z in enumerate(_umbrechen(p, s, w - 2 * pad, 14, 700)[:max_z]):
        p.text(pad, 26 + (i + 1) * 21, z, 14, 700, maxb=w - 2 * pad)


def inhalt_notiz(p, w, h, opt, app):
    pad = 16
    titel = opt.get("titel_text", "Notiz")
    p.kopf(pad, 24, w - 2 * pad, titel)
    groesse = float(opt.get("schriftgroesse", 13))
    text = opt.get("text", "Rechtsklick → Anpassen,\num hier etwas zu notieren.")
    y = 30
    for absatz in text.split("\n"):
        for z in (_umbrechen(p, absatz, w - 2 * pad, groesse, 500) or [""]):
            y += groesse * 1.45
            if y > h - 8:
                return
            p.text(pad, y, z, groesse, 500, maxb=w - 2 * pad)


INHALT = {"uhr": inhalt_uhr, "wetter": inhalt_wetter, "kalender": inhalt_kalender, "tide": inhalt_tide,
          "system": inhalt_system, "spruch": inhalt_spruch, "notiz": inhalt_notiz}


def karte_zeichnen(cr, look, opt, w, h, hover=False, bearbeiten=False):
    """Karte in der Designsprache zeichnen (Kai: Kaikante, flach; Seezeichen: Glas, weicher Schatten).
    Gibt die Farben für den Inhalt zurück."""
    stil = opt.get("stil", "glas")
    eigene = opt.get("farbe") or ""
    akzent = hx(eigene) if eigene else look.akzent
    karte = look.karte
    alpha = float(opt.get("deckkraft", look.deckkraft))
    text, leise = look.text, look.leise
    r = float(opt.get("radius", look.radius))
    p = Pinsel(cr, look, {})
    kai = look.kaikante and stil != "leuchtend"
    if stil == "leuchtend":
        tief = hx(eigene) if eigene else look.akzent2
        a = mische(akzent, (1, 1, 1), 0.05)
        b = mische(tief, (0, 0, 0), 0.28 if eigene else 0.12)
        text = (1, 1, 1)
        leise = mische((1, 1, 1), b, 0.3)
    if stil != "klar" and kai:
        # Kaikante: dunklere Unterkante statt Schatten
        p.rrect(0, 3, w, h, r)
        k = mische(karte, (0, 0, 0), 0.35 if not look.dunkel else 0.55)
        cr.set_source_rgba(*k, min(1.0, alpha + 0.05))
        cr.fill()
    if stil != "klar" and not kai:
        # weicher Schatten
        for i in range(5, 0, -1):
            p.rrect(-i * 0.8, -i * 0.3 + 3, w + i * 1.6, h + i * 1.2, r + i)
            cr.set_source_rgba(0, 0, 0, 0.035)
            cr.fill()
        if stil == "leuchtend":
            # farbiges Leuchten außen
            for i in range(6, 0, -1):
                p.rrect(-i, -i + 2, w + 2 * i, h + 2 * i, r + i)
                cr.set_source_rgba(akzent[0], akzent[1], akzent[2], 0.035)
                cr.fill()
            g = cairo.LinearGradient(0, 0, w * 0.6, h)
            g.add_color_stop_rgba(0, *a, alpha)
            g.add_color_stop_rgba(1, *b, alpha)
            p.rrect(0, 0, w, h, r)
            cr.set_source(g)
            cr.fill()
        else:
            p.rrect(0, 0, w, h, r)
            cr.set_source_rgba(*karte, alpha if stil == "glas" else min(1.0, alpha + 0.15))
            cr.fill()
            if stil == "glas":
                # Glas: leichter Farbschimmer vom Akzent oben links
                g = cairo.RadialGradient(w * 0.15, 0, 0, w * 0.15, 0, max(w, h) * 0.9)
                g.add_color_stop_rgba(0, *akzent, 0.16)
                g.add_color_stop_rgba(1, *akzent, 0)
                p.rrect(0, 0, w, h, r)
                cr.set_source(g)
                cr.fill()
    if stil != "klar" and kai:
        p.rrect(0, 0, w, h, r)
        cr.set_source_rgba(*karte, alpha if stil == "glas" else min(1.0, alpha + 0.15))
        cr.fill()
    if stil != "klar" and not kai:
        # Glanz oben
        g = cairo.LinearGradient(0, 0, 0, h * 0.45)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.10 if look.dunkel or stil == "leuchtend" else 0.45)
        g.add_color_stop_rgba(1, 1, 1, 1, 0)
        p.rrect(0, 0, w, h, r)
        cr.set_source(g)
        cr.fill()
        # Lichtkante
        g = cairo.LinearGradient(0, 0, 0, h)
        hell_k = 0.28 if (look.dunkel or stil == "leuchtend") else 0.9
        g.add_color_stop_rgba(0, 1, 1, 1, hell_k)
        g.add_color_stop_rgba(0.4, 1, 1, 1, hell_k * 0.25)
        g.add_color_stop_rgba(1, 1, 1, 1, hell_k * 0.1)
        p.rrect(0.5, 0.5, w - 1, h - 1, r - 0.5)
        cr.set_source(g)
        cr.set_line_width(1)
        cr.stroke()
        if not look.dunkel and stil != "leuchtend":
            p.rrect(0, 0, w, h, r)
            cr.set_source_rgba(0, 0, 0, 0.07)
            cr.set_line_width(0.8)
            cr.stroke()
        # Leuchtlinie oben
        if opt.get("linie", bool(look.linie)) and stil != "leuchtend":
            linie = hx(look.linie) if look.linie and not eigene else akzent
            cr.save()
            p.rrect(0, 0, w, h, r)
            cr.clip()
            g = cairo.LinearGradient(0, 0, w, 0)
            g.add_color_stop_rgba(0, *linie, 0.0)
            g.add_color_stop_rgba(0.2, *linie, 0.95)
            g.add_color_stop_rgba(0.8, *mische(linie, (1, 1, 1), 0.3), 0.95)
            g.add_color_stop_rgba(1, *linie, 0.0)
            cr.rectangle(0, 0, w, 2.5)
            cr.set_source(g)
            cr.fill()
            cr.restore()
    if bearbeiten:
        p.rrect(1, 1, w - 2, h - 2, r - 1)
        cr.set_source_rgba(*akzent, 0.95)
        cr.set_line_width(2)
        cr.set_dash([6, 4])
        cr.stroke()
        cr.set_dash([])
    return {"karte": karte if stil != "leuchtend" else b,
            "text": text, "leise": leise, "akzent": akzent if stil != "leuchtend" else (1, 1, 1)}


def zahnrad(cr, cx, cy, r, farbe, hinter):
    cr.set_source_rgba(*hinter, 0.72)
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.fill()
    cr.set_source_rgba(1, 1, 1, 0.25)
    cr.set_line_width(1)
    cr.arc(cx, cy, r - 0.5, 0, 2 * math.pi)
    cr.stroke()
    cr.set_source_rgba(*farbe, 1)
    zr = r * 0.52
    for i in range(8):
        a = i * math.pi / 4
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(a)
        cr.rectangle(-zr * 0.22, -zr * 1.28, zr * 0.44, zr * 0.5)
        cr.restore()
    cr.fill()
    cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    cr.arc(cx, cy, zr * 0.95, 0, 2 * math.pi)
    cr.new_sub_path()
    cr.arc(cx, cy, zr * 0.42, 0, 2 * math.pi)
    cr.fill()
    cr.set_fill_rule(cairo.FILL_RULE_WINDING)


def griff(cr, x, y, farbe):
    cr.set_source_rgba(*farbe, 0.75)
    for i, j in ((0, 2), (1, 1), (2, 0), (1, 2), (2, 1), (2, 2)):
        cr.arc(x + i * 4, y + j * 4, 1.3, 0, 2 * math.pi)
        cr.fill()


# =============================================================== Konfiguration ===
def lies_json():
    try:
        return json.loads(JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def schreibe_json(daten):
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    tmp = JSON.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(JSON)


def conf_liste():
    c = lies_kv(CONF)
    return c


def conf_setzen(schluessel, wert):
    c = lies_kv(CONF)
    c[schluessel] = wert
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    reihenfolge = ["AN", "WIDGETS", "SEITE", "GROESSE", "ORT_NAME", "ORT_LAT", "ORT_LON", "FEIERTAGE", "MENUE_WETTER", "MENUE_LAST"]
    zeilen = ["# Nordlicht Widgets – wird von nordlicht-widgets verwaltet"]
    for k in reihenfolge + [k for k in c if k not in reihenfolge]:
        if k in c:
            zeilen.append(f'{k}="{c[k]}"')
    CONF.write_text("\n".join(zeilen) + "\n", encoding="utf-8")


# ================================================================ Fenster ===
class WidgetFenster(Gtk.Window):
    def __init__(self, app, eintrag):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app, self.e = app, eintrag
        self.set_title("Nordlicht Widget")
        self.set_role("nordlicht-widget")
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_below(True)
        self.set_accept_focus(False)
        self.set_resizable(True)
        self.stick()
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK |
                        Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("draw", self.zeichnen)
        self.connect("button-press-event", self.druck)
        self.connect("button-release-event", self.los)
        self.connect("motion-notify-event", self.bewegung)
        self.connect("enter-notify-event", lambda *_: self._hover(True))
        self.connect("leave-notify-event", self._verlassen)
        self.hover = False
        self.aktion = None   # ("ziehen"|"groesse", start_x_root, start_y_root, x0, y0, b0, h0)
        # Ohne Compositor (Fenstermanager fehlt/aus) wäre der durchsichtige Rand schwarz –
        # dann das Fenster auf die Karte zuschneiden; kommt der Compositor zurück, wieder frei
        self.connect("realize", self._form)
        self._comp_id = self.get_screen().connect("composited-changed", self._form)
        self.connect("destroy", lambda *_: self.get_screen().disconnect(self._comp_id))
        self.anwenden_lage()

    # --- Lage ---
    def px(self):
        o = self.app.ursprung()
        return (o[0] + self.e["x"] * ZELLE - RAND, o[1] + self.e["y"] * ZELLE - RAND,
                self.e["b"] * ZELLE + 2 * RAND, self.e["h"] * ZELLE + 2 * RAND)

    def anwenden_lage(self):
        x, y, w, h = self.px()
        self.set_size_request(w, h)
        self.resize(w, h)
        self.move(x, y)
        self._form()

    def _form(self, *_):
        win = self.get_window()
        if win is None:
            return
        if self.get_screen().is_composited():
            win.shape_combine_region(None, 0, 0)
        else:
            w, h = self.e["b"] * ZELLE, self.e["h"] * ZELLE
            win.shape_combine_region(cairo.Region(cairo.RectangleInt(RAND, RAND, w, h)), 0, 0)
        self.queue_draw()

    # --- Zeichnen ---
    def zeichnen(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        w, h = self.e["b"] * ZELLE, self.e["h"] * ZELLE
        cr.translate(RAND, RAND)
        opt = self.e.setdefault("opt", {})
        farben = karte_zeichnen(cr, self.app.look, opt, w, h, self.hover, self.aktion is not None)
        # Inhalt im Entwurfsmaß zeichnen und einpassen
        basis_h = ARTEN[self.e["art"]][2] * ZELLE
        s = min(w / BASIS_B, h / basis_h)
        s = max(0.4, s)
        cr.save()
        p = Pinsel(cr, self.app.look, farben)
        cr.rectangle(0, 0, w, h)
        cr.clip()
        cr.scale(s, s)
        try:
            INHALT[self.e["art"]](p, w / s, h / s, opt, self.app)
        except Exception as ex:  # noqa: BLE001 – ein kaputtes Widget soll die anderen nicht stören
            p.text(16, 40, f"Fehler: {ex}"[:60], 10, 400, self.app.look.warn)
        cr.restore()
        if self.hover or self.aktion:
            hinter = mische(farben["karte"], (0, 0, 0), 0.2)
            zahnrad(cr, w - 18, 18, 12, farben["text"], hinter)
            griff(cr, w - 16, h - 16, farben["text"])
        return True

    # --- Maus ---
    def _hover(self, an):
        if self.hover != an:
            self.hover = an
            self.queue_draw()

    def _verlassen(self, _w, ev):
        if ev.detail != Gdk.NotifyType.INFERIOR and not self.aktion:
            self._hover(False)

    def _wo(self, ev):
        w, h = self.e["b"] * ZELLE, self.e["h"] * ZELLE
        x, y = ev.x - RAND, ev.y - RAND
        if (x - (w - 18)) ** 2 + (y - 18) ** 2 <= 14 ** 2:
            return "zahnrad"
        if x >= w - 22 and y >= h - 22:
            return "griff"
        if 0 <= x <= w and 0 <= y <= h:
            return "karte"
        return None

    def druck(self, _w, ev):
        wo = self._wo(ev)
        if wo is None:
            return False
        if ev.button == 3:
            self.app.menue(self, ev)
            return True
        if ev.button != 1 or ev.type != Gdk.EventType.BUTTON_PRESS:
            return True
        if wo == "zahnrad":
            self.app.anpassen(self)
            return True
        art = "groesse" if wo == "griff" else "ziehen"
        self.aktion = (art, ev.x_root, ev.y_root, self.e["x"], self.e["y"], self.e["b"], self.e["h"])
        self.app.raster_zeigen(self)
        self.queue_draw()
        return True

    def bewegung(self, _w, ev):
        if not self.aktion:
            wo = self._wo(ev)
            cur = None
            if wo == "griff":
                cur = Gdk.Cursor.new_from_name(self.get_display(), "se-resize")
            elif wo == "zahnrad":
                cur = Gdk.Cursor.new_from_name(self.get_display(), "pointer")
            self.get_window().set_cursor(cur)
            return False
        art, sx, sy, x0, y0, b0, h0 = self.aktion
        dx, dy = (ev.x_root - sx) / ZELLE, (ev.y_root - sy) / ZELLE
        spalten, zeilen = self.app.raster_groesse()
        if art == "ziehen":
            nx = max(0, min(spalten - self.e["b"], round(x0 + dx)))
            ny = max(0, min(zeilen - self.e["h"], round(y0 + dy)))
            if (nx, ny) != (self.e["x"], self.e["y"]):
                self.e["x"], self.e["y"] = nx, ny
                self.anwenden_lage()
        else:
            mb, mh = ARTEN[self.e["art"]][3]
            nb = max(mb, min(spalten - self.e["x"], round(b0 + dx)))
            nh = max(mh, min(zeilen - self.e["y"], round(h0 + dy)))
            if (nb, nh) != (self.e["b"], self.e["h"]):
                self.e["b"], self.e["h"] = nb, nh
                self.anwenden_lage()
                self.queue_draw()
        self.app.raster.ziel(self.e)
        return True

    def los(self, _w, ev):
        if self.aktion and ev.button == 1:
            self.aktion = None
            self.app.raster_verbergen()
            self.app.speichern()
            self.queue_draw()
            return True
        return False


class RasterFenster(Gtk.Window):
    """Durchsichtiges Fenster mit Rasterpunkten, solange ein Widget bewegt wird."""

    def __init__(self, app):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.app = app
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_below(True)
        self.set_accept_focus(False)
        self.set_app_paintable(True)
        self.stick()
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.connect("draw", self.zeichnen)
        self.connect("realize", lambda *_: self.get_window().input_shape_combine_region(cairo.Region(), 0, 0))
        self.e = None

    def zeigen(self):
        ox, oy, w, h = self.app.flaeche()
        self.move(ox, oy)
        self.set_size_request(w, h)
        self.resize(w, h)
        self.show_all()

    def ziel(self, e):
        self.e = dict(e)
        self.queue_draw()

    def zeichnen(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        ox, oy, w, h = self.app.flaeche()
        ux, uy = self.app.ursprung()
        dx, dy = ux - ox, uy - oy
        a = self.app.look.akzent
        spalten, zeilen = self.app.raster_groesse()
        cr.set_source_rgba(*a, 0.35)
        for i in range(spalten + 1):
            for j in range(zeilen + 1):
                cr.arc(dx + i * ZELLE, dy + j * ZELLE, 1.3, 0, 2 * math.pi)
                cr.fill()
        if self.e:
            x, y = dx + self.e["x"] * ZELLE, dy + self.e["y"] * ZELLE
            bw, bh = self.e["b"] * ZELLE, self.e["h"] * ZELLE
            Pinsel(cr, self.app.look, {}).rrect(x, y, bw, bh, 18)
            cr.set_source_rgba(*a, 0.14)
            cr.fill_preserve()
            cr.set_source_rgba(*a, 0.8)
            cr.set_line_width(1.5)
            cr.set_dash([5, 4])
            cr.stroke()
            cr.set_dash([])
        return True


# ============================================================== Anpassen ===
class AnpassenDialog(Gtk.Dialog):
    def __init__(self, app, fenster):
        e = fenster.e
        super().__init__(title=f"{ARTEN[e['art']][0]} anpassen", flags=0)
        self.app, self.fenster, self.e = app, fenster, e
        self.opt_alt = json.loads(json.dumps(e.get("opt", {})))
        self.set_keep_above(True)
        self.set_position(Gtk.WindowPosition.MOUSE)
        self.set_default_size(430, -1)
        self.set_icon_name("nordlicht-widgets")
        self.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
        ok = self.add_button("Fertig", Gtk.ResponseType.OK)
        ok.get_style_context().add_class("suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)
        box = self.get_content_area()
        box.set_spacing(12)
        box.set_border_width(18)
        opt = e.setdefault("opt", {})

        titel = Gtk.Label(xalign=0)
        titel.set_markup(f"<span size='x-large' weight='bold'>{GLib.markup_escape_text(ARTEN[e['art']][0])}</span>")
        titel.get_style_context().add_class("nl-titel")
        box.pack_start(titel, False, False, 0)

        g = Gtk.Grid(column_spacing=14, row_spacing=10)
        box.pack_start(g, False, False, 0)
        self.zeile = 0

        # Stil
        stil = Gtk.ComboBoxText()
        for sid, sname in STILE:
            stil.append(sid, sname)
        stil.set_active_id(opt.get("stil", "glas"))
        stil.connect("changed", lambda c: self._setze("stil", c.get_active_id()))
        self._feld(g, "Stil", stil)

        # Farbe: Look-Akzent oder kräftige Palette
        farben = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=7, max_children_per_line=7,
                             column_spacing=6, row_spacing=6, homogeneous=True)
        self.farb_knoepfe = []
        for f in PALETTE:
            k = Gtk.Button(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            k.set_size_request(26, 26)
            k.set_tooltip_text("Akzent des Looks" if not f else f)
            self._farbknopf(k, f)
            k.connect("clicked", lambda _b, ff=f: self._farbe(ff))
            farben.add(k)
            self.farb_knoepfe.append((k, f))
        eigen = Gtk.ColorButton()
        eigen.set_tooltip_text("Eigene Farbe")
        eigen.connect("color-set", lambda b: self._farbe("#%02x%02x%02x" % tuple(round(v * 255) for v in (b.get_rgba().red, b.get_rgba().green, b.get_rgba().blue))))
        farben.add(eigen)
        self._feld(g, "Farbe", farben)
        self._markiere_farbe()

        deck = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.3, 1.0, 0.05)
        deck.set_value(float(opt.get("deckkraft", app.look.deckkraft)))
        deck.set_hexpand(True)
        deck.set_draw_value(False)
        deck.connect("value-changed", lambda s: self._setze("deckkraft", round(s.get_value(), 2)))
        self._feld(g, "Deckkraft", deck)

        radius = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 4, 28, 1)
        radius.set_value(float(opt.get("radius", 18)))
        radius.set_draw_value(False)
        radius.connect("value-changed", lambda s: self._setze("radius", int(s.get_value())))
        self._feld(g, "Ecken", radius)

        self._schalter(g, "Leuchtlinie oben", "linie", True)

        # Größe in Rasterzellen
        groessen = Gtk.Box(spacing=6)
        groessen.get_style_context().add_class("linked")
        for name, faktor in (("S", 0.75), ("M", 1.0), ("L", 1.3), ("XL", 1.6)):
            k = Gtk.Button(label=name)
            k.connect("clicked", lambda _b, f=faktor: self._groesse(f))
            groessen.pack_start(k, False, False, 0)
        self._feld(g, "Größe", groessen)

        sep = Gtk.Separator()
        box.pack_start(sep, False, False, 4)
        g2 = Gtk.Grid(column_spacing=14, row_spacing=10)
        box.pack_start(g2, False, False, 0)
        self.zeile = 0
        art = e["art"]
        if art == "uhr":
            self._schalter(g2, "Sekunden anzeigen", "sekunden", False)
            self._schalter(g2, "24-Stunden-Uhr", "24h", True)
            self._schalter(g2, "Datum", "datum", True)
            self._schalter(g2, "Sonnenauf- und -untergang", "sonne", True)
        elif art == "wetter":
            ort = Gtk.Entry(text=app.ort)
            ort.set_placeholder_text("z. B. Lübeck")
            self.ort = ort
            self._feld(g2, "Ort", ort)
            tage = Gtk.SpinButton.new_with_range(0, 4, 1)
            tage.set_value(int(opt.get("tage", 4)))
            tage.connect("value-changed", lambda s: self._setze("tage", int(s.get_value())))
            self._feld(g2, "Vorhersage (Tage)", tage)
        elif art == "kalender":
            self._schalter(g2, "Kalenderwochen", "kw", True)
            ft = Gtk.Switch(active=app.feiertage_an, halign=Gtk.Align.START)
            ft.connect("notify::active", lambda s, _p: self._feiertage(s.get_active()))
            self._feld(g2, "Feiertage (Hamburg)", ft)
        elif art == "tide":
            self._schalter(g2, "Pegelkurve", "kurve", True)
        elif art == "system":
            for k, n in (("cpu", "Prozessor"), ("ram", "Arbeitsspeicher"), ("akku", "Akku"), ("platte", "Speicherplatz"), ("wlan", "WLAN")):
                self._schalter(g2, n, k, True)
        elif art == "notiz":
            t = Gtk.Entry(text=opt.get("titel_text", "Notiz"))
            t.connect("changed", lambda en: self._setze("titel_text", en.get_text()))
            self._feld(g2, "Überschrift", t)
            tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
            tv.get_buffer().set_text(opt.get("text", ""))
            tv.get_buffer().connect("changed", lambda b: self._setze("text", b.get_text(b.get_start_iter(), b.get_end_iter(), False)))
            sc = Gtk.ScrolledWindow(min_content_height=110)
            sc.add(tv)
            sc.set_hexpand(True)
            self._feld(g2, "Text", sc)
            sg = Gtk.SpinButton.new_with_range(9, 28, 1)
            sg.set_value(float(opt.get("schriftgroesse", 13)))
            sg.connect("value-changed", lambda s: self._setze("schriftgroesse", int(s.get_value())))
            self._feld(g2, "Schriftgröße", sg)
        else:
            lab = Gtk.Label(label="Keine weiteren Einstellungen.", xalign=0)
            lab.get_style_context().add_class("dim-label")
            g2.attach(lab, 0, 0, 2, 1)
        self.show_all()

    def _feld(self, g, text, widget):
        lab = Gtk.Label(label=text, xalign=0)
        g.attach(lab, 0, self.zeile, 1, 1)
        g.attach(widget, 1, self.zeile, 1, 1)
        self.zeile += 1

    def _schalter(self, g, text, schluessel, standard):
        s = Gtk.Switch(active=bool(self.e["opt"].get(schluessel, standard)), halign=Gtk.Align.START)
        s.connect("notify::active", lambda sw, _p: self._setze(schluessel, sw.get_active()))
        self._feld(g, text, s)

    def _farbknopf(self, k, f):
        prov = Gtk.CssProvider()
        if f:
            css = f"button {{ background-image: linear-gradient(135deg, {f}, shade({f}, 0.75)); border-radius: 999px; min-width: 22px; min-height: 22px; padding: 0; border: 2px solid transparent; }}"
        else:
            a = "#%02x%02x%02x" % tuple(round(v * 255) for v in self.app.look.akzent)
            css = f"button {{ background-image: none; background-color: {a}; border-radius: 999px; min-width: 22px; min-height: 22px; padding: 0; border: 2px dashed alpha(white, 0.8); }}"
        try:
            prov.load_from_data(css.encode())
        except GLib.Error:
            prov.load_from_data(f"button {{ border-radius: 999px; background-color: {f or '#888888'}; }}".encode())
        k.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        k.set_relief(Gtk.ReliefStyle.NONE)

    def _markiere_farbe(self):
        akt = self.e["opt"].get("farbe", "")
        for k, f in self.farb_knoepfe:
            k.set_opacity(1.0 if f == akt else 0.55)

    def _farbe(self, f):
        self._setze("farbe", f)
        self._markiere_farbe()

    def _setze(self, k, v):
        self.e["opt"][k] = v
        self.fenster.queue_draw()

    def _groesse(self, faktor):
        _name, b, h, (mb, mh) = ARTEN[self.e["art"]]
        spalten, zeilen = self.app.raster_groesse()
        self.e["b"] = max(mb, min(spalten - self.e["x"], round(b * faktor)))
        self.e["h"] = max(mh, min(zeilen - self.e["y"], round(h * faktor)))
        self.fenster.anwenden_lage()
        self.fenster.queue_draw()

    def _feiertage(self, an):
        conf_setzen("FEIERTAGE", "HH" if an else "aus")
        self.app.feiertage_an = an
        self.app.alle_neu()

    def ausfuehren(self):
        antwort = self.run()
        if antwort == Gtk.ResponseType.OK:
            if self.e["art"] == "wetter" and hasattr(self, "ort"):
                neu = self.ort.get_text().strip()
                if neu and neu != self.app.ort:
                    subprocess.Popen(["nordlicht-widgets", "--ort", neu], start_new_session=True,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.app.speichern()
        else:
            self.e["opt"] = self.opt_alt
            self.fenster.queue_draw()
        self.destroy()


# =================================================================== App ===
class App:
    def __init__(self):
        self.look = Look()
        self.daten = Daten()
        self.sys = SystemWerte()
        self.fenster = []
        self.raster = None
        self.laden()

    # --- Bildschirm ---
    def monitor(self):
        anz = Gdk.Display.get_default()
        return anz.get_primary_monitor() or anz.get_monitor(0)

    def flaeche(self):
        g = self.monitor().get_workarea()
        return g.x, g.y, g.width, g.height

    def ursprung(self):
        x, y, w, h = self.flaeche()
        # Raster mittig in der Arbeitsfläche, mit etwas Abstand zum Rand
        sp, ze = self.raster_groesse()
        return x + (w - sp * ZELLE) // 2, y + (h - ze * ZELLE) // 2

    def raster_groesse(self):
        _x, _y, w, h = self.flaeche()
        return max(10, (w - 16) // ZELLE), max(10, (h - 16) // ZELLE)

    # --- Konfiguration ---
    def laden(self):
        c = conf_liste()
        self.ort = c.get("ORT_NAME", "Hamburg")
        self.feiertage_an = c.get("FEIERTAGE", "HH") != "aus"
        self.an = c.get("AN", "true") == "true"
        d = lies_json() or {"version": 1, "widgets": []}
        liste = c.get("WIDGETS", "uhr wetter kalender tide").split()
        sp, ze = self.raster_groesse()
        vorhanden = {w["art"] for w in d["widgets"]}
        # Abgleich mit der Liste aus widgets.conf (Einstellungsfenster, --widgets)
        d["widgets"] = [w for w in d["widgets"] if w.get("art") in ARTEN and (w["art"] in liste or w["art"] == "notiz")]
        if not lies_json():
            for art in liste:
                if art in ARTEN:
                    _n, b, h, _m = ARTEN[art]
                    d["widgets"].append({"id": f"{art}-1", "art": art, "x": 0, "y": 0, "b": b, "h": h, "opt": {}})
            self.stapeln(d["widgets"], c.get("SEITE", "rechts"))
        else:
            for art in liste:
                if art in ARTEN and art not in vorhanden:
                    d["widgets"].append(self._neu_eintrag(art, d["widgets"]))
        self.d = d

    def _neu_eintrag(self, art, liste):
        sp, ze = self.raster_groesse()
        _n, b, h, _m = ARTEN[art]
        belegt = set()
        for w in liste:
            for i in range(w["x"], w["x"] + w["b"]):
                for j in range(w["y"], w["y"] + w["h"]):
                    belegt.add((i, j))
        # erste freie Stelle von rechts oben
        for x in range(sp - b, -1, -1):
            for y in range(0, ze - h + 1):
                if all((i, j) not in belegt for i in range(x, x + b) for j in range(y, y + h)):
                    return {"id": f"{art}-{int(time.time() * 1000) % 100000}", "art": art, "x": x, "y": y, "b": b, "h": h, "opt": {}}
        return {"id": f"{art}-{int(time.time())}", "art": art, "x": 0, "y": 0, "b": b, "h": h, "opt": {}}

    def speichern(self):
        schreibe_json(self.d)
        arten = []
        for w in self.d["widgets"]:
            if w["art"] not in arten and w["art"] != "notiz":
                arten.append(w["art"])
        if " ".join(arten) != conf_liste().get("WIDGETS", ""):
            conf_setzen("WIDGETS", " ".join(arten))

    # --- Fenster ---
    def aufbauen(self):
        for f in self.fenster:
            f.destroy()
        self.fenster = []
        if not self.an:
            return
        sp, ze = self.raster_groesse()
        for e in self.d["widgets"]:
            mb, mh = ARTEN[e["art"]][3]
            e["b"] = max(mb, min(sp, int(e.get("b", mb))))
            e["h"] = max(mh, min(ze, int(e.get("h", mh))))
            e["x"] = max(0, min(sp - e["b"], int(e.get("x", 0))))
            e["y"] = max(0, min(ze - e["h"], int(e.get("y", 0))))
            f = WidgetFenster(self, e)
            f.show_all()
            self.fenster.append(f)

    def alle_neu(self):
        for f in self.fenster:
            f.queue_draw()

    def raster_zeigen(self, fenster):
        if self.raster is None:
            self.raster = RasterFenster(self)
        self.raster.ziel(fenster.e)
        self.raster.zeigen()
        fenster.get_window().raise_()

    def raster_verbergen(self):
        if self.raster:
            self.raster.hide()

    # --- Menü ---
    def menue(self, fenster, ev):
        m = Gtk.Menu()

        def eintrag(text, fn, icon=None):
            it = Gtk.MenuItem(label=text)
            it.connect("activate", lambda *_: fn())
            m.append(it)
            return it
        eintrag("⚙  Anpassen …", lambda: self.anpassen(fenster))
        groesse = Gtk.MenuItem(label="Größe")
        gm = Gtk.Menu()
        for name, f in (("Klein", 0.75), ("Mittel", 1.0), ("Groß", 1.3), ("Sehr groß", 1.6)):
            it = Gtk.MenuItem(label=name)
            it.connect("activate", lambda _i, ff=f: self._groesse(fenster, ff))
            gm.append(it)
        groesse.set_submenu(gm)
        m.append(groesse)
        stil = Gtk.MenuItem(label="Stil")
        sm = Gtk.Menu()
        for sid, sname in STILE:
            it = Gtk.MenuItem(label=("● " if fenster.e["opt"].get("stil", "glas") == sid else "    ") + sname)
            it.connect("activate", lambda _i, s=sid: self._stil(fenster, s))
            sm.append(it)
        stil.set_submenu(sm)
        m.append(stil)
        m.append(Gtk.SeparatorMenuItem())
        neu = Gtk.MenuItem(label="Widget hinzufügen")
        nm = Gtk.Menu()
        for art, (name, *_r) in ARTEN.items():
            it = Gtk.MenuItem(label=name)
            it.connect("activate", lambda _i, a=art: self.hinzufuegen(a))
            nm.append(it)
        neu.set_submenu(nm)
        m.append(neu)
        eintrag("Doppeln", lambda: self.doppeln(fenster))
        eintrag("Aufräumen (rechts stapeln)", self.aufraeumen)
        m.append(Gtk.SeparatorMenuItem())
        eintrag("Entfernen", lambda: self.entfernen(fenster))
        eintrag("Alle Widgets ausblenden", self.alle_aus)
        eintrag("Widget-Einstellungen …", lambda: subprocess.Popen(["nordlicht-widgets"], start_new_session=True))
        m.show_all()
        m.attach_to_widget(fenster, None)
        m.popup_at_pointer(ev)

    def anpassen(self, fenster):
        AnpassenDialog(self, fenster).ausfuehren()

    def _groesse(self, fenster, faktor):
        _n, b, h, (mb, mh) = ARTEN[fenster.e["art"]]
        sp, ze = self.raster_groesse()
        fenster.e["b"] = max(mb, min(sp - fenster.e["x"], round(b * faktor)))
        fenster.e["h"] = max(mh, min(ze - fenster.e["y"], round(h * faktor)))
        fenster.anwenden_lage()
        fenster.queue_draw()
        self.speichern()

    def _stil(self, fenster, stil):
        fenster.e["opt"]["stil"] = stil
        fenster.queue_draw()
        self.speichern()

    def hinzufuegen(self, art):
        e = self._neu_eintrag(art, self.d["widgets"])
        self.d["widgets"].append(e)
        self.speichern()
        f = WidgetFenster(self, e)
        f.show_all()
        self.fenster.append(f)

    def doppeln(self, fenster):
        e = json.loads(json.dumps(fenster.e))
        neu = self._neu_eintrag(e["art"], self.d["widgets"])
        e.update({"id": neu["id"], "x": neu["x"], "y": neu["y"]})
        self.d["widgets"].append(e)
        self.speichern()
        f = WidgetFenster(self, e)
        f.show_all()
        self.fenster.append(f)

    def entfernen(self, fenster):
        self.d["widgets"] = [w for w in self.d["widgets"] if w is not fenster.e]
        self.fenster.remove(fenster)
        fenster.destroy()
        self.speichern()

    def stapeln(self, liste, seite="rechts"):
        """Untereinander an den Rand stellen; passt eine Spalte nicht, beginnt die nächste daneben."""
        sp, ze = self.raster_groesse()
        x_rand, y, spalten_b = 0, 0, 0
        for e in liste:
            if y and y + e["h"] > ze:      # neue Spalte
                x_rand += spalten_b + 1
                y, spalten_b = 0, 0
            e["x"] = max(0, (sp - x_rand - e["b"]) if seite != "links" else min(x_rand, sp - e["b"]))
            e["y"] = y if y + e["h"] <= ze else max(0, ze - e["h"])
            spalten_b = max(spalten_b, e["b"])
            y += e["h"] + 1

    def aufraeumen(self):
        reihe = sorted(self.d["widgets"], key=lambda w: (w["y"], -w["x"]))
        self.stapeln(reihe, conf_liste().get("SEITE", "rechts"))
        for f in self.fenster:
            f.anwenden_lage()
        self.speichern()

    def alle_aus(self):
        conf_setzen("AN", "false")
        Gtk.main_quit()

    # --- Takt ---
    def takt(self):
        self.sys.messen()
        jetzt = time.time()
        for f in self.fenster:
            art = f.e["art"]
            if art == "uhr" or (art == "system" and int(jetzt) % 3 == 0) or int(jetzt) % 30 == 0:
                f.queue_draw()
        return True

    def neu_laden(self):
        self.look.laden()
        self.laden()
        self.aufbauen()
        return True


def vorschau(datei, breite, hoehe):
    """Alle Widgets in ein PNG zeichnen – zum Testen ohne Schreibtisch."""
    app = App.__new__(App)
    app.look, app.daten, app.sys = Look(), Daten(), SystemWerte()
    app.ort, app.feiertage_an = "Hamburg", True
    app.sys.messen()
    time.sleep(0.2)
    app.sys.messen()
    sf = cairo.ImageSurface(cairo.FORMAT_ARGB32, breite, hoehe)
    cr = cairo.Context(sf)
    cr.set_source_rgb(0.12, 0.2, 0.32)
    cr.paint()
    x, y = 20, 20
    stile = ["glas", "flaeche", "leuchtend", "glas", "glas", "klar", "glas"]
    for i, art in enumerate(ARTEN):
        _n, b, h, _m = ARTEN[art]
        w, hh = b * ZELLE, h * ZELLE
        if y + hh > hoehe - 20:
            y, x = 20, x + w + 30
        cr.save()
        cr.translate(x, y)
        opt = {"stil": stile[i % len(stile)]}
        f = karte_zeichnen(cr, app.look, opt, w, hh, True)
        cr.save()
        s = min(w / BASIS_B, hh / (h * ZELLE))
        cr.scale(s, s)
        INHALT[art](Pinsel(cr, app.look, f), w / s, hh / s, opt, app)
        cr.restore()
        zahnrad(cr, w - 18, 18, 12, f["text"], mische(f["karte"], (0, 0, 0), 0.2))
        griff(cr, w - 16, hh - 16, f["text"])
        cr.restore()
        y += hh + 24
    sf.write_to_png(datei)


def main():
    if len(sys.argv) >= 5 and sys.argv[1] == "--vorschau":
        vorschau(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
        return
    GLib.set_prgname("nordlicht-widgets")
    Gdk.set_program_class("NordlichtWidgets")
    app = App()
    app.aufbauen()
    GLib.timeout_add_seconds(1, app.takt)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, app.neu_laden)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (Gtk.main_quit(), False)[1])
    scr = Gdk.Screen.get_default()
    scr.connect("monitors-changed", lambda *_: app.aufbauen())
    scr.connect("size-changed", lambda *_: app.aufbauen())
    Gtk.main()


if __name__ == "__main__":
    main()
