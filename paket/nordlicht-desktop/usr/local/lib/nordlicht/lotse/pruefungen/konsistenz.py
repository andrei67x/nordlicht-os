"""Konsistenz – passt alles zum aktiven Look und zueinander (Themes, Modus, Dock, Starter, Kürzel)."""
import re
from collections import defaultdict
from pathlib import Path

from kern import Fund, pruefung

THEMES = [Path("/usr/share/themes"), Path.home() / ".themes", Path.home() / ".local/share/themes"]
ICONS = [Path("/usr/share/icons"), Path.home() / ".icons", Path.home() / ".local/share/icons"]


def theme_da(name, unterordner=""):
    return any((d / name / unterordner).is_dir() for d in THEMES) if name else False


STILE = {"glanz": "Glanz", "werkbank": "Werkbank", "speicherstadt": "Speicherstadt"}


def erwartetes_icon_theme(ktx, basis):
    """Wie nordlicht-look: ICON_THEME des Looks im gewählten Icon-Stil (Nordlicht-<Look>-<Stil>), falls vorhanden."""
    if not basis:
        return basis
    for t in STILE.values():
        basis = basis.removesuffix(f"-{t}")
    try:
        stil = (ktx.home / ".config/nordlicht/icon-stil").read_text().strip()
    except OSError:
        stil = ""
    titel = STILE.get(stil)
    if titel and basis.startswith("Nordlicht-") and any((d / f"{basis}-{titel}").is_dir() for d in ICONS):
        return f"{basis}-{titel}"
    return basis


@pruefung("Look: Fenster, Leiste, Mitteilungen im selben Modus", "konsistenz")
def look(ktx):
    L = ktx.L
    if not L:
        yield Fund("mittel", f"Look „{ktx.look_eff}“ nicht gefunden",
                   "Die Look-Datei fehlt – Farben und Themes können zusammengewürfelt sein.",
                   beleg=f"~/.config/nordlicht/look = {ktx.look}", tipp="Nordlicht Looks öffnen und einen Look wählen.")
        return
    soll_dunkel = L.get("DUNKEL", "false") == "true"
    modus_text = "dunkel" if soll_dunkel else "hell"
    ist = {
        "GTK-Theme (Fenster)": (ktx.xfconf("xsettings", "/Net/ThemeName"), L.get("GTK_THEME")),
        "Fensterrahmen (xfwm4)": (ktx.xfconf("xfwm4", "/general/theme"), L.get("WM_THEME")),
        "Symbole": (ktx.xfconf("xsettings", "/Net/IconThemeName"), erwartetes_icon_theme(ktx, L.get("ICON_THEME"))),
        "Mitteilungen": (ktx.xfconf("xfce4-notifyd", "/theme"),
                         "Nordlicht-Dunkel" if soll_dunkel else "Nordlicht-Hell"),
        "Menüleiste/Popups (dark-mode)": (ktx.xfconf("xfce4-panel", "/panels/dark-mode"),
                                          "true" if soll_dunkel else "false"),
    }
    cs = ktx.gsetting("org.gnome.desktop.interface", "color-scheme")
    if cs is not None:
        ist["GTK4-/Libadwaita-Apps"] = (cs.strip("'"), "prefer-dark" if soll_dunkel else "default")
    abweichung = [f"{k}: ist „{a or '–'}“, erwartet „{e}“" for k, (a, e) in ist.items() if e and a != e]
    if abweichung:
        yield Fund("mittel", f"{len(abweichung)} Teil{'e passen' if len(abweichung) > 1 else ' passt'} nicht zum Look",
                   f"Aktiver Look: {ktx.look_eff} ({modus_text}, Modus „{ktx.modus}“). Gemischt sieht man das als "
                   "helle Menüs im Dunkelmodus, unlesbare Mitteilungen oder falsche Fensterrahmen.",
                   beleg="\n".join(abweichung), tipp=f"nordlicht-look --anwenden {ktx.look}",
                   bereich="Desktop & Looks")
    fehlt = []
    for schluessel, unter in (("GTK_THEME", "gtk-3.0"), ("WM_THEME", "xfwm4")):
        if L.get(schluessel) and not theme_da(L[schluessel], unter):
            fehlt.append(f"{schluessel}={L[schluessel]} ({unter} fehlt)")
    for name in ("Nordlicht-Dunkel", "Nordlicht-Hell"):
        if not theme_da(name, "xfce-notify-4.0"):
            fehlt.append(f"Mitteilungs-Theme {name}")
    if L.get("ICON_THEME") and not any((d / L["ICON_THEME"]).is_dir() for d in ICONS):
        fehlt.append(f"ICON_THEME={L['ICON_THEME']}")
    if L.get("WALLPAPER") and not Path(L["WALLPAPER"]).is_file():
        fehlt.append(f"WALLPAPER={L['WALLPAPER']}")
    if fehlt:
        yield Fund("hoch", "Look verweist auf fehlende Dateien",
                   "Dann fällt das System auf Standard-Themes zurück – sieht kaputt aus.", beleg="\n".join(fehlt),
                   bereich="Desktop & Looks")
    if ktx.vm:
        vb = ktx.xfconf("xfwm4", "/general/vblank_mode")
        if vb not in (None, "off"):
            yield Fund("niedrig", f"Bildsynchronisation „{vb}“ in einer VM",
                       "In virtuellen Maschinen ruckelt das Verschieben oder xfwm4 stürzt ab.", beleg=f"VM: {ktx.vm}",
                       tipp="xfconf-query -c xfwm4 -p /general/vblank_mode -s off", kategorie="zuverlaessigkeit")


