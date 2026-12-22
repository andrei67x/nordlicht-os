#!/usr/bin/env python3
"""Nordlicht Icon-Stile „Glanz“, „Werkbank“ und „Speicherstadt“ – wählbar wie die Looks.

Gegenständliche Icons ohne Kachel, je Stil in einer Tag- und einer Nacht-Fassung:
  * Nordlicht-Apps und allgemeine Aufgaben (Ordner, Terminal, Editor, Einstellungen …) bekommen
    ein eigenes Objekt des Stils.
  * Apps mit eigener Marke (Browser, Office, Claude …) behalten ihr Original-Icon: Die Themes fallen
    zuerst auf „hicolor“ zurück, wo die Apps ihre eigenen Icons ablegen – erst danach auf Papirus.
  * Status- und Symbol-Icons der Menüleiste kommen weiter von Papirus (passend zum Look).

Motive liegen als SVG-Vorlagen in icon-pakete/<stil>/<motiv>.svg (Ausschnitt eines 128er-Icons).
Platzhalter: {{c.name}} = Farbe aus _farben.json (tag/nacht), {{m}} = Kennung für eindeutige IDs.
_defs.svg enthält die Verläufe des Stils. Ein neues Motiv = eine SVG-Datei + Eintrag in NAMEN.

Aufruf:  icon-pakete.py ZIEL [--rollen rollen.json] [--vorschau bild.svg]
Erzeugt  Nordlicht-<Stil>, Nordlicht-<Stil>-Nacht (die Icons) und je Look Nordlicht-<Look>-<Stil>
(nur index.theme: Stil in Tag- oder Nachtfassung + Original-Icons + Papirus-Variante des Looks).
"""
import argparse
import json
import re
from pathlib import Path

HIER = Path(__file__).resolve().parent / "icon-pakete"

STILE = {
    "glanz": ("Glanz", "Aluminium, Glas und Aqua-Gel – klassisch Mac-artig"),
    "werkbank": ("Werkbank", "Stahlblech, Platinen und Phosphor – für Bastler und Admins"),
    "speicherstadt": ("Speicherstadt", "Backstein, Grünspan und Elbwasser – Hamburg-Wahrzeichen"),
}

