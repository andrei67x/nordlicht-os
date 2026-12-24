"""Einstellungs-Seiten von Nordlicht – ersetzen die textlastigen Xfce-Dialoge durch wenige, klare Bedienelemente.

Jede Seite liest und schreibt dieselben Einstellungen wie der Xfce-Dialog (xfconf bzw. dconf für das Dock),
alles wirkt sofort. Unten auf jeder Seite führt „Alle Optionen …“ zum Xfce-Original.

Seiten: tastatur, maus, energie, leiste, mitteilungen, fenster,
        schreibtisch, apps, sitzung, barrierefreiheit, wechselmedien
Aufbau einer Seite: Funktion (fenster) -> Gtk.Widget, eingetragen in SEITEN.
"""
import glob
import os
import re
import subprocess

import nlui
from nlui import GLib, Gtk

# ================================================================ xfconf / dconf ===


_ENV = dict(os.environ, LC_ALL="C")   # feste englische Ausgabe von xfconf-query/xinput zum Auslesen


def _lauf(args, timeout=5):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=_ENV)
    except (OSError, subprocess.SubprocessError):
        return None


def xf_lies(kanal, prop, vorgabe=None):
    p = _lauf(["xfconf-query", "-c", kanal, "-p", prop])
    if p is None or p.returncode != 0:
        return vorgabe
    t = p.stdout.strip()
    if t.startswith("Value is an array"):
        return [z for z in t.split("\n\n", 1)[-1].splitlines() if z.strip()]
    return t


def xf_bool(kanal, prop, vorgabe=False):
    w = xf_lies(kanal, prop)
    return vorgabe if w is None else str(w).lower() == "true"


def xf_zahl(kanal, prop, vorgabe=0):
    try:
        return float(xf_lies(kanal, prop))
    except (TypeError, ValueError):
        return vorgabe


def xf_liste(kanal, prop):
    w = xf_lies(kanal, prop, [])
    return w if isinstance(w, list) else ([w] if w else [])


def xf_setze(kanal, prop, typ, wert):
    """Wert setzen (legt die Eigenschaft an). Passt der gespeicherte Typ nicht, wird sie neu angelegt."""
    if isinstance(wert, (list, tuple)):
        args = ["xfconf-query", "-c", kanal, "-p", prop, "-n", "-a", "--force-array"]
        for w in wert:
            args += ["-t", typ, "-s", str(w)]
        if not wert:
            _lauf(["xfconf-query", "-c", kanal, "-p", prop, "-r"])
            return True
    else:
        if typ == "bool":
            wert = "true" if wert else "false"
        args = ["xfconf-query", "-c", kanal, "-p", prop, "-n", "-t", typ, "-s", str(wert)]
    p = _lauf(args)
    if p is not None and p.returncode == 0:
        return True
    _lauf(["xfconf-query", "-c", kanal, "-p", prop, "-r"])
    p = _lauf(args)
    return p is not None and p.returncode == 0


DOCK = "/net/launchpad/plank/docks/dock1/"


def dconf_lies(schluessel, vorgabe=None):
    p = _lauf(["dconf", "read", DOCK + schluessel])
    w = p.stdout.strip() if p and p.returncode == 0 else ""
    return w.strip("'") if w else vorgabe


def dconf_setze(schluessel, wert):
    if isinstance(wert, bool):
        wert = "true" if wert else "false"
    elif isinstance(wert, str):
        wert = "'" + wert.replace("'", "") + "'"
    _lauf(["dconf", "write", DOCK + schluessel, str(wert)])


def spaeter(schluessel, ms, fn):
    """Entprellen: fn erst ausführen, wenn der Regler kurz still steht."""
    alt = _timer.pop(schluessel, None)
    if alt:
        GLib.source_remove(alt)

    def los():
        _timer.pop(schluessel, None)
        fn()
        return False
    _timer[schluessel] = GLib.timeout_add(ms, los)


_timer = {}

# ===================================================================== Bausteine ===


class Seite(Gtk.Box):
    """Kopf (Icon, Titel, ein Satz) und darunter Gruppen aus Karten."""

    def __init__(self, icon_name, titel, satz=""):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_bottom=8)
        kopf = Gtk.Box(spacing=14)
        kopf.pack_start(nlui.icon(icon_name, 48), False, False, 0)
        texte = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        texte.pack_start(nlui.label(titel, "nl-seite-titel", umbruch=False), False, False, 0)
        if satz:
            texte.pack_start(nlui.label(satz, "nl-zeile-text"), False, False, 0)
        kopf.pack_start(texte, True, True, 0)
        self.pack_start(kopf, False, False, 4)

    def gruppe(self, titel=""):
        if titel:
            self.pack_start(nlui.abschnitt(titel), False, False, 0)
        lb = nlui.liste(Gtk.SelectionMode.NONE)
        self.pack_start(lb, False, False, 0)
        return lb

    def xfce(self, text, *befehl):
        """Link zum Xfce-Original – für alles, was hier bewusst fehlt."""
        b = Gtk.Button(label=text)
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_halign(Gtk.Align.START)
        b.connect("clicked", lambda *_: nlui.befehl(*befehl))
        self.pack_start(b, False, False, 0)
        return b

    def hinweis(self, text):
        self.pack_start(nlui.label(text, "nl-klein"), False, False, 0)


def zeile(lb, titel, rechts=None, text="", icon_name=None):
    r = nlui.zeile(icon_name, titel, text, rechts, groesse=28)
    lb.add(r)
    return r


def schalter(lb, titel, an, wenn, text="", icon_name=None):
    sw = Gtk.Switch(active=bool(an), valign=Gtk.Align.CENTER)
    sw.connect("notify::active", lambda s, _p: wenn(s.get_active()))
    zeile(lb, titel, sw, text, icon_name)
    return sw


def regler(lb, titel, mini, maxi, schritt, wert, wenn, anzeige=None, links="", rechts="", stufen=None):
    """Schieberegler unter dem Titel; anzeige(wert) -> Text rechts. stufen = feste Werte (Index-Regler)."""
    row = Gtk.ListBoxRow()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    oben = Gtk.Box(spacing=8)
    oben.pack_start(nlui.label(titel, "nl-zeile-titel", umbruch=False), False, False, 0)
    wert_lab = nlui.label("", "nl-pille", umbruch=False)
    oben.pack_end(wert_lab, False, False, 0)
    box.pack_start(oben, False, False, 0)
    if stufen:
        idx = min(range(len(stufen)), key=lambda i: abs(stufen[i] - wert))
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, len(stufen) - 1, 1)
        sc.set_value(idx)
        sc.set_round_digits(0)
    else:
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, mini, maxi, schritt)
        sc.set_value(wert)
    sc.set_draw_value(False)
    unten = Gtk.Box(spacing=8)
    if links:
        unten.pack_start(nlui.label(links, "nl-klein", umbruch=False), False, False, 0)
    unten.pack_start(sc, True, True, 0)
    if rechts:
        unten.pack_start(nlui.label(rechts, "nl-klein", umbruch=False), False, False, 0)
    box.pack_start(unten, False, False, 0)
    row.add(box)
    lb.add(row)

    def wert_von():
        v = sc.get_value()
        return stufen[int(round(v))] if stufen else v

    def neu(*_):
        v = wert_von()
        wert_lab.set_text(anzeige(v) if anzeige else str(round(v)))
        spaeter(id(sc), 300, lambda: wenn(v))
    wert_lab.set_text(anzeige(wert_von()) if anzeige else str(round(wert_von())))
    sc.connect("value-changed", neu)
    return sc


