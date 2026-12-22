#!/usr/bin/env python3
"""Nordlicht-Designsprachen „Kai“ und „Seezeichen“ – legen sich über die Nordlicht-GTK-Themes.

Kai (nah an Debian/GNOME): ruhig und frontal. Einzige Tiefe ist die Kaikante – eine dunklere
Unterkante an Knöpfen, Karten und Dock. Radien 8/10, IBM Plex Sans, Fensterknöpfe rechts als
flache runde Knöpfe.

Seezeichen (nah an Ubuntu): klare Zeichen im Fahrwasser. Pillen-Knöpfe, weiche Schatten, Radien
12/16, Rubik, Fensterknöpfe links als Seezeichen (Backbordrot, Gelb, Steuerbordgrün), Dock aus Glas.

Jeder Look füllt nur die Farbrollen aus designsprache/rollen.json, die Formen kommen aus „sprachen“.

Für jeden Look:
  * GTK 3/4: Sprach-CSS wird ans Theme angehängt (gtk.css und gtk-dark.css)
  * xfwm4:   Fensterleisten in der Farbe der Fensterköpfe (1×, 1,5× und 2× für HiDPI)
  * Plank:   Dock der Sprache

Aufruf: sprachen-gen.py THEMES_DIR [--rollen rollen.json] [--plank PLANK_THEMES_DIR]
"""
import argparse
import colorsys
import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

MARKE_START = "/* ==== Nordlicht Designsprache ==== */"
MARKE_ENDE = "/* ==== Ende Designsprache ==== */"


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


def rgba(c, a):
    r, g, b = hx(c)
    return f"rgba({r}, {g}, {b}, {a})"


def px(v):
    return "999px" if v >= 999 else f"{v}px"