# Motiv -> (Kontext, Icon-Namen). Namen wie im Leuchtsignal-Pack, damit dieselben Apps abgedeckt sind.
NAMEN = {
    "dateien": ("apps", ["org.xfce.filemanager", "org.xfce.thunar", "thunar", "system-file-manager", "file-manager", "Thunar",
                         "org.gnome.Nautilus", "nemo"]),
    "ordner": ("places", ["folder", "inode-directory", "folder-open", "folder-new", "folder-saved-search", "folder-drag-accept",
                          "user-home", "folder-home", "folder-documents", "folder-document", "folder-download", "folder-downloads",
                          "folder-music", "folder-pictures", "folder-images", "folder-image", "folder-videos", "folder-video",
                          "folder-desktop", "user-desktop", "desktop", "folder-templates", "folder-template", "folder-publicshare",
                          "folder-public", "folder-remote", "folder-network", "folder-cloud", "network-workgroup", "folder-git",
                          "folder-development", "folder-projects"]),
    "terminal": ("apps", ["org.xfce.terminal", "org.xfce.terminalemulator", "org.xfce.terminal-settings", "utilities-terminal",
                          "terminal", "xfce4-terminal", "org.gnome.Terminal", "xterm"]),
    "editor": ("apps", ["org.xfce.mousepad", "mousepad", "accessories-text-editor", "text-editor", "org.gnome.TextEditor",
                        "gedit", "org.gnome.gedit"]),
    "einstellungen": ("apps", ["org.xfce.settings.manager", "preferences-system", "preferences-desktop", "xfce4-settings-manager",
                               "systemsettings", "org.gnome.Settings", "gnome-control-center", "nordlicht-einrichtung"]),
    "systemmonitor": ("apps", ["org.xfce.taskmanager", "utilities-system-monitor", "xfce4-taskmanager", "gnome-system-monitor",
                               "org.gnome.SystemMonitor"]),
    "kontor": ("apps", ["nordlicht-kontor", "system-software-install", "org.gnome.Software", "gnome-software", "software-store"]),
    "aktualisieren": ("apps", ["nordlicht-aktualisieren", "system-software-update", "software-update-available", "update-manager"]),
    "look": ("apps", ["nordlicht-looks", "preferences-desktop-theme", "org.xfce.settings.appearance", "preferences-desktop-color"]),
    "anzeige": ("apps", ["nordlicht-anzeige", "preferences-desktop-display", "org.xfce.settings.display", "display"]),
    "heimnetz": ("apps", ["nordlicht-heimnetz", "nordlicht-wlan", "nordlicht-t2-firmware", "preferences-system-network",
                          "nm-device-wireless", "network-manager", "nm-connection-editor"]),
    "lotse": ("apps", ["nordlicht-lotse"]),
    "foto": ("apps", ["nordlicht-foto", "org.xfce.screenshooter", "applets-screenshooter", "xfce4-screenshooter",
                      "org.gnome.Screenshot"]),
    "fehler": ("apps", ["nordlicht-fehler-melden", "tools-report-bug", "bug-buddy"]),
    "widgets": ("apps", ["nordlicht-widgets"]),
    "apps": ("apps", ["nordlicht-apps", "view-app-grid"]),
    "neuigkeiten": ("apps", ["nordlicht-neuigkeiten"]),
    "sicherheit": ("apps", ["nordlicht-sicherheit", "preferences-system-privacy", "security-high", "gufw", "firewall-config",
                            "preferences-system-firewall"]),
    "laufwerk": ("devices", ["drive-harddisk", "drive-harddisk-solidstate", "drive-harddisk-system", "drive-multidisk", "harddrive"]),
    "laufwerk_app": ("apps", ["nordlicht-installieren", "system-installer", "calamares", "org.gnome.DiskUtility", "gnome-disks",
                              "disks", "drive-manager", "gparted"]),
    "usb": ("devices", ["drive-removable-media", "drive-removable-media-usb", "media-removable", "drive-removable-media-usb-pendrive",
                        "media-flash"]),
    "usb_app": ("apps", ["nordlicht-persistenz", "org.xfce.volman", "usb-creator", "mintstick"]),
    "papierkorb": ("places", ["user-trash", "trashcan_empty", "user-trash-empty", "user-trash-full", "trashcan_full"]),
}
# Motive, die eine andere Vorlage mitbenutzen
VORLAGE = {"laufwerk_app": "laufwerk", "usb_app": "usb"}
KONTEXTE = {"apps": "Applications", "places": "Places", "devices": "Devices"}
ORIGINALE = "Nordlicht-Originale"   # = hicolor (Symlink), damit Original-Icons vor Papirus kommen


def lade(stil):
    d = HIER / stil
    farben = json.loads((d / "_farben.json").read_text(encoding="utf-8"))
    motive = {p.stem: p.read_text(encoding="utf-8") for p in d.glob("*.svg") if not p.stem.startswith("_")}
    return (d / "_defs.svg").read_text(encoding="utf-8"), farben, motive


def wert(v):
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def fuellen(text, farbe, kennung):
    text = text.replace("{{m}}", kennung)

    def ersetze(m):
        k = m.group(1)
        if k not in farbe:
            raise KeyError(f"Farbe '{k}' fehlt")
        return wert(farbe[k])
    return re.sub(r"\{\{c\.(\w+)\}\}", ersetze, text)


def schatten(farbe, kennung):
    s = farbe.get("schatten", {"dx": 0, "dy": 5, "weich": 3, "farbe": "#122b45", "deckkraft": .22})
    weich = f'<feGaussianBlur in="SourceAlpha" stdDeviation="{s["weich"]}"/>' if s["weich"] else ""
    quelle = "" if s["weich"] else ' in="SourceAlpha"'
    return (f'<filter id="sw{kennung}" x="-20%" y="-20%" width="145%" height="150%">{weich}'
            f'<feOffset{quelle} dx="{s["dx"]}" dy="{s["dy"]}" result="v"/>'
            f'<feFlood flood-color="{s["farbe"]}" flood-opacity="{s["deckkraft"]}"/>'
            f'<feComposite in2="v" operator="in"/><feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>')