def wahl(lb, titel, optionen, aktiv, wenn, text="", icon_name=None):
    """Segment-Knöpfe (wenige Optionen): optionen = [(wert, beschriftung)]."""
    box = nlui.klassen(Gtk.Box(), "linked")
    erster = None
    for w, t in optionen:
        b = Gtk.RadioButton.new_with_label_from_widget(erster, t)
        b.set_mode(False)
        erster = erster or b
        if w == aktiv:
            b.set_active(True)
        b.connect("toggled", lambda k, ww=w: k.get_active() and wenn(ww))
        box.pack_start(b, False, False, 0)
    zeile(lb, titel, box, text, icon_name)
    return box


def liste_wahl(lb, titel, optionen, aktiv, wenn, text="", icon_name=None):
    """Auswahlliste (viele Optionen): optionen = [(wert, beschriftung)]."""
    cb = Gtk.ComboBoxText()
    for w, t in optionen:
        cb.append(str(w), t)
    cb.set_active_id(str(aktiv))
    werte = {str(w): w for w, _t in optionen}
    cb.connect("changed", lambda c: c.get_active_id() is not None and wenn(werte[c.get_active_id()]))
    zeile(lb, titel, cb, text, icon_name)
    return cb


def reihe(w):
    """Die Karten-Zeile (ListBoxRow), in der ein Bedienelement steckt."""
    while w is not None and not isinstance(w, Gtk.ListBoxRow):
        w = w.get_parent()
    return w


def minuten(v):
    v = int(v)
    if v <= 0:
        return "nie"
    if v < 60:
        return f"{v} Min."
    return f"{v // 60} Std." if v % 60 == 0 else f"{v // 60} Std. {v % 60} Min."

# ===================================================================== Tastatur ===


LAYOUTS = [("de", "mac", "Deutsch (Mac)"), ("de", "", "Deutsch (PC)"), ("ch", "de_mac", "Schweiz (Mac)"),
           ("at", "mac", "Österreich (Mac)"), ("us", "mac", "Englisch US (Mac)"), ("us", "", "Englisch US"),
           ("gb", "mac", "Englisch UK (Mac)"), ("fr", "mac", "Französisch (Mac)"), ("es", "mac", "Spanisch (Mac)"),
           ("it", "mac", "Italienisch (Mac)"), ("nl", "mac", "Niederländisch (Mac)"), ("pl", "", "Polnisch"),
           ("ro", "", "Rumänisch")]


def aktuelles_layout():
    lay = (xf_lies("keyboard-layout", "/Default/XkbLayout") or "").split(",")[0]
    var = (xf_lies("keyboard-layout", "/Default/XkbVariant") or "").split(",")[0]
    if not lay or xf_bool("keyboard-layout", "/Default/XkbDisable", True):
        q = _lauf(["setxkbmap", "-query"])
        werte = dict(re.findall(r"^(\w+):\s+(\S+)", q.stdout, re.M)) if q else {}
        lay = werte.get("layout", "de").split(",")[0]
        var = werte.get("variant", "").split(",")[0]
    return f"{lay}:{var}"


def layout_setzen(schluessel):
    lay, var = schluessel.split(":")
    xf_setze("keyboard-layout", "/Default/XkbDisable", "bool", False)
    xf_setze("keyboard-layout", "/Default/XkbLayout", "string", lay)
    xf_setze("keyboard-layout", "/Default/XkbVariant", "string", var)
    _lauf(["setxkbmap", "-layout", lay] + (["-variant", var] if var else []))


def seite_tastatur(_f):
    s = Seite("org.xfce.settings.keyboard", "Tastatur", "Belegung und Tastenwiederholung – wirkt sofort.")
    g = s.gruppe()
    liste_wahl(g, "Belegung", [(f"{l}:{v}", t) for l, v, t in LAYOUTS], aktuelles_layout(), layout_setzen,
               icon_name="input-keyboard")
    g = s.gruppe("Gedrückt halten")
    an = xf_bool("keyboards", "/Default/KeyRepeat", True)
    schalter(g, "Taste wiederholen", an, lambda v: xf_setze("keyboards", "/Default/KeyRepeat", "bool", v))
    regler(g, "Bis zur Wiederholung", 150, 1000, 50, xf_zahl("keyboards", "/Default/KeyRepeat/Delay", 500),
           lambda v: xf_setze("keyboards", "/Default/KeyRepeat/Delay", "int", int(v)),
           anzeige=lambda v: f"{int(v)} ms", links="kurz", rechts="lang")
    regler(g, "Tempo", 5, 60, 1, xf_zahl("keyboards", "/Default/KeyRepeat/Rate", 20),
           lambda v: xf_setze("keyboards", "/Default/KeyRepeat/Rate", "int", int(v)),
           anzeige=lambda v: f"{int(v)}/s", links="langsam", rechts="schnell")
    probe = Gtk.Entry(placeholder_text="Hier ausprobieren …")
    row = Gtk.ListBoxRow()
    row.add(probe)
    g.add(row)
    s.xfce("Tastenkürzel …", "xfce4-keyboard-settings")
    return s

# =============================================================== Maus & Trackpad ===


def zeiger_geraete():
    """(trackpads, maeuse) – Namen der Zeigegeräte aus xinput."""
    p = _lauf(["xinput", "list", "--name-only"])
    namen = [n.strip() for n in (p.stdout.splitlines() if p else []) if n.strip()]
    tp = [n for n in namen if re.search(r"touchpad|trackpad|bcm5974|magic trackpad", n, re.I)]
    weg = re.compile(r"virtual|xtest|keyboard|power button|sleep button|video bus|lid switch|webcam|camera|"
                     r"facetime|consumer|system control|hid events|apple internal keyboard", re.I)
    maeuse = [n for n in namen if n not in tp and not weg.search(n) and re.search(r"mouse|maus|pointer|mx|logitech", n, re.I)]
    return tp, maeuse


def xi_wert(geraet, eigenschaft):
    p = _lauf(["xinput", "list-props", geraet])
    if not p:
        return None
    m = re.search(r"^\s*" + re.escape(eigenschaft) + r" \(\d+\):\s*(.+)$", p.stdout, re.M)
    return [w.strip() for w in m.group(1).split(",")] if m else None


def xi_setze(geraete, eigenschaft, werte):
    """Sofort per xinput und dauerhaft in xfconf (pointers-Kanal wie xfsettingsd)."""
    for g in geraete:
        _lauf(["xinput", "set-prop", g, eigenschaft] + [str(w) for w in werte])
        name = "".join("_" if c == " " else c for c in g if c.isalnum() or c in "_- ")
        prop = f"/{name}/Properties/{eigenschaft.replace(' ', '_')}"
        typ = "double" if "Speed" in eigenschaft else "int"
        xf_setze("pointers", prop, typ, werte if len(werte) > 1 else werte[0])


