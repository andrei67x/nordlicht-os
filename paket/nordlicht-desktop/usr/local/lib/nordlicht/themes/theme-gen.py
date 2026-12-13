#!/usr/bin/python3
"""Nordlicht Theme-Generator.

Erzeugt aus einem Arc-Theme (Arc, Arc-Darker oder Arc-Dark, Paket ``arc-theme``,
GPL-3.0) ein umgefärbtes Theme für GTK 2/3/4, xfwm4 und Plank.

Jede Farbe im Theme wird durch eine Funktion geschickt:
  * Arc-Blau (Akzent, Links, Auswahl)  -> Akzentfarbe des Presets,
    hellere/dunklere Varianten behalten ihren Abstand zum Akzent.
  * Graustufen (leicht bläulich bei Arc) -> Neutralpalette des Presets,
    linear zwischen den Ankerpunkten aus preset.json interpoliert.
  * Warn-/Fehlerfarben (Rot, Orange, Grün) bleiben unverändert.

Aufruf:
  theme-gen.py PRESET.json [--src /usr/share/themes] [--dest /usr/share/themes]
"""
import argparse
import colorsys
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    sys.exit("theme-gen: python3-pil fehlt (sudo apt install python3-pil)")

ARC_ACCENT = "#5294e2"
TEXT_SUFFIXES = {".css", ".rc", ".xpm", ".svg", ".theme", ""}  # "" = gtkrc, themerc
SKIP_DIRS = {"cinnamon", "gnome-shell", "unity", "metacity-1"}


# ---------------------------------------------------------------- Farben ---
def hex2rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb2hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(c))) for c in rgb)


def hls(rgb):
    return colorsys.rgb_to_hls(*(c / 255 for c in rgb))


class Recolor:
    def __init__(self, preset):
        self.accent = hls(hex2rgb(preset["accent"]))
        self.src_accent = hls(hex2rgb(ARC_ACCENT))
        lo, hi = preset.get("accent_hue_range", [188, 232])
        self.hue_lo, self.hue_hi = lo / 360, hi / 360
        anchors = [(0.0, (0, 0, 0))] + [
            (hls(hex2rgb(s))[1], hex2rgb(t)) for s, t in preset["neutrals"]
        ] + [(1.0, (255, 255, 255))]
        anchors.sort(key=lambda a: a[0])
        self.anchors = anchors
        self.cache = {}

    def neutral(self, light):
        a = self.anchors
        for (l0, c0), (l1, c1) in zip(a, a[1:]):
            if l0 <= light <= l1:
                t = 0.0 if l1 == l0 else (light - l0) / (l1 - l0)
                return tuple(c0[i] + (c1[i] - c0[i]) * t for i in range(3))
        return a[-1][1]

    def accentish(self, h, l, s):
        return self.hue_lo <= h <= self.hue_hi and s >= 0.35 and 0.15 < l < 0.97

    def __call__(self, rgb):
        rgb = tuple(rgb)
        if rgb in self.cache:
            return self.cache[rgb]
        h, l, s = hls(rgb)
        if self.accentish(h, l, s):
            th, tl, ts = self.accent
            sl = self.src_accent[1]
            if l >= sl:
                nl = tl + (l - sl) / (1 - sl) * (0.97 - tl)
            else:
                nl = tl * l / sl
            ns = min(1.0, ts * s / self.src_accent[2])
            out = tuple(c * 255 for c in colorsys.hls_to_rgb(th, nl, ns))
        elif s < 0.35 or l > 0.97 or l < 0.03:
            out = self.neutral(l)
        else:
            out = rgb  # Rot/Orange/Grün/Gelb usw. bleiben
        out = tuple(int(round(c)) for c in out)
        self.cache[rgb] = out
        return out


HEX_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![0-9a-zA-Z_-])")
RGB_RE = re.compile(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(,\s*[\d.]+\s*)?\)")
PLANK_RE = re.compile(r"(\d+);;(\d+);;(\d+);;(\d+)")


def recolor_values(text, rc):
    text = HEX_RE.sub(lambda m: rgb2hex(rc(hex2rgb(m.group(1)))), text)

    def rgba(m):
        r, g, b = rc((int(m.group(1)), int(m.group(2)), int(m.group(3))))
        if m.group(4):
            return "rgba(%d, %d, %d%s)" % (r, g, b, m.group(4))
        return "rgb(%d, %d, %d)" % (r, g, b)

    return RGB_RE.sub(rgba, text)


def recolor_css(text, rc):
    """Nur Werte in Deklarationsblöcken und @define-color, nie Selektoren (#id)."""
    text = re.sub(r"\{[^{}]*\}", lambda m: recolor_values(m.group(0), rc), text)
    return re.sub(r"@define-color[^;]*;", lambda m: recolor_values(m.group(0), rc), text)


def recolor_plank(text, rc):
    def sub(m):
        r, g, b = rc((int(m.group(1)), int(m.group(2)), int(m.group(3))))
        return "%d;;%d;;%d;;%s" % (r, g, b, m.group(4))
    return PLANK_RE.sub(sub, text)


