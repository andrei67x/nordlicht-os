"""Nordlicht Widgets – Einstellungsfenster (Designsprache des Looks). Aufgerufen von `nordlicht-widgets` ohne Option.
Übernommen wird mit einem Aufruf `nordlicht-widgets --konfig …` (und ggf. `--ort`)."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/usr/local/lib/nordlicht/ui")
import nlui  # noqa: E402
from nlui import GLib, Gtk  # noqa: E402

CONF = Path.home() / ".config/nordlicht/widgets.conf"
ALLE = [  # id, Name, Icon, Beschreibung
    ("uhr", "Uhr & Datum", "org.xfce.panel.clock", "Große Uhrzeit, Datum, Kalenderwoche, Sonnenzeiten"),
    ("wetter", "Wetter", "gnome-weather", "Jetzt und die nächsten Tage – Ort unten einstellen"),
    ("kalender", "Kalender", "org.gnome.Calendar", "Monat mit Kalenderwochen und Feiertagen"),
    ("tide", "Tide St. Pauli", "nordlicht-widgets", "Pegel der Elbe mit Hoch- und Niedrigwasser"),
    ("system", "System", "utilities-system-monitor", "Prozessor, Arbeitsspeicher, Akku"),
    ("spruch", "Moin-Spruch", "nordlicht", "Ein norddeutscher Spruch pro Tag"),
]


def conf():
    c = dict(AN="true", WIDGETS="uhr wetter kalender tide", SEITE="rechts", ORT_NAME="Hamburg",
             FEIERTAGE="HH", MENUE_WETTER="true", MENUE_LAST="false")
    try:
        for z in CONF.read_text(encoding="utf-8").splitlines():
            if "=" in z and not z.startswith("#"):
                k, v = z.split("=", 1)
                c[k.strip()] = v.strip().strip('"')
    except OSError:
        pass
    return c


class Widgets(nlui.Fenster):
    def __init__(self):
        super().__init__("Widgets", "nordlicht-widgets",
                         "Was soll auf dem Schreibtisch stehen? Ziehen zum Verschieben, Ecke unten rechts für die Größe.",
                         breite=640, wmname="nordlicht-widgets", fenstertitel="Nordlicht Widgets")
        self.c = conf()
        aktiv = self.c["WIDGETS"].split()
        # Reihenfolge: aktive zuerst (in ihrer Reihenfolge), dann die übrigen
        self.reihe = [w for w in aktiv if w in dict((a[0], a) for a in ALLE)] + [a[0] for a in ALLE if a[0] not in aktiv]
        self.an = {a[0]: a[0] in aktiv for a in ALLE}

        oben = nlui.liste(Gtk.SelectionMode.NONE)
        self.haupt = Gtk.Switch(active=self.c["AN"] == "true", valign=Gtk.Align.CENTER)
        oben.add(nlui.zeile("nordlicht-widgets", "Widgets auf dem Schreibtisch",
                            "Aus: alle Widgets ausblenden (Einstellungen bleiben)", self.haupt))
        self.inhalt.pack_start(oben, False, False, 0)

        self.inhalt.pack_start(nlui.abschnitt("Welche Widgets – oben steht oben"), False, False, 0)
        self.lb = nlui.liste(Gtk.SelectionMode.NONE)
        self.inhalt.pack_start(self.lb, False, False, 0)
        self.fuellen()

        self.inhalt.pack_start(nlui.abschnitt("Einstellungen"), False, False, 0)
        ein = nlui.liste(Gtk.SelectionMode.NONE)
        ortbox = Gtk.Box(spacing=6)
        self.ort = Gtk.Entry(text=self.c.get("ORT_NAME", "Hamburg"), width_chars=16)
        ortbox.pack_start(self.ort, False, False, 0)
        ein.add(nlui.zeile("gnome-weather", "Ort fürs Wetter", "Stadt oder Ort – wird beim Übernehmen gesucht", ortbox, 28))
        self.seite = Gtk.ComboBoxText()
        for s in ("links", "rechts"):
            self.seite.append(s, s.capitalize())
        self.seite.set_active_id(self.c.get("SEITE", "rechts"))
        ein.add(nlui.zeile("view-app-grid", "Neu stapeln an der Seite", "Wohin „Neu anordnen“ die Widgets legt", self.seite, 28))
        self.feiertage = Gtk.Switch(active=self.c.get("FEIERTAGE", "HH") != "aus", valign=Gtk.Align.CENTER)
        ein.add(nlui.zeile("org.gnome.Calendar", "Feiertage im Kalender", "Hamburger Feiertage markieren", self.feiertage, 28))
        self.m_wetter = Gtk.Switch(active=self.c.get("MENUE_WETTER") == "true", valign=Gtk.Align.CENTER)
        ein.add(nlui.zeile("org.xfce.panel", "Wetter in der Menüleiste", "", self.m_wetter, 28))
        self.m_last = Gtk.Switch(active=self.c.get("MENUE_LAST") == "true", valign=Gtk.Align.CENTER)
        ein.add(nlui.zeile("utilities-system-monitor", "CPU und RAM in der Menüleiste", "", self.m_last, 28))
        self.inhalt.pack_start(ein, False, False, 0)

        self.knopf("Neu anordnen", self.neu_anordnen, links=True)
        self.spinner = Gtk.Spinner()
        self.knoepfe.pack_start(self.spinner, False, False, 0)
        self.knopf("Schließen", self.close)
        self.ok = self.knopf("Übernehmen", self.uebernehmen, haupt=True)

    def fuellen(self):
        for k in self.lb.get_children():
            self.lb.remove(k)
        info = {a[0]: a for a in ALLE}
        for i, wid in enumerate(self.reihe):
            _id, name, ic, text = info[wid]
            rechts = Gtk.Box(spacing=4)
            for pfeil, schritt, tip in (("go-up-symbolic", -1, "nach oben"), ("go-down-symbolic", 1, "nach unten")):
                b = Gtk.Button.new_from_icon_name(pfeil, Gtk.IconSize.BUTTON)
                b.set_relief(Gtk.ReliefStyle.NONE)
                b.set_tooltip_text(tip)
                b.set_sensitive(0 <= i + schritt < len(self.reihe))
                b.connect("clicked", self.schieben, wid, schritt)
                rechts.pack_start(b, False, False, 0)
            s = Gtk.Switch(active=self.an[wid], valign=Gtk.Align.CENTER)
            s.connect("notify::active", lambda sw, _p, w=wid: self.an.__setitem__(w, sw.get_active()))
            rechts.pack_start(s, False, False, 6)
            self.lb.add(nlui.zeile(ic, name, text, rechts, 32))
        self.lb.show_all()

    def schieben(self, _b, wid, schritt):
        i = self.reihe.index(wid)
        j = i + schritt
        if 0 <= j < len(self.reihe):
            self.reihe[i], self.reihe[j] = self.reihe[j], self.reihe[i]
            self.fuellen()

    def _laufen(self, befehle, fertig_text):
        self.ok.set_sensitive(False)
        self.spinner.start()

        def arbeit():
            fehler = []
            for cmd in befehle:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
                if p.returncode != 0:
                    fehler.append((p.stderr or p.stdout).strip())
            return fehler

        def fertig(fehler):
            self.spinner.stop()
            self.ok.set_sensitive(True)
            if isinstance(fehler, Exception):
                fehler = [str(fehler)]
            if fehler:
                self.melden("Nicht alles hat geklappt", GLib.markup_escape_text("\n".join(fehler)[-400:]), "dialog-warning")
            else:
                self.untertitel(fertig_text)
            return False
        nlui.hintergrund(arbeit, fertig)

    def uebernehmen(self, zusatz=None, text="Übernommen ✓ – Widgets sind auf dem Schreibtisch."):
        aktiv = [w for w in self.reihe if self.an[w]]
        befehle = []
        ort = self.ort.get_text().strip()
        if ort and ort != self.c.get("ORT_NAME"):
            befehle.append(["nordlicht-widgets", "--ort", ort])
        befehle.append(["nordlicht-widgets", "--konfig",
                        f"WIDGETS={' '.join(aktiv)}", f"SEITE={self.seite.get_active_id() or 'rechts'}",
                        f"FEIERTAGE={'HH' if self.feiertage.get_active() else 'aus'}",
                        f"MENUE_WETTER={str(self.m_wetter.get_active()).lower()}",
                        f"MENUE_LAST={str(self.m_last.get_active()).lower()}",
                        f"AN={str(self.haupt.get_active() and bool(aktiv)).lower()}"])
        self._laufen(befehle + (zusatz or []), text)
        self.c = conf() | {"ORT_NAME": ort or self.c.get("ORT_NAME")}

    def neu_anordnen(self):
        if self.frage("Neu anordnen?", "Lage und Größe aller Widgets werden zurückgesetzt und an der gewählten Seite "
                      "neu gestapelt.", ja="Neu anordnen"):
            self.uebernehmen([["nordlicht-widgets", "--neu-anordnen"]], "Neu angeordnet ✓")


if __name__ == "__main__":
    nlui.starten(Widgets())
