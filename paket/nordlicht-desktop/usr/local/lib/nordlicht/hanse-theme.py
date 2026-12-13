#!/usr/bin/env python3
"""Erzeugt die Nordlicht-GTK-/xfwm4-Themes aus Arc (GPL-3.0).

Jede Variante: Arc-Akzentblau (#5294e2) -> eigene Akzentfarbe (GTK 2/3/4 inkl. Grafiken),
optional dunkle Fensterleisten in eigener Farbe.

Läuft beim ISO-Build (Hook). Braucht: python3-pil, libglib2.0-bin, libglib2.0-dev-bin.
Eigene Variante: unten in VARIANTEN ergänzen – dann gibt es das Theme nach dem Build,
und ein passender Look (.look-Datei) kann es benutzen.
"""
import colorsys, io, os, re, shutil, subprocess, sys, tempfile
from xml.sax.saxutils import escape
from PIL import Image

ARC_BLUE = (0x52, 0x94, 0xe2)

def h(s):
    s = s.lstrip("#"); return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))

def mix(c, w, t):  # c -> w um Anteil t
    return tuple(round(a + (b - a) * t) for a, b in zip(c, w))

# Name, GTK-Basis, xfwm4-Basis, Akzent, Fensterleisten (None = Basis unverändert), Kommentar
VARIANTEN = [
    ("Nordlicht-Hanse",         "Arc",      "Arc-Darker", h("1f5f99"), h("122b45"), "Hanseatisch: Elbblau & Nachtblau"),
    ("Nordlicht-Nacht",         "Arc-Dark", "Arc-Dark",   h("1f8f7f"), h("0d1b2a"), "Dunkel: Nordlicht-Türkis auf Tiefnachtblau"),
    ("Nordlicht-Speicherstadt", "Arc",      "Arc-Darker", h("a63a2b"), h("4a2620"), "Warm: Backsteinrot wie die Speicherstadt"),
    ("Nordlicht-Ostsee",        "Arc",      "Arc",        h("1b7f8c"), None,        "Hell: Ostsee-Türkis & Sand"),
]

def hexc(c): return "#%02x%02x%02x" % c

