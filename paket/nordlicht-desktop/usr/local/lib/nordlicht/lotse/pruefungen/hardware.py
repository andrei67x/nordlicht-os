"""Hardware (automatisch) – liest Sensoren, /sys und Protokolle. Schnell, ändert nichts, braucht kein root."""
import os
import re
from pathlib import Path

from kern import Fund, pruefung

H = "hardware"
B = "T2-Mac & Hardware"


def lies(p, standard=""):
    try:
        return Path(p).read_text(errors="replace").strip()
    except OSError:
        return standard


def zahl(p):
    try:
        return int(lies(p))
    except ValueError:
        return None


def hwmon():
    """[(chip, label, art, wert)] – art: temp (°C), fan (U/min)."""
    werte = []
    for h in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        # Ältere Treiber (z.B. applesmc mit hwmon_device_register) legen Name und Messwerte nicht im
        # hwmon-Ordner ab, sondern beim Gerät darunter – sonst sähe der Lotse den Mac-Sensorchip nie
        d = h
        if not any(h.glob("*_input")) and (h / "device").is_dir() and any((h / "device").glob("*_input")):
            d = h / "device"
        chip = lies(h / "name") or lies(d / "name") or h.name
        for f in sorted(d.glob("temp*_input")) + sorted(d.glob("fan*_input")):
            v = zahl(f)
            if v is None:
                continue
            basis = f.name.rsplit("_", 1)[0]
            label = lies(d / f"{basis}_label") or basis
            if f.name.startswith("temp"):
                werte.append((chip, label, "temp", v / 1000))
            else:
                werte.append((chip, label, "fan", v))
    return werte


def journal_kernel(ktx, muster):
    rc, aus = ktx.lauf("journalctl", "-k", "-b", "--no-pager", "-q", "-o", "cat", "--grep", muster, timeout=20)
    return [z for z in aus.splitlines() if z.strip()] if rc == 0 else []


@pruefung("Temperaturen & Lüfter", H, gruppe="hardware")
def sensoren(ktx):
    werte = hwmon()
    temps = [(c, l, v) for c, l, a, v in werte if a == "temp" and 5 < v < 130]
    luefter = [(c, l, v) for c, l, a, v in werte if a == "fan"]
    if not werte:
        if not ktx.vm:
            yield Fund("niedrig", "Keine Temperatur- oder Lüftersensoren lesbar",
                       "Ohne Sensoren kann das System Überhitzung nicht erkennen und die Lüfter nicht regeln.",
                       tipp="Auf Macs: Modul applesmc laden (sudo modprobe applesmc).", bereich=B)
        return
    if ktx.geraet["mac"] and not any(c == "applesmc" for c, *_ in werte) and not Path("/sys/module/applesmc").exists():
        yield Fund("mittel", "Mac-Sensorchip (applesmc) fehlt",
                   "Ohne ihn sieht Linux die Lüfter nicht – auf Macs laufen sie dann oft auf Dauerstufe oder "
                   "zu langsam.", beleg="Gefundene Chips: " + ", ".join(sorted({c for c, *_ in werte})),
                   tipp="sudo modprobe applesmc", bereich=B)
    heiss = [f"{c}/{l}: {v:.0f} °C" for c, l, v in temps if v >= 90]
    if heiss:
        yield Fund("hoch", "Sehr hohe Temperatur im Ruhezustand",
                   "Über 90 °C ohne Last – Lüfter, Wärmeleitpaste oder ein hängender Prozess.",
                   beleg="\n".join(heiss), bereich=B)
    max_t = max((v for *_, v in temps), default=0)
    if luefter and max_t > 70 and all(v < 300 for *_, v in luefter):
        yield Fund("mittel", "Lüfter stehen, obwohl es warm ist",
                   f"Höchste Temperatur {max_t:.0f} °C, alle Lüfter unter 300 U/min.",
                   beleg="\n".join(f"{c}/{l}: {v} U/min" for c, l, v in luefter), bereich=B)
    if temps:
        kurz = sorted(temps, key=lambda t: -t[2])[:6]
        yield Fund("info", f"Temperaturen: bis {max_t:.0f} °C" + (f", Lüfter {', '.join(str(v) for *_, v in luefter)} U/min"
                                                                  if luefter else ""),
                   beleg="\n".join(f"{c}/{l}: {v:.0f} °C" for c, l, v in kurz), bereich=B)