# -------------------------------------------------------------------- CSS ---
def css_gtk(r, sp):
    dunkel = r["modus"] == "dunkel"
    kai = sp.get("kaikante", False)
    akz, akz_h = r["akzent"], r["akzent_hell"]
    akz_d = hell(akz, -0.12)
    ring = akz_h if dunkel else akz
    fehler = "#e01b24" if dunkel else "#c01c28"
    kante = r.get("kante") or mischen(r["flaeche"], r["text"], 0.22)
    knopf_flaeche = (mischen(r["karte"], r["text"], 0.05 if kai else 0.08) if not dunkel
                     else mischen(r["karte"], "#ffffff", 0.07 if kai else 0.09))
    knopf_hover = mischen(knopf_flaeche, r["text"], 0.06)
    schatten = "rgba(0, 0, 0, 0.5)" if dunkel else "rgba(18, 43, 69, 0.18)"
    kr, fr, mr, kar = px(sp["knopf_radius"]), px(sp["feld_radius"]), px(sp["menue_radius"]), px(sp["karten_radius"])
    titel, text = sp["titel"], sp["text"]
    if r.get("tapete_hell"):
        desk_text, desk_schatten = "#1f2a33", "0 0 4px rgba(255,255,255,0.95), 0 1px 2px rgba(255,255,255,0.8)"
    else:
        desk_text, desk_schatten = "#ffffff", "0 1px 3px rgba(0,0,0,0.85), 0 0 8px rgba(0,0,0,0.45)"

    if kai:
        # Kaikante: flache Fläche, darunter eine 2-px-Kante in dunklerem Ton
        knopf = f"""
button:not(.flat):not(.titlebutton):not(.sidebar-button):not(.image-button):not(.toggle):not(.suggested-action):not(.destructive-action) {{
  background-image: none; background-color: {knopf_flaeche};
  border: 1px solid {kante}; box-shadow: 0 2px {kante};
}}
button:not(.flat):not(.titlebutton):not(.suggested-action):not(.destructive-action):hover {{ background-image: none; background-color: {knopf_hover}; }}
button:not(.flat):not(.titlebutton):not(.suggested-action):active, button:not(.flat):not(.titlebutton):not(.suggested-action):checked {{
  background-image: none; box-shadow: inset 0 2px {rgba('#000000', 0.12)}; }}
button.suggested-action, button.default:not(.flat) {{
  color: {r['auf_akzent']}; background-image: none; background-color: {akz};
  border: 1px solid {akz_d}; box-shadow: 0 2px {akz_d};
}}
button.suggested-action:hover {{ background-color: {hell(akz, 0.04)}; }}
button.suggested-action:active {{ background-color: {akz_d}; box-shadow: inset 0 2px {rgba('#000000', 0.18)}; }}
button.destructive-action {{
  color: #ffffff; background-image: none; background-color: {fehler};
  border: 1px solid {hell(fehler, -0.12)}; box-shadow: 0 2px {hell(fehler, -0.12)};
}}"""
        kopf_linie = f"box-shadow: inset 0 -1px {r['linie']};"
        reiter = f"notebook > header.top tab:checked {{ box-shadow: inset 0 -3px {akz}; }}"
        karte_kante = f"box-shadow: 0 2px {kante};"
    else:
        knopf = f"""
button:not(.flat):not(.titlebutton):not(.sidebar-button):not(.image-button):not(.toggle):not(.suggested-action):not(.destructive-action) {{
  background-image: none; background-color: {knopf_flaeche}; border-color: transparent; box-shadow: none;
}}
button.text-button:not(.flat):not(.titlebutton), button.suggested-action, button.destructive-action {{ border-radius: {kr}; padding-left: 16px; padding-right: 16px; }}
button.image-button:not(.titlebutton) {{ border-radius: 999px; }}
.linked > button, .linked > button.text-button, .linked.vertical > button {{ border-radius: 0; }}
.linked:not(.vertical) > button:first-child {{ border-radius: 12px 0 0 12px; }}
.linked:not(.vertical) > button:last-child {{ border-radius: 0 12px 12px 0; }}
.linked:not(.vertical) > button:only-child {{ border-radius: 12px; }}
button:not(.flat):not(.titlebutton):not(.suggested-action):not(.destructive-action):hover {{ background-image: none; background-color: {knopf_hover}; }}
button.suggested-action, button.default:not(.flat) {{
  color: {r['auf_akzent']}; background-image: none; background-color: {akz}; border-color: transparent;
  box-shadow: 0 3px 10px {rgba(akz, 0.35)};
}}
button.suggested-action:hover {{ background-color: {hell(akz, 0.05)}; box-shadow: 0 4px 14px {rgba(akz, 0.45)}; }}
button.suggested-action:active {{ background-color: {akz_d}; box-shadow: none; }}
button.destructive-action {{
  color: {fehler}; background-image: none; background-color: transparent;
  border: 2px solid {fehler}; box-shadow: none;
}}
button.destructive-action:hover {{ color: #ffffff; background-color: {fehler}; }}"""
        kopf_linie = "box-shadow: none; border-bottom-color: transparent;"
        reiter = f"""notebook > header.top tab {{ border-radius: 999px; margin: 4px 2px; }}
notebook > header.top tab:checked {{ background-color: {rgba(r['text'], 0.10)}; box-shadow: none; }}"""
        karte_kante = f"box-shadow: 0 6px 18px {rgba('#000000', 0.25 if dunkel else 0.08)};"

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
@define-color nl_schalter {r['schalter']};
@define-color nl_leiste {r['leiste']};
@define-color nl_leiste_text {r['leiste_text']};
@define-color nl_erfolg #26a269;
@define-color nl_warnung #e5a50a;
@define-color nl_fehler {fehler};
@define-color accent_color {akz};
@define-color accent_bg_color {akz};
@define-color accent_fg_color {r['auf_akzent']};

/* Schrift der Sprache: {text} (Überschriften {titel}) */
.title, headerbar .title, .titlebar .title, .dialog-vbox .heading, label.heading, .large-title,
.nl-titel {{ font-family: "{titel}", "Inter", sans-serif; font-weight: 600; }}
.nl-zahl, .monospace {{ font-family: "IBM Plex Mono", "DejaVu Sans Mono", monospace; }}

/* ---------- Knöpfe ---------- */
button {{ border-radius: {px(min(sp['knopf_radius'], 12)) if kai else '12px'}; min-height: 24px; padding: 5px 12px;
  transition: background-color 120ms ease-out, box-shadow 120ms ease-out; }}
button.flat:hover, button.image-button.flat:hover {{ background-color: {rgba(r['text'], 0.08)}; }}
{knopf}
button.suggested-action label, button.default label {{ color: {r['auf_akzent']}; }}
/* gedrückte Umschalter (Hell/Dunkel/Automatisch, Reiterknöpfe): Akzentfläche, gut lesbar */
button:not(.flat):not(.titlebutton):not(.sidebar-button):not(.image-button):not(.suggested-action):not(.destructive-action):checked {{
  background-image: none; background-color: {akz}; color: {r['auf_akzent']}; border-color: {akz_d};
}}
button:checked:not(.flat):not(.titlebutton) label {{ color: {r['auf_akzent']}; }}

