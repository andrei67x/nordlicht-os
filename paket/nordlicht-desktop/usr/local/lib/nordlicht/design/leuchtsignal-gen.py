#!/usr/bin/env python3
"""Nordlicht-Designsprache „Leuchtsignal“ – legt sich über die Nordlicht-GTK-Themes.

Lebhaft und ausdrucksstark: kräftige Akzente mit Verlauf, Glas und Tiefe, leuchtender
Fokusring, 8/12/18-px-Radien, Space Grotesk für Überschriften. Jeder Look füllt nur die
Farbrollen aus designsprache/rollen.json – Formen, Schatten und Bewegung sind überall gleich.

Für jeden Look:
  * GTK 3/4: leuchtsignal.css wird ans Theme angehängt (hell und dunkel)
  * xfwm4:   neue Fensterleisten mit Ampel-Knöpfen (1×, 1,5× und 2× für HiDPI)
  * Plank:   Dock aus getöntem Glas

Aufruf: leuchtsignal-gen.py THEMES_DIR [--rollen rollen.json] [--plank PLANK_THEMES_DIR]
"""
import argparse
import colorsys
import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

MARKE_START = "/* ==== Nordlicht Leuchtsignal ==== */"
MARKE_ENDE = "/* ==== Ende Leuchtsignal ==== */"


# ------------------------------------------------------------------ Farben ---
def hx(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def hexs(c):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in c[:3])


def mischen(a, b, t):
    a, b = hx(a), hx(b)
    return hexs(tuple(x + (y - x) * t for x, y in zip(a, b)))


def hell(c, t):
    r, g, b = (v / 255 for v in hx(c))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = max(0.0, min(1.0, l + t))
    return hexs(tuple(v * 255 for v in colorsys.hls_to_rgb(h, l, s)))


def leuchtend(c):
    """Akzent für den Verlaufsstart: etwas heller und gesättigter."""
    r, g, b = (v / 255 for v in hx(c))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return hexs(tuple(v * 255 for v in colorsys.hls_to_rgb(h - 0.015, min(0.66, l + 0.1), min(1.0, s * 1.15 + 0.05))))


def rgba(c, a):
    r, g, b = hx(c)
    return f"rgba({r}, {g}, {b}, {a})"


