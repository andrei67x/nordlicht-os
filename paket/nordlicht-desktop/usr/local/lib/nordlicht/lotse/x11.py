"""Lotse – kleiner X11-Helfer über libX11 (ctypes): Fensterliste, Eigenschaften, Lage, Schließen.

Nordlicht bringt weder wmctrl noch xdotool mit – libX11 ist aber immer da. Nur lesen und
höfliches Schließen (_NET_CLOSE_WINDOW); keine Tastatur- oder Mauseingaben.
"""
import ctypes
import ctypes.util
import os

_lib = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
Window = Atom = ctypes.c_ulong

_lib.XOpenDisplay.restype = ctypes.c_void_p
_lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
_lib.XDefaultRootWindow.restype = Window
_lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
_lib.XInternAtom.restype = Atom
_lib.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
_lib.XGetWindowProperty.argtypes = [ctypes.c_void_p, Window, Atom, ctypes.c_long, ctypes.c_long, ctypes.c_int,
                                    Atom, ctypes.POINTER(Atom), ctypes.POINTER(ctypes.c_int),
                                    ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
                                    ctypes.POINTER(ctypes.c_void_p)]
_lib.XFree.argtypes = [ctypes.c_void_p]
_lib.XGetSelectionOwner.restype = Window
_lib.XGetSelectionOwner.argtypes = [ctypes.c_void_p, Atom]
_lib.XTranslateCoordinates.argtypes = [ctypes.c_void_p, Window, Window, ctypes.c_int, ctypes.c_int,
                                       ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                                       ctypes.POINTER(Window)]
_lib.XSendEvent.argtypes = [ctypes.c_void_p, Window, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
_lib.XFlush.argtypes = [ctypes.c_void_p]
_lib.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
_lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
_lib.XQueryTree.argtypes = [ctypes.c_void_p, Window, ctypes.POINTER(Window), ctypes.POINTER(Window),
                            ctypes.POINTER(ctypes.POINTER(Window)), ctypes.POINTER(ctypes.c_uint)]


_lib.XQueryPointer.argtypes = [ctypes.c_void_p, Window, ctypes.POINTER(Window), ctypes.POINTER(Window),
                              ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                              ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                              ctypes.POINTER(ctypes.c_uint)]


class _XWindowAttributes(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int), ("height", ctypes.c_int),
                ("border_width", ctypes.c_int), ("depth", ctypes.c_int), ("visual", ctypes.c_void_p),
                ("root", Window), ("class_", ctypes.c_int), ("bit_gravity", ctypes.c_int),
                ("win_gravity", ctypes.c_int), ("backing_store", ctypes.c_int),
                ("backing_planes", ctypes.c_ulong), ("backing_pixel", ctypes.c_ulong),
                ("save_under", ctypes.c_int), ("colormap", ctypes.c_ulong), ("map_installed", ctypes.c_int),
                ("map_state", ctypes.c_int), ("all_event_masks", ctypes.c_long),
                ("your_event_mask", ctypes.c_long), ("do_not_propagate_mask", ctypes.c_long),
                ("override_redirect", ctypes.c_int), ("screen", ctypes.c_void_p)]


_lib.XGetWindowAttributes.argtypes = [ctypes.c_void_p, Window, ctypes.POINTER(_XWindowAttributes)]


class _XClientMessage(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", Window), ("message_type", Atom),
                ("format", ctypes.c_int), ("data", ctypes.c_long * 5)]


class _XEvent(ctypes.Union):
    _fields_ = [("xclient", _XClientMessage), ("pad", ctypes.c_long * 24)]


# Fehler (z.B. ein Fenster ist inzwischen zu) dürfen das Programm nicht beenden –
# Xlibs Standard-Behandlung würde genau das tun
_FEHLER_T = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
_ruhig = _FEHLER_T(lambda d, e: 0)
_lib.XSetErrorHandler.argtypes = [_FEHLER_T]
_lib.XSetErrorHandler(_ruhig)

XA_CARDINAL, XA_WINDOW, XA_STRING, XA_ATOM = 6, 33, 31, 4
ClientMessage = 33
SubstructureNotifyMask, SubstructureRedirectMask = 1 << 19, 1 << 20