/* Fokus: klarer Ring in Akzentfarbe, keine Leuchteffekte */
button:focus, entry:focus, spinbutton:focus, combobox button:focus, switch:focus, scale:focus slider,
checkbutton:focus check, radiobutton:focus radio, .view:focus, row:focus {{
  outline-color: {rgba(ring, 0.6)}; outline-width: 2px; outline-offset: 1px; -gtk-outline-radius: {fr};
}}

/* ---------- Eingabefelder ---------- */
entry, spinbutton:not(.vertical), .entry {{
  border-radius: {fr}; min-height: 28px; padding-left: 10px; padding-right: 10px;
  {'border: 2px solid ' + r['linie'] + ';' if not kai else ''}
}}
entry:focus, spinbutton:focus:not(.vertical) {{ border-color: {ring}; box-shadow: 0 0 0 2px {rgba(ring, 0.25)}; }}
spinbutton entry, spinbutton entry:focus {{ border: none; box-shadow: none; }}

/* ---------- Schalter, Regler, Fortschritt ---------- */
switch {{ border-radius: 999px; min-height: 22px; min-width: 42px; }}
switch:checked {{ background-color: {r['schalter']}; background-image: none; border-color: {hell(r['schalter'], -0.08)}; }}
switch slider {{ border-radius: 999px; min-width: 20px; min-height: 20px; background-image: none; background-color: #ffffff;
  border: none; box-shadow: 0 1px 2px rgba(0,0,0,0.3); }}