# -------------------------------------------------------------------- CSS ---
def css_gtk3(r, kat):
    dunkel = r["modus"] == "dunkel"
    akz, akz_h = r["akzent"], r["akzent_hell"]
    akz_start = leuchtend(akz)
    ring = akz_h if dunkel else akz
    karte_glas = rgba(r["karte"], 0.94 if not dunkel else 0.92)
    schatten = "rgba(5, 12, 24, 0.45)" if dunkel else "rgba(15, 35, 60, 0.18)"
    leiste_glas = rgba(r["leiste"], 0.9)
    knopf_hover = rgba(r["text"], 0.07)
    fehler = "#dc2626"
    seite = mischen(r['flaeche'], akz, 0.05) if not dunkel else mischen(r['flaeche'], '#000000', 0.12)
    if r.get("tapete_hell"):
        desk_text, desk_schatten = "#1f2a33", "0 0 4px rgba(255,255,255,0.95), 0 1px 2px rgba(255,255,255,0.8)"
    else:
        desk_text, desk_schatten = "#ffffff", "0 1px 3px rgba(0,0,0,0.85), 0 0 8px rgba(0,0,0,0.45)"
    return f"""
{MARKE_START}
/* Farbrollen – jeder Look füllt nur diese */
@define-color nl_flaeche {r['flaeche']};
@define-color nl_karte {r['karte']};
@define-color nl_text {r['text']};
@define-color nl_leise {r['leise']};
@define-color nl_linie {r['linie']};
@define-color nl_akzent {akz};
@define-color nl_akzent_hell {akz_h};
@define-color nl_auf_akzent {r['auf_akzent']};
@define-color nl_leiste {r['leiste']};
@define-color nl_leiste_text {r['leiste_text']};
@define-color nl_erfolg #22c55e;
@define-color nl_warnung #f59e0b;
@define-color nl_fehler {fehler};
@define-color nl_info #38bdf8;
@define-color accent_color {akz};
@define-color accent_bg_color {akz};
@define-color accent_fg_color {r['auf_akzent']};

/* Überschriften: Space Grotesk */
.title, headerbar .title, .titlebar .title, .dialog-vbox .heading, label.heading, .large-title,
.nl-titel {{ font-family: "Space Grotesk", "Inter", sans-serif; font-weight: 700; }}
headerbar .title, .titlebar .title {{ letter-spacing: 0.01em; }}
.nl-zahl, .monospace {{ font-family: "IBM Plex Mono", "DejaVu Sans Mono", monospace; }}

/* ---------- Knöpfe ---------- */
button {{
  border-radius: 10px;
  min-height: 24px;
  padding: 5px 12px;
  transition: all 160ms cubic-bezier(0.34, 1.56, 0.64, 1);
}}
button:not(.flat):not(.titlebutton):not(.sidebar-button) {{
  background-image: linear-gradient(to bottom, {rgba('#ffffff', 0.10 if dunkel else 0.55)}, {rgba('#ffffff', 0.0)});
  box-shadow: inset 0 1px {rgba('#ffffff', 0.08 if dunkel else 0.6)}, 0 1px 2px {rgba('#000000', 0.18 if dunkel else 0.06)};
}}
button:hover:not(:disabled) {{ box-shadow: inset 0 1px {rgba('#ffffff', 0.1 if dunkel else 0.6)}, 0 3px 10px {rgba(akz, 0.18)}; }}
button:active, button:checked {{ box-shadow: inset 0 1px 3px {rgba('#000000', 0.2)}; }}
button.flat:hover, button.image-button.flat:hover {{ background-color: {knopf_hover}; }}
button.suggested-action, button.default:not(.flat) {{
  color: {r['auf_akzent']};
  border-color: {hell(akz, -0.08)};
  background-color: {akz};
  background-image: linear-gradient(to bottom, {akz_start}, {akz});
  box-shadow: inset 0 1px {rgba('#ffffff', 0.28)}, 0 4px 14px {rgba(akz, 0.38)};
}}
button.suggested-action:hover {{ background-image: linear-gradient(to bottom, {hell(akz_start, 0.04)}, {hell(akz, 0.03)});
  box-shadow: inset 0 1px {rgba('#ffffff', 0.3)}, 0 6px 20px {rgba(akz, 0.5)}; }}
button.suggested-action:active {{ background-image: none; background-color: {hell(akz, -0.05)}; }}
button.suggested-action label, button.default label {{ color: {r['auf_akzent']}; }}
button.destructive-action {{
  color: #ffffff; border-color: #b91c1c; background-color: {fehler};
  background-image: linear-gradient(to bottom, #f05252, {fehler});
  box-shadow: inset 0 1px rgba(255,255,255,0.25), 0 4px 14px rgba(220, 38, 38, 0.35);
}}
button.destructive-action label {{ color: #ffffff; }}

/* leuchtender Fokusring */
button:focus, entry:focus, spinbutton:focus, combobox button:focus, switch:focus, scale:focus slider,
checkbutton:focus check, radiobutton:focus radio, .view:focus, row:focus {{
  outline-color: {rgba(ring, 0.55)};
  outline-width: 2px;
  outline-offset: 1px;
  -gtk-outline-radius: 11px;
}}

/* ---------- Eingabefelder ---------- */
entry, spinbutton:not(.vertical), .entry {{
  border-radius: 10px;
  min-height: 28px;
  padding-left: 10px; padding-right: 10px;
  transition: box-shadow 160ms ease-out, border-color 160ms ease-out;
}}
entry:focus, spinbutton:focus:not(.vertical) {{
  border-color: {ring};
  box-shadow: 0 0 0 3px {rgba(ring, 0.32)}, inset 0 1px 2px {rgba('#000000', 0.06)};
}}
spinbutton entry:focus {{ box-shadow: none; }}

/* ---------- Schalter, Regler, Fortschritt ---------- */
switch {{ border-radius: 999px; min-height: 22px; min-width: 42px; }}
switch:checked {{
  background-color: {akz}; border-color: {hell(akz, -0.06)};
  background-image: linear-gradient(to right, {akz_start}, {akz});
  box-shadow: 0 0 10px {rgba(ring, 0.45)};
}}
switch slider {{ border-radius: 999px; min-width: 20px; min-height: 20px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.3); background-image: linear-gradient(to bottom, #ffffff, #eef2f7); border: none; }}
scale trough, progressbar trough {{ border-radius: 999px; }}
scale highlight, progressbar progress {{
  border-radius: 999px;
  background-image: linear-gradient(to right, {akz_start}, {akz});
  box-shadow: 0 0 8px {rgba(ring, 0.45)};
  border-color: transparent;
}}
scale slider {{ border-radius: 999px; box-shadow: 0 1px 4px rgba(0,0,0,0.25); }}
scale slider:hover {{ box-shadow: 0 0 0 4px {rgba(ring, 0.25)}, 0 1px 4px rgba(0,0,0,0.25); }}
levelbar block.filled {{ background-color: {akz}; border-radius: 4px; }}

/* ---------- Listen & Auswahl ---------- */
.view:selected, .view text:selected, iconview:selected, treeview.view:selected,
list row:selected, row:selected, flowboxchild:selected, label:selected,
.sidebar row:selected, placessidebar row:selected {{
  background-color: {akz};
  background-image: linear-gradient(to right, {akz_start}, {akz});
  color: {r['auf_akzent']};
}}
row:selected label, row:selected image, placessidebar row:selected label, .sidebar row:selected label {{ color: {r['auf_akzent']}; }}
/* Seitenleisten (Thunar, Dateidialog): getönte Fläche statt dunklem Block,
   Zeilen flach und durchgehend – keine Pillen (Baumansicht rundet sonst jede Zelle einzeln) */
placessidebar, placessidebar list, .sidebar, .sidebar list, .thunar placessidebar viewport,
window.thunar .sidebar, window.thunar .sidebar scrolledwindow, window.thunar .sidebar viewport,
window.thunar .sidebar treeview.view, window.thunar .sidebar treeview.view:hover,
window.thunar .sidebar treeview.view:backdrop {{
  background-color: {seite};
  background-image: none;
  color: {r['text']};
  border-radius: 0;
}}
window.thunar .sidebar treeview.view:selected, window.thunar .sidebar treeview.view:selected:hover,
window.thunar .sidebar treeview.view:selected:focus {{
  background-color: {akz};
  background-image: none;
  color: {r['auf_akzent']};
  border-radius: 0;
}}
window.thunar .sidebar treeview.view:selected:backdrop {{ background-color: {rgba(akz, 0.75)}; color: {r['auf_akzent']}; }}
window.thunar .sidebar treeview.view header button, window.thunar .sidebar treeview.view.expander,
window.thunar .sidebar treeview.view.separator {{ color: {r['leise']}; background-color: transparent; }}
window.thunar .sidebar treeview.view:disabled {{ color: {r['leise']}; }}
window.thunar paned > separator {{ background-color: {r['linie']}; background-image: none; min-width: 1px; }}
placessidebar row label, .sidebar row label {{ color: {r['text']}; }}
placessidebar row:selected label, .sidebar row:selected label {{ color: {r['auf_akzent']}; }}
placessidebar row, .sidebar row, list.navigation-sidebar row {{ border-radius: 0; }}
placessidebar row:hover:not(:selected), .sidebar row:hover:not(:selected) {{ background-color: {knopf_hover}; }}
treeview.view, treeview.view:selected, treeview.view:hover {{ border-radius: 0; }}
treeview.view {{ -GtkTreeView-horizontal-separator: 8; }}
treeview.view:hover:not(:selected) {{ background-color: {rgba(akz, 0.08)}; }}
iconview {{ border-radius: 10px; }}
flowboxchild {{ border-radius: 12px; }}

/* ---------- Menüs, Popover, Tooltips: Glas ---------- */
menu, .menu, .context-menu {{
  padding: 6px 0;
  border-radius: 12px;
  background-color: {karte_glas};
  border: 1px solid {rgba(r['linie'], 0.9)};
}}
.csd menu, .csd .menu, .csd .context-menu {{ border-radius: 12px; }}
menu menuitem, .menu menuitem, .context-menu menuitem {{
  min-height: 22px; padding: 5px 12px; margin: 1px 6px; border-radius: 8px;
}}
menu menuitem:hover, .menu menuitem:hover, .context-menu menuitem:hover {{
  color: {r['auf_akzent']};
  background-color: {akz};
  background-image: linear-gradient(to right, {akz_start}, {akz});
}}
menu menuitem:hover label, menu menuitem:hover accelerator, menu menuitem:hover arrow {{ color: {r['auf_akzent']}; }}
menu separator {{ margin: 5px 10px; background-color: {rgba(r['linie'], 0.9)}; }}
/* Auswahllisten (z.B. Auflösung): als Liste unter dem Feld statt Menü mit Leerfläche darüber */
combobox {{ -GtkComboBox-appears-as-list: 1; }}
combobox window.popup, combobox window.popup scrolledwindow, combobox window.popup treeview.view {{
  background-color: {r['karte']}; color: {r['text']};
}}
combobox window.popup {{ border: 1px solid {r['linie']}; border-radius: 8px; }}
combobox window.popup treeview.view {{ padding: 4px 6px; }}
combobox window.popup treeview.view:hover {{ background-color: {rgba(akz, 0.12)}; }}
combobox window.popup treeview.view:selected {{ background-color: {akz}; color: {r['auf_akzent']}; }}
popover, popover.background {{
  border-radius: 14px;
  background-color: {karte_glas};
  border: 1px solid {rgba(r['linie'], 0.9)};
  box-shadow: 0 10px 30px {schatten};
}}
popover modelbutton, popover.menu modelbutton {{ border-radius: 8px; }}
popover modelbutton:hover {{ background-color: {akz}; color: {r['auf_akzent']}; }}
tooltip, tooltip.background {{
  border-radius: 8px;
  background-color: {rgba('#0b1422', 0.92)};
  border: 1px solid {rgba('#ffffff', 0.08)};
  color: #f2f6fb;
}}
tooltip label {{ color: #f2f6fb; }}

/* ---------- Kopfzeilen, Reiter, Dialoge ---------- */
headerbar {{
  min-height: 38px;
  box-shadow: inset 0 -2px {rgba(ring, 0.55)};
}}
notebook > header tab {{ border-radius: 8px 8px 0 0; padding: 4px 12px; }}
notebook > header.top tab:checked {{ box-shadow: inset 0 -3px {ring}; }}
notebook > header.top tab:checked label {{ font-weight: 600; }}
stackswitcher button:checked, .linked button:checked {{
  background-image: linear-gradient(to bottom, {akz_start}, {akz}); color: {r['auf_akzent']};
}}
stackswitcher button:checked label {{ color: {r['auf_akzent']}; }}
messagedialog .titlebar, messagedialog.csd .titlebar {{ box-shadow: none; }}
infobar.info > revealer > box {{ border-radius: 10px; }}
frame > border, .frame {{ border-radius: 12px; }}
scrollbar slider {{ border-radius: 999px; min-width: 6px; min-height: 6px; }}
scrollbar slider:hover {{ background-color: {rgba(akz, 0.7)}; }}

/* ---------- XFCE-Leiste (Menüleiste oben) ---------- */
.xfce4-panel.background, .xfce4-panel.panel {{
  background-color: {leiste_glas};
  box-shadow: inset 0 -1px {rgba(r['akzent_hell'], 0.55)};
}}
.xfce4-panel.background button, .xfce4-panel.panel button {{
  border-radius: 8px; padding: 1px 7px; background-image: none; box-shadow: none; border-color: transparent;
}}
.xfce4-panel.background button:hover, .xfce4-panel.panel button:hover {{ background-color: {rgba(r['leiste_text'], 0.12)}; }}
.xfce4-panel.background button:checked, .xfce4-panel.panel button:checked {{
  background-color: {rgba(r['akzent_hell'], 0.28)}; box-shadow: inset 0 -2px {r['akzent_hell']};
}}
.xfce4-panel.background label, .xfce4-panel.background image,
.xfce4-panel.panel label, .xfce4-panel.panel image {{ color: {r['leiste_text']}; }}
/* Menüs, die aus der Leiste aufgehen (Systemmenü am Logo): Text wie in normalen Menüs,
   nicht die helle Leistenschrift */
menu menuitem label, .menu menuitem label, .context-menu menuitem label,
.xfce4-panel.background menu menuitem label, .xfce4-panel.panel menu menuitem label {{ color: {r['text']}; }}
menu menuitem:disabled label, .xfce4-panel.background menu menuitem:disabled label,
.xfce4-panel.panel menu menuitem:disabled label {{ color: {r['leise']}; }}
menu menuitem:hover label, .xfce4-panel.background menu menuitem:hover label,
.xfce4-panel.panel menu menuitem:hover label {{ color: {r['auf_akzent']}; }}

/* Whisker-Menü */
#whiskermenu-window, .whiskermenu-window {{ border-radius: 16px; }}
.whiskermenu .categories button:checked {{
  background-image: linear-gradient(to right, {akz_start}, {akz}); color: {r['auf_akzent']};
}}
/* Logo-Knopf oben links: nur das Logo (ist selbst eine Kachel), Hof erst beim Darüberfahren */
#whiskermenu-button {{ background-image: none; background-color: transparent; padding: 1px 5px; }}
#whiskermenu-button:hover {{ background-color: {rgba(r['leiste_text'], 0.12)}; }}
#whiskermenu-button:checked {{ background-color: {rgba(r['akzent_hell'], 0.28)}; box-shadow: inset 0 -2px {r['akzent_hell']}; }}

/* Benachrichtigungen (xfce4-notifyd) */
#XfceNotifyWindow {{
  border-radius: 16px;
  background-color: {rgba(r['karte'], 0.95)};
  border: 1px solid {rgba(r['linie'], 0.9)};
  box-shadow: inset 4px 0 {ring};
}}
#XfceNotifyWindow label#summary {{ font-family: "Space Grotesk", "Inter", sans-serif; font-weight: 700; }}
#XfceNotifyWindow progressbar progress {{ background-image: linear-gradient(to right, {akz_start}, {akz}); }}

/* Anmeldebildschirm (lightdm-gtk-greeter) */
#login_window, #restart_dialog, #shutdown_dialog {{
  border-radius: 22px;
  background-color: {rgba(r['karte'], 0.9)};
  border: 1px solid {rgba('#ffffff', 0.1 if dunkel else 0.8)};
  box-shadow: 0 24px 70px rgba(0, 0, 0, 0.5);
}}
#login_window #content_frame {{ padding: 26px 30px 12px; background-color: transparent; }}
#login_window #buttonbox_frame {{ padding: 6px 30px 24px; background-color: transparent; border-style: none; }}
#login_window #login_button {{
  color: {r['auf_akzent']}; background-image: linear-gradient(to bottom, {akz_start}, {akz});
  border-radius: 12px; box-shadow: 0 6px 18px {rgba(akz, 0.45)};
}}
#login_window entry {{ min-height: 34px; }}
#panel_window {{ background-color: {rgba(r['leiste'], 0.75)}; color: {r['leiste_text']}; box-shadow: inset 0 -1px {rgba(r['akzent_hell'], 0.5)}; }}
#panel_window label, #panel_window menubar > menuitem {{ color: {r['leiste_text']}; }}

/* Schreibtisch-Symbole: Beschriftung ohne Kasten, mit Schatten wie am Mac
   (helle Hintergründe: dunkle Schrift mit hellem Schein, sonst weiß mit dunklem Schatten) */
XfdesktopIconView.view.label, XfdesktopIconView.view.label:backdrop {{
  background-color: transparent; border-radius: 6px;
  color: {desk_text}; text-shadow: {desk_schatten};
}}
XfdesktopIconView.view.label:selected, XfdesktopIconView.view.label:selected:backdrop {{
  background-color: {rgba(akz, 0.85)}; color: #ffffff; text-shadow: none;
}}
XfdesktopIconView.view:active, XfdesktopIconView.view:selected {{
  border-radius: 10px; background-color: {rgba(akz, 0.75)}; color: #ffffff;
}}
{MARKE_ENDE}
"""


