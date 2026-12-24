#!/usr/bin/env bash
# umstellen.sh – einmalige Umstellungen bestehender Konten nach Updates.
# Läuft aus nordlicht-erststart, aber nur wenn sich die Paketversion seit dem letzten
# Login geändert hat (~/.config/nordlicht/umgestellt). Jeder Block merkt sich zusätzlich
# selbst, dass er erledigt ist – neue Blöcke einfach unten anhängen.
STATE="${STATE:-$HOME/.config/nordlicht}"
mkdir -p "$STATE"
panel_neu=0
wm_neu=0
vm=0; systemd-detect-virt -q --vm 2>/dev/null && vm=1

# --- Einmalig nach dem Update auf 0.8.5: Look neu anwenden ---
# (damalige Designsprache, eigenes Icon-Pack, Fensterleisten, Dock; eigenes Hintergrundbild bleibt)
if [[ ! -f "$STATE/design-085" && -s "$STATE/look" ]]; then
  touch "$STATE/design-085"
  (sleep 4; NL_OHNE_HINTERGRUND=1 nordlicht-look --anwenden "$(cat "$STATE/look")" >/dev/null 2>&1) &
fi

# --- Einmalig (0.8.5): Fenster-/Arbeitsflächen-Menü neben dem Logo aus der Menüleiste nehmen ---
if [[ ! -f "$STATE/panel-085" ]]; then
  touch "$STATE/panel-085"
  geaendert=0
  for panel in $(xfconf-query -c xfce4-panel -p /panels 2>/dev/null | grep -E '^[0-9]+$'); do
    behalten=(); weg=0
    for p in $(xfconf-query -c xfce4-panel -p "/panels/panel-$panel/plugin-ids" 2>/dev/null | grep -E '^[0-9]+$'); do
      if [[ "$(xfconf-query -c xfce4-panel -p "/plugins/plugin-$p" 2>/dev/null)" == windowmenu ]]; then
        xfconf-query -c xfce4-panel -p "/plugins/plugin-$p" -r -R 2>/dev/null
        geaendert=1; weg=1
      else
        behalten+=(-t int -s "$p")
      fi
    done
    (( weg && ${#behalten[@]} )) && xfconf-query -c xfce4-panel -p "/panels/panel-$panel/plugin-ids" --force-array "${behalten[@]}" 2>/dev/null
  done
  (( geaendert )) && panel_neu=1
fi

# --- Einmalig (0.8.5.1): Logo oben links = Systemmenü, Programme über Apps-Kachel und ⌘ + Leertaste ---
if [[ ! -f "$STATE/system-0851" ]]; then
  touch "$STATE/system-0851"
  for panel in $(xfconf-query -c xfce4-panel -p /panels 2>/dev/null | grep -E '^[0-9]+$'); do
    for p in $(xfconf-query -c xfce4-panel -p "/panels/panel-$panel/plugin-ids" 2>/dev/null | grep -E '^[0-9]+$'); do
      [[ "$(xfconf-query -c xfce4-panel -p "/plugins/plugin-$p" 2>/dev/null)" == whiskermenu ]] || continue
      b="/plugins/plugin-$p"
      xfconf-query -c xfce4-panel -p "$b" -r -R 2>/dev/null
      xfconf-query -c xfce4-panel -p "$b" -n -t string -s applicationsmenu
      xfconf-query -c xfce4-panel -p "$b/button-icon" -n -t string -s nordlicht
      for k in show-button-title show-generic-names show-tooltips; do xfconf-query -c xfce4-panel -p "$b/$k" -n -t bool -s false; done
      for k in show-menu-icons custom-menu; do xfconf-query -c xfce4-panel -p "$b/$k" -n -t bool -s true; done
      xfconf-query -c xfce4-panel -p "$b/custom-menu-file" -n -t string -s /usr/share/nordlicht/systemmenue/nordlicht-system.menu
      panel_neu=1
    done
  done
  # ⌘ + Leertaste: Suche statt Whisker-Menü (nur wenn noch die alte Belegung drin ist)
  k='/commands/custom/<Super>space'
  [[ "$(xfconf-query -c xfce4-keyboard-shortcuts -p "$k" 2>/dev/null)" == xfce4-popup-whiskermenu ]] \
    && xfconf-query -c xfce4-keyboard-shortcuts -p "$k" -s 'nordlicht-apps'
  # App-Übersicht: Icon-Raster, mittig, schließt beim Wegklicken (eigene Einstellungen bleiben)
  af() { xfconf-query -c xfce4-appfinder -p "$1" >/dev/null 2>&1 || xfconf-query -c xfce4-appfinder -p "$1" -n -t "$2" -s "$3"; }
  af /icon-view bool true; af /item-icon-size uint 4; af /category-icon-size uint 1; af /always-center bool true
  af /single-window bool true; af /close-on-focus-lost bool true; af /single-click-execute bool true
  af /remember-category bool false; af /enable-service bool true; af /hide-window-decorations bool true
  af /hide-category-pane bool false; af /last/window-width int 940; af /last/window-height int 640
  af /last/pane-position int 210
  # Apps-Kachel ins Dock (gleich nach „Dateien“)
  schema='net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/'
  items="$(gsettings get "$schema" dock-items 2>/dev/null)"
  if [[ -n "$items" && "$items" != *nordlicht-apps.dockitem* ]]; then
    mkdir -p "$HOME/.config/plank/dock1/launchers"
    printf '[PlankDockItemPreferences]\nLauncher=file:///usr/share/applications/nordlicht-apps.desktop\n' \
      > "$HOME/.config/plank/dock1/launchers/nordlicht-apps.dockitem"
    if [[ "$items" == *"'nordlicht-files.dockitem'"* ]]; then
      items="${items/\'nordlicht-files.dockitem\'/\'nordlicht-files.dockitem\', \'nordlicht-apps.dockitem\'}"
    elif [[ "$items" == *"[]"* ]]; then
      items="['nordlicht-apps.dockitem']"
    else
      items="${items/[/[\'nordlicht-apps.dockitem\', }"
    fi
    # Plank hängt eine neue Launcher-Datei selbst hinten an – danach die gewünschte Reihenfolge setzen
    (sleep 3; gsettings set "$schema" dock-items "$items" 2>/dev/null) &
  fi
fi
# --- Einmalig (0.8.5.2): ⌘ + Leertaste öffnet das Nordlicht-Launchpad statt des App-Finders ---
if [[ ! -f "$STATE/launchpad-0852" ]]; then
  touch "$STATE/launchpad-0852"
  k='/commands/custom/<Super>space'
  case "$(xfconf-query -c xfce4-keyboard-shortcuts -p "$k" 2>/dev/null)" in
    xfce4-appfinder|"xfce4-appfinder -c"|xfce4-popup-whiskermenu)
      xfconf-query -c xfce4-keyboard-shortcuts -p "$k" -s 'nordlicht-apps' ;;
  esac
fi
# --- Einmalig (0.8.5.3): Fenster ruckelfrei verschieben – Bildsynchronisation über GLX ---
if [[ ! -f "$STATE/vsync-0853" ]]; then
  touch "$STATE/vsync-0853"
  # (nicht in virtuellen Maschinen – dort rechnet die CPU, GLX ließ xfwm4 dort sogar abstürzen)
  if (( ! vm )) && ! xfconf-query -c xfwm4 -p /general/vblank_mode >/dev/null 2>&1; then
    xfconf-query -c xfwm4 -p /general/vblank_mode -n -t string -s glx 2>/dev/null; wm_neu=1
  fi
fi

# --- Einmalig (0.8.5.4): App-Finder und Whisker aus dem Weg, Heimnetz-Firewall erklärt ---
if [[ ! -f "$STATE/aufraeumen-0854" ]]; then
  touch "$STATE/aufraeumen-0854"
  # alte Belegung von ⌘ + Leertaste (falls noch da) auf das Launchpad
  k='/commands/custom/<Super>space'
  case "$(xfconf-query -c xfce4-keyboard-shortcuts -p "$k" 2>/dev/null)" in
    xfce4-appfinder*|xfce4-popup-whiskermenu) xfconf-query -c xfce4-keyboard-shortcuts -p "$k" -s 'nordlicht-apps' ;;
  esac
fi

# --- Einmalig (0.8.5.5): Apps-Kachel im Dock – nach dem echten Zustand, nicht nach Merkern ---
# Ältere Umstellungen hatten sich „erledigt“ gemerkt, auch wenn die Kachel nie ankam
# (z.B. Konto von einem älteren Stick übernommen oder gsettings beim Anmelden noch nicht bereit).
if [[ ! -f "$STATE/apps-kachel-0855" ]]; then
  schema='net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/'
  launcher="$HOME/.config/plank/dock1/launchers/nordlicht-apps.dockitem"
  items=""
  for _ in 1 2 3 4 5; do items="$(gsettings get "$schema" dock-items 2>/dev/null)" && [[ -n "$items" ]] && break; sleep 2; done
  if [[ -n "$items" ]]; then
    touch "$STATE/apps-kachel-0855"
    if [[ ! -f "$launcher" || "$items" != *nordlicht-apps.dockitem* ]]; then
      mkdir -p "${launcher%/*}"
      printf '[PlankDockItemPreferences]\nLauncher=file:///usr/share/applications/nordlicht-apps.desktop\n' > "$launcher"
      if [[ "$items" != *nordlicht-apps.dockitem* ]]; then
        if [[ "$items" == *"'nordlicht-files.dockitem'"* ]]; then
          items="${items/\'nordlicht-files.dockitem\'/\'nordlicht-files.dockitem\', \'nordlicht-apps.dockitem\'}"
        elif [[ "$items" == *"[]"* ]]; then
          items="['nordlicht-apps.dockitem']"
        else
          items="${items/[/[\'nordlicht-apps.dockitem\', }"
        fi
      fi
      # Plank hängt eine neue Launcher-Datei selbst hinten an – danach die Reihenfolge setzen
      (sleep 4; gsettings set "$schema" dock-items "$items" 2>/dev/null) &
    fi
  fi
fi

# --- Einmalig (0.8.5.5): Netzwerk- und Bluetooth-Menü wie die Menüleiste (dunkel/hell) ---
if [[ ! -f "$STATE/tray-0855" ]]; then
  touch "$STATE/tray-0855"
  mkdir -p "$HOME/.config/autostart"
  for p in nm-applet:nm-applet blueman:blueman-applet; do
    datei="$HOME/.config/autostart/${p%%:*}.desktop"
    [[ -e "$datei" ]] && continue   # eigene Einstellung (z.B. abgeschaltet) bleibt
    [[ -f "/etc/xdg/autostart/${p%%:*}.desktop" ]] || continue
    sed -e "s|^Exec=.*|Exec=/usr/local/bin/nordlicht-tray ${p#*:}|" -e '/^TryExec=/d' \
      "/etc/xdg/autostart/${p%%:*}.desktop" > "$datei"
  done
  (sleep 6; nordlicht-tray --neu >/dev/null 2>&1) &
fi

# --- Einmalig (0.8.5.5): in virtuellen Maschinen ohne Grafikbeschleunigung keine GLX-Synchronisation ---
# (dort rechnet die CPU jedes Bild selbst – das verursachte Schlieren und Ruckeln beim Verschieben)
if [[ ! -f "$STATE/vm-0855" ]]; then
  touch "$STATE/vm-0855"
  if (( vm )) && [[ "$(xfconf-query -c xfwm4 -p /general/vblank_mode 2>/dev/null)" != off ]]; then
    xfconf-query -c xfwm4 -p /general/vblank_mode -n -t string -s off 2>/dev/null; wm_neu=1
  fi
fi

# --- Einmalig (0.8.5.7): Bildschirmfotos & Aufnahmen mit „Bildschirmfoto“ (nordlicht-foto) ---
# Nur Kürzel umstellen, die noch frei sind oder auf xfce4-screenshooter zeigen – eigene bleiben.
if [[ ! -f "$STATE/foto-0857" ]]; then
  touch "$STATE/foto-0857"
  while IFS='|' read -r taste befehl; do
    for zweig in custom default; do
      alt="$(xfconf-query -c xfce4-keyboard-shortcuts -p "/commands/$zweig/$taste" 2>/dev/null)"
      [[ -n "$alt" ]] && break
    done
    case "$alt" in
      ""|xfce4-screenshooter*) xfconf-query -c xfce4-keyboard-shortcuts -p "/commands/custom/$taste" -n -t string -s "$befehl" 2>/dev/null ;;
    esac
  done <<'K'
