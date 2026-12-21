"""Mitmachen – Hardware-Tests mit dir: Bildschirmfarben, Lautsprecher links/rechts, Mikrofon,
Funktionstasten, Tastatur-Layout, Kamera. Jeder Test fragt vorher und lässt sich überspringen.
Das Kamerabild wird nur im Speicher ausgewertet und nie gespeichert."""
import array
import math
import os
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path

from kern import Fund, pruefung

H, B = "hardware", "T2-Mac & Hardware"
AUTO = os.environ.get("LOTSE_AUTO_ANTWORT")   # nur für automatische Tests: erste Antwort nach 1 s
_gtk = None


def gtk():
    global _gtk
    if _gtk is None:
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import Gdk, GdkPixbuf, GLib, Gtk
        _gtk = (Gtk, Gdk, GLib, GdkPixbuf)
    return _gtk


def dialog(titel, text, antworten, extra=None, frist=90, aktualisieren=None):
    """Kleiner Frage-Dialog. antworten: [(schluessel, beschriftung)], die erste ist die Hauptantwort.
    extra: zusätzliches Widget. aktualisieren(dlg) → wird alle 300 ms gerufen; gibt es einen Schlüssel
    zurück, schließt der Dialog damit. Liefert den Schlüssel oder None (übersprungen/Zeit um)."""
    Gtk, Gdk, GLib, _ = gtk()
    dlg = Gtk.Dialog(title="Lotse – Mitmachen", modal=True)
    dlg.set_keep_above(True)
    dlg.set_position(Gtk.WindowPosition.CENTER)
    dlg.set_default_size(520, -1)
    box = dlg.get_content_area()
    box.set_spacing(10)
    box.set_border_width(20)
    kopf = Gtk.Label(xalign=0, wrap=True)
    kopf.set_markup(f"<span size='large' weight='bold'>{GLib.markup_escape_text(titel)}</span>")
    box.pack_start(kopf, False, False, 0)
    lbl = Gtk.Label(xalign=0, wrap=True, max_width_chars=60)
    lbl.set_markup(text)
    box.pack_start(lbl, False, False, 0)
    if extra is not None:
        box.pack_start(extra, False, False, 4)
    codes = {}
    dlg.add_button("Überspringen", Gtk.ResponseType.CANCEL)
    for i, (schluessel, beschriftung) in enumerate(reversed(antworten)):
        code = 100 + i
        codes[code] = schluessel
        knopf = dlg.add_button(beschriftung, code)
        if schluessel == antworten[0][0]:
            knopf.get_style_context().add_class("suggested-action")
            dlg.set_default_response(code)
    ergebnis = {"wert": None}
    t0 = time.monotonic()

    def tick():
        if time.monotonic() - t0 > frist:
            dlg.response(Gtk.ResponseType.CANCEL)
            return False
        if aktualisieren:
            k = aktualisieren(dlg)
            if k:
                ergebnis["wert"] = k
                dlg.response(Gtk.ResponseType.CANCEL)
                return False
        if AUTO and time.monotonic() - t0 > 1.0:
            ergebnis["wert"] = antworten[0][0]
            dlg.response(Gtk.ResponseType.CANCEL)
            return False
        return True
    GLib.timeout_add(300, tick)
    dlg.show_all()
    antwort = dlg.run()
    dlg.destroy()
    while Gtk.events_pending():
        Gtk.main_iteration()
    if ergebnis["wert"]:
        return ergebnis["wert"]
    return codes.get(antwort)


def darf(ktx):
    return bool(os.environ.get("DISPLAY")) and not ktx.abgebrochen()