def seite_maus(_f):
    s = Seite("org.xfce.settings.mouse", "Maus & Trackpad", "Gesten und Tempo wie am Mac – wirkt sofort.")
    tp, maeuse = zeiger_geraete()
    if tp:
        g = s.gruppe("Trackpad")
        erst = tp[0]

        def an(eig):
            w = xi_wert(erst, eig)
            return bool(w) and w[0] == "1"
        schalter(g, "Tippen zum Klicken", an("libinput Tapping Enabled"),
                 lambda v: xi_setze(tp, "libinput Tapping Enabled", [int(v)]), icon_name="input-touchpad")
        klick = xi_wert(erst, "libinput Click Method Enabled")
        if klick and len(klick) == 2:
            schalter(g, "Rechtsklick mit zwei Fingern", klick[1] == "1",
                     lambda v: xi_setze(tp, "libinput Click Method Enabled", [0, 1] if v else [1, 0]))
        schalter(g, "Natürliches Scrollen", an("libinput Natural Scrolling Enabled"),
                 lambda v: xi_setze(tp, "libinput Natural Scrolling Enabled", [int(v)]),
                 text="Inhalt folgt den Fingern")
        if xi_wert(erst, "libinput Disable While Typing Enabled"):
            schalter(g, "Beim Tippen sperren", an("libinput Disable While Typing Enabled"),
                     lambda v: xi_setze(tp, "libinput Disable While Typing Enabled", [int(v)]))
        tempo = xi_wert(erst, "libinput Accel Speed")
        regler(g, "Zeiger-Tempo", -1, 1, 0.05, float(tempo[0]) if tempo else 0,
               lambda v: xi_setze(tp, "libinput Accel Speed", [round(v, 2)]),
               anzeige=lambda v: f"{int(round((v + 1) * 50))} %", links="langsam", rechts="schnell")
    erst = maeuse[0] if maeuse else None
    nat = xi_wert(erst, "libinput Natural Scrolling Enabled") if erst else None
    tempo_m = xi_wert(erst, "libinput Accel Speed") if erst else None
    if nat or tempo_m:   # nur Mäuse, die libinput steuert
        g = s.gruppe("Maus")
        if nat:
            schalter(g, "Natürliches Scrollen", nat[0] == "1",
                     lambda v: xi_setze(maeuse, "libinput Natural Scrolling Enabled", [int(v)]), icon_name="input-mouse")
        if tempo_m:
            regler(g, "Zeiger-Tempo", -1, 1, 0.05, float(tempo_m[0]),
                   lambda v: xi_setze(maeuse, "libinput Accel Speed", [round(v, 2)]),
                   anzeige=lambda v: f"{int(round((v + 1) * 50))} %", links="langsam", rechts="schnell")
    if not tp and not (nat or tempo_m):
        s.hinweis("Kein Trackpad und keine Maus gefunden, die sich hier einstellen lassen.")
    s.xfce("Alle Optionen …", "xfce4-mouse-settings")
    return s

# ======================================================================== Energie ===


PM = "xfce4-power-manager"
P = "/xfce4-power-manager/"


def hat_akku():
    for d in glob.glob("/sys/class/power_supply/*/type"):
        try:
            if open(d).read().strip() == "Battery":
                return True
        except OSError:
            pass
    return False


def seite_energie(f):
    s = Seite("org.xfce.powermanager", "Energie", "Bildschirm, Ruhezustand und Akku.")
    akku = hat_akku()
    zustand = {"art": "ac"}
    inhalt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)

    def bauen():
        for k in inhalt.get_children():
            inhalt.remove(k)
        a = zustand["art"]
        name = "ac" if a == "ac" else "battery"
        g = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        lb = nlui.liste(Gtk.SelectionMode.NONE)
        g.pack_start(lb, False, False, 0)
        aus = int(xf_zahl(PM, f"{P}dpms-on-{name}-off", 15 if a == "ac" else 10))

        def bildschirm(v):
            v = int(v)
            xf_setze(PM, f"{P}dpms-enabled", "bool", True)
            xf_setze(PM, f"{P}dpms-on-{name}-sleep", "uint", v)
            xf_setze(PM, f"{P}dpms-on-{name}-off", "uint", v)
        regler(lb, "Bildschirm aus nach", 0, 0, 1, aus, bildschirm, anzeige=minuten,
               stufen=[1, 2, 5, 10, 15, 30, 60, 0])
        ruhe = int(xf_zahl(PM, f"{P}inactivity-on-{name}", 0))

        def schlafen(v):
            xf_setze(PM, f"{P}inactivity-sleep-mode-on-{name}", "uint", 1)
            xf_setze(PM, f"{P}inactivity-on-{name}", "uint", int(v))
        regler(lb, "Ruhezustand nach", 0, 0, 1, ruhe, schlafen, anzeige=minuten,
               stufen=[5, 10, 15, 30, 60, 120, 0])
        if akku:
            deckel = int(xf_zahl(PM, f"{P}lid-action-on-{name}", 3))
            liste_wahl(lb, "Beim Zuklappen", [(1, "Ruhezustand"), (3, "Sperren"), (0, "Nur Bildschirm aus"), (4, "Nichts")],
                       deckel, lambda v: xf_setze(PM, f"{P}lid-action-on-{name}", "uint", v))
        inhalt.pack_start(g, False, False, 0)
        inhalt.show_all()

    if akku:
        g = s.gruppe()
        wahl(g, "Einstellungen für", [("ac", "🔌 Am Netz"), ("battery", "🔋 Mit Akku")], "ac",
             lambda v: (zustand.update(art=v), bauen()))
    s.pack_start(inhalt, False, False, 0)
    bauen()
    if akku:
        g = s.gruppe("Akku")
        schalter(g, "Prozent in der Menüleiste", int(xf_zahl(PM, f"{P}show-panel-label", 1)) in (1, 3),
                 lambda v: xf_setze(PM, f"{P}show-panel-label", "int", 1 if v else 0))
        regler(g, "Akku knapp bei", 5, 30, 1, xf_zahl(PM, f"{P}critical-power-level", 10),
               lambda v: xf_setze(PM, f"{P}critical-power-level", "uint", int(v)), anzeige=lambda v: f"{int(v)} %")
        liste_wahl(g, "Dann", [(0, "Nur warnen"), (1, "Ruhezustand"), (4, "Ausschalten")],
                   int(xf_zahl(PM, f"{P}critical-power-action", 0)),
                   lambda v: xf_setze(PM, f"{P}critical-power-action", "uint", v))
    g = s.gruppe("Sicherheit")
    schalter(g, "Beim Aufwachen sperren", xf_bool(PM, f"{P}lock-screen-suspend-hibernate", True),
             lambda v: xf_setze(PM, f"{P}lock-screen-suspend-hibernate", "bool", v))
    s.xfce("Alle Optionen …", "xfce4-power-manager-settings")
    return s

# ================================================================= Leiste & Dock ===


def clock_plugin():
    p = _lauf(["xfconf-query", "-c", "xfce4-panel", "-p", "/plugins", "-lv"])
    if p:
        for z in p.stdout.splitlines():
            m = re.match(r"^(/plugins/plugin-\d+)\s+clock\s*$", z.strip())
            if m:
                return m.group(1)
    return None


UHR = [("%H:%M", "14:05"), ("%a %H:%M", "Di 14:05"), ("%a %-d. %b  %H:%M", "Di 22. Dez  14:05")]


def seite_leiste(_f):
    s = Seite("org.xfce.panel", "Leiste & Dock", "Menüleiste oben, Dock unten – wirkt sofort.")
    g = s.gruppe("Menüleiste")
    regler(g, "Höhe", 22, 40, 1, xf_zahl("xfce4-panel", "/panels/panel-1/size", 28),
           lambda v: xf_setze("xfce4-panel", "/panels/panel-1/size", "uint", int(v)), anzeige=lambda v: f"{int(v)} px")
    uhr = clock_plugin()
    if uhr:
        fmt = xf_lies("xfce4-panel", f"{uhr}/digital-time-format", "%a %-d. %b  %H:%M") or ""
        sek = ":%S" in fmt
        basis = fmt.replace(":%S", "")
        zustand = {"basis": basis if basis in [u for u, _ in UHR] else UHR[2][0], "sek": sek}

        def uhr_setzen():
            f = zustand["basis"] + (":%S" if zustand["sek"] else "")
            xf_setze("xfce4-panel", f"{uhr}/digital-layout", "uint", 3)
            xf_setze("xfce4-panel", f"{uhr}/digital-time-format", "string", f)
        liste_wahl(g, "Uhr", UHR, zustand["basis"], lambda v: (zustand.update(basis=v), uhr_setzen()))
        schalter(g, "Sekunden zeigen", sek, lambda v: (zustand.update(sek=v), uhr_setzen()))
    g = s.gruppe("Dock")
    try:
        groesse = int(dconf_lies("icon-size", "40"))
    except ValueError:
        groesse = 40
    regler(g, "Größe", 28, 64, 2, groesse, lambda v: dconf_setze("icon-size", int(v)), anzeige=lambda v: f"{int(v)} px",
           links="klein", rechts="groß")
    zoom = dconf_lies("zoom-enabled", "true") == "true"
    schalter(g, "Lupe beim Darüberfahren", zoom, lambda v: dconf_setze("zoom-enabled", v))
    try:
        stark = int(dconf_lies("zoom-percent", "130"))
    except ValueError:
        stark = 130
    regler(g, "Lupe", 110, 200, 5, stark, lambda v: dconf_setze("zoom-percent", int(v)), anzeige=lambda v: f"{int(v)} %")
    # „Nur im Vollbild“: Dock bleibt stehen und hält seinen Platz frei; im Vollbild holt es die Maus am
    # unteren Rand nach vorn (dock-waechter)
    wahl(g, "Ausblenden", [("none", "Nur im Vollbild"), ("window-dodge", "Bei Fenstern"), ("auto-hide", "Immer")],
         dconf_lies("hide-mode", "none") if dconf_lies("hide-mode") in ("none", "window-dodge", "auto-hide") else "none",
         lambda v: dconf_setze("hide-mode", v))
    wahl(g, "Position", [("bottom", "Unten"), ("left", "Links"), ("right", "Rechts")], dconf_lies("position", "bottom"),
         lambda v: dconf_setze("position", v))
    s.xfce("Alle Optionen der Leiste …", "xfce4-panel", "--preferences")
    return s