<Shift><Super>3|nordlicht-foto --bildschirm
<Shift><Super>4|nordlicht-foto --bereich
<Shift><Super>5|nordlicht-foto --leiste
Print|nordlicht-foto --bereich --bearbeiten
<Alt>Print|nordlicht-foto --fenster --bearbeiten
<Primary>Print|nordlicht-foto --bildschirm --bearbeiten
<Shift>Print|nordlicht-foto --letzter --bearbeiten
K
fi

# --- Einmalig (0.8.5.11): Fensterleisten neu laden – die Leuchtlinie unter der Titelleiste ist jetzt
# deckend (vorher schien dort eine feine Linie Hintergrundbild durch). xfwm4 liest die neuen Bilder
# erst, wenn sich das Theme ändert: kurz umschalten und zurück, ohne Neustart.
if [[ ! -f "$STATE/leiste-08511" ]]; then
  touch "$STATE/leiste-08511"
  t="$(xfconf-query -c xfwm4 -p /general/theme 2>/dev/null)"
  if [[ "$t" == Nordlicht* ]]; then
    xfconf-query -c xfwm4 -p /general/theme -s Default 2>/dev/null
    sleep 1
    xfconf-query -c xfwm4 -p /general/theme -s "$t" 2>/dev/null
  fi
fi