@pruefung("Akku", H, gruppe="hardware")
def akku(ktx):
    akkus = [d for d in Path("/sys/class/power_supply").glob("*") if lies(d / "type") == "Battery"]
    netz = [d for d in Path("/sys/class/power_supply").glob("*") if lies(d / "type") == "Mains"]
    if not akkus:
        if ktx.geraet["mac"] and "book" in ktx.geraet["modell"].lower():
            yield Fund("hoch", "Akku wird nicht erkannt", "Auf einem MacBook sollte ein Akku zu sehen sein.", bereich=B)
        return
    for d in akkus:
        voll = zahl(d / "energy_full") or zahl(d / "charge_full")
        design = zahl(d / "energy_full_design") or zahl(d / "charge_full_design")
        zyklen = zahl(d / "cycle_count")
        status = lies(d / "status")
        stand = zahl(d / "capacity")
        beleg = [f"Status: {status}, Ladung {stand} %", f"Ladezyklen: {zyklen if zyklen is not None else '?'}"]
        gesund = None
        if voll and design:
            gesund = voll / design * 100
            beleg.append(f"Kapazität: {gesund:.0f} % der ursprünglichen")
        if gesund is not None and gesund < 60:
            yield Fund("mittel", f"Akku ist verbraucht ({gesund:.0f} %)",
                       "Unter 60 % der ursprünglichen Kapazität – die Laufzeit ist deutlich kürzer.",
                       beleg="\n".join(beleg), tipp="Akkutausch erwägen.", bereich=B)
        elif gesund is not None and gesund < 80:
            yield Fund("niedrig", f"Akku hat nachgelassen ({gesund:.0f} %)", beleg="\n".join(beleg), bereich=B)
        am_netz = any(lies(n / "online") == "1" for n in netz)
        if am_netz and status == "Discharging":
            yield Fund("mittel", "Netzteil steckt, aber der Akku entlädt sich",
                       "Netzteil zu schwach, Kabel defekt oder Laden wird verhindert.", beleg="\n".join(beleg),
                       bereich=B)
        else:
            yield Fund("info", f"Akku: {stand} %, {status}" + (f", {gesund:.0f} % Kapazität" if gesund else "")
                       + (f", {zyklen} Zyklen" if zyklen else ""), beleg="\n".join(beleg), bereich=B)


@pruefung("Laufwerk & Dateisystem", H, gruppe="hardware")
def laufwerk(ktx):
    rc, aus = ktx.lauf("lsblk", "-dno", "NAME,MODEL,ROTA,SIZE,TRAN")
    platten = [z for z in aus.splitlines() if z and not z.startswith(("loop", "zram", "sr"))]
    fehler = journal_kernel(ktx, r"I/O error|EXT4-fs error|Buffer I/O error|blk_update_request|"
                                 r"nvme.*(timeout|reset)|ata\d.*(failed command|exception)|critical medium error")
    if fehler:
        yield Fund("hoch", f"{len(fehler)} Lese-/Schreibfehler des Laufwerks seit dem Start",
                   "Das Laufwerk (oder der USB-Stick) meldet Fehler – Datenverlust droht. Wichtiges sichern!",
                   beleg="\n".join(fehler[-12:]), tipp="Daten sichern; Stick/SSD prüfen oder tauschen.", bereich=B)
    rc, mounts = ktx.lauf("findmnt", "-rno", "TARGET,OPTIONS", "-t", "ext4,btrfs,xfs,vfat")
    ro = [z.split()[0] for z in mounts.splitlines() if re.search(r"(^|,)ro(,|$)", z.split()[1] if len(z.split()) > 1 else "")
          and z.split()[0] in ("/", "/home", "/boot", "/run/live/persistence")]
    if ro:
        yield Fund("kritisch", "Dateisystem nur noch lesbar",
                   "Linux hat es nach Fehlern schreibgeschützt eingehängt – Speichern schlägt fehl.",
                   beleg="\n".join(ro), bereich=B)
    if platten:
        yield Fund("info", "Laufwerke: " + "; ".join(" ".join(z.split()[1:]) or z for z in platten[:3]),
                   beleg=aus, bereich=B)


