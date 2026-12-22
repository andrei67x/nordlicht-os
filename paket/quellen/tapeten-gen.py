#!/usr/bin/env python3
"""Hintergründe der Designsprachen „Kai“ und „Seezeichen“ (je Tag und Nacht).

Alles hier im Code gezeichnet (pycairo), keine fremden Bilder. Die fertigen JPGs liegen im Paket unter
/usr/share/backgrounds/nordlicht/ – dieses Skript braucht man nur, um sie neu zu zeichnen:

  python3 paket/quellen/tapeten-gen.py paket/nordlicht-desktop/usr/share/backgrounds/nordlicht \
      [--vorschau paket/nordlicht-desktop/usr/share/nordlicht/looks/vorschau]

Kai:        Morgen bzw. Nacht am Containerkai – Kräne, Kaikante, ruhiges Elbwasser.
Seezeichen: Fahrwasser mit roten und grünen Tonnen und einem Leuchtturm bei Sonnenuntergang bzw. Nacht.
"""
import argparse
import math
import random
from pathlib import Path

import cairo

B, H = 3072, 1920          # MacBook Pro 16" (Retina)
S = B / 1440               # entworfen in 1440 × 900


def hx(s, a=1.0):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)


def verlauf(ctx, y0, y1, stops, x0=0, x1=0):
    g = cairo.LinearGradient(x0 * S, y0 * S, x1 * S, y1 * S)
    for o, c in stops:
        g.add_color_stop_rgba(o, *(hx(c) if isinstance(c, str) else hx(*c)))
    return g


def rechteck(ctx, x, y, w, h, farbe):
    ctx.set_source_rgba(*hx(*farbe) if isinstance(farbe, tuple) else hx(farbe))
    ctx.rectangle(x * S, y * S, w * S, h * S)
    ctx.fill()


def kreis(ctx, x, y, r, farbe):
    ctx.set_source_rgba(*hx(*farbe) if isinstance(farbe, tuple) else hx(farbe))
    ctx.arc(x * S, y * S, r * S, 0, 2 * math.pi)
    ctx.fill()


def schein(ctx, x, y, r, farbe, staerke=0.6):
    g = cairo.RadialGradient(x * S, y * S, 0, x * S, y * S, r * S)
    g.add_color_stop_rgba(0, *hx(farbe, staerke))
    g.add_color_stop_rgba(0.35, *hx(farbe, staerke * 0.35))
    g.add_color_stop_rgba(1, *hx(farbe, 0))
    ctx.set_source(g)
    ctx.arc(x * S, y * S, r * S, 0, 2 * math.pi)
    ctx.fill()


def poly(ctx, punkte, farbe):
    ctx.set_source_rgba(*hx(*farbe) if isinstance(farbe, tuple) else hx(farbe))
    ctx.move_to(punkte[0][0] * S, punkte[0][1] * S)
    for x, y in punkte[1:]:
        ctx.line_to(x * S, y * S)
    ctx.close_path()
    ctx.fill()


def sterne(ctx, rnd, n, y_max, farbe="#ffffff"):
    for _ in range(n):
        x, y = rnd.uniform(0, 1440), rnd.uniform(0, y_max) ** 1.15 / y_max ** 0.15
        r = rnd.choice([0.6, 0.7, 0.8, 1.0, 1.2, 1.5])
        kreis(ctx, x, y, r, (farbe, rnd.uniform(0.35, 0.9) * (1 - y / y_max * 0.6)))


def glitzern(ctx, rnd, cx, y0, y_end, farben, start_breite, zunahme, alpha0):
    """Sonnenbahn auf dem Wasser: je Zeile ein paar kurze Striche statt eines Balkens."""
    i = 0
    while True:
        y = y0 + i ** 1.3 * 1.7
        if y > y_end:
            break
        band = start_breite + i * zunahme
        for _ in range(rnd.randint(2, 4)):
            w = rnd.uniform(0.15, 0.45) * band
            x = cx + rnd.uniform(-band / 2, band / 2 - w)
            rechteck(ctx, x, y, w, 1.6 + i * 0.03, (rnd.choice(farben), max(0.05, alpha0 - i * 0.008) * rnd.uniform(0.6, 1)))
        i += 1