# ------------------------------------------------------------------ Bildschirm
@pruefung("Mitmachen: Bildschirmfarben", H, gruppe="interaktiv", dauer=300)
def bildschirm(ktx):
    if not darf(ktx):
        return
    los = dialog("Bildschirm-Test", "Gleich füllt sich der Bildschirm nacheinander mit <b>Rot, Grün, Blau, Weiß, "
                 "Schwarz</b> und einem Verlauf – je etwa 2 Sekunden. Achte auf helle oder dunkle Punkte, "
                 "Streifen und Flecken.\n\nKlick oder eine Taste springt weiter.", [("los", "Los")])
    if los != "los":
        return
    Gtk, Gdk, GLib, _ = gtk()
    farben = [(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1), (0, 0, 0), None]
    zustand = {"i": 0}
    win = Gtk.Window()
    win.set_keep_above(True)
    flaeche = Gtk.DrawingArea()
    win.add(flaeche)

    def zeichnen(_w, cr):
        f = farben[zustand["i"]]
        b, h = flaeche.get_allocated_width(), flaeche.get_allocated_height()
        if f is None:
            import cairo
            verlauf = cairo.LinearGradient(0, 0, b, 0)
            verlauf.add_color_stop_rgb(0, 0, 0, 0)
            verlauf.add_color_stop_rgb(1, 1, 1, 1)
            cr.set_source(verlauf)
        else:
            cr.set_source_rgb(*f)
        cr.rectangle(0, 0, b, h)
        cr.fill()
        return False

    def weiter(*_):
        zustand["i"] += 1
        if zustand["i"] >= len(farben):
            win.destroy()
            Gtk.main_quit()
            return False
        flaeche.queue_draw()
        return True
    flaeche.connect("draw", zeichnen)
    win.connect("button-press-event", lambda *_: weiter() and False)
    win.connect("key-press-event", lambda *_: weiter() and False)
    win.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.KEY_PRESS_MASK)
    win.fullscreen()
    win.show_all()
    GLib.timeout_add(2000 if not AUTO else 300, weiter)
    Gtk.main()
    while Gtk.events_pending():
        Gtk.main_iteration()
    antwort = dialog("Wie sah es aus?", "Hast du <b>Pixelfehler, Streifen, Flecken</b> oder ungleichmäßige "
                     "Ausleuchtung gesehen?", [("sauber", "Alles sauber"), ("fehler", "Ja, Fehler gesehen")])
    if antwort == "fehler":
        yield Fund("mittel", "Bildschirm zeigt Fehler (von dir gemeldet)",
                   "Bei den einfarbigen Flächen waren Pixelfehler, Streifen oder Flecken zu sehen.",
                   tipp="Bei Streifen, die mit dem Aufklappwinkel wechseln: Displaykabel („Flexgate“) prüfen lassen.",
                   bereich=B)
    elif antwort == "sauber":
        yield Fund("info", "Bildschirm: keine Fehler gesehen", bereich=B)