check:checked, radio:checked {{ background-color: {akz}; background-image: none; border-color: {akz_d}; color: {r['auf_akzent']}; }}
check {{ border-radius: {'5px' if kai else '999px'}; }}
scale trough, progressbar trough {{ border-radius: 999px; }}
scale highlight, progressbar progress {{ border-radius: 999px; background-image: none; background-color: {akz}; border-color: transparent; }}
scale slider {{ border-radius: 999px; background-image: none; background-color: #ffffff; box-shadow: 0 1px 3px rgba(0,0,0,0.3); }}
levelbar block.filled {{ background-color: {akz}; border-radius: 4px; }}

/* ---------- Listen & Auswahl: kräftig und flach ---------- */
.view:selected, .view text:selected, iconview:selected, treeview.view:selected,
list row:selected, row:selected, flowboxchild:selected, label:selected,
.sidebar row:selected, placessidebar row:selected {{
  background-color: {akz}; background-image: none; color: {r['auf_akzent']};
}}
row:selected label, row:selected image, placessidebar row:selected label, .sidebar row:selected label {{ color: {r['auf_akzent']}; }}
/* Seitenleisten (Thunar, Dateidialog): eigene Fläche, Zeilen {'flach' if kai else 'als Pillen'} */
placessidebar, placessidebar list, .sidebar, .sidebar list, .thunar placessidebar viewport,
window.thunar .sidebar, window.thunar .sidebar scrolledwindow, window.thunar .sidebar viewport,
window.thunar .sidebar treeview.view, window.thunar .sidebar treeview.view:hover,
window.thunar .sidebar treeview.view:backdrop {{
  background-color: {r['flaeche']}; background-image: none; color: {r['text']}; border-radius: 0;
}}
window.thunar .sidebar treeview.view:selected, window.thunar .sidebar treeview.view:selected:hover,
window.thunar .sidebar treeview.view:selected:focus {{
  background-color: {akz}; background-image: none; color: {r['auf_akzent']}; border-radius: 0;
}}
window.thunar .sidebar treeview.view:selected:backdrop {{ background-color: {rgba(akz, 0.75)}; color: {r['auf_akzent']}; }}
window.thunar .sidebar treeview.view header button, window.thunar .sidebar treeview.view.expander,
window.thunar .sidebar treeview.view.separator {{ color: {r['leise']}; background-color: transparent; }}
window.thunar .sidebar treeview.view:disabled {{ color: {r['leise']}; }}
window.thunar paned > separator {{ background-color: {r['linie']}; background-image: none; min-width: 1px; }}
placessidebar row label, .sidebar row label {{ color: {r['text']}; }}
placessidebar row:selected label, .sidebar row:selected label {{ color: {r['auf_akzent']}; }}
placessidebar row, .sidebar row, list.navigation-sidebar row {{ border-radius: {'6px' if kai else '10px'}; margin: 1px 6px; }}
placessidebar row:hover:not(:selected), .sidebar row:hover:not(:selected) {{ background-color: {rgba(r['text'], 0.07)}; }}
treeview.view, treeview.view:selected, treeview.view:hover {{ border-radius: 0; }}
treeview.view {{ -GtkTreeView-horizontal-separator: 8; }}
treeview.view:hover:not(:selected) {{ background-color: {rgba(akz, 0.08)}; }}
iconview {{ border-radius: {'6px' if kai else '10px'}; }}
flowboxchild {{ border-radius: {kar}; }}

/* ---------- Menüs, Popover, Tooltips ---------- */
menu, .menu, .context-menu {{
  padding: 6px 0; border-radius: {mr}; background-color: {r['karte']}; border: 1px solid {r['linie']};
}}
.csd menu, .csd .menu, .csd .context-menu {{ border-radius: {mr}; }}
menu menuitem, .menu menuitem, .context-menu menuitem {{
  min-height: 22px; padding: 5px 12px; margin: 1px 6px; border-radius: {'6px' if kai else '8px'};
}}
menu menuitem:hover, .menu menuitem:hover, .context-menu menuitem:hover {{
  color: {r['auf_akzent']}; background-color: {akz}; background-image: none;
}}
menu menuitem:hover label, menu menuitem:hover accelerator, menu menuitem:hover arrow {{ color: {r['auf_akzent']}; }}
menu separator {{ margin: 5px 10px; background-color: {r['linie']}; }}
combobox {{ -GtkComboBox-appears-as-list: 1; }}
combobox window.popup, combobox window.popup scrolledwindow, combobox window.popup treeview.view {{
  background-color: {r['karte']}; color: {r['text']};
}}
combobox window.popup {{ border: 1px solid {r['linie']}; border-radius: {'8px' if kai else '12px'}; }}
combobox window.popup treeview.view {{ padding: 4px 6px; }}
combobox window.popup treeview.view:hover {{ background-color: {rgba(akz, 0.12)}; }}
combobox window.popup treeview.view:selected {{ background-color: {akz}; color: {r['auf_akzent']}; }}
popover, popover.background {{
  border-radius: {kar}; background-color: {r['karte']}; border: 1px solid {r['linie']};
  box-shadow: {'0 3px ' + kante if kai else '0 10px 30px ' + schatten};
}}
popover modelbutton, popover.menu modelbutton {{ border-radius: {'6px' if kai else '8px'}; }}
popover modelbutton:hover {{ background-color: {akz}; color: {r['auf_akzent']}; }}
tooltip, tooltip.background {{
  border-radius: {'6px' if kai else '10px'}; background-color: {rgba('#241f31' if kai else '#0b1626', 0.95)};
  border: none; color: #f6f5f4;
}}
tooltip label {{ color: #f6f5f4; }}

/* ---------- Kopfzeilen, Reiter, Karten ---------- */
headerbar {{ min-height: 40px; background-image: none; background-color: {r['kopf']}; color: {r['kopf_text']}; {kopf_linie} }}
headerbar .title, headerbar label {{ color: {r['kopf_text']}; }}
notebook > header tab {{ padding: 4px 12px; }}
notebook > header.top tab:checked label {{ font-weight: 600; }}
{reiter}
stackswitcher button:checked, .linked button:checked {{
  background-image: none; background-color: {akz}; color: {r['auf_akzent']}; border-color: {akz_d};
}}
stackswitcher button:checked label {{ color: {r['auf_akzent']}; }}
messagedialog .titlebar, messagedialog.csd .titlebar {{ box-shadow: none; }}
infobar.info > revealer > box {{ border-radius: {'8px' if kai else '12px'}; }}
frame > border, .frame {{ border-radius: {kar}; }}
.nl-karte, list.nl-liste row {{ {karte_kante} }}
scrollbar slider {{ border-radius: 999px; min-width: 6px; min-height: 6px; }}
scrollbar slider:hover {{ background-color: {rgba(akz, 0.7)}; }}

/* ---------- XFCE-Leiste (Menüleiste oben): immer dunkel ---------- */
.xfce4-panel.background, .xfce4-panel.panel {{
  background-color: {rgba(r['leiste'], 0.97 if kai else 0.82)};
  box-shadow: {'inset 0 -1px ' + rgba('#ffffff', 0.06) if kai else 'none'};
}}
.xfce4-panel.background button, .xfce4-panel.panel button {{
  border-radius: {'6px' if kai else '999px'}; padding: 1px 8px; background-image: none; box-shadow: none; border-color: transparent;
}}
.xfce4-panel.background button:hover, .xfce4-panel.panel button:hover {{ background-color: {rgba(r['leiste_text'], 0.12)}; }}
.xfce4-panel.background button:checked, .xfce4-panel.panel button:checked {{
  background-color: {rgba(r['leiste_text'], 0.2)}; box-shadow: {'inset 0 -2px ' + akz_h if kai else 'none'};
}}
.xfce4-panel.background label, .xfce4-panel.background image,
.xfce4-panel.panel label, .xfce4-panel.panel image {{ color: {r['leiste_text']}; }}
/* Menüs aus der Leiste: Text wie in normalen Menüs */
menu menuitem label, .menu menuitem label, .context-menu menuitem label,
.xfce4-panel.background menu menuitem label, .xfce4-panel.panel menu menuitem label {{ color: {r['text']}; }}
menu menuitem:disabled label, .xfce4-panel.background menu menuitem:disabled label,
.xfce4-panel.panel menu menuitem:disabled label {{ color: {r['leise']}; }}
menu menuitem:hover label, .xfce4-panel.background menu menuitem:hover label,
.xfce4-panel.panel menu menuitem:hover label {{ color: {r['auf_akzent']}; }}

/* Whisker-Menü */
#whiskermenu-window, .whiskermenu-window {{ border-radius: {kar}; }}
.whiskermenu .categories button:checked {{ background-image: none; background-color: {akz}; color: {r['auf_akzent']}; }}
#whiskermenu-button {{ background-image: none; background-color: transparent; padding: 1px 5px; }}
#whiskermenu-button:hover {{ background-color: {rgba(r['leiste_text'], 0.12)}; }}
#whiskermenu-button:checked {{ background-color: {rgba(r['leiste_text'], 0.2)}; }}

/* Benachrichtigungen (xfce4-notifyd) */
#XfceNotifyWindow {{
  border-radius: {kar}; background-color: {rgba(r['karte'], 0.97)}; border: 1px solid {r['linie']};
  box-shadow: {'inset 0 -3px ' + kante if kai else 'inset 4px 0 ' + akz};
}}
#XfceNotifyWindow label#summary {{ font-family: "{titel}", "Inter", sans-serif; font-weight: 600; }}
#XfceNotifyWindow progressbar progress {{ background-image: none; background-color: {akz}; }}

/* Anmeldebildschirm (lightdm-gtk-greeter) */
#login_window, #restart_dialog, #shutdown_dialog {{
  border-radius: {px(sp['karten_radius'] + 6)}; background-color: {rgba(r['karte'], 0.94)};
  border: 1px solid {rgba('#ffffff', 0.08 if dunkel else 0.7)};
  box-shadow: {'0 4px ' + kante + ', 0 24px 60px rgba(0,0,0,0.45)' if kai else '0 24px 70px rgba(0, 0, 0, 0.5)'};
}}
#login_window #content_frame {{ padding: 26px 30px 12px; background-color: transparent; }}
#login_window #buttonbox_frame {{ padding: 6px 30px 24px; background-color: transparent; border-style: none; }}
#login_window #login_button {{ color: {r['auf_akzent']}; background-image: none; background-color: {akz}; border-radius: {kr}; }}
#login_window entry {{ min-height: 34px; }}
#panel_window {{ background-color: {rgba(r['leiste'], 0.8)}; color: {r['leiste_text']}; }}
#panel_window label, #panel_window menubar > menuitem {{ color: {r['leiste_text']}; }}