# --- Einmalig (0.9.0): Designsprachen Kai und Seezeichen ersetzen alle früheren Looks ---
# Früherer Look -> Kai bzw. Seezeichen (siehe nordlicht-look, neue_id). Das Hintergrundbild wird nur
# getauscht, wenn es eines der früheren Nordlicht-Bilder war (die gibt es nicht mehr) – eigene bleiben.
if [[ ! -f "$STATE/design-090" ]]; then
  touch "$STATE/design-090"
  rm -f "$STATE/icon-stil"
  mon="$(xrandr --listmonitors 2>/dev/null | awk 'NR==2 {print $NF}')"
  bild="$(xfconf-query -c xfce4-desktop -p "/backdrop/screen0/monitor${mon}/workspace0/last-image" 2>/dev/null)"
  ohne=""
  if [[ -n "$bild" && -f "$bild" && "$bild" != /usr/share/backgrounds/nordlicht/* && "$bild" != /usr/share/nordlicht/themes/* ]]; then
    ohne=1
  fi
  (sleep 4; NL_OHNE_HINTERGRUND="$ohne" nordlicht-look --anwenden "$(cat "$STATE/look" 2>/dev/null)" >/dev/null 2>&1) &
fi

# --- Einmalig (0.9.1): Dock kompakter – Icons 40 statt 44 px, Lupe 130 % (nur wenn noch die alte Vorgabe gilt) ---
if [[ ! -f "$STATE/dock-091" ]]; then
  touch "$STATE/dock-091"
  d=/net/launchpad/plank/docks/dock1
  g="$(dconf read "$d/icon-size" 2>/dev/null)"
  [[ -z "$g" || "$g" == 44 ]] && dconf write "$d/icon-size" 40 2>/dev/null
  z="$(dconf read "$d/zoom-percent" 2>/dev/null)"
  [[ -z "$z" || "$z" == 140 ]] && dconf write "$d/zoom-percent" 130 2>/dev/null
fi

# --- Einmalig (0.9.1): „Einstellungen“ im Dock öffnet die neue Nordlicht-Übersicht ---
if [[ ! -f "$STATE/einstellungen-091" ]]; then
  touch "$STATE/einstellungen-091"
  for f in "$HOME"/.config/plank/dock1/launchers/*.dockitem; do
    [[ -f "$f" ]] && grep -q 'applications/xfce-settings-manager.desktop' "$f" && \
      sed -i 's|applications/xfce-settings-manager.desktop|applications/nordlicht-einstellungen.desktop|' "$f"
  done
fi

# --- Einmalig (0.9.3.2): Tastaturlicht-Tasten (F5/F6) – nur, wo sie noch frei sind ---
if [[ ! -f "$STATE/tastaturlicht-0932" ]] && [[ -n "$(ls /sys/class/leds/ 2>/dev/null | grep kbd_backlight)" ]]; then
  touch "$STATE/tastaturlicht-0932"
  for t in 'XF86KbdBrightnessUp:hoch' 'XF86KbdBrightnessDown:runter'; do
    k="/commands/custom/${t%%:*}"
    xfconf-query -c xfce4-keyboard-shortcuts -p "$k" >/dev/null 2>&1 || \
      xfconf-query -c xfce4-keyboard-shortcuts -p "$k" -n -t string -s "nordlicht-tastaturlicht ${t#*:}" 2>/dev/null
  done
fi

# --- Einmalig (0.9.3.2): Dock über dock-starten (gibt vorher die Anzeige an systemd weiter) ---
if [[ ! -f "$STATE/dock-0932" ]]; then
  touch "$STATE/dock-0932"
  a="$HOME/.config/autostart/plank.desktop"
  [[ -f "$a" ]] && grep -qx 'Exec=plank' "$a" && sed -i 's|^Exec=plank$|Exec=/usr/local/lib/nordlicht/dock-starten|' "$a"
fi

# --- Einmalig (0.9.3.2): Ordner wieder im Dateimanager öffnen, wenn ein Code-Editor sie übernommen hat ---
if [[ ! -f "$STATE/ordner-0932" ]]; then
  touch "$STATE/ordner-0932"
  o="$(xdg-mime query default inode/directory 2>/dev/null)"
  if [[ "$o" =~ (codium|vscode|code-oss|^code\.desktop|sublime|geany|kate|xarchiver|file-roller|engrampa) ]] \
     && [[ -f /usr/share/applications/thunar.desktop ]]; then
    xdg-mime default thunar.desktop inode/directory 2>/dev/null
  fi
fi

# --- Einmalig (0.9.4): Dock bleibt stehen, nur im Vollbild weg (der Dock-Wächter holt es per Maus) ---
if [[ ! -f "$STATE/dock-094" ]]; then
  touch "$STATE/dock-094"
  d=/net/launchpad/plank/docks/dock1/hide-mode
  case "$(dconf read "$d" 2>/dev/null)" in ""|"'window-dodge'"|"'intelligent'"|"'dodge-maximized'") dconf write "$d" "'none'" 2>/dev/null ;; esac
  # Wächter gleich starten (sonst erst nach dem nächsten Anmelden über dock-starten)
  (/usr/local/lib/nordlicht/dock-waechter >/dev/null 2>&1 &)
fi

# --- Einmalig (0.9.4): Dateien (Thunar) wie der Finder – Favoriten, Werkzeugleiste ohne Menüleiste ---
if [[ ! -f "$STATE/dateien-094" ]]; then
  touch "$STATE/dateien-094"
  (sleep 6; /usr/local/lib/nordlicht/dateien-einrichten >/dev/null 2>&1) &   # nach „Programme“ (sitzung-pruefen)
fi

# --- Einmalig (0.9.4): Notizen statt Mousepad im Dock, Textdateien öffnen sich in „Text“ ---
if [[ ! -f "$STATE/text-094" ]]; then
  touch "$STATE/text-094"
  for f in "$HOME"/.config/plank/dock1/launchers/*.dockitem; do
    [[ -f "$f" ]] && grep -qE 'applications/(org\.xfce\.)?mousepad\.desktop' "$f" && \
      sed -i -E 's#applications/(org\.xfce\.)?mousepad\.desktop#applications/nordlicht-notizen.desktop#' "$f"
  done
  for t in text/plain text/markdown text/x-log application/x-shellscript text/x-python3 application/json; do
    case "$(xdg-mime query default "$t" 2>/dev/null)" in
      ""|*mousepad*) xdg-mime default nordlicht-text.desktop "$t" 2>/dev/null ;;
    esac
  done
fi

# --- Einmalig (0.9.4): Kontor ist abgelöst (Einstellungen → Apps holen) – Kachel aus dem Dock nehmen ---
if [[ ! -f "$STATE/kontor-094" ]]; then
  touch "$STATE/kontor-094"
  for f in "$HOME"/.config/plank/dock1/launchers/*.dockitem; do
    [[ -f "$f" ]] && grep -q 'applications/nordlicht-kontor.desktop' "$f" && rm -f "$f"
  done
  d=/net/launchpad/plank/docks/dock1/dock-items
  alt="$(dconf read "$d" 2>/dev/null)"
  if [[ "$alt" == *nordlicht-kontor.dockitem* ]]; then
    neu="$(printf '%s' "$alt" | sed "s/, *'nordlicht-kontor.dockitem'//; s/'nordlicht-kontor.dockitem', *//")"
    dconf write "$d" "$neu" 2>/dev/null
  fi
fi

# --- Einmalig (0.9.4): eigenes Mitteilungszentrum statt xfce4-notifyd ---
if [[ ! -f "$STATE/mitteilungen-094" ]]; then
  touch "$STATE/mitteilungen-094"
  a="$HOME/.config/autostart/xfce4-notifyd.desktop"
  if [[ ! -f "$a" ]]; then
    mkdir -p "${a%/*}"
    printf '[Desktop Entry]\nType=Application\nName=Xfce Notification Daemon\nExec=/usr/lib/x86_64-linux-gnu/xfce4/notifyd/xfce4-notifyd\nHidden=true\n' > "$a"
  fi
  # Glocke von xfce4-notifyd aus der Menüleiste – die neue sitzt im Statusbereich
  for panel in $(xfconf-query -c xfce4-panel -p /panels 2>/dev/null | grep -E '^[0-9]+$'); do
    behalten=(); weg=0
    for p in $(xfconf-query -c xfce4-panel -p "/panels/panel-$panel/plugin-ids" 2>/dev/null | grep -E '^[0-9]+$'); do
      if [[ "$(xfconf-query -c xfce4-panel -p "/plugins/plugin-$p" 2>/dev/null)" == notification-plugin ]]; then
        xfconf-query -c xfce4-panel -p "/plugins/plugin-$p" -r -R 2>/dev/null; weg=1
      else
        behalten+=(-t int -s "$p")
      fi
    done
    if (( weg && ${#behalten[@]} )); then
      xfconf-query -c xfce4-panel -p "/panels/panel-$panel/plugin-ids" --force-array "${behalten[@]}" 2>/dev/null
      panel_neu=1
    fi
  done
  # laufenden xfce4-notifyd ablösen (der neue Dienst übernimmt den D-Bus-Namen)
  ( systemctl --user stop xfce4-notifyd.service >/dev/null 2>&1; pkill -u "$(id -u)" -x xfce4-notifyd 2>/dev/null
    sleep 1; setsid /usr/local/bin/nordlicht-mitteilungen >/dev/null 2>&1 & ) &
fi

# Apps-Kachel im Dock und „Programme“ in Thunar: prüft sitzung-pruefen (bis es einmal geklappt hat)
# Fenstermanager höchstens einmal neu starten – und danach nachsehen, dass er läuft
if (( wm_neu )); then (/usr/local/lib/nordlicht/sitzung-pruefen --wm-neustart >/dev/null 2>&1 &)
else (/usr/local/lib/nordlicht/sitzung-pruefen >/dev/null 2>&1 &); fi

# Menüleiste erst neu starten, wenn sie läuft (sonst: „Leiste konnte nicht neu gestartet werden“)
(( panel_neu )) && (/usr/local/lib/nordlicht/panel-neustart >/dev/null 2>&1 &)
exit 0
