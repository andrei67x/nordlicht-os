#!/usr/bin/env python3
"""Startbild für GRUB (Stick) und die SSD-Installation – im aktuellen Kai-Design (0.9.4).

Hintergrund = Tapete „Kai dunkel“, abgedunkelt, damit das Bootmenü darüber lesbar bleibt.
Oben das Nordlicht-Zeichen der Designsprache Kai (aus den Icon-Packs), darunter der Name.
Die untere Hälfte bleibt ruhig: Dort zeichnet GRUB die Einträge.

Aufruf:  splash-gen.py LOGO.svg TAPETE.jpg ZIEL.png [--breite 1600 --hoehe 1000]
LOGO.svg erzeugt icon-pakete.py (Kai, Nacht) – siehe build-deb.sh / README.
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

import cairo
from PIL import Image, ImageEnhance, ImageFilter


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logo")
    ap.add_argument("tapete")
    ap.add_argument("ziel")
    ap.add_argument("--breite", type=int, default=1600)
    ap.add_argument("--hoehe", type=int, default=1000)
    a = ap.parse_args()
    B, H = a.breite, a.hoehe

    # Hintergrund: Tapete füllend zuschneiden, leicht abdunkeln und unten weicher machen
    t = Image.open(a.tapete).convert("RGB")
    f = max(B / t.width, H / t.height)
    t = t.resize((round(t.width * f), round(t.height * f)), Image.LANCZOS)
    x0, y0 = (t.width - B) // 2, (t.height - H) // 2
    t = t.crop((x0, y0, x0 + B, y0 + H))
    t = ImageEnhance.Brightness(t).enhance(0.62)
    unten = t.filter(ImageFilter.GaussianBlur(H / 120))
    maske = Image.linear_gradient("L").resize((B, H))   # oben scharf, unten weich (dort steht das Menü)
    t = Image.composite(unten, t, maske)

    with tempfile.TemporaryDirectory() as d:
        bg = Path(d) / "bg.png"
        t.save(bg)
        logo_px = round(H * 0.15)
        logo = Path(d) / "logo.png"
        subprocess.run(["rsvg-convert", "-w", str(logo_px), "-h", str(logo_px), a.logo, "-o", str(logo)], check=True)

        fl = cairo.ImageSurface.create_from_png(str(bg))
        ctx = cairo.Context(fl)
        # sanfter Schein hinter dem Zeichen
        cx, cy = B / 2, H * 0.19
        g = cairo.RadialGradient(cx, cy, 0, cx, cy, H * 0.28)
        g.add_color_stop_rgba(0, 0.37, 0.95, 0.69, 0.16)
        g.add_color_stop_rgba(1, 0.37, 0.95, 0.69, 0.0)
        ctx.set_source(g)
        ctx.paint()

        lg = cairo.ImageSurface.create_from_png(str(logo))
        ctx.set_source_surface(lg, cx - logo_px / 2, cy - logo_px / 2)
        ctx.paint()

        def text(s, y, groesse, gewicht, alpha):
            ctx.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, gewicht)
            ctx.set_font_size(groesse)
            e = ctx.text_extents(s)
            ctx.move_to(B / 2 - e.x_advance / 2, y)
            ctx.set_source_rgba(0, 0, 0, 0.35)    # leichter Schatten für Lesbarkeit
            ctx.rel_move_to(0, 2)
            ctx.show_text(s)
            ctx.move_to(B / 2 - e.x_advance / 2, y)
            ctx.set_source_rgba(1, 1, 1, alpha)
            ctx.show_text(s)

        text("Nordlicht OS", cy + logo_px / 2 + H * 0.075, H * 0.052, cairo.FONT_WEIGHT_BOLD, 0.96)
        text("Moin – gleich geht’s los", cy + logo_px / 2 + H * 0.12, H * 0.022, cairo.FONT_WEIGHT_NORMAL, 0.70)
        fl.write_to_png(a.ziel)


if __name__ == "__main__":
    main()