/* Schreibtisch-Symbole: Beschriftung ohne Kasten, mit Schatten */
XfdesktopIconView.view.label, XfdesktopIconView.view.label:backdrop {{
  background-color: transparent; border-radius: 6px; color: {desk_text}; text-shadow: {desk_schatten};
}}
XfdesktopIconView.view.label:selected, XfdesktopIconView.view.label:selected:backdrop {{
  background-color: {rgba(akz, 0.9)}; color: #ffffff; text-shadow: none;
}}
XfdesktopIconView.view:active, XfdesktopIconView.view:selected {{
  border-radius: {'8px' if kai else '14px'}; background-color: {rgba(akz, 0.75)}; color: #ffffff;
}}
{MARKE_ENDE}
"""


def css_mitteilungen(r, sp):
    """xfce4-notifyd-Thema (liegt im GTK-Theme unter xfce-notify-4.0, nordlicht-look wählt es mit dem Look)."""
    kai = sp.get("kaikante", False)
    dunkel = r["modus"] == "dunkel"
    kante = r.get("kante") or mischen(r["flaeche"], r["text"], 0.22)
    akz = r["akzent_hell"] if dunkel else r["akzent"]
    return f"""/* Nordlicht {sp['name']} – Mitteilungen ({'dunkel' if dunkel else 'hell'}) */