@pruefung("Arbeitsspeicher & Prozessor", H, gruppe="hardware")
def speicher_cpu(ktx):
    mce = journal_kernel(ktx, r"Machine check|Hardware Error|mce:|EDAC")
    # Startmeldungen sind keine Fehler: „EDAC MC: Ver: 3.0.0“, Treiber geladen, Thermik eingeschaltet
    mce = [z for z in mce if not re.search(r"EDAC MC: Ver:|EDAC \S+: (Giving out device|.*registered)|"
                                           r"Thermal monitoring enabled|Machine check injector|mce: Using \d+ MCE banks",
                                           z)]
    if mce:
        yield Fund("hoch", "Der Prozessor meldet Hardware-Fehler (MCE)",
                   "Kann auf Überhitzung, defekten RAM oder Spannungsprobleme hindeuten.", beleg="\n".join(mce[-8:]),
                   tipp="Belastungstest laufen lassen (Gruppe „Belastung“).", bereich=B)
    gov = sorted({lies(p) for p in Path("/sys/devices/system/cpu").glob("cpu*/cpufreq/scaling_governor")})
    treiber = lies("/sys/devices/system/cpu/cpu0/cpufreq/scaling_driver")
    if not gov and not ktx.vm:
        yield Fund("niedrig", "Keine Taktsteuerung des Prozessors",
                   "Ohne cpufreq läuft die CPU nicht sparsam – mehr Wärme, kürzere Akkulaufzeit.", bereich=B)
    elif "performance" in gov and ktx.geraet["mac"] and "book" in ktx.geraet["modell"].lower():
        yield Fund("niedrig", "CPU dauerhaft auf Höchstleistung",
                   "Der Regler „performance“ hält den Takt oben – kostet Akku.",
                   beleg=f"Treiber {treiber}, Regler {', '.join(gov)}", bereich=B)
    g = ktx.geraet
    yield Fund("info", f"{g['cpu'] or 'CPU'} · {g['kerne']} Threads · {g['ram_gb']} GB RAM",
               beleg=f"Taktsteuerung: {treiber or '–'} ({', '.join(gov) or '–'})", bereich=B)


@pruefung("Grafik", H, gruppe="hardware")
def grafik(ktx):
    karten = []
    for d in sorted(Path("/sys/class/drm").glob("card[0-9]")):
        treiber = Path(d / "device/driver").resolve().name if (d / "device/driver").exists() else "?"
        karten.append(treiber)
    log = ""
    for f in (ktx.home / ".local/share/xorg/Xorg.0.log", Path("/var/log/Xorg.0.log")):
        log = lies(f)
        if log:
            break
    software = bool(re.search(r"llvmpipe|softpipe|swrast", log)) and not re.search(r"glamor initialized", log)
    if not karten and not ktx.vm:
        yield Fund("hoch", "Kein Grafiktreiber geladen",
                   "Das Bild läuft über einen Notfall-Treiber – langsam, keine Helligkeitsregelung, kein Zweitbildschirm.",
                   bereich=B)
    elif software and not ktx.vm:
        yield Fund("mittel", "Grafik ohne Beschleunigung",
                   "Der Desktop wird von der CPU gezeichnet (llvmpipe) – ruckelt und kostet Akku.",
                   beleg=f"Treiber: {', '.join(karten)}", bereich=B)
    if ktx.geraet["t2"] and "amdgpu" not in karten and any(v == "1002" for v, _, k in ktx.geraet["pci"].values()
                                                          if k.startswith("03")):
        yield Fund("mittel", "AMD-Grafik ohne amdgpu-Treiber",
                   "Der MacBook Pro hat eine AMD-Grafikkarte, sie wird aber nicht genutzt.", beleg=", ".join(karten),
                   bereich=B)
    if karten:
        yield Fund("info", "Grafik: " + ", ".join(dict.fromkeys(karten)), bereich=B)


