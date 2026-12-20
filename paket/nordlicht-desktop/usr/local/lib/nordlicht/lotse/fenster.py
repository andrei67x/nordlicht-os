"""Nordlicht Lotse – Fenster (Leuchtsignal-Stil). Der eigentliche Lauf passiert in motor.py
(eigener Prozess); das Fenster liest dessen Ereignisse Zeile für Zeile mit."""
import datetime
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))
sys.path.insert(0, "/usr/local/lib/nordlicht/ui")
import nlui  # noqa: E402
from nlui import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

from kern import KATEGORIEN, SCHWERE  # noqa: E402

BERICHTE = Path.home() / "Lotse-Berichte"
BESCHREIBUNG = {
    "sicherheit": "Firewall, offene Ports, sudo, Verschlüsselung, herumliegende Schlüssel, Updates",
    "fehler": "Systemprotokoll, Abstürze, fehlgeschlagene Dienste, kaputte Skripte und Starter",
    "zuverlaessigkeit": "Fenstermanager, Leiste & Dock laufen, Platz, Speicher, Systemstart",
    "konsistenz": "Passt alles zum Look (hell/dunkel), Dock-Einträge, Symbole, Tastenkürzel",
    "ui": "Öffnet Apps: Titelleiste, Lage, Lesbarkeit, Nähte, schwarze Flächen, Mitteilungen",
    "ux": "Startzeiten, Fokus, doppelte App-Namen, fehlende Apps-Kachel, Autostart",
}
CSS = b"""
.s-kritisch { background-color: alpha(#e5484d, 0.22); color: #ff6b70; }
.s-hoch { background-color: alpha(#f07a2a, 0.22); color: #f7924e; }
.s-mittel { background-color: alpha(#e8b528, 0.22); color: #d9a515; }
.s-niedrig { background-color: alpha(#5aa6ea, 0.20); color: #5aa6ea; }
.s-info { background-color: alpha(@theme_fg_color, 0.08); }
.ampel { border-radius: 14px; padding: 10px 12px; background-color: alpha(@theme_fg_color, 0.045); }
.ampel.rot { box-shadow: inset 0 0 0 2px alpha(#e5484d, 0.85); }
.ampel.gelb { box-shadow: inset 0 0 0 2px alpha(#e8b528, 0.85); }
.ampel.gruen { box-shadow: inset 0 0 0 2px alpha(#2fb57c, 0.75); }
.ampel-zahl { font-family: "Space Grotesk", "Inter", sans-serif; font-size: 18pt; font-weight: 700; }
.lotse-beleg { font-family: monospace; font-size: 9pt; }
"""


def schwere_pille(s):
    return nlui.klassen(nlui.label(SCHWERE[s][1], umbruch=False), "nl-pille", f"s-{s}")


def letzter_bericht():
    if not BERICHTE.is_dir():
        return None
    for d in sorted(BERICHTE.iterdir(), reverse=True):
        if (d / "funde.json").is_file():
            return d
    return None