# --------------------------------------------------------------- Themes ---
def css_anhaengen(datei, css):
    if not datei.exists():
        return False
    alt = datei.read_text(encoding="utf-8")
    if MARKE_START in alt:
        alt = alt.split(MARKE_START)[0].rstrip() + "\n"
    datei.write_text(alt + css, encoding="utf-8")
    return True


def dunkle_rollen(look_id, r, alle):
    """Farbrollen für gtk-dark.css: was Programme bekommen, die die dunkle Variante wollen –
    vor allem die Menüleiste (dark-mode) mit Systemmenü, Kalender, Lautstärke & Co.
    Dunkle Looks bleiben, wie sie sind; zu einem hellen Look passt seine Dunkel-Variante
    (hanse → hanse-dunkel), sonst wird sie aus der Menüleisten- bzw. Textfarbe abgeleitet."""
    if r["modus"] == "dunkel":
        return r
    if f"{look_id}-dunkel" in alle:
        # Menüleiste und Schreibtisch bleiben wie im hellen Look
        return dict(alle[f"{look_id}-dunkel"], **{k: r[k] for k in ("leiste", "leiste_text", "leiste_dunkel", "tapete_hell")})
    basis = r["leiste"] if r.get("leiste_dunkel") else mischen(r["text"], "#000000", 0.25)
    flaeche = mischen(basis, "#000000", 0.18)
    text = r["leiste_text"] if r.get("leiste_dunkel") else "#eef2f6"
    return dict(r, modus="dunkel", flaeche=flaeche, karte=mischen(basis, "#ffffff", 0.07),
                linie=mischen(basis, "#ffffff", 0.16), text=text, leise=mischen(text, basis, 0.32),
                akzent=r["akzent_hell"] if r.get("leiste_dunkel") else r["akzent"],
                akzent_hell=hell(r["akzent_hell"], 0.08), papirus="Papirus-Dark")