@pruefung("WLAN & Bluetooth", H, gruppe="hardware")
def funk(ktx):
    wlan = [d.name for d in Path("/sys/class/net").glob("*") if (d / "wireless").exists() or (d / "phy80211").exists()]
    if not wlan and not ktx.vm:
        hat_chip = any(k.startswith("0280") for _, _, k in ktx.geraet["pci"].values())
        yield Fund("hoch" if hat_chip or ktx.geraet["mac"] else "info", "Kein WLAN-Gerät",
                   "Der WLAN-Chip ist da, aber ohne Treiber oder Firmware." if hat_chip else
                   "Es wurde kein WLAN-Adapter gefunden.",
                   tipp=("Auf T2-Macs: Willkommen → WLAN- & Bluetooth-Firmware holen." if ktx.geraet["t2"] else
                         "Treiber/Firmware prüfen (Willkommen → Treiber)."), bereich="Netzwerk & Bluetooth",
                   kategorie=H)
    rc, rf = ktx.lauf("rfkill", "-rno", "TYPE,SOFT,HARD")
    hart = [z.split()[0] for z in rf.splitlines() if len(z.split()) >= 3 and z.split()[2] == "blocked"]
    weich = [z.split()[0] for z in rf.splitlines() if len(z.split()) >= 3 and z.split()[1] == "blocked"]
    if hart:
        yield Fund("mittel", f"Funk per Schalter gesperrt: {', '.join(sorted(set(hart)))}",
                   "Hardware-Sperre (Taste/Schalter oder Firmware) – lässt sich in Linux nicht lösen.",
                   beleg=rf, bereich="Netzwerk & Bluetooth", kategorie=H)
    if weich:
        yield Fund("info", f"Ausgeschaltet: {', '.join(sorted(set(weich)))}", beleg=rf,
                   tipp="rfkill unblock all", bereich="Netzwerk & Bluetooth", kategorie=H)
    bt = list(Path("/sys/class/bluetooth").glob("hci*"))
    if not bt and ktx.geraet["mac"] and not ktx.vm:
        yield Fund("mittel", "Bluetooth-Controller fehlt",
                   "Ohne ihn keine Bluetooth-Kopfhörer, -Mäuse oder -Tastaturen.",
                   tipp="Auf T2-Macs braucht Bluetooth die Firmware aus macOS (Willkommen).",
                   bereich="Netzwerk & Bluetooth", kategorie=H)
    for w in wlan[:1]:
        treiber = Path(f"/sys/class/net/{w}/device/driver").resolve().name
        rc, iw = ktx.lauf("iw", "dev", w, "link")
        info = re.search(r"signal:\s*(-?\d+)", iw)
        if info:
            zustand = f", Signal {info.group(1)} dBm"
        else:   # der Broadcom-Treiber wl meldet über iw nichts – NetworkManager weiß es
            _, nm = ktx.lauf("nmcli", "-t", "-f", "DEVICE,STATE", "device", "status", env=dict(os.environ, LC_ALL="C"))
            verbunden = any(z.split(":")[:2] == [w, "connected"] for z in nm.splitlines())
            zustand = ", verbunden" if verbunden else ", nicht verbunden"
            if verbunden:
                _, liste = ktx.lauf("nmcli", "-t", "-f", "IN-USE,SIGNAL", "device", "wifi", "list", "ifname", w,
                                    "--rescan", "no", env=dict(os.environ, LC_ALL="C"))
                st = next((z.split(":")[1] for z in liste.splitlines() if z.startswith("*:")), "")
                zustand += f", Signal {st} %" if st else ""
        yield Fund("info", f"WLAN {w} ({treiber})" + zustand, beleg=iw[:600], bereich="Netzwerk & Bluetooth", kategorie=H)