# ------------------------------------------------------------------- Kai ---
def kran(ctx, x, fuss, hoehe, ausleger, farbe, nacht, licht="#e01b24"):
    """Containerbrücke (frontal, flach): zwei Beine, Querträger, Ausleger über das Wasser."""
    lw = 7
    oben = fuss - hoehe
    for dx in (0, 56):
        rechteck(ctx, x + dx, oben, lw, hoehe, farbe)
    rechteck(ctx, x - 6, oben + 40, 56 + lw + 12, 9, farbe)            # Querträger
    rechteck(ctx, x - 6, fuss - 70, 56 + lw + 12, 7, farbe)
    poly(ctx, [(x - 70, oben + 6), (x + ausleger, oben - 8), (x + ausleger, oben + 4), (x - 70, oben + 16)], farbe)  # Ausleger
    poly(ctx, [(x + 10, oben + 2), (x + 30, oben - 46), (x + 40, oben - 46), (x + 52, oben + 2)], farbe)            # Bock
    for i in range(6):                                                    # Seile
        ctx.set_source_rgba(*hx(farbe, 0.8))
        ctx.set_line_width(1.6 * S)
        ctx.move_to((x + 35) * S, (oben - 44) * S)
        ctx.line_to((x - 60 + i * (ausleger + 60) / 5) * S, (oben + 8 - i * 2.4) * S)
        ctx.stroke()
    rechteck(ctx, x + ausleger * 0.55, oben + 14, 18, 14, farbe)         # Laufkatze
    if nacht:
        for lx, ly in ((x + 35, oben - 48), (x + ausleger - 4, oben - 12), (x - 66, oben + 2)):
            schein(ctx, lx, ly, 18, licht, 0.8)
            kreis(ctx, lx, ly, 2.6, licht)


def container_stapel(ctx, x0, x1, fuss, rnd, farben, nacht):
    x = x0
    while x < x1:
        lagen = rnd.choice([1, 2, 2, 3, 3, 4])
        w = rnd.choice([44, 44, 88])
        for i in range(lagen):
            f = rnd.choice(farben)
            rechteck(ctx, x, fuss - (i + 1) * 15, w - 2, 14, f)
            ctx.set_source_rgba(0, 0, 0, 0.12 if not nacht else 0.25)
            ctx.set_line_width(1 * S)
            for k in range(4, int(w) - 4, 6):
                ctx.move_to((x + k) * S, (fuss - (i + 1) * 15 + 2) * S)
                ctx.line_to((x + k) * S, (fuss - i * 15 - 3) * S)
            ctx.stroke()
        x += w + rnd.choice([0, 0, 4, 10])


