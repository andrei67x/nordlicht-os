"""Bedienung (passiv) – Dinge, die nicht kaputt sind, aber stören oder verwirren."""
from collections import defaultdict
from pathlib import Path

from kern import Fund, pruefung


@pruefung("Apps mit gleichem Namen", "ux")
def doppelte_apps(ktx):
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
    except (ImportError, ValueError):
        return
    namen = defaultdict(list)
    for a in Gio.AppInfo.get_all():
        if a.should_show():
            namen[a.get_display_name().strip().lower()].append(a.get_id() or "?")
    doppelt = {k: v for k, v in namen.items() if len(v) > 1}
    if doppelt:
        yield Fund("niedrig", f"{len(doppelt)} App-Name{'n sind' if len(doppelt) > 1 else ' ist'} im Launchpad doppelt",
                   "Man weiß nicht, welches der beiden Symbole das richtige ist.",
                   beleg="\n".join(f"{k}: {', '.join(v)}" for k, v in list(doppelt.items())[:15]),
                   bereich="Kontor & Apps")


@pruefung("Autostart", "ux")
def autostart(ktx):
    aktiv = {}
    for ort in (Path("/etc/xdg/autostart"), ktx.home / ".config/autostart"):
        if not ort.is_dir():
            continue
        for f in ort.glob("*.desktop"):
            text = f.read_text(errors="replace")
            versteckt = "Hidden=true" in text
            nur = [z.split("=", 1)[1] for z in text.splitlines() if z.startswith("OnlyShowIn=")]
            nicht = [z.split("=", 1)[1] for z in text.splitlines() if z.startswith("NotShowIn=")]
            if nur and "XFCE" not in nur[0]:
                versteckt = True
            if nicht and "XFCE" in nicht[0]:
                versteckt = True
            if versteckt:
                aktiv.pop(f.name, None)
            else:
                aktiv[f.name] = str(f)
    if len(aktiv) > 18:
        yield Fund("niedrig", f"{len(aktiv)} Programme starten nach dem Anmelden mit",
                   "Viele Autostarts verlangsamen das Anmelden und kosten Speicher.",
                   beleg="\n".join(sorted(aktiv)), tipp="Einstellungen → Sitzung und Startverhalten → Automatisch starten")


@pruefung("Mitteilungen stumm", "ux")
def nicht_stoeren(ktx):
    if ktx.xfconf("xfce4-notifyd", "/do-not-disturb") == "true":
        yield Fund("info", "„Nicht stören“ ist an", "Mitteilungen (auch Update-Hinweise) erscheinen nicht.",
                   tipp="Glocke in der Menüleiste → Nicht stören aus", bereich="Menüleiste & Dock")
