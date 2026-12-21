"""Alle Prüfungen des Lotsen. Die Reihenfolge im Lauf ergibt sich aus der Gruppe (kern.GRUPPEN);
innerhalb einer Gruppe gilt die Reihenfolge hier."""
from . import sicherheit, fehler, zuverlaessigkeit, konsistenz, ux, logik, oberflaeche  # noqa: F401
from . import hardware, last, zufall, interaktiv  # noqa: F401