def gtk_themes(themes, look_id, r, kat, r_dunkel=None):
    ziel = themes / r["theme"]
    if r["theme"] == "Arc":   # Klassik: eigene Kopie, Arc selbst bleibt unverändert
        ziel = themes / "Nordlicht-Klassik"
        if not ziel.exists():
            quelle = themes / "Arc"
            if not quelle.exists():
                quelle = Path("/usr/share/themes/Arc")
            shutil.copytree(quelle, ziel, symlinks=True)
            idx = ziel / "index.theme"
            if idx.exists():
                idx.write_text(idx.read_text().replace("Name=Arc", "Name=Nordlicht-Klassik")
                               .replace("GtkTheme=Arc", "GtkTheme=Nordlicht-Klassik")
                               .replace("MetacityTheme=Arc", "MetacityTheme=Nordlicht-Klassik"))
    if not ziel.exists():
        print(f"  ! Theme fehlt: {ziel.name} – übersprungen")
        return None
    css = {"gtk.css": css_gtk3(r, kat), "gtk-dark.css": css_gtk3(r_dunkel or r, kat)}
    n = 0
    for unter in ("gtk-3.0", "gtk-4.0"):
        for datei in ("gtk.css", "gtk-dark.css"):
            n += css_anhaengen(ziel / unter / datei, css[datei])
    print(f"  {ziel.name}: Leuchtsignal in {n} CSS-Dateien")
    return ziel


