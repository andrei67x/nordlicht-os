"""Fehler melden – Fehlerbericht aus Nordlicht OS als vorausgefülltes GitHub-Issue.

Ablauf: Bereich, Titel und Beschreibung eintragen → Nordlicht hängt Systeminfos und die
Warnungen seit dem Start an (vorher unkenntlich gemacht: Benutzer- und Rechnername,
WLAN-Namen, E-Mail-, IP- und MAC-Adressen) → der Browser öffnet die GitHub-Seite
„New issue“ mit allem schon ausgefüllt, man klickt nur noch „Create“.
Jeder Bericht wird zusätzlich unter ~/Fehlerberichte/ gespeichert (auch ohne Internet,
später erneut sendbar). Bildschirmfotos lassen sich nicht per Link übergeben – sie liegen
im Bericht-Ordner und werden auf GitHub einfach ins Textfeld gezogen.

Aufruf:
  nordlicht-fehler-melden [--bereich NAME] [--titel TEXT] [--anhang DATEI]
                          [--text TEXT] [--schritte TEXT] [--bild PNG]
      --text/--schritte füllen „Was ist passiert?“ und „Nachstellen“ vor, --bild hängt ein
      Bildschirmfoto an (z.B. vom Lotsen) – es muss vor dem Senden geprüft werden
  nordlicht-fehler-melden --nur-text      Systeminfos + Protokoll so ausgeben, wie sie gesendet würden
"""
import datetime
import getpass
import os
import pwd
import re
import socket
import subprocess
import sys
import urllib.parse
from pathlib import Path

ZIEL_STANDARD = "https://github.com/andrei67x/nordlicht-os"
VORLAGE = "fehlerbericht.yml"
MAX_URL = 7600          # GitHub antwortet bei längeren Links mit „414 URI Too Long“
ORDNER = Path.home() / "Fehlerberichte"
BEREICHE = ["Desktop & Looks", "Menüleiste & Dock", "Widgets", "Kontor & Apps", "Updates",
            "Installation & SSD", "Netzwerk & Bluetooth", "Ton, Bild & Bildschirm",
            "T2-Mac & Hardware", "Anderes"]


# ------------------------------------------------------------------ Hilfen ---
def lies_datei(pfad, default=""):
    try:
        return Path(pfad).read_text(errors="replace").strip()
    except OSError:
        return default