def recolor_png(path, rc):
    img = Image.open(path)
    mode = img.mode
    img = img.convert("RGBA")
    px = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a:
                nr, ng, nb = rc((r, g, b))
                px[x, y] = (nr, ng, nb, a)
    if mode in ("P", "L", "LA"):
        img = img.convert("RGBA")
    img.save(path)


# ------------------------------------------------------------- Struktur ---
def extract_gresource(gdir):
    res = gdir / "gtk.gresource"
    if not res.exists():
        return
    names = subprocess.run(["gresource", "list", str(res)], check=True,
                           capture_output=True, text=True).stdout.split()
    prefix = "/org/gnome/arc-theme/"
    for name in names:
        out = gdir / name[len(prefix):] if name.startswith(prefix) else gdir / name.lstrip("/")
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "wb") as fh:
            subprocess.run(["gresource", "extract", str(res), name], check=True, stdout=fh)
    res.unlink()
    for css in ("gtk.css", "gtk-dark.css"):
        p = gdir / css
        if p.exists():
            p.write_text(p.read_text().replace("resource:///org/gnome/arc-theme/", ""))


def build(preset, src_root, dest_root, preset_dir):
    rc = Recolor(preset)
    src = Path(src_root) / preset["base"]
    if not src.is_dir():
        sys.exit(f"theme-gen: Basis-Theme {src} fehlt (sudo apt install arc-theme)")
    dest = Path(dest_root) / preset["name"]
    tmp = dest.with_name(dest.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(src, tmp, symlinks=False,
                    ignore=lambda d, names: [n for n in names if n in SKIP_DIRS])

    for g in ("gtk-3.0", "gtk-4.0"):
        if (tmp / g).is_dir():
            extract_gresource(tmp / g)

    n_txt = n_png = 0
    for p in tmp.rglob("*"):
        if not p.is_file() or p.is_symlink():
            continue
        if p.name == "index.theme" or p.name.startswith("thumbnail"):
            continue
        if p.suffix == ".png":
            recolor_png(p, rc)
            n_png += 1
        elif p.parent.name == "plank" and p.name == "dock.theme":
            p.write_text(recolor_plank(p.read_text(), rc))
            n_txt += 1
        elif p.suffix in TEXT_SUFFIXES:
            try:
                text = p.read_text()
            except UnicodeDecodeError:
                continue
            p.write_text(recolor_css(text, rc) if p.suffix == ".css" else recolor_values(text, rc))
            n_txt += 1

    # Eigene Feinheiten des Presets (Menüleiste, Radien …) nach dem Umfärben
    extra = preset.get("extra_css", "")
    if extra and (tmp / "gtk-3.0").is_dir():
        (tmp / "gtk-3.0" / "nordlicht.css").write_text(extra)
        for css in ("gtk.css", "gtk-dark.css"):
            p = tmp / "gtk-3.0" / css
            if p.exists():
                p.write_text(p.read_text().rstrip() + '\n@import url("nordlicht.css");\n')

    # Plank-Theme des Presets (eigenes, falls vorhanden) ersetzt das umgefärbte
    own_plank = preset_dir / "plank" / "dock.theme"
    if own_plank.exists():
        (tmp / "plank").mkdir(exist_ok=True)
        shutil.copy(own_plank, tmp / "plank" / "dock.theme")

    thumb = preset_dir / "preview.png"
    for t in tmp.rglob("thumbnail.png"):
        if thumb.exists():
            shutil.copy(thumb, t)

    (tmp / "index.theme").write_text(
        "[Desktop Entry]\nType=X-GNOME-Metatheme\n"
        f"Name={preset['name']}\nComment={preset.get('description', '')}\n"
        "Encoding=UTF-8\n\n[X-GNOME-Metatheme]\n"
        f"GtkTheme={preset['name']}\nMetacityTheme={preset['name']}\n"
        f"IconTheme={preset.get('icons', 'Papirus')}\nCursorTheme=Adwaita\nButtonLayout=close,minimize,maximize:\n"
    )
    (tmp / "NORDLICHT-THEME").write_text(
        f"Erzeugt von theme-gen.py aus {preset['base']} (arc-theme, GPL-3.0).\n")

    shutil.rmtree(dest, ignore_errors=True)
    tmp.rename(dest)
    return dest, n_txt, n_png


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("presets", nargs="+", help="preset.json-Dateien")
    ap.add_argument("--src", default="/usr/share/themes")
    ap.add_argument("--dest", default="/usr/share/themes")
    args = ap.parse_args()
    for pf in args.presets:
        pf = Path(pf)
        preset = json.loads(pf.read_text())
        dest, n_txt, n_png = build(preset, args.src, args.dest, pf.parent)
        print(f"{preset['name']}: {dest} ({n_txt} Textdateien, {n_png} Bilder umgefärbt)")


if __name__ == "__main__":
    main()
