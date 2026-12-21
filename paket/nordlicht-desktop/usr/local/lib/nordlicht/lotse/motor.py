"""Lotse – Prüf-Motor (eigener Prozess, damit das Fenster flüssig bleibt und GTK nicht stört).

  motor.py [--profil schnell|gruendlich|alles] [--gruppen basis,hardware,last,ui,zufall,interaktiv]
           [--seed N] [--runden 1-5] [--ui] [--nur KAT,KAT] [--ordner DIR] [--json-zeilen]

Ohne --profil/--gruppen: nur der Schnellcheck (basis), mit --ui zusätzlich die Oberfläche.
--seed: Startwert der Zufallstests (steht im Bericht) – derselbe Wert wiederholt denselben Ablauf.
--runden: wie heftig die Zufallstests sind (1 = sanft, 5 = viel).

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
from kern import GRUPPEN, KATEGORIEN, PROFILE, SCHWERE  # noqa: E402

FARBE = {"kritisch": "\033[1;31m", "hoch": "\033[31m", "mittel": "\033[33m", "niedrig": "\033[36m", "info": "\033[2m"}


def main(argv):
    ui, nur, ordner, zeilen = False, None, None, False
    gruppen, seed, runden = set(), None, 2
    rest = list(argv)
    while rest:
        a = rest.pop(0)
        if a == "--ui":
            ui = True
        elif a == "--profil" and rest:
            name = rest.pop(0)
            if name not in PROFILE:
                print(f"Unbekanntes Profil: {name} (schnell, gruendlich, alles)", file=sys.stderr)
                return 2
            gruppen |= set(PROFILE[name][1])
        elif a == "--gruppen" and rest:
            gruppen |= {g for g in rest.pop(0).split(",") if g in GRUPPEN}
        elif a == "--seed" and rest:
            try:
                seed = int(rest.pop(0))
            except ValueError:
                print("--seed braucht eine Zahl", file=sys.stderr)
                return 2
        elif a == "--runden" and rest:
            try:
                runden = int(rest.pop(0))
            except ValueError:
                return 2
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
    if not gruppen:
        gruppen = {"basis"}
    if ui:
        gruppen.add("ui")
    ktx = kern.Kontext(ordner, gruppen=gruppen, seed=seed, runden=runden)
    if not zeilen:
        print(f"Lotse · {ktx.geraet_text()}")
        print(f"Gruppen: {', '.join(GRUPPEN[g][0] for g in GRUPPEN if g in gruppen)}"
              + (f" · Startwert {ktx.seed}" if "zufall" in gruppen else ""), flush=True)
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
            print("      → Bildschirm-Tests: bitte Maus und Tastatur kurz nicht benutzen", flush=True)
        elif typ == "frage":
            print(f"      ? {ev['text']}", flush=True)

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
