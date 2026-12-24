"""Bildschirm & Skalierung (Designsprache des Looks). Aufgerufen von `nordlicht-anzeige` ohne Option.
Übernommen wird über `nordlicht-anzeige --skalierung …` und `--vm an|aus`."""
import subprocess
import sys

sys.path.insert(0, "/usr/local/lib/nordlicht/ui")
import nlui  # noqa: E402
from nlui import GLib, Gtk  # noqa: E402

STUFEN = [("auto", "Automatisch", "Nordlicht wählt passend zum Bildschirm (empfohlen)"),
          ("100", "100 %", "Normale Größe – viel Platz"),
          ("125", "125 %", "Etwas größer"),
          ("150", "150 %", "Gut lesbar auf kleinen, scharfen Bildschirmen"),
          ("175", "175 %", "Groß"),
          ("200", "200 % – Retina", "Doppelte Größe, gestochen scharf")]


def status():
    aus = nlui.lies("nordlicht-anzeige", "--status")
    werte = dict(t.split("=", 1) for z in aus.splitlines() for t in z.split() if "=" in t)
    text = "\n".join(z for z in aus.splitlines() if "=" not in z)
    return text, werte.get("SKALIERUNG", "auto"), werte.get("VM_FENSTER", "true") == "true"


def in_vm():
    return subprocess.run(["systemd-detect-virt", "-q", "-v"]).returncode == 0


class Anzeige(nlui.Fenster):
    def __init__(self):
        text, skal, vm = status()
        super().__init__("Bildschirm & Skalierung", "nordlicht-anzeige", text.replace("\n", " · "),
                         breite=600, wmname="nordlicht-anzeige")
        self.inhalt.pack_start(nlui.abschnitt("Größe von Text, Fenstern, Dock und Menüleiste"), False, False, 0)
        self.lb = nlui.liste()
        self.lb.set_activate_on_single_click(True)
        self.lb.connect("row-activated", lambda _l, r: r.radio.set_active(True))
        erster = None
        for wert, titel, beschr in STUFEN:
            radio = Gtk.RadioButton.new_from_widget(erster)
            erster = erster or radio
            r = nlui.zeile(None, titel, beschr, radio)
            r.radio, r.wert = radio, wert
            radio.set_active(wert == skal)
            self.lb.add(r)
        self.inhalt.pack_start(self.lb, False, False, 0)
        self.vm = Gtk.Switch(active=vm, valign=Gtk.Align.CENTER)
        if in_vm():
            weitere = nlui.liste(Gtk.SelectionMode.NONE)
            weitere.add(nlui.zeile("computer", "In der VM der Fenstergröße folgen",
                                   "Ändert die Auflösung, wenn du das VM-Fenster größer oder kleiner ziehst", self.vm, 28))
            self.inhalt.pack_start(weitere, False, False, 6)
        self.inhalt.pack_start(nlui.label("Nordlicht passt sich außerdem von selbst an, sobald sich Auflösung oder "
                                          "Bildschirme ändern.", "nl-klein"), False, False, 4)
        self.knopf("Auflösung & Bildschirme …", lambda: nlui.befehl("xfce4-display-settings"), links=True)
        self.spinner = Gtk.Spinner()
        self.knoepfe.pack_start(self.spinner, False, False, 0)
        self.knopf("Schließen", self.close)
        self.ok = self.knopf("Übernehmen", self.uebernehmen, haupt=True)

    def uebernehmen(self):
        wert = next(r.wert for r in self.lb.get_children() if r.radio.get_active())
        vm = "an" if self.vm.get_active() else "aus"
        self.ok.set_sensitive(False)
        self.spinner.start()

        def arbeit():
            subprocess.run(["nordlicht-anzeige", "--vm", vm], capture_output=True, timeout=30)
            return subprocess.run(["nordlicht-anzeige", "--skalierung", wert], capture_output=True, text=True, timeout=120)

        def fertig(p):
            self.spinner.stop()
            self.ok.set_sensitive(True)
            if isinstance(p, Exception) or p.returncode != 0:
                self.melden("Das hat nicht geklappt", GLib.markup_escape_text(str(p) if isinstance(p, Exception)
                                                                             else p.stderr.strip()[-300:]), "dialog-error")
            self.untertitel(status()[0].replace("\n", " · "))
            return False
        nlui.hintergrund(arbeit, fertig)


if __name__ == "__main__":
    nlui.starten(Anzeige())
