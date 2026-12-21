"""Lotse – Bericht schreiben: funde.json, bericht.md und bericht.html (alles lokal im Bericht-Ordner)."""
import datetime
import html
import json
import os
from pathlib import Path

from kern import GRUPPEN, KATEGORIEN, SCHWERE

FARBE = {"kritisch": "#e5484d", "hoch": "#f07a2a", "mittel": "#e8b528", "niedrig": "#5aa6ea", "info": "#8b95a5"}


def zaehlen(funde):
    je_schwere = {s: 0 for s in SCHWERE}
    je_kat = {k: {s: 0 for s in SCHWERE} for k in KATEGORIEN}
    for f in funde:
        je_schwere[f.schwere] += 1
        je_kat[f.kategorie][f.schwere] += 1
    return je_schwere, je_kat


def ampel(zahlen):
    """grün/gelb/rot je Kategorie."""
    if zahlen["kritisch"] or zahlen["hoch"]:
        return "rot"
    if zahlen["mittel"]:
        return "gelb"
    return "gruen"


def kurz(text, n=1200):
    text = (text or "").strip()
    return text if len(text) <= n else text[:n] + " …"


def schreiben(ktx, funde, protokoll, gestartet, dauer, abgebrochen=False):
    ordner = ktx.ordner
    je_schwere, je_kat = zaehlen(funde)
    kopf = {
        "nordlicht": ktx.version or ktx.release.get("VERSION", "?"),
        "iso": ktx.release.get("ISO_VERSION", ""),
        "live": ktx.live, "persistenz": ktx.persistenz, "vm": ktx.vm or "",
        "look": ktx.look_eff, "modus": ktx.modus, "ui_test": ktx.ui,
        "gestartet": gestartet.isoformat(timespec="seconds"), "dauer_s": round(dauer, 1),
        "abgebrochen": abgebrochen,
        "gruppen": [g for g in GRUPPEN if g in ktx.gruppen],
        "seed": ktx.seed if "zufall" in ktx.gruppen else None, "runden": ktx.runden,
        "geraet": {k: v for k, v in ktx.geraet.items() if k != "pci"},
    }
    (ordner / "funde.json").write_text(json.dumps(
        {"kopf": kopf, "zahlen": je_schwere, "funde": [f.als_dict() for f in funde], "pruefungen": protokoll},
        ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------ Markdown
    md = [f"# Lotse-Bericht – {gestartet:%d.%m.%Y %H:%M}", ""]
    md.append(f"Nordlicht {kopf['nordlicht']}" + (f" (ISO {kopf['iso']})" if kopf["iso"] else "")
              + f" · {'Live' + (' mit Persistenz' if ktx.persistenz else ' ohne Persistenz') if ktx.live else 'installiert'}"
              + (f" · VM: {ktx.vm}" if ktx.vm else "") + f" · Look {ktx.look_eff} ({ktx.modus})"
              + f" · {len(protokoll)} Prüfungen in {kopf['dauer_s']} s"
              + (" · **abgebrochen**" if abgebrochen else ""))
    md.append("")
    md.append(f"Gerät: {ktx.geraet_text()} · Kernel {ktx.geraet['kernel']}")
    md.append("")
    md.append("Gruppen: " + ", ".join(GRUPPEN[g][0] for g in GRUPPEN if g in ktx.gruppen)
              + (f" · Zufalls-Startwert **{ktx.seed}** (Runden {ktx.runden}) – wiederholen mit "
                 f"`nordlicht-lotse --cli --gruppen zufall --seed {ktx.seed}`" if "zufall" in ktx.gruppen else ""))
    md += ["", "| Schwere | Anzahl |", "|---|---|"]
    md += [f"| {SCHWERE[s][1]} | {n} |" for s, n in je_schwere.items()]
    for kat, (kname, _) in KATEGORIEN.items():
        liste = [f for f in funde if f.kategorie == kat]
        md += ["", f"## {kname} ({len(liste)})", ""]
        if not liste:
            md.append("Nichts gefunden. ✓")
        for f in liste:
            md.append(f"### [{SCHWERE[f.schwere][1]}] {f.titel}")
            if f.text:
                md += ["", f.text]
            if f.beleg:
                md += ["", "```", kurz(f.beleg), "```"]
            if f.tipp:
                md += ["", f"**Tipp:** {f.tipp}"]
            if f.bild:
                md += ["", f"![Bildschirmfoto]({os.path.relpath(f.bild, ordner)})"]
            md.append("")
    md += ["", "## Prüfungen", "", "| Prüfung | Gruppe | Kategorie | Ergebnis | Dauer |", "|---|---|---|---|---|"]
    md += [f"| {p['name']} | {GRUPPEN[p.get('gruppe', 'basis')][0]} | {KATEGORIEN[p['kategorie']][0]} | "
           f"{p['status']} ({p['funde']}) | {p['dauer']} s |" for p in protokoll]
    (ordner / "bericht.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # ------------------------------------------------------------ HTML
    e = html.escape
    karten = []
    for kat, (kname, _) in KATEGORIEN.items():
        a = ampel(je_kat[kat])
        n = sum(je_kat[kat].values())
        karten.append(f'<div class="kat {a}"><b>{e(kname)}</b><span>{n or "✓"}</span></div>')
    abschnitte = []
    for kat, (kname, _) in KATEGORIEN.items():
        liste = [f for f in funde if f.kategorie == kat]
        if not liste:
            continue
        teile = [f"<h2>{e(kname)} <small>{len(liste)}</small></h2>"]
        for f in liste:
            teile.append(f'<details class="fund"{" open" if SCHWERE[f.schwere][0] <= 1 else ""}>'
                         f'<summary><span class="pille" style="background:{FARBE[f.schwere]}">'
                         f'{e(SCHWERE[f.schwere][1])}</span> {e(f.titel)}</summary>')
            if f.text:
                teile.append(f"<p>{e(f.text)}</p>")
            if f.beleg:
                teile.append(f"<pre>{e(kurz(f.beleg))}</pre>")
            if f.tipp:
                teile.append(f'<p class="tipp"><b>Tipp:</b> {e(f.tipp)}</p>')
            if f.bild:
                rel = e(os.path.relpath(f.bild, ordner))
                teile.append(f'<a href="{rel}"><img src="{rel}" alt="Bildschirmfoto"></a>')
            teile.append(f'<p class="klein">Prüfung: {e(f.pruefung)} · ID {f.id}</p></details>')
        abschnitte.append("\n".join(teile))
    zeilen = "".join(f"<tr><td>{e(p['name'])}</td><td>{e(GRUPPEN[p.get('gruppe', 'basis')][0])}</td>"
                     f"<td>{e(KATEGORIEN[p['kategorie']][0])}</td>"
                     f"<td>{e(p['status'])}</td><td>{p['funde']}</td><td>{p['dauer']} s</td></tr>"
                     for p in protokoll)
    zusammen = " · ".join(f'<span class="pille" style="background:{FARBE[s]}">{SCHWERE[s][1]} {n}</span>'
                          for s, n in je_schwere.items() if n)
    infozeile = md[2]
    geraetzeile = md[4]
    gruppenzeile = md[6].replace("**", "").replace("`", "")
    seite = f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><title>Lotse-Bericht {gestartet:%d.%m.%Y %H:%M}</title>
<style>
body{{font-family:Inter,system-ui,sans-serif;background:#0d1b2a;color:#e8eef4;margin:0;padding:32px;line-height:1.45}}
main{{max-width:980px;margin:auto}} h1{{font-family:"Space Grotesk",Inter,sans-serif;margin:0 0 4px}}
.info{{opacity:.7;font-size:14px}} h2{{margin-top:34px;border-bottom:1px solid #ffffff22;padding-bottom:6px}}
h2 small{{opacity:.55;font-size:14px}}
.kats{{display:grid;grid-template-columns:repeat(7,1fr);gap:10px;margin:22px 0}}
.kat{{border-radius:14px;padding:12px;background:#ffffff0d;display:flex;flex-direction:column;gap:4px}}
.kat span{{font-size:22px;font-weight:700}} .kat.rot{{box-shadow:inset 0 0 0 2px #e5484d}}
.kat.gelb{{box-shadow:inset 0 0 0 2px #e8b528}} .kat.gruen{{box-shadow:inset 0 0 0 2px #2fb57c}}
.fund{{background:#ffffff0b;border-radius:14px;padding:10px 14px;margin:8px 0}}
summary{{cursor:pointer;font-weight:600}} .pille{{border-radius:99px;padding:1px 9px;font-size:12px;
font-weight:700;color:#0d1b2a}} pre{{background:#00000055;padding:10px;border-radius:10px;overflow:auto;
font-size:12px;white-space:pre-wrap}} img{{max-width:100%;border-radius:10px;margin-top:6px}}
.tipp{{color:#9fd3a8}} .klein{{opacity:.5;font-size:12px}} table{{border-collapse:collapse;width:100%;font-size:13px}}
td{{padding:4px 8px;border-bottom:1px solid #ffffff14}}
</style></head><body><main>
<h1>🧭 Lotse-Bericht</h1><p class="info">{e(infozeile)}<br>{e(geraetzeile)}<br>{e(gruppenzeile)}</p>
<p>{zusammen or "Keine Funde – alles im grünen Bereich. ✓"}</p>
<div class="kats">{"".join(karten)}</div>
{"".join(abschnitte)}
<h2>Prüfungen</h2><table>{zeilen}</table>
<p class="klein">Erstellt am {datetime.datetime.now():%d.%m.%Y %H:%M} von nordlicht-lotse. Der Bericht bleibt auf
diesem Gerät – gemeldet wird nur, was du einzeln über „Melden …“ freigibst.</p>
</main></body></html>
"""
    (ordner / "bericht.html").write_text(seite, encoding="utf-8")
    return ordner / "bericht.html"


def laden(ordner):
    """funde.json eines früheren Laufs (für das Fenster)."""
    try:
        return json.loads((Path(ordner) / "funde.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
