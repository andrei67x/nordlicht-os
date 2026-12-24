"""Oberfläche (aktiv, nur mit Erlaubnis) – öffnet Apps, misst, fotografiert und schließt sie wieder.

Keine Maus- oder Tastatureingaben: Fenster werden per Befehl geöffnet und höflich per
_NET_CLOSE_WINDOW geschlossen. Gemessen wird nur, was man auf dem Bildschirm sehen würde:
Startzeit, Titelleiste, Lage, Hell/Dunkel, Lesbarkeit, Nähte, schwarze Flächen.
"""
import os
import shutil
import signal
import subprocess
import time

from kern import Fund, pruefung

_gdk = None


def gdk():
    """Gdk erst laden, wenn wirklich fotografiert wird (der passive Lauf braucht keine Anzeige)."""
    global _gdk
    if _gdk is None:
        import gi
        gi.require_version("Gdk", "3.0")
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, Gtk  # noqa: F401 – Gtk-Import öffnet die Anzeige
        _gdk = Gdk
    return _gdk


def foto(ktx, rechteck, name):
    """Bildschirmausschnitt (x, y, b, h) → (pixbuf, pfad). Wird auf den Bildschirm zugeschnitten."""
    Gdk = gdk()
    root = Gdk.get_default_root_window()
    sw, sh = root.get_width(), root.get_height()
    x, y, b, h = rechteck
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(sw, x + b), min(sh, y + h)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None, ""
    pb = Gdk.pixbuf_get_from_window(root, x0, y0, x1 - x0, y1 - y0)
    if pb is None:
        return None, ""
    pfad = ktx.bilder / f"{name}.png"
    try:
        pb.savev(str(pfad), "png", [], [])
    except Exception:   # noqa: BLE001
        pfad = ""
    return pb, str(pfad)


