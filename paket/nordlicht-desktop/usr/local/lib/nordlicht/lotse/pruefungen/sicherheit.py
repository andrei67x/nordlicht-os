"""Sicherheit – ohne root, nur lesen. Nichts wird geändert."""
import os
import re
import stat
import time
from pathlib import Path

from kern import Fund, pruefung


@pruefung("Firewall", "sicherheit")
def firewall(ktx):
    if ktx.text("systemctl", "show", "-p", "LoadState", "--value", "nordlicht-firewall") != "loaded":
        return   # kein systemd oder kein Nordlicht-Paket – nichts Verlässliches zu sagen
    aktiv = ktx.text("systemctl", "is-active", "nordlicht-firewall") or ktx.lauf(
        "systemctl", "is-active", "nordlicht-firewall")[1]
    an = ktx.text("systemctl", "is-enabled", "nordlicht-firewall")
    if aktiv != "active":
        yield Fund("hoch", "Firewall ist aus",
                   "Eingehende Verbindungen werden nicht gefiltert – jeder Dienst, der auf einem Port lauscht, "
                   "ist aus dem Netz erreichbar.",
                   beleg=f"nordlicht-firewall: {aktiv or 'unbekannt'} / {an or 'unbekannt'}",
                   tipp="sudo systemctl enable --now nordlicht-firewall", bereich="Netzwerk & Bluetooth")
    elif an not in ("enabled", "static", "alias"):
        yield Fund("mittel", "Firewall startet nach einem Neustart nicht mit",
                   "Sie läuft gerade, ist aber nicht für den Systemstart eingeschaltet.",
                   beleg=f"is-enabled: {an or 'unbekannt'}", tipp="sudo systemctl enable nordlicht-firewall",
                   bereich="Netzwerk & Bluetooth")


@pruefung("Offene Ports", "sicherheit")
def ports(ktx):
    rc, aus = ktx.lauf("ss", "-Htuln")
    if rc != 0:
        return
    firewall_an = ktx.lauf("systemctl", "is-active", "nordlicht-firewall")[1] == "active"
    bekannt = {"5353": "mDNS/Avahi", "68": "DHCP", "546": "DHCPv6", "53317": "LocalSend",
               "22000": "Syncthing", "21027": "Syncthing", "323": "chrony"}
    offen = []
    for z in aus.splitlines():
        teile = z.split()
        if len(teile) < 5:
            continue
        proto, lokal = teile[0], teile[4]
        adr, _, port = lokal.rpartition(":")
        adr = adr.strip("[]").split("%")[0]
        if adr.startswith("127.") or adr in ("::1", "localhost") or port in bekannt:
            continue
        offen.append(f"{proto} {lokal}")
    if offen:
        yield Fund("niedrig" if firewall_an else "hoch",
                   f"{len(offen)} Dienst{'e lauschen' if len(offen) > 1 else ' lauscht'} im Netz",
                   ("Die Firewall blockt sie von außen – trotzdem lohnt ein Blick, ob sie gebraucht werden."
                    if firewall_an else "Ohne Firewall sind diese Ports aus dem Netz erreichbar."),
                   beleg="\n".join(offen[:30]), tipp="Welcher Dienst dahintersteckt: sudo ss -tulnp",
                   bereich="Netzwerk & Bluetooth")


@pruefung("sudo ohne Passwort", "sicherheit")
def sudo(ktx):
    # sudo -n führt `true` nur aus, wenn KEIN Passwort nötig ist (NOPASSWD oder gerade erst eingegeben)
    rc, _ = ktx.lauf("sudo", "-n", "true", timeout=8)
    if rc != 0:
        return
    rc, liste = ktx.lauf("sudo", "-n", "-l", timeout=8)
    if "NOPASSWD" not in liste:
        return   # nur ein frischer Zeitstempel – kein Dauerzustand
    if ktx.live:
        yield Fund("info", "Live-System: sudo fragt nicht nach einem Passwort",
                   "So ist das Live-System gedacht. Auf der SSD-Installation fragt sudo immer.",
                   beleg=kurz_nopasswd(liste))
    else:
        yield Fund("hoch", "sudo funktioniert ohne Passwort",
                   "Jedes Programm, das unter deinem Konto läuft, kann so unbemerkt root werden.",
                   beleg=kurz_nopasswd(liste),
                   tipp="Eintrag mit NOPASSWD in /etc/sudoers.d/ entfernen (sudo visudo -f DATEI).")


def kurz_nopasswd(liste):
    return "\n".join(z.strip() for z in liste.splitlines() if "NOPASSWD" in z)[:600]


@pruefung("Härtung (nordlicht-haerten)", "sicherheit")
def haerten(ktx):
    if not Path("/usr/local/sbin/nordlicht-haerten").exists():
        return
    rc, aus = ktx.lauf("/usr/local/sbin/nordlicht-haerten", "--pruefen", timeout=30)
    for z in aus.splitlines():
        z = z.strip()
        if z.startswith("offen:"):
            yield Fund("mittel", "Härtung offen: " + z[6:].strip(),
                       "nordlicht-haerten läuft bei jedem Start und hätte das erledigen sollen.",
                       tipp="sudo /usr/local/sbin/nordlicht-haerten", bereich="Updates")
    zustand = ktx.text("systemctl", "is-failed", "nordlicht-haerten")
    if zustand == "failed":
        yield Fund("mittel", "Dienst nordlicht-haerten ist beim Start fehlgeschlagen",
                   beleg=ktx.text("systemctl", "status", "--no-pager", "-n", "15", "nordlicht-haerten")[-1500:])


