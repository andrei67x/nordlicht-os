# ui.sh – gemeinsame Helfer für die Nordlicht-Fenster (wird per "source" geladen).
#
# Alle Dialoge sind für 96 dpi und Schriftgröße 10 entworfen. Wird die Schrift größer
# (Skalierung 125 %, großer Bildschirm, Look mit größerer Schrift), wachsen die Fenster
# hier automatisch mit – sonst würde Text abgeschnitten. Höchstens 92 % des Bildschirms.

_nl_ui_faktor=""
_nl_ui_max_b=0
_nl_ui_max_h=0

_nl_ui_messen() {
  [[ -n "$_nl_ui_faktor" ]] && return
  local dpi schrift groesse hidpi bw bh
  dpi="$(xfconf-query -c xsettings -p /Xft/DPI 2>/dev/null)"
  [[ "$dpi" =~ ^[0-9]+$ ]] && (( dpi >= 48 )) || dpi=96
  schrift="$(xfconf-query -c xsettings -p /Gtk/FontName 2>/dev/null)"
  groesse="${schrift##* }"
  [[ "$groesse" =~ ^[0-9]+([.][0-9]+)?$ ]] || groesse=10
  hidpi="$(xfconf-query -c xsettings -p /Gdk/WindowScalingFactor 2>/dev/null)"
  [[ "$hidpi" =~ ^[0-9]+$ ]] && (( hidpi > 0 )) || hidpi=1
  read -r bw bh <<<"$(xrandr --current --listmonitors 2>/dev/null | awk '
    NR > 1 { split($3, g, /[\/x+]/); z = g[1] " " g[3]; if ($2 ~ /\*/) { print z; f = 1; exit } if (e == "") e = z }
    END { if (!f && e != "") print e }')"
  [[ "$bw" =~ ^[0-9]+$ ]] || bw=0
  [[ "$bh" =~ ^[0-9]+$ ]] || bh=0
  _nl_ui_faktor="$(awk -v d="$dpi" -v g="$groesse" 'BEGIN { f = d / 96 * g / 10; if (f < 1) f = 1; if (f > 2.5) f = 2.5; printf "%.3f", f }')"
  _nl_ui_max_b=$(( bw * 92 / 100 / hidpi ))
  _nl_ui_max_h=$(( bh * 85 / 100 / hidpi ))
}

# nl_px BREITE|HOEHE N  ->  skalierte Pixel (auf den Bildschirm begrenzt)
nl_px() {
  _nl_ui_messen
  local max=$_nl_ui_max_b
  [[ "$1" == hoehe ]] && max=$_nl_ui_max_h
  awk -v n="$2" -v f="$_nl_ui_faktor" -v m="$max" 'BEGIN { v = int(n * f + 0.5); if (m > 200 && v > m) v = m; print v }'
}

# yad mit mitwachsenden Fenstern: --width=/--height= werden umgerechnet
yad() {
  local a neu=()
  for a in "$@"; do
    case "$a" in
      --width=[0-9]*)  neu+=("--width=$(nl_px breite "${a#--width=}")") ;;
      --height=[0-9]*) neu+=("--height=$(nl_px hoehe "${a#--height=}")") ;;
      *)               neu+=("$a") ;;
    esac
  done
  command yad "${neu[@]}"
}
