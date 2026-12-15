# modus.sh – In welcher Form läuft Nordlicht gerade? (zum Einbinden mit "source")
#
#   nl_ist_live            vom USB-Stick (Live-System)
#   nl_ist_installiert     fest installiert (z.B. auf der Mac-SSD neben macOS)
#   nl_persistenz_aktiv    Live-System speichert Änderungen auf dem Stick
#   nl_speichert           Änderungen bleiben erhalten (installiert oder mit Persistenz)
#   nl_bootpartition       Gerät der Boot-Partition NLBOOT auf dem Start-Stick (leer = keine)
#   nl_kernel_tauschbar    neue Kernel werden auch wirklich gestartet
#   nl_modus               live | live-persistenz | installiert

nl_ist_live() {
  [[ -d /run/live/medium ]] || grep -qw 'boot=live' /proc/cmdline 2>/dev/null
}

nl_ist_installiert() {
  ! nl_ist_live && [[ -f /etc/nordlicht/installiert ]]
}

nl_persistenz_aktiv() {
  nl_ist_live && [[ -n "$(ls -A /run/live/persistence 2>/dev/null)" ]]
}

nl_stick() {   # Laufwerk, von dem das Live-System gestartet wurde (z.B. /dev/sdb)
  local src parent
  src="$(findmnt -n -o SOURCE /run/live/medium 2>/dev/null)" || return 1
  [[ -n "$src" ]] || return 1
  parent="$(lsblk -no PKNAME "$src" 2>/dev/null | head -n1)"
  echo "/dev/${parent:-${src#/dev/}}"
}

nl_bootpartition() {
  local stick
  nl_ist_live || return 1
  stick="$(nl_stick)" || return 1
  lsblk -lnpo NAME,LABEL "$stick" 2>/dev/null | awk '$2=="NLBOOT"{print $1; exit}'
}

nl_speichert() {   # bleibt nach dem Neustart erhalten? (installiert oder Stick mit Persistenz)
  nl_ist_installiert || nl_persistenz_aktiv
}

nl_kernel_tauschbar() {
  nl_ist_installiert && return 0
  nl_persistenz_aktiv && [[ -n "$(nl_bootpartition)" ]]
}

nl_modus() {
  if nl_ist_live; then
    if nl_persistenz_aktiv; then echo live-persistenz; else echo live; fi
  elif nl_ist_installiert; then
    echo installiert
  else
    echo unbekannt
  fi
}