@pruefung("Verschlüsselung", "sicherheit")
def verschluesselung(ktx):
    if ktx.live:
        if ktx.persistenz:
            rc, aus = ktx.lauf("lsblk", "-rno", "TYPE,MOUNTPOINTS")
            if "crypt" not in aus:
                yield Fund("mittel", "Persistenz auf dem Stick ist nicht verschlüsselt",
                           "Wer den Stick findet, kann deine Dateien und gespeicherten Passwörter lesen.",
                           tipp="Persistenz neu einrichten und dabei „verschlüsseln“ wählen.",
                           bereich="Installation & SSD")
        return
    quelle = ktx.text("findmnt", "-no", "SOURCE", "/")
    if not quelle.startswith("/dev/"):
        return   # overlay, Netzlaufwerk, Container – keine verlässliche Aussage
    rc, kette = ktx.lauf("lsblk", "-sno", "TYPE", quelle)
    if rc == 0 and "crypt" not in kette:
        yield Fund("hoch", "Systemlaufwerk ist nicht verschlüsselt",
                   "Wird der Mac gestohlen, sind alle Dateien ohne Passwort lesbar.",
                   beleg=f"/ liegt auf {quelle or '?'} ({' → '.join(kette.split()) or '?'})",
                   tipp="Nordlicht mit Verschlüsselung (LUKS) neu installieren.", bereich="Installation & SSD")


@pruefung("Anmeldung & Bildschirmsperre", "sicherheit")
def anmeldung(ktx):
    if not ktx.live:
        auto = ""
        for f in [Path("/etc/lightdm/lightdm.conf"), *sorted(Path("/etc/lightdm/lightdm.conf.d").glob("*.conf"))]:
            try:
                for z in f.read_text(errors="replace").splitlines():
                    m = re.match(r"\s*autologin-user\s*=\s*(\S+)", z)
                    if m:
                        auto = f"{f}: {z.strip()}"
            except OSError:
                pass
        if auto:
            yield Fund("mittel", "Automatische Anmeldung ist an",
                       "Wer den Mac aufklappt, ist ohne Passwort in deinem Konto.", beleg=auto,
                       tipp="In den Einstellungen → Anmeldung die automatische Anmeldung ausschalten.")
    sperre = Path("/etc/xdg/autostart/light-locker.desktop")
    eigen = ktx.home / ".config/autostart/light-locker.desktop"
    aus = False
    try:
        aus = "Hidden=true" in eigen.read_text(errors="replace")
    except OSError:
        pass
    if not ktx.live and (aus or (not sperre.exists() and not eigen.exists())):
        yield Fund("mittel", "Bildschirmsperre startet nicht",
                   "Nach dem Zuklappen oder Ruhezustand ist der Bildschirm ohne Passwort offen.",
                   beleg=str(eigen if aus else sperre), tipp="light-locker im Autostart wieder einschalten.")


@pruefung("Rechte im Home-Ordner", "sicherheit")
def home_rechte(ktx):
    try:
        modus = ktx.home.stat().st_mode
    except OSError:
        return
    if modus & (stat.S_IROTH | stat.S_IXOTH):
        yield Fund("mittel", "Andere Konten können in deinen Home-Ordner schauen",
                   beleg=f"{ktx.home}: {stat.filemode(modus)}", tipp=f"chmod 750 {ktx.home}")
    ssh = ktx.home / ".ssh"
    if ssh.is_dir():
        for f in ssh.iterdir():
            try:
                m = f.stat().st_mode
            except OSError:
                continue
            if f.is_file() and not f.name.endswith(".pub") and f.name not in ("known_hosts", "config",
                                                                               "authorized_keys") \
                    and m & 0o077:
                yield Fund("hoch", f"SSH-Schlüssel {f.name} ist für andere lesbar",
                           beleg=f"{f}: {stat.filemode(m)}", tipp=f"chmod 600 {f}")


SCHLUESSEL_KOPF = (b"-----BEGIN PGP PRIVATE KEY BLOCK", b"-----BEGIN OPENSSH PRIVATE KEY",
                   b"-----BEGIN RSA PRIVATE KEY", b"-----BEGIN EC PRIVATE KEY", b"-----BEGIN PRIVATE KEY",
                   b"-----BEGIN ENCRYPTED PRIVATE KEY")