@pruefung("Kamera", H, gruppe="hardware")
def kamera(ktx):
    videos = sorted(Path("/dev").glob("video*"))
    facetime = [n for n, (v, d, _) in ktx.geraet["pci"].items() if v == "14e4" and d in ("1570", "1571")]
    if facetime and not videos:
        treiber = Path("/sys/bus/pci/drivers/facetimehd").exists() or ktx.lauf("modinfo", "facetimehd")[0] == 0
        firmware = any(Path(d, "facetimehd/firmware.bin").exists() for d in ("/lib/firmware", "/usr/lib/firmware"))
        if not treiber:
            yield Fund("niedrig", "FaceTime-Kamera ohne Treiber",
                       "Die Kamera dieses Macs (Broadcom 1570) braucht den Treiber „facetimehd“. Er kommt mit dem "
                       "Nordlicht-Kernel – bitte Nordlicht aktualisieren.", beleg=", ".join(facetime),
                       tipp="nordlicht-aktualisieren", bereich=B)
        elif not firmware:
            yield Fund("niedrig", "FaceTime-Kamera: Firmware fehlt",
                       "Der Treiber ist da, die Firmware von Apple noch nicht. Die App „Kamera“ richtet sie mit einem "
                       "Klick ein (lädt ca. 25 MB direkt bei Apple).", beleg=", ".join(facetime),
                       tipp="sudo nordlicht-kamera-firmware", bereich=B)
        else:
            _, log = ktx.lauf("journalctl", "-k", "-b", "--no-pager", "-q", "-o", "cat", "--grep", "facetimehd|FACETIMEHD",
                              timeout=10)
            yield Fund("mittel", "FaceTime-Kamera startet nicht",
                       "Treiber und Firmware sind da, aber es gibt kein Videogerät. Oft hilft ein Neustart; sonst die "
                       "ältere Firmware 1.43.0 probieren.", beleg="\n".join(log.splitlines()[-8:]) or ", ".join(facetime),
                       tipp="sudo nordlicht-kamera-firmware --alt", bereich=B)
    elif ktx.geraet["mac"] and not videos and not ktx.vm:
        yield Fund("info", "Keine Kamera gefunden", bereich=B)
    elif videos:
        yield Fund("info", f"Kamera: {len(videos)} Videogerät(e)", beleg=" ".join(map(str, videos)), bereich=B)


@pruefung("Ton", H, gruppe="hardware")
def ton(ktx):
    rc, aus = ktx.lauf("wpctl", "status", timeout=10)
    if rc == 127:
        rc, aus = ktx.lauf("pactl", "list", "short", "sinks", timeout=10)
    if rc != 0:
        yield Fund("mittel", "Tondienst antwortet nicht", "PipeWire/PulseAudio läuft nicht – kein Ton.",
                   tipp="systemctl --user restart pipewire pipewire-pulse wireplumber", bereich=B)
        return
    teil = aus.split("Sinks:", 1)[1].split("Sources:", 1)[0] if "Sinks:" in aus else aus
    ausgaenge = [z.strip(" │*") for z in teil.splitlines() if re.search(r"\d+\.", z)]
    echte = [a for a in ausgaenge if not re.search(r"Dummy|auto_null|Null Output", a, re.I)]
    if not echte:
        yield Fund("hoch" if not ktx.vm else "info", "Kein Lautsprecher/Ausgang gefunden",
                   "Nur ein Ersatz-Ausgang (Dummy) – es kommt kein Ton." +
                   (" Auf T2-Macs braucht der Ton eine eigene Konfiguration (apple-t2-audio)." if ktx.geraet["t2"] else ""),
                   beleg=teil[:800], bereich=B)
    else:
        yield Fund("info", f"Ton: {len(echte)} Ausgang/Ausgänge", beleg="\n".join(echte[:6]), bereich=B)