class Anzeige:
    def __init__(self, name=None):
        self.d = _lib.XOpenDisplay((name or os.environ.get("DISPLAY", "")).encode() or None)
        if not self.d:
            raise RuntimeError("Keine Verbindung zur Anzeige (DISPLAY)")
        self.root = _lib.XDefaultRootWindow(self.d)
        self._atome = {}

    def schliessen(self):
        if self.d:
            _lib.XCloseDisplay(self.d)
            self.d = None

    def atom(self, name):
        if name not in self._atome:
            self._atome[name] = _lib.XInternAtom(self.d, name.encode(), 0)
        return self._atome[name]

    def _prop(self, fenster, name, typ=0):
        t, fmt = Atom(), ctypes.c_int()
        n, rest, daten = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        rc = _lib.XGetWindowProperty(self.d, fenster, self.atom(name), 0, 65536, 0, typ, ctypes.byref(t),
                                     ctypes.byref(fmt), ctypes.byref(n), ctypes.byref(rest), ctypes.byref(daten))
        if rc != 0 or not daten.value:
            return None, 0, 0
        try:
            if fmt.value == 32:
                werte = list(ctypes.cast(daten, ctypes.POINTER(ctypes.c_ulong))[:n.value])
            elif fmt.value == 8:
                werte = ctypes.string_at(daten, n.value)
            else:
                werte = list(ctypes.cast(daten, ctypes.POINTER(ctypes.c_ushort))[:n.value])
            return werte, fmt.value, t.value
        finally:
            _lib.XFree(daten)

    def zahlen(self, fenster, name):
        w, fmt, _ = self._prop(fenster, name)
        return w if fmt == 32 else []

    def text(self, fenster, name):
        w, fmt, _ = self._prop(fenster, name)
        return w.decode("utf-8", "replace") if fmt == 8 else ""

    # ------------------------------------------------------------------ Abfragen
    def fenster_liste(self):
        return self.zahlen(self.root, "_NET_CLIENT_LIST")

    def fenstermanager(self):
        """Name des laufenden Fenstermanagers (EWMH) oder ''."""
        w = self.zahlen(self.root, "_NET_SUPPORTING_WM_CHECK")
        if not w:
            return ""
        return self.text(w[0], "_NET_WM_NAME") or "?"

    def compositor(self):
        return _lib.XGetSelectionOwner(self.d, self.atom("_NET_WM_CM_S0")) != 0

    def arbeitsflaeche(self):
        w = self.zahlen(self.root, "_NET_WORKAREA")
        return tuple(int(v) for v in w[:4]) if len(w) >= 4 else None

    def name(self, fenster):
        return self.text(fenster, "_NET_WM_NAME") or self.text(fenster, "WM_NAME")

    def klasse(self, fenster):
        roh = self.text(fenster, "WM_CLASS")
        teile = [t for t in roh.split("\0") if t]
        return teile   # [instanz, klasse]

    def pid(self, fenster):
        w = self.zahlen(fenster, "_NET_WM_PID")
        return int(w[0]) if w else 0

    def rahmen(self, fenster):
        """(links, rechts, oben, unten) – Titelleiste/Rand des Fenstermanagers, () wenn keiner."""
        w = self.zahlen(fenster, "_NET_FRAME_EXTENTS")
        return tuple(int(v) for v in w[:4]) if len(w) >= 4 else ()

    def min_groesse(self, fenster):
        """Mindestgröße aus WM_NORMAL_HINTS (PMinSize) als (b, h) oder None."""
        w, fmt, _ = self._prop(fenster, "WM_NORMAL_HINTS")
        if fmt != 32 or not w or len(w) < 7 or not (w[0] & 16):
            return None
        return int(w[5]), int(w[6])

    def transient_fuer(self, fenster):
        """Das Hauptfenster, zu dem ein Dialog gehört (WM_TRANSIENT_FOR), sonst 0."""
        w = self.zahlen(fenster, "WM_TRANSIENT_FOR")
        return int(w[0]) if w else 0

    def hat_symbol(self, fenster):
        return bool(self.zahlen(fenster, "_NET_WM_ICON")[:2])

    def ohne_rahmen_gewuenscht(self, fenster):
        """True, wenn die App selbst keinen Rahmen will (_MOTIF_WM_HINTS, decorations = 0) – z.B. eigene
        Blätter mit ×-Knopf. Dann ist eine fehlende Titelleiste Absicht, kein Fehler."""
        w = self.zahlen(fenster, "_MOTIF_WM_HINTS")
        return len(w) >= 3 and bool(w[0] & 2) and w[2] == 0

    def typ(self, fenster):
        """'normal', 'dialog', 'dock', 'desktop', 'notification', … (EWMH-Fenstertyp, kurz)."""
        atome = self.zahlen(fenster, "_NET_WM_WINDOW_TYPE")
        for kurz in ("desktop", "dock", "notification", "dialog", "utility", "splash", "menu", "toolbar", "normal"):
            if self.atom("_NET_WM_WINDOW_TYPE_" + kurz.upper()) in atome:
                return kurz
        return "normal"

    def lage(self, fenster):
        """(x, y, breite, hoehe) des Inhalts in Bildschirmkoordinaten oder None."""
        attr = _XWindowAttributes()
        if not _lib.XGetWindowAttributes(self.d, fenster, ctypes.byref(attr)):
            return None
        x, y, kind = ctypes.c_int(), ctypes.c_int(), Window()
        _lib.XTranslateCoordinates(self.d, fenster, self.root, 0, 0, ctypes.byref(x), ctypes.byref(y),
                                   ctypes.byref(kind))
        return x.value, y.value, attr.width, attr.height

    def zeiger(self):
        """(x, y) des Mauszeigers auf dem Bildschirm."""
        w1, w2 = Window(), Window()
        x, y, wx, wy, m = ctypes.c_int(), ctypes.c_int(), ctypes.c_int(), ctypes.c_int(), ctypes.c_uint()
        _lib.XQueryPointer(self.d, self.root, ctypes.byref(w1), ctypes.byref(w2), ctypes.byref(x), ctypes.byref(y),
                           ctypes.byref(wx), ctypes.byref(wy), ctypes.byref(m))
        return x.value, y.value

    def sichtbar(self, fenster):
        attr = _XWindowAttributes()
        if not _lib.XGetWindowAttributes(self.d, fenster, ctypes.byref(attr)):
            return False
        return attr.map_state == 2   # IsViewable

    def kinder(self, fenster):
        wurzel, eltern = Window(), Window()
        liste, n = ctypes.POINTER(Window)(), ctypes.c_uint()
        if not _lib.XQueryTree(self.d, fenster, ctypes.byref(wurzel), ctypes.byref(eltern), ctypes.byref(liste),
                               ctypes.byref(n)):
            return []
        try:
            return [liste[i] for i in range(n.value)]
        finally:
            if liste:
                _lib.XFree(liste)

    def finde_klasse(self, teil):
        """Sichtbare Fenster, deren WM_CLASS `teil` enthält – auch ungemanagte (Mitteilungen, Popups).
        Liefert die Fenster mit WM_CLASS selbst (bei gemanagten: das Kind im Rahmen)."""
        treffer = []
        teil = teil.lower()
        for oben in self.kinder(self.root):
            if not self.sichtbar(oben):
                continue
            kandidaten = [oben] + self.kinder(oben)
            for w in kandidaten:
                if any(teil in k.lower() for k in self.klasse(w)):
                    treffer.append(w)
                    break
        return treffer

    # ------------------------------------------------------------------ Handeln
    def nachricht(self, fenster, typ, daten):
        """EWMH-Client-Nachricht an den Fenstermanager (wie es ein Pager/Taskleiste tut)."""
        ev = _XEvent()
        ev.xclient.type = ClientMessage
        ev.xclient.send_event = 1
        ev.xclient.window = fenster
        ev.xclient.message_type = self.atom(typ)
        ev.xclient.format = 32
        for i, d in enumerate(list(daten)[:5]):
            ev.xclient.data[i] = d
        _lib.XSendEvent(self.d, self.root, 0, SubstructureNotifyMask | SubstructureRedirectMask, ctypes.byref(ev))
        _lib.XFlush(self.d)

    def verschieben(self, fenster, x, y, b, h):
        # Schwerkraft 10 (statisch) + Flags für x, y, Breite, Höhe; Quelle 2 = Werkzeug
        self.nachricht(fenster, "_NET_MOVERESIZE_WINDOW", [10 | (0xF << 8) | (2 << 12), x, y, b, h])

    def zustand(self, fenster, aktion, *namen):
        """aktion: 0 entfernen, 1 setzen, 2 umschalten – z.B. _NET_WM_STATE_FULLSCREEN."""
        atome = [self.atom(n) for n in namen][:2] + [0, 0]
        self.nachricht(fenster, "_NET_WM_STATE", [aktion, atome[0], atome[1], 2, 0])

    def minimieren(self, fenster):
        self.nachricht(fenster, "WM_CHANGE_STATE", [3, 0, 0, 0, 0])   # IconicState

    def aktivieren(self, fenster):
        self.nachricht(fenster, "_NET_ACTIVE_WINDOW", [2, 0, 0, 0, 0])

    def schliessen_bitten(self, fenster):
        ev = _XEvent()
        ev.xclient.type = ClientMessage
        ev.xclient.send_event = 1
        ev.xclient.window = fenster
        ev.xclient.message_type = self.atom("_NET_CLOSE_WINDOW")
        ev.xclient.format = 32
        ev.xclient.data[0] = 0
        ev.xclient.data[1] = 2   # Quelle: Werkzeug/Pager
        _lib.XSendEvent(self.d, self.root, 0, SubstructureNotifyMask | SubstructureRedirectMask, ctypes.byref(ev))
        _lib.XFlush(self.d)

    def sync(self):
        _lib.XSync(self.d, 0)