# =================================================================== Mitteilungen ===


NOTIFY = "xfce4-notifyd"
ECKEN = ["top-left", "top-center", "top-right", "bottom-left", "bottom-center", "bottom-right"]


class EckenWahl(Gtk.DrawingArea):
    """Kleiner Bildschirm mit sechs Stellen – Klick setzt die Position der Mitteilungen."""

    def __init__(self, aktiv, wenn):
        super().__init__()
        self.aktiv, self.wenn = aktiv, wenn
        self.set_size_request(220, 136)
        self.add_events(nlui.Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("draw", self.malen)
        self.connect("button-press-event", self.klick)

    def stellen(self, w, h):
        bw, bh = 46, 16
        xs = [12, (w - bw) / 2, w - bw - 12]
        return {e: (xs[i % 3], 14 if i < 3 else h - bh - 14, bw, bh) for i, e in enumerate(ECKEN)}

    def malen(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        ctx = self.get_style_context()
        fg = ctx.get_color(Gtk.StateFlags.NORMAL)
        ok, akz = ctx.lookup_color("theme_selected_bg_color")

        def rr(x, y, bw, bh, r):
            cr.new_sub_path()
            cr.arc(x + bw - r, y + r, r, -1.5708, 0)
            cr.arc(x + bw - r, y + bh - r, r, 0, 1.5708)
            cr.arc(x + r, y + bh - r, r, 1.5708, 3.1416)
            cr.arc(x + r, y + r, r, 3.1416, 4.7124)
            cr.close_path()
        rr(2, 2, w - 4, h - 4, 10)
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.07)
        cr.fill_preserve()
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.25)
        cr.set_line_width(1.5)
        cr.stroke()
        for e, (x, y, bw, bh) in self.stellen(w, h).items():
            rr(x, y, bw, bh, 5)
            if e == self.aktiv and ok:
                cr.set_source_rgba(akz.red, akz.green, akz.blue, 1)
            else:
                cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.18)
            cr.fill()

    def klick(self, _w, ev):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        for e, (x, y, bw, bh) in self.stellen(w, h).items():
            if x - 6 <= ev.x <= x + bw + 6 and y - 6 <= ev.y <= y + bh + 6:
                self.aktiv = e
                self.queue_draw()
                self.wenn(e)
                return True
        return False


def seite_mitteilungen(_f):
    s = Seite("org.xfce.notification", "Mitteilungen", "Wo und wie lange sie erscheinen.")
    g = s.gruppe()
    schalter(g, "Nicht stören", xf_bool(NOTIFY, "/do-not-disturb"), lambda v: xf_setze(NOTIFY, "/do-not-disturb", "bool", v),
             text="Mitteilungen landen still im Verlauf", icon_name="notification-disabled-symbolic")
    ort = xf_lies(NOTIFY, "/notify-location", "top-right")
    if ort not in ECKEN:   # ältere Fassung speicherte eine Zahl
        ort = {"0": "top-left", "1": "bottom-left", "2": "top-right", "3": "bottom-right",
               "4": "top-center", "5": "bottom-center"}.get(str(ort), "top-right")
    row = Gtk.ListBoxRow()
    box = Gtk.Box(spacing=18)
    texte = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
    texte.pack_start(nlui.label("Position", "nl-zeile-titel", umbruch=False), False, False, 0)
    texte.pack_start(nlui.label("Auf eine Stelle klicken", "nl-zeile-text", umbruch=False), False, False, 0)
    box.pack_start(texte, True, True, 0)
    box.pack_end(EckenWahl(ort, lambda e: xf_setze(NOTIFY, "/notify-location", "string", e)), False, False, 0)
    row.add(box)
    g.add(row)
    zeit = xf_zahl(NOTIFY, "/expire-timeout", 10)

    def dauer(v):
        xf_setze(NOTIFY, "/expire-timeout-enabled", "bool", True)
        xf_setze(NOTIFY, "/expire-timeout", "int", int(v))
    regler(g, "Anzeigen für", 3, 20, 1, zeit, dauer, anzeige=lambda v: f"{int(v)} s")
    schalter(g, "Verlauf im Mitteilungszentrum", xf_bool(NOTIFY, "/notification-log", True),
             lambda v: xf_setze(NOTIFY, "/notification-log", "bool", v), text="Glocke oben rechts in der Menüleiste")
    zentrum = Gtk.Button(label="Öffnen")
    zentrum.connect("clicked", lambda *_: nlui.befehl("nordlicht-mitteilungen", "--zentrum"))
    zeile(g, "Mitteilungszentrum", zentrum)
    probe = Gtk.Button(label="Probe-Mitteilung")
    probe.connect("clicked", lambda *_: nlui.befehl("notify-send", "-i", "nordlicht", "Moin! 👋",
                                                    "So sehen Mitteilungen jetzt aus."))
    zeile(g, "Ausprobieren", probe)

    bekannt = xf_liste(NOTIFY, "/applications/known_applications")
    if bekannt:
        stumm = set(xf_liste(NOTIFY, "/applications/muted_applications"))
        g = s.gruppe("Apps")

        def umschalten(app, an):
            m = set(xf_liste(NOTIFY, "/applications/muted_applications"))
            (m.discard if an else m.add)(app)
            xf_setze(NOTIFY, "/applications/muted_applications", "string", sorted(m))
        for app in sorted(bekannt, key=str.lower)[:30]:
            schalter(g, app, app not in stumm, lambda v, a=app: umschalten(a, v))
    return s

# ======================================================================== Fenster ===


WM = "xfwm4"