#XfceNotifyWindow {{
    background-color: {rgba(r['karte'], 0.98)};
    border: 1px solid {r['linie']};
    border-radius: {px(sp['karten_radius'])};
    padding: 12px 14px;
    box-shadow: {'inset 0 -3px ' + kante if kai else 'inset 4px 0 ' + akz};
}}
#XfceNotifyWindow:hover {{ border-color: {rgba(akz, 0.5)}; }}
#XfceNotifyWindow label, #XfceNotifyWindow image {{ color: {r['text']}; }}
#XfceNotifyWindow label#summary {{ font-family: "{sp['titel']}", "Inter", sans-serif; font-weight: 600; font-size: 11pt; }}
#XfceNotifyWindow label#body {{ color: {r['leise']}; }}
#XfceNotifyWindow button {{
    background-image: none; background-color: {mischen(r['karte'], r['text'], 0.06)}; color: {r['text']};
    border: {'1px solid ' + kante if kai else 'none'}; border-radius: {px(sp['knopf_radius'])};
    box-shadow: {'0 2px ' + kante if kai else 'none'}; padding: 4px 14px;
}}
#XfceNotifyWindow button label {{ color: {r['text']}; font-weight: 600; }}
#XfceNotifyWindow button:hover {{ background-color: {akz}; border-color: {akz}; }}
#XfceNotifyWindow button:hover label {{ color: #ffffff; }}
#XfceNotifyWindow progressbar trough {{ background-color: {rgba(r['text'], 0.1)}; border-radius: 999px; min-height: 6px; }}
#XfceNotifyWindow progressbar progress {{ background-color: {akz}; border-radius: 999px; min-height: 6px; }}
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


def gtk_themes(themes, r, sp, r_dunkel):
    ziel = themes / r["theme"]
    if not ziel.exists():
        print(f"  ! Theme fehlt: {ziel.name} – übersprungen")
        return None
    css = {"gtk.css": css_gtk(r, sp), "gtk-dark.css": css_gtk(r_dunkel, sp)}
    n = 0
    for unter in ("gtk-3.0", "gtk-4.0"):
        for datei in ("gtk.css", "gtk-dark.css"):
            n += css_anhaengen(ziel / unter / datei, css[datei])
    (ziel / "xfce-notify-4.0").mkdir(exist_ok=True)
    (ziel / "xfce-notify-4.0" / "gtk.css").write_text(css_mitteilungen(r, sp), encoding="utf-8")
    print(f"  {ziel.name}: {sp['name']} in {n} CSS-Dateien + Mitteilungen")
    return ziel


# ------------------------------------------------------------------ xfwm4 ---
def _ss(w, h, f=4):
    return Image.new("RGBA", (w * f, h * f), (0, 0, 0, 0)), f


def _runter(im, w, h):
    f = im.width // w
    if f >= 1 and im.width == w * f and im.height == h * f:
        return im.reduce(f)
    return im.resize((w, h), Image.BOX)


SEEZEICHEN = {"close": "#ff5f57", "hide": "#febc2e", "maximize": "#28c840"}


