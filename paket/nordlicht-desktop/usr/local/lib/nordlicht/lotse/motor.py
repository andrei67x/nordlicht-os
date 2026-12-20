"""Lotse – Prüf-Motor (eigener Prozess, damit das Fenster flüssig bleibt und GTK nicht stört).

  motor.py [--ui] [--nur KAT,KAT] [--ordner DIR] [--json-zeilen]

--json-zeilen: jedes Ereignis als eine JSON-Zeile auf stdout (so liest das Fenster mit),
sonst lesbare Ausgabe fürs Terminal.
"""
import datetime
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bericht  # noqa: E402
import kern  # noqa: E402
import pruefungen  # noqa: E402,F401 – meldet alle Prüfungen an
from kern import KATEGORIEN, SCHWERE  # noqa: E402

FARBE = {"kritisch": "\033[1;31m", "hoch": "\033[31m", "mittel": "\033[33m", "niedrig": "\033[36m", "info": "\033[2m"}


def main(argv):
    ui, nur, ordner, zeilen = False, None, None, False
    rest = list(argv)
    while rest:
        a = rest.pop(0)
        if a == "--ui":
            ui = True
        elif a == "--nur" and rest:
            nur = {k for k in rest.pop(0).split(",") if k in KATEGORIEN}
        elif a == "--ordner" and rest:
            ordner = Path(rest.pop(0))
        elif a == "--json-zeilen":
            zeilen = True
        elif a in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            print(f"Unbekannte Option: {a}", file=sys.stderr)
            return 2
    jetzt = datetime.datetime.now()
    if ordner is None:
        ordner = Path.home() / "Lotse-Berichte" / f"{jetzt:%Y-%m-%d_%H-%M-%S}"
    ordner.mkdir(parents=True, exist_ok=True)
    ktx = kern.Kontext(ordner, ui=ui)
    farbig = sys.stdout.isatty()

    def ereignis(ev):
        if zeilen:
            print(json.dumps(ev, ensure_ascii=False), flush=True)
            return
        typ = ev.get("typ")
        if typ == "start":
            print(f"[{ev['nr']:>2}/{ev['von']}] {ev['name']} …", flush=True)
        elif typ == "fund":
            f = FARBE.get(ev["schwere"], "") if farbig else ""
            print(f"      {f}{SCHWERE[ev['schwere']][1]:<8}{chr(27) + '[0m' if farbig else ''} {ev['titel']}",
                  flush=True)
        elif typ == "ui_start":
            print("      → Oberflächen-Test: bitte Maus und Tastatur kurz nicht benutzen", flush=True)

    t0 = time.monotonic()
    funde, protokoll = kern.ausfuehren(ktx, ereignis, nur)
    abgebrochen = ktx.abgebrochen()
    seite = bericht.schreiben(ktx, funde, protokoll, jetzt, time.monotonic() - t0, abgebrochen)
    zahlen, _ = bericht.zaehlen(funde)
    if zeilen:
        ereignis({"typ": "fertig", "ordner": str(ordner), "html": str(seite), "zahlen": zahlen,
                  "abgebrochen": abgebrochen})
    else:
        print()
        print("Ergebnis: " + (", ".join(f"{SCHWERE[s][1]} {n}" for s, n in zahlen.items() if n) or "keine Funde ✓"))
        print(f"Bericht:  {seite}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
