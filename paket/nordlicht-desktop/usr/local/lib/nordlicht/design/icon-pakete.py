#!/usr/bin/env python3
"""Nordlicht Icon-Packs „Kai“ und „Seezeichen“ – je Look ein Icon-Theme (Tag- oder Nachtfassung).

Kai: frontal, flach, mit Kaikante (dunklere Unterkante), Ordner mit Emblem – nah an Debian/GNOME.
Seezeichen: Formcode (Kreis = Aktion, Kachel = Werkzeug, freie Form = Ort/Gerät) und Farbcode – nah an Ubuntu.

  * Nordlicht-Apps und allgemeine Aufgaben (Ordner, Terminal, Editor, Einstellungen …) bekommen ein Motiv
    der Sprache.
  * Apps mit eigener Marke (Browser, Office, Claude …) behalten ihr Original-Icon: Die Themes erben zuerst
    „Nordlicht-Originale“ (die apps-Ordner von hicolor), erst danach Papirus.
  * Status- und Symbol-Icons der Menüleiste kommen von Papirus (passend zum Look).

Motive liegen als SVG-Vorlagen in icon-pakete/<sprache>/<motiv>.svg (Inhalt eines 128er-Icons), entworfen
auf dem Canvas „Nordlicht Designsprachen – Kai & Seezeichen“. Platzhalter: {{c.name}} = Farbe aus
_farben.json (tag/nacht), {{m}} = Kennung für eindeutige IDs. _defs.svg enthält die Verläufe.
Ein neues Motiv = eine SVG-Datei + Eintrag in NAMEN.

Aufruf:  icon-pakete.py ZIEL [--rollen rollen.json] [--vorschau bild.svg]
Erzeugt  je Look aus rollen.json das Icon-Theme rollen["looks"][id]["theme"] (z.B. Nordlicht-Kai-Dunkel)
und Nordlicht-Originale.
"""
import argparse
import json
import re
from pathlib import Path

HIER = Path(__file__).resolve().parent / "icon-pakete"

STILE = {
    "kai": ("Kai", "frontal, flach, mit Kaikante – nah an Debian"),
    "seezeichen": ("Seezeichen", "Form- und Farbcode wie im Fahrwasser – nah an Ubuntu"),
}