def knopf_seezeichen(art, zustand, faktor, titel_h, dunkel):
    """Seezeichen-Knopf: runder Punkt in Backbordrot, Gelb oder Steuerbordgrün; Zeichen beim Überfahren."""
    w, h = 2 * round(11 * faktor), titel_h
    im, f = _ss(w, h)
    d = ImageDraw.Draw(im)
    r = round(6.5 * faktor) * f
    cx, cy = (w // 2) * f, (h // 2) * f
    if zustand == "inactive":
        farbe = hx("#ffffff") + (60,) if dunkel else hx("#122b45") + (50,)
        d.ellipse([cx - r, cy - r, cx + r - 1, cy + r - 1], fill=farbe)
        return _runter(im, w, h)
    farbe = SEEZEICHEN[art]
    if zustand == "pressed":
        farbe = hell(farbe, -0.12)
    d.ellipse([cx - r, cy - r, cx + r - 1, cy + r - 1], fill=hx(farbe) + (255,))
    if zustand in ("prelight", "pressed"):
        zc = (90, 25, 15, 230) if art == "close" else (110, 70, 0, 230) if art == "hide" else (0, 85, 15, 230)
        lw = max(f, round(1.4 * faktor) * f)
        k = r * 0.42
        if art == "close":
            d.line([(cx - k, cy - k), (cx + k, cy + k)], fill=zc, width=lw)
            d.line([(cx - k, cy + k), (cx + k, cy - k)], fill=zc, width=lw)
        elif art == "hide":
            d.line([(cx - k * 1.15, cy), (cx + k * 1.15, cy)], fill=zc, width=lw)
        else:
            d.line([(cx - k * 1.15, cy), (cx + k * 1.15, cy)], fill=zc, width=lw)
            d.line([(cx, cy - k * 1.15), (cx, cy + k * 1.15)], fill=zc, width=lw)
    return _runter(im, w, h)


def knopf_kai(art, zustand, faktor, titel_h, r):
    """Kai-Knopf: flacher runder Knopf mit Zeichen, immer sichtbar (wie GNOME/Debian)."""
    w, h = 2 * round(14 * faktor), titel_h
    im, f = _ss(w, h)
    d = ImageDraw.Draw(im)
    rad = round(11 * faktor) * f
    cx, cy = (w // 2) * f, (h // 2) * f
    kopf, text = r["kopf"], r["kopf_text"]
    grund = {"active": mischen(kopf, text, 0.10), "inactive": mischen(kopf, text, 0.05),
             "prelight": mischen(kopf, text, 0.18), "pressed": mischen(kopf, text, 0.26)}[zustand]
    if art == "close" and zustand in ("prelight", "pressed"):
        grund = "#e01b24" if zustand == "prelight" else "#c01c28"
    d.ellipse([cx - rad, cy - rad, cx + rad - 1, cy + rad - 1], fill=hx(grund) + (255,))
    zeichen = ("#ffffff" if art == "close" and zustand in ("prelight", "pressed")
               else mischen(text, kopf, 0.45) if zustand == "inactive" else text)
    zc = hx(zeichen) + (255,)
    lw = max(f, round(1.6 * faktor * f))
    k = round(4 * faktor) * f
    if art == "close":
        d.line([(cx - k, cy - k), (cx + k, cy + k)], fill=zc, width=lw)
        d.line([(cx - k, cy + k), (cx + k, cy - k)], fill=zc, width=lw)
    elif art == "hide":
        d.line([(cx - k, cy + k * 0.6), (cx + k, cy + k * 0.6)], fill=zc, width=lw)
    else:
        d.rounded_rectangle([cx - k, cy - k, cx + k, cy + k], radius=f * 2, outline=zc, width=lw)
    return _runter(im, w, h)


def leiste_streifen(breite, titel_h, kopf, linie, ecke=None, faktor=1.0, radius=10):
    """Titelleisten-Stück in der Farbe der Fensterköpfe; ecke='links'/'rechts' für runde Ecken.
    Alles deckend: xfwm4 macht jedes nicht ganz deckende Pixel der Leiste zum Loch."""
    im, f = _ss(breite, titel_h)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, breite * f, titel_h * f], fill=hx(kopf) + (255,))
    if linie:
        lh = max(1, round(faktor)) * f
        d.rectangle([0, titel_h * f - lh, breite * f, titel_h * f], fill=hx(linie) + (255,))
    if ecke:
        r = round(radius * faktor * f)
        maske = Image.new("L", im.size, 0)
        dm = ImageDraw.Draw(maske)
        if ecke == "links":
            dm.rounded_rectangle([0, 0, breite * f + r, titel_h * f + r], r, fill=255)
        else:
            dm.rounded_rectangle([-r, 0, breite * f - 1, titel_h * f + r], r, fill=255)
        im.putalpha(Image.composite(im.getchannel("A"), Image.new("L", im.size, 0), maske))
    return _runter(im, breite, titel_h)