def seite_fenster(_f):
    s = Seite("org.xfce.xfwm4", "Fenster & Arbeitsflächen", "Verhalten der Fenster – wirkt sofort.")
    g = s.gruppe()
    wahl(g, "Aktiv wird ein Fenster", [(True, "per Klick"), (False, "unter der Maus")],
         xf_bool(WM, "/general/click_to_focus", True), lambda v: xf_setze(WM, "/general/click_to_focus", "bool", v))
    dk = xf_lies(WM, "/general/double_click_action", "maximize")
    liste_wahl(g, "Doppelklick auf die Titelleiste",
               [("maximize", "Maximieren"), ("hide", "Minimieren"), ("shade", "Einrollen"), ("none", "Nichts")],
               dk if dk in ("maximize", "hide", "shade", "none") else "maximize",
               lambda v: xf_setze(WM, "/general/double_click_action", "string", v))
    schalter(g, "An den Rand ziehen = halber Bildschirm", xf_bool(WM, "/general/tile_on_move", True),
             lambda v: xf_setze(WM, "/general/tile_on_move", "bool", v))

    def magnet(v):
        xf_setze(WM, "/general/snap_to_border", "bool", v)
        xf_setze(WM, "/general/snap_to_windows", "bool", v)
    schalter(g, "Magnetische Ränder", xf_bool(WM, "/general/snap_to_border", True), magnet,
             text="Fenster rasten an Rändern und Nachbarn ein")
    schalter(g, "Schatten unter Fenstern", xf_bool(WM, "/general/show_frame_shadow", True),
             lambda v: xf_setze(WM, "/general/show_frame_shadow", "bool", v))

    g = s.gruppe("Arbeitsflächen")
    anzahl = int(xf_zahl(WM, "/general/workspace_count", 2)) or 2
    namen = xf_liste(WM, "/general/workspace_names") or ["Hafen", "Deck"]
    vorgaben = ["Hafen", "Deck", "Brücke", "Kombüse"]
    felder = []
    feld_box = Gtk.Box(spacing=8)

    def namen_speichern(*_):
        n = [e.get_text().strip() or vorgaben[i] for i, e in enumerate(felder)]
        xf_setze(WM, "/general/workspace_names", "string", n)

    def felder_bauen(n):
        for k in feld_box.get_children():
            feld_box.remove(k)
        felder.clear()
        for i in range(n):
            e = Gtk.Entry(text=namen[i] if i < len(namen) else vorgaben[i], width_chars=9)
            e.connect("changed", lambda *_: spaeter("ws-namen", 600, namen_speichern))
            feld_box.pack_start(e, False, False, 0)
            felder.append(e)
        feld_box.show_all()

    def anzahl_setzen(n):
        xf_setze(WM, "/general/workspace_count", "int", n)
        felder_bauen(n)
        namen_speichern()
    wahl(g, "Anzahl", [(1, "1"), (2, "2"), (3, "3"), (4, "4")], min(max(anzahl, 1), 4), anzahl_setzen)
    row = Gtk.ListBoxRow()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.pack_start(nlui.label("Namen", "nl-zeile-titel", umbruch=False), False, False, 0)
    box.pack_start(feld_box, False, False, 0)
    row.add(box)
    g.add(row)
    felder_bauen(min(max(anzahl, 1), 4))
    s.xfce("Alle Optionen …", "xfwm4-settings")
    s.xfce("Fenster-Feinheiten …", "xfwm4-tweaks-settings")
    return s


# =================================================================== Schreibtisch ===


DESK = "xfce4-desktop"
TAPETEN = "/usr/share/backgrounds/nordlicht"
BILDER = (".jpg", ".jpeg", ".png", ".webp")


def monitore():
    p = _lauf(["xrandr", "--listmonitors"])
    namen = [z.split()[-1] for z in (p.stdout.splitlines()[1:] if p and p.returncode == 0 else []) if z.strip()]
    return namen


def hintergrund_jetzt():
    for m in monitore():
        w = xf_lies(DESK, f"/backdrop/screen0/monitor{m}/workspace0/last-image")
        if w:
            return w
    p = _lauf(["xfconf-query", "-c", DESK, "-l"])
    for prop in (p.stdout.split() if p and p.returncode == 0 else []):
        if prop.endswith("/last-image"):
            return xf_lies(DESK, prop)
    return ""


def hintergrund_setzen(pfad, stil=None):
    """Bild (und Darstellung) auf allen Bildschirmen und Arbeitsflächen setzen."""
    props = {f"/backdrop/screen0/monitor{m}/workspace{w}/last-image" for m in monitore() for w in range(4)}
    p = _lauf(["xfconf-query", "-c", DESK, "-l"])
    props |= {x for x in (p.stdout.split() if p and p.returncode == 0 else []) if x.endswith("/last-image")}
    for prop in sorted(props):
        if pfad:
            xf_setze(DESK, prop, "string", pfad)
        xf_setze(DESK, prop.rsplit("/", 1)[0] + "/image-style", "int", stil if stil is not None else 5)


def tapeten_name(pfad):
    return os.path.splitext(os.path.basename(pfad))[0].replace("-", " ").replace("_", " ").capitalize()


def vorschau_bild(pfad, b=176, h=110):
    from gi.repository import GdkPixbuf
    try:
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(pfad, b * 2, -1, True)
        f = max(b / pb.get_width(), h / pb.get_height())
        pb = pb.scale_simple(max(b, int(pb.get_width() * f)), max(h, int(pb.get_height() * f)),
                             GdkPixbuf.InterpType.BILINEAR)
        pb = pb.new_subpixbuf((pb.get_width() - b) // 2, (pb.get_height() - h) // 2, b, h)
        return Gtk.Image.new_from_pixbuf(pb)
    except Exception:   # kaputtes oder fremdes Bildformat
        return nlui.icon("image-x-generic", 64)


def seite_schreibtisch(_f):
    s = Seite("org.xfce.xfdesktop", "Schreibtisch", "Hintergrund und Symbole – ein Klick genügt.")
    s.pack_start(nlui.abschnitt("Hintergrund"), False, False, 0)
    jetzt = hintergrund_jetzt()
    bilder = sorted(glob.glob(os.path.join(TAPETEN, "*")))
    bilder = [b for b in bilder if b.lower().endswith(BILDER)]
    if jetzt and jetzt not in bilder and os.path.isfile(jetzt):
        bilder.append(jetzt)
    fb = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.SINGLE, homogeneous=True, column_spacing=10, row_spacing=10,
                     min_children_per_line=2, max_children_per_line=4, activate_on_single_click=True)
    pfade = {}

    def kachel(pfad):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=4)
        box.pack_start(vorschau_bild(pfad), False, False, 0)
        box.pack_start(nlui.label(tapeten_name(pfad), "nl-klein", umbruch=False), False, False, 0)
        k = Gtk.FlowBoxChild()
        k.add(box)
        pfade[k] = pfad
        fb.add(k)
        return k
    for b in bilder:
        k = kachel(b)
        if b == jetzt:
            fb.select_child(k)
    fb.connect("child-activated", lambda _fb, k: hintergrund_setzen(pfade[k], aktueller_stil()))
    s.pack_start(fb, False, False, 0)

    g = s.gruppe()
    eigen = Gtk.FileChooserButton(title="Eigenes Bild wählen", action=Gtk.FileChooserAction.OPEN)
    filt = Gtk.FileFilter()
    filt.set_name("Bilder")
    for e in BILDER:
        filt.add_pattern("*" + e)
        filt.add_pattern("*" + e.upper())
    eigen.add_filter(filt)
    bilder_ordner = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
    if bilder_ordner and os.path.isdir(bilder_ordner):
        eigen.set_current_folder(bilder_ordner)

    def eigenes(btn):
        pfad = btn.get_filename()
        if pfad:
            hintergrund_setzen(pfad, aktueller_stil())
            k = kachel(pfad)
            k.show_all()
            fb.select_child(k)
    eigen.connect("file-set", eigenes)
    zeile(g, "Eigenes Bild", eigen, icon_name="folder-pictures")
    stile = [(5, "Füllen"), (4, "Einpassen"), (1, "Mitte"), (2, "Kacheln")]
    m = (monitore() or ["0"])[0]
    stil_jetzt = int(xf_zahl(DESK, f"/backdrop/screen0/monitor{m}/workspace0/image-style", 5))
    stil_wahl = {"wert": stil_jetzt if stil_jetzt in (5, 4, 1, 2) else 5}

    def aktueller_stil():
        return stil_wahl["wert"]

    def stil_setzen(v):
        stil_wahl["wert"] = v
        hintergrund_setzen(None, v)
    wahl(g, "Darstellung", stile, stil_wahl["wert"], stil_setzen)
    s.hinweis("Beim Wechsel des Looks kommt dessen passender Hintergrund zurück.")

    g = s.gruppe("Symbole")
    an = int(xf_zahl(DESK, "/desktop-icons/style", 2)) == 2
    abhaengig = []

    def symbole(v):
        xf_setze(DESK, "/desktop-icons/style", "int", 2 if v else 0)
        for w in abhaengig:
            w.set_sensitive(v)
    schalter(g, "Symbole auf dem Schreibtisch", an, symbole, icon_name="user-desktop")
    groesse = regler(g, "Größe", 32, 96, 8, xf_zahl(DESK, "/desktop-icons/icon-size", 48),
                     lambda v: xf_setze(DESK, "/desktop-icons/icon-size", "uint", int(v)),
                     anzeige=lambda v: f"{int(v)} px", links="klein", rechts="groß")
    abhaengig.append(reihe(groesse))
    for prop, titel, icon_name, vorgabe in (
            ("show-home", "Persönlicher Ordner", "user-home", True),
            ("show-trash", "Papierkorb", "user-trash", True),
            ("show-removable", "USB-Sticks & Laufwerke", "drive-removable-media", True),
            ("show-filesystem", "Dateisystem", "drive-harddisk", False)):
        sw = schalter(g, titel, xf_bool(DESK, f"/desktop-icons/file-icons/{prop}", vorgabe),
                      lambda v, p=prop: xf_setze(DESK, f"/desktop-icons/file-icons/{p}", "bool", v), icon_name=icon_name)
        abhaengig.append(reihe(sw))
    sw = schalter(g, "Mit einem Klick öffnen", xf_bool(DESK, "/desktop-icons/single-click", False),
                  lambda v: xf_setze(DESK, "/desktop-icons/single-click", "bool", v))
    abhaengig.append(reihe(sw))
    for w in abhaengig:
        w.set_sensitive(an)
    s.xfce("Alle Optionen …", "xfdesktop-settings")
    return s