# ------------------------------------------------------------------ Lautsprecher
def ton_datei(pfad, seiten):
    """Stereo-WAV: Liste (links_an, rechts_an, frequenz, sekunden)."""
    rate = 44100
    daten = array.array("h")
    for links, rechts, freq, sek in seiten:
        for i in range(int(rate * sek)):
            huelle = min(1.0, i / 800, (rate * sek - i) / 800)
            w = int(12000 * huelle * math.sin(2 * math.pi * freq * i / rate))
            daten.append(w if links else 0)
            daten.append(w if rechts else 0)
        for _ in range(int(rate * 0.25)):
            daten.extend((0, 0))
    with wave.open(str(pfad), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(daten.tobytes())


def abspielen(pfad):
    for cmd in (["pw-play", str(pfad)], ["paplay", str(pfad)], ["aplay", "-q", str(pfad)]):
        if shutil.which(cmd[0]):
            try:
                return subprocess.run(cmd, timeout=20, capture_output=True).returncode == 0
            except (OSError, subprocess.SubprocessError):
                continue
    return False


@pruefung("Mitmachen: Lautsprecher links/rechts", H, gruppe="interaktiv", dauer=300)
def lautsprecher(ktx):
    if not darf(ktx):
        return
    if dialog("Lautsprecher-Test", "Gleich kommt ein Ton zuerst <b>nur links</b> (tief), dann <b>nur rechts</b> "
              "(hoch). Lautstärke bitte auf mittel stellen.", [("los", "Abspielen")]) != "los":
        return
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "lr.wav"
        ton_datei(wav, [(True, False, 440, 1.0), (False, True, 880, 1.0)])
        for _ in range(3):
            ok = abspielen(wav)
            if not ok:
                yield Fund("hoch", "Ton lässt sich nicht abspielen",
                           "pw-play/paplay/aplay ist fehlgeschlagen – vermutlich fehlt ein Ausgang.", bereich=B)
                return
            antwort = dialog("Was hast du gehört?", "Erst <b>links</b> ein tiefer, dann <b>rechts</b> ein hoher Ton?",
                             [("beide", "Beide richtig"), ("vertauscht", "Seiten vertauscht"),
                              ("links", "Nur links"), ("rechts", "Nur rechts"), ("nichts", "Nichts gehört"),
                              ("nochmal", "Nochmal")])
            if antwort != "nochmal":
                break
    texte = {
        "vertauscht": ("mittel", "Lautsprecher sind vertauscht", "Links und rechts kommen auf der falschen Seite."),
        "links": ("mittel", "Rechter Lautsprecher stumm", "Nur der linke Kanal ist zu hören."),
        "rechts": ("mittel", "Linker Lautsprecher stumm", "Nur der rechte Kanal ist zu hören."),
        "nichts": ("hoch", "Kein Ton aus den Lautsprechern",
                   "Abgespielt wurde, aber nichts war zu hören – stummgeschaltet, falscher Ausgang oder Treiber."),
    }
    if antwort in texte:
        s, t, x = texte[antwort]
        yield Fund(s, t + " (von dir gemeldet)", x,
                   tipp="Auf T2-Macs braucht der Ton die apple-t2-audio-Konfiguration." if ktx.geraet["t2"] else "",
                   bereich=B)
    elif antwort == "beide":
        yield Fund("info", "Lautsprecher: links und rechts in Ordnung", bereich=B)


# ------------------------------------------------------------------ Mikrofon
@pruefung("Mitmachen: Mikrofon", H, gruppe="interaktiv", dauer=300)
def mikrofon(ktx):
    if not darf(ktx):
        return
    if dialog("Mikrofon-Test", "Nach dem Klick nimmt der Lotse <b>3 Sekunden</b> auf – sprich einfach etwas "
              "(„Moin, hier ist der Lotse“). Die Aufnahme wird nur gemessen und danach gelöscht.",
              [("los", "Aufnehmen")]) != "los":
        return
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "mic.wav"
        ok = False
        for cmd in (["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16", str(wav)],
                    ["arecord", "-q", "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", "3", str(wav)]):
            if not shutil.which(cmd[0]):
                continue
            try:
                p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    p.wait(timeout=3.4)
                except subprocess.TimeoutExpired:
                    p.terminate()
                    p.wait(timeout=3)
                ok = wav.exists() and wav.stat().st_size > 2000
            except OSError:
                ok = False
            if ok:
                break
        if not ok:
            yield Fund("mittel", "Mikrofon nimmt nicht auf",
                       "Die Aufnahme ist fehlgeschlagen oder leer – kein Eingang oder Treiber fehlt.", bereich=B)
            return
        with wave.open(str(wav)) as w:
            roh = w.readframes(w.getnframes())
        werte = array.array("h", roh[: len(roh) // 2 * 2])
    if not werte:
        return
    spitze = max(abs(v) for v in werte) / 32768
    rms = math.sqrt(sum(v * v for v in werte) / len(werte)) / 32768
    beleg = f"Spitze {spitze * 100:.1f} %, Mittel (RMS) {rms * 100:.2f} % des Maximums"
    if spitze < 0.01:
        yield Fund("mittel", "Mikrofon ist stumm oder sehr leise",
                   "Beim Sprechen kam fast nichts an – stummgeschaltet, falsches Mikrofon gewählt oder Treiber.",
                   beleg=beleg, tipp="Einstellungen → Ton → Eingang prüfen.", bereich=B)
    else:
        yield Fund("info", "Mikrofon nimmt auf", beleg=beleg, bereich=B)


# ------------------------------------------------------------------ Funktionstasten
def _helligkeit():
    for d in sorted(Path("/sys/class/backlight").glob("*")):
        try:
            return int((d / "brightness").read_text())
        except (OSError, ValueError):
            pass
    return None


def _tastenlicht():
    for d in Path("/sys/class/leds").glob("*kbd_backlight*"):
        try:
            return int((d / "brightness").read_text())
        except (OSError, ValueError):
            pass
    return None


def _lautstaerke():
    try:
        aus = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], capture_output=True, text=True,
                             timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return aus.strip() or None


@pruefung("Mitmachen: Funktionstasten", H, gruppe="interaktiv", dauer=300)
def funktionstasten(ktx):
    if not darf(ktx):
        return
    Gtk, *_ = gtk()
    proben = [("Helligkeit (F1/F2 bzw. ☼-Tasten)", _helligkeit), ("Lautstärke (F11/F12 bzw. 🔈-Tasten)", _lautstaerke),
              ("Tastaturlicht (F5/F6)", _tastenlicht)]
    proben = [(n, f, f()) for n, f in proben]
    proben = [(n, f, start) for n, f, start in proben if start is not None]
    if not proben:
        return
    liste = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    marken = []
    for name, _, _ in proben:
        lbl = Gtk.Label(label=f"○  {name}", xalign=0)
        liste.pack_start(lbl, False, False, 0)
        marken.append(lbl)
    erledigt = set()

    def pruefen(_dlg):
        for i, (name, f, start) in enumerate(proben):
            if i not in erledigt and f() != start:
                erledigt.add(i)
                marken[i].set_text(f"✓  {name}")
        return "alle" if len(erledigt) == len(proben) else None
    antwort = dialog("Funktionstasten-Test", "Drück nacheinander die Tasten unten – <b>einmal hoch oder runter "
                     "reicht</b>. Abgehakt wird automatisch, sobald sich etwas ändert. (Auf Macs evtl. mit "
                     "<b>fn</b>.)", [("fertig", "Fertig")], extra=liste, frist=45, aktualisieren=pruefen)
    if antwort is None and not erledigt:
        return
    for i, (name, _, start) in enumerate(proben):
        if i not in erledigt and not AUTO:
            yield Fund("mittel", f"Taste wirkt nicht: {name.split(' (')[0]}",
                       "Während des Tests hat sich der Wert nicht verändert.", beleg=f"Startwert: {start}",
                       tipp="Tastenkürzel unter Einstellungen → Tastatur prüfen; auf T2-Macs Touch Bar/fn-Modus.",
                       bereich=B)
    if erledigt:
        yield Fund("info", "Funktionstasten: " + ", ".join(proben[i][0].split(" (")[0] for i in sorted(erledigt))
                   + " funktionieren", bereich=B)


# ------------------------------------------------------------------ Tastatur-Layout
SATZ = "Zwölf Boxkämpfer jagen Viktor quer über den großen Sylter Deich."


@pruefung("Mitmachen: Tastatur-Layout", H, gruppe="interaktiv", dauer=300)
def tastatur(ktx):
    if not darf(ktx):
        return
    Gtk, *_ = gtk()
    feld = Gtk.Entry(width_chars=60)
    getippt_merker = {"text": ""}   # der Dialog zerstört das Feld beim Schließen – Text vorher merken
    feld.connect("changed", lambda e: getippt_merker.__setitem__("text", e.get_text()))
    if AUTO:
        feld.set_text(SATZ)
    antwort = dialog("Tastatur-Test", f"Tipp diesen Satz ab (prüft Umlaute, ß, Y/Z und Großbuchstaben):\n\n"
                     f"<tt><b>{SATZ}</b></tt>", [("fertig", "Fertig")], extra=feld, frist=120)
    if antwort != "fertig":
        return
    getippt = getippt_merker["text"].strip()
    if not getippt:
        return
    if getippt == SATZ:
        yield Fund("info", "Tastatur-Layout passt", bereich=B)
        return
    falsch = [f"„{s}“ statt „{t}“" for s, t in zip(SATZ, getippt) if s != t]
    tausch = any(s in "zZyY" and t in "zZyY" and s.lower() != t.lower() for s, t in zip(SATZ, getippt))
    umlaut = any(s in "äöüßÄÖÜ" and s != t for s, t in zip(SATZ, getippt))
    if tausch or umlaut:
        yield Fund("mittel", "Tastatur tippt falsche Zeichen",
                   ("Y und Z sind vertauscht – das Layout steht auf Englisch statt Deutsch." if tausch else
                    "Umlaute oder ß kommen falsch an – das Layout passt nicht zur Tastatur."),
                   beleg=f"Soll: {SATZ}\nIst:  {getippt}\n" + ", ".join(falsch[:10]),
                   tipp="Einstellungen → Tastatur → Layout „Deutsch (Macintosh)“.", kategorie="konsistenz",
                   bereich="Desktop & Looks")
    elif len(falsch) <= 3 and abs(len(getippt) - len(SATZ)) <= 2:
        yield Fund("info", "Tastatur: nur Tippfehler, Layout passt", beleg=f"Ist: {getippt}", bereich=B)
    else:
        yield Fund("niedrig", "Tastatur-Test: Text weicht stark ab", "Vielleicht hängende oder doppelt auslösende "
                   "Tasten – oder einfach vertippt.", beleg=f"Soll: {SATZ}\nIst:  {getippt}", bereich=B)


# ------------------------------------------------------------------ Kamera
@pruefung("Mitmachen: Kamera", H, gruppe="interaktiv", dauer=300)
def kamera(ktx):
    if not darf(ktx):
        return
    geraete = sorted(Path("/dev").glob("video*"))
    if not geraete or not shutil.which("ffmpeg"):
        return
    if dialog("Kamera-Test", "Der Lotse macht <b>ein</b> Foto mit der Kamera und zeigt es dir. Es wird nur im "
              "Speicher ausgewertet und <b>nicht gespeichert</b>.", [("los", "Foto machen")]) != "los":
        return
    Gtk, Gdk, GLib, GdkPixbuf = gtk()
    with tempfile.TemporaryDirectory() as tmp:
        bild = Path(tmp) / "k.jpg"
        try:
            r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "v4l2", "-i", str(geraete[0]),
                                "-frames:v", "1", "-y", str(bild)], capture_output=True, text=True, timeout=15)
            fehler = r.stderr[-400:] if r.returncode else ""
        except (OSError, subprocess.SubprocessError) as e:
            fehler = str(e)
        if fehler or not bild.exists():
            yield Fund("mittel", "Kamera liefert kein Bild", "Das Gerät ist da, aber die Aufnahme schlug fehl.",
                       beleg=fehler or str(geraete[0]), bereich=B)
            return
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(bild), 480, 320, True)
    daten, n = pb.get_pixels(), pb.get_n_channels()
    werte = [sum(daten[i:i + 3]) / 765 for i in range(0, len(daten) - 3, n * 7)]
    hell = sum(werte) / len(werte) if werte else 0
    antwort = dialog("Siehst du dich?", "So sieht die Kamera gerade aus:", [("ok", "Ja, Bild ist gut"),
                     ("schlecht", "Nein, schwarz/verzerrt/falsch")], extra=Gtk.Image.new_from_pixbuf(pb))
    del pb
    if antwort == "schlecht" or hell < 0.03:
        yield Fund("mittel", "Kamerabild schwarz oder fehlerhaft",
                   "Die Kamera liefert zwar Daten, aber kein brauchbares Bild.",
                   beleg=f"mittlere Helligkeit {hell:.2f}", bereich=B)
    elif antwort == "ok":
        yield Fund("info", "Kamera funktioniert", bereich=B)