# Motiv -> (Kontext, Icon-Namen). Nur Nordlicht-Werkzeuge und allgemeine Aufgaben – Marken-Apps bleiben Original.
NAMEN = {
    "logo": ("apps", ["nordlicht", "nordlicht-willkommen", "nordlicht-logo", "distributor-logo", "start-here", "debian-logo",
                      "xfce4-whiskermenu", "org.xfce.panel.whiskermenu", "org.xfce.panel.applicationsmenu"]),
    "dateien": ("apps", ["org.xfce.filemanager", "org.xfce.thunar", "thunar", "system-file-manager", "file-manager", "Thunar",
                         "org.gnome.Nautilus", "nemo"]),
    "ordner": ("places", ["folder", "inode-directory", "folder-open", "folder-new", "folder-saved-search", "folder-drag-accept",
                          "folder-publicshare", "folder-public", "folder-remote", "folder-network", "folder-cloud",
                          "network-workgroup", "folder-git", "folder-development", "folder-projects"]),
    "ordner-haus": ("places", ["user-home", "folder-home"]),
    "ordner-dokument": ("places", ["folder-documents", "folder-document", "folder-templates", "folder-template"]),
    "ordner-download": ("places", ["folder-download", "folder-downloads"]),
    "ordner-bild": ("places", ["folder-pictures", "folder-images", "folder-image", "folder-videos", "folder-video"]),
    "ordner-musik": ("places", ["folder-music"]),
    "ordner-schreibtisch": ("places", ["user-desktop", "folder-desktop", "desktop"]),
    "terminal": ("apps", ["org.xfce.terminal", "org.xfce.terminalemulator", "org.xfce.terminal-settings", "utilities-terminal",
                          "terminal", "xfce4-terminal", "org.gnome.Terminal", "xterm"]),
    "notizen": ("apps", ["nordlicht-notizen", "accessories-notes", "notes", "org.gnome.Notes", "xpad", "knotes"]),
    "editor": ("apps", ["nordlicht-text", "org.xfce.mousepad", "mousepad", "accessories-text-editor", "text-editor", "org.gnome.TextEditor",
                        "gedit", "org.gnome.gedit"]),
    "einstellungen": ("apps", ["nordlicht-einstellungen", "org.xfce.settings.manager", "preferences-system", "preferences-desktop", "xfce4-settings-manager",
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
    "kamera": ("apps", ["nordlicht-kamera", "camera-app", "camera-video", "camera-web", "cheese", "org.gnome.Cheese",
                        "org.gnome.Snapshot", "guvcview", "webcamoid"]),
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
# Menüleiste: nm-applet bringt eigene, bunte Balken-Icons in hicolor/apps mit – die würden über „Nordlicht-
# Originale“ vor Papirus gewinnen und passen nicht zu den übrigen Symbolen. Darum zeigen die Namen von
# nm-applet auf die gleichwertigen, einfarbigen Papirus-Symbole der Menüleiste (22x22/panel).
NM_STATUS = {f"nm-signal-{s}": f"network-wireless-{z}" for s, z in
             (("00", 0), ("25", 20), ("50", 60), ("75", 80), ("100", 100))}
NM_STATUS.update({f"nm-signal-{s}-secure": f"network-wireless-{z}-locked" for s, z in
                  (("00", 0), ("25", 20), ("50", 60), ("75", 80), ("100", 100))})
NM_STATUS.update({"nm-no-connection": "network-offline", "nm-device-wired": "network-wired",
                  "nm-device-wired-secure": "network-wired", "nm-device-wired-autoip": "network-wired",
                  "nm-device-wwan": "network-cellular-connected", "nm-vpn-active-lock": "network-vpn",
                  "nm-vpn-standalone-lock": "network-vpn", "nm-wwan-tower": "network-cellular-connected"})
for _st in (1, 2, 3):
    for _b in range(1, 12):
        NM_STATUS[f"nm-stage0{_st}-connecting{_b:02d}"] = "network-wireless-acquiring"

# Motive, die eine andere Vorlage mitbenutzen
VORLAGE = {"laufwerk_app": "laufwerk", "usb_app": "usb"}
KONTEXTE = {"apps": "Applications", "places": "Places", "devices": "Devices"}
ORIGINALE = "Nordlicht-Originale"   # apps-Ordner von hicolor, damit Original-Icons vor Papirus kommen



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
    s = farbe.get("schatten")
    if not s:   # Kai und Seezeichen: Tiefe steckt im Motiv (Kaikante bzw. Grundfläche), kein Filter
        return ""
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
    filt = schatten(farbe, kennung)
    gruppe = f'<g filter="url(#sw{kennung})">{inhalt}</g>' if filt else inhalt
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">'
            f'<defs>{fuellen(defs, farbe, kennung)}{filt}</defs>{gruppe}</svg>\n')


def index_theme(name, kommentar, erbt, kontexte, status=False):
    z = ["[Icon Theme]", f"Name={name}", f"Comment={kommentar}"]
    if erbt:
        z.append(f"Inherits={erbt}")
    ordner = [f"scalable/{k}" for k in kontexte] + (["22x22/status"] if status else [])
    z += ["Example=folder", "Directories=" + ",".join(ordner), ""]
    for k in kontexte:
        z += [f"[scalable/{k}]", f"Context={KONTEXTE[k]}", "Size=128", "MinSize=8", "MaxSize=512", "Type=Scalable", ""]
    if status:   # Menüleisten-Symbole (Vektoren, darum für 16–48 px gültig)
        z += ["[22x22/status]", "Context=Status", "Size=22", "MinSize=16", "MaxSize=48", "Type=Scalable", ""]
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
    z = ["[Icon Theme]", f"Name={ORIGINALE}", "Comment=Original-Icons der Apps (hicolor) – für die Icon-Packs Kai und Seezeichen",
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


def bauen(ziel_root, rollen, logo=None):
    """logo: Pfad, an den das Nordlicht-Zeichen (Kai, Tag) als allgemeines hicolor-Icon geschrieben wird."""
    ziel_root = Path(ziel_root)
    # GTK sucht „hicolor“ immer zuletzt, egal wo es in Inherits steht – dann gewönne Papirus gegen die
    # Original-Icons der Apps. „Nordlicht-Originale“ zeigt nur auf die apps-Ordner von hicolor und lässt
    # sich vor Papirus einreihen; Status-Symbole der Menüleiste kommen so weiter von Papirus.
    originale_bauen(ziel_root)
    daten = {stil: lade(stil) for stil in STILE}
    for look_id, r in rollen["looks"].items():
        stil = r["sprache"]
        titel, text = STILE[stil]
        modus = "nacht" if r.get("modus") == "dunkel" else "tag"
        name = r["theme"]
        ziel = ziel_root / name
        n = 0
        kontexte = set()
        for motiv, (kontext, namen) in NAMEN.items():
            svg = icon(stil, modus, motiv, daten[stil])
            if svg is None:
                print(f"  ! {stil}: Motiv {motiv} fehlt")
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
        # nm-applet-Symbole → Papirus-Menüleistensymbole derselben Helligkeit (siehe NM_STATUS)
        status = ziel / "22x22" / "status"
        status.mkdir(parents=True, exist_ok=True)
        for nm, papirus in NM_STATUS.items():
            p = status / f"{nm}.svg"
            if p.exists() or p.is_symlink():
                p.unlink()
            p.symlink_to(f"../../../{r['papirus']}/22x22/panel/{papirus}.svg")
        erbt = f"{ORIGINALE},{r['papirus']},Adwaita,hicolor"
        (ziel / "index.theme").write_text(index_theme(
            name, f"Nordlicht Icons {titel} ({'Nacht' if modus == 'nacht' else 'Tag'}) – {text}", erbt,
            sorted(kontexte), status=True), encoding="utf-8")
        print(f"  {name}: {n} Icon-Namen ({titel}, {modus})")
    if logo:   # hicolor/nordlicht.svg: Anmeldebild, Rückfall für fremde Icon-Themes
        Path(logo).write_text(icon("kai", "tag", "logo", daten["kai"]), encoding="utf-8")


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
    ap.add_argument("--logo", help="zusätzlich das Logo (Kai) hierhin schreiben, z.B. …/hicolor/scalable/apps/nordlicht.svg")
    a = ap.parse_args()
    if a.vorschau:
        vorschau(a.vorschau)
    if a.ziel:
        bauen(a.ziel, json.loads(Path(a.rollen).read_text(encoding="utf-8")), a.logo)


if __name__ == "__main__":
    main()