# ================================================================== Standard-Apps ===


ARTEN = [   # titel, icon, Dateitypen, Xfce-Helfer
    ("Browser", "web-browser", ["x-scheme-handler/https", "x-scheme-handler/http", "text/html"], "WebBrowser"),
    ("E-Mail", "internet-mail", ["x-scheme-handler/mailto"], "MailReader"),
    ("Dateien", "system-file-manager", ["inode/directory"], "FileManager"),
    ("Texte", "accessories-text-editor", ["text/plain"], None),
    ("Bilder", "image-x-generic", ["image/jpeg", "image/png", "image/gif", "image/webp"], None),
    ("PDF", "application-pdf", ["application/pdf"], None),
    ("Musik", "audio-x-generic", ["audio/mpeg", "audio/flac", "audio/ogg", "audio/x-wav"], None),
    ("Videos", "video-x-generic", ["video/mp4", "video/x-matroska", "video/webm"], None),
]
HELFER_RC = os.path.expanduser("~/.config/xfce4/helpers.rc")


def helfer(kategorie):
    """Xfce-Helfer einer Kategorie: [(id, name, programme)] – nur installierte."""
    import shutil
    raus = []
    for d in ("/usr/share/xfce4/helpers", os.path.expanduser("~/.local/share/xfce4/helpers")):
        for f in sorted(glob.glob(os.path.join(d, "*.desktop"))):
            kf = GLib.KeyFile()
            try:
                kf.load_from_file(f, GLib.KeyFileFlags.NONE)
                if kf.get_string("Desktop Entry", "X-XFCE-Category") != kategorie:
                    continue
                prog = [b for b in kf.get_string("Desktop Entry", "X-XFCE-Binaries").split(";") if b]
                name = kf.get_locale_string("Desktop Entry", "Name", None)
            except GLib.Error:
                continue
            if any(shutil.which(b) for b in prog):
                raus.append((os.path.basename(f)[:-8], name, prog))
    return raus


def helfer_rc_setze(schluessel, wert):
    zeilen = []
    if os.path.isfile(HELFER_RC):
        with open(HELFER_RC, encoding="utf-8", errors="replace") as d:
            zeilen = [z.rstrip("\n") for z in d if not z.startswith(schluessel + "=")]
    zeilen.append(f"{schluessel}={wert}")
    os.makedirs(os.path.dirname(HELFER_RC), exist_ok=True)
    with open(HELFER_RC, "w", encoding="utf-8") as d:
        d.write("\n".join(z for z in zeilen if z) + "\n")


def helfer_rc_lies(schluessel):
    try:
        with open(HELFER_RC, encoding="utf-8", errors="replace") as d:
            for z in d:
                if z.startswith(schluessel + "="):
                    return z.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def helfer_fuer_app(kategorie, info):
    """Passenden Xfce-Helfer setzen, damit auch exo-open/xdg-open die neue App nimmt."""
    exe = os.path.basename((info.get_executable() or "").split()[0] if info.get_executable() else "")
    for hid, _n, prog in helfer(kategorie):
        if exe and exe in prog:
            helfer_rc_setze(kategorie, hid)
            return
    # kein fertiger Helfer: eigenen anlegen (so macht es auch Xfce)
    cmd = info.get_commandline() or exe
    cmd = re.sub(r"\s*%[fFuUdDnNickvm]", "", cmd).strip()
    d = os.path.expanduser("~/.local/share/xfce4/helpers")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"custom-{kategorie}.desktop"), "w", encoding="utf-8") as f:
        f.write(f"[Desktop Entry]\nNoDisplay=true\nVersion=1.0\nEncoding=UTF-8\nType=X-XFCE-Helper\n"
                f"X-XFCE-Category={kategorie}\nX-XFCE-CommandsWithParameter={cmd} \"%s\"\nIcon={exe}\n"
                f"Name={info.get_display_name()}\nX-XFCE-Commands={cmd}\n")
    helfer_rc_setze(kategorie, f"custom-{kategorie}")


def seite_apps(_f):
    from gi.repository import Gio
    s = Seite("org.xfce.settings.default-applications", "Standard-Apps", "Womit Links und Dateien sich öffnen.")
    g = s.gruppe()
    for titel, icon_name, typen, kat in ARTEN:
        if not Gio.AppInfo.get_all_for_type(typen[0]):
            continue
        knopf = Gtk.AppChooserButton(content_type=typen[0])
        knopf.set_show_dialog_item(False)
        knopf.set_show_default_item(True)
        knopf.set_valign(Gtk.Align.CENTER)

        def gewaehlt(k, typen=typen, kat=kat):
            info = k.get_app_info()
            if info is None:
                return
            for t in typen:
                try:
                    info.set_as_default_for_type(t)
                except GLib.Error:
                    pass
            if kat:
                helfer_fuer_app(kat, info)
        knopf.connect("changed", gewaehlt)
        zeile(g, titel, knopf, icon_name=icon_name)
    terminals = helfer("TerminalEmulator")
    if terminals:
        jetzt = helfer_rc_lies("TerminalEmulator")
        ids = [t[0] for t in terminals]
        liste_wahl(g, "Terminal", [(t[0], t[1]) for t in terminals], jetzt if jetzt in ids else ids[0],
                   lambda v: helfer_rc_setze("TerminalEmulator", v), icon_name="utilities-terminal")
    s.hinweis("Gilt für Doppelklick im Dateimanager und für Links aus anderen Apps.")
    s.xfce("Alle Dateitypen …", "xfce4-mime-settings")
    return s

# ================================================================ Sitzung & Start ===