@pruefung("Tastatur, Trackpad & Helligkeit", H, gruppe="hardware")
def eingabe(ktx):
    rc, aus = ktx.lauf("xinput", "list", "--name-only")
    namen = aus.splitlines()
    laptop = ktx.geraet["mac"] and "book" in ktx.geraet["modell"].lower()
    if laptop and not any(re.search(r"touchpad|trackpad|bcm5974|apple.*(spi|internal)", n, re.I) for n in namen):
        yield Fund("hoch", "Trackpad wird nicht erkannt",
                   "Auf T2-Macs hängt es am Treiber apple-bce, auf älteren am bcm5974.", beleg=aus[:800], bereich=B)
    if laptop and not any(re.search(r"keyboard", n, re.I) and not re.search(r"virtual|xtest|power|video|sleep", n, re.I)
                          for n in namen):
        yield Fund("hoch", "Eingebaute Tastatur wird nicht erkannt", beleg=aus[:800], bereich=B)
    licht = list(Path("/sys/class/backlight").glob("*"))
    if laptop and not licht and not ktx.vm:
        yield Fund("mittel", "Bildschirmhelligkeit nicht regelbar",
                   "Kein Helligkeitsregler im System – die Helligkeitstasten tun nichts.",
                   tipp="Auf T2-Macs mit AMD: apple-gmux/amdgpu prüfen.", bereich=B)
    tasten_licht = [d for d in Path("/sys/class/leds").glob("*") if "kbd_backlight" in d.name]
    if laptop and not tasten_licht and not ktx.vm:
        yield Fund("niedrig", "Tastaturbeleuchtung nicht steuerbar",
                   "Die Tasten bleiben dunkel bzw. lassen sich nicht regeln.", bereich=B)


@pruefung("Ruhezustand", H, gruppe="hardware")
def ruhezustand(ktx):
    zustand = lies("/sys/power/state")
    modi = lies("/sys/power/mem_sleep")
    if "mem" not in zustand and not ktx.vm:
        yield Fund("mittel", "Kein Ruhezustand möglich", "Zuklappen spart dann keinen Strom.",
                   beleg=f"/sys/power/state: {zustand}", bereich=B)
    elif modi and "[s2idle]" in modi and "deep" not in modi and ktx.geraet["mac"]:
        yield Fund("info", "Nur leichter Ruhezustand (s2idle)",
                   "Zugeklappt verbraucht der Mac etwas mehr Strom als unter macOS.", beleg=f"mem_sleep: {modi}",
                   bereich=B)


@pruefung("Treiber & Firmware", H, gruppe="hardware")
def treiber(ktx):
    fw = journal_kernel(ktx, r"firmware: failed to load|Direct firmware load for .* failed|firmware.*not found")
    dateien = sorted({m.group(1) for z in fw for m in [re.search(r"load(?: for)? (\S+)", z)] if m})
    if fw:
        yield Fund("mittel", f"{len(dateien) or len(fw)} Firmware-Datei(en) fehlen",
                   "Ein Gerät (oft WLAN, Bluetooth oder Grafik) startet dadurch nicht oder eingeschränkt.",
                   beleg="\n".join(dateien[:15] or fw[-8:]),
                   tipp=("T2-Macs: Willkommen → WLAN- & Bluetooth-Firmware holen." if ktx.geraet["t2"] else
                         "Paket firmware-linux-nonfree / firmware-misc-nonfree prüfen."), bereich=B)
    ohne = []
    klassen = {"02": "Netzwerk", "03": "Grafik", "04": "Multimedia", "0c03": "USB", "01": "Speicher",
               "0d": "Funk", "0280": "WLAN"}
    for name, (v, d, k) in ktx.geraet["pci"].items():
        if (Path("/sys/bus/pci/devices") / name / "driver").exists():
            continue
        if v == "14e4" and d in ("1570", "1571"):   # FaceTime-Kamera – meldet die Prüfung „Kamera“
            continue
        art = next((t for p, t in sorted(klassen.items(), key=lambda x: -len(x[0])) if k.startswith(p)), None)
        if art:
            ohne.append(f"{name} {v}:{d} ({art})")
    if ohne:
        yield Fund("niedrig", f"{len(ohne)} Gerät(e) ohne Treiber", "Diese Teile der Hardware werden nicht genutzt.",
                   beleg="\n".join(ohne), tipp="lspci -nnk zeigt Details.", bereich=B)