def lauf(*cmd, timeout=8):
    try:
        return subprocess.run(list(cmd), capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def schluessel_werte(text):
    return dict(z.split("=", 1) for z in text.splitlines() if "=" in z and not z.startswith("#"))


def ziel_repo():
    conf = schluessel_werte(lies_datei("/usr/share/nordlicht/fehlerbericht.conf"))
    url = conf.get("ZIEL", ZIEL_STANDARD).strip().strip('"').rstrip("/")
    return url if re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", url) else ZIEL_STANDARD


# ------------------------------------------------------------- Datenschutz ---
_MAC = re.compile(r"\b[0-9a-f]{2}(?::[0-9a-f]{2}){5}\b", re.I)
_IP4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IP6 = re.compile(r"(?<![\w:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![\w:])", re.I)
_MAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")


def _ip6_ersetzen(m):
    s = m.group(0)
    # Uhrzeiten (14:22:13) und Ähnliches stehen lassen – echte Adressen haben :: oder Hex-Buchstaben
    if "::" not in s and not re.search(r"[a-f]", s, re.I):
        return s
    if s.count(":") < 2 or s in ("::", ":::"):
        return s
    return "‹ipv6›"


def private_woerter():
    """Wörter, die nicht in einem öffentlichen Bericht landen sollen."""
    w = set()
    try:
        u = pwd.getpwuid(os.getuid())
        w.add(u.pw_name)
        voll = u.pw_gecos.split(",")[0].strip()
        if voll:
            w.add(voll)
            w.update(t for t in voll.split() if len(t) >= 3)
    except KeyError:
        pass
    w.add(getpass.getuser())
    w.add(socket.gethostname())
    w.add(socket.gethostname().split(".")[0])
    # gespeicherte Netze (WLAN-Namen) – gehören zum Wohnort, nicht in einen Fehlerbericht
    for name in lauf("nmcli", "-t", "-f", "NAME", "connection", "show").splitlines():
        name = name.replace("\\:", ":").strip()
        if len(name) >= 3 and name.lower() not in ("lo", "wired connection 1", "kabelgebundene verbindung 1"):
            w.add(name)
    # allgemeine Wörter nie ersetzen (sonst wird der Bericht unlesbar)
    harmlos = {"nordlicht", "root", "live", "user", "debian", "localhost", "mac", "macbook"}
    return sorted((x for x in w if x and len(x) >= 3 and x.lower() not in harmlos), key=len, reverse=True)


def schwaerzen(text, woerter=None):
    if not text:
        return text
    text = text.replace(str(Path.home()), "~")
    for wort in (woerter if woerter is not None else private_woerter()):
        text = re.sub(rf"(?<![\w-]){re.escape(wort)}(?![\w-])", "‹privat›", text, flags=re.I)
    text = _MAIL.sub("‹e-mail›", text)
    text = _MAC.sub("‹mac›", text)
    text = _IP4.sub(lambda m: m.group(0) if m.group(0).startswith(("127.", "0.")) else "‹ip›", text)
    text = _IP6.sub(_ip6_ersetzen, text)
    return text


# ----------------------------------------------------------------- Sammeln ---
def systeminfo():
    """Liste (Name, Wert) – nur Technik, nichts Persönliches."""
    zeilen = []
    rel = schluessel_werte(lies_datei("/etc/nordlicht-release"))
    paket = lauf("dpkg-query", "-W", "-f=${Version}", "nordlicht-desktop")
    v = paket.split("-")[0] if paket else rel.get("VERSION", "?")
    zeilen.append(("Nordlicht", f"{v} (Paket {paket or '?'}) · ISO {rel.get('ISO_VERSION') or rel.get('VERSION', '?')}"))
    if not os.path.isdir("/run/live/medium") and os.path.exists("/etc/nordlicht/installiert"):
        daten = "auf der SSD installiert"
    else:
        try:
            daten = "Stick mit Persistenz" if any(os.scandir("/run/live/persistence")) else "Stick ohne Persistenz (Live)"
        except OSError:
            daten = "Stick ohne Persistenz (Live)"
    zeilen.append(("Läuft als", daten))
    modell = lies_datei("/sys/class/dmi/id/product_name")
    t2 = re.search(r"106b:180[12]", lauf("lspci", "-n"), re.I)
    zeilen.append(("Mac", f"{modell or '?'}{' · T2-Chip' if t2 else ''}"))
    virt = lauf("systemd-detect-virt")
    if virt and virt != "none":
        zeilen.append(("Virtuelle Maschine", virt))
    cpu = next((re.sub(r"\s+", " ", z.split(":", 1)[1]).strip() for z in lies_datei("/proc/cpuinfo").splitlines()
                if z.startswith("model name")), "?")
    ram = next((f"{round(int(z.split()[1]) / 1048576)} GB" for z in lies_datei("/proc/meminfo").splitlines()
                if z.startswith("MemTotal:")), "?")
    zeilen.append(("Prozessor", f"{cpu} · {os.cpu_count()} Kerne · {ram} RAM"))
    grafik = [re.sub(r"\s*\(rev [0-9a-f]+\)", "", z.split(": ", 1)[-1]) for z in lauf("lspci").splitlines()
              if re.search(r"VGA|3D controller|Display controller", z)]
    if grafik:
        zeilen.append(("Grafik", " · ".join(grafik)))
    renderer = next((z.split(":", 1)[1].strip() for z in lauf("glxinfo", "-B").splitlines()
                     if "OpenGL renderer" in z), "")
    if renderer:
        zeilen.append(("OpenGL", renderer))
    zeilen.append(("Kernel", os.uname().release))
    deb = schluessel_werte(lies_datei("/etc/os-release")).get("PRETTY_NAME", "").strip('"')
    if deb:
        zeilen.append(("Basis", deb))
    schirme = re.findall(r"^(\S+) connected(?: primary)? (\d+x\d+)", lauf("xrandr", "--current"), re.M)
    skal = schluessel_werte(lies_datei(Path.home() / ".config/nordlicht/anzeige.conf")).get("SKALIERUNG", "").strip('"')
    if schirme:
        zeilen.append(("Bildschirm", " · ".join(f"{n} {g}" for n, g in schirme) + (f" · Skalierung {skal}" if skal else "")))
    look = lies_datei(Path.home() / ".config/nordlicht/look")
    modus = lies_datei(Path.home() / ".config/nordlicht/look-modus")
    if look:
        zeilen.append(("Look", look + (f" ({modus})" if modus else "")))
    vblank = lauf("xfconf-query", "-c", "xfwm4", "-p", "/general/vblank_mode")
    comp = lauf("xfconf-query", "-c", "xfwm4", "-p", "/general/use_compositing")
    if vblank or comp:
        zeilen.append(("Fensterverwaltung", f"Compositing {comp or '?'} · vblank {vblank or 'Standard'}"))
    zeilen.append(("Sprache", os.environ.get("LANG", "?")))
    try:
        up = float(lies_datei("/proc/uptime", "0").split()[0])
        zeilen.append(("Läuft seit", f"{int(up // 3600)} h {int(up % 3600 // 60)} min"))
    except (ValueError, IndexError):
        pass
    return zeilen


def protokoll(anhang=None):
    teile = []
    if anhang:
        teile.append(f"== {Path(anhang).name} (letzte Zeilen) ==")
        teile.extend(lies_datei(anhang).splitlines()[-150:])
    journal = lauf("journalctl", "-b", "-p", "warning", "-o", "short-monotonic", "--no-pager", "-q", "-n", "150",
                   timeout=15)
    if not journal or "insufficient permissions" in journal or "No journal files" in journal:
        journal = lauf("journalctl", "--user", "-b", "-p", "warning", "-o", "short-monotonic", "--no-pager", "-q",
                       "-n", "150", timeout=15)
    if journal:
        teile.append("== Warnungen und Fehler seit dem Start (journalctl -b -p warning) ==")
        teile.extend(journal.splitlines())
    x = lies_datei(Path.home() / ".xsession-errors")
    if x:
        zeilen = [z for z in x.splitlines() if z.strip() and "Gtk-CRITICAL" not in z][-40:]
        if zeilen:
            teile.append("== ~/.xsession-errors (letzte Zeilen) ==")
            teile.extend(zeilen)
    return "\n".join(teile)


def system_markdown(info):
    zeilen = ["| | |", "|---|---|"]
    zeilen += [f"| {k} | {str(w).replace('|', '/')} |" for k, w in info]
    return "\n".join(zeilen)


# ------------------------------------------------------------------ Bericht ---
class Bericht:
    def __init__(self, bereich, titel, was, schritte, info_md, log):
        self.bereich, self.titel, self.was, self.schritte = bereich, titel.strip(), was.strip(), schritte.strip()
        self.info_md, self.log = info_md, log or ""

    @property
    def issue_titel(self):
        return f"[{self.bereich}] {self.titel or 'Fehler'}"

    def markdown(self, log=None):
        log = self.log if log is None else log
        teile = [f"# {self.issue_titel}", "", "### Was ist passiert?", self.was or "_(keine Angabe)_"]
        if self.schritte:
            teile += ["", "### So lässt es sich nachstellen", self.schritte]
        if self.info_md:
            teile += ["", "### System", self.info_md]
        if log:
            teile += ["", "### Protokoll", "```", log, "```"]
        return "\n".join(teile) + "\n"

    def link(self, repo):
        """Vorausgefüllte „New issue“-Seite. Zu lang → älteste Protokollzeilen fallen weg."""
        def bauen(log, was):
            felder = {"template": VORLAGE, "title": self.issue_titel, "was": was}
            if self.schritte:
                felder["schritte"] = self.schritte
            if self.info_md:
                felder["system"] = self.info_md
            if log:
                felder["protokoll"] = log
            return f"{repo}/issues/new?" + urllib.parse.urlencode(felder, quote_via=urllib.parse.quote)

        zeilen = self.log.splitlines()
        gekuerzt = False
        while True:
            log = "\n".join(zeilen)
            if gekuerzt and zeilen:
                log = "… (gekürzt – das ganze Protokoll liegt im Bericht-Ordner, gern als Datei anhängen)\n" + log
            url = bauen(log, self.was)
            if len(url) <= MAX_URL or not zeilen:
                break
            zeilen = zeilen[max(1, len(zeilen) // 6):]   # von vorn (älteste) kürzen
            gekuerzt = True
        if len(url) > MAX_URL:   # sehr lange Beschreibung: hinten kürzen
            was = self.was
            while len(url) > MAX_URL and len(was) > 200:
                was = was[: int(len(was) * 0.85)]
                url = bauen("", was + "\n\n… (gekürzt – vollständig im Bericht-Ordner)")
            gekuerzt = True
        return url, gekuerzt

    def speichern(self, bild=None):
        stempel = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
        kurz = re.sub(r"[^\w-]+", "-", self.titel.lower()).strip("-")[:40] or "fehler"
        ordner = ORDNER / f"{stempel}_{kurz}"
        n = 2
        while ordner.exists():
            ordner = ORDNER / f"{stempel}_{kurz}-{n}"
            n += 1
        ordner.mkdir(parents=True)
        (ordner / "bericht.md").write_text(self.markdown(), encoding="utf-8")
        if self.log:
            (ordner / "protokoll.txt").write_text(self.log + "\n", encoding="utf-8")
        if bild is not None:
            bild.savev(str(ordner / "bildschirmfoto.png"), "png", [], [])
        return ordner


def offene_berichte():
    """Gespeicherte, aber noch nicht gesendete Berichte (neueste zuerst)."""
    try:
        return sorted((d for d in ORDNER.iterdir() if (d / "link.txt").is_file() and not (d / "gesendet").exists()),
                      reverse=True)
    except OSError:
        return []


def oeffnen(url):
    for prog in (["xdg-open", url], ["exo-open", url], ["firefox-esr", url]):
        try:
            subprocess.Popen(prog, start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError:
            continue
    return False


def online():
    zustand = lauf("nmcli", "-t", "networking", "connectivity")
    return zustand in ("", "full", "limited", "unknown")


# -------------------------------------------------------------- Oberfläche ---
def gui(args):
    sys.path.insert(0, "/usr/local/lib/nordlicht/ui")
    import nlui
    from nlui import Gdk, GdkPixbuf, GLib, Gtk

    class Fenster(nlui.Fenster):
        def __init__(self):
            super().__init__("Fehler melden", "nordlicht-fehler-melden",
                             "Beschreib kurz, was nicht stimmt – Nordlicht bereitet daraus einen Eintrag auf GitHub vor.",
                             breite=640, wmname="nordlicht-fehler-melden")
            self.bild = None
            self.bild_geprueft = False
            self.anhang = args.get("anhang")
            self.repo = ziel_repo()

            offen = offene_berichte()
            if offen:
                b = Gtk.Button(label="Jetzt senden")
                b.connect("clicked", lambda *_: self.offenen_senden(offen[0]))
                n = len(offen)
                self.inhalt.pack_start(nlui.hinweis(
                    f"{n} gespeicherte{'r' if n == 1 else ''} Bericht{'' if n == 1 else 'e'} noch nicht gesendet",
                    offen[0].name, knopf=b), False, False, 0)

            self.inhalt.pack_start(nlui.abschnitt("Worum geht es?"), False, False, 0)
            reihe = Gtk.Box(spacing=8)
            self.bereich = Gtk.ComboBoxText()
            for b in BEREICHE:
                self.bereich.append_text(b)
            vorgabe = args.get("bereich")
            self.bereich.set_active(BEREICHE.index(vorgabe) if vorgabe in BEREICHE else len(BEREICHE) - 1)
            reihe.pack_start(self.bereich, False, False, 0)
            self.titel = Gtk.Entry(placeholder_text="Kurz in einem Satz, z.B. „Wetter-Widget zeigt einen Strich“",
                                   text=args.get("titel") or "")
            self.titel.connect("changed", lambda *_: self.pruefen())
            reihe.pack_start(self.titel, True, True, 0)
            self.inhalt.pack_start(reihe, False, False, 0)

            self.inhalt.pack_start(nlui.abschnitt("Was ist passiert?"), False, False, 0)
            self.inhalt.pack_start(nlui.label("Was hast du gemacht, was ist passiert – und was hättest du erwartet?",
                                              "nl-klein"), False, False, 0)
            self.was, rahmen = self.textfeld(110)
            self.was.get_buffer().connect("changed", lambda *_: self.pruefen())
            self.inhalt.pack_start(rahmen, False, False, 0)

            self.inhalt.pack_start(nlui.abschnitt("So lässt es sich nachstellen (optional)"), False, False, 0)
            self.schritte, rahmen = self.textfeld(70)
            self.schritte.get_buffer().set_text(args.get("schritte") or "1. \n2. \n3. ")
            self.inhalt.pack_start(rahmen, False, False, 0)

            self.inhalt.pack_start(nlui.abschnitt("Anhängen"), False, False, 0)
            lb = nlui.liste(Gtk.SelectionMode.NONE)
            self.sw_info = Gtk.Switch(active=True, valign=Gtk.Align.CENTER)
            lb.add(nlui.zeile("computer", "Systeminfos",
                              "Nordlicht-Version, Mac-Modell, Grafik, Bildschirm, Look", self.sw_info, 32))
            self.sw_log = Gtk.Switch(active=True, valign=Gtk.Align.CENTER)
            text = "Warnungen und Fehler seit dem letzten Start"
            if self.anhang:
                text = f"{Path(self.anhang).name} und Warnungen seit dem Start"
            lb.add(nlui.zeile("text-x-generic", "Protokoll", text, self.sw_log, 32))
            foto = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
            self.vorschaubild = Gtk.Image()
            foto.pack_start(self.vorschaubild, False, False, 0)
            self.foto_knopf = Gtk.Button(label="Aufnehmen")
            self.foto_knopf.connect("clicked", lambda *_: self.foto())
            foto.pack_start(self.foto_knopf, False, False, 0)
            self.bearbeiten_knopf = Gtk.Button(label="Verpixeln …", no_show_all=True,
                                               tooltip_text="Namen, E-Mails, Passwörter & Co. unkenntlich machen")
            self.bearbeiten_knopf.connect("clicked", lambda *_: self.bearbeiten())
            foto.pack_start(self.bearbeiten_knopf, False, False, 0)
            self.foto_zeile_text = "Fenster verschwindet kurz – vorher das Problem auf den Bildschirm holen"
            lb.add(nlui.zeile("camera-photo", "Bildschirmfoto", self.foto_zeile_text, foto, 32))
            self.foto_status = nlui.label("", "nl-klein")
            self.foto_status.set_no_show_all(True)
            self.inhalt.pack_start(lb, False, False, 0)
            self.inhalt.pack_start(self.foto_status, False, False, 0)
            for s in (self.sw_info, self.sw_log):
                s.connect("notify::active", lambda *_: self.vorschau_neu())

            self.inhalt.pack_start(nlui.hinweis(
                "Der Bericht ist öffentlich auf GitHub zu sehen",
                "Benutzer- und Rechnername, WLAN-Namen sowie E-Mail-, IP- und MAC-Adressen werden vorher "
                "unkenntlich gemacht. Zum Absenden brauchst du ein kostenloses GitHub-Konto – ohne Konto "
                "„Nur speichern“ und den Ordner anders weitergeben."), False, False, 6)

            self.exp = Gtk.Expander(label="Vorschau – genau das wird gesendet")
            self.vorschau = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                         monospace=True, left_margin=8, right_margin=8, top_margin=6, bottom_margin=6)
            self.exp.add(self.scroll(self.vorschau, 260))
            self.exp.connect("notify::expanded", lambda *_: self.vorschau_neu())
            self.inhalt.pack_start(self.exp, False, False, 0)

            self.knopf("Nur speichern", self.nur_speichern, links=True)
            self.knopf("Abbrechen", self.close)
            self.senden_knopf = self.knopf("Auf GitHub öffnen …", self.senden, haupt=True)

            self.info_md = self.log = None
            self.woerter = []
            # vom Lotsen (oder anderen Programmen) vorausgefüllt – erst jetzt, das Fenster ist fertig gebaut
            if args.get("text"):
                self.was.get_buffer().set_text(args["text"])
            if args.get("bild"):
                try:
                    self.bild = GdkPixbuf.Pixbuf.new_from_file(args["bild"])
                except GLib.Error:
                    self.bild = None
                if self.bild is not None:
                    self.bild_anzeigen(geprueft=False)
                    self.foto_knopf.set_label("Neu aufnehmen")
                    self.bearbeiten_knopf.show()
            self.pruefen()
            self.titel.grab_focus()

            def sammeln():
                woerter = private_woerter()
                info = system_markdown(systeminfo())
                log = protokoll(self.anhang)
                return woerter, schwaerzen(info, woerter), schwaerzen(log, woerter)

            def fertig(erg):
                if isinstance(erg, Exception):
                    erg = ([], "", "")
                self.woerter, self.info_md, self.log = erg
                self.pruefen()
                self.vorschau_neu()
                return False
            nlui.hintergrund(sammeln, fertig)

        # ------------------------------------------------------------ Bausteine
        def textfeld(self, hoehe):
            tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=10, right_margin=10,
                              top_margin=8, bottom_margin=8, accepts_tab=False)
            rahmen = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_height=hoehe,
                                        shadow_type=Gtk.ShadowType.IN)
            rahmen.add(tv)
            return tv, rahmen

        @staticmethod
        def text(tv):
            b = tv.get_buffer()
            return b.get_text(b.get_start_iter(), b.get_end_iter(), False)

        def bericht(self):
            schritte = self.text(self.schritte)
            if not re.sub(r"^\s*\d+\.\s*$", "", schritte, flags=re.M).strip():
                schritte = ""
            w = self.woerter
            return Bericht(self.bereich.get_active_text() or "Anderes",
                           schwaerzen(self.titel.get_text(), w), schwaerzen(self.text(self.was), w),
                           schwaerzen(schritte, w),
                           (self.info_md or "") if self.sw_info.get_active() else "",
                           (self.log or "") if self.sw_log.get_active() else "")

        def pruefen(self):
            bereit = self.info_md is not None and bool(self.titel.get_text().strip()) \
                and len(self.text(self.was).strip()) >= 10
            self.senden_knopf.set_sensitive(bereit)
            if self.info_md is None:
                self.senden_knopf.set_label("Sammle Systeminfos …")
            else:
                self.senden_knopf.set_label("Auf GitHub öffnen …")

        def vorschau_neu(self):
            if not self.exp.get_expanded() or self.info_md is None:
                return
            self.vorschau.get_buffer().set_text(self.bericht().markdown())

        def foto(self):
            self.hide()

            def knipsen():
                fenster = Gdk.get_default_root_window()
                self.bild = Gdk.pixbuf_get_from_window(fenster, 0, 0, fenster.get_width(), fenster.get_height())
                self.show()
                self.present()
                if self.bild is not None:
                    self.bild_anzeigen(geprueft=False)
                    self.foto_knopf.set_label("Neu aufnehmen")
                    self.bearbeiten_knopf.show()
                    # gleich zum Prüfen öffnen – Bildschirmfotos zeigen oft mehr, als man denkt
                    GLib.timeout_add(250, lambda: (self.bearbeiten(), False)[1])
                return False
            GLib.timeout_add(1200, knipsen)

        def bild_anzeigen(self, geprueft):
            b = self.bild.get_width()
            klein = self.bild.scale_simple(96, max(1, round(96 * self.bild.get_height() / b)),
                                           GdkPixbuf.InterpType.BILINEAR)
            self.vorschaubild.set_from_pixbuf(klein)
            self.bild_geprueft = geprueft
            if geprueft:
                self.foto_status.set_markup("✓ Bildschirmfoto geprüft – so wird es angehängt.")
            else:
                self.foto_status.set_markup(
                    "<b>Bitte prüfen:</b> Das Bildschirmfoto wird <b>nicht</b> automatisch geschwärzt. "
                    "Namen, E-Mails, Passwörter oder Chats vorher mit „Verpixeln …“ unkenntlich machen.")
            self.foto_status.show()

        def bearbeiten(self):
            if self.bild is None:
                return
            sys.path.insert(0, "/usr/local/lib/nordlicht/foto")
            from editor import Editor

            def uebernehmen(pb):
                self.bild = pb
                self.bild_anzeigen(geprueft=True)

            ed = Editor(self.bild, uebernehmen=uebernehmen, werkzeug="pixel",
                        hinweis="<b>Bevor es öffentlich wird:</b> Alles Private (Namen, E-Mails, Passwörter, "
                                "Chats, Adressen) mit dem <b>Verpixeln</b>-Werkzeug überziehen, dann "
                                "<b>Übernehmen</b>. Zuschneiden (C) hilft auch.")
            ed.set_transient_for(self)
            ed.set_modal(True)
            # ohne Änderung geschlossen = angesehen und für unbedenklich gehalten
            ed.connect("destroy", lambda *_: self.bild_geprueft
                       or self.bild_anzeigen(geprueft=not ed.formen and not ed.verlauf))

        # ------------------------------------------------------------ Aktionen
        def nur_speichern(self):
            b = self.bericht()
            ordner = b.speichern(self.bild)
            url, _ = b.link(self.repo)
            (ordner / "link.txt").write_text(url + "\n", encoding="utf-8")
            nlui.befehl("xdg-open", str(ordner))
            self.melden("Bericht gespeichert", GLib.markup_escape_text(
                f"Er liegt in {str(ordner).replace(str(Path.home()), '~')}.\n"
                "Senden kannst du ihn später hier über „Jetzt senden“ – oder du gibst den Ordner anders weiter."))
            self.close()

        def senden(self):
            if self.bild is not None and not self.bild_geprueft:
                dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                                        buttons=Gtk.ButtonsType.NONE, text="Bildschirmfoto ungeprüft anhängen?")
                dlg.format_secondary_text("Der Bericht ist öffentlich. Auf dem Bild können Namen, E-Mails oder "
                                          "Passwörter zu sehen sein – die werden nicht automatisch geschwärzt.")
                dlg.add_button("Trotzdem senden", Gtk.ResponseType.APPLY)
                dlg.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
                dlg.add_button("Jetzt prüfen", Gtk.ResponseType.OK).get_style_context().add_class("suggested-action")
                antwort = dlg.run()
                dlg.destroy()
                if antwort == Gtk.ResponseType.OK:
                    self.bearbeiten()
                if antwort != Gtk.ResponseType.APPLY:
                    return
            b = self.bericht()
            ordner = b.speichern(self.bild)
            url, gekuerzt = b.link(self.repo)
            (ordner / "link.txt").write_text(url + "\n", encoding="utf-8")
            if not online():
                self.melden("Gerade kein Internet", GLib.markup_escape_text(
                    "Der Bericht ist gespeichert. Sobald du wieder online bist, „Fehler melden“ öffnen und "
                    "„Jetzt senden“ klicken."), "network-offline")
                self.close()
                return
            self.ausliefern(ordner, url, gekuerzt or self.bild is not None)

        def ausliefern(self, ordner, url, ordner_zeigen):
            oeffnen(url)
            (ordner / "gesendet").write_text(datetime.datetime.now().isoformat(timespec="seconds") + "\n")
            text = ("Im Browser ist der Bericht fertig ausgefüllt – dort nur noch prüfen und unten auf "
                    "„Create“ klicken. Falls GitHub nach der Anmeldung fragt: einmal anmelden, dann geht es weiter.")
            if ordner_zeigen:
                nlui.befehl("xdg-open", str(ordner))
                extra = []
                if (ordner / "bildschirmfoto.png").exists():
                    extra.append("das Bildschirmfoto")
                if (ordner / "protokoll.txt").exists():
                    extra.append("das ganze Protokoll")
                if extra:
                    text += ("\n\nIm geöffneten Ordner liegen " + " und ".join(extra) +
                             " – einfach in ein Textfeld auf der GitHub-Seite ziehen.")
            self.melden("Fast geschafft", GLib.markup_escape_text(text), "nordlicht-fehler-melden")
            self.close()

        def offenen_senden(self, ordner):
            url = lies_datei(ordner / "link.txt")
            if not url.startswith(self.repo + "/issues/new?") and not url.startswith("https://github.com/"):
                self.melden("Der gespeicherte Bericht ist unvollständig", str(ordner.name), "dialog-error")
                return
            if not online():
                self.melden("Gerade kein Internet", "Bitte später noch einmal versuchen.", "network-offline")
                return
            self.ausliefern(ordner, url, True)

    nlui.starten(Fenster())


def main():
    args, rest = {}, sys.argv[1:]
    while rest:
        a = rest.pop(0)
        if a in ("--bereich", "--titel", "--anhang", "--text", "--schritte", "--bild") and rest:
            args[a[2:]] = rest.pop(0)
        elif a == "--nur-text":
            args["nur_text"] = True
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            print(f"Unbekannte Option: {a}", file=sys.stderr)
            return 2
    for k in ("anhang", "bild"):
        if args.get(k) and not os.access(args[k], os.R_OK):
            args.pop(k)
    if args.get("nur_text"):
        w = private_woerter()
        print(schwaerzen(system_markdown(systeminfo()), w))
        print()
        print(schwaerzen(protokoll(args.get("anhang")), w))
        return 0
    gui(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