@pruefung("Private Schlüssel herumliegend", "sicherheit")
def schluessel(ktx):
    """Nur Dateinamen und die erste Zeile – der Inhalt wird nie gelesen oder angezeigt."""
    orte = ["Downloads", "Schreibtisch", "Desktop", "Dokumente", "Documents", "Öffentlich", "Public"]
    gefunden = []
    for o in orte:
        d = ktx.home / o
        if not d.is_dir():
            continue
        for wurzel, ordner, dateien in os.walk(d):
            ordner[:] = [x for x in ordner if not x.startswith(".")][:50]
            if wurzel.count(os.sep) - str(d).count(os.sep) > 2:
                ordner[:] = []
            for name in dateien[:500]:
                p = Path(wurzel, name)
                try:
                    if p.stat().st_size > 200_000:
                        continue
                    with p.open("rb") as fh:
                        kopf = fh.read(64)
                except OSError:
                    continue
                if kopf.lstrip().startswith(SCHLUESSEL_KOPF):
                    gefunden.append(str(p.relative_to(ktx.home)))
    if gefunden:
        oeffentlich = any(g.split("/")[0] in ("Öffentlich", "Public") for g in gefunden)
        yield Fund("kritisch" if oeffentlich else "hoch",
                   f"{len(gefunden)} private{'r' if len(gefunden) == 1 else ''} Schlüssel liegt offen herum",
                   "Private Schlüssel (GPG/SSH) gehören in einen Passwort-Manager oder nach ~/.ssh bzw. "
                   "~/.gnupg – nicht in Downloads oder auf den Schreibtisch. Der Inhalt wurde nicht gelesen.",
                   beleg="\n".join("~/" + g for g in gefunden[:20]),
                   tipp="Schlüssel sicher verwahren und die Datei löschen (shred -u DATEI).")


@pruefung("Beschreibbare Systemdateien", "sicherheit")
def schreibbar(ktx):
    treffer = []
    for wurzel in ("/usr/local", "/etc", "/opt"):
        rc, aus = ktx.lauf("find", wurzel, "-xdev", "-type", "f", "-perm", "-0002", "-print", timeout=25)
        treffer += [z for z in aus.splitlines() if z.startswith("/")]   # nur Treffer, keine find-Meldungen
    if treffer:
        yield Fund("hoch", f"{len(treffer)} Systemdatei{'en sind' if len(treffer) > 1 else ' ist'} für alle beschreibbar",
                   "Jedes Konto könnte sie verändern – bei Programmen oder Einstellungen ein Einfallstor.",
                   beleg="\n".join(treffer[:25]), tipp="sudo chmod o-w DATEI")
    rc, aus = ktx.lauf("find", "/usr/local", "/opt", "-xdev", "-perm", "-4000", "-type", "f", timeout=20)
    suid = [z for z in aus.splitlines() if z.startswith("/")]
    if suid:
        yield Fund("hoch", "Programme mit root-Rechten (setuid) außerhalb der Paketverwaltung",
                   beleg="\n".join(suid[:20]), tipp="Herkunft prüfen; ggf. sudo chmod u-s DATEI")


@pruefung("Kernel-Schutzeinstellungen", "sicherheit")
def sysctl(ktx):
    soll = {"kernel/kptr_restrict": 1, "kernel/dmesg_restrict": 1, "fs/protected_symlinks": 1,
            "fs/protected_hardlinks": 1, "kernel/yama/ptrace_scope": 1, "kernel/unprivileged_bpf_disabled": 1,
            "net/ipv4/conf/all/rp_filter": 1}
    schwach = []
    for k, mindest in soll.items():
        try:
            wert = int(Path("/proc/sys", k).read_text().split()[0])
        except (OSError, ValueError, IndexError):
            continue
        if wert < mindest:
            schwach.append(f"{k.replace('/', '.')} = {wert} (empfohlen ≥ {mindest})")
    if schwach:
        yield Fund("niedrig", f"{len(schwach)} Kernel-Schutzeinstellung{'en' if len(schwach) > 1 else ''} locker",
                   "Kein akutes Loch, aber ein paar einfache Härtungen sind nicht aktiv.",
                   beleg="\n".join(schwach), tipp="Per /etc/sysctl.d/90-nordlicht.conf setzen (nordlicht-haerten).")


@pruefung("Sicherheits-Updates", "sicherheit", dauer=40)
def updates(ktx):
    rc, aus = ktx.lauf("apt", "list", "--upgradable", timeout=30)
    zeilen = [z for z in aus.splitlines() if "/" in z and "Listing" not in z and "Auflistung" not in z]
    sicher = [z.split("/")[0] for z in zeilen if "-security" in z]
    if sicher:
        yield Fund("hoch" if len(sicher) >= 5 else "mittel",
                   f"{len(sicher)} Sicherheits-Update{'s' if len(sicher) > 1 else ''} nicht installiert",
                   beleg=", ".join(sicher[:40]), tipp="Updates installieren (Systemmenü → Nach Updates suchen).",
                   bereich="Updates")
    try:
        alter = (time.time() - Path("/var/lib/apt/lists").stat().st_mtime) / 86400
    except OSError:
        alter = 0
    if alter > 14:
        yield Fund("niedrig", f"Paketlisten seit {int(alter)} Tagen nicht aktualisiert",
                   "Neue Sicherheits-Updates werden erst nach dem Aktualisieren sichtbar.", bereich="Updates",
                   tipp="Nach Updates suchen.")