class Lotse(nlui.Fenster):
    def __init__(self):
        super().__init__("Lotse", "nordlicht-lotse",
                         "Prüft Nordlicht auf Sicherheit, Fehler und Ungereimtheiten – und schreibt einen Bericht.",
                         breite=780, wmname="nordlicht-lotse", fenstertitel="Nordlicht Lotse")
        # Inhalt rollt (rollen=True): auf kleinen Bildschirmen bleiben Kopf und Knöpfe immer sichtbar
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.proz = None
        self.ordner = None
        self.funde = []
        self.connect("delete-event", self.beim_schliessen)
        self.seite_start()

    # ------------------------------------------------------------------ Hilfen
    def leeren(self):
        for box in (self.inhalt, self.knoepfe, self.fuss_links):
            for k in box.get_children():
                box.remove(k)
                k.destroy()

    def beim_schliessen(self, *_):
        if self.proz and self.proz.poll() is None:
            if not self.frage("Prüfung läuft noch", "Abbrechen und schließen?", ja="Abbrechen", gefahr=True):
                return True
            self.abbrechen()
        return False

    # ------------------------------------------------------------------ Start
    def seite_start(self):
        self.leeren()
        self.untertitel("Prüft Nordlicht auf Sicherheit, Fehler und Ungereimtheiten – und schreibt einen Bericht.")
        self.inhalt.pack_start(nlui.abschnitt("Was geprüft wird"), False, False, 0)
        lb = nlui.liste(Gtk.SelectionMode.NONE)
        for kat, (name, icon) in KATEGORIEN.items():
            lb.add(nlui.zeile(icon, name, BESCHREIBUNG[kat], groesse=30))
        self.inhalt.pack_start(lb, False, False, 0)

        self.inhalt.pack_start(nlui.abschnitt("Oberfläche"), False, False, 0)
        lb2 = nlui.liste(Gtk.SelectionMode.NONE)
        self.sw_ui = Gtk.Switch(active=True)
        lb2.add(nlui.zeile("preferences-system-windows", "Apps öffnen und durchtesten",
                           "Übernimmt den Bildschirm für etwa 1–2 Minuten: öffnet Apps, macht Bildschirmfotos, "
                           "schließt sie wieder. Ohne: nur stille Prüfungen.", self.sw_ui, 30))
        self.inhalt.pack_start(lb2, False, False, 0)

        self.inhalt.pack_start(nlui.hinweis(
            "Alles bleibt auf diesem Gerät",
            f"Der Bericht landet in ~/{BERICHTE.name}/. Nichts wird verschickt – melden kannst du einzelne Funde "
            "selbst mit „Melden …“ (über „Fehler melden“, mit Vorschau und Schwärzung)."), False, False, 6)

        alt = letzter_bericht()
        if alt:
            self.knopf("Letzten Bericht ansehen", lambda: self.seite_ergebnis(alt), links=True)
        self.knopf("Schließen", self.close)
        self.knopf("Prüfung starten", self.starten, haupt=True).grab_focus()
        self.show_all()

    def starten(self):
        ui = self.sw_ui.get_active()
        if ui and not self.frage(
                "Gleich übernimmt der Lotse den Bildschirm",
                "Für etwa 1–2 Minuten öffnet er nacheinander Apps, fotografiert sie und schließt sie wieder. "
                "Dieses Fenster verschwindet so lange.\n\n<b>Bitte Maus und Tastatur so lange nicht benutzen.</b> "
                "Deine offenen Fenster bleiben, wie sie sind.", ja="Los geht's", icon_name="nordlicht-lotse"):
            return
        self.ordner = BERICHTE / f"{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}"
        self.ordner.mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, "-I", str(HIER / "motor.py"), "--json-zeilen", "--ordner", str(self.ordner)]
        if ui:
            cmd.append("--ui")
        try:
            self.proz = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         stdin=subprocess.DEVNULL, text=True, bufsize=1)
        except OSError as e:
            self.melden("Lotse konnte nicht starten", str(e), "dialog-error")
            return
        self.seite_lauf()
        threading.Thread(target=self.mitlesen, args=(self.proz,), daemon=True).start()

    # ------------------------------------------------------------------ Lauf
    def seite_lauf(self):
        self.leeren()
        self.untertitel("Prüft gerade … das dauert ein bis drei Minuten.")
        self.fortschritt = Gtk.ProgressBar(show_text=False, margin_top=10)
        self.inhalt.pack_start(self.fortschritt, False, False, 0)
        self.lauf_text = nlui.label("Startet …", "nl-zeile-text")
        self.inhalt.pack_start(self.lauf_text, False, False, 0)
        self.zaehler = nlui.label("Noch keine Funde", "nl-zeile-titel")
        self.inhalt.pack_start(self.zaehler, False, False, 6)
        self.inhalt.pack_start(nlui.abschnitt("Zuletzt gefunden"), False, False, 0)
        self.live = nlui.liste(Gtk.SelectionMode.NONE)
        self.inhalt.pack_start(self.live, False, False, 0)
        self.abbruch_knopf = self.knopf("Abbrechen", self.abbrechen, gefahr=True)
        self.funde_lauf = 0
        self.show_all()

    def mitlesen(self, proz):
        for zeile in proz.stdout:
            try:
                ev = json.loads(zeile)
            except ValueError:
                continue
            GLib.idle_add(self.ereignis, ev)
        proz.wait()
        GLib.idle_add(self.lauf_vorbei, proz.returncode)

    def ereignis(self, ev):
        typ = ev.get("typ")
        if typ == "start":
            self.fortschritt.set_fraction((ev["nr"] - 1) / max(1, ev["von"]))
            self.lauf_text.set_text(f"{ev['nr']}/{ev['von']} · {KATEGORIEN[ev['kategorie']][0]} · {ev['name']}")
        elif typ == "fund":
            self.funde_lauf += 1
            self.zaehler.set_text(f"{self.funde_lauf} Fund{'e' if self.funde_lauf != 1 else ''} bisher")
            reihe = nlui.zeile(None, ev["titel"], KATEGORIEN[ev["kategorie"]][0], schwere_pille(ev["schwere"]))
            self.live.insert(reihe, 0)
            kinder = self.live.get_children()
            for alt in kinder[6:]:
                self.live.remove(alt)
            reihe.show_all()
        elif typ == "ui_start":
            self.lauf_text.set_text("Oberflächen-Test – bitte nichts anfassen …")
            self.hide()
        elif typ == "ui_ende":
            self.show()
            self.present()
        elif typ == "fertig":
            self.fortschritt.set_fraction(1.0)
        return False

    def abbrechen(self):
        if self.ordner:
            try:
                (self.ordner / ".abbrechen").touch()
            except OSError:
                pass
        if hasattr(self, "abbruch_knopf"):
            self.abbruch_knopf.set_sensitive(False)
            self.abbruch_knopf.set_label("Bricht ab …")

    def lauf_vorbei(self, rc):
        self.show()
        self.present()
        self.proz = None
        if self.ordner and (self.ordner / "funde.json").is_file():
            self.seite_ergebnis(self.ordner)
        else:
            self.melden("Die Prüfung ist abgebrochen", f"Ohne Bericht (Code {rc}).", "dialog-error")
            self.seite_start()
        return False

    # ------------------------------------------------------------------ Ergebnis
    def seite_ergebnis(self, ordner):
        daten = json.loads((Path(ordner) / "funde.json").read_text(encoding="utf-8"))
        self.ordner = Path(ordner)
        self.funde = daten["funde"]
        kopf = daten["kopf"]
        self.leeren()
        n = len(self.funde)
        ernst = sum(1 for f in self.funde if f["schwere"] in ("kritisch", "hoch"))
        wann = datetime.datetime.fromisoformat(kopf["gestartet"])
        self.untertitel(f"{n} Fund{'e' if n != 1 else ''}"
                        + (f", davon {ernst} wichtig" if ernst else "")
                        + f" · {wann:%d.%m.%Y %H:%M} · Nordlicht {kopf['nordlicht']}"
                        + ("" if kopf.get("ui_test") else " · ohne Oberflächen-Test")
                        + (" · abgebrochen" if kopf.get("abgebrochen") else ""))

        raster = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, max_children_per_line=6,
                             min_children_per_line=3, column_spacing=8, row_spacing=8)
        for kat, (name, icon) in KATEGORIEN.items():
            liste = [f for f in self.funde if f["kategorie"] == kat]
            rot = any(f["schwere"] in ("kritisch", "hoch") for f in liste)
            gelb = any(f["schwere"] == "mittel" for f in liste)
            karte = nlui.klassen(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2), "ampel",
                                 "rot" if rot else "gelb" if gelb else "gruen")
            karte.pack_start(nlui.label(name, "nl-klein", umbruch=False), False, False, 0)
            karte.pack_start(nlui.label(str(len(liste)) if liste else "✓", "ampel-zahl", umbruch=False),
                             False, False, 0)
            ev = Gtk.EventBox()
            ev.add(karte)
            ev.connect("button-press-event", lambda *_a, k=kat: self.filter_setzen(k))
            raster.add(ev)
        self.inhalt.pack_start(raster, False, False, 0)

        leiste = Gtk.Box(spacing=10, margin_top=4)
        self.filter = Gtk.ComboBoxText()
        self.filter.append("alle", "Alle Kategorien")
        for kat, (name, _) in KATEGORIEN.items():
            self.filter.append(kat, name)
        self.filter.set_active_id("alle")
        self.filter.connect("changed", lambda *_: self.liste_fuellen())
        leiste.pack_start(self.filter, False, False, 0)
        self.sw_hinweise = Gtk.CheckButton(label="Hinweise zeigen", active=False)
        self.sw_hinweise.connect("toggled", lambda *_: self.liste_fuellen())
        leiste.pack_start(self.sw_hinweise, False, False, 0)
        self.inhalt.pack_start(leiste, False, False, 0)

        self.liste = nlui.liste()
        self.liste.connect("row-activated", lambda lb, row: self.details(row.fund))
        self.liste.set_activate_on_single_click(True)
        self.inhalt.pack_start(self.liste, True, True, 0)
        self.liste_fuellen()

        self.knopf("Bericht öffnen", lambda: nlui.befehl("xdg-open", str(self.ordner / "bericht.html")), links=True)
        self.knopf("Ordner", lambda: nlui.befehl("xdg-open", str(self.ordner)), links=True)
        self.knopf("Neu prüfen", self.seite_start)
        self.knopf("Schließen", self.close, haupt=True)
        self.show_all()

    def filter_setzen(self, kat):
        self.filter.set_active_id(kat)
        return True

    def liste_fuellen(self):
        for k in self.liste.get_children():
            self.liste.remove(k)
        kat = self.filter.get_active_id()
        hinweise = self.sw_hinweise.get_active()
        gezeigt = 0
        for f in self.funde:
            if kat != "alle" and f["kategorie"] != kat:
                continue
            if f["schwere"] == "info" and not hinweise:
                continue
            text = KATEGORIEN[f["kategorie"]][0] + (" · " + f["text"] if f["text"] else "")
            if len(text) > 150:
                text = text[:150] + " …"
            row = nlui.zeile("camera-photo" if f.get("bild") else None, f["titel"], text,
                             schwere_pille(f["schwere"]), 24)
            row.fund = f
            self.liste.add(row)
            gezeigt += 1
        if not gezeigt:
            row = nlui.zeile("emblem-default", "Nichts zu melden ✓",
                             "Keine Funde in dieser Auswahl." + ("" if hinweise else " (Hinweise ausgeblendet)"))
            row.fund = None
            row.set_activatable(False)
            self.liste.add(row)
        self.liste.show_all()

    # ------------------------------------------------------------------ Details
    def details(self, f):
        if not f:
            return
        dlg = Gtk.Dialog(title=f["titel"], transient_for=self, modal=True)
        dlg.set_default_size(640, -1)
        box = dlg.get_content_area()
        box.set_spacing(10)
        box.set_border_width(18)
        kopf = Gtk.Box(spacing=10)
        kopf.pack_start(schwere_pille(f["schwere"]), False, False, 0)
        kopf.pack_start(nlui.label(KATEGORIEN[f["kategorie"]][0] + " · " + f["pruefung"], "nl-klein"),
                        False, False, 0)
        box.pack_start(kopf, False, False, 0)
        box.pack_start(nlui.label(f["titel"], "nl-zeile-titel"), False, False, 0)
        if f["text"]:
            box.pack_start(nlui.label(f["text"]), False, False, 0)
        if f["beleg"]:
            tv = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                              left_margin=8, right_margin=8, top_margin=6, bottom_margin=6)
            nlui.klassen(tv, "lotse-beleg")
            tv.get_buffer().set_text(f["beleg"])
            sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                    max_content_height=220)
            sw.add(tv)
            box.pack_start(sw, False, False, 0)
        if f["tipp"]:
            box.pack_start(nlui.hinweis("Tipp", f["tipp"]), False, False, 0)
        if f.get("bild") and Path(f["bild"]).is_file():
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(f["bild"], 600, 260, True)
                knopf = Gtk.Button(relief=Gtk.ReliefStyle.NONE, tooltip_text="Bild in voller Größe öffnen")
                knopf.add(Gtk.Image.new_from_pixbuf(pb))
                knopf.connect("clicked", lambda *_: nlui.befehl("xdg-open", f["bild"]))
                box.pack_start(knopf, False, False, 0)
            except GLib.Error:
                pass
        dlg.add_button("Kopieren", 1)
        dlg.add_button("Melden …", 2)
        nlui.klassen(dlg.add_button("Schließen", Gtk.ResponseType.CLOSE), "suggested-action")
        dlg.show_all()
        while True:
            antwort = dlg.run()
            if antwort == 1:
                Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.als_text(f), -1)
                continue
            if antwort == 2:
                self.melden_fund(f)
            break
        dlg.destroy()

    def als_text(self, f):
        teile = [f"[{SCHWERE[f['schwere']][1]}] {f['titel']}", ""]
        if f["text"]:
            teile += [f["text"], ""]
        if f["beleg"]:
            beleg = f["beleg"] if len(f["beleg"]) < 1200 else f["beleg"][:1200] + " …"
            teile += ["```", beleg, "```", ""]
        if f["tipp"]:
            teile += [f"Tipp: {f['tipp']}", ""]
        teile.append(f"Gefunden vom Lotsen (Prüfung „{f['pruefung']}“, Kategorie "
                     f"{KATEGORIEN[f['kategorie']][0]}, ID {f['id']}).")
        return "\n".join(teile)

    def melden_fund(self, f):
        cmd = ["nordlicht-fehler-melden", "--bereich", f.get("bereich") or "Anderes",
               "--titel", f"[Lotse] {f['titel']}", "--text", self.als_text(f),
               "--schritte", "1. Nordlicht Lotse starten\n2. Prüfung laufen lassen\n3. Fund erscheint"]
        if f.get("bild") and Path(f["bild"]).is_file():
            cmd += ["--bild", f["bild"]]
        if not nlui.befehl(*cmd):
            self.melden("„Fehler melden“ ist nicht da", "Den Fund mit „Kopieren“ übernehmen und selbst melden.",
                        "dialog-error")


def main():
    if not os.environ.get("DISPLAY"):
        print("Kein Bildschirm gefunden – im Terminal: nordlicht-lotse --cli", file=sys.stderr)
        return 1
    GLib.set_prgname("nordlicht-lotse")
    nlui.starten(Lotse())
    return 0


if __name__ == "__main__":
    sys.exit(main())