def icon(stil, modus, motiv, daten):
    defs, farben, motive = daten
    vorlage = VORLAGE.get(motiv, motiv)
    if vorlage not in motive:
        return None
    farbe = farben[modus]
    kennung = f"-{stil[:2]}{modus[0]}-{vorlage}"
    inhalt = fuellen(motive[vorlage], farbe, kennung)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">'
            f'<defs>{fuellen(defs, farbe, kennung)}{schatten(farbe, kennung)}</defs>'
            f'<g filter="url(#sw{kennung})">{inhalt}</g></svg>\n')


def index_theme(name, kommentar, erbt, kontexte):
    z = ["[Icon Theme]", f"Name={name}", f"Comment={kommentar}"]
    if erbt:
        z.append(f"Inherits={erbt}")
    z += ["Example=folder", "Directories=" + ",".join(f"scalable/{k}" for k in kontexte), ""]
    for k in kontexte:
        z += [f"[scalable/{k}]", f"Context={KONTEXTE[k]}", "Size=128", "MinSize=8", "MaxSize=512", "Type=Scalable", ""]
    return "\n".join(z)


def theme_name(look_id):
    return "Nordlicht-" + "-".join(t.capitalize() for t in look_id.split("-"))


GROESSEN = ["16x16", "16x16@2x", "22x22", "22x22@2x", "24x24", "24x24@2x", "32x32", "32x32@2x", "36x36", "48x48",
            "48x48@2x", "64x64", "64x64@2x", "72x72", "96x96", "128x128", "128x128@2x", "192x192", "256x256",
            "256x256@2x", "512x512", "scalable"]


def originale_bauen(ziel_root):
    """Nordlicht-Originale: <größe>/apps -> ../../hicolor/<größe>/apps (nur App-Icons, keine Status-Symbole).
    /usr/local/lib/nordlicht/originale-verknuepfen legt dasselbe für Flatpak- und eigene hicolor-Ordner an."""
    o = ziel_root / ORIGINALE
    if o.is_symlink():
        o.unlink()
    o.mkdir(parents=True, exist_ok=True)
    z = ["[Icon Theme]", f"Name={ORIGINALE}", "Comment=Original-Icons der Apps (hicolor) – für die Icon-Stile",
         "Hidden=true", "Directories=" + ",".join(f"{g}/apps" for g in GROESSEN), ""]
    for g in GROESSEN:
        (o / g).mkdir(exist_ok=True)
        link = o / g / "apps"
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(f"../../hicolor/{g}/apps")
        z.append(f"[{g}/apps]")
        z.append("Context=Applications")
        if g == "scalable":
            z += ["Size=128", "MinSize=8", "MaxSize=512", "Type=Scalable"]
        else:
            groesse = g.split("x")[0]
            z += [f"Size={groesse}", "Type=Threshold"] + (["Scale=2"] if g.endswith("@2x") else [])
        z.append("")
    (o / "index.theme").write_text("\n".join(z), encoding="utf-8")


