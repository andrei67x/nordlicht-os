#!/usr/bin/env python3
"""Nordlicht-Icons „Leuchtsignal“ – eigenes Icon-Pack von Nordlicht OS.

Alle Motive sind hier im Code gezeichnet (keine fremden Vorlagen, keine Logos).
Gestaltung:
  * App-Kachel als Squircle mit kräftigem Verlauf, Lichtkante oben, Leuchthof hinter
    dem Motiv („Leuchtsignal“) und farbigem Schatten darunter.
  * Jede App hat ein eigenes, gegenständliches Motiv in 2–4 Tönen (Ordner, Terminal,
    Umschlag, Zahnrad …), damit man sie auf einen Blick wiedererkennt.
  * Ordner, Laufwerke und Dateitypen ohne Kachel; Ordner tragen die Akzentfarbe des Looks.
  * Status- und Symbol-Icons (Menüleiste) kommen weiter von Papirus.

Aufruf:  icons-gen.py ZIEL [--rollen rollen.json] [--vorschau bild.svg]
Erzeugt die Icon-Themes „Nordlicht“ (Basis) und „Nordlicht-<Look>“ je Look.
"""
import argparse
import hashlib
import json
import math
import shutil
from pathlib import Path


# ======================================================== Grundbausteine ===
def _sq(cx=64.0, cy=64.0, h=52.0, n=5.0, pts=144):
    """Squircle (Superellipse) als Pfad."""
    out = []
    for i in range(pts):
        t = 2 * math.pi * i / pts
        c, s = math.cos(t), math.sin(t)
        x = cx + h * math.copysign(abs(c) ** (2 / n), c)
        y = cy + h * math.copysign(abs(s) ** (2 / n), s)
        out.append(f"{x:.2f},{y:.2f}")
    return "M" + " L".join(out) + "Z"


SQ = _sq()
SQ_KANTE = _sq(h=51.0)


def hx(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def hexs(c):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in c)


def mische(a, b, t):
    a, b = hx(a), hx(b)
    return hexs(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))


def hell(c, t):
    """t>0 heller (Richtung Weiß), t<0 dunkler (Richtung Schwarz)."""
    return mische(c, "#ffffff", t) if t >= 0 else mische(c, "#000000", -t)


class K:
    """Zeichenkontext eines Icons: sammelt Verläufe/Filter mit eindeutigen IDs."""

    def __init__(self, uid):
        self.u = uid
        self.defs = []
        self.n = 0

    def id(self):
        self.n += 1
        return f"{self.u}{self.n}"

    @staticmethod
    def _stops(stops):
        teile = []
        for s in stops:
            o, c = s[0], s[1]
            a = s[2] if len(s) > 2 else 1
            op = "" if a == 1 else f' stop-opacity="{a}"'
            teile.append(f'<stop offset="{o}" stop-color="{c}"{op}/>')
        return "".join(teile)

    def lin(self, stops, x1=0, y1=0, x2=0, y2=1):
        i = self.id()
        self.defs.append(f'<linearGradient id="{i}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">'
                         f'{self._stops(stops)}</linearGradient>')
        return f"url(#{i})"

    def rad(self, stops, cx=.5, cy=.5, r=.5):
        i = self.id()
        self.defs.append(f'<radialGradient id="{i}" cx="{cx}" cy="{cy}" r="{r}">'
                         f'{self._stops(stops)}</radialGradient>')
        return f"url(#{i})"

    def unschaerfe(self, sd):
        i = self.id()
        self.defs.append(f'<filter id="{i}" x="-30%" y="-30%" width="160%" height="170%">'
                         f'<feGaussianBlur stdDeviation="{sd}"/></filter>')
        return f"url(#{i})"

    def schatten(self, sd=2.2, dy=2.6, a=.32):
        """Weicher Objektschatten (für Gruppen auf der Kachel)."""
        i = self.id()
        self.defs.append(
            f'<filter id="{i}" x="-25%" y="-25%" width="150%" height="160%">'
            f'<feGaussianBlur in="SourceAlpha" stdDeviation="{sd}"/><feOffset dy="{dy}"/>'
            f'<feComponentTransfer><feFuncA type="linear" slope="{a}"/></feComponentTransfer>'
            f'<feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>')
        return f"url(#{i})"

    def svg(self, inhalt, vb=128):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{vb}" height="{vb}" viewBox="0 0 {vb} {vb}">'
                f'<defs>{"".join(self.defs)}</defs>{inhalt}</svg>\n')


