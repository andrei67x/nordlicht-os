"""Belastung – CPU-Stresstest mit Kurve, Arbeitsspeicher-Muster, Laufwerkstempo. Dauert ein paar Minuten,
die Lüfter drehen hoch. Alles läuft als normales Konto und räumt hinterher auf."""
import hashlib
import multiprocessing as mp
import os
import time
from pathlib import Path

from kern import Fund, pruefung

from .hardware import hwmon, lies, zahl

H, B = "hardware", "T2-Mac & Hardware"
CPU_SEKUNDEN = 45


# ------------------------------------------------------------------ CPU
def _arbeiter(stopp, zaehler):
    x, n = 1.0001, 0
    while not stopp.is_set():
        for _ in range(20000):
            x = (x * 1.0000001) % 1e9 + 0.5
        n += 1
        if n % 10 == 0:
            with zaehler.get_lock():
                zaehler.value += 10


def _cpu_temp():
    """Höchste plausible Prozessortemperatur (coretemp/k10temp/applesmc-CPU-Fühler)."""
    werte = [v for c, l, a, v in hwmon() if a == "temp" and 5 < v < 130
             and (c in ("coretemp", "k10temp", "zenpower", "cpu_thermal") or (c == "applesmc" and l.upper().startswith("TC")))]
    if not werte:
        werte = [v for c, l, a, v in hwmon() if a == "temp" and 5 < v < 130]
    return max(werte) if werte else None


def _takt():
    werte = [zahl(p) for p in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq")]
    werte = [w for w in werte if w]
    return sum(werte) / len(werte) / 1000 if werte else None   # MHz


def _luefter():
    werte = [v for c, l, a, v in hwmon() if a == "fan"]
    return max(werte) if werte else None


def kurve(pfad, punkte, max_takt):
    """Temperatur (rot), Takt (blau), Lüfter (grün) über die Zeit – als PNG mit cairo."""
    try:
        import cairo
    except ImportError:
        return ""
    b, h, rand = 960, 340, 56
    fl = cairo.ImageSurface(cairo.FORMAT_ARGB32, b, h)
    cr = cairo.Context(fl)
    cr.set_source_rgb(0.05, 0.11, 0.17)
    cr.paint()
    cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(12)
    t_max = max(p[0] for p in punkte) or 1
    breite, hoehe = b - 2 * rand, h - 2 * rand

    def x(t):
        return rand + t / t_max * breite

    cr.set_source_rgba(1, 1, 1, 0.12)
    cr.set_line_width(1)
    for i in range(5):
        y = rand + hoehe * i / 4
        cr.move_to(rand, y)
        cr.line_to(b - rand, y)
        cr.stroke()
    reihen = [(1, 30, 110, (0.98, 0.42, 0.44), "°C"),
              (2, 0, max_takt or max((p[2] or 0) for p in punkte) or 1, (0.35, 0.65, 0.92), "MHz"),
              (3, 0, max((p[3] or 0) for p in punkte) or 1, (0.42, 0.88, 0.62), "U/min")]
    if not any(sum(1 for p in punkte if p[i] is not None) >= 2 for i in (1, 2, 3)):
        return ""   # keine Sensoren/Taktwerte (z.B. in einer VM) – eine leere Kurve sagt nichts
    for idx, lo, hi, farbe, einheit in reihen:
        werte = [(p[0], p[idx]) for p in punkte if p[idx] is not None]
        if len(werte) < 2:
            continue
        cr.set_source_rgb(*farbe)
        cr.set_line_width(2.4)
        for i, (t, v) in enumerate(werte):
            y = rand + hoehe - (min(max(v, lo), hi) - lo) / (hi - lo) * hoehe
            (cr.move_to if i == 0 else cr.line_to)(x(t), y)
        cr.stroke()
    cr.set_source_rgba(1, 1, 1, 0.85)
    legende = [("Temperatur (30–110 °C)", reihen[0][3]), (f"Takt (bis {reihen[1][2]:.0f} MHz)", reihen[1][3]),
               (f"Lüfter (bis {reihen[2][2]:.0f} U/min)", reihen[2][3])]
    lx = rand
    for text, farbe in legende:
        cr.set_source_rgb(*farbe)
        cr.rectangle(lx, 20, 14, 4)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.85)
        cr.move_to(lx + 20, 26)
        cr.show_text(text)
        lx += 250
    cr.move_to(rand, h - 18)
    cr.show_text(f"0 s … {t_max:.0f} s Volllast auf allen Kernen")
    fl.write_to_png(str(pfad))
    return str(pfad)