SESSION = "xfce4-session"
AUTOSTART_SYS = "/etc/xdg/autostart"
AUTOSTART_DU = os.path.expanduser("~/.config/autostart")
# Technik, die laufen muss (oder woanders geregelt wird) – hier nicht zum Abschalten anbieten
TECHNIK = ("at-spi", "polkit", "xfsettingsd", "xfce4-notifyd", "xfce4-power-manager", "pulseaudio", "pipewire",
           "wireplumber", "gnome-keyring", "xdg-user-dirs", "user-dirs", "spice-vdagent", "light-locker", "xscreensaver",
           "org.gnome.", "geoclue", "im-launch", "xiccd", "nordlicht-erststart", "nordlicht-anzeige", "nordlicht-look-auto",
           "xfce4-clipman", "print-applet", "snap-userd", "gsettings-data-convert", "vboxclient", "qemu-ga")
ANZEIGE_NAMEN = {"plank.desktop": "Dock"}


def autostart_eintraege():
    """{datei: (name, icon, an, eigene)} – eigene = nur im Benutzerordner (selbst hinzugefügt)."""
    raus = {}
    for d in (AUTOSTART_SYS, AUTOSTART_DU):
        for f in sorted(glob.glob(os.path.join(d, "*.desktop"))):
            datei = os.path.basename(f)
            kf = GLib.KeyFile()
            try:
                kf.load_from_file(f, GLib.KeyFileFlags.NONE)
            except GLib.Error:
                continue

            def wert(k, vorgabe=""):
                try:
                    return kf.get_locale_string("Desktop Entry", k, None)
                except GLib.Error:
                    return vorgabe
            nur = [x for x in wert("OnlyShowIn").split(";") if x]
            nicht = [x for x in wert("NotShowIn").split(";") if x]
            if (nur and "XFCE" not in nur) or "XFCE" in nicht:
                raus.pop(datei, None)
                continue
            an = wert("Hidden").lower() != "true" and wert("X-GNOME-Autostart-enabled").lower() != "false"
            alt = raus.get(datei)
            raus[datei] = (ANZEIGE_NAMEN.get(datei) or wert("Name") or (alt[0] if alt else datei[:-8]),
                           (wert("Icon") if not wert("Icon").startswith("/") else "") or (alt[1] if alt else "")
                           or "application-x-executable", an,
                           d == AUTOSTART_DU and alt is None)
    return {k: v for k, v in raus.items() if not k.startswith(TECHNIK)}


def autostart_setze(datei, an):
    ziel = os.path.join(AUTOSTART_DU, datei)
    quelle = ziel if os.path.isfile(ziel) else os.path.join(AUTOSTART_SYS, datei)
    kf = GLib.KeyFile()
    try:
        kf.load_from_file(quelle, GLib.KeyFileFlags.KEEP_COMMENTS | GLib.KeyFileFlags.KEEP_TRANSLATIONS)
    except GLib.Error:
        return
    kf.set_string("Desktop Entry", "Hidden", "false" if an else "true")
    try:
        kf.get_string("Desktop Entry", "X-GNOME-Autostart-enabled")
        kf.set_string("Desktop Entry", "X-GNOME-Autostart-enabled", "true" if an else "false")
    except GLib.Error:
        pass
    os.makedirs(AUTOSTART_DU, exist_ok=True)
    kf.save_to_file(ziel)


class AppWahl(Gtk.Dialog):
    """Schlichte App-Auswahl mit Suche."""

    def __init__(self, eltern):
        from gi.repository import Gio
        super().__init__(title="App beim Start öffnen", transient_for=eltern, modal=True)
        self.set_default_size(420, 480)
        self.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
        self.gewaehlt = None
        box = self.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)
        such = Gtk.SearchEntry(placeholder_text="App suchen …")
        box.pack_start(such, False, False, 0)
        sw = Gtk.ScrolledWindow(vexpand=True)
        lb = nlui.liste(Gtk.SelectionMode.NONE)
        lb.set_activate_on_single_click(True)
        apps = sorted((a for a in Gio.AppInfo.get_all() if a.should_show() and a.get_filename()),
                      key=lambda a: a.get_display_name().lower())
        for a in apps:
            r = nlui.zeile(None, a.get_display_name(), "", None, groesse=24)
            r.app = a
            ic = a.get_icon()
            if ic:
                bild = Gtk.Image.new_from_gicon(ic, Gtk.IconSize.LARGE_TOOLBAR)
                bild.set_pixel_size(24)
                kind = r.get_child()
                if isinstance(kind, Gtk.Box):
                    kind.pack_start(bild, False, False, 0)
                    kind.reorder_child(bild, 0)
            lb.add(r)
        lb.set_filter_func(lambda r: such.get_text().lower() in r.app.get_display_name().lower())
        such.connect("search-changed", lambda *_: lb.invalidate_filter())
        lb.connect("row-activated", self.waehle)
        sw.add(lb)
        box.pack_start(sw, True, True, 0)
        self.show_all()

    def waehle(self, _lb, r):
        self.gewaehlt = r.app
        self.response(Gtk.ResponseType.OK)


def seite_sitzung(f):
    import shutil
    s = Seite("org.xfce.session", "Sitzung & Start", "Was beim Anmelden startet und wie du dich abmeldest.")
    s.pack_start(nlui.abschnitt("Beim Start öffnen"), False, False, 0)
    lb = nlui.liste(Gtk.SelectionMode.NONE)
    s.pack_start(lb, False, False, 0)

    def fuellen():
        for k in lb.get_children():
            lb.remove(k)
        eintraege = autostart_eintraege()
        for datei, (name, icon_name, an, _eigene) in sorted(eintraege.items(), key=lambda e: e[1][0].lower()):
            schalter(lb, name, an, lambda v, d=datei: autostart_setze(d, v), icon_name=icon_name)
        knopf = Gtk.Button(label="App hinzufügen …")
        knopf.connect("clicked", hinzufuegen)
        zeile(lb, "Weitere App beim Start öffnen", knopf, icon_name="list-add")
        lb.show_all()

    def hinzufuegen(*_):
        d = AppWahl(f if isinstance(f, Gtk.Window) else s.get_toplevel())
        if d.run() == Gtk.ResponseType.OK and d.gewaehlt:
            quelle = d.gewaehlt.get_filename()
            os.makedirs(AUTOSTART_DU, exist_ok=True)
            ziel = os.path.join(AUTOSTART_DU, os.path.basename(quelle))
            shutil.copyfile(quelle, ziel)
            autostart_setze(os.path.basename(quelle), True)
            fuellen()
        d.destroy()
    fuellen()

    g = s.gruppe("Abmelden")
    schalter(g, "Vorher nachfragen", xf_bool(SESSION, "/general/PromptOnLogout", True),
             lambda v: xf_setze(SESSION, "/general/PromptOnLogout", "bool", v), icon_name="system-log-out")
    schalter(g, "Offene Apps wiederherstellen", xf_bool(SESSION, "/general/SaveOnExit", True),
             lambda v: xf_setze(SESSION, "/general/SaveOnExit", "bool", v),
             text="Beim nächsten Anmelden geht es dort weiter, wo du warst", icon_name="document-revert")
    if shutil.which("nordlicht-sicherheit"):
        s.xfce("Bildschirmsperre & Passwort …", "nordlicht-sicherheit")
    s.xfce("Alle Optionen …", "xfce4-session-settings")
    return s

# ============================================================== Barrierefreiheit ===


A11Y = "accessibility"
ANZEIGE_CONF = os.path.expanduser("~/.config/nordlicht/anzeige.conf")


def anzeige_conf(schluessel, vorgabe):
    try:
        with open(ANZEIGE_CONF, encoding="utf-8") as d:
            for z in d:
                k, _, v = z.partition("=")
                if k.strip() == schluessel:
                    return int(v.strip().strip('"'))
    except (OSError, ValueError):
        pass
    return vorgabe