class Pixel:
    """Schneller Zugriff auf die Pixel eines Pixbufs (Stichproben, kein numpy nötig)."""

    def __init__(self, pb):
        self.b, self.h = pb.get_width(), pb.get_height()
        self.n, self.zeile = pb.get_n_channels(), pb.get_rowstride()
        self.daten = pb.get_pixels()

    def rgb(self, x, y):
        x = min(max(0, int(x)), self.b - 1)
        y = min(max(0, int(y)), self.h - 1)
        i = y * self.zeile + x * self.n
        return self.daten[i], self.daten[i + 1], self.daten[i + 2]

    @staticmethod
    def lum(rgb):
        r, g, b = (c / 255 for c in rgb)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def statistik(self, x0=0, y0=0, x1=None, y1=None, schritt=6, rand=0.01):
        x1 = self.b if x1 is None else x1
        y1 = self.h if y1 is None else y1
        werte, schwarz = [], 0
        for y in range(int(y0), int(y1), schritt):
            for x in range(int(x0), int(x1), schritt):
                p = self.rgb(x, y)
                werte.append(self.lum(p))
                if max(p) < 4:
                    schwarz += 1
        if not werte:
            return None
        werte.sort()
        n = len(werte)
        median = werte[n // 2]
        # Kontrast = wie weit sich die „Schrift“ (das 1 % am weitesten vom Hintergrund) abhebt –
        # leere Fenster bestehen fast nur aus Hintergrund, da taugen Mittelwerte nichts
        # rand < 1: Anteil (0.01 = äußerstes 1 %), rand ≥ 1: Anzahl Stichproben (robust bei wenig Schrift)
        k = int(rand) if rand >= 1 else int(n * rand)
        k = min(max(0, k), n - 1)
        unten, oben = werte[k], werte[n - 1 - k]
        kontrast = max(oben - median, median - unten)
        return {"mittel": sum(werte) / n, "median": median, "kontrast": kontrast,
                "p1": unten, "p99": oben, "schwarz": schwarz / n}


def anzeige():
    import x11
    return x11.Anzeige()


def warte_neues_fenster(anz, vorher, frist=12.0, klasse=None):
    t0 = time.monotonic()
    while time.monotonic() - t0 < frist:
        for w in anz.fenster_liste():
            if w in vorher or not anz.sichtbar(w):
                continue
            if anz.typ(w) not in ("normal", "dialog"):
                continue
            if klasse and not any(klasse in k.lower() for k in anz.klasse(w)):
                continue
            return w, time.monotonic() - t0
        time.sleep(0.1)
    return None, time.monotonic() - t0


def gehoert_zu(anz, fenster, haupt):
    """True, wenn `fenster` ein Dialog von `haupt` ist oder zum selben Programm gehört."""
    if not fenster or not haupt:
        return False
    if anz.transient_fuer(fenster) == haupt:
        return True
    pid = anz.pid(haupt)
    return bool(pid) and anz.pid(fenster) == pid


def nebenfenster(anz, vorher, haupt):
    """Neue Fenster derselben App neben dem Hauptfenster (Willkommen-/Startdialoge)."""
    return [x for x in anz.fenster_liste() if x != haupt and x not in vorher and anz.sichtbar(x)
            and gehoert_zu(anz, x, haupt)]


def hauptfenster(anz, vorher, w):
    """Wurde zuerst ein Dialog gefunden, das eigentliche Hauptfenster derselben App suchen."""
    if anz.typ(w) == "normal" and not anz.transient_fuer(w):
        return w
    for x in nebenfenster(anz, vorher, w):
        if anz.typ(x) == "normal" and not anz.transient_fuer(x):
            return x
    return w


def beenden(proz):
    if proz and proz.poll() is None:
        try:
            os.killpg(proz.pid, signal.SIGTERM)
        except OSError:
            pass


# Apps, die geöffnet und vermessen werden: (Name, Befehl, Bereich, Hell/Dunkel prüfen)
APPS = [
    ("Dateien", ["thunar", "{home}"], "Kontor & Apps", True),
    ("Texteditor", ["nordlicht-text"], "Kontor & Apps", True),
    ("Einstellungen", ["nordlicht-einstellungen"], "Desktop & Looks", True),
    ("Willkommen", ["nordlicht-willkommen"], "Anderes", True),
    ("Nordlicht Looks", ["nordlicht-look"], "Desktop & Looks", True),
    ("Terminal", ["xfce4-terminal", "--disable-server"], "Kontor & Apps", False),
]
_titelleisten = {}   # App → Farbe der Titelleiste (für den Vergleich zwischen Apps)


def _app_pruefung(name, befehl, bereich, modus_pruefen):
    def fn(ktx):
        if not shutil.which(befehl[0]) or not os.environ.get("DISPLAY"):
            return
        anz = anzeige()
        try:
            yield from _app_messen(ktx, anz, name, [a.replace("{home}", str(ktx.home)) for a in befehl],
                                   bereich, modus_pruefen)
        finally:
            anz.schliessen()
    fn.__name__ = "app_" + befehl[0].replace("-", "_")
    pruefung(f"Oberfläche: {name}", "ui", aktiv=True, dauer=35)(fn)


def _app_messen(ktx, anz, name, befehl, bereich, modus_pruefen):
    vorher = set(anz.fenster_liste())
    try:
        proz = subprocess.Popen(befehl, start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        yield Fund("mittel", f"{name} startet nicht", beleg=str(e), kategorie="fehler", bereich=bereich)
        return
    try:
        w, dauer = warte_neues_fenster(anz, vorher)
        if w is None:
            beendet = proz.poll()
            yield Fund("hoch", f"{name}: kein Fenster nach {dauer:.0f} s",
                       "Das Programm wurde gestartet, aber es ist nichts erschienen" +
                       (f" (beendet mit Code {beendet})." if beendet not in (None, 0) else "."),
                       beleg=" ".join(befehl), kategorie="fehler", bereich=bereich)
            return
        if dauer > 5:
            yield Fund("mittel", f"{name} braucht {dauer:.1f} s bis zum Fenster",
                       "Ab etwa 2 Sekunden wirkt ein Klick so, als hätte er nicht funktioniert.", kategorie="ux",
                       bereich=bereich)
        elif dauer > 2.5:
            yield Fund("niedrig", f"{name} braucht {dauer:.1f} s bis zum Fenster", kategorie="ux", bereich=bereich)
        if not ktx.schlafen(1.5):   # fertig zeichnen lassen
            return
        yield from _fenster_pruefen(ktx, anz, w, name, bereich, modus_pruefen)
        # schließen
        anz.schliessen_bitten(w)
        t0 = time.monotonic()
        while time.monotonic() - t0 < 4:
            if w not in anz.fenster_liste():
                break
            time.sleep(0.1)
        else:
            yield Fund("mittel", f"{name} lässt sich nicht schließen",
                       "Auf die Bitte des Fenstermanagers (wie ein Klick auf den roten Knopf) kam nach 4 s keine "
                       "Reaktion.", kategorie="zuverlaessigkeit", bereich=bereich)
    finally:
        time.sleep(0.4)
        beenden(proz)


def _fenster_pruefen(ktx, anz, w, name, bereich, modus_pruefen):
    lage = anz.lage(w)
    if not lage:
        return
    x, y, b, h = lage
    rahmen = anz.rahmen(w)
    csd = bool(anz.zahlen(w, "_GTK_FRAME_EXTENTS"))
    eigen = anz.ohne_rahmen_gewuenscht(w)   # bewusst rahmenlos (eigenes Blatt mit ×)
    l, r, o, u = rahmen if rahmen else (0, 0, 0, 0)
    fx, fy, fb, fh = x - l, y - o, b + l + r, h + o + u
    pb, bild = foto(ktx, (fx, fy, fb, fh), "app-" + name.lower().replace(" ", "-"))
    flaeche = anz.arbeitsflaeche()

    # Titelleiste & Rahmen
    if csd:
        # Nordlicht-/Xfce-Apps sollen die Nordlicht-Leiste haben; fremde Apps (GNOME, Inkscape …) zeichnen ihre
        # Leiste oft selbst – das kann Nordlicht nicht ändern, darum dort nur ein Hinweis (0.9.4.1)
        yield Fund("niedrig" if modus_pruefen else "info", f"{name} zeichnet eine eigene Titelleiste",
                   "Statt der Nordlicht-Leiste der Designsprache (Kai oder Seezeichen) – sieht anders aus als die übrigen "
                   "Fenster." + ("" if modus_pruefen else " Die App bringt ihre Leiste selbst mit – ohne Folgen."),
                   bild=bild, kategorie="konsistenz", bereich=bereich)
    elif o < 8 and not eigen:
        yield Fund("hoch", f"{name}: keine Titelleiste",
                   "Ohne Titelleiste lässt sich das Fenster weder verschieben noch über die Knöpfe schließen – "
                   "meist läuft dann der Fenstermanager nicht.", beleg=f"_NET_FRAME_EXTENTS = {rahmen or '–'}",
                   bild=bild, tipp="/usr/local/lib/nordlicht/sitzung-pruefen", bereich="Desktop & Looks")

    # Lage auf dem Bildschirm
    if flaeche:
        ax, ay, ab, ah = flaeche
        probleme = []
        if fy < ay - 1:
            probleme.append(f"oben {ay - fy} px unter der Menüleiste")
        if fx < ax - 1:
            probleme.append(f"links {ax - fx} px außerhalb")
        if fx + fb > ax + ab + 1:
            probleme.append(f"rechts {fx + fb - ax - ab} px außerhalb")
        if fy + fh > ay + ah + 1:
            probleme.append(f"unten {fy + fh - ay - ah} px außerhalb (unter dem Dock/Bildschirmrand)")
        if probleme:
            yield Fund("mittel", f"{name} öffnet sich nicht ganz sichtbar",
                       "Teile des Fensters (oft die Knöpfe unten) sind verdeckt oder liegen außerhalb.",
                       beleg=f"Fenster {fx},{fy} {fb}×{fh} · Arbeitsfläche {ax},{ay} {ab}×{ah}\n" + "\n".join(probleme),
                       bild=bild, bereich=bereich)

    # Ergibt die Oberfläche Sinn?
    if flaeche:
        mind = anz.min_groesse(w)
        if mind and (mind[0] > flaeche[2] or mind[1] > flaeche[3]):
            yield Fund("mittel", f"{name} ist größer als der Bildschirm",
                       "Die App verlangt eine Mindestgröße, die nicht auf den Bildschirm passt – Knöpfe unten oder "
                       "rechts sind dann nie erreichbar.",
                       beleg=f"Mindestgröße {mind[0]}×{mind[1]}, Arbeitsfläche {flaeche[2]}×{flaeche[3]}",
                       bild=bild, kategorie="ui", bereich=bereich)
    if not anz.hat_symbol(w):
        yield Fund("niedrig", f"{name}: Fenster ohne eigenes Symbol",
                   "Im Dock und beim Fensterwechsel erscheint dann ein Platzhalter statt des App-Symbols.",
                   kategorie="konsistenz", bereich=bereich)
    if not anz.name(w).strip():
        yield Fund("niedrig", f"{name}: Fenster ohne Titel",
                   "In der Titelleiste und beim Fensterwechsel steht nichts – man weiß nicht, was offen ist.",
                   bild=bild, kategorie="ux", bereich=bereich)

    # Fokus
    aktiv = anz.zahlen(anz.root, "_NET_ACTIVE_WINDOW")
    # Ein Dialog derselben App vorne (Willkommen, Tipp des Tages …) hat zu Recht den Fokus
    if aktiv and aktiv[0] != w and not gehoert_zu(anz, aktiv[0], w):
        yield Fund("niedrig", f"{name} öffnet sich im Hintergrund",
                   "Das neue Fenster hat keinen Fokus – Tippen landet im vorherigen Fenster.", kategorie="ux",
                   bereich=bereich)

    if pb is None:
        return
    px = Pixel(pb)
    inhalt = px.statistik(l, o, l + b, o + h)
    if inhalt:
        if inhalt["schwarz"] > 0.30:
            yield Fund("mittel", f"{name}: große schwarze Flächen",
                       "Rein schwarze Bereiche deuten auf fehlende Transparenz oder ein nicht gezeichnetes Fenster hin.",
                       beleg=f"{inhalt['schwarz']:.0%} des Fensters reines Schwarz", bild=bild, bereich=bereich)
        if modus_pruefen:
            if ktx.dunkel and inhalt["mittel"] > 0.62:
                yield Fund("mittel", f"{name} ist hell, obwohl der Look dunkel ist",
                           f"Look „{ktx.look_eff}“ (Modus {ktx.modus}).", beleg=f"mittlere Helligkeit {inhalt['mittel']:.2f}",
                           bild=bild, kategorie="konsistenz", bereich="Desktop & Looks")
            elif not ktx.dunkel and inhalt["mittel"] < 0.22:
                yield Fund("mittel", f"{name} ist dunkel, obwohl der Look hell ist",
                           f"Look „{ktx.look_eff}“ (Modus {ktx.modus}).", beleg=f"mittlere Helligkeit {inhalt['mittel']:.2f}",
                           bild=bild, kategorie="konsistenz", bereich="Desktop & Looks")
        # Schrift ist fein: dafür dicht abtasten (jeder 2. Pixel) und nur die äußersten 0,3 % nehmen
        schrift = px.statistik(l, o, l + b, o + h, schritt=2, rand=25) or inhalt
        inhalt = dict(inhalt, kontrast=schrift["kontrast"], p1=schrift["p1"], p99=schrift["p99"])
        if inhalt["kontrast"] < 0.25:
            yield Fund("mittel", f"{name}: sehr wenig Kontrast",
                       "Schrift und Hintergrund liegen in der Helligkeit dicht beieinander – schwer lesbar.",
                       beleg=f"Hintergrund {inhalt['median']:.2f}, Schrift bis {inhalt['p1']:.2f}/{inhalt['p99']:.2f} "
                       f"(Abstand {inhalt['kontrast']:.2f}, gut ab 0.40)", bild=bild, bereich=bereich)

    # Naht unter der Titelleiste: die unterste Zeile der Leiste muss überall dieselbe Farbe haben
    if not csd and not eigen and o >= 8:
        for zeile in (o - 1, o - 2):
            farben = [px.rgb(l + b * t / 20, zeile) for t in range(7, 19)]
            spanne = max(max(f[i] for f in farben) - min(f[i] for f in farben) for i in range(3))
            if spanne > 45:
                yield Fund("niedrig", f"{name}: Naht unter der Titelleiste",
                           "Zwischen Titelleiste und Fenster scheint eine Linie Hintergrundbild durch "
                           "(die Farbe ändert sich entlang der Linie).", beleg=f"Farbspanne {spanne} in Zeile {zeile}",
                           bild=bild, bereich="Desktop & Looks")
                break
        _titelleisten[name] = px.rgb(l + b * 0.85, o // 2)


for _a in APPS:
    _app_pruefung(*_a)


@pruefung("Oberfläche: Titelleisten einheitlich", "ui", aktiv=True, dauer=5)
def titelleisten(ktx):
    if len(_titelleisten) < 3:
        return
    werte = list(_titelleisten.items())
    # Median-Farbe als Referenz
    ref = tuple(sorted(f[i] for _, f in werte)[len(werte) // 2] for i in range(3))
    ab = [f"{n}: rgb{f}" for n, f in werte if max(abs(f[i] - ref[i]) for i in range(3)) > 40]
    if ab:
        yield Fund("niedrig", "Titelleisten haben unterschiedliche Farben",
                   f"Die meisten Fenster nutzen rgb{ref} – diese weichen ab.", beleg="\n".join(ab),
                   kategorie="konsistenz", bereich="Desktop & Looks")


def mitteilungsfenster(anz):
    """Sichtbare Mitteilungs-Banner – von nordlicht-mitteilungen (ab 0.9.4) oder xfce4-notifyd."""
    return anz.finde_klasse("nordlicht-mitteilung") + anz.finde_klasse("notifyd")


def nicht_stoeren(ktx):
    return ktx.xfconf("xfce4-notifyd", "/do-not-disturb") == "true"


@pruefung("Oberfläche: Mitteilung", "ui", aktiv=True, dauer=20)
def mitteilung(ktx):
    if not shutil.which("notify-send") or not os.environ.get("DISPLAY"):
        return
    anz = anzeige()
    try:
        vorher = set(mitteilungsfenster(anz))
        rc, _ = ktx.lauf("notify-send", "-a", "Lotse", "-i", "nordlicht-lotse", "-t", "4500",
                         "Lotse-Test: Mitteilung", "So sieht eine Mitteilung aus – gleich wieder weg.")
        if rc != 0:
            yield Fund("mittel", "Mitteilungen lassen sich nicht senden", "notify-send ist fehlgeschlagen – "
                       "Update- und Akku-Hinweise kämen nicht an.", kategorie="fehler", bereich="Menüleiste & Dock")
            return
        w, t0 = None, time.monotonic()
        while time.monotonic() - t0 < 4:
            neu = [x for x in mitteilungsfenster(anz) if x not in vorher]
            if neu:
                w = neu[0]
                break
            time.sleep(0.1)
        if w is None:
            if not nicht_stoeren(ktx):
                yield Fund("mittel", "Mitteilung erscheint nicht", "Gesendet, aber kein Mitteilungsfenster gesehen.",
                           kategorie="fehler", bereich="Menüleiste & Dock")
            return
        ktx.schlafen(0.8)
        lage = anz.lage(w)
        if not lage:
            return
        pb, bild = foto(ktx, lage, "mitteilung")
        if pb is None:
            return
        st = Pixel(pb).statistik(schritt=1, rand=25)
        if not st:
            return
        if st["kontrast"] < 0.35:
            yield Fund("hoch", "Mitteilungen sind schwer lesbar",
                       "Text und Hintergrund der Mitteilung haben zu wenig Kontrast.",
                       beleg=f"Hintergrund {st['median']:.2f}, Abstand der Schrift {st['kontrast']:.2f} (gut ab 0.40)",
                       bild=bild,
                       bereich="Menüleiste & Dock")
        if ktx.dunkel and st["mittel"] > 0.6:
            yield Fund("mittel", "Mitteilung hell, obwohl der Look dunkel ist", bild=bild, kategorie="konsistenz",
                       beleg=f"mittlere Helligkeit {st['mittel']:.2f}", bereich="Menüleiste & Dock")
        elif not ktx.dunkel and st["mittel"] < 0.25:
            yield Fund("mittel", "Mitteilung dunkel, obwohl der Look hell ist", bild=bild, kategorie="konsistenz",
                       beleg=f"mittlere Helligkeit {st['mittel']:.2f}", bereich="Menüleiste & Dock")
        ktx.schlafen(4)
    finally:
        anz.schliessen()


@pruefung("Oberfläche: Launchpad", "ui", aktiv=True, dauer=20)
def launchpad(ktx):
    if not shutil.which("nordlicht-apps") or not os.environ.get("DISPLAY"):
        return
    anz = anzeige()
    try:
        offen = [w for w in anz.finde_klasse("nordlicht-apps")]
        if offen:
            return   # schon offen – nicht stören
        t0 = time.monotonic()
        ktx.lauf("nordlicht-apps", timeout=10)
        w = None
        while time.monotonic() - t0 < 6:
            gefunden = anz.finde_klasse("nordlicht-apps")
            if gefunden:
                w = gefunden[0]
                break
            time.sleep(0.1)
        dauer = time.monotonic() - t0
        if w is None:
            yield Fund("hoch", "Launchpad öffnet sich nicht", "nordlicht-apps wurde aufgerufen, aber nach 6 s war "
                       "kein Fenster zu sehen.", kategorie="fehler", bereich="Menüleiste & Dock")
            return
        if dauer > 2:
            yield Fund("niedrig" if dauer < 4 else "mittel", f"Launchpad braucht {dauer:.1f} s",
                       "Es wird normalerweise vorgeladen und geht sofort auf.", kategorie="ux",
                       bereich="Menüleiste & Dock")
        ktx.schlafen(1.2)
        lage = anz.lage(w)
        if lage:
            pb, bild = foto(ktx, lage, "launchpad")
            st = Pixel(pb).statistik(schritt=10) if pb else None
            if st and st["schwarz"] > 0.4:
                yield Fund("mittel", "Launchpad hat große schwarze Flächen",
                           "Ohne Compositor fehlt der durchscheinende Hintergrund.", bild=bild,
                           bereich="Menüleiste & Dock")
        ktx.lauf("nordlicht-apps", timeout=10)   # zweiter Aufruf schließt
        t1 = time.monotonic()
        while time.monotonic() - t1 < 3:
            if not anz.finde_klasse("nordlicht-apps"):
                break
            time.sleep(0.1)
        else:
            yield Fund("mittel", "Launchpad schließt sich nicht", "Ein zweiter Aufruf sollte es wieder verstecken.",
                       kategorie="fehler", bereich="Menüleiste & Dock")
            anz.schliessen_bitten(w)
    finally:
        anz.schliessen()


@pruefung("Oberfläche: Menüleiste & Widgets", "ui", aktiv=True, dauer=15)
def leiste(ktx):
    if not os.environ.get("DISPLAY"):
        return
    anz = anzeige()
    try:
        panels = [w for w in anz.finde_klasse("xfce4-panel") if anz.lage(w)]
        if not panels:
            return
        x, y, b, h = max((anz.lage(w) for w in panels), key=lambda r: r[2])
        pb, bild = foto(ktx, (x, y, b, h), "menueleiste")
        st = Pixel(pb).statistik(schritt=1, rand=25) if pb else None
        if st and st["kontrast"] < 0.3:
            yield Fund("mittel", "Menüleiste: Text schwer lesbar",
                       beleg=f"Hintergrund {st['median']:.2f}, Abstand der Schrift {st['kontrast']:.2f} (gut ab 0.40)",
                       bild=bild, bereich="Menüleiste & Dock")
        leiste_unten = y + h
        for w in anz.finde_klasse("nordlicht-widgets"):
            lw = anz.lage(w)
            if lw and lw[1] < leiste_unten - 2 and lw[3] < 2000:
                pb2, bild2 = foto(ktx, (0, 0, 10000, leiste_unten + 200), "widgets-ueber-leiste")
                yield Fund("mittel", "Widgets liegen über der Menüleiste",
                           "Uhr, Statussymbole oder Menüs rechts oben werden verdeckt.",
                           beleg=f"Widget bei y={lw[1]}, Menüleiste endet bei y={leiste_unten}", bild=bild2,
                           bereich="Widgets")
                break
    finally:
        anz.schliessen()