@pruefung("Dock-Einträge", "konsistenz")
def dock(ktx):
    schema = "net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/"
    roh = ktx.gsetting(schema, "dock-items")
    if roh is None:
        return
    items = re.findall(r"'([^']+)'", roh)
    ordner = ktx.home / ".config/plank/dock1/launchers"
    tot = []
    for it in items:
        f = ordner / it
        if not f.is_file():
            tot.append(f"{it}: Datei fehlt")
            continue
        m = re.search(r"Launcher=file://(\S+)", f.read_text(errors="replace"))
        if m and not Path(m.group(1)).exists():
            tot.append(f"{it}: {m.group(1)} fehlt")
    if tot:
        yield Fund("mittel", f"{len(tot)} Dock-Eintr{'äge zeigen' if len(tot) > 1 else 'ag zeigt'} ins Leere",
                   beleg="\n".join(tot), bereich="Menüleiste & Dock")
    if "nordlicht-apps.dockitem" not in items and not (ktx.home / ".config/nordlicht/apps-kachel-ok").exists():
        yield Fund("mittel", "Apps-Kachel (Launchpad) fehlt im Dock",
                   "Ohne sie findet man installierte Programme nur über ⌘ + Leertaste.",
                   beleg=roh[:400], tipp="/usr/local/lib/nordlicht/sitzung-pruefen", bereich="Menüleiste & Dock",
                   kategorie="ux")


@pruefung("„Programme“ in Thunar", "konsistenz")
def programme(ktx):
    bm = ktx.home / ".config/gtk-3.0/bookmarks"
    try:
        da = "/.local/share/nordlicht/Programme " in bm.read_text(errors="replace")
    except OSError:
        da = False
    if not da and not (ktx.home / ".config/nordlicht/programme-ok").exists():
        yield Fund("niedrig", "„Programme“ fehlt in der Seitenleiste von Thunar",
                   tipp="/usr/local/lib/nordlicht/sitzung-pruefen", bereich="Kontor & Apps", kategorie="ux")


@pruefung("Symbole der Nordlicht-Apps", "konsistenz")
def symbole(ktx):
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        thema = Gtk.IconTheme.get_default()
    except (ImportError, ValueError, AttributeError):
        return
    if thema is None:
        return
    fehlt = []
    for f in sorted(Path("/usr/share/applications").glob("nordlicht-*.desktop")):
        m = re.search(r"^Icon=(.+)$", f.read_text(errors="replace"), re.M)
        if not m:
            continue
        name = m.group(1).strip()
        if name.startswith("/"):
            if not Path(name).exists():
                fehlt.append(f"{f.name}: {name}")
        elif not thema.has_icon(name):
            fehlt.append(f"{f.name}: {name}")
    if fehlt:
        yield Fund("mittel", f"{len(fehlt)} App{'s haben' if len(fehlt) > 1 else ' hat'} kein Symbol im aktiven Look",
                   "Im Launchpad und Dock erscheint dann ein leeres oder generisches Symbol.",
                   beleg="\n".join(fehlt), bereich="Kontor & Apps", kategorie="ui")


@pruefung("Tastenkürzel doppelt belegt", "konsistenz")
def kuerzel(ktx):
    rc, aus = ktx.lauf("xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-l", "-v")
    if rc != 0:
        return
    belegt = defaultdict(list)
    for z in aus.splitlines():
        teile = z.split(None, 1)
        if len(teile) < 2 or "/default/" in teile[0] or teile[0].endswith("/override"):
            continue
        pfad, ziel = teile
        taste = pfad.rsplit("/", 1)[-1]
        if not taste or taste in ("override", "providers"):
            continue
        norm = re.sub(r"<(Primary|Control)>", "<Ctrl>", taste)
        norm = "".join(sorted(re.findall(r"<[^>]+>", norm))) + re.sub(r"<[^>]+>", "", norm).lower()
        belegt[norm].append(f"{pfad.split('/')[1]}: {ziel}")
    doppelt = [f"{k}: {' | '.join(v)}" for k, v in belegt.items() if len(set(v)) > 1]
    if doppelt:
        yield Fund("mittel", f"{len(doppelt)} Tastenkürzel doppelt belegt",
                   "Es gewinnt zufällig eine der Aktionen – die andere geht über das Kürzel nicht.",
                   beleg="\n".join(doppelt[:15]), tipp="Einstellungen → Tastatur → Tastenkürzel", kategorie="ux")


@pruefung("Sprache & Tastatur", "konsistenz")
def sprache(ktx):
    import os
    lang = os.environ.get("LANG", "")
    if lang and not lang.lower().replace("-", "").endswith(("utf8",)):
        yield Fund("niedrig", f"Sprache ohne UTF-8 ({lang})", "Umlaute können in Apps kaputt aussehen.")
    rc, aus = ktx.lauf("setxkbmap", "-query")
    layout = re.search(r"layout:\s*(\S+)", aus)
    if lang.startswith("de") and layout and not layout.group(1).startswith("de"):
        yield Fund("niedrig", f"Tastatur auf „{layout.group(1)}“, Sprache Deutsch",
                   "Z und Y vertauscht, Umlaute fehlen – meist ungewollt.", beleg=aus, kategorie="ux")