class Umfaerber:
    def __init__(self, akzent, leiste):
        self.akzent = akzent
        self.leiste = leiste
        self.css_map = {
            "#5294e2": hexc(akzent),
            "#4a85cb": hexc(mix(akzent, (0, 0, 0), 0.15)),
            "#2679db": hexc(mix(akzent, (0, 0, 0), 0.15)),
            "#a9caf1": hexc(mix(akzent, (255, 255, 255), 0.55)),
        }
        self.ah, self.as_, self.av = colorsys.rgb_to_hsv(*[x / 255 for x in ARC_BLUE])
        self.eh, self.es, self.ev = colorsys.rgb_to_hsv(*[x / 255 for x in akzent])
        if leiste:
            self.nh, self.ns, self.nv = colorsys.rgb_to_hsv(*[x / 255 for x in leiste])

    def text(self, txt):
        for a, b in self.css_map.items():
            txt = re.sub(re.escape(a), b, txt, flags=re.I)
        return re.sub(r"rgba\(\s*82\s*,\s*148\s*,\s*226\s*,", "rgba(%d, %d, %d," % self.akzent, txt)

    def _png(self, data, fn):
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        px = im.load()
        for y in range(im.height):
            for x in range(im.width):
                r, g, b, a = px[x, y]
                if a == 0:
                    continue
                n = fn(*colorsys.rgb_to_hsv(r / 255, g / 255, b / 255))
                if n:
                    px[x, y] = (round(n[0] * 255), round(n[1] * 255), round(n[2] * 255), a)
        out = io.BytesIO(); im.save(out, "PNG"); return out.getvalue()

    def akzent_png(self, data):
        def f(hh, s, v):
            if 0.53 < hh < 0.65 and s > 0.25:
                return colorsys.hsv_to_rgb(self.eh, min(1, self.es * s / self.as_), min(1, self.ev * v / self.av))
        return self._png(data, f)

    def leiste_png(self, data):
        def f(hh, s, v):
            if s < 0.35 and 0.12 < v < 0.40 and (s < 0.05 or 0.50 < hh < 0.70):
                return colorsys.hsv_to_rgb(self.nh, self.ns, min(1, self.nv * v / 0.247))
        return self._png(data, f)

    def gresource(self, path):
        res = subprocess.check_output(["gresource", "list", path], text=True).split()
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for r in res:
                data = subprocess.check_output(["gresource", "extract", path, r])
                if r.endswith((".css", ".svg")):
                    data = self.text(data.decode("utf-8")).encode("utf-8")
                elif r.endswith(".png"):
                    data = self.akzent_png(data)
                dst = os.path.join(tmp, r.lstrip("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as f: f.write(data)
                files.append(r.lstrip("/"))
            xml = os.path.join(tmp, "theme.gresource.xml")
            with open(xml, "w") as f:
                f.write('<?xml version="1.0" encoding="UTF-8"?>\n<gresources>\n  <gresource prefix="/">\n')
                for fn in files: f.write("    <file>%s</file>\n" % escape(fn))
                f.write("  </gresource>\n</gresources>\n")
            subprocess.check_call(["glib-compile-resources", "--sourcedir", tmp, "--target", path, xml])
        return len(res)

def erzeuge(name, gtk_basis, wm_basis, akzent, leiste, kommentar, themes="/usr/share/themes", quelle="/usr/share/themes"):
    u = Umfaerber(akzent, leiste)
    src, wm_src = (os.path.join(quelle, n) for n in (gtk_basis, wm_basis))
    dst = os.path.join(themes, name)
    if os.path.exists(dst): shutil.rmtree(dst)
    os.makedirs(dst)
    for part in ("gtk-2.0", "gtk-3.0", "gtk-4.0"):
        shutil.copytree(os.path.join(src, part), os.path.join(dst, part), symlinks=True)
    for part in ("gtk-3.0", "gtk-4.0"):
        g = os.path.join(dst, part, "gtk.gresource")
        if os.path.exists(g):
            u.gresource(g)
    for root, _, fns in os.walk(os.path.join(dst, "gtk-2.0")):
        for fn in fns:
            p = os.path.join(root, fn)
            if os.path.islink(p): continue
            if fn.endswith(("gtkrc", ".rc")):
                with open(p) as f: t = f.read()
                with open(p, "w") as f: f.write(u.text(t))
            elif fn.endswith(".png"):
                with open(p, "rb") as f: d = f.read()
                with open(p, "wb") as f: f.write(u.akzent_png(d))
    shutil.copytree(os.path.join(wm_src, "xfwm4"), os.path.join(dst, "xfwm4"), symlinks=True)
    if leiste:
        for fn in os.listdir(os.path.join(dst, "xfwm4")):
            p = os.path.join(dst, "xfwm4", fn)
            if fn.endswith(".png") and not os.path.islink(p):
                with open(p, "rb") as f: d = f.read()
                with open(p, "wb") as f: f.write(u.leiste_png(d))
    with open(os.path.join(dst, "index.theme"), "w") as f:
        f.write("[Desktop Entry]\nType=X-GNOME-Metatheme\nName=%s\n"
                "Comment=%s (basiert auf Arc, GPL-3.0)\nEncoding=UTF-8\n\n"
                "[X-GNOME-Metatheme]\nGtkTheme=%s\nIconTheme=Papirus\nCursorTheme=Adwaita\n"
                "ButtonLayout=close,minimize,maximize:\n" % (name, kommentar, name))
    print("  Theme erstellt:", name)

def main(themes="/usr/share/themes", quelle="/usr/share/themes"):
    """hanse-theme.py [ZIELORDNER] [ARC-QUELLE] – beide Standard: /usr/share/themes"""
    os.makedirs(themes, exist_ok=True)
    for v in VARIANTEN:
        erzeuge(*v, themes=themes, quelle=quelle)

if __name__ == "__main__":
    main(*sys.argv[1:])