# Bekannte Kernel-Warnungen ohne Folgen: (Muster in der Meldung, Muster in der Modulliste, Erklärung)
KERNEL_HARMLOS = [
    (r"Unpatched return thunk in use", r"\bwl\(",
     "Broadcom-WLAN-Treiber wl: einmalige Warnung beim Laden. Der vorgebaute Teil des Treibers kennt die "
     "neuen Sprungschutz-Kniffe des Kernels nicht – bekannt bei allen wl-Builds auf neuen Kerneln, WLAN läuft."),
]


@pruefung("Kernel-Warnungen", H, gruppe="hardware")
def kernel_warnungen(ktx):
    """WARNING/BUG/Oops im Kernel-Protokoll dieses Starts – mit Ort, betroffenem Modul und bekannten Fällen."""
    rc, aus = ktx.lauf("journalctl", "-k", "-b", "--no-pager", "-q", "-o", "cat", timeout=20)
    if rc != 0 or not aus:
        return
    zeilen = aus.splitlines()
    funde = []   # (schwere, meldung, ort, module, block)
    for i, z in enumerate(zeilen):
        z = z.strip()
        art = ("bug" if z.startswith(("BUG:", "Oops:", "kernel BUG")) else
               "warnung" if z.startswith("WARNING: CPU:") or z.startswith("WARNING: at ") else None)
        if not art:
            continue
        davor = zeilen[i - 1].strip() if i else ""
        meldung = z if art == "bug" or "cut here" in davor or not davor else davor
        ort = re.search(r" at ([^\s]+)", z)
        module = next((n for n in zeilen[i + 1:i + 4] if "Modules linked in:" in n), "")
        funde.append((art, meldung[:160], ort.group(1) if ort else "", module, "\n".join(zeilen[max(0, i - 1):i + 3])))
    if not funde:
        return
    bekannt, offen = [], []
    for f in funde:
        erkl = next((e for m, mod, e in KERNEL_HARMLOS if re.search(m, f[1]) and re.search(mod, f[3])), None)
        (bekannt if erkl else offen).append((f, erkl))
    for (art, meldung, ort, _m, block), erkl in bekannt[:3]:
        yield Fund("info", "Bekannte Kernel-Warnung: " + meldung[:70], erkl, beleg=block[:600], bereich=B)
    if offen:
        schwer = any(f[0] == "bug" for f, _ in offen)
        erste = offen[0][0]
        yield Fund("mittel" if schwer else "niedrig",
                   f"Kernel meldet {'einen Fehler (BUG/Oops)' if schwer else 'Warnungen'} ({len(offen)}×)",
                   "Der Kernel hat etwas Unerwartetes bemerkt und weitergemacht. Meist steckt ein Treiber dahinter; "
                   "läuft alles normal, hat es oft keine spürbaren Folgen.",
                   beleg="\n\n".join(f[4] for f, _ in offen[:3])[:1500],
                   tipp="sudo dmesg | grep -B 2 -A 20 'cut here'" + (f" – Ort: {erste[2]}" if erste[2] else ""),
                   bereich=B)
