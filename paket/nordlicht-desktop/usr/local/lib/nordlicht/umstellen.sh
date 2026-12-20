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
# (Designsprache „Leuchtsignal“, eigenes Icon-Pack, Fensterleisten, Dock; eigenes Hintergrundbild bleibt)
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

# --- Einmalig (0.8.5.9): „Programme“ in der Seitenleiste von Thunar (wie beim Mac) ---
if [[ ! -f "$STATE/programme-0859" ]]; then
  touch "$STATE/programme-0859"
  nordlicht-apps --programme >/dev/null 2>&1
  ordner="$HOME/.local/share/nordlicht/Programme"
  if [[ -d "$ordner" ]]; then
    bm="$HOME/.config/gtk-3.0/bookmarks"
    mkdir -p "${bm%/*}"
    uri="file://${ordner// /%20}"
    if ! grep -q "^$uri " "$bm" 2>/dev/null; then
      { printf '%s Programme\n' "$uri"; cat "$bm" 2>/dev/null || true; } > "$bm.neu" && mv "$bm.neu" "$bm"
    fi
  fi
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

# --- Bei jeder Umstellung (0.8.5.9): Apps-Kachel im Dock – nach dem echten Zustand ---
# Der Merker von 0.8.5.5 half nicht, wenn das Dock die Kachel später wieder verlor oder das Konto
# von einem älteren Stick kam. Darum: Plank abwarten, dann Datei und Liste prüfen und ggf. ergänzen.
(
  schema='net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/'
  launcher="$HOME/.config/plank/dock1/launchers/nordlicht-apps.dockitem"
  for _ in $(seq 30); do pgrep -u "$(id -u)" -x plank >/dev/null && break; sleep 1; done
  sleep 3
  items="$(gsettings get "$schema" dock-items 2>/dev/null)" || exit 0
  [[ -f "$launcher" && "$items" == *nordlicht-apps.dockitem* ]] && exit 0
  mkdir -p "${launcher%/*}"
  printf '[PlankDockItemPreferences]\nLauncher=file:///usr/share/applications/nordlicht-apps.desktop\n' > "$launcher"
  sleep 3   # Plank hängt die neue Datei hinten an – dann an Platz 2 (nach dem Dateimanager) rücken
  items="$(gsettings get "$schema" dock-items 2>/dev/null)" || exit 0
  items="${items//\'nordlicht-apps.dockitem\', /}"; items="${items//, \'nordlicht-apps.dockitem\'/}"
  items="${items//\'nordlicht-apps.dockitem\'/}"
  if [[ "$items" == *"'nordlicht-files.dockitem'"* ]]; then
    items="${items/\'nordlicht-files.dockitem\'/\'nordlicht-files.dockitem\', \'nordlicht-apps.dockitem\'}"
  elif [[ "$items" =~ \[[[:space:]]*\] ]]; then
    items="['nordlicht-apps.dockitem']"
  else
    items="${items/[/[\'nordlicht-apps.dockitem\', }"
  fi
  gsettings set "$schema" dock-items "${items#@as }" 2>/dev/null
) >/dev/null 2>&1 &

# Fenstermanager höchstens einmal neu starten – und danach nachsehen, dass er läuft
(( wm_neu )) && (/usr/local/lib/nordlicht/sitzung-pruefen --wm-neustart >/dev/null 2>&1 &)

# Menüleiste erst neu starten, wenn sie läuft (sonst: „Leiste konnte nicht neu gestartet werden“)
(( panel_neu )) && (/usr/local/lib/nordlicht/panel-neustart >/dev/null 2>&1 &)
exit 0