def seite_barrierefreiheit(_f):
    import shutil
    s = Seite("org.xfce.settings.accessibility", "Barrierefreiheit", "Besser sehen, leichter tippen.")
    g = s.gruppe("Sehen")
    anzeige = shutil.which("nordlicht-anzeige")
    if anzeige:   # Text- und Zeigergröße rechnet nordlicht-anzeige mit der Bildschirmskalierung zusammen
        regler(g, "Textgröße", 0, 0, 1, anzeige_conf("TEXT", 100),
               lambda v: nlui.befehl("nordlicht-anzeige", "--text", str(int(v))),
               anzeige=lambda v: f"{int(v)} %", links="klein", rechts="groß", stufen=[100, 115, 130, 150])
        regler(g, "Mauszeiger", 0, 0, 1, anzeige_conf("ZEIGER", 100),
               lambda v: nlui.befehl("nordlicht-anzeige", "--zeiger", str(int(v))),
               anzeige=lambda v: {100: "normal", 150: "groß", 200: "größer", 300: "riesig"}[int(v)],
               stufen=[100, 150, 200, 300])
    schalter(g, "Bildschirmlupe", xf_bool(WM, "/general/zoom_desktop", True),
             lambda v: xf_setze(WM, "/general/zoom_desktop", "bool", v),
             text="Alt gedrückt halten und am Mausrad drehen", icon_name="zoom-in")
    schalter(g, "Zeiger finden", xf_bool(A11Y, "/FindCursor", False),
             lambda v: xf_setze(A11Y, "/FindCursor", "bool", v),
             text="Strg kurz drücken – ein Kreis zeigt, wo er ist", icon_name="input-mouse")
    schalter(g, "Weniger Bewegung", not xf_bool("xsettings", "/Gtk/EnableAnimations", True),
             lambda v: xf_setze("xsettings", "/Gtk/EnableAnimations", "bool", not v),
             text="Keine Animationen in Fenstern und Menüs", icon_name="media-playback-pause")

    g = s.gruppe("Tastatur")
    for prop, titel, text in (
            ("/StickyKeys", "Einrasttasten", "⇧, Strg, Alt nacheinander drücken statt gleichzeitig"),
            ("/SlowKeys", "Langsame Tasten", "Eine Taste zählt erst, wenn sie kurz gehalten wird"),
            ("/BounceKeys", "Doppelte Anschläge ignorieren", "Für zitternde Finger"),
            ("/MouseKeys", "Maus mit der Tastatur", "Zeiger mit dem Ziffernblock bewegen")):
        schalter(g, titel, xf_bool(A11Y, prop, False), lambda v, p=prop: xf_setze(A11Y, p, "bool", v), text=text)

    if shutil.which("orca"):
        g = s.gruppe("Hören")
        schalter(g, "Bildschirmleser (Orca)", xf_bool(SESSION, "/general/StartAssistiveTechnologies", False),
                 lambda v: xf_setze(SESSION, "/general/StartAssistiveTechnologies", "bool", v),
                 text="Liest vor, was auf dem Bildschirm passiert – ab der nächsten Anmeldung",
                 icon_name="audio-speakers")
    s.xfce("Alle Optionen …", "xfce4-accessibility-settings")
    return s

# ================================================================= Wechselmedien ===


TVM = "thunar-volman"


def seite_wechselmedien(_f):
    s = Seite("org.xfce.volman", "Wechselmedien", "Was passiert, wenn du etwas einsteckst.")
    g = s.gruppe()
    rest = []

    def verwalten(v):
        xf_setze("thunar", "/misc-volume-management", "bool", v)
        for w in rest:
            w.set_sensitive(v)
    an = xf_bool("thunar", "/misc-volume-management", True)
    schalter(g, "Automatisch reagieren", an, verwalten, text="Aus: Laufwerke nur von Hand öffnen",
             icon_name="drive-removable-media")

    def gruppe(titel, eintraege):
        lb = s.gruppe(titel)
        rest.append(lb)
        for prop, t, text, icon_name in eintraege:
            schalter(lb, t, xf_bool(TVM, f"/{prop}/enabled", False),
                     lambda v, p=prop: xf_setze(TVM, f"/{p}/enabled", "bool", v), text=text, icon_name=icon_name)
    gruppe("USB-Sticks & Festplatten", [
        ("automount-drives", "Sofort einbinden", "", "drive-removable-media-usb"),
        ("autobrowse", "Im Dateimanager öffnen", "", "system-file-manager")])
    gruppe("CDs & DVDs", [
        ("automount-media", "Eingelegte Scheiben einbinden", "", "media-optical"),
        ("autoplay-audio-cds", "Musik-CDs abspielen", "", "media-optical-audio"),
        ("autoplay-video-cds", "Video-DVDs abspielen", "", "media-optical-video")])
    gruppe("Geräte & Programme", [
        ("autophoto", "Kamera: Fotos importieren", "", "camera-photo"),
        ("autorun", "Programme auf Medien starten", "Nur bei Medien, denen du vertraust", "dialog-warning")])
    for w in rest:
        w.set_sensitive(an)
    s.xfce("Alle Optionen …", "thunar-volman-settings")
    return s


def seite_programme(f):
    """Apps holen und entfernen (0.9.4, löst das Kontor ab) – Kacheln aus appauswahl.py."""
    import appauswahl
    s = Seite("nordlicht-apps", "Apps holen", "Geprüfte Open-Source-Apps – auf Wunsch auch Claude. "
              "Auswählen, dann „Anwenden“.")
    stapel = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vhomogeneous=False)
    wahl = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    knopf = nlui.klassen(Gtk.Button(label="Anwenden", sensitive=False), "suggested-action")

    def geaendert(an, weg):
        knopf.set_sensitive(bool(an or weg))
        knopf.set_label("Holen" if an and not weg else "Entfernen" if weg and not an else "Anwenden")
    aa = appauswahl.AppAuswahl(verwalten=True, bei_aenderung=geaendert, hoehe=340)
    wahl.pack_start(aa, True, True, 0)
    unten = Gtk.Box(spacing=8)
    if not appauswahl.speichert():
        unten.pack_start(nlui.label("⚠️ Persistenz ist aus – nach dem Neustart wären neue Apps wieder weg.",
                                    "nl-zeile-text"), True, True, 0)
    unten.pack_end(knopf, False, False, 0)
    wahl.pack_start(unten, False, False, 0)
    stapel.add_named(wahl, "wahl")

    lauf = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin_top=30)
    inst = appauswahl.Installation()
    lauf.pack_start(inst, False, False, 0)
    zurueck = Gtk.Button(label="Fertig", halign=Gtk.Align.END)
    zurueck.set_no_show_all(True)
    zurueck.connect("clicked", lambda *_: f.seite_zeigen("programme"))   # Seite neu – zeigt den neuen Stand
    lauf.pack_start(zurueck, False, False, 0)
    stapel.add_named(lauf, "lauf")

    def fertig(_ok, _text):
        zurueck.show()
        zurueck.grab_focus()

    def anwenden(*_):
        stapel.set_visible_child_name("lauf")
        inst.starten(aa.auswahl(), aa.entfernen(), fertig)
    knopf.connect("clicked", anwenden)
    s.pack_start(stapel, True, True, 0)
    return s


SEITEN = {
    "programme": seite_programme,
    "tastatur": seite_tastatur,
    "maus": seite_maus,
    "energie": seite_energie,
    "leiste": seite_leiste,
    "mitteilungen": seite_mitteilungen,
    "fenster": seite_fenster,
    "schreibtisch": seite_schreibtisch,
    "apps": seite_apps,
    "sitzung": seite_sitzung,
    "barrierefreiheit": seite_barrierefreiheit,
    "wechselmedien": seite_wechselmedien,
}

CSS = b"""
.nl-seite-titel { font-size: 16pt; font-weight: 600; }
"""