def bauen(ziel_root, rollen):
    ziel_root = Path(ziel_root)
    # GTK sucht „hicolor“ immer zuletzt, egal wo es in Inherits steht – dann gewönne Papirus gegen die
    # Original-Icons der Apps. „Nordlicht-Originale“ zeigt nur auf die apps-Ordner von hicolor und lässt
    # sich vor Papirus einreihen; Status-Symbole der Menüleiste kommen so weiter von Papirus.
    originale_bauen(ziel_root)
    for stil, (titel, text) in STILE.items():
        daten = lade(stil)
        for modus, endung in (("tag", ""), ("nacht", "-Nacht")):
            name = f"Nordlicht-{titel}{endung}"
            ziel = ziel_root / name
            n = 0
            kontexte = set()
            for motiv, (kontext, namen) in NAMEN.items():
                svg = icon(stil, modus, motiv, daten)
                if svg is None:
                    continue
                d = ziel / "scalable" / kontext
                d.mkdir(parents=True, exist_ok=True)
                kontexte.add(kontext)
                (d / f"{namen[0]}.svg").write_text(svg, encoding="utf-8")
                for weitere in namen[1:]:
                    p = d / f"{weitere}.svg"
                    if p.exists() or p.is_symlink():
                        p.unlink()
                    p.symlink_to(f"{namen[0]}.svg")
                n += len(namen)
            # erbt nichts: die Look-Themes unten legen die Reihenfolge fest (hicolor vor Papirus)
            (ziel / "index.theme").write_text(index_theme(
                name, f"Nordlicht Icon-Stil {titel} ({'Nacht' if modus == 'nacht' else 'Tag'}) – {text}", "",
                sorted(kontexte)), encoding="utf-8")
            print(f"  {name}: {n} Icon-Namen")
        # je Look ein schlankes Theme: Stil (Tag/Nacht passend zum Look) -> Originale -> Papirus des Looks
        for look_id, r in rollen["looks"].items():
            nacht = r.get("modus") == "dunkel"
            name = f"{theme_name(look_id)}-{titel}"
            ziel = ziel_root / name
            ziel.mkdir(parents=True, exist_ok=True)
            basis = f"Nordlicht-{titel}{'-Nacht' if nacht else ''}"
            (ziel / "index.theme").write_text(
                "[Icon Theme]\n"
                f"Name={name}\nComment=Nordlicht Icon-Stil {titel} im Look {look_id}\n"
                f"Inherits={basis},{ORIGINALE},{r['papirus']},Adwaita,hicolor\nExample=folder\nDirectories=\n", encoding="utf-8")
        print(f"  {len(rollen['looks'])} Look-Themes für {titel}")


def vorschau(ziel_svg, groesse=96):
    zeilen = []
    for stil in STILE:
        daten = lade(stil)
        for modus in ("tag", "nacht"):
            zeile = []
            for motiv in NAMEN:
                if motiv in VORLAGE:
                    continue
                svg = icon(stil, modus, motiv, daten)
                if svg:
                    zeile.append((motiv, svg))
            zeilen.append((f"{stil} {modus}", modus, zeile))
    zelle = groesse + 24
    breite = max(len(z[2]) for z in zeilen) * zelle + 140
    teile = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{breite}" height="{len(zeilen) * (zelle + 10)}">']
    for i, (titel, modus, zeile) in enumerate(zeilen):
        y = i * (zelle + 10)
        teile.append(f'<rect x="0" y="{y}" width="{breite}" height="{zelle + 10}" fill="{"#e9eff5" if modus == "tag" else "#13263c"}"/>')
        teile.append(f'<text x="8" y="{y + zelle / 2}" font-family="sans-serif" font-size="13" '
                     f'fill="{"#122b45" if modus == "tag" else "#e8f0f8"}">{titel}</text>')
        for j, (motiv, svg) in enumerate(zeile):
            x = 140 + j * zelle
            teile.append(svg.replace('width="128" height="128" ', f'x="{x}" y="{y + 4}" width="{groesse}" height="{groesse}" '))
            teile.append(f'<text x="{x + groesse / 2}" y="{y + groesse + 18}" font-family="sans-serif" font-size="9" '
                         f'text-anchor="middle" fill="{"#3b5068" if modus == "tag" else "#b4c6d8"}">{motiv}</text>')
    teile.append("</svg>")
    Path(ziel_svg).write_text("".join(teile), encoding="utf-8")
    print(f"  Vorschau → {ziel_svg}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ziel", nargs="?")
    ap.add_argument("--rollen", default="/usr/share/nordlicht/designsprache/rollen.json")
    ap.add_argument("--vorschau")
    a = ap.parse_args()
    if a.vorschau:
        vorschau(a.vorschau)
    if a.ziel:
        bauen(a.ziel, json.loads(Path(a.rollen).read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
