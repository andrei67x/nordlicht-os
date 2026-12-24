"""appsorte – Programm oder Werkzeug? (0.9.4)

Das Launchpad und der Ordner „Programme“ zeigen nur Programme, die man zum Arbeiten öffnet. Einstellungen,
Systemfunktionen und Helfer (Lautstärkeregler, Netzwerkverbindungen, Installieren, Lotse …) gehören in die
Einstellungen – dort zeigt sie die Kachel ihres Bereichs oder der Bereich „Werkzeuge“.
"""
import os

# Desktop-Kategorien von Einstellungsdialogen
EINSTELLUNGEN = {"Settings", "DesktopSettings", "HardwareSettings", "X-XFCE-SettingsDialog", "X-XFCE-PersonalSettings",
                 "X-XFCE-HardwareSettings", "X-XFCE-SystemSettings", "X-GNOME-Settings-Panel", "X-GNOME-NetworkSettings",
                 "X-GNOME-PersonalSettings", "X-GNOME-SystemSettings"}

# Werkzeuge und Systemfunktionen, die keine Einstellungs-Kategorie tragen
WERKZEUGE = {
    # Nordlicht
    "nordlicht-installieren.desktop", "nordlicht-aktualisieren.desktop", "nordlicht-fehler-melden.desktop",
    "nordlicht-lotse.desktop", "nordlicht-willkommen.desktop", "nordlicht-neuigkeiten.desktop",
    "nordlicht-heimnetz.desktop", "nordlicht-sicherheit.desktop", "nordlicht-widgets.desktop",
    "nordlicht-look.desktop", "nordlicht-looks.desktop", "nordlicht-einrichtung.desktop",
    "nordlicht-ssd-protokoll.desktop", "nordlicht-anzeige.desktop",
    "nordlicht-persistenz.desktop", "nordlicht-t2-firmware.desktop",
    # System & Geräte
    "blueman-manager.desktop", "blueman-adapters.desktop", "nm-connection-editor.desktop",
    "firewall-config.desktop", "gufw.desktop", "pavucontrol.desktop", "org.pulseaudio.pavucontrol.desktop",
    "org.gnome.DiskUtility.desktop", "gnome-disks.desktop", "gparted.desktop", "system-config-printer.desktop",
    "xfce4-power-manager-settings.desktop", "org.xfce.PowerManager.desktop",
    # Helfer ohne eigenen Arbeitszweck
    "conky.desktop", "yad-icon-browser.desktop", "thunar-bulk-rename.desktop", "xfce4-appfinder.desktop",
    "xfce4-run.desktop", "thunar-settings.desktop", "xfce4-about.desktop", "debian-uxterm.desktop",
    "debian-xterm.desktop", "display-im6.q16.desktop", "im-config.desktop", "org.freedesktop.IBus.Setup.desktop",
    "ibus-setup.desktop", "vim.desktop", "lxpolkit.desktop", "nm-applet.desktop", "xfce4-notifyd-config.desktop",
    "mate-polkit.desktop", "org.gnome.seahorse.Application.desktop", "seahorse.desktop",
}

# Nirgends zeigen: von Nordlicht-Apps abgelöst (bleiben installiert, falls schon da) oder bloße Helfer,
# die es anderswo schon gibt (Abmelden im Systemmenü, Plank = das Dock selbst, Bildbetrachter von ImageMagick)
ERSETZT = {"org.xfce.mousepad.desktop", "mousepad.desktop", "org.xfce.mousepad-settings.desktop",
           "nordlicht-kontor.desktop", "plank.desktop", "xfce4-session-logout.desktop",
           "display-im6.q16.desktop", "display-im7.q16.desktop", "display-im6.desktop", "display-im7.desktop"}
# Nur auf dem Stick sinnvoll
NUR_LIVE = {"nordlicht-persistenz.desktop", "nordlicht-installieren.desktop"}

# Bleiben trotz Einstellungs-Kategorie im Launchpad (Einstieg in die Einstellungen selbst)
PROGRAMME = {"nordlicht-einstellungen.desktop"}

ALS_ROOT = ("pkexec", "gksu", "gksudo", "kdesu", "sudo", "su-to-root")


def kategorien(info):
    return {k for k in (info.get_categories() or "").split(";") if k}


def ist_werkzeug(info):
    """True für Einstellungen, Systemfunktionen und Helfer – sie gehören nicht ins Launchpad."""
    i = info.get_id() or ""
    if ausgeblendet(info):
        return False
    if i in PROGRAMME:
        return False
    if i in WERKZEUGE:
        return True
    if kategorien(info) & EINSTELLUNGEN:
        return True
    befehl = (info.get_commandline() or "").split()
    if befehl and os.path.basename(befehl[0].strip('"')) in ALS_ROOT:   # „… (als root)“
        return True
    return False


def ausgeblendet(info):
    """True für Einträge, die weder ins Launchpad noch in die Einstellungen gehören."""
    if (info.get_id() or "") in ERSETZT:
        return True
    # Xfce-Helfer „Webbrowser“, „E-Mail-Programm“, „Dateiverwaltung“ … starten nur das Standardprogramm,
    # das selbst schon im Launchpad steht
    return (info.get_commandline() or "").startswith("exo-open --launch")


def ist_programm(info):
    """True für Programme, die ins Launchpad und in den Ordner „Programme“ gehören."""
    return not ausgeblendet(info) and not ist_werkzeug(info)


def programme(infos):
    """Nur die Programme aus einer Liste von Gio.AppInfo."""
    return [a for a in infos if ist_programm(a)]