@pruefung("CPU-Stresstest mit Kurve", H, gruppe="last", dauer=CPU_SEKUNDEN + 40)
def cpu_stress(ktx):
    n = os.cpu_count() or 2
    max_takt = max((zahl(p) or 0 for p in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/cpuinfo_max_freq")),
                   default=0) / 1000
    start_temp, start_fan = _cpu_temp(), _luefter()
    ctx = mp.get_context("fork")   # Arbeiter erben einfach den Speicher – kein Neuladen der Module
    stopp, zaehler = ctx.Event(), ctx.Value("q", 0)
    arbeiter = [ctx.Process(target=_arbeiter, args=(stopp, zaehler), daemon=True) for _ in range(n)]
    punkte, raten = [], []
    t0 = time.monotonic()
    for a in arbeiter:
        a.start()
    try:
        letzter = 0
        while time.monotonic() - t0 < CPU_SEKUNDEN:
            if not ktx.schlafen(1.0):
                return
            jetzt = zaehler.value
            raten.append(jetzt - letzter)
            letzter = jetzt
            punkte.append((time.monotonic() - t0, _cpu_temp(), _takt(), _luefter()))
    finally:
        stopp.set()
        for a in arbeiter:
            a.join(timeout=3)
            if a.is_alive():
                a.terminate()
    nach = []
    for _ in range(10):   # Abkühlen beobachten
        time.sleep(1)
        nach.append(_cpu_temp())
    temps = [p[1] for p in punkte if p[1] is not None]
    takte = [p[2] for p in punkte if p[2]]
    fans = [p[3] for p in punkte if p[3] is not None]
    bild = kurve(ktx.bilder / "cpu-last.png", punkte, max_takt)
    beleg = [f"{n} Threads, {CPU_SEKUNDEN} s Volllast"]
    if temps:
        beleg.append(f"Temperatur: {start_temp or temps[0]:.0f} → max {max(temps):.0f} °C, 10 s danach "
                     f"{(nach[-1] or 0):.0f} °C")
    if takte:
        beleg.append(f"Takt: Anfang {sum(takte[:5]) / len(takte[:5]):.0f} MHz, Ende {sum(takte[-5:]) / len(takte[-5:]):.0f} MHz"
                     + (f" (max {max_takt:.0f})" if max_takt else ""))
    if fans:
        beleg.append(f"Lüfter: {start_fan or fans[0]} → max {max(fans)} U/min")
    if len(raten) >= 10 and sum(raten[1:6]):
        anfang, ende = sum(raten[1:6]) / 5, sum(raten[-5:]) / 5
        abfall = 1 - ende / anfang if anfang else 0
        beleg.append(f"Rechenleistung: Ende {100 - abfall * 100:.0f} % vom Anfang")
    else:
        abfall = 0
    beleg = "\n".join(beleg)
    if temps and max(temps) >= 100:
        yield Fund("hoch", f"Überhitzung unter Last ({max(temps):.0f} °C)",
                   "Der Prozessor erreicht seine Notgrenze – Lüfter, Staub oder Wärmeleitpaste prüfen.",
                   beleg=beleg, bild=bild, bereich=B)
    elif temps and max(temps) >= 95:
        yield Fund("mittel", f"Sehr warm unter Last ({max(temps):.0f} °C)", beleg=beleg, bild=bild, bereich=B)
    if fans and temps and max(temps) - (start_temp or temps[0]) > 15 and max(fans) - (start_fan or fans[0]) < 400:
        yield Fund("mittel", "Lüfter reagieren nicht auf Last",
                   "Die Temperatur stieg deutlich, die Lüfter blieben fast gleich – auf Macs fehlt dann oft die "
                   "Lüfterregelung (applesmc/mbpfan).", beleg=beleg, bild=bild, tipp="Paket mbpfan installieren.",
                   bereich=B)
    if abfall > 0.35 or (takte and max_takt and sum(takte[-5:]) / len(takte[-5:]) < 0.5 * max_takt):
        yield Fund("mittel", "Prozessor drosselt stark unter Last",
                   "Nach kurzer Zeit sinkt die Leistung deutlich – meist wegen Hitze oder Stromgrenze.",
                   beleg=beleg, bild=bild, bereich=B)
    yield Fund("info", "CPU-Stresstest: Verlauf", beleg=beleg, bild=bild, bereich=B)


# ------------------------------------------------------------------ RAM
@pruefung("Arbeitsspeicher-Muster", H, gruppe="last", dauer=150)
def ram_muster(ktx):
    frei = 0
    for z in lies("/proc/meminfo").splitlines():
        if z.startswith("MemAvailable:"):
            frei = int(z.split()[1]) * 1024
    stueck = 64 * 2**20
    menge = min(1024 * 2**20, int(frei * 0.25)) // stueck * stueck
    if menge < stueck:
        yield Fund("info", "Arbeitsspeicher-Test übersprungen", "Zu wenig freier Speicher für einen sinnvollen Test.",
                   beleg=f"verfügbar: {frei / 2**20:.0f} MiB", bereich=B)
        return
    zufall = ktx.zufall_fuer("ram").randbytes(stueck)
    soll_zufall = hashlib.blake2b(zufall).digest()
    bloecke = [bytearray(stueck) for _ in range(menge // stueck)]
    fehler, t0 = [], time.monotonic()
    try:
        for muster in (b"\x00", b"\xff", b"\x55", b"\xaa"):
            for i, blk in enumerate(bloecke):
                blk[:] = muster * stueck
            for i, blk in enumerate(bloecke):
                if blk.count(muster) != stueck:
                    fehler.append(f"Block {i}: Muster {muster.hex()} falsch")
            if ktx.abgebrochen():
                return
        for i, blk in enumerate(bloecke):
            blk[:] = zufall
        for i, blk in enumerate(bloecke):
            if hashlib.blake2b(blk).digest() != soll_zufall:
                fehler.append(f"Block {i}: Zufallsmuster falsch")
    finally:
        del bloecke
    dauer = time.monotonic() - t0
    beleg = f"{menge // 2**20} MiB in {menge // stueck} Blöcken, 5 Muster, {dauer:.0f} s"
    if fehler:
        yield Fund("kritisch", "Arbeitsspeicher liefert falsche Daten",
                   "Gespeicherte Werte kamen verändert zurück – das führt zu Abstürzen und kaputten Dateien.",
                   beleg=beleg + "\n" + "\n".join(fehler[:10]),
                   tipp="Gründlich mit memtest86+ beim Start prüfen.", bereich=B)
    else:
        yield Fund("info", f"Arbeitsspeicher-Test bestanden ({menge // 2**20} MiB)",
                   "Ein schneller Mustertest – ersetzt keinen stundenlangen memtest86+.", beleg=beleg, bereich=B)


# ------------------------------------------------------------------ Laufwerk
@pruefung("Laufwerkstempo", H, gruppe="last", dauer=150)
def laufwerk_tempo(ktx):
    ziel = ktx.home / ".cache"
    ziel.mkdir(parents=True, exist_ok=True)
    st = os.statvfs(ziel)
    frei = st.f_bavail * st.f_frsize
    if frei < 1.5 * 2**30:
        yield Fund("info", "Laufwerkstempo übersprungen", "Weniger als 1,5 GiB frei.", bereich=B)
        return
    groesse = 512 * 2**20 if frei > 4 * 2**30 else 256 * 2**20
    block = ktx.zufall_fuer("laufwerk").randbytes(4 * 2**20)
    datei = ziel / f"nordlicht-lotse-tempo-{os.getpid()}.tmp"
    try:
        t0 = time.monotonic()
        fd = os.open(datei, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            for _ in range(groesse // len(block)):
                os.write(fd, block)
                if ktx.abgebrochen():
                    return
            os.fsync(fd)
        finally:
            os.close(fd)
        schreiben = groesse / (time.monotonic() - t0) / 2**20
        fd = os.open(datei, os.O_RDONLY)
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)   # nicht aus dem Zwischenspeicher lesen
            t0 = time.monotonic()
            while os.read(fd, 4 * 2**20):
                pass
            lesen = groesse / (time.monotonic() - t0) / 2**20
        finally:
            os.close(fd)
    finally:
        try:
            datei.unlink()
        except OSError:
            pass
    quelle = ktx.text("findmnt", "-no", "SOURCE", "-T", str(ziel)) or "?"
    beleg = f"{groesse // 2**20} MiB auf {quelle}: schreiben {schreiben:.0f} MB/s, lesen {lesen:.0f} MB/s"
    stick = ktx.live
    if not stick and not ktx.vm and (schreiben < 40 or lesen < 80):
        yield Fund("mittel", f"Laufwerk ist langsam ({schreiben:.0f}/{lesen:.0f} MB/s)",
                   "Für eine eingebaute SSD deutlich zu wenig – Apps und Updates brauchen dann lange.",
                   beleg=beleg, bereich=B)
    elif stick and schreiben < 10:
        yield Fund("niedrig", f"USB-Stick schreibt nur {schreiben:.0f} MB/s",
                   "Updates und Persistenz fühlen sich zäh an. Ein schnellerer Stick (USB 3, „Extreme“/„Pro“) hilft.",
                   beleg=beleg, bereich=B)
    yield Fund("info", f"Laufwerk: schreiben {schreiben:.0f} MB/s, lesen {lesen:.0f} MB/s", beleg=beleg, bereich=B)