def kai(nacht):
    rnd = random.Random(7 if not nacht else 8)
    flaeche = cairo.ImageSurface(cairo.FORMAT_RGB24, B, H)
    ctx = cairo.Context(flaeche)
    horizont, kante = 572, 590
    if not nacht:
        ctx.set_source(verlauf(ctx, 0, horizont, [(0, "#8fb6e2"), (0.55, "#cfe0f1"), (0.86, "#efe6d8"), (1, "#f6dcc0")]))
    else:
        ctx.set_source(verlauf(ctx, 0, horizont, [(0, "#070c16"), (0.6, "#121d31"), (1, "#24324b")]))
    ctx.paint()
    if nacht:
        sterne(ctx, rnd, 260, horizont - 120)
        schein(ctx, 1080, 170, 90, "#dfe8f5", 0.25)
        kreis(ctx, 1080, 170, 20, "#eef3fa")
        kreis(ctx, 1088, 164, 18, "#121d31")       # Sichel
    else:
        schein(ctx, 1090, 500, 260, "#fff4df", 0.55)
        kreis(ctx, 1090, 500, 44, "#fff6e6")
        for i, (y, w) in enumerate(((150, 260), (190, 180), (120, 140))):   # flache Wolkenbänder
            ctx.set_source_rgba(*hx("#ffffff", 0.28 - i * 0.05))
            ctx.rectangle((240 + i * 380) * S, y * S, w * S, 5 * S)
            ctx.fill()
    # ferne Stadt
    stadt = "#a9bdd2" if not nacht else "#1b2638"
    x = 600
    while x < 1440:
        w, h = rnd.randint(18, 46), rnd.randint(14, 52)
        rechteck(ctx, x, horizont - h, w, h, stadt)
        if nacht:
            for _ in range(w * h // 90):
                if rnd.random() < 0.55:
                    rechteck(ctx, x + rnd.randint(2, w - 4), horizont - rnd.randint(4, h - 2), 2.2, 2.2,
                             (rnd.choice(["#f6d32d", "#ffd27a", "#cfe3ff"]), rnd.uniform(0.5, 0.95)))
        x += w + rnd.randint(0, 6)
    # Kirche (Schiff, Turmschaft, Spitze) & Fernsehturm – beide stehen auf dem Horizont
    rechteck(ctx, 1166, horizont - 30, 38, 30, stadt)                       # Kirchenschiff
    poly(ctx, [(1164, horizont - 30), (1185, horizont - 42), (1206, horizont - 30)], stadt)   # Dach
    rechteck(ctx, 1181, horizont - 66, 10, 66, stadt)                       # Turmschaft
    poly(ctx, [(1180, horizont - 65), (1186, horizont - 128), (1192, horizont - 65)], stadt)  # Spitze
    rechteck(ctx, 1320, horizont - 150, 5, 150, stadt)
    rechteck(ctx, 1312, horizont - 120, 21, 10, stadt)
    if nacht:
        kreis(ctx, 1322.5, horizont - 152, 2.4, "#e01b24")
        schein(ctx, 1322.5, horizont - 152, 12, "#e01b24", 0.7)
    # Container und Kräne
    gedeckt = (["#5f86b8", "#b0584f", "#c9a25d", "#5f9a7b", "#8a8f99", "#3f6fa8"] if not nacht else
               ["#1c2b44", "#3a1f24", "#3b3223", "#1d3328", "#262b34", "#18263c"])
    container_stapel(ctx, 40, 640, horizont + 2, rnd, gedeckt, nacht)
    kranfarbe = "#3d4a5c" if not nacht else "#05080e"
    for x, h, a in ((120, 230, 230), (330, 250, 250), (548, 220, 210)):
        kran(ctx, x, kante, h, a, kranfarbe, nacht)
    # Kaikante: dunkles Band mit heller Oberkante (das Motiv der Sprache)
    rechteck(ctx, 0, horizont, 1440, kante - horizont, "#33404f" if not nacht else "#04070c")
    rechteck(ctx, 0, horizont, 1440, 2.2, ("#ffffff", 0.55) if not nacht else ("#6f86a8", 0.5))
    for x in range(30, 1440, 120):     # Poller
        rechteck(ctx, x, horizont - 7, 8, 7, "#33404f" if not nacht else "#04070c")
    # Wasser
    ctx.set_source(verlauf(ctx, kante, 900, [(0, "#6d8fb3" if not nacht else "#0e1828"),
                                            (1, "#36587b" if not nacht else "#05080e")]))
    ctx.rectangle(0, kante * S, B, H - kante * S)
    ctx.fill()
    if not nacht:   # Sonnenglitzern
        glitzern(ctx, rnd, 1090, kante + 6, 900, ["#fff3df", "#ffe2bd"], 50, 2.6, 0.7)
    else:           # Lichter spiegeln sich als Striche
        for _ in range(140):
            x = rnd.choice([rnd.uniform(620, 1440), rnd.uniform(60, 640)])
            y = kante + rnd.uniform(6, 260)
            rechteck(ctx, x, y, rnd.uniform(6, 22), 1.6, (rnd.choice(["#f6d32d", "#ffd27a", "#e01b24", "#cfe3ff"]),
                                                          rnd.uniform(0.15, 0.5) * (1 - (y - kante) / 320)))
    for i in range(14):   # ruhige Wellenlinien
        y = kante + 40 + i * 22
        rechteck(ctx, rnd.uniform(0, 1200), y, rnd.uniform(80, 260), 1.4, ("#ffffff", 0.10 if not nacht else 0.05))
    return flaeche


# ------------------------------------------------------------ Seezeichen ---
def tonne_rot(ctx, x, y, s, nacht):
    """Backbord-Stumpftonne (rot, Zylinder-Toppzeichen) – y = Wasserlinie."""
    rot, rot_d = ("#d6332a", "#9e1f19") if not nacht else ("#7a1c18", "#4a100d")
    poly(ctx, [(x - 16 * s, y), (x - 13 * s, y - 40 * s), (x + 13 * s, y - 40 * s), (x + 16 * s, y)], rot)
    poly(ctx, [(x + 4 * s, y), (x + 8 * s, y - 40 * s), (x + 13 * s, y - 40 * s), (x + 16 * s, y)], rot_d)
    rechteck(ctx, x - 1.5 * s, y - 62 * s, 3 * s, 22 * s, "#2a2f38" if not nacht else "#0b0e13")
    rechteck(ctx, x - 7 * s, y - 76 * s, 14 * s, 16 * s, rot)
    if nacht:
        schein(ctx, x, y - 82 * s, 60 * s, "#ff5f57", 0.75)
        kreis(ctx, x, y - 82 * s, 3.6 * s, "#ff8f88")
    ctx.set_source_rgba(*hx("#ffffff", 0.35 if not nacht else 0.12))
    ctx.set_line_width(2 * S * s)
    ctx.move_to((x - 22 * s) * S, (y + 2) * S)
    ctx.line_to((x + 22 * s) * S, (y + 2) * S)
    ctx.stroke()


def tonne_gruen(ctx, x, y, s, nacht):
    """Steuerbord-Spitztonne (grün, Kegel-Toppzeichen)."""
    gr, gr_d = ("#2a9d5c", "#1c6e40") if not nacht else ("#14492c", "#0b2c1a")
    poly(ctx, [(x - 17 * s, y), (x, y - 46 * s), (x + 17 * s, y)], gr)
    poly(ctx, [(x, y - 46 * s), (x + 17 * s, y), (x + 5 * s, y)], gr_d)
    rechteck(ctx, x - 1.5 * s, y - 66 * s, 3 * s, 22 * s, "#2a2f38" if not nacht else "#0b0e13")
    poly(ctx, [(x - 8 * s, y - 64 * s), (x, y - 80 * s), (x + 8 * s, y - 64 * s)], gr)
    if nacht:
        schein(ctx, x, y - 86 * s, 60 * s, "#3fbf78", 0.75)
        kreis(ctx, x, y - 86 * s, 3.6 * s, "#8ff0b8")
    ctx.set_source_rgba(*hx("#ffffff", 0.35 if not nacht else 0.12))
    ctx.set_line_width(2 * S * s)
    ctx.move_to((x - 22 * s) * S, (y + 2) * S)
    ctx.line_to((x + 22 * s) * S, (y + 2) * S)
    ctx.stroke()


def leuchtturm(ctx, x, fuss, nacht):
    weiss, rot = ("#f4f1ea", "#d6332a") if not nacht else ("#26303d", "#4a1512")
    breite_u, breite_o, h = 34, 22, 150
    for i in range(5):
        y0, y1 = fuss - h * i / 5, fuss - h * (i + 1) / 5
        wu = breite_u + (breite_o - breite_u) * i / 5
        wo = breite_u + (breite_o - breite_u) * (i + 1) / 5
        poly(ctx, [(x - wu / 2, y0), (x - wo / 2, y1), (x + wo / 2, y1), (x + wu / 2, y0)], rot if i % 2 == 0 else weiss)
    rechteck(ctx, x - 16, fuss - h - 4, 32, 5, "#2a2f38" if not nacht else "#0b0e13")
    rechteck(ctx, x - 9, fuss - h - 22, 18, 18, ("#ffe7a8" if not nacht else "#fff2c4"))
    poly(ctx, [(x - 12, fuss - h - 22), (x, fuss - h - 36), (x + 12, fuss - h - 22)], "#2a2f38" if not nacht else "#0b0e13")
    # Mole
    poly(ctx, [(x - 140, fuss + 10), (x - 60, fuss - 6), (x + 220, fuss - 6), (x + 300, fuss + 10)],
         "#3b4a5c" if not nacht else "#070c14")
    if nacht:
        lx, ly = x, fuss - h - 13
        g = cairo.LinearGradient(lx * S, ly * S, (lx - 900) * S, (ly + 60) * S)
        g.add_color_stop_rgba(0, *hx("#fff2c4", 0.38))
        g.add_color_stop_rgba(1, *hx("#fff2c4", 0))
        ctx.set_source(g)
        ctx.move_to(lx * S, (ly - 3) * S)
        ctx.line_to((lx - 900) * S, (ly - 70) * S)
        ctx.line_to((lx - 900) * S, (ly + 120) * S)
        ctx.line_to(lx * S, (ly + 3) * S)
        ctx.close_path()
        ctx.fill()
        schein(ctx, lx, ly, 70, "#fff2c4", 0.8)


def seezeichen(nacht):
    rnd = random.Random(11 if not nacht else 12)
    flaeche = cairo.ImageSurface(cairo.FORMAT_RGB24, B, H)
    ctx = cairo.Context(flaeche)
    horizont = 548
    if not nacht:
        ctx.set_source(verlauf(ctx, 0, horizont, [(0, "#1f5a96"), (0.45, "#5f8fbf"), (0.78, "#f3a46a"), (1, "#ffd6a0")]))
    else:
        ctx.set_source(verlauf(ctx, 0, horizont, [(0, "#040912"), (0.65, "#0f2038"), (1, "#1b3554")]))
    ctx.paint()
    sx, sy = 1010, horizont
    if not nacht:
        schein(ctx, sx, sy, 360, "#ffe0b0", 0.6)
        kreis(ctx, sx, sy, 78, "#ffe7c2")
    else:
        sterne(ctx, rnd, 320, horizont - 60)
        schein(ctx, 300, 150, 80, "#dfe8f5", 0.22)
        kreis(ctx, 300, 150, 16, "#eef3fa")
    # Meer
    ctx.set_source(verlauf(ctx, horizont, 900, [(0, "#2c6a92" if not nacht else "#0c1c30"),
                                               (1, "#123955" if not nacht else "#03070d")]))
    ctx.rectangle(0, horizont * S, B, H - horizont * S)
    ctx.fill()
    rechteck(ctx, 0, horizont, 1440, 1.6, ("#ffffff", 0.35 if not nacht else 0.12))
    if not nacht:   # Sonnenbahn
        glitzern(ctx, rnd, sx, horizont + 4, 900, ["#ffe7c2", "#ffb57a"], 90, 3.2, 0.75)
    for i in range(22):   # Wellen
        y = horizont + 20 + i ** 1.25 * 9
        if y > 900:
            break
        rechteck(ctx, rnd.uniform(-40, 1300), y, rnd.uniform(60, 220) * (1 + i / 12), 1.4 + i * 0.06,
                 ("#ffffff", 0.12 if not nacht else 0.05))
    # Fahrwasser: Tonnenpaare in der Perspektive (rot links/backbord, grün rechts/steuerbord)
    fx = 470
    for t in (0.12, 0.25, 0.45, 0.78, 1.0):
        y = horizont + 8 + (900 - horizont - 40) * t ** 1.6
        s = 0.18 + 1.4 * t ** 1.4
        abstand = 30 + 420 * t ** 1.3
        if t < 1.0:
            tonne_rot(ctx, fx - abstand, y, s, nacht)
            tonne_gruen(ctx, fx + abstand, y, s, nacht)
        if nacht:   # Spiegelungen der Lichter
            for xx, f in ((fx - abstand, "#ff5f57"), (fx + abstand, "#3fbf78")):
                for k in range(8):
                    rechteck(ctx, xx - (4 + k) * s, y + 6 + k * 6 * s, (8 + 2 * k) * s, 1.6, (f, 0.35 * (1 - k / 8)))
    leuchtturm(ctx, 1250, horizont + 2, nacht)
    return flaeche


# ---------------------------------------------------------------- Ausgabe ---
def speichern(flaeche, pfad, qualitaet=90):
    from PIL import Image
    buf = flaeche.get_data()
    im = Image.frombuffer("RGBA", (B, H), bytes(buf), "raw", "BGRA", 0, 1).convert("RGB")
    im.save(pfad, "JPEG", quality=qualitaet, optimize=False, progressive=True)
    return im


def vorschau(hell, dunkel, pfad, w=464, h=290):
    from PIL import Image, ImageDraw
    a = hell.resize((w, h), Image.LANCZOS)
    b = dunkel.resize((w, h), Image.LANCZOS)
    maske = Image.new("L", (w, h), 0)
    ImageDraw.Draw(maske).polygon([(w * 0.62, 0), (w, 0), (w, h), (w * 0.38, h)], fill=255)
    a.paste(b, (0, 0), maske)
    a.save(pfad, "PNG")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ziel")
    ap.add_argument("--vorschau")
    a = ap.parse_args()
    ziel = Path(a.ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    bilder = {}
    for name, f, nacht in (("kai-hell", kai, False), ("kai-dunkel", kai, True),
                           ("seezeichen-hell", seezeichen, False), ("seezeichen-dunkel", seezeichen, True)):
        bilder[name] = speichern(f(nacht), ziel / f"{name}.jpg")
        print("  Hintergrund:", ziel / f"{name}.jpg")
    if a.vorschau:
        v = Path(a.vorschau)
        v.mkdir(parents=True, exist_ok=True)
        vorschau(bilder["kai-hell"], bilder["kai-dunkel"], v / "kai.png")
        vorschau(bilder["seezeichen-hell"], bilder["seezeichen-dunkel"], v / "seezeichen.png")
        print("  Vorschauen:", v)


if __name__ == "__main__":
    main()