def rr(x, y, w, h, r, fill, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" {extra}/>'


def kreis(cx, cy, r, fill, extra=""):
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" {extra}/>'


def pfad(d, fill="none", extra=""):
    return f'<path d="{d}" fill="{fill}" {extra}/>'


def strich(d, farbe, w, extra=""):
    return (f'<path d="{d}" fill="none" stroke="{farbe}" stroke-width="{w}" '
            f'stroke-linecap="round" stroke-linejoin="round" {extra}/>')


def gruppe(inhalt, extra=""):
    return f"<g {extra}>{inhalt}</g>"


def kachel(k, oben, unten, inhalt, halo=.30):
    """App-Kachel: farbiger Schatten, Verlauf, Leuchthof, Lichtkante, feine Außenkante."""
    blur = k.unschaerfe(3.4)
    grad = k.lin([(0, oben), (1, unten)])
    licht = k.lin([(0, "#ffffff", .75), (.28, "#ffffff", .0)])
    glanz = k.lin([(0, "#ffffff", .22), (.5, "#ffffff", 0)])
    hof = k.rad([(0, "#ffffff", halo), (1, "#ffffff", 0)], cy=.44, r=.5)
    return (pfad(SQ, unten, f'opacity=".55" transform="translate(0 4.5)" filter="{blur}"')
            + pfad(SQ, grad)
            + pfad(SQ, glanz)
            + kreis(64, 60, 46, hof)
            + inhalt
            + pfad(SQ_KANTE, "none", f'stroke="{licht}" stroke-width="2"')
            + pfad(SQ, "none", 'stroke="#000000" stroke-opacity=".10" stroke-width="1"'))


def zahnrad_d(cx, cy, ra, ri, z, rl):
    s = 2 * math.pi / z
    pts = []
    for j in range(z):
        a = j * s - math.pi / 2
        for da, r in ((-.30, ri), (-.17, ra), (.17, ra), (.30, ri)):
            w = a + da * s
            pts.append(f"{cx + r * math.cos(w):.2f},{cy + r * math.sin(w):.2f}")
    d = "M" + " L".join(pts) + "Z"
    d += (f"M{cx + rl},{cy} A{rl},{rl} 0 1 0 {cx - rl},{cy} A{rl},{rl} 0 1 0 {cx + rl},{cy}Z")
    return d


def stern_d(cx, cy, ra, ri, z=4, dreh=-90):
    pts = []
    for i in range(z * 2):
        r = ra if i % 2 == 0 else ri
        w = math.radians(dreh + i * 180 / z)
        pts.append(f"{cx + r * math.cos(w):.2f},{cy + r * math.sin(w):.2f}")
    return "M" + " L".join(pts) + "Z"


def funkel_d(cx, cy, r):
    """Vierzackiger Funkelstern mit geschwungenen Kanten."""
    q = r * .22
    return (f"M{cx},{cy - r} Q{cx + q},{cy - q} {cx + r},{cy} Q{cx + q},{cy + q} {cx},{cy + r} "
            f"Q{cx - q},{cy + q} {cx - r},{cy} Q{cx - q},{cy - q} {cx},{cy - r}Z")


# Polarlicht-Verlauf (Markenzeichen von Nordlicht)
AURORA = [(0, "#5ef2b0"), (.5, "#3cc8f0"), (1, "#a07bff")]


# ======================================================= Wiederkehrendes ===
def papier(k, x, y, w, h, r=5, ecke=0, farbe="#ffffff", farbe2="#eef2f7"):
    f = k.lin([(0, farbe), (1, farbe2)])
    if not ecke:
        return rr(x, y, w, h, r, f)
    d = (f"M{x + r},{y} H{x + w - ecke} L{x + w},{y + ecke} V{y + h - r} Q{x + w},{y + h} {x + w - r},{y + h} "
         f"H{x + r} Q{x},{y + h} {x},{y + h - r} V{y + r} Q{x},{y} {x + r},{y}Z")
    falz = (f"M{x + w - ecke},{y} V{y + ecke - 3} Q{x + w - ecke},{y + ecke} {x + w - ecke + 3},{y + ecke} "
            f"H{x + w}Z")
    return pfad(d, f) + pfad(falz, hell(farbe2, -.12))


def fenster(k, x, y, w, h, flaeche="#ffffff", leiste="#e7ebf2", r=6, punkte=True):
    """Kleines Fenster im Nordlicht-Stil (Knöpfe links)."""
    s = rr(x, y, w, h, r, flaeche)
    s += pfad(f"M{x},{y + r} Q{x},{y} {x + r},{y} H{x + w - r} Q{x + w},{y} {x + w},{y + r} V{y + 11} H{x}Z", leiste)
    if punkte:
        for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")):
            s += kreis(x + 7 + i * 6.5, y + 5.6, 2.2, c)
    return s


def bildschirm(k, x, y, w, h, schirm, rahmen="#1d2330", fuss=True):
    s = ""
    if fuss:
        s += pfad(f"M{x + w / 2 - 9},{y + h} L{x + w / 2 - 12},{y + h + 12} H{x + w / 2 + 12} L{x + w / 2 + 9},{y + h}Z",
                  k.lin([(0, "#cfd6e2"), (1, "#9aa4b6")]))
        s += rr(x + w / 2 - 17, y + h + 10, 34, 4.5, 2.2, "#e8ecf3")
    s += rr(x, y, w, h, 7, rahmen)
    s += rr(x + 4, y + 4, w - 8, h - 8, 3.5, schirm)
    return s


# ============================================================ App-Motive ===
# Jede Funktion bekommt den Kontext k und liefert das komplette Kachel-SVG-Innere.

def m_dateien(k):
    hinten = k.lin([(0, "#bfe1ff"), (1, "#93c8fb")])
    vorne = k.lin([(0, "#ffffff"), (1, "#dcecff")])
    s = pfad("M28,40 Q28,34 34,34 H52 Q55,34 57,37 L60,41 H94 Q100,41 100,47 V88 H28Z", hinten)
    s += gruppe(pfad("M24,52 Q24,47 29,47 H99 Q104,47 104,52 L101,89 Q100.5,95 95,95 H33 Q27.5,95 27,89Z", vorne)
                + rr(34, 56, 60, 3, 1.5, "#ffffff", 'opacity=".9"'), f'filter="{k.schatten()}"')
    s += rr(52, 70, 24, 5, 2.5, "#7ab6ef")
    return kachel(k, "#62c3ff", "#1d6ee6", s)


def m_terminal(k):
    schirm = k.lin([(0, "#2b303b"), (1, "#14171d")])
    prompt = k.lin(AURORA, x2=1, y2=0)
    s = gruppe(rr(24, 30, 80, 66, 10, schirm), f'filter="{k.schatten()}"')
    s += pfad("M24,40 Q24,30 34,30 H94 Q104,30 104,40 V43 H24Z", "#3b414e")
    for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")):
        s += kreis(33 + i * 7, 36.5, 2.4, c)
    s += strich("M38,58 L50,67 L38,76", prompt, 6.5)
    s += strich("M56,79 H76", prompt, 6.5)
    return kachel(k, "#59606f", "#1a1d24", s, halo=.18)


def m_editor(k):
    s = gruppe(papier(k, 32, 24, 56, 76, 6, ecke=14), f'filter="{k.schatten()}"')
    for i, w in enumerate((36, 40, 30, 38, 24)):
        s += rr(40, 46 + i * 9, w, 3.4, 1.7, "#b8c7da")
    stift = k.lin([(0, "#ffd166"), (1, "#f59e0b")], x2=1, y2=0)
    s += gruppe(rr(-6, -5, 54, 10, 3, stift)
                + pfad("M48,-5 L60,0 L48,5Z", "#f3d9b1") + pfad("M56.5,-1.6 L60,0 L56.5,1.6Z", "#3b3b3b")
                + rr(-14, -5, 9, 10, 2.5, "#ff7aa2") + rr(-7, -5, 2.5, 10, 0, "#c9ced8"),
                f'transform="translate(58 88) rotate(-48)" filter="{k.schatten(1.6, 2, .3)}"')
    return kachel(k, "#4fe3c1", "#0b8f7d", s)


def m_browser(k, oben="#8a7dff", unten="#3423c9"):
    kugel = k.rad([(0, "#9fe8ff"), (.65, "#3aa8f5"), (1, "#1c5fd6")], cx=.38, cy=.34, r=.75)
    orbit = k.lin(AURORA, x2=1, y2=0)
    s = gruppe(kreis(64, 64, 30, kugel), f'filter="{k.schatten()}"')
    s += strich("M34,64 H94", "#ffffff", 2.4, 'opacity=".55"')
    s += strich("M38,50 Q64,56 90,50", "#ffffff", 2.2, 'opacity=".45"')
    s += strich("M38,78 Q64,72 90,78", "#ffffff", 2.2, 'opacity=".45"')
    s += pfad("M64,34 Q48,64 64,94 Q80,64 64,34Z", "none", 'stroke="#ffffff" stroke-opacity=".55" stroke-width="2.4"')
    s += pfad("M30,82 Q24,58 64,46 Q104,34 100,52", "none",
              f'stroke="{orbit}" stroke-width="6" stroke-linecap="round" transform="rotate(-8 64 64)"')
    s += pfad(funkel_d(98, 34, 9), "#ffffff")
    return kachel(k, oben, unten, s)


def m_post(k, oben="#6fd0ff", unten="#0577c4"):
    s = gruppe(papier(k, 24, 38, 80, 54, 7, farbe="#ffffff", farbe2="#e8eef7"), f'filter="{k.schatten()}"')
    s += strich("M28,44 L64,69 L100,44", "#c3cfdf", 3.2)
    s += strich("M28,87 L54,64 M100,87 L74,64", "#d6dfeb", 2.6)
    s += rr(84, 42, 14, 16, 2, k.lin([(0, "#ff8a8a"), (1, "#e23d5a")]))
    s += rr(87, 45, 8, 10, 1, "#ffffff", 'opacity=".35"')
    return kachel(k, oben, unten, s)


def m_einstellungen(k, oben="#b4bccb", unten="#566173"):
    metall = k.lin([(0, "#ffffff"), (1, "#c9d1de")])
    klein = k.lin([(0, "#f2f5f9"), (1, "#aab4c4")])
    s = gruppe(pfad(zahnrad_d(58, 60, 32, 24, 10, 10), metall, 'fill-rule="evenodd" stroke="#ffffff" stroke-width="1.5" stroke-linejoin="round"')
               + kreis(58, 60, 15, "none", 'stroke="#b9c3d2" stroke-width="3"'),
               f'filter="{k.schatten()}"')
    s += gruppe(pfad(zahnrad_d(91, 91, 15, 11, 8, 4.5), klein, 'fill-rule="evenodd" stroke="#eef2f7" stroke-width="1" stroke-linejoin="round"'),
                f'filter="{k.schatten(1.6, 2, .3)}"')
    return kachel(k, oben, unten, s)


def m_bild(k, oben="#ffa08f", unten="#f0457a", nacht=False):
    if nacht:
        himmel = k.lin([(0, "#0d1b3d"), (1, "#24306b")])
        band = k.lin(AURORA, x2=1, y2=0)
    else:
        himmel = k.lin([(0, "#6ec3ff"), (1, "#c9ecff")])
    s = gruppe(rr(24, 28, 80, 70, 7, "#ffffff"), f'filter="{k.schatten()}" transform="rotate(-5 64 64)"')
    inner = rr(30, 34, 68, 52, 3, himmel)
    if nacht:
        inner += pfad("M30,58 Q46,40 62,52 Q78,64 98,44 V54 Q80,72 62,62 Q46,52 30,68Z", band, 'opacity=".9"')
        for x, y in ((40, 42), (86, 40), (70, 39), (52, 46)):
            inner += kreis(x, y, 1.1, "#ffffff")
        inner += pfad("M30,86 V76 Q48,66 64,74 Q82,82 98,72 V86Z", "#0c1530")
    else:
        inner += kreis(84, 47, 7, "#ffd84d")
        inner += pfad("M30,86 L52,58 L66,74 L76,64 L98,86Z", "#2bb673")
        inner += pfad("M52,58 L58,66 L54,70 L49,63Z", "#ffffff", 'opacity=".75"')
        inner += pfad("M30,86 L52,58 L60,68 L44,86Z", "#1d9a5e")
    s += gruppe(inner, 'transform="rotate(-5 64 64)"')
    return kachel(k, oben, unten, s)


def m_bildschirmfoto(k):
    s = gruppe(fenster(k, 26, 32, 76, 58, "#ffffff", "#ece6fb"), f'filter="{k.schatten()}"')
    s += rr(36, 50, 56, 32, 2, "#c4b5fd", 'opacity=".35"')
    s += rr(36, 50, 56, 32, 2, "none", 'stroke="#7c3aed" stroke-width="2.2" stroke-dasharray="5 4"')
    w = "#ffffff"
    for d in ("M20,40 V26 H34", "M94,26 H108 V40", "M108,86 V100 H94", "M34,100 H20 V86"):
        s += strich(d, w, 6)
    s += kreis(64, 66, 6, "#7c3aed") + kreis(64, 66, 2.5, "#ffffff")
    return kachel(k, "#c79bff", "#6b2fe0", s)


def m_monitor(k, oben="#46e0a2", unten="#06785a"):
    schirm = k.lin([(0, "#16302a"), (1, "#0b1a17")])
    linie = k.lin([(0, "#7dffcf"), (1, "#3cc8f0")], x2=1, y2=0)
    flaeche = k.lin([(0, "#5ef2b0", .45), (1, "#5ef2b0", 0)])
    s = gruppe(rr(22, 30, 84, 66, 9, schirm), f'filter="{k.schatten()}"')
    for y in (46, 62, 78):
        s += strich(f"M30,{y} H98", "#ffffff", 1, 'opacity=".09"')
    d = "M30,78 L42,70 L52,74 L62,52 L72,62 L82,44 L98,52"
    s += pfad(d + " V88 H30Z", flaeche)
    s += strich(d, linie, 4.2)
    s += kreis(82, 44, 4, "#ffffff")
    return kachel(k, oben, unten, s, halo=.2)


def m_archiv(k):
    karton = k.lin([(0, "#f2c98d"), (1, "#d79a52")])
    s = gruppe(pfad("M26,48 L64,36 L102,48 V92 Q102,96 98,96 H30 Q26,96 26,92Z", karton)
               + pfad("M26,48 L64,36 L102,48 L64,60Z", "#f8dcae")
               + pfad("M64,60 V96", "none", 'stroke="#c98a45" stroke-width="2"'),
               f'filter="{k.schatten()}"')
    s += pfad("M58,38 L70,41 L70,96 H58Z", "#ffffff", 'opacity=".55"')
    for i in range(5):
        s += rr(60.5, 48 + i * 9, 7, 4.5, 1.5, "#8a5a2b")
    return kachel(k, "#fbbf6a", "#b8560c", s)


def m_lautstaerke(k):
    s = gruppe(pfad("M30,52 Q30,48 34,48 H44 L60,34 Q64,31 64,36 V92 Q64,97 60,94 L44,80 H34 Q30,80 30,76Z", "#ffffff"),
               f'filter="{k.schatten()}"')
    s += strich("M74,52 Q82,64 74,76", "#ffffff", 6)
    s += strich("M84,42 Q98,64 84,86", "#ffffff", 6, 'opacity=".75"')
    return kachel(k, "#ff7cc3", "#c0186c", s)


def m_wlan(k, oben="#5ee7f5", unten="#0a7190", chip=False):
    s = ""
    for r, a in ((46, .55), (32, .8), (18, 1)):
        s += strich(f"M{64 - r * .78},{90 - r * .62} A{r},{r} 0 0 1 {64 + r * .78},{90 - r * .62}",
                    "#ffffff", 8, f'opacity="{a}" transform="translate(0 -6)"')
    s = gruppe(s + kreis(64, 84, 6.5, "#ffffff"), f'filter="{k.schatten()}"')
    if chip:
        s += rr(80, 78, 22, 22, 4, "#1f2a37") + rr(85, 83, 12, 12, 2, k.lin(AURORA))
        for i in range(3):
            s += rr(76, 82 + i * 6, 4, 2.4, 1, "#cbd5e1") + rr(102, 82 + i * 6, 4, 2.4, 1, "#cbd5e1")
    return kachel(k, oben, unten, s)


def m_bluetooth(k, chip=False):
    s = gruppe(strich("M50,46 L78,74 L64,88 V40 L78,54 L50,82", "#ffffff", 7.5), f'filter="{k.schatten()}"')
    if chip:
        s += rr(82, 80, 18, 18, 4, "#0f2a5a") + rr(86, 84, 10, 10, 2, "#7ab8ff")
    return kachel(k, "#62a8ff", "#1745c9", s)


def m_anzeige(k):
    schirm = k.lin([(0, "#0d1b3d"), (1, "#2a1f6b")])
    band = k.lin(AURORA, x2=1, y2=0)
    s = gruppe(bildschirm(k, 22, 30, 84, 54, schirm), f'filter="{k.schatten()}"')
    s += pfad("M26,58 Q46,42 66,54 Q84,64 102,46 V56 Q84,74 66,64 Q46,54 26,70Z", band, 'opacity=".85"')
    s += pfad("M26,80 V72 Q50,64 70,72 Q88,78 102,70 V80Z", "#0a1430")
    return kachel(k, "#8b93ff", "#3d32c4", s)


def m_tastatur(k):
    korpus = k.lin([(0, "#ffffff"), (1, "#dde3ec")])
    s = gruppe(rr(20, 44, 88, 42, 8, korpus), f'filter="{k.schatten()}"')
    for reihe, (y, n, x0) in enumerate(((50, 10, 26), (59, 9, 29), (68, 9, 32))):
        for i in range(n):
            s += rr(x0 + i * 8, y, 6, 6, 1.6, "#b5c0d0")
    s += rr(40, 77, 48, 5, 2, "#b5c0d0")
    return kachel(k, "#9fb1c8", "#47566c", s)


def m_maus(k):
    korpus = k.lin([(0, "#ffffff"), (1, "#dfe5ee")])
    s = gruppe(rr(44, 28, 40, 70, 20, korpus), f'filter="{k.schatten()}"')
    s += strich("M64,28 V54", "#c4ccd9", 2) + strich("M44,54 H84", "#c4ccd9", 2)
    s += rr(61, 36, 6, 12, 3, k.lin(AURORA))
    return kachel(k, "#a3b4cb", "#4a5a71", s)


def m_palette(k, oben="#ffd97a", unten="#f2771f"):
    holz = k.lin([(0, "#fff6e6"), (1, "#f2dcb8")])
    s = gruppe(pfad("M64,26 C90,26 108,42 106,62 C104,76 92,76 84,74 C76,72 72,78 74,86 C76,96 70,102 60,101 "
                    "C38,100 22,84 22,62 C22,42 40,26 64,26Z M52,82 A7,7 0 1 0 52.01,82Z", holz, 'fill-rule="evenodd"'),
               f'filter="{k.schatten()}"')
    for (x, y), c in zip(((44, 48), (62, 40), (82, 46), (92, 60), (36, 66)),
                         ("#ff4d6d", "#ffc233", "#33d17a", "#3c9cff", "#a06bff")):
        s += kreis(x, y, 7, c) + kreis(x - 2, y - 2, 2.2, "#ffffff", 'opacity=".5"')
    return kachel(k, oben, unten, s)


def m_arbeitsflaechen(k):
    s = ""
    for i, (x, y) in enumerate(((26, 30), (66, 30), (26, 66), (66, 66))):
        f = k.lin(AURORA, x2=1, y2=1) if i == 0 else "#ffffff"
        s += rr(x, y, 36, 32, 6, f, '' if i == 0 else 'opacity=".92"')
    return kachel(k, "#79a7ff", "#2f55c8", gruppe(s, f'filter="{k.schatten()}"'))


def m_fenster(k, tweaks=False):
    s = gruppe(fenster(k, 22, 28, 62, 48, "#f3f6fb", "#dfe6f0"), f'filter="{k.schatten()}" opacity=".9"')
    s += gruppe(fenster(k, 44, 48, 62, 50, "#ffffff", "#e6ebf3"), f'filter="{k.schatten()}"')
    if tweaks:
        for i, x in enumerate((60, 76, 92)):
            s += strich(f"M{x},68 V90", "#c7d0dd", 3) + kreis(x, (84, 74, 80)[i], 4, "#7c5cff")
    else:
        s += rr(52, 66, 46, 4, 2, "#d3dbe6") + rr(52, 75, 34, 4, 2, "#d3dbe6") + rr(52, 84, 40, 4, 2, "#d3dbe6")
    return kachel(k, "#93a6ff", "#4b45cf", s)


def m_leiste(k):
    s = gruppe(rr(22, 28, 84, 70, 9, k.lin([(0, "#e9f0fb"), (1, "#c9d6ea")])), f'filter="{k.schatten()}"')
    s += pfad("M22,37 Q22,28 31,28 H97 Q106,28 106,37 V39 H22Z", "#26324a")
    s += kreis(29, 33.5, 2.6, k.lin(AURORA))
    s += rr(88, 32, 13, 3, 1.5, "#ffffff", 'opacity=".7"')
    s += rr(38, 82, 52, 11, 5.5, "#ffffff", 'opacity=".9"')
    for i, c in enumerate(("#3c9cff", "#33d17a", "#ffc233", "#ff4d6d")):
        s += rr(43 + i * 11.5, 84.5, 7, 6, 2, c)
    return kachel(k, "#8fa9d6", "#3b5384", s)


def m_glocke(k):
    gold = k.lin([(0, "#ffffff"), (1, "#ffe1c2")])
    s = gruppe(pfad("M64,28 C80,28 88,40 88,56 V70 L96,82 H32 L40,70 V56 C40,40 48,28 64,28Z", gold)
               + kreis(64, 89, 7, "#ffffff"), f'filter="{k.schatten()}"')
    s += kreis(90, 36, 9, "#ff3b5c") + kreis(90, 36, 9, "none", 'stroke="#ffffff" stroke-width="2.5"')
    return kachel(k, "#ffab5c", "#e8541a", s)


def m_batterie(k):
    s = gruppe(rr(24, 44, 74, 40, 9, "#ffffff") + rr(98, 56, 7, 16, 3, "#ffffff"), f'filter="{k.schatten()}"')
    s += rr(30, 50, 62, 28, 5, k.lin([(0, "#7dffb4"), (1, "#22c55e")], x2=1, y2=0))
    s += pfad("M66,50 L50,66 H62 L56,80 L74,60 H62Z", "#ffffff", 'stroke="#14833e" stroke-width="1.5" stroke-linejoin="round"')
    return kachel(k, "#4ee08a", "#0b7a45", s)


def m_sitzung(k):
    s = gruppe(rr(30, 26, 44, 76, 6, k.lin([(0, "#ffffff"), (1, "#e2e7f0")]))
               + pfad("M30,26 L60,34 V100 L30,102Z", "#cfd8e6") + kreis(54, 66, 2.6, "#8b99ad"),
               f'filter="{k.schatten()}"')
    s += strich("M72,64 H100 M90,54 L100,64 L90,74", "#ffffff", 7)
    return kachel(k, "#a48cff", "#5a35c9", s)


def m_schloss(k, oben="#3fdcc4", unten="#0a6e66"):
    gold = k.lin([(0, "#ffe27a"), (1, "#f1a514")])
    s = gruppe(strich("M48,58 V46 Q48,30 64,30 Q80,30 80,46 V58", "#e8edf4", 8)
               + rr(36, 56, 56, 44, 9, gold)
               + rr(36, 56, 56, 8, 0, "#ffffff", 'opacity=".25"')
               + kreis(64, 74, 6, "#7a4a00") + rr(61.5, 76, 5, 13, 2.5, "#7a4a00"), f'filter="{k.schatten()}"')
    return kachel(k, oben, unten, s)


def m_schluessel(k, oben="#58e08a", unten="#13804a"):
    metall = k.lin([(0, "#fff1b8"), (1, "#f0b429")])
    s = gruppe(pfad("M30,58 A18,18 0 1 1 66,58 A18,18 0 1 1 30,58Z M41,58 A7,7 0 1 0 55,58 A7,7 0 1 0 41,58Z",
                    metall, 'fill-rule="evenodd"')
               + pfad("M64,53 H100 Q104,53 104,57 V59 Q104,63 100,63 H96 V72 H88 V63 H82 V69 H74 V63 H64Z", metall),
               f'filter="{k.schatten()}" transform="rotate(-30 64 64)"')
    return kachel(k, oben, unten, s)


def m_person(k):
    s = gruppe(kreis(64, 64, 34, "none", 'stroke="#ffffff" stroke-width="6"')
               + kreis(64, 46, 6.5, "#ffffff")
               + strich("M44,58 Q64,62 84,58", "#ffffff", 6)
               + strich("M64,60 V72 L54,88 M64,72 L74,88", "#ffffff", 6), f'filter="{k.schatten()}"')
    return kachel(k, "#56b6ff", "#1458c8", s)


def m_standard_apps(k):
    s = gruppe(rr(24, 24, 80, 80, 14, "#ffffff", 'opacity=".25"'), "")
    for (x, y), (a, b) in zip(((30, 30), (68, 30), (30, 68), (68, 68)),
                              (("#ff8a8a", "#e23d5a"), ("#7fe3a8", "#1f9d5c"), ("#83c5ff", "#2a6fe0"), ("#ffd36b", "#f08a0c"))):
        s += gruppe(rr(x, y, 30, 30, 9, k.lin([(0, a), (1, b)])) + rr(x + 4, y + 3, 22, 5, 2.5, "#ffffff", 'opacity=".35"'),
                    f'filter="{k.schatten(1.6, 2, .3)}"')
    return kachel(k, "#c3cbd8", "#5f6b80", s)


def m_regler(k):
    s = gruppe(rr(24, 28, 80, 72, 10, k.lin([(0, "#ffffff"), (1, "#e3e8f0")])), f'filter="{k.schatten()}"')
    for i, (y, x, c) in enumerate(((44, 76, "#3c9cff"), (64, 48, "#a06bff"), (84, 66, "#33d17a"))):
        s += rr(34, y - 2.5, 60, 5, 2.5, "#d5dce7") + rr(34, y - 2.5, x - 34, 5, 2.5, c)
        s += kreis(x, y, 7, "#ffffff", f'stroke="{c}" stroke-width="3"')
    return kachel(k, "#a5afc0", "#4d586b", s)


def m_farbrad(k):
    s = ""
    farben = ("#ff4d6d", "#ff9f1c", "#ffd23f", "#33d17a", "#2ec4f1", "#3c6cff", "#a06bff", "#ff5fc8")
    for i, c in enumerate(farben):
        a0 = math.radians(i * 45 - 90)
        a1 = math.radians((i + 1) * 45 - 90)
        x0, y0 = 64 + 34 * math.cos(a0), 64 + 34 * math.sin(a0)
        x1, y1 = 64 + 34 * math.cos(a1), 64 + 34 * math.sin(a1)
        s += pfad(f"M64,64 L{x0:.2f},{y0:.2f} A34,34 0 0 1 {x1:.2f},{y1:.2f}Z", c)
    s = gruppe(s + kreis(64, 64, 13, "#ffffff"), f'filter="{k.schatten()}"')
    s += kreis(64, 64, 34, "none", 'stroke="#ffffff" stroke-width="3" stroke-opacity=".6"')
    return kachel(k, "#e6e9ef", "#8a93a6", s, halo=.15)


def m_laufwerk(k, oben="#b9c2d2", unten="#55607a", segmente=False, pfeil=False):
    gehaeuse = k.lin([(0, "#f4f6fa"), (1, "#c7cfdc")])
    s = gruppe(rr(22, 50, 84, 40, 9, gehaeuse), f'filter="{k.schatten()}"')
    s += rr(28, 76, 52, 6, 3, "#aeb8c8")
    s += kreis(94, 79, 4, "#33d17a") + kreis(94, 79, 7, "#33d17a", 'opacity=".25"')
    if segmente:
        x = 28
        for w, c in ((22, "#3c9cff"), (14, "#a06bff"), (18, "#ffc233"), (18, "#33d17a")):
            s += rr(x, 58, w - 2, 12, 2.5, c)
            x += w
    if pfeil:
        s += gruppe(strich("M64,22 V44 M53,34 L64,45 L75,34", "#ffffff", 7), f'filter="{k.schatten(1.6, 2, .3)}"')
    return kachel(k, oben, unten, s)


def m_lupe(k):
    glas = k.rad([(0, "#e9f6ff", .95), (1, "#9fd2ff", .75)], cx=.35, cy=.35, r=.7)
    s = gruppe(kreis(56, 56, 24, glas) + kreis(56, 56, 24, "none", 'stroke="#ffffff" stroke-width="7"')
               + strich("M74,74 L96,96", "#ffffff", 11), f'filter="{k.schatten()}"')
    s += strich("M44,48 Q48,40 56,39", "#ffffff", 3.5, 'opacity=".9"')
    return kachel(k, "#7fa0c9", "#2d4d7f", s)


def m_code(k, oben="#4db6ff", unten="#1650c4", klammern="{ }"):
    s = gruppe(fenster(k, 22, 28, 84, 70, "#1f2633", "#2c3545"), f'filter="{k.schatten()}"')
    g = k.lin(AURORA, x2=1, y2=1)
    if klammern == "{ }":
        s += strich("M48,52 Q42,52 42,58 V62 Q42,66 37,66 Q42,66 42,70 V74 Q42,80 48,80", g, 5)
        s += strich("M80,52 Q86,52 86,58 V62 Q86,66 91,66 Q86,66 86,70 V74 Q86,80 80,80", g, 5)
        s += rr(55, 63, 18, 5, 2.5, "#ffffff", 'opacity=".8"')
    else:
        s += strich("M50,54 L38,66 L50,78 M78,54 L90,66 L78,78", g, 5.5)
        s += strich("M70,50 L58,82", "#ffffff", 5, 'opacity=".85"')
    return kachel(k, oben, unten, s, halo=.2)


def m_dock(k):
    s = gruppe(rr(22, 28, 84, 70, 9, k.lin([(0, "#2a3a63"), (1, "#121a33")])), f'filter="{k.schatten()}"')
    s += pfad("M22,62 Q50,46 72,56 Q90,64 106,52 V60 Q90,72 72,64 Q50,54 22,72Z", k.lin(AURORA, x2=1, y2=0), 'opacity=".7"')
    s += rr(30, 78, 68, 14, 7, "#ffffff", 'opacity=".92"')
    for i, c in enumerate(("#3c9cff", "#33d17a", "#ffc233", "#ff4d6d", "#a06bff")):
        s += rr(34.5 + i * 12.5, 81, 9, 8, 2.6, c)
    return kachel(k, "#6f86b8", "#26355c", s)


def m_usb(k, oben="#ffb36b", unten="#e0560f", abzeichen=None):
    korpus = k.lin([(0, "#ffffff"), (1, "#dce3ed")], x2=1, y2=0)
    s = gruppe(rr(56, 22, 16, 22, 2.5, "#c8d0dc") + rr(59, 27, 4, 4, 1, "#7d8898") + rr(65, 27, 4, 4, 1, "#7d8898")
               + rr(46, 40, 36, 62, 9, korpus) + rr(52, 50, 24, 4, 2, "#e9edf3"),
               f'filter="{k.schatten()}"')
    s += kreis(64, 86, 5, k.lin(AURORA))
    if abzeichen == "haken":
        s += kreis(92, 90, 13, "#22c55e") + strich("M86,90 L91,95 L99,85", "#ffffff", 4)
    elif abzeichen == "plus":
        s += kreis(92, 90, 13, "#3c9cff") + strich("M92,83 V97 M85,90 H99", "#ffffff", 4)
    return kachel(k, oben, unten, s)


def m_formen(k):
    s = gruppe(rr(24, 24, 80, 80, 12, "#ffffff"), f'filter="{k.schatten()}"')
    s += kreis(46, 46, 11, "#ff4d6d")
    s += pfad("M82,34 L94,56 H70Z", "#ffc233")
    s += rr(35, 71, 22, 22, 4, "#3c9cff")
    s += pfad(stern_d(82, 82, 13, 5.5, 5), "#33d17a")
    return kachel(k, "#c0c8d6", "#5c6880", s)


def m_aktualisieren(k):
    s = gruppe(strich("M38,58 A27,27 0 0 1 86,48", "#ffffff", 9) + pfad("M94,40 L92,62 L74,52Z", "#ffffff")
               + strich("M90,70 A27,27 0 0 1 42,80", "#ffffff", 9) + pfad("M34,88 L36,66 L54,76Z", "#ffffff"),
               f'filter="{k.schatten()}"')
    s += pfad(funkel_d(64, 64, 9), "#ffffff", 'opacity=".9"')
    return kachel(k, "#45e3b0", "#0c78a8", s)


def m_kontor(k, oben="#ff8fa3", unten="#d6194b"):
    tasche = k.lin([(0, "#ffffff"), (1, "#ffe1e6")])
    s = gruppe(strich("M50,48 V42 Q50,28 64,28 Q78,28 78,42 V48", "#ffffff", 5.5)
               + pfad("M32,46 H96 L92,96 Q91.5,102 86,102 H42 Q36.5,102 36,96Z", tasche), f'filter="{k.schatten()}"')
    s += kreis(50, 56, 3, "#e3456a") + kreis(78, 56, 3, "#e3456a")
    s += pfad(funkel_d(64, 76, 13), k.lin([(0, "#ff7a95"), (1, "#d6194b")]))
    return kachel(k, oben, unten, s)


def m_widgets(k):
    s = gruppe(rr(22, 26, 52, 40, 9, "#ffffff") + rr(80, 26, 26, 40, 9, "#ffffff", 'opacity=".92"')
               + rr(22, 72, 84, 30, 9, "#ffffff", 'opacity=".92"'), f'filter="{k.schatten()}"')
    s += kreis(40, 44, 9, "#ffc233")
    s += pfad("M44,58 Q42,49 51,48 Q54,42 61,45 Q68,45 67,52 Q71,53 70,58Z", "#bcdcff")
    s += kreis(93, 46, 9, "none", 'stroke="#5b6b85" stroke-width="2.4"') + strich("M93,40 V46 L97,49", "#5b6b85", 2.4)
    s += strich("M32,92 L44,84 L54,88 L66,78 L78,84 L96,80", k.lin(AURORA, x2=1, y2=0), 4.2)
    return kachel(k, "#5ccfff", "#2463d8", s)


def m_kompass(k):
    rose = k.lin([(0, "#ffffff"), (1, "#dfe7f2")])
    s = gruppe(kreis(64, 64, 34, rose) + kreis(64, 64, 34, "none", 'stroke="#c3cede" stroke-width="2"'),
               f'filter="{k.schatten()}"')
    for w in range(0, 360, 30):
        a = math.radians(w)
        s += strich(f"M{64 + 28 * math.cos(a):.1f},{64 + 28 * math.sin(a):.1f} L{64 + 31 * math.cos(a):.1f},{64 + 31 * math.sin(a):.1f}",
                    "#9aa8bc", 2)
    s += pfad("M64,34 L71,64 H57Z", "#ff3b5c") + pfad("M64,94 L71,64 H57Z", "#2a4b8d")
    s += kreis(64, 64, 4, "#ffffff", 'stroke="#2a4b8d" stroke-width="2"')
    return kachel(k, "#58b7ff", "#1d4fb8", s)


def m_lotse(k):
    """Lotse (Bug-Bot): weißes Steuerrad, unten rechts eine Lupe mit Haken – auf Tiefseeblau."""
    weiss = k.lin([(0, "#ffffff"), (1, "#dbe8f5")])
    speichen = ""
    for w in range(0, 360, 45):
        a = math.radians(w)
        speichen += strich(f"M{60 + 9 * math.cos(a):.1f},{58 + 9 * math.sin(a):.1f} "
                           f"L{60 + 38 * math.cos(a):.1f},{58 + 38 * math.sin(a):.1f}", "#ffffff", 6)
        speichen += kreis(round(60 + 40 * math.cos(a), 1), round(58 + 40 * math.sin(a), 1), 5.5, weiss)
    rad = kreis(60, 58, 28, "none", 'stroke="#ffffff" stroke-width="7"') + kreis(60, 58, 9, weiss)
    s = gruppe(speichen + rad, f'filter="{k.schatten()}"')
    lupe = gruppe(kreis(90, 90, 17, "#0e3a5c", 'stroke="#ffffff" stroke-width="5"')
                  + strich("M102,102 L112,112", "#ffffff", 8)
                  + strich("M82,90 L88,96 L99,84", "#7dffc9", 4.5), f'filter="{k.schatten()}"')
    return kachel(k, "#3aa0d8", "#0b3b66", s + lupe)


def m_schild(k, oben="#5ee39a", unten="#0d7a4a", zeichen="haken"):
    weiss = k.lin([(0, "#ffffff"), (1, "#e2f6ea")])
    s = gruppe(pfad("M64,24 L96,34 V60 C96,80 82,94 64,102 C46,94 32,80 32,60 V34Z", weiss), f'filter="{k.schatten()}"')
    if zeichen == "haken":
        s += strich("M50,63 L60,73 L79,52", unten, 7)
    elif zeichen == "mauer":
        for i, y in enumerate((44, 56, 68, 80)):
            off = 0 if i % 2 == 0 else 7
            for x in range(42 + off - 7, 86, 14):
                x0, x1 = max(42, x), min(86, x + 12)
                if x1 - x0 > 3:
                    s += rr(x0, y, x1 - x0, 9, 1.5, "#e5643c")
    return kachel(k, oben, unten, s)


def m_kalender(k):
    s = gruppe(rr(26, 28, 76, 72, 10, "#ffffff"), f'filter="{k.schatten()}"')
    s += pfad("M26,38 Q26,28 36,28 H92 Q102,28 102,38 V46 H26Z", k.lin([(0, "#ff6b81"), (1, "#e2264d")]))
    s += rr(40, 22, 6, 14, 3, "#5a6577") + rr(82, 22, 6, 14, 3, "#5a6577")
    for r in range(3):
        for c in range(5):
            f = "#e2264d" if (r, c) == (1, 2) else "#c9d2de"
            s += rr(34 + c * 13, 54 + r * 13, 9, 9, 2.4, f)
    return kachel(k, "#ff9aa9", "#d52f55", s)


def m_rechner(k):
    s = gruppe(rr(34, 22, 60, 84, 10, k.lin([(0, "#3a4252"), (1, "#20252f")])), f'filter="{k.schatten()}"')
    s += rr(40, 28, 48, 18, 4, k.lin([(0, "#cffbe6"), (1, "#8fe7c4")]))
    s += rr(70, 34, 13, 5, 2, "#1f5e48")
    for r in range(4):
        for c in range(4):
            f = "#ff9f1c" if c == 3 else ("#7a8396" if r == 0 else "#4b5363")
            s += rr(40 + c * 12.5, 52 + r * 12.5, 10, 10, 3, f)
    return kachel(k, "#9aa6ba", "#3d4659", s)


def m_noten(k):
    s = gruppe(pfad("M54,32 L92,24 V78 A10,9 0 1 1 84,69 V42 L62,47 V86 A10,9 0 1 1 54,77Z", "#ffffff"),
               f'filter="{k.schatten()}"')
    return kachel(k, "#ff8ab3", "#e0326f", s)


def m_film(k, oben="#ffa65c", unten="#e0490f", aktion="play"):
    s = gruppe(rr(22, 34, 84, 60, 9, "#1f2430"), f'filter="{k.schatten()}"')
    for i in range(7):
        s += rr(28 + i * 11.5, 38, 7, 5, 1.5, "#ffffff", 'opacity=".75"')
        s += rr(28 + i * 11.5, 85, 7, 5, 1.5, "#ffffff", 'opacity=".75"')
    s += rr(28, 46, 72, 36, 3, k.lin([(0, oben), (1, unten)]))
    if aktion == "play":
        s += kreis(64, 64, 14, "#ffffff") + pfad("M60,57 L72,64 L60,71Z", unten)
    elif aktion == "wandeln":
        s += strich("M42,64 H82 M74,56 L84,64 L74,72", "#ffffff", 6)
    return kachel(k, oben, unten, s)


def m_welle(k):
    s = gruppe(rr(22, 34, 84, 60, 10, "#ffffff"), f'filter="{k.schatten()}"')
    g = k.lin([(0, "#3c6cff"), (1, "#a06bff")], x2=1, y2=0)
    for i, h in enumerate((8, 16, 26, 14, 30, 20, 10, 24, 12, 6)):
        s += rr(31 + i * 7, 64 - h / 2, 4, h, 2, g)
    s += strich("M100,40 V88", "#ff3b5c", 2.4)
    return kachel(k, "#7d8cff", "#3a2fd0", s)


def m_sendung(k):
    s = gruppe(kreis(64, 64, 14, "#ff3b5c") + kreis(64, 64, 14, "none", 'stroke="#ffffff" stroke-width="4"'),
               f'filter="{k.schatten()}"')
    for r, a in ((26, .9), (38, .6)):
        s += strich(f"M{64 - r * .7},{64 - r * .7} A{r},{r} 0 0 0 {64 - r * .7},{64 + r * .7}", "#ffffff", 5.5, f'opacity="{a}"')
        s += strich(f"M{64 + r * .7},{64 - r * .7} A{r},{r} 0 0 1 {64 + r * .7},{64 + r * .7}", "#ffffff", 5.5, f'opacity="{a}"')
    return kachel(k, "#5d6880", "#232a3a", s)


def m_buch(k, oben="#ffc164", unten="#d9630c"):
    s = gruppe(pfad("M64,40 Q48,30 26,34 V92 Q48,88 64,98Z", "#ffffff")
               + pfad("M64,40 Q80,30 102,34 V92 Q80,88 64,98Z", "#f1f4f9"), f'filter="{k.schatten()}"')
    for i in range(4):
        s += strich(f"M34,{48 + i * 10} Q46,{45 + i * 10} 56,{50 + i * 10}", "#c9d3e1", 2.4)
        s += strich(f"M72,{50 + i * 10} Q82,{45 + i * 10} 94,{48 + i * 10}", "#c9d3e1", 2.4)
    return kachel(k, oben, unten, s)


def m_heft(k):
    s = gruppe(rr(32, 24, 64, 80, 8, k.lin([(0, "#ffffff"), (1, "#eef2f7")])), f'filter="{k.schatten()}"')
    for i in range(7):
        s += rr(27, 31 + i * 10, 12, 4, 2, "#7a8699")
    for i in range(5):
        s += rr(46, 40 + i * 11, 40, 3, 1.5, "#c5d0df")
    s += rr(46, 40, 26, 3, 1.5, "#2fb57c")
    return kachel(k, "#59d98e", "#118a52", s)


def m_handschrift(k):
    s = gruppe(papier(k, 28, 26, 64, 76, 6), f'filter="{k.schatten()}"')
    s += strich("M36,48 Q42,38 46,48 T56,48 T66,46", "#3c6cff", 3.2)
    s += strich("M36,64 Q44,56 50,64 T62,62 T76,60", "#3c6cff", 3.2)
    s += strich("M36,80 Q42,74 48,80", "#3c6cff", 3.2)
    s += gruppe(rr(-4, -4.5, 44, 9, 4.5, "#1f2633") + pfad("M40,-4.5 L50,0 L40,4.5Z", "#c9ced8"),
                f'transform="translate(64 92) rotate(-50)" filter="{k.schatten(1.5, 2, .3)}"')
    return kachel(k, "#7fb2ff", "#2f5fd0", s)


def m_muenzen(k):
    gold = k.lin([(0, "#ffe38a"), (1, "#f0a811")])
    s = ""
    for i in range(4):
        y = 84 - i * 9
        s += pfad(f"M30,{y} A20,7 0 0 0 70,{y} V{y + 6} A20,7 0 0 1 30,{y + 6}Z", "#d68d00")
        s += pfad(f"M30,{y} A20,7 0 0 1 70,{y} A20,7 0 0 1 30,{y}Z", gold)
    s += kreis(84, 54, 18, gold) + kreis(84, 54, 12, "none", 'stroke="#d68d00" stroke-width="2.5"')
    return kachel(k, "#56d68c", "#0f7d4b", gruppe(s, f'filter="{k.schatten()}"'))


def m_dokument(k, oben, unten, art):
    s = gruppe(papier(k, 30, 22, 60, 82, 6, ecke=16), f'filter="{k.schatten()}"')
    if art == "text":
        for i, w in enumerate((40, 36, 42, 30, 38, 24)):
            s += rr(38, 46 + i * 8, w, 3.4, 1.7, "#a9bcd6")
        s += rr(38, 32, 24, 6, 2, unten)
    elif art == "tabelle":
        for r in range(6):
            for c in range(3):
                f = unten if r == 0 else ("#d5f0df" if (r + c) % 2 else "#e9f7ee")
                s += rr(37 + c * 15, 40 + r * 9, 13, 7, 1.5, f)
    elif art == "folie":
        s += rr(37, 40, 44, 30, 3, k.lin([(0, oben), (1, unten)]))
        s += pfad("M41,66 L53,52 L61,60 L67,54 L77,66Z", "#ffffff", 'opacity=".85"')
        s += rr(37, 76, 34, 3.4, 1.7, "#c7d1df") + rr(37, 84, 26, 3.4, 1.7, "#c7d1df")
    elif art == "zeichnung":
        s += kreis(52, 58, 11, oben) + rr(58, 62, 22, 22, 3, unten, 'opacity=".9"')
        s += pfad("M40,92 L52,74 L64,92Z", hell(unten, -.15))
    elif art == "formel":
        s += strich("M40,48 H56 L48,60 L56,72 H40", unten, 3.6)
        s += strich("M62,58 H80 M62,66 H80", "#8392a8", 3.4)
    elif art == "datenbank":
        for i in range(3):
            y = 46 + i * 15
            s += pfad(f"M42,{y} A18,6 0 0 0 78,{y} V{y + 9} A18,6 0 0 1 42,{y + 9}Z", unten)
            s += pfad(f"M42,{y} A18,6 0 0 1 78,{y} A18,6 0 0 1 42,{y}Z", oben)
    elif art == "pdf":
        s += rr(26, 68, 44, 18, 4, k.lin([(0, "#ff6b6b"), (1, "#d62839")]))
        s += rr(31, 75, 7, 4, 1, "#ffffff") + rr(42, 75, 10, 4, 1, "#ffffff") + rr(56, 75, 9, 4, 1, "#ffffff")
        for i, w in enumerate((38, 30, 40)):
            s += rr(38, 38 + i * 8, w, 3.4, 1.7, "#c5d0df")
    elif art == "stapel":
        s = gruppe(papier(k, 40, 30, 54, 72, 6), f'filter="{k.schatten()}" transform="rotate(8 64 64)"')
        s += gruppe(papier(k, 32, 24, 56, 76, 6, ecke=14), f'filter="{k.schatten()}"')
        s += strich("M46,62 H74 M66,54 L74,62 L66,70", unten, 4.5)
    return kachel(k, oben, unten, s)


def m_scanner(k):
    s = gruppe(rr(20, 56, 88, 34, 8, k.lin([(0, "#f4f6fa"), (1, "#c9d1de")]))
               + pfad("M24,56 L34,34 H100 L104,56Z", "#ffffff", 'opacity=".95"'), f'filter="{k.schatten()}"')
    s += rr(26, 64, 76, 5, 2.5, k.lin(AURORA, x2=1, y2=0)) + rr(26, 62, 76, 9, 4, "#5ef2b0", 'opacity=".25"')
    s += kreis(96, 80, 3.5, "#33d17a")
    return kachel(k, "#8fb1d9", "#36588a", s)


def m_flieger(k, oben="#62c8ff", unten="#1677d4"):
    s = gruppe(pfad("M26,62 L102,30 L84,98 L64,78 L54,94 L52,72Z", "#ffffff")
               + pfad("M52,72 L102,30 L64,78Z", "#d6e6f7"), f'filter="{k.schatten()}"')
    return kachel(k, oben, unten, s)


def m_fehlerbericht(k):
    """Fehler melden: weißer Käfer auf Korallrot."""
    weiss = k.lin([(0, "#ffffff"), (1, "#ffe3de")])
    rot = "#d43a4a"
    beine = strich("M45,62 L33,56 M44,76 L30,76 M46,90 L35,97 M83,62 L95,56 M84,76 L98,76 M82,90 L93,97", "#ffffff", 5)
    fuehler = strich("M58,37 Q54,27 46,24 M70,37 Q74,27 82,24", "#ffffff", 4)
    koerper = pfad("M64,48 C80,48 86,62 86,76 C86,92 76,102 64,102 C52,102 42,92 42,76 C42,62 48,48 64,48Z", weiss)
    kopf = kreis(64, 42, 10, weiss)
    s = gruppe(beine + fuehler + koerper + kopf, f'filter="{k.schatten()}"')
    s += strich("M64,54 V99", rot, 3) + kreis(54, 70, 4.5, rot) + kreis(74, 70, 4.5, rot) \
        + kreis(53, 86, 3.8, rot) + kreis(75, 86, 3.8, rot)
    return kachel(k, "#ff9a7a", "#d43a4a", s)


def m_teilen(k):
    s = gruppe(rr(20, 40, 34, 52, 7, "#ffffff") + rr(74, 34, 34, 58, 7, "#ffffff"), f'filter="{k.schatten()}"')
    s += rr(24, 46, 26, 36, 3, "#d6f2ff") + rr(78, 40, 26, 42, 3, "#d6f2ff")
    s += strich("M44,62 Q64,46 84,58", "#ffffff", 5, 'stroke-dasharray="1 9"')
    s += pfad("M62,56 L74,48 L70,62Z", "#ffffff")
    return kachel(k, "#4fd8e6", "#0f8a9e", s)


def m_pfeile(k, oben="#ff7a7a", unten="#c81e3a"):
    s = gruppe(strich("M48,30 V90 M36,78 L48,92 L60,78", "#ffffff", 8)
               + strich("M80,98 V38 M68,50 L80,36 L92,50", "#ffffff", 8, 'opacity=".8"'), f'filter="{k.schatten()}"')
    return kachel(k, oben, unten, s)


def m_server(k, oben="#ff8f5a", unten="#c2410c", pfeile=True):
    s = ""
    for i in range(3):
        y = 30 + i * 22
        s += rr(26, y, 52, 18, 5, k.lin([(0, "#ffffff"), (1, "#dfe5ee")]))
        s += kreis(36, y + 9, 2.8, "#33d17a") + rr(46, y + 7.5, 24, 3, 1.5, "#b9c4d4")
    s = gruppe(s, f'filter="{k.schatten()}"')
    if pfeile:
        s += strich("M90,38 V78 M82,70 L90,79 L98,70", "#ffffff", 5.5)
    return kachel(k, oben, unten, s)


def m_blase(k, oben, unten, zwei=False):
    s = gruppe(pfad("M64,28 C86,28 102,41 102,58 C102,75 86,88 64,88 C59,88 54,87 50,86 L34,96 L38,80 "
                    "C30,74 26,66 26,58 C26,41 42,28 64,28Z", "#ffffff"), f'filter="{k.schatten()}"')
    if zwei:
        s += kreis(50, 58, 4.5, unten) + kreis(64, 58, 4.5, unten) + kreis(78, 58, 4.5, unten)
    return kachel(k, oben, unten, s)


def m_headset(k):
    s = gruppe(strich("M34,70 V60 A30,30 0 0 1 94,60 V70", "#ffffff", 7)
               + rr(26, 62, 16, 28, 7, "#ffffff") + rr(86, 62, 16, 28, 7, "#ffffff")
               + strich("M94,88 Q94,98 74,98", "#ffffff", 4) + rr(64, 93, 12, 9, 4.5, "#ffffff"), f'filter="{k.schatten()}"')
    return kachel(k, "#a8b6c9", "#4a5870", s)


def m_pinsel(k):
    s = gruppe(pfad("M26,92 C34,70 54,82 66,66 C72,58 84,58 90,64 C80,66 74,74 70,82 C62,96 40,100 26,92Z",
                    k.lin([(0, "#ff9f1c"), (.5, "#ff4d6d"), (1, "#a06bff")], x2=1, y2=0)), f'filter="{k.schatten()}"')
    s += gruppe(rr(-3.5, -30, 7, 34, 3.5, "#ffffff") + rr(-4.5, 2, 9, 8, 1.5, "#c9d0dc")
                + pfad("M-4.5,10 Q0,22 4.5,10Z", "#2b2f38"), 'transform="translate(82 58) rotate(42)"')
    return kachel(k, "#9aa5ff", "#4335cf", s)


def m_bezier(k):
    s = gruppe(strich("M30,88 C40,40 88,88 98,40", "#ffffff", 5), f'filter="{k.schatten()}"')
    s += strich("M30,88 L40,40 M98,40 L88,88", "#ffffff", 2, 'opacity=".7"')
    for x, y in ((40, 40), (88, 88)):
        s += kreis(x, y, 4.5, "#ffffff")
    for x, y in ((30, 88), (98, 40)):
        s += rr(x - 6, y - 6, 12, 12, 2.5, "#ffffff", 'stroke="#2a2f3a" stroke-width="2"')
    return kachel(k, "#5a6477", "#1f2430", s, halo=.18)


def m_blende(k):
    s = ""
    for i in range(6):
        w = i * 60
        s += pfad("M64,64 L64,30 A34,34 0 0 1 93.4,47Z", ("#ffffff", "#e6ecf4")[i % 2], f'transform="rotate({w} 64 64)"')
    s = gruppe(kreis(64, 64, 36, "#2a2f3a") + s + kreis(64, 64, 12, "#2a2f3a"), f'filter="{k.schatten()}"')
    s += kreis(60, 60, 3.5, "#ffffff", 'opacity=".6"')
    return kachel(k, "#8b95a8", "#2f3646", s)


def m_ablauf(k):
    s = gruppe(rr(44, 22, 40, 20, 6, "#ffffff") + pfad("M64,54 L82,66 L64,78 L46,66Z", "#ffffff")
               + rr(24, 88, 34, 18, 6, "#ffffff") + rr(70, 88, 34, 18, 6, "#ffffff"), f'filter="{k.schatten()}"')
    s += strich("M64,42 V54 M58,72 L41,88 M70,72 L87,88", "#ffffff", 3)
    return kachel(k, "#ff9e4a", "#de5a0a", s)


def m_layout(k):
    s = gruppe(papier(k, 30, 22, 68, 84, 5), f'filter="{k.schatten()}"')
    s += rr(38, 30, 52, 20, 3, k.lin([(0, "#8ec5ff"), (1, "#3c6cff")]))
    for c in range(2):
        for i in range(6):
            s += rr(38 + c * 28, 56 + i * 7, 24, 3.2, 1.6, "#c5d0df")
    return kachel(k, "#9fa9bb", "#46526a", s)


def m_git(k):
    s = gruppe(strich("M44,32 V96", "#ffffff", 6) + strich("M44,70 Q44,52 84,48", "#ffffff", 6)
               + kreis(44, 32, 8, "#ffffff") + kreis(44, 96, 8, "#ffffff") + kreis(84, 46, 8, "#ffffff"),
               f'filter="{k.schatten()}"')
    s += kreis(44, 32, 3.5, "#f05a28") + kreis(44, 96, 3.5, "#f05a28") + kreis(84, 46, 3.5, "#f05a28")
    return kachel(k, "#ff8a5c", "#d23d1b", s)


def m_vergleich(k):
    s = gruppe(papier(k, 22, 28, 38, 70, 5) + papier(k, 68, 28, 38, 70, 5), f'filter="{k.schatten()}"')
    for i in range(6):
        c1 = "#ff8a8a" if i == 2 else "#c5d0df"
        c2 = "#7fe3a8" if i in (2, 4) else "#c5d0df"
        s += rr(28, 38 + i * 9, 26, 4, 2, c1) + rr(74, 38 + i * 9, 26, 4, 2, c2)
    return kachel(k, "#8ec0ff", "#3462c9", s)


def m_fernwartung(k):
    schirm = k.lin([(0, "#1e3a8a"), (1, "#3b82f6")])
    s = gruppe(bildschirm(k, 22, 28, 84, 56, schirm), f'filter="{k.schatten()}"')
    s += gruppe(fenster(k, 34, 38, 40, 30, "#ffffff", "#dbe7ff", r=3, punkte=False), "")
    s += strich("M70,64 L92,42 M80,42 H92 V54", "#ffffff", 5.5)
    return kachel(k, "#63b3ff", "#1a56c4", s)


def m_stecker(k):
    s = gruppe(rr(44, 22, 40, 44, 8, "#ffffff") + rr(52, 12, 7, 14, 2, "#d0d7e2") + rr(69, 12, 7, 14, 2, "#d0d7e2")
               + strich("M64,66 V82 Q64,98 46,98 H32", "#ffffff", 7), f'filter="{k.schatten()}"')
    s += kreis(64, 44, 6, k.lin(AURORA))
    return kachel(k, "#6d7a91", "#2a3242", s)


def m_radar(k, oben="#3fd6c8", unten="#0b5f73"):
    s = gruppe(kreis(64, 64, 36, "#0c2d38") + kreis(64, 64, 24, "none", 'stroke="#5ef2b0" stroke-opacity=".35" stroke-width="2"')
               + kreis(64, 64, 12, "none", 'stroke="#5ef2b0" stroke-opacity=".35" stroke-width="2"'),
               f'filter="{k.schatten()}"')
    s += pfad("M64,64 L64,28 A36,36 0 0 1 97,50Z", k.lin([(0, "#5ef2b0", .75), (1, "#5ef2b0", 0)], x2=1, y2=1))
    s += strich("M64,64 L64,28", "#7dffcf", 3) + kreis(80, 50, 3.5, "#ffffff") + kreis(50, 78, 2.5, "#7dffcf")
    return kachel(k, oben, unten, s)


def m_container(k):
    s = ""
    for i, (x, y, c) in enumerate(((28, 62, "#7c5cff"), (64, 62, "#3c9cff"), (46, 30, "#33d17a"))):
        s += rr(x, y, 34, 30, 4, k.lin([(0, hell(c, .25)), (1, c)]))
        for j in range(4):
            s += rr(x + 5 + j * 7, y + 5, 3, 20, 1.5, "#ffffff", 'opacity=".35"')
    return kachel(k, "#8b7cf6", "#3c2a9e", gruppe(s, f'filter="{k.schatten()}"'))


def m_vm(k):
    s = gruppe(rr(34, 26, 70, 46, 7, "#dfe6f2") + rr(26, 38, 70, 46, 7, "#eef2f8"), f'filter="{k.schatten()}"')
    s += gruppe(bildschirm(k, 18, 50, 70, 44, k.lin([(0, "#1e2a44"), (1, "#30436e")]), fuss=False), f'filter="{k.schatten()}"')
    s += strich("M30,66 L36,71 L30,76 M40,77 H50", "#5ef2b0", 3)
    return kachel(k, "#7b8fb5", "#2c3c63", s)


def m_torte(k, ring=True):
    teile = ((0, 140, "#3c9cff"), (140, 230, "#a06bff"), (230, 300, "#ffc233"), (300, 360, "#33d17a"))
    s = ""
    for a0, a1, c in teile:
        r0, r1 = math.radians(a0 - 90), math.radians(a1 - 90)
        x0, y0 = 64 + 34 * math.cos(r0), 64 + 34 * math.sin(r0)
        x1, y1 = 64 + 34 * math.cos(r1), 64 + 34 * math.sin(r1)
        gross = 1 if a1 - a0 > 180 else 0
        s += pfad(f"M64,64 L{x0:.2f},{y0:.2f} A34,34 0 {gross} 1 {x1:.2f},{y1:.2f}Z", c)
    if ring:
        s += kreis(64, 64, 15, "#ffffff")
    return kachel(k, "#e0e5ee", "#7b869c", gruppe(s, f'filter="{k.schatten()}"'), halo=.15)


def m_besen(k):
    s = gruppe(rr(-3, -42, 6, 50, 3, "#c98a45") + pfad("M-14,6 H14 L20,34 H-20Z", "#ffd36b")
               + rr(-14, 4, 28, 6, 2, "#e86f5a"), f'transform="translate(58 70) rotate(28)" filter="{k.schatten()}"')
    for x, y, r in ((86, 40, 8), (96, 60, 5), (78, 26, 4)):
        s += pfad(funkel_d(x, y, r), "#ffffff")
    return kachel(k, "#4fcaa6", "#0f7a63", s)


def m_sync(k):
    s = gruppe(kreis(64, 64, 28, "none", 'stroke="#ffffff" stroke-width="4" stroke-opacity=".8"')
               + kreis(64, 36, 8, "#ffffff") + kreis(40, 78, 8, "#ffffff") + kreis(88, 78, 8, "#ffffff")
               + strich("M64,36 L64,64 L40,78 M64,64 L88,78", "#ffffff", 3.5), f'filter="{k.schatten()}"')
    s += kreis(64, 64, 5, "#ffffff")
    return kachel(k, "#45b8f5", "#0b5ea8", s)


def m_spiel(k):
    s = gruppe(pfad("M38,48 H90 Q106,48 108,70 Q110,92 96,92 Q88,92 82,80 H46 Q40,92 32,92 Q18,92 20,70 Q22,48 38,48Z", "#ffffff"),
               f'filter="{k.schatten()}"')
    s += strich("M40,62 V76 M33,69 H47", "#4b5363", 5)
    s += kreis(84, 64, 4.5, "#ff4d6d") + kreis(94, 72, 4.5, "#33d17a") + kreis(76, 72, 4.5, "#3c9cff")
    return kachel(k, "#9b7bff", "#5326c9", s)


def m_funke(k):
    s = gruppe(pfad(funkel_d(60, 62, 34), "#ffffff") + pfad(funkel_d(92, 34, 10), "#ffffff"), f'filter="{k.schatten()}"')
    return kachel(k, "#ff9a6b", "#d9532b", s)


def m_appraster(k):
    """Apps-Übersicht im Dock: Raster aus bunten Mini-Kacheln."""
    farben = (("#ff8a8a", "#e23d5a"), ("#ffd36b", "#f08a0c"), ("#7fe3a8", "#1f9d5c"),
              ("#83c5ff", "#2a6fe0"), ("#c9a6ff", "#7a3fe0"), ("#ff9ad0", "#d6337f"),
              ("#7ff0e0", "#119e8c"), ("#ffb38a", "#e0561f"), ("#a9b8ff", "#4652d6"))
    s = ""
    for i, (a, b) in enumerate(farben):
        x, y = 29 + (i % 3) * 25, 29 + (i // 3) * 25
        s += rr(x, y, 20, 20, 6, k.lin([(0, a), (1, b)])) + rr(x + 3, y + 2.5, 14, 4, 2, "#ffffff", 'opacity=".35"')
    return kachel(k, "#3a4a7a", "#141b33", gruppe(s, f'filter="{k.schatten(1.6, 2, .35)}"'), halo=.16)


def m_neuigkeiten(k):
    s = gruppe(papier(k, 30, 24, 60, 80, 7), f'filter="{k.schatten()}"')
    s += rr(38, 34, 44, 18, 4, k.lin(AURORA, x2=1, y2=0))
    for i, w in enumerate((40, 32, 42, 28)):
        s += rr(38, 60 + i * 9, w, 3.4, 1.7, "#c5d0df")
    s += gruppe(pfad(stern_d(92, 38, 17, 11, 8, -90), k.lin([(0, "#ffe27a"), (1, "#f59e0b")]))
                + pfad(funkel_d(92, 38, 7), "#ffffff"), f'filter="{k.schatten(1.6, 2, .3)}"')
    return kachel(k, "#59c9ff", "#2a5fd8", s)


def m_ordner_app(k, oben, unten):
    """Kategorie-Symbol: Raster aus Kacheln."""
    s = ""
    for i in range(9):
        x, y = 30 + (i % 3) * 24, 30 + (i // 3) * 24
        s += rr(x, y, 18, 18, 5.5, "#ffffff", f'opacity="{1 if i % 2 == 0 else .7}"')
    return kachel(k, oben, unten, gruppe(s, f'filter="{k.schatten()}"'))


def m_werkzeug(k):
    s = gruppe(pfad("M78,26 A18,18 0 0 0 62,50 L30,82 Q26,86 30,92 L36,98 Q42,102 46,98 L78,66 A18,18 0 0 0 102,50 "
                    "L90,62 L76,58 L72,44 L84,32Z", "#ffffff"), f'filter="{k.schatten()}"')
    return kachel(k, "#a5b1c4", "#4b586d", s)


def m_hilfe(k):
    s = gruppe(kreis(64, 64, 34, "#ffffff"), f'filter="{k.schatten()}"')
    s += strich("M52,54 Q52,42 64,42 Q76,42 76,53 Q76,61 64,64 V70", "#2f6be0", 7)
    s += kreis(64, 84, 4.5, "#2f6be0")
    return kachel(k, "#62b0ff", "#1f5fd6", s)


def m_kolben(k, oben="#7ce0c4", unten="#118a73"):
    s = gruppe(pfad("M54,26 H74 V50 L96,90 Q99,98 90,98 H38 Q29,98 32,90 L54,50Z", "#ffffff"), f'filter="{k.schatten()}"')
    s += pfad("M44,74 H84 L92,90 Q94,94 89,94 H39 Q34,94 36,90Z", k.lin(AURORA, x2=1, y2=0))
    s += kreis(58, 82, 3, "#ffffff") + kreis(70, 86, 2.2, "#ffffff")
    return kachel(k, oben, unten, s)


def m_hut(k):
    s = gruppe(pfad("M64,34 L108,52 L64,70 L20,52Z", "#ffffff") + pfad("M38,62 V80 Q64,94 90,80 V62 L64,72Z", "#e6ecf5")
               + strich("M100,56 V82", "#ffffff", 3) + kreis(100, 84, 4, "#ffc233"), f'filter="{k.schatten()}"')
    return kachel(k, "#7f8bff", "#3a33c4", s)


def m_aus(k, oben="#ff6b6b", unten="#c81e3a", art="aus"):
    if art == "aus":
        s = strich("M46,44 A26,26 0 1 0 82,44", "#ffffff", 8) + strich("M64,30 V62", "#ffffff", 8)
    elif art == "neustart":
        s = strich("M88,58 A24,24 0 1 1 78,42", "#ffffff", 8) + pfad("M70,30 L92,34 L84,54Z", "#ffffff")
    elif art == "mond":
        s = pfad("M74,30 A32,32 0 1 0 98,74 A26,26 0 1 1 74,30Z", "#ffffff") + pfad(funkel_d(88, 40, 7), "#ffffff")
    else:  # benutzer wechseln
        s = kreis(54, 48, 13, "#ffffff") + pfad("M30,96 Q30,68 54,68 Q78,68 78,96Z", "#ffffff")
        s += strich("M84,46 H102 M96,40 L102,46 L96,52 M102,66 H84 M90,60 L84,66 L90,72", "#ffffff", 4.5)
    return kachel(k, oben, unten, gruppe(s, f'filter="{k.schatten()}"'))


def m_schloss_bild(k):
    return m_schloss(k, "#6f86b8", "#26355c")


def m_wetter(k):
    s = gruppe(kreis(52, 50, 18, k.rad([(0, "#fff4a8"), (1, "#ffc233")])), f'filter="{k.schatten()}"')
    s += gruppe(pfad("M42,92 Q28,92 28,80 Q28,68 42,68 Q46,54 62,54 Q78,54 82,68 Q98,66 100,80 Q100,92 86,92Z", "#ffffff"),
                f'filter="{k.schatten()}"')
    return kachel(k, "#5cc8ff", "#1f6fe0", s)


def m_uhr(k):
    s = gruppe(kreis(64, 64, 34, "#ffffff"), f'filter="{k.schatten()}"')
    for i in range(12):
        a = math.radians(i * 30)
        l = 6 if i % 3 == 0 else 3
        s += strich(f"M{64 + 28 * math.sin(a):.1f},{64 - 28 * math.cos(a):.1f} L{64 + (28 - l) * math.sin(a):.1f},{64 - (28 - l) * math.cos(a):.1f}",
                    "#5b6b85", 2.6)
    s += strich("M64,64 V44", "#2a3242", 4.5) + strich("M64,64 L78,72", "#2a3242", 4.5) + kreis(64, 64, 3.5, "#ff3b5c")
    return kachel(k, "#8a96ab", "#38425a", s)


def m_schrift(k):
    s = gruppe(pfad("M38,96 L58,32 H70 L90,96 H78 L73,80 H55 L50,96Z M58,70 H70 L64,48Z", "#ffffff", 'fill-rule="evenodd"'),
               f'filter="{k.schatten()}"')
    return kachel(k, "#ffb06b", "#d9531a", s)


def m_sprache(k):
    s = gruppe(pfad("M26,38 Q26,30 34,30 H74 Q82,30 82,38 V62 Q82,70 74,70 H50 L38,80 V70 H34 Q26,70 26,62Z", "#ffffff")
               + pfad("M58,58 Q58,52 64,52 H96 Q102,52 102,58 V82 Q102,88 96,88 H92 V98 L80,88 H64 Q58,88 58,82Z", "#e2ebf8"),
               f'filter="{k.schatten()}"')
    s += strich("M40,42 H68 M54,42 V38 M46,48 Q54,62 66,62 M62,48 Q56,58 44,62", "#2f6be0", 3)
    s += strich("M70,80 L80,60 L90,80 M73,74 H87", "#2f6be0", 3)
    return kachel(k, "#62b0ff", "#1f5fd6", s)


def m_benutzer(k):
    s = gruppe(kreis(76, 46, 11, "#e2ebf8") + pfad("M56,92 Q56,64 76,64 Q96,64 96,92Z", "#e2ebf8")
               + kreis(54, 52, 13, "#ffffff") + pfad("M30,100 Q30,70 54,70 Q78,70 78,100Z", "#ffffff"),
               f'filter="{k.schatten()}"')
    return kachel(k, "#9a8cff", "#4b35c9", s)


def m_drucker(k):
    s = gruppe(papier(k, 40, 22, 48, 30, 3) + rr(22, 46, 84, 36, 9, k.lin([(0, "#f4f6fa"), (1, "#c9d1de")]))
               + papier(k, 38, 72, 52, 30, 3), f'filter="{k.schatten()}"')
    s += rr(30, 56, 10, 4, 2, "#33d17a") + rr(46, 82, 36, 3, 1.5, "#c5d0df") + rr(46, 90, 26, 3, 1.5, "#c5d0df")
    return kachel(k, "#9ba7bb", "#44506a", s)


def m_nordlicht(k):
    """Das Nordlicht-Logo: Nachthimmel, Polarlicht-Band als „N“, Leuchtsignal-Stern."""
    nacht = k.lin([(0, "#16244f"), (1, "#0a0f24")])
    band = k.lin([(0, "#5ef2b0"), (.55, "#3cc8f0"), (1, "#a07bff")], x1=0, y1=1, x2=1, y2=0)
    glut = k.unschaerfe(5)
    s = pfad("M38,92 V40 L90,88 V36", "none", f'stroke="{band}" stroke-width="15" stroke-linecap="round" '
             f'stroke-linejoin="round" opacity=".55" filter="{glut}"')
    s += strich("M38,92 V40 L90,88 V36", band, 12)
    s += strich("M38,92 V40 L90,88 V36", "#ffffff", 2.2, 'opacity=".35" transform="translate(-1.5 -1.5)"')
    s += pfad(funkel_d(96, 30, 8), "#ffffff")
    for x, y, r in ((24, 30, 1.3), (60, 26, 1.1), (102, 62, 1.2), (30, 66, 1)):
        s += kreis(x, y, r, "#ffffff", 'opacity=".8"')
    return kachel(k, "#1b2b5e", "#070b1c", s, halo=.12)


# ======================================================== Zuordnungen ===
# (Motiv-Funktion, [Icon-Namen]) – Motiv kann ein lambda mit Parametern sein.
P = lambda f, *a, **kw: (lambda k: f(k, *a, **kw))  # noqa: E731

APPS = [
    # Nordlicht
    (m_nordlicht,              ["nordlicht", "nordlicht-willkommen", "nordlicht-logo", "distributor-logo", "start-here",
                                "debian-logo", "xfce4-whiskermenu", "org.xfce.panel.whiskermenu", "org.xfce.panel.applicationsmenu"]),
    (m_kompass,                ["nordlicht-einrichtung"]),
    (m_fehlerbericht,          ["nordlicht-fehler-melden", "tools-report-bug", "bug-buddy"]),
    (m_lotse,                  ["nordlicht-lotse"]),
    (m_kontor,                 ["nordlicht-kontor", "system-software-install", "org.gnome.Software", "gnome-software", "software-store"]),
    (m_aktualisieren,          ["nordlicht-aktualisieren", "system-software-update", "software-update-available", "update-manager"]),
    (m_palette,                ["nordlicht-looks", "preferences-desktop-theme", "org.xfce.settings.appearance", "preferences-desktop-color"]),
    (m_anzeige,                ["nordlicht-anzeige", "preferences-desktop-display", "org.xfce.settings.display", "display"]),
    (P(m_wlan, chip=True),     ["nordlicht-wlan", "nordlicht-t2-firmware"]),
    (P(m_wlan, "#86e8b0", "#12855a"), ["nordlicht-heimnetz"]),
    (m_wlan,                   ["preferences-system-network", "nm-device-wireless", "network-manager", "nm-connection-editor",
                                "preferences-system-network-proxy"]),
    (P(m_usb, abzeichen="haken"), ["nordlicht-persistenz"]),
    (m_usb,                    ["org.xfce.volman", "usb-creator", "mintstick"]),
    (P(m_laufwerk, "#8b93ff", "#3d32c4", pfeil=True), ["nordlicht-installieren", "system-installer", "calamares"]),
    (m_widgets,                ["nordlicht-widgets"]),
    (m_appraster,              ["nordlicht-apps", "view-app-grid"]),
    (m_neuigkeiten,            ["nordlicht-neuigkeiten"]),
    (m_wetter,                 ["gnome-weather", "org.gnome.Weather", "weather"]),
    (P(m_schild, zeichen="haken"), ["nordlicht-sicherheit", "preferences-system-privacy", "security-high"]),
    # Dateien, Terminal, Editor
    (m_dateien,                ["org.xfce.filemanager", "org.xfce.thunar", "thunar", "system-file-manager", "file-manager", "Thunar",
                                "org.gnome.Nautilus", "nemo"]),
    (m_terminal,               ["org.xfce.terminal", "org.xfce.terminalemulator", "org.xfce.terminal-settings", "utilities-terminal",
                                "terminal", "xfce4-terminal", "org.gnome.Terminal", "xterm", "kitty", "alacritty", "Alacritty"]),
    (m_editor,                 ["org.xfce.mousepad", "mousepad", "accessories-text-editor", "text-editor", "org.gnome.TextEditor",
                                "gedit", "org.gnome.gedit"]),
    (P(m_code, "#4fd18b", "#137a48", "</>"), ["gvim", "vim", "nvim"]),
    (m_lupe,                   ["org.xfce.appfinder", "xfce4-appfinder", "system-search", "catfish"]),
    (m_archiv,                 ["xarchiver", "file-roller", "org.gnome.FileRoller", "ark", "engrampa", "archive-manager"]),
    # Internet & Kommunikation
    (m_browser,                ["org.xfce.webbrowser", "web-browser", "firefox-esr", "firefox", "org.mozilla.firefox",
                                "internet-web-browser"]),
    (P(m_browser, "#4fd6c6", "#0b6e8c"), ["chromium", "chromium-browser", "org.chromium.Chromium", "google-chrome", "brave-browser"]),
    (m_post,                   ["org.xfce.mailreader", "mail-client", "thunderbird", "org.mozilla.Thunderbird", "internet-mail",
                                "evolution", "geary", "org.gnome.Geary"]),
    (m_pfeile,                 ["transmission", "transmission-gtk", "com.transmissionbt.Transmission", "transmission-qt", "qbittorrent"]),
    (m_server,                 ["filezilla", "org.filezillaproject.Filezilla"]),
    (m_teilen,                 ["org.localsend.localsend_app", "localsend", "localsend_app"]),
    (m_sync,                   ["syncthing", "syncthing-gtk", "com.github.zocker_160.SyncThingy"]),
    (m_fernwartung,            ["org.remmina.Remmina", "remmina", "org.gnome.Connections", "vinagre"]),
    (P(m_blase, "#5b8cff", "#2546c8"), ["org.signal.Signal", "signal-desktop", "signal"]),
    (P(m_blase, "#3fe0a6", "#0c8a6c", zwei=True), ["im.riot.Riot", "element-desktop", "element", "io.element.Element"]),
    (P(m_flieger, "#62c8ff", "#1677d4"), ["org.telegram.desktop", "telegram", "telegram-desktop"]),
    (m_headset,                ["info.mumble.Mumble", "mumble", "discord", "com.discordapp.Discord"]),
    # Büro
    (P(m_dokument, "#8ec5ff", "#2f6be0", "stapel"), ["libreoffice-startcenter", "libreoffice-main", "org.libreoffice.LibreOffice"]),
    (P(m_dokument, "#7db8ff", "#1d5fd6", "text"), ["libreoffice-writer", "org.libreoffice.LibreOffice.writer", "abiword"]),
    (P(m_dokument, "#6fe39d", "#0f8a4c", "tabelle"), ["libreoffice-calc", "org.libreoffice.LibreOffice.calc", "gnumeric"]),
    (P(m_dokument, "#ffab6b", "#d9480f", "folie"), ["libreoffice-impress", "org.libreoffice.LibreOffice.impress"]),
    (P(m_dokument, "#ffd75e", "#d99000", "zeichnung"), ["libreoffice-draw", "org.libreoffice.LibreOffice.draw"]),
    (P(m_dokument, "#b3bdcc", "#4f5b70", "formel"), ["libreoffice-math", "org.libreoffice.LibreOffice.math"]),
    (P(m_dokument, "#cda0ff", "#7a2fd6", "datenbank"), ["libreoffice-base", "org.libreoffice.LibreOffice.base"]),
    (P(m_dokument, "#ff8f8f", "#d0283e", "pdf"), ["atril", "evince", "org.gnome.Evince", "org.gnome.Papers", "okular", "qpdfview"]),
    (P(m_dokument, "#ffa3a3", "#d0283e", "stapel"), ["com.github.jeromerobert.pdfarranger", "pdfarranger"]),
    (m_scanner,                ["simple-scan", "org.gnome.SimpleScan", "xsane"]),
    (m_rechner,                ["galculator", "accessories-calculator", "org.gnome.Calculator", "gnome-calculator", "qalculate"]),
    (m_handschrift,            ["com.github.xournalpp.xournalpp", "xournalpp", "xournal"]),
    (m_muenzen,                ["gnucash", "gnucash-icon", "org.gnucash.GnuCash", "homebank"]),
    (m_heft,                   ["zim", "org.zim_wiki.Zim", "joplin", "obsidian", "md.obsidian.Obsidian"]),
    (m_buch,                   ["com.github.johnfactotum.Foliate", "foliate", "calibre-gui", "calibre"]),
    (m_hilfe,                  ["help-browser", "system-help", "yelp", "org.gnome.Yelp", "help-contents"]),
    (m_kalender,               ["org.gnome.Calendar", "office-calendar", "x-office-calendar-app"]),
    # Medien
    (m_film,                   ["vlc", "org.videolan.VLC", "mpv", "io.mpv.Mpv", "parole", "org.xfce.Parole", "totem", "org.gnome.Totem",
                                "celluloid", "multimedia-video-player"]),
    (m_noten,                  ["audacious", "org.gnome.Rhythmbox3", "rhythmbox", "lollypop", "multimedia-audio-player", "org.gnome.Music", "elisa"]),
    (m_welle,                  ["audacity", "org.audacityteam.Audacity", "org.gnome.SoundRecorder"]),
    (P(m_film, "#6fd6ff", "#1673c9", "wandeln"), ["fr.handbrake.ghb", "handbrake", "ghb", "kdenlive", "org.kde.kdenlive", "shotcut"]),
    (m_sendung,                ["com.obsproject.Studio", "obs", "obs-studio"]),
    (m_lautstaerke,            ["multimedia-volume-control", "org.pulseaudio.pavucontrol", "pavucontrol", "xfce4-pulseaudio-plugin",
                                "preferences-desktop-sound", "audio-volume-control"]),
    (m_bild,                   ["org.xfce.ristretto", "ristretto", "image-viewer", "eog", "org.gnome.eog", "shotwell", "org.gnome.Loupe"]),
    (P(m_bild, "#ffc46b", "#e07a0c"), ["gthumb", "org.gnome.gThumb"]),
    # Grafik
    (m_bildschirmfoto,         ["nordlicht-foto", "org.xfce.screenshooter", "applets-screenshooter", "xfce4-screenshooter", "org.gnome.Screenshot",
                                "flameshot", "org.flameshot.Flameshot"]),
    (m_pinsel,                 ["gimp", "org.gimp.GIMP", "pinta", "com.github.PintaProject.Pinta", "krita", "org.kde.krita", "mypaint"]),
    (m_bezier,                 ["inkscape", "org.inkscape.Inkscape"]),
    (m_blende,                 ["darktable", "org.darktable.darktable", "rawtherapee", "com.rawtherapee.RawTherapee", "camera-photo-app"]),
    (m_ablauf,                 ["com.jgraph.drawio.desktop", "drawio", "draw.io"]),
    (m_layout,                 ["scribus", "net.scribus.Scribus"]),
    # Entwicklung
    (m_code,                   ["com.vscodium.codium", "vscodium", "codium", "code", "com.visualstudio.code"]),
    (P(m_code, "#ffb35c", "#d0610c", "</>"), ["geany", "org.geany.Geany", "kate", "org.kde.kate"]),
    (m_git,                    ["git-gui", "gitk", "git-cola", "github-desktop"]),
    (m_vergleich,              ["org.gnome.Meld", "meld"]),
    (m_stecker,                ["putty", "pterm", "gtkterm"]),
    (m_radar,                  ["org.wireshark.Wireshark", "wireshark", "wireshark-gtk", "zenmap", "nmap"]),
    (m_container,              ["podman-desktop", "io.podman_desktop.PodmanDesktop"]),
    (m_vm,                     ["virt-manager", "org.virt_manager.virt-manager", "gnome-boxes", "org.gnome.Boxes", "virtualbox"]),
    # System & Werkzeuge
    (m_einstellungen,          ["org.xfce.settings.manager", "preferences-system", "preferences-desktop", "xfce4-settings-manager",
                                "systemsettings", "org.gnome.Settings", "gnome-control-center"]),
    (m_monitor,                ["org.xfce.taskmanager", "utilities-system-monitor", "xfce4-taskmanager", "htop", "btop",
                                "gnome-system-monitor", "org.gnome.SystemMonitor"]),
    (m_tastatur,               ["org.xfce.settings.keyboard", "preferences-desktop-keyboard", "input-keyboard-settings",
                                "preferences-desktop-keyboard-shortcuts"]),
    (m_maus,                   ["org.xfce.settings.mouse", "preferences-desktop-peripherals", "input-mouse-settings", "preferences-desktop-mouse"]),
    (m_person,                 ["org.xfce.settings.accessibility", "preferences-desktop-accessibility", "accessibility"]),
    (m_farbrad,                ["org.xfce.settings.color", "preferences-color", "colord"]),
    (m_standard_apps,          ["org.xfce.settings.default-applications", "preferences-desktop-default-applications"]),
    (m_regler,                 ["org.xfce.settings.editor", "dconf-editor", "ca.desrt.dconf-editor", "preferences-system-details"]),
    (m_sitzung,                ["org.xfce.session", "xfce4-session", "xfsm-logout", "system-log-out", "preferences-system-session"]),
    (m_batterie,               ["org.xfce.powermanager", "xfce4-power-manager-settings", "preferences-system-power", "gnome-power-manager"]),
    (m_glocke,                 ["org.xfce.notification", "xfce4-notifyd", "preferences-desktop-notification", "notification-center"]),
    (m_leiste,                 ["org.xfce.panel", "xfce4-panel", "preferences-desktop-panel"]),
    (m_dock,                   ["plank", "net.launchpad.plank"]),
    (m_fenster,                ["org.xfce.xfwm4", "xfwm4", "preferences-system-windows"]),
    (P(m_fenster, tweaks=True), ["org.xfce.xfwm4-tweaks"]),
    (m_arbeitsflaechen,        ["org.xfce.workspaces", "preferences-desktop-workspaces"]),
    (P(m_bild, "#6f86b8", "#26355c", nacht=True), ["org.xfce.xfdesktop", "preferences-desktop-wallpaper", "xfdesktop"]),
    (m_uhr,                    ["org.xfce.panel.clock", "preferences-system-time", "org.gnome.clocks", "time-admin"]),
    (m_schrift,                ["preferences-desktop-font", "font-manager", "org.gnome.font-viewer"]),
    (m_sprache,                ["preferences-desktop-locale", "preferences-desktop-language", "language-selector"]),
    (m_benutzer,               ["preferences-desktop-user", "system-users", "users", "user-admin", "preferences-system-users"]),
    (m_bluetooth,              ["blueman", "preferences-system-bluetooth", "bluetooth-settings", "blueman-manager"]),
    (P(m_bluetooth, chip=True), ["blueman-device", "blueman-adapter"]),
    (P(m_laufwerk, segmente=True), ["gparted", "partitionmanager", "org.kde.partitionmanager"]),
    (m_torte,                  ["org.gnome.baobab", "baobab", "filelight", "qdirstat"]),
    (m_laufwerk,               ["org.gnome.DiskUtility", "gnome-disks", "disks", "drive-manager"]),
    (m_besen,                  ["bleachbit", "org.bleachbit.BleachBit", "stacer"]),
    (P(m_schild, "#ff9a6b", "#c2410c", zeichen="mauer"), ["gufw", "firewall-config", "preferences-system-firewall"]),
    (m_schluessel,             ["keepassxc", "org.keepassxc.KeePassXC", "bitwarden", "com.bitwarden.desktop"]),
    (m_schloss,                ["seahorse", "org.gnome.seahorse.Application", "gnome-keyring", "password-manager"]),
    (m_schloss_bild,           ["system-lock-screen", "xfce4-lockscreen", "light-locker-settings", "preferences-desktop-screensaver"]),
    (m_formen,                 ["yad", "yad-icon-browser"]),
    (m_drucker,                ["system-config-printer", "preferences-desktop-printer"]),
    (P(m_aus, art="aus"),      ["system-shutdown", "xfsm-shutdown", "gnome-shutdown"]),
    (P(m_aus, "#ffb35c", "#d9620c", art="neustart"), ["system-reboot", "xfsm-reboot"]),
    (P(m_aus, "#7f8bff", "#3a33c4", art="mond"), ["system-suspend", "xfsm-suspend", "system-hibernate", "xfsm-hibernate"]),
    (P(m_aus, "#5ccfff", "#1f6fe0", art="benutzer"), ["system-switch-user", "xfsm-switch-user"]),
    # Spiele & KI
    (m_spiel,                  ["supertuxkart", "net.supertuxkart.SuperTuxKart"]),
    (m_funke,                  ["claude", "claude-desktop", "com.anthropic.claude", "com.anthropic.Claude", "claude-code"]),
]

KATEGORIEN = [
    (P(m_ordner_app, "#8a7dff", "#3423c9"), ["applications-internet"]),
    (P(m_ordner_app, "#7db8ff", "#1d5fd6"), ["applications-office"]),
    (P(m_ordner_app, "#ff8ab3", "#e0326f"), ["applications-multimedia"]),
    (P(m_ordner_app, "#ffd97a", "#f2771f"), ["applications-graphics"]),
    (P(m_ordner_app, "#4db6ff", "#1650c4"), ["applications-development"]),
    (P(m_ordner_app, "#b4bccb", "#566173"), ["applications-system"]),
    (P(m_ordner_app, "#a5b1c4", "#4b586d"), ["applications-utilities", "applications-accessories", "preferences-other"]),
    (P(m_ordner_app, "#c3cbd8", "#5f6b80"), ["applications-other"]),
    (P(m_ordner_app, "#9b7bff", "#5326c9"), ["applications-games", "applications-game"]),
    (m_kolben,                 ["applications-science"]),
    (m_hut,                    ["applications-education"]),
    (m_einstellungen,          ["preferences-desktop-category"]),
]


# ============================================== Ordner, Geräte, Dateien ===
def emblem(art, f):
    """Einfache Ordner-Embleme (eigene Formen), zentriert um 64,76."""
    if art == "haus":
        return pfad("M64,62 L80,75 V90 H70 V81 H58 V90 H48 V75Z", f)
    if art == "pfeil":
        return strich("M64,62 V86 M54,77 L64,87 L74,77", f, 6)
    if art == "note":
        return pfad("M58,64 L78,60 V84 A6,5 0 1 1 74,79.5 V68 L62,70.5 V88 A6,5 0 1 1 58,83.5Z", f)
    if art == "bild":
        return (rr(48, 64, 32, 24, 4, "none", f'stroke="{f}" stroke-width="3.5"')
                + pfad("M51,85 L60,74 L66,80 L70,76 L77,85Z", f) + kreis(72, 70, 3, f))
    if art == "film":
        return rr(48, 64, 32, 24, 4, f) + pfad("M60,70 L70,76 L60,82Z", "#ffffff", 'opacity=".9"')
    if art == "schirm":
        return rr(48, 62, 32, 21, 3.5, "none", f'stroke="{f}" stroke-width="3.5"') + rr(57, 86, 14, 3.5, 1.75, f)
    if art == "vorlage":
        return (rr(50, 62, 28, 28, 3.5, "none", f'stroke="{f}" stroke-width="3.2" stroke-dasharray="5 3.5"')
                + rr(56, 70, 16, 3.2, 1.6, f) + rr(56, 77, 10, 3.2, 1.6, f))
    if art == "teilen":
        return (kreis(54, 76, 5, f) + kreis(74, 66, 5, f) + kreis(74, 86, 5, f)
                + strich("M54,76 L74,66 M54,76 L74,86", f, 3))
    if art == "wolke":
        return pfad("M52,88 Q44,88 44,80 Q44,72 52,72 Q55,63 64,63 Q74,63 76,72 Q84,72 84,80 Q84,88 76,88Z", f)
    if art == "code":
        return strich("M56,68 L48,76 L56,84 M72,68 L80,76 L72,84", f, 4.5)
    if art == "dokument":
        return (rr(52, 62, 24, 28, 3.5, "none", f'stroke="{f}" stroke-width="3.2"')
                + rr(57, 69, 14, 3, 1.5, f) + rr(57, 75, 14, 3, 1.5, f) + rr(57, 81, 9, 3, 1.5, f))
    return ""


def ordner(k, akzent, art=None, leucht=None):
    leucht = leucht or hell(akzent, .3)
    a, b = hell(leucht, .38), hell(leucht, -.04)
    hinten = k.lin([(0, hell(mische(akzent, leucht, .5), .05)), (1, mische(akzent, leucht, .25))])
    vorne = k.lin([(0, a), (1, b)])
    licht = k.lin([(0, "#ffffff", .7), (1, "#ffffff", 0)])
    blur = k.unschaerfe(3)
    s = pfad("M14,36 Q14,26 24,26 H50 Q55,26 58,30 L62,35 H104 Q114,35 114,45 V96 Q114,104 106,104 H22 Q14,104 14,96Z",
             hell(akzent, -.3), f'opacity=".4" transform="translate(0 4)" filter="{blur}"')
    s += pfad("M14,36 Q14,26 24,26 H50 Q55,26 58,30 L62,35 H104 Q114,35 114,45 V96 Q114,104 106,104 H22 Q14,104 14,96Z", hinten)
    s += rr(20, 40, 88, 30, 4, "#ffffff", 'opacity=".92"')
    s += pfad("M12,54 Q12,47 19,47 H109 Q116,47 116,54 L113,96 Q112.5,104 105,104 H23 Q15.5,104 15,96Z", vorne)
    s += pfad("M13,54 Q13,48 19,48 H109 Q115,48 115,54", "none", f'stroke="{licht}" stroke-width="2"')
    if art:
        s += gruppe(emblem(art, hell(akzent, -.15)), 'opacity=".6"')
    return k.svg(s)


def papierkorb(k, voll=False):
    glas = k.lin([(0, "#f4f7fb"), (1, "#cfd8e5")])
    s = pfad("M30,40 H98 L92,104 Q91,110 85,110 H43 Q37,110 36,104Z", glas)
    s += rr(24, 30, 80, 12, 6, "#e2e8f1") + rr(52, 22, 24, 10, 4, "#cbd4e1")
    for x in (50, 64, 78):
        s += strich(f"M{x},52 V98", "#b6c1d2", 3)
    if voll:
        s += pfad("M36,40 Q40,22 56,30 Q64,16 76,28 Q90,22 94,40Z", "#ffffff", 'stroke="#c3cdda" stroke-width="2"')
        s += rr(44, 26, 22, 14, 2, "#9cc8ff", 'transform="rotate(-14 55 33)"')
    return k.svg(gruppe(s, f'filter="{k.schatten(2.4, 3, .28)}"'))


def geraet(k, art):
    metall = k.lin([(0, "#f6f8fb"), (1, "#c5cedb")])
    if art == "platte":
        s = rr(14, 40, 100, 48, 10, metall) + rr(22, 70, 60, 7, 3.5, "#aab5c6")
        s += kreis(100, 73, 4.5, "#33d17a") + kreis(100, 73, 8, "#33d17a", 'opacity=".25"')
    elif art == "usb":
        s = rr(52, 14, 24, 26, 3, "#c8d0dc") + rr(57, 20, 5, 5, 1, "#7d8898") + rr(66, 20, 5, 5, 1, "#7d8898")
        s += rr(40, 36, 48, 80, 11, k.lin([(0, "#ffffff"), (1, "#d7dee8")], x2=1, y2=0))
        s += kreis(64, 96, 7, k.lin(AURORA))
    elif art == "disc":
        s = kreis(64, 64, 50, k.lin([(0, "#f3f6fb"), (.5, "#d7e6ff"), (1, "#f5d9ff")], x2=1, y2=1))
        s += kreis(64, 64, 50, "none", 'stroke="#b9c4d4" stroke-width="2"')
        s += kreis(64, 64, 16, "#ffffff", 'stroke="#b9c4d4" stroke-width="2"') + kreis(64, 64, 6, "#b9c4d4")
        s += pfad("M64,14 A50,50 0 0 1 108,40 L78,56 A16,16 0 0 0 64,48Z", "#ffffff", 'opacity=".55"')
    elif art == "laptop":
        s = rr(24, 26, 80, 54, 6, "#1d2330") + rr(29, 31, 70, 44, 3, k.lin([(0, "#16244f"), (1, "#2a1f6b")]))
        s += pfad("M33,60 Q50,46 66,56 Q82,64 95,52 V60 Q82,72 66,64 Q50,56 33,68Z", k.lin(AURORA, x2=1, y2=0), 'opacity=".8"')
        s += pfad("M10,84 H118 L112,94 Q110,98 104,98 H24 Q18,98 16,94Z", metall) + rr(52, 84, 24, 4, 2, "#aeb8c8")
    elif art == "netz":
        s = ""
        for i in range(3):
            y = 22 + i * 30
            s += rr(24, y, 80, 24, 6, metall) + kreis(36, y + 12, 3.5, "#33d17a") + rr(50, y + 10, 40, 4, 2, "#aab5c6")
    elif art == "drucker":
        s = rr(34, 16, 60, 34, 3, "#ffffff", 'stroke="#d5dce7" stroke-width="1.5"')
        s += rr(14, 42, 100, 44, 10, metall) + rr(30, 76, 68, 36, 3, "#ffffff", 'stroke="#d5dce7" stroke-width="1.5"')
        s += rr(24, 54, 12, 5, 2.5, "#33d17a")
    elif art == "telefon":
        s = rr(38, 12, 52, 104, 12, "#1d2330") + rr(43, 20, 42, 84, 4, k.lin([(0, "#3cc8f0"), (1, "#a07bff")]))
        s += rr(56, 108, 16, 3, 1.5, "#8792a6")
    else:  # kamera
        s = rr(14, 36, 100, 66, 12, "#2a2f3a") + rr(40, 26, 30, 16, 5, "#2a2f3a")
        s += kreis(64, 69, 24, "#ffffff") + kreis(64, 69, 17, k.rad([(0, "#7fd0ff"), (1, "#1b3d7a")], cx=.35, cy=.35, r=.8))
        s += kreis(98, 50, 4, "#ffc233")
    return k.svg(gruppe(s, f'filter="{k.schatten(2.4, 3, .28)}"'))


def blatt(k, farbe, art):
    s = gruppe(papier(k, 26, 10, 76, 108, 8, ecke=24), f'filter="{k.schatten(2.4, 3, .25)}"')
    o, u = hell(farbe, .25), farbe
    s += rr(36, 62, 56, 42, 9, k.lin([(0, o), (1, u)]))
    w = "#ffffff"
    sym = {
        "text": rr(46, 72, 36, 4, 2, w) + rr(46, 80, 30, 4, 2, w) + rr(46, 88, 34, 4, 2, w),
        "pdf": rr(46, 74, 9, 16, 2, w) + rr(59, 74, 10, 16, 2, w) + rr(73, 74, 9, 16, 2, w),
        "bild": pfad("M44,98 L58,78 L66,88 L72,82 L84,98Z", w) + kreis(76, 74, 4, w),
        "audio": pfad("M58,72 L78,68 V90 A5,4.5 0 1 1 74,86 V76 L62,78.5 V94 A5,4.5 0 1 1 58,90Z", w),
        "video": pfad("M58,72 L76,83 L58,94Z", w),
        "archiv": rr(60, 66, 8, 6, 1.5, w) + rr(60, 75, 8, 6, 1.5, w) + rr(60, 84, 8, 6, 1.5, w) + rr(58, 93, 12, 7, 2, w),
        "paket": pfad("M64,68 L82,76 V92 L64,100 L46,92 V76Z", w) + strich("M46,76 L64,84 L82,76 M64,84 V100", u, 2.4),
        "skript": strich("M48,74 L56,82 L48,90 M60,92 H78", w, 4.5),
        "code": strich("M54,72 L46,82 L54,92 M74,72 L82,82 L74,92", w, 4.5),
        "daten": strich("M54,72 Q48,72 48,78 V80 Q48,83 45,83 Q48,83 48,86 V88 Q48,93 54,93 "
                        "M74,72 Q80,72 80,78 V80 Q80,83 83,83 Q80,83 80,86 V88 Q80,93 74,93", w, 3.6),
        "md": strich("M44,94 V72 L54,84 L64,72 V94 M76,72 V92 M70,86 L76,93 L82,86", w, 4),
        "tabelle": "".join(rr(44 + c * 14, 70 + r * 9, 12, 7, 1.5, w, f'opacity="{1 if r else .7}"') for r in range(3) for c in range(3)),
        "folie": rr(46, 70, 36, 22, 3, w) + pfad("M50,88 L58,78 L64,84 L68,80 L78,88Z", u),
        "kalender": rr(48, 68, 32, 28, 4, w) + rr(48, 68, 32, 8, 2, hell(u, -.2)) + rr(56, 82, 8, 8, 2, u),
        "kontakt": kreis(64, 76, 6, w) + pfad("M52,98 Q52,86 64,86 Q76,86 76,98Z", w),
        "schrift": pfad("M50,98 L60,70 H68 L78,98 H71 L68.5,90 H59.5 L57,98Z M61.5,84 H66.5 L64,76Z", w, 'fill-rule="evenodd"'),
        "disc": kreis(64, 83, 14, w) + kreis(64, 83, 4, u),
    }[art]
    return k.svg(s + sym)


ORDNER = [
    (None,       ["folder", "inode-directory", "folder-open", "folder-new", "folder-saved-search", "folder-drag-accept"]),
    ("haus",     ["user-home", "folder-home"]),
    ("dokument", ["folder-documents", "folder-document"]),
    ("pfeil",    ["folder-download", "folder-downloads"]),
    ("note",     ["folder-music"]),
    ("bild",     ["folder-pictures", "folder-images", "folder-image"]),
    ("film",     ["folder-videos", "folder-video"]),
    ("schirm",   ["folder-desktop", "user-desktop", "desktop"]),
    ("vorlage",  ["folder-templates", "folder-template"]),
    ("teilen",   ["folder-publicshare", "folder-public"]),
    ("wolke",    ["folder-remote", "folder-network", "folder-cloud", "network-workgroup"]),
    ("code",     ["folder-git", "folder-development", "folder-projects"]),
]

GERAETE = [
    ("platte",   ["drive-harddisk", "drive-harddisk-solidstate", "drive-harddisk-system", "drive-multidisk", "harddrive"]),
    ("usb",      ["drive-removable-media", "drive-removable-media-usb", "media-removable", "drive-removable-media-usb-pendrive", "media-flash"]),
    ("disc",     ["drive-optical", "media-optical", "media-optical-cd", "media-optical-dvd"]),
    ("laptop",   ["computer", "computer-laptop", "user-desktop-computer"]),
    ("netz",     ["network-server", "network-workgroup-server", "network-wired"]),
    ("drucker",  ["printer", "printer-network"]),
    ("telefon",  ["phone", "smartphone", "multimedia-player"]),
    ("kamera",   ["camera-photo", "camera-web", "camera"]),
]

DATEIEN = [
    ("#8a96ab", "text",     ["text-x-generic", "text-plain", "text-x-generic-template", "unknown", "application-octet-stream",
                             "text-x-readme", "text-x-log"]),
    ("#e23d4a", "pdf",      ["application-pdf", "application-x-pdf"]),
    ("#ef4f86", "bild",     ["image-x-generic", "image-png", "image-jpeg", "image-gif", "image-webp", "image-svg+xml", "image-bmp", "image-tiff"]),
    ("#e0326f", "audio",    ["audio-x-generic", "audio-mpeg", "audio-x-wav", "audio-flac", "audio-ogg", "audio-x-vorbis+ogg"]),
    ("#e8601a", "video",    ["video-x-generic", "video-mp4", "video-x-matroska", "video-webm", "video-quicktime"]),
    ("#c9761c", "archiv",   ["package-x-generic", "application-x-archive", "application-zip", "application-x-compressed-tar",
                             "application-x-tar", "application-gzip", "application-x-7z-compressed", "application-x-rar",
                             "application-x-xz-compressed-tar", "application-x-bzip-compressed-tar", "application-zstd"]),
    ("#d6194b", "paket",    ["application-vnd.debian.binary-package", "application-x-deb", "application-x-rpm",
                             "application-vnd.flatpak.ref", "application-x-executable", "application-x-sharedlib"]),
    ("#2a3242", "skript",   ["text-x-script", "application-x-shellscript", "text-x-python", "text-x-python3", "application-x-perl",
                             "text-x-csrc", "text-x-c++src", "text-x-chdr", "text-x-java", "text-rust", "text-x-go",
                             "application-javascript", "text-javascript"]),
    ("#1d5fd6", "code",     ["text-html", "application-xhtml+xml", "text-css", "text-xml", "application-xml"]),
    ("#7a2fd6", "daten",    ["application-json", "text-x-yaml", "application-x-yaml", "application-toml"]),
    ("#3a4252", "md",       ["text-markdown", "text-x-markdown"]),
    ("#1d5fd6", "text",     ["x-office-document", "application-vnd.oasis.opendocument.text",
                             "application-vnd.openxmlformats-officedocument.wordprocessingml.document", "application-msword", "application-rtf"]),
    ("#0f8a4c", "tabelle",  ["x-office-spreadsheet", "application-vnd.oasis.opendocument.spreadsheet",
                             "application-vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application-vnd.ms-excel", "text-csv"]),
    ("#d9480f", "folie",    ["x-office-presentation", "application-vnd.oasis.opendocument.presentation",
                             "application-vnd.openxmlformats-officedocument.presentationml.presentation", "application-vnd.ms-powerpoint"]),
    ("#e2264d", "kalender", ["x-office-calendar", "text-calendar", "text-x-vcalendar"]),
    ("#1f9d8a", "kontakt",  ["x-office-address-book", "text-vcard", "text-x-vcard"]),
    ("#d9531a", "schrift",  ["font-x-generic", "application-x-font-ttf", "font-ttf", "font-otf"]),
    ("#5f6b80", "disc",     ["application-x-cd-image", "application-x-iso9660-image", "application-x-raw-disk-image", "application-x-qemu-disk"]),
]


# ======================================================= Theme schreiben ===
VERZEICHNISSE = ["apps", "categories", "places", "devices", "mimetypes"]
KONTEXT = {"apps": "Applications", "places": "Places", "devices": "Devices", "mimetypes": "MimeTypes",
           "categories": "Categories"}


def index_theme(name, kommentar, erbt):
    zeilen = ["[Icon Theme]", f"Name={name}", f"Comment={kommentar}"]
    if erbt:  # GTK sucht geerbte Themes der Reihe nach in die Tiefe – die Basis erbt daher nichts,
        zeilen.append(f"Inherits={erbt}")  # sonst käme Papirus vor Papirus-Dark
    zeilen += ["Example=folder", "Directories=" + ",".join(f"scalable/{v}" for v in VERZEICHNISSE), ""]
    for v in VERZEICHNISSE:
        zeilen += [f"[scalable/{v}]", f"Context={KONTEXT[v]}", "Size=128", "MinSize=8", "MaxSize=512", "Type=Scalable", ""]
    return "\n".join(zeilen)


def schreibe(ziel, kontext, namen, inhalt):
    d = ziel / "scalable" / kontext
    d.mkdir(parents=True, exist_ok=True)
    erster = namen[0]
    (d / f"{erster}.svg").write_text(inhalt, encoding="utf-8")
    for n in namen[1:]:
        p = d / f"{n}.svg"
        if p.exists() or p.is_symlink():
            p.unlink()
        p.symlink_to(f"{erster}.svg")


def uid(name):
    return "n" + hashlib.md5(name.encode()).hexdigest()[:8] + "_"


def theme_name(look_id):
    return "Nordlicht-" + "-".join(t.capitalize() for t in look_id.split("-"))


def bauen(ziel_root, rollen):
    ziel_root = Path(ziel_root)
    basis = ziel_root / "Nordlicht"
    if basis.exists():
        shutil.rmtree(basis)
    basis.mkdir(parents=True)
    n = 0
    for liste, kontext in ((APPS, "apps"), (KATEGORIEN, "categories")):
        for motiv, namen in liste:
            k = K(uid(namen[0]))
            schreibe(basis, kontext, namen, k.svg(motiv(k)))
            n += len(namen)
    for farbe, art, namen in DATEIEN:
        k = K(uid(namen[0]))
        schreibe(basis, "mimetypes", namen, blatt(k, farbe, art))
        n += len(namen)
    for art, namen in GERAETE:
        k = K(uid(namen[0]))
        schreibe(basis, "devices", namen, geraet(k, art))
        n += len(namen)
    for voll, namen in ((False, ["user-trash", "trashcan_empty", "user-trash-empty"]), (True, ["user-trash-full", "trashcan_full"])):
        k = K(uid(namen[0]))
        schreibe(basis, "places", namen, papierkorb(k, voll))
        n += len(namen)
    std = rollen["looks"].get("hanse", next(iter(rollen["looks"].values())))
    for art, namen in ORDNER:
        k = K(uid(namen[0]))
        schreibe(basis, "places", namen, ordner(k, std["akzent"], art, std["akzent_hell"]))
        n += len(namen)
    (basis / "index.theme").write_text(index_theme(
        "Nordlicht", "Nordlicht Leuchtsignal – eigene App-, Ordner- und Dateityp-Icons", ""), encoding="utf-8")
    print(f"  Nordlicht: {n} Icon-Namen")

    # Nordlicht-eigene Starter auch in hicolor (falls jemand ein fremdes Icon-Theme wählt)
    hicolor = ziel_root / "hicolor" / "scalable" / "apps"
    hicolor.mkdir(parents=True, exist_ok=True)
    for motiv, namen in APPS:
        for name in (x for x in namen if x.startswith("nordlicht")):
            k = K(uid(name))
            (hicolor / f"{name}.svg").write_text(k.svg(motiv(k)), encoding="utf-8")

    # je Look: Ordner in der Akzentfarbe, sonst alles von „Nordlicht“
    for look_id, r in rollen["looks"].items():
        name = theme_name(look_id)
        ziel = ziel_root / name
        if ziel.exists():
            shutil.rmtree(ziel)
        ziel.mkdir(parents=True)
        m = 0
        for art, namen in ORDNER:
            k = K(uid(namen[0]))
            schreibe(ziel, "places", namen, ordner(k, r["akzent"], art, r["akzent_hell"]))
            m += len(namen)
        (ziel / "index.theme").write_text(index_theme(
            name, f"Nordlicht Leuchtsignal im Look {look_id}", f"Nordlicht,{r['papirus']},hicolor"), encoding="utf-8")
        print(f"  {name}: {m} Ordner-Icons (Akzent {r['akzent']})")


def vorschau(ziel_svg, rollen, spalten=12, groesse=96):
    """Übersichtsbild aller Motive (für die Entwicklung)."""
    eintraege = []
    for motiv, namen in APPS + KATEGORIEN:
        k = K(uid(namen[0]))
        eintraege.append((namen[0], k.svg(motiv(k))))
    std = rollen["looks"].get("hanse")
    for art, namen in ORDNER:
        k = K(uid(namen[0]))
        eintraege.append((namen[0], ordner(k, std["akzent"], art, std["akzent_hell"])))
    for art, namen in GERAETE:
        k = K(uid(namen[0]))
        eintraege.append((namen[0], geraet(k, art)))
    for farbe, art, namen in DATEIEN:
        k = K(uid(namen[0]))
        eintraege.append((namen[0], blatt(k, farbe, art)))
    zellen = groesse + 28
    zeilen = math.ceil(len(eintraege) / spalten)
    teile = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{spalten * zellen}" height="{zeilen * zellen}">'
             f'<rect width="100%" height="100%" fill="#f6f3ee"/>']
    for i, (name, svg) in enumerate(eintraege):
        x, y = (i % spalten) * zellen + 14, (i // spalten) * zellen + 6
        inner = svg.replace('width="128" height="128" ', f'x="{x}" y="{y}" width="{groesse}" height="{groesse}" ')
        teile.append(inner.replace('<?xml version="1.0"?>', ""))
        teile.append(f'<text x="{x + groesse / 2}" y="{y + groesse + 14}" font-family="sans-serif" font-size="9" '
                     f'text-anchor="middle" fill="#555">{name[:20]}</text>')
    teile.append("</svg>")
    Path(ziel_svg).write_text("".join(teile), encoding="utf-8")
    print(f"  Vorschau: {len(eintraege)} Motive → {ziel_svg}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ziel", nargs="?")
    ap.add_argument("--rollen", default="/usr/share/nordlicht/designsprache/rollen.json")
    ap.add_argument("--vorschau")
    a = ap.parse_args()
    rollen = json.loads(Path(a.rollen).read_text(encoding="utf-8"))
    if a.vorschau:
        vorschau(a.vorschau, rollen)
    if a.ziel:
        bauen(a.ziel, rollen)


if __name__ == "__main__":
    main()