# ------------------------------------------------------------------ xfwm4 ---
def _ss(w, h, f=4):
    return Image.new("RGBA", (w * f, h * f), (0, 0, 0, 0)), f


def _runter(im, w, h):
    # Box-Filter (Mittelwert der Teilpixel): saubere Kantenglättung ohne die hellen/dunklen
    # Ringe, die LANCZOS an harten Kanten erzeugt (sah an den Ampel-Knöpfen „ausgefranst“ aus)
    f = im.width // w
    if f >= 1 and im.width == w * f and im.height == h * f:
        return im.reduce(f)
    return im.resize((w, h), Image.BOX)


AMPEL = {"close": ("#ff6159", "#e0443e"), "hide": ("#ffbd2e", "#dea123"), "maximize": ("#28c941", "#1aab29")}


def knopf(art, zustand, faktor, titel_h, leiste, dunkel_leiste):
    """Ampel-Knopf: gestochen scharfer Kreis mit leichtem Verlauf, beim Überfahren mit Zeichen.
    Mitte und Rand liegen auf ganzen Pixeln (gerade Breite, ganzzahliger Radius) – sonst wird
    jede Kante zur Hälfte gedeckt und wirkt unscharf."""
    w, h = 2 * round(11 * faktor), titel_h
    im, f = _ss(w, h)
    d = ImageDraw.Draw(im)
    r = round(6 * faktor) * f
    cx, cy = (w // 2) * f, (h // 2) * f
    if zustand == "inactive":
        farbe = (hx("#ffffff") + (70,)) if dunkel_leiste else (hx("#2f3a48") + (55,))
        d.ellipse([cx - r, cy - r, cx + r - 1, cy + r - 1], fill=farbe)
        return _runter(im, w, h)
    a, b = AMPEL[art]
    if zustand == "pressed":
        a, b = hell(a, -0.12), hell(b, -0.12)
    # Verlauf als Maske auf einen exakten Kreis
    verlauf = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dv = ImageDraw.Draw(verlauf)
    for i in range(2 * r):
        dv.line([(cx - r, cy - r + i), (cx + r, cy - r + i)], fill=hx(mischen(a, b, i / (2 * r))) + (255,))
    maske = Image.new("L", im.size, 0)
    ImageDraw.Draw(maske).ellipse([cx - r, cy - r, cx + r - 1, cy + r - 1], fill=255)
    im.paste(verlauf, (0, 0), maske)
    # feine, dunklere Innenkante (deckend, nur 1 Pixel breit – kein Halbtransparenz-Kranz)
    kante = Image.new("L", im.size, 0)
    dk = ImageDraw.Draw(kante)
    dk.ellipse([cx - r, cy - r, cx + r - 1, cy + r - 1], fill=255)
    dk.ellipse([cx - r + f, cy - r + f, cx + r - 1 - f, cy + r - 1 - f], fill=0)
    im.paste(Image.new("RGBA", im.size, hx(hell(b, -0.18)) + (255,)), (0, 0), kante.point(lambda v: v * 0.55))
    d = ImageDraw.Draw(im)
    if zustand in ("prelight", "pressed"):
        zc = (90, 25, 15, 230) if art == "close" else (110, 70, 0, 230) if art == "hide" else (0, 85, 15, 230)
        lw = max(f, round(1.4 * faktor) * f)
        k = r * 0.40
        if art == "close":
            d.line([(cx - k, cy - k), (cx + k, cy + k)], fill=zc, width=lw)
            d.line([(cx - k, cy + k), (cx + k, cy - k)], fill=zc, width=lw)
        elif art == "hide":
            d.line([(cx - k * 1.15, cy), (cx + k * 1.15, cy)], fill=zc, width=lw)
        else:
            d.line([(cx - k * 1.15, cy), (cx + k * 1.15, cy)], fill=zc, width=lw)
            d.line([(cx, cy - k * 1.15), (cx, cy + k * 1.15)], fill=zc, width=lw)
    return _runter(im, w, h)


def leiste_streifen(breite, titel_h, leiste, linie, aktiv, ecke=None, faktor=1.0):
    """Titelleisten-Stück; ecke='links'/'rechts' für die runden oberen Ecken."""
    im, f = _ss(breite, titel_h)
    d = ImageDraw.Draw(im)
    oben, unten = hx(hell(leiste, 0.035)), hx(leiste)
    for y in range(titel_h * f):
        t = y / (titel_h * f)
        c = tuple(round(o + (u - o) * t) for o, u in zip(oben, unten))
        d.line([(0, y), (breite * f, y)], fill=c + (255,))
    # Leuchtlinie unten (aktiv) bzw. feine Linie (inaktiv) und Lichtkante oben – auf die Leiste
    # gemischt, nicht als halbdurchsichtige Pixel: xfwm4 macht jedes nicht ganz deckende Pixel der
    # Leiste zum Loch, dann schien dort eine Linie Hintergrundbild zwischen Leiste und Fenster durch
    lh = round(2 * faktor * f) if aktiv else round(1 * faktor * f)
    lc = hx(linie) + ((235,) if aktiv else (110,))
    auflage = Image.new("RGBA", im.size, (0, 0, 0, 0))
    da = ImageDraw.Draw(auflage)
    da.rectangle([0, titel_h * f - lh, breite * f, titel_h * f], fill=lc)
    da.rectangle([0, 0, breite * f, max(1, round(faktor * f)) - 1], fill=(255, 255, 255, 40))
    im = Image.alpha_composite(im, auflage)
    if ecke:
        r = round(10 * faktor * f)
        maske = Image.new("L", im.size, 0)
        dm = ImageDraw.Draw(maske)
        if ecke == "links":
            dm.rounded_rectangle([0, 0, breite * f + r, titel_h * f + r], r, fill=255)
        else:
            dm.rounded_rectangle([-r, 0, breite * f - 1, titel_h * f + r], r, fill=255)
        im.putalpha(Image.composite(im.getchannel("A"), Image.new("L", im.size, 0), maske))
    return _runter(im, breite, titel_h)


def xfwm(ziel_theme, look_id, r, faktor, suffix=""):
    dunkel_leiste = r.get("leiste_dunkel", r["modus"] == "dunkel")
    leiste = r["leiste"] if r["leiste"] else r["flaeche"]
    ring = r["akzent_hell"] if dunkel_leiste else r["akzent"]
    titel_h = round(32 * faktor)
    wurzel = ziel_theme.parent / (ziel_theme.name + suffix) if suffix else ziel_theme
    d = wurzel / "xfwm4"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    if suffix:
        (wurzel / "index.theme").write_text(
            f"[Desktop Entry]\nType=X-GNOME-Metatheme\nName={wurzel.name}\n\n[X-GNOME-Metatheme]\nGtkTheme={ziel_theme.name}\n", encoding="utf-8")
    for zust in ("active", "inactive"):
        aktiv = zust == "active"
        lin = ring if aktiv else (r["leiste_text"] if dunkel_leiste else r["linie"])
        streifen = leiste_streifen(4, titel_h, leiste, lin, aktiv, faktor=faktor)
        for i in range(1, 6):
            streifen.save(d / f"title-{i}-{zust}.png")
        ecke_b = round(10 * faktor)
        leiste_streifen(ecke_b, titel_h, leiste, lin, aktiv, "links", faktor).save(d / f"top-left-{zust}.png")
        leiste_streifen(ecke_b, titel_h, leiste, lin, aktiv, "rechts", faktor).save(d / f"top-right-{zust}.png")
        rand = hx(hell(leiste, -0.04 if not dunkel_leiste else 0.06)) + (255,)
        b = max(1, round(faktor))
        for teil, gr in (("left", (b, 4)), ("right", (b, 4)), ("bottom", (4, b)), ("bottom-left", (b, b)), ("bottom-right", (b, b))):
            Image.new("RGBA", gr, rand).save(d / f"{teil}-{zust}.png")
    for art in ("close", "hide", "maximize"):
        for zust in ("active", "inactive", "prelight", "pressed"):
            img = knopf(art, zust, faktor, titel_h, leiste, dunkel_leiste)
            img.save(d / f"{art}-{zust}.png")
            if art == "maximize":
                img.save(d / f"maximize-toggled-{zust}.png")
    leer = Image.new("RGBA", (round(16 * faktor), titel_h), (0, 0, 0, 0))
    for art in ("menu", "shade", "stick"):
        for zust in ("active", "inactive", "prelight", "pressed"):
            leer.save(d / f"{art}-{zust}.png")
            leer.save(d / f"{art}-toggled-{zust}.png")
    text_a = r["leiste_text"]
    text_i = mischen(r["leiste_text"], leiste, 0.45)
    (d / "themerc").write_text(f"""# Nordlicht Leuchtsignal – Fensterleisten ({look_id}{suffix})
button_offset={round(8 * faktor)}
button_spacing={round(2 * faktor)}
show_app_icon=false
full_width_title=true
title_alignment=center
title_shadow_active=false
title_shadow_inactive=false
title_vertical_offset_active=0
title_vertical_offset_inactive=0
active_text_color={text_a}
inactive_text_color={text_i}
shadow_delta_height=4
shadow_delta_width=4
shadow_delta_x=0
shadow_delta_y=-6
shadow_opacity=45
frame_border_top=0
maximized_offset=0
""", encoding="utf-8")


# ------------------------------------------------------------------ Plank ---
def plank(ziel, name, r):
    dunkel = r["modus"] == "dunkel" or r.get("leiste_dunkel")
    basis = r["leiste"] if dunkel else r["karte"]
    rr, gg, bb = hx(basis)
    ar, ag, ab = hx(r["akzent_hell"])
    lr, lg, lb = (255, 255, 255) if dunkel else hx(r["linie"])
    d = ziel / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "dock.theme").write_text(f"""#Nordlicht Leuchtsignal – Dock aus getöntem Glas
[PlankTheme]
TopRoundness=5
BottomRoundness=5
LineWidth=1
OuterStrokeColor=0;;0;;0;;{25 if not dunkel else 70}
FillStartColor={rr};;{gg};;{bb};;{200 if dunkel else 215}
FillEndColor={rr};;{gg};;{bb};;{185 if dunkel else 200}
InnerStrokeColor={lr};;{lg};;{lb};;{40 if dunkel else 120}

[PlankDockTheme]
HorizPadding=4
TopPadding=4
BottomPadding=4
ItemPadding=6
IndicatorSize=4
IconShadowSize=2
UrgentBounceHeight=1.66666666666667
LaunchBounceHeight=0.625
FadeOpacity=1
ClickTime=300
UrgentBounceTime=600
LaunchBounceTime=600
ActiveTime=300
SlideTime=300
FadeTime=250
HideTime=150
GlowSize=30
GlowTime=10000
GlowPulseTime=2000
UrgentHueShift=150
ItemMoveTime=450
CascadeHide=true
""", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("themes")
    ap.add_argument("--rollen", default="/usr/share/nordlicht/designsprache/rollen.json")
    ap.add_argument("--plank", default=None)
    a = ap.parse_args()
    rollen = json.loads(Path(a.rollen).read_text(encoding="utf-8"))
    kat = {k: v for k, v in rollen["kategorien"].items() if not k.startswith("_")}
    themes = Path(a.themes)
    for look_id, r in rollen["looks"].items():
        ziel = gtk_themes(themes, look_id, r, kat, dunkle_rollen(look_id, r, rollen["looks"]))
        if ziel is None:
            continue
        xfwm(ziel, look_id, r, 1.0)
        xfwm(ziel, look_id, r, 1.5, "-hdpi")
        xfwm(ziel, look_id, r, 2.0, "-xhdpi")
        if a.plank:
            plank(Path(a.plank), ziel.name, r)


if __name__ == "__main__":
    main()