def xfwm(ziel_theme, look_id, r, sp, faktor, suffix=""):
    kai = sp.get("kaikante", False)
    dunkel = r["modus"] == "dunkel"
    kopf = r["kopf"]
    linie = r["linie"] if kai else None
    titel_h = round((36 if kai else 38) * faktor)
    radius = 10 if kai else 14
    wurzel = ziel_theme.parent / (ziel_theme.name + suffix) if suffix else ziel_theme
    d = wurzel / "xfwm4"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    if suffix:
        (wurzel / "index.theme").write_text(
            f"[Desktop Entry]\nType=X-GNOME-Metatheme\nName={wurzel.name}\n\n[X-GNOME-Metatheme]\nGtkTheme={ziel_theme.name}\n",
            encoding="utf-8")
    for zust in ("active", "inactive"):
        k = kopf if zust == "active" else mischen(kopf, r["flaeche"], 0.5)
        streifen = leiste_streifen(4, titel_h, k, linie, faktor=faktor)
        for i in range(1, 6):
            streifen.save(d / f"title-{i}-{zust}.png")
        eb = round(radius * faktor)
        leiste_streifen(eb, titel_h, k, linie, "links", faktor, radius).save(d / f"top-left-{zust}.png")
        leiste_streifen(eb, titel_h, k, linie, "rechts", faktor, radius).save(d / f"top-right-{zust}.png")
        rand = hx(r["linie"] if kai else mischen(r["flaeche"], r["text"], 0.12 if not dunkel else 0.2)) + (255,)
        b = max(1, round(faktor))
        for teil, gr in (("left", (b, 4)), ("right", (b, 4)), ("bottom", (4, b)), ("bottom-left", (b, b)), ("bottom-right", (b, b))):
            Image.new("RGBA", gr, rand).save(d / f"{teil}-{zust}.png")
    for art in ("close", "hide", "maximize"):
        for zust in ("active", "inactive", "prelight", "pressed"):
            img = knopf_kai(art, zust, faktor, titel_h, r) if kai else knopf_seezeichen(art, zust, faktor, titel_h, dunkel)
            img.save(d / f"{art}-{zust}.png")
            if art == "maximize":
                img.save(d / f"maximize-toggled-{zust}.png")
    leer = Image.new("RGBA", (round(16 * faktor), titel_h), (0, 0, 0, 0))
    for art in ("menu", "shade", "stick"):
        for zust in ("active", "inactive", "prelight", "pressed"):
            leer.save(d / f"{art}-{zust}.png")
            leer.save(d / f"{art}-toggled-{zust}.png")
    text_a = r["kopf_text"]
    text_i = mischen(r["kopf_text"], kopf, 0.45)
    (d / "themerc").write_text(f"""# Nordlicht {sp['name']} – Fensterleisten ({look_id}{suffix})
button_offset={round((8 if kai else 12) * faktor)}
button_spacing={round((6 if kai else 4) * faktor)}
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
shadow_opacity={45 if not kai else 35}
frame_border_top=0
maximized_offset=0
""", encoding="utf-8")


# ------------------------------------------------------------------ Plank ---
def plank(ziel, name, r, sp):
    kai = sp.get("kaikante", False)
    dunkel = r["modus"] == "dunkel"
    rr, gg, bb = hx(r["karte"] if not dunkel else r["flaeche"])
    if kai:
        kr, kg, kb = hx(r.get("kante") or "#c0bfbc")
        fuell = f"""TopRoundness=14
BottomRoundness=14
LineWidth=2
OuterStrokeColor={kr};;{kg};;{kb};;255
FillStartColor={rr};;{gg};;{bb};;250
FillEndColor={rr};;{gg};;{bb};;250
InnerStrokeColor={rr};;{gg};;{bb};;255"""
    else:
        lr, lg, lb = (255, 255, 255)
        fuell = f"""TopRoundness=22
BottomRoundness=22
LineWidth=1
OuterStrokeColor=0;;0;;0;;{30 if not dunkel else 80}
FillStartColor={rr};;{gg};;{bb};;{170 if not dunkel else 185}
FillEndColor={rr};;{gg};;{bb};;{150 if not dunkel else 170}
InnerStrokeColor={lr};;{lg};;{lb};;{110 if not dunkel else 35}"""
    d = ziel / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "dock.theme").write_text(f"""#Nordlicht {sp['name']} – Dock
[PlankTheme]
{fuell}

[PlankDockTheme]
# Abstände in Zehnteln der Icon-Größe (2.5 = ein Viertel Icon) – kompakt wie am Mac
HorizPadding={2.5 if kai else 3}
TopPadding={1.5 if kai else 2}
BottomPadding={1.5 if kai else 2}
ItemPadding=2.5
IndicatorSize=4
IconShadowSize={0 if kai else 2}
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


def dunkle_rollen(look_id, r, alle):
    """Rollen für gtk-dark.css (Programme, die die dunkle Variante wollen, z.B. Menüs der Leiste).
    Helle Looks nehmen ihre Dunkel-Variante."""
    if r["modus"] == "dunkel":
        return r
    return alle.get(f"{look_id}-dunkel", r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("themes")
    ap.add_argument("--rollen", default="/usr/share/nordlicht/designsprache/rollen.json")
    ap.add_argument("--plank", default=None)
    a = ap.parse_args()
    rollen = json.loads(Path(a.rollen).read_text(encoding="utf-8"))
    themes = Path(a.themes)
    for look_id, r in rollen["looks"].items():
        sp = rollen["sprachen"][r["sprache"]]
        ziel = gtk_themes(themes, r, sp, dunkle_rollen(look_id, r, rollen["looks"]))
        if ziel is None:
            continue
        xfwm(ziel, look_id, r, sp, 1.0)
        xfwm(ziel, look_id, r, sp, 1.5, "-hdpi")
        xfwm(ziel, look_id, r, sp, 2.0, "-xhdpi")
        if a.plank:
            plank(Path(a.plank), ziel.name, r, sp)


if __name__ == "__main__":
    main()
