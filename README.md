# ⚓ Nordlicht OS

*Moin Linux* – ein schlankes Linux für Intel-Macs, mit hanseatischem Understatement.

Ein schlankes Linux für Intel-Macs. Es basiert auf **Debian 13 „Trixie“** und nutzt **XFCE im Mac-Look**,
also eine Menüleiste oben und ein Dock unten. Gestartet wird es **als Live-System vom USB-Stick mit Persistenz** – oder, wenn es dir gefällt,
**fest auf der Mac-SSD neben macOS** installiert. macOS bleibt unangetastet: Mit der Option-Taste wählst
du beim Start, welches System hochfährt.

| | |
|---|---|
| **Basis** | Debian 13 (stable), ohne „Recommends“, also nur das Nötigste |
| **Kernel** | t2linux-Kernel (LTS), läuft auf T2-Macs (2018–2020) **und** älteren Intel-Macs (2012–2017) |
| **Oberfläche** | XFCE 4.20 im Hanse-Look: eigenes Theme „Nordlicht-Hanse“ (Elbblau & Nachtblau), Plank-Dock, eigenes Icon-Pack „Leuchtsignal“, Inter-Schrift, Fenster-Buttons links |
| **Apps** | Das **Kontor** bietet bei der ersten Anmeldung über 50 Open-Source-Apps zur Auswahl an, dazu optional **Claude** |
| **Größe** | ca. 1 GB ISO, startet ab 2 GB RAM, flüssig ab 4 GB |
| **WLAN** | Broadcom-`wl` fest eingebaut (MacBook Air 2013–2017, MacBook Pro 2012–2015). T2-Macs: Firmware per Willkommen-Fenster |
| **Mac-Extras** | Trackpad mit Tap-to-Click und natürlichem Scrollen, Retina-Skalierung automatisch, ⌘-Shortcuts, Touch Bar (tiny-dfr), T2-Lüftersteuerung, T2-Audio, Thunderbolt/eGPU (bolt) |
| **Sprache** | Deutsch, deutsche Mac-Tastatur, Zeitzone Berlin |

---

## Kurz gesagt

Nordlicht OS ist ein **bootfähiges ISO-Image**. Du flashst es mit **balenaEtcher** auf einen USB-Stick
und startest den Mac direkt davon. Es läuft nativ auf der Hardware, **nicht in Docker**.
Docker brauchst du nur, wenn du das Image selbst bauen willst.

```
nordlicht-os-0.8.6-amd64.iso  ──Etcher──▶  USB-Stick  ──⌥ beim Start──▶  Nordlicht OS
                                                              └─ optional ──▶  auf die SSD, neben macOS
```

## Welche Macs?

| Mac | Läuft? | Hinweise |
|---|---|---|
| **Intel-Macs 2012–2017** (z.B. MacBook Air 7,2) | ✅ | WLAN über den eingebauten `wl`-Treiber. Die FaceTime-Kamera wird noch nicht unterstützt |
| **Intel-Macs mit T2-Chip 2018–2020** (z.B. MacBook Pro 16" 2019) | ✅ | einmalig Startsicherheit lockern, WLAN-Firmware übers Willkommen-Fenster holen |
| **Apple Silicon (M1–M5, A18 Pro / MacBook Neo)** | ❌ | Apple-Silicon-Macs können grundsätzlich nicht nur vom USB-Stick booten, ohne die interne SSD zu verändern. Für A18 Pro gibt es außerdem noch keine brauchbare Linux-Unterstützung. Außerdem ist das ISO für Intel (amd64), nicht für ARM |

---

## 1. Image besorgen

**Fertiges Image:** `nordlicht-os-<version>-amd64.iso` (plus `.sha256` zum Prüfen) nehmen und weiter mit Schritt 2.

**Oder selbst bauen**, z.B. weil du Extras oder Anpassungen willst. Alle Wege liefern `out/nordlicht-os-<version>-amd64.iso`:

### a) Auf deinem Mac mit Docker
Du brauchst Docker Desktop, OrbStack oder Colima. Docker dient nur als Bauwerkstatt.
```bash
./build-docker.sh
```
Der erste Build dauert ca. 20–40 Minuten, danach geht es dank Paket-Cache schneller.
Gebaut wird in einem Docker-Volume, weil APFS keine Groß-/Kleinschreibung unterscheidet und Debian das braucht.

### b) Über GitHub Actions *(ohne lokale Rechenzeit)*
Repo auf GitHub pushen und dann unter **Actions → „Nordlicht OS bauen“ → Run workflow** starten.
Das ISO kannst du danach als Artefakt herunterladen. Ein Git-Tag wie `v0.2.0` erzeugt automatisch ein Release.

### c) Direkt auf einem Debian-13-Rechner
```bash
sudo apt install live-build curl
sudo ./build.sh
```

### Optionen
```bash
EXTRAS="flatpak office" ./build-docker.sh     # Zusatzmodule, siehe unten
T2_KERNEL=mainline ./build-docker.sh          # neuester statt LTS-Kernel
```

---

## 2. USB-Stick flashen (mind. 8 GB, besser 32 GB)

### Mit balenaEtcher *(empfohlen, macOS/Windows/Linux)*
1. [balenaEtcher](https://etcher.balena.io) installieren und öffnen.
2. **Flash from file** → `nordlicht-os-<version>-amd64.iso` wählen.
3. **Select target** → deinen USB-Stick wählen. Alles darauf wird gelöscht!
4. **Flash!** und warten, bis Etcher fertig geprüft hat.
5. Meldet macOS danach „Volume nicht lesbar“, einfach **Auswerfen** klicken. Das ist normal, weil macOS Linux-Dateisysteme nicht lesen kann.

Den Rest des Sticks nutzt Nordlicht OS für die **Persistenz**. Die richtest du beim ersten Start mit einem Klick
im Willkommen-Fenster ein, Etcher braucht dafür nichts zu tun.

### Alternativ per Skript
```bash
./make-usb-macos.sh nordlicht-os-0.8.6-amd64.iso                   # macOS (dd)
sudo ./make-usb-linux.sh nordlicht-os-0.8.6-amd64.iso /dev/sdX     # Linux, inkl. Persistenz
```

### Prüfsumme kontrollieren (optional)
```bash
shasum -a 256 -c nordlicht-os-0.8.6-amd64.iso.sha256
```

---

## 3. Mac vorbereiten (nur T2-Macs, 2018–2020, einmalig)

1. Mac neu starten und **⌘ + R** halten, bis die macOS-Wiederherstellung erscheint.
2. Öffne **Dienstprogramme → Startsicherheitsdienstprogramm**.
3. Stelle **Sicherer Start** auf **„Keine Sicherheit“**.
4. Stelle **Externes Starten** auf **„Starten von externen Medien erlauben“**.

Ältere Macs ohne T2 brauchen diesen Schritt nicht.

## 4. Starten

1. Stick einstecken und den Mac einschalten, dabei die **Option-Taste ⌥** gedrückt halten.
2. **„EFI Boot“** auswählen. Das Nordlicht-Bootmenü startet nach 5 Sekunden automatisch.
3. Du landest direkt auf dem Desktop. Benutzer: `nordlicht`, Passwort: `live`.

| Bootmenü-Eintrag | Wofür |
|---|---|
| **Nordlicht OS starten** | Normalbetrieb mit Persistenz (mit dem neuesten Kernel, siehe [Updates](#-updates)) |
| **vorheriger Kernel** | erscheint nach einem Kernel-Update – falls der neue mal zickt |
| **ohne Persistenz (Gastmodus)** | Frisches System, nichts wird gespeichert. Gut zum Testen oder falls die Persistenz mal kaputt ist |
| **Grafik-Notfallmodus (nomodeset)** | Bei schwarzem Bildschirm |
| **Original vom Stick** | Untermenü mit dem Kernel, mit dem der Stick geflasht wurde (inkl. abgesichertem Modus) |

## 5. Erster Start

Das **Willkommen-Fenster** begrüßt dich mit einem „Moin!“. Später erreichst du es über das ℹ️-Symbol im Dock.

1. **💾 Persistenz einrichten:** Legt auf dem freien Platz des Sticks eine (verschlüsselte) Partition an, dazu eine
   kleine Boot-Partition für Kernel-Updates. Ab dem nächsten Start bleiben Dateien, Einstellungen und
   installierte Programme erhalten.
2. **📶 WLAN-Firmware holen** *(nur T2-Macs)*: Apple liefert die WLAN-/Bluetooth-Firmware nur mit macOS aus.
   Das Tool liest sie direkt von deiner macOS-Partition. Mit Persistenz ist das nur einmal nötig.
   - Ist **FileVault** aktiv, wähle Option 2 (Download der macOS-Recovery bei Apple). Dafür brauchst du kurz
     Internet, z.B. per USB-Tethering vom Handy oder per Ethernet-Adapter.
3. **Neu starten.** Mit aktiver Persistenz startet jetzt der **🧭 Einrichtungsassistent** (siehe unten).

### 🧭 Einrichtungsassistent

Wie bei macOS nach dem Auspacken führt ein Assistent im Vollbild Schritt für Schritt durch die Einrichtung:

| Schritt | Was passiert |
|---|---|
| 🌍 **Sprache** | Deutsch, Englisch, Rumänisch, Französisch, Spanisch, Italienisch, Niederländisch, Polnisch – auch der Assistent selbst wechselt auf Englisch |
| ⌨️ **Tastatur & Trackpad** | Layout (Mac-Varianten zuerst), Tippen zum Klicken, natürliches Scrollen, Tempo – wirkt sofort zum Ausprobieren |
| 📶 **WLAN** | Netz wählen, Passwort eingeben; auf T2-Macs ohne WLAN-Firmware gibt es den Knopf zum Holen |
| 👤 **Konto** *(SSD)* / 🔑 **Passwort** *(Stick)* | Auf der SSD legst du hier dein Admin-Konto an, auf dem Stick das Passwort für Anmeldung & `sudo`. Ein Passwort ist Pflicht; wer mag, meldet sich trotzdem automatisch an – `sudo`, Updates und Kontor fragen dann weiter nach dem Passwort |
| 🎨 **Look** | Alle Looks mit Vorschau, dazu hell/dunkel/automatisch |
| 🔒 **Updates & Datenschutz** | Automatische Sicherheitsupdates, Widgets und Wetter-Ort |
| ⚓ **Apps** | Auswahl aus dem Kontor-Katalog mit den Vorlagen Jolle, Kutter und Lotse |

- **Stick:** erscheint einmal beim ersten Start mit Persistenz (ersetzt Absichern-Dialog und Willkommen-Fenster).
- **SSD:** nach der Installation startet Nordlicht direkt im Assistenten. Erst danach gibt es ein
  Benutzerkonto; das vorübergehende Einrichtungskonto wird anschließend gelöscht.
- Alles lässt sich später ändern: Looks, Widgets, Kontor und Einstellungen findest du im Menü.

### Systemmenü & Apps

Wie beim Mac: Das **Logo oben links** ist das Systemmenü – *Über Nordlicht* (Version, Mac-Modell,
Prozessor, Speicher), Systemeinstellungen, Kontor, Updates, *Was ist neu*, *Fehler melden*, Bildschirm sperren, Benutzer
wechseln, Abmelden, Ruhezustand, Neu starten und Ausschalten. Abmelden, Neu starten und Ausschalten fragen
kurz nach (nach 60 Sekunden passiert es von selbst).

Programme öffnet das **Nordlicht-Launchpad** (`nordlicht-apps`): **Apps-Kachel** im Dock oder **⌘ + Leertaste**.
Alle Apps als Raster über dem verschwommenen Desktop, darüber Suche und Kategorien. Einfach lostippen –
Enter startet den besten Treffer, Pfeiltasten wandern durchs Raster, Esc oder ein Klick daneben schließt.
Rechtsklick auf eine App: *Im Dock behalten*. Das Launchpad bleibt nach dem Anmelden im Hintergrund geladen
und geht deshalb sofort auf (`nordlicht-apps --beenden` beendet es).
Fehlen Fenstermanager, Menüleiste oder Dock (z.B. Fenster oben links ohne Titelleiste), startet Nordlicht sie
nach dem Anmelden und nach Updates von selbst wieder (`/usr/local/lib/nordlicht/sitzung-pruefen`).
Wie beim Mac gibt es im Dateimanager links den Ordner **Programme** mit allen Apps (Doppelklick startet;
`nordlicht-apps --programme` frischt ihn auf).
Dateien: `usr/share/nordlicht/systemmenue/` (Menü), `nordlicht-sitzung`, `nordlicht-neuigkeiten --ueber`, `nordlicht-apps`.

### 🐞 Fehler melden

Etwas klappt nicht? **Systemmenü → Fehler melden …** (auch im Willkommen-Fenster, unter *Über Nordlicht*
und nach einem fehlgeschlagenen Update). Bereich wählen, kurz beschreiben – Nordlicht hängt Systeminfos
(Version, Mac-Modell, Grafik, Bildschirm, Look) und die Warnungen seit dem Start an und öffnet im Browser
die GitHub-Seite **New issue** mit allem schon ausgefüllt; dort nur noch *Create* klicken.

- **Wohin:** als Issue ins Repo (`/usr/share/nordlicht/fehlerbericht.conf`, Formular
  `.github/ISSUE_TEMPLATE/fehlerbericht.yml`, Label `bug`). Lesen geht von überall – im Browser unter
  *Issues* oder in der GitHub-App; neue Berichte kommen als Benachrichtigung bzw. E-Mail.
- **Datenschutz:** Issues sind öffentlich. Benutzer- und Rechnername, WLAN-Namen, E-Mail-, IP- und
  MAC-Adressen werden vorher unkenntlich gemacht; die *Vorschau* zeigt genau, was gesendet wird.
- **Bildschirmfoto prüfen:** Nach *Aufnehmen* öffnet sich gleich der Editor mit dem Werkzeug **Verpixeln**
  (*Verpixeln …* öffnet ihn wieder). Bilder werden nicht automatisch geschwärzt – wer ein ungeprüftes Bild
  senden will, wird vorher noch einmal gefragt.
- **Bildschirmfoto & langes Protokoll:** passen nicht in einen Link – sie liegen im Bericht-Ordner
  `~/Fehlerberichte/…` und werden auf GitHub einfach ins Textfeld gezogen.
- **Ohne Internet oder GitHub-Konto:** *Nur speichern*; gespeicherte Berichte bietet das Fenster später
  zum Senden an. `nordlicht-fehler-melden --nur-text` zeigt die Systeminfos im Terminal.

### 🧭 Lotse – der eingebaute Bug-Bot

**Launchpad → Lotse** (oder `nordlicht-lotse`) prüft das System auf **Sicherheit, Fehler, Zuverlässigkeit,
Konsistenz, Oberfläche, Bedienung und Hardware** – offline, ohne Passwort. Rund 70 Prüfungen in sechs
Gruppen, frei kombinierbar (Profile **Schnell**, **Gründlich**, **Alles** oder eigene Auswahl):

| Gruppe | Dauer | Was passiert |
|---|---|---|
| 🛡️ Schnellcheck | ~30 s | Firewall, Ports, sudo, Verschlüsselung, herumliegende Schlüssel, Updates, Protokolle, Abstürze, Dienste, Skripte, Look-Konsistenz, Dock, Tastenkürzel, **Logik & Doppeltes** (zwei Apps für dieselbe Aufgabe, Dienste im Streit, widersprüchliche Standard-Apps, Starter/Kürzel ins Leere) – still, fasst nichts an |
| 💻 Hardware | ~20 s | Temperaturen & Lüfter (applesmc), Akku (Kapazität, Zyklen, Laden), Laufwerksfehler, MCE, Grafik/Beschleunigung, WLAN/Bluetooth/rfkill, Kamera (FaceTime HD), Ton, Tastatur & Trackpad, Helligkeit, Ruhezustand, fehlende Treiber & Firmware |
| 📈 Belastung | ~2 min | CPU-Volllast mit Temperatur-/Takt-/Lüfterkurve (Drosselung, Lüfter reagieren?), Arbeitsspeicher-Mustertest, echtes Laufwerkstempo |
| 🪟 Oberfläche | ~1 min | öffnet Apps, misst Startzeit, Titelleiste, Lage, Kontrast, Hell/Dunkel, Nähte – fotografiert und schließt alles |
| 🎲 Zufallstests | 1–3 min | zufällige Apps, Fenster schubsen (verschieben, Größe, Vollbild, minimieren), Hell/Dunkel-Wirbel, Start/Stopp-Stress mit Speicherleck-Check, Launchpad-Wirbel, Mitteilungsflut |
| 🙋 Mitmachen | ~2 min | Bildschirmfarben (Pixelfehler), Lautsprecher links/rechts, Mikrofonpegel, Funktionstasten (Helligkeit, Lautstärke, Tastaturlicht), Tastatur-Layout (Umlaute, Y/Z), Kamera |

Die Zufallstests hängen an einem **Startwert**, der im Bericht steht: derselbe Wert wiederholt genau denselben
Ablauf (`nordlicht-lotse --cli --gruppen zufall --seed 4242`). Die **Heftigkeit** (1–5) bestimmt, wie viel passiert.
Nach den Zufallstests stellt der Lotse Look-Modus und Sitzung wieder her. Das Kamerabild wird nur im Speicher
ausgewertet, Mikrofonaufnahmen nur gemessen und gelöscht.

Der Bericht (HTML, Markdown, JSON, Fotos, CPU-Kurve) bleibt in `~/Lotse-Berichte/`. Jeder Fund lässt sich mit
**Melden …** über *Fehler melden* einreichen – vorausgefüllt, du prüfst und sendest selbst.
Die Bildschirm-Tests prüfen außerdem, ob eine Oberfläche Sinn ergibt: Fenster größer als der Bildschirm, ohne Symbol oder ohne Titel.

Im Terminal: `nordlicht-lotse --cli --profil gruendlich` oder `--gruppen basis,hardware,last --seed N --runden 3`.

### 📸 Bildschirmfoto & Aufnahme

**Bildschirmfoto** (`nordlicht-foto`) ist an Bord – wie beim Mac mit ⇧⌘3/4/5, dazu ein Editor wie Greenshot:

- **Bereich wählen:** über dem eingefrorenen Bildschirm aufziehen, mit Lupe und Pixelmaßen; Klick ohne Ziehen
  nimmt das Fenster unter dem Zeiger, Leertaste den ganzen Bildschirm, Pfeiltasten verschieben pixelgenau.
- **Danach:** gesichert unter *Bilder/Bildschirmfotos*, in der Zwischenablage und als Vorschau-Kachel unten
  rechts – Klick darauf öffnet den Editor, ziehen legt das Bild in Mail, Chat oder Dateien.
- **Editor:** Rechteck, Ellipse, Pfeil, Linie, Stift, Text, Marker, **Verpixeln** (für Passwörter & Co.),
  Nummern 1-2-3 und Zuschneiden; Farben, Strichstärke, Rückgängig, Kopieren, Sichern unter (PNG/JPEG).
  Kürzel V R E A L P T H B N C, ⇧ für Quadrat/Kreis bzw. 45°.
- **Bildschirmaufnahme:** ganzer Bildschirm oder Bereich als **MP4** (H.264) oder **GIF**, wahlweise mit
  Mikrofon oder dem Ton vom Mac. Ein roter Punkt in der Menüleiste zeigt die Aufnahme – Klick darauf oder
  ⇧⌘5 beendet sie. Videos landen unter *Videos/Bildschirmaufnahmen*.
- **Optionen** in der Werkzeugleiste: Timer (5/10 s), „Nach dem Foto gleich bearbeiten“, Ton, Format, Mauszeiger.

Dateien: `usr/local/lib/nordlicht/foto/` (Auswahl, Editor, Aufnahme, Werkzeugleiste), Einstellungen in
`~/.config/nordlicht/foto.json`. Braucht `ffmpeg`, `xclip` und `gir1.2-wnck-3.0` (kommen mit dem Update).

### Tastenkürzel
| Kürzel | Aktion |
|---|---|
| ⌘ + Leertaste | Launchpad mit Suche |
| ⌘ + E | Dateien |
| ⌘ + T | Terminal |
| ⇧ + ⌘ + 3 / 4 | Bildschirmfoto ganzer Bildschirm / Bereich (Klick statt Ziehen = Fenster) |
| ⇧ + ⌘ + 5 | Werkzeugleiste für Fotos und Bildschirmaufnahmen (während einer Aufnahme: Stopp) |
| Druck / ⌥ + Druck / Strg + Druck / ⇧ + Druck | Bereich / Fenster / Bildschirm / letzter Bereich – gleich im Editor (wie Greenshot) |
| Ctrl + Alt + Entf | Taskmanager |

---

## 💻 Auf die Mac-SSD installieren (neben macOS)

Gefällt dir Nordlicht, kannst du es fest auf die interne SSD installieren – **neben macOS**.
Es startet dann schneller als vom Stick und bekommt alle Updates, auch Kernel und Bootloader.
Beim Einschalten wählst du mit gedrückter **⌥ (Option)**-Taste; ohne ⌥ startet wie gewohnt macOS.

**1. In macOS vorbereiten (einmalig)**
1. **Time-Machine-Backup** machen.
2. **Festplattendienstprogramm** öffnen → links die interne SSD (den Container mit „Macintosh HD“) wählen →
   **Partitionieren**.
3. **+** → **„Partition hinzufügen“** (nicht „Volume“!) → Name **`NORDLICHT`**, Format **MS-DOS (FAT)**,
   Größe **mindestens 30 GB**. Die Größe lässt sich später nicht ändern – lieber etwas großzügiger.
4. *(nur T2-Macs)* Startsicherheit wie in [Schritt 3](#3-mac-vorbereiten-nur-t2-macs-20182020-einmalig) –
   ist für den Stick ohnehin schon erledigt.

**2. Vom Stick installieren**
1. Vom Nordlicht-Stick starten → *Willkommen → 💻 Auf die Mac-SSD installieren*
   (oder Apps-Kachel im Dock → *Auf die Mac-SSD installieren*).
2. Ein Passwort für die Verschlüsselung festlegen – du gibst es bei jedem Start ein.
   **Vergessen = Daten weg.**
3. Auf Wunsch nimmt der Installer deine Dateien & Einstellungen vom Stick mit (samt WLAN-Zugängen und
   Kontor-Apps). Das Kopieren dauert 10–30 Minuten.

**3. Starten:** Neu starten, **⌥** halten und den Eintrag **„EFI Boot“ der internen SSD** wählen
(nicht den des Sticks). Nach dem Verschlüsselungs-Passwort startet der
[Einrichtungsassistent](#-einrichtungsassistent): Dort legst du dein Konto an und wählst Sprache,
Tastatur, WLAN, Look und Apps. Mitgenommene Dateien vom Stick landen in diesem Konto.

Auf T2-Macs holt der Installer die **WLAN-/Bluetooth-Firmware** gleich aus macOS (die gibt es nur dort).
Klappt das nicht, später *Willkommen → WLAN- & Bluetooth-Firmware holen*.

**Startet die SSD nicht** (z.B. bleibt das Bild nach dem Passwort stehen)? Gib ihr ein, zwei Minuten.
Hilft das nicht: vom Stick starten → *Willkommen → SSD-Installation startet nicht?*
(`nordlicht-ssd-protokoll`). Das entsperrt die SSD kurz, liest das Startprotokoll des letzten Versuchs
und hängt es an einen [Fehlerbericht](#-fehler-melden). Wer selbst schauen will: im GRUB-Menü **e** drücken,
in der `linux`-Zeile `quiet` löschen und mit **F10** starten – dann sieht man, wo es hängt.

**So bleibt macOS sicher:**
- Der Installer nimmt **nur** die Partition namens `NORDLICHT` (FAT/ExFAT, mind. 20 GB, interne SSD).
  APFS-Container, die macOS-EFI-Partition und USB-Laufwerke rührt er nicht an.
- Nordlicht bekommt eine **eigene EFI-Partition** – macOS-Updates kommen sich mit Nordlicht nicht in die Quere.
- Vorher sichert der Installer die Partitionstabelle in deinen Home-Ordner und prüft hinterher,
  dass alle anderen Partitionen exakt gleich geblieben sind.
- Firmware-Updates (EFI, T2-Chip) liefert Apple nur über macOS – mit Dual-Boot bekommst du sie weiterhin.
- Macs mit **Boot Camp** (Hybrid-MBR) lehnt der Installer ab. Boot Camp selbst richtet nur Windows ein.

**Wieder entfernen:** In macOS im Festplattendienstprogramm die drei Partitionen *Nordlicht EFI*,
*Nordlicht Boot* und *Nordlicht* löschen (−) und den Platz macOS zuschlagen.

## Hanseatischer Look

| | |
|---|---|
| **Farben** | Elbblau `#1f5f99` (Akzent), Nachtblau `#122b45` (Menüleiste & Fensterleisten), Signalrot `#c8102e` (Logo) |
| **Theme** | „Nordlicht-Hanse“ und drei weitere Varianten werden beim Build aus Arc (GPL-3.0) erzeugt, siehe `paket/nordlicht-desktop/usr/local/lib/nordlicht/hanse-theme.py`. Neue Farbvariante = eine Zeile in `VARIANTEN` |
| **Hintergründe** | „Elbnacht“, „Nordlicht“, „Speicherstadt“ (Abendrot) und „Ostsee“ (Strand & Dünen). Wechseln per Look oder Rechtsklick auf den Desktop |
| **Logo** | Leuchtendes Polarlicht-„N“ mit Signalstern auf Nachthimmel-Kachel (`nordlicht.svg`, erzeugt von `design/icons-gen.py`) |
| **Sprache** | „Moin!“ statt „Hallo“, Arbeitsflächen „Hafen“ & „Deck“, im Terminal ein norddeutscher Spruch (`nordlicht-schnack`) |

### 🎨 Nordlicht Looks – Theme-Presets

Ein **Look** schaltet mit einem Klick alles zusammen um: Fenster-Theme, Fensterleisten, Icons, Schrift, Menüleiste, Dock, Hintergrund, Terminalfarben und Hell/Dunkel für GTK4-Apps (z.B. App-Store).
Öffnen: Apps-Kachel im Dock → **Nordlicht Looks**, oder im Willkommen-Fenster „🎨 Look wechseln“.

**Standard ist dunkel.** Menüs, Popups und Mitteilungen folgen immer dem Modus der Fenster – hell oder dunkel, nie gemischt.

| Look | Stil |
|---|---|
| ⚓ **Hanse** *(Standard)* | Elbblau & Nachtblau, „Elbnacht“-Hintergrund – Fenster hell, dunkel oder automatisch (abends dunkel) |
| 🧱 **Speicherstadt** | Backsteinrot, Abendrot über den Speichern |
| 🏖️ **Ostsee** | Hell: Sand, Strandhafer, Ostsee-Türkis |
| 🏮 **Hafen** | Marineblau, Backstein, Kupfergrün & Messing, IBM Plex Sans, eckige Formen |
| 🍧 **Sorbet** | Pastell: Creme, runde Pillen-Buttons, Clay als Akzent |
| 🌠 **Polarnacht** | Dunkel: Nachthimmel, Polarlicht, Violett, Glas-Dock |
| 🔹 **Arc Klassik** | Das originale Arc, neutral |
| 🍏 **WhiteSur** | erscheint automatisch mit dem Extra `whitesur` |

**Eigene Presets:**
- **Aktuellen Look speichern:** Erst alles nach Geschmack einstellen (z.B. in den XFCE-Einstellungen), dann im Look-Wechsler „Aktuellen speichern …“. Das legt `~/.local/share/nordlicht/looks/<name>.look` an.
- **Importieren:** Eine `.look`-Datei, z.B. von Freunden, per „Importieren …“ übernehmen. Ist das zugehörige Theme noch nicht installiert, erscheint der Look, sobald es da ist (Themes nach `~/.themes` oder `/usr/share/themes`).
- **Für alle Sticks:** `.look`-Dateien in `paket/nordlicht-desktop/usr/share/nordlicht/looks/` legen – per Update (GitHub) oder neuem ISO landen sie auf allen Sticks. Das Format ist in der `LIESMICH` daneben beschrieben.

Ein Look ist eine simple Textdatei (wird nur gelesen, nicht ausgeführt):

```ini
NAME=⭐ Mein Look
GTK_THEME=Nordlicht-Ostsee
ICON_THEME=Papirus-Dark
WALLPAPER=/usr/share/backgrounds/nordlicht/ostsee.jpg
PANEL_FARBE=#0d1b2a
PANEL_DUNKEL=true
DOCK_THEME=Nordlicht-Ostsee
DUNKEL=true
```

Im Terminal: `nordlicht-look --liste`, `--anwenden ostsee`, `--modus hell|dunkel|auto`, `--icons werkbank`, `--speichern "Mein Look"`, `--importieren datei.look`, `--exportieren ostsee ~/ostsee.look`.
Die Befehle aus dem Paket „Nordlicht-Themes“ gehen weiterhin: `nordlicht-theme list`, `nordlicht-theme set hafen`, `nordlicht-theme set standard`.

**Eigenes Theme aus Arc erzeugen** (so sind Hafen, Sorbet und Polarnacht gebaut): Einen Ordner mit `preset.json` unter `paket/nordlicht-desktop/usr/share/nordlicht/themes/<id>/` anlegen, mit Akzentfarbe, Grautönen, Extra-CSS, Terminalpalette und Dock. Dazu eine `.look`-Datei, die auf das Theme zeigt. Der Generator `theme-gen.py` erzeugt beim Paketbau GTK 2/3/4 und xfwm4. Auf einem laufenden System geht das mit `sudo /usr/local/lib/nordlicht/themes/install-themes.sh`.
Die Quellen der Hintergründe liegen als SVG unter `src/wallpapers/`.

> IBM Plex Sans gibt es in Debian 13 nicht als Paket. Der Build lädt deshalb Version 1.1.0 direkt von IBM (SIL OFL 1.1, per SHA-256 geprüft). Ohne Internet nimmt „Hafen“ automatisch Inter.

### ✨ Designsprache & Icon-Pack „Leuchtsignal“

Lebhaft statt flach: kräftige Akzente mit Verlauf, Glas und Tiefe, ein leuchtender Fokusring und
Space Grotesk für Überschriften. Alle Looks sprechen nur **Farbrollen** an (Fläche, Karte, Text,
Akzent, Leiste …, siehe `usr/share/nordlicht/designsprache/rollen.json`). Formen, Schatten und
Bewegung sind deshalb überall gleich – hell wie dunkel.

| | |
|---|---|
| **Fenster** | Radien 8/12/18 px, Knöpfe mit Lichtkante, Hauptaktion als leuchtender Verlauf, Schalter & Regler mit Glow, Menüs & Popover aus Glas |
| **Fensterleisten** | Ampel-Knöpfe, Leuchtlinie im Akzent, Titel in Space Grotesk – in 1×, 1,5× und 2× für Retina |
| **Dock & Leiste** | Dock aus getöntem Glas, Menüleiste mit Akzent-Kante |
| **Icons** | Eigenes Icon-Pack: Squircle-Kacheln mit kräftigem Verlauf, Lichtkante, Leuchthof und farbigem Schatten – darauf für jede App ein eigenes, gegenständliches Motiv (Ordner, Terminal, Umschlag, Zahnrad …), damit man sie sofort erkennt. Ordner tragen die Akzentfarbe des Looks, Dateitypen eine farbige Plakette. Rund 600 Icon-Namen; Symbole der Menüleiste und Seltenes kommen von Papirus |
| **Anmeldung** | Glas-Karte im Look „Hanse dunkel“ |

Erzeugt wird alles beim Paketbau: `design/leuchtsignal-gen.py` (GTK 3/4, xfwm4, Plank) und
`design/icons-gen.py` (Icon-Themes `Nordlicht` und `Nordlicht-<Look>`). Alle Motive sind dort im Code
gezeichnet – keine fremden Vorlagen oder Logos. Ein neues App-Icon ist eine Zeichenfunktion `m_…` plus
eine Zeile in `APPS`; `icons-gen.py --vorschau bild.svg` zeigt alle Motive auf einen Blick.
Schrift: Space Grotesk (SIL OFL 1.1).

### 🧭 Icon-Stile: Glanz, Werkbank, Speicherstadt

Neben „Leuchtsignal“ gibt es drei gegenständliche Icon-Stile ohne Kachel – wählbar unter **Looks → Icons**
oder mit `nordlicht-look --icons glanz|werkbank|speicherstadt|leuchtsignal`. Der Stil gilt unabhängig vom Look.

| Stil | Werkstoffe | Beispiele |
|---|---|---|
| **Glanz** | Aluminium, Glas, Aqua-Gel | Glasordner, Alu-Monitor, Gel-Kugel, Lupe als Lotse |
| **Werkbank** | Stahlblech, Platine, Bakelit, Phosphor | Karteischrank, Oszilloskop, Multimeter, Router-Platine |
| **Speicherstadt** | Backstein, Grünspan, Elbwasser | Speicher, Container, Fernsehturm, Riesenrad, Litfaßsäule |

- **Tag und Nacht:** Jeder Stil gibt es als Tag- und Nachtfassung (Lichtkante, Lampen und Bildschirme an).
  Welche gilt, folgt dem Look bzw. dem Hell/Dunkel-Modus – auch bei „Automatisch“.
- **Original bleibt original:** Nordlicht-Apps und allgemeine Aufgaben (Ordner, Terminal, Editor, Einstellungen,
  Laufwerke …) bekommen ein Objekt des Stils; Apps mit eigener Marke behalten ihr echtes Icon. Dafür reiht
  `Nordlicht-Originale` (die apps-Ordner von hicolor) die Original-Icons vor Papirus ein – GTK würde hicolor
  sonst zuletzt fragen. Status-Symbole der Menüleiste kommen weiter von Papirus.
- Gebaut von `design/icon-pakete.py`: je Stil `Nordlicht-<Stil>` und `Nordlicht-<Stil>-Nacht` sowie je Look ein
  schlankes `Nordlicht-<Look>-<Stil>`. Motive liegen als SVG-Vorlagen in `design/icon-pakete/<stil>/` – ein neues
  Motiv ist eine Datei plus eine Zeile in `NAMEN`. `icon-pakete.py --vorschau bild.svg` zeigt alle auf einen Blick.

### 🆕 Updates mit Übersicht

„Nordlicht aktualisieren“ zeigt einen Splash mit Logo, Fortschrittsbalken und den einzelnen Schritten
(Details auf Wunsch). Das Fenster darf geschlossen werden – das Update läuft weiter. Danach steht dort,
**was neu ist**: die Neuerungen der Nordlicht-Version (`usr/share/nordlicht/neuigkeiten.json`) und alle
aktualisierten Pakete mit alter → neuer Version (`/var/lib/nordlicht/letztes-update.tsv`). Wer im
Terminal oder automatisch aktualisiert, bekommt die Neuigkeiten einmal beim nächsten Anmelden;
jederzeit wieder über **Was ist neu** im Menü (`nordlicht-neuigkeiten`).

### 🧩 Widgets

Die Widgets sind **frei platzierbare Karten** auf dem Schreibtisch, in der Menüleiste oben steht das **Wetter**.

- **Verschieben:** Karte mit der Maus ziehen – sie rastet in ein **Raster** ein (die Rasterpunkte erscheinen beim Ziehen).
- **Größe ändern:** an der Ecke rechts unten ziehen, oder Rechtsklick → *Größe* (Klein bis Sehr groß).
- **Anpassen:** Rechtsklick → *Anpassen …* oder das **⚙ Zahnrad** oben rechts (erscheint beim Darüberfahren):
  Stil (*Glas*, *Fläche*, *Leuchtend*, *Ohne Karte*), Farbe (Look-Akzent, 11 kräftige Farben oder eigene),
  Deckkraft, Ecken, Leuchtlinie und je Widget eigene Optionen (z.B. Sekunden, Vorhersage-Tage, KW, Pegelkurve).
- **Mehr davon:** Rechtsklick → *Widget hinzufügen* oder *Doppeln* (z.B. zwei Uhren oder Notizen).

| Widget | Zeigt | Daten |
|---|---|---|
| 🕰️ **Uhr & Datum** | Uhrzeit (optional Sekunden/12 h), Wochentag, KW, Sonnenauf-/-untergang, Feiertag | lokal berechnet |
| ⛅ **Wetter** | Jetzt + bis zu 4 Tage, gefühlte Temperatur, Wind | [Open-Meteo](https://open-meteo.com) (CC BY 4.0), Ersatz: [MET Norway](https://api.met.no) |
| 📅 **Kalender** | Monat mit KW, heute markiert, Feiertage (Hamburg) | lokal berechnet |
| 🌊 **Tide St. Pauli** | Pegel live, Flut/Ebbe, nächstes Hoch-/Niedrigwasser (ca.), Kurve ±12 h, Sturmflut-Hinweis | [WSV PEGELONLINE](https://www.pegelonline.wsv.de) (DL-DE Zero 2.0) |
| 📊 **System** | Prozessor, Speicher, Akku, Speicherplatz, WLAN (einzeln abwählbar) | lokal |
| ⚓ **Moin-Spruch** | Ein norddeutscher Spruch pro Tag | lokal |
| 📝 **Notiz** | Eigener Text mit Überschrift | lokal |

Ab Werk sind Uhr, Wetter, Kalender und Tide rechts gestapelt. Apps-Kachel im Dock → **Nordlicht Widgets**: Widgets an- und abhaken,
**Neu anordnen**, **Ort** fürs Wetter, Feiertage und die Menüleiste (Wetter, CPU/RAM).

> **Zur Tide:** PEGELONLINE liefert nur Messwerte, keine Vorhersage. Die amtlichen Vorhersagen des BSH sind gebührenpflichtig. Die Zeiten für das nächste Hoch- und Niedrigwasser werden deshalb aus dem gemessenen Tideverlauf geschätzt (± ca. 20–30 min, bei Wind und Oberwasser auch mehr). **Keine Navigationshilfe.** Amtlich ist der [Gezeitenkalender des BSH](https://gezeiten.bsh.de).

Im Terminal:

```bash
nordlicht-widgets --widgets uhr wetter tide system   # Auswahl
nordlicht-widgets --ort "Lübeck"                     # Wetter-Ort (Widget + Menüleiste)
nordlicht-widgets --menueleiste last an              # CPU/RAM oben anzeigen
nordlicht-widgets --aus | --an | --status
```

Technik: Jedes Widget ist ein eigenes, rahmenloses GTK-Fenster, gezeichnet mit Cairo/Pango (`/usr/local/lib/nordlicht/widgets/host.py`). Lage, Größe und Stil stehen in `~/.config/nordlicht/widgets.json`, die Daten holt `daten.py` im Hintergrund nach `~/.cache/nordlicht/widgets/`. Die Grundfarben pro Look stehen als `WIDGET_*`-Schlüssel in der `.look`-Datei.

## ⚓ Das Kontor – Apps an Bord holen

Beim ersten Start **mit Persistenz** wählst du Apps direkt im Einrichtungsassistenten. Später findest du das Kontor im Dock oder im Willkommen-Fenster.

1. **Ladung wählen:**

   | Ladung | Für wen | Inhalt |
   |---|---|---|
   | ⛵ **Jolle** | Klein & flink | PDF, Passwörter, VLC, LocalSend, btop |
   | 🚤 **Kutter** | Der Alltag | Jolle + Thunderbird, LibreOffice, GIMP, Signal, Scanner … |
   | 🧭 **Lotse** | IT & Admins | Remmina, PuTTY, Wireshark, Nmap, Podman, VSCodium, Git, draw.io … |
   | 🚢 **Containerschiff** | Alles | Der komplette Open-Source-Katalog |
   | ✍️ **Selbst packen** | | Leere Liste |

2. **Anpassen:** Haken setzen oder entfernen. Bereits installierte Apps sind mit „✓ an Bord“ markiert.
3. **„Leinen los!“** Die Installation läuft sichtbar im Terminal.

**🛒 App-Store:** Wer lieber stöbert als ankreuzt, holt sich im Kontor den Eintrag **„App-Store“** (GNOME Software, ca. 230 Pakete). Danach gibt es einen grafischen Store mit Suche, Screenshots und Updates für Debian- und Flathub-Apps. Er ist optional, damit das Grundsystem schlank bleibt.

Quellen: Debian (apt) und, für Signal, Element, Telegram, LocalSend, VSCodium und draw.io, **Flathub**.
Ohne Persistenz warnt das Kontor, weil alles nach dem Neustart wieder weg wäre.

**Eigene Apps ergänzen:** eine Zeile in `…/usr/share/nordlicht/kontor/katalog.tsv` (Felder mit Tab getrennt):
```
id   Kategorie   Name   Beschreibung   apt|flatpak   Pakete-oder-Flatpak-ID   J/K/L
```
Ohne GUI geht's auch: `sudo nordlicht-kontor-install vlc keepassxc` bzw. `nordlicht-kontor-install --liste`.

### 🤖 Claude
Im Kontor gibt es unter „KI · nicht Open Source“ die **offiziellen** Anthropic-Pakete. Keins davon ist vorausgewählt:

| Eintrag | Was | Hinweis |
|---|---|---|
| **Claude Desktop (Beta)** | App mit Chat, Cowork und Claude Code | ca. 700 MB. Chat geht mit kostenlosem Konto, Code und Cowork brauchen ein bezahltes Abo |
| **Claude Code** | Claude im Terminal (`claude`) | braucht ein bezahltes Abo oder einen API-Zugang |
| **Cowork-Unterstützung** | QEMU/KVM für Cowork | braucht Hardware-Virtualisierung, danach einmal ab- und wieder anmelden |

Installiert wird aus den offiziellen apt-Paketquellen von Anthropic (`downloads.claude.ai`), genau wie in der
[Doku](https://code.claude.com/docs/en/desktop-linux) beschrieben. Updates kommen danach mit `sudo apt update && sudo apt upgrade`.
Der Signaturschlüssel liegt geprüft im Image (Fingerprint `31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE`).
Nordlicht startet Claude Desktop immer mit dem GNOME-Schlüsselbund als Passwortspeicher
(`--password-store=gnome-libsecret`, Hülle `/usr/local/bin/claude-desktop`) – unter XFCE erkennt die App ihn
nicht von selbst.

---

## 6. Erweitern

### Fertige Extras
| Extra | Inhalt |
|---|---|
| `flatpak` | Flatpak + Flathub, also Zugriff auf tausende Apps |
| `office` | LibreOffice Writer, Calc, Impress auf Deutsch |
| `entwickler` | git, gcc/make, Python, ssh, rsync, jq, tmux |
| `whitesur` | Theme & Icons im macOS-Big-Sur-Stil (wird beim Build von GitHub geladen) |

### Eigenes Modul
```bash
mkdir extras/medien
printf 'vlc\ngimp\n' > extras/medien/packages.list
EXTRAS="medien flatpak" ./build-docker.sh
```
Ein Modul kann außerdem ein `hook.chroot`-Skript (läuft beim Build im System) und einen `includes/`-Ordner
(Dateien landen 1:1 im System) mitbringen. Details findest du in `extras/README.md`.

### Basis anpassen
| Was | Wo |
|---|---|
| Pakete | `config/package-lists/*.list.chroot` |
| Desktop-Look (Panel, Fenster, Theme) | `config/includes.chroot_after_packages/etc/skel/.config/xfce4/…` |
| Dock-Inhalt | `…/etc/dconf/db/local.d/00-nordlicht` + `…/etc/skel/.config/plank/dock1/launchers/` |
| Hintergrundbilder | `paket/nordlicht-desktop/usr/share/backgrounds/nordlicht/` (Standard: `elbnacht.jpg`) |
| App-Katalog fürs Kontor | `paket/nordlicht-desktop/usr/share/nordlicht/kontor/katalog.tsv` |
| Looks & Theme-Farben | `paket/nordlicht-desktop/usr/share/nordlicht/looks/`, `…/themes/`, `…/usr/local/lib/nordlicht/hanse-theme.py` |
| Widgets | `paket/nordlicht-desktop/usr/local/lib/nordlicht/widgets/` |
| Nordlicht-Fenster (Willkommen, Kontor, Looks, Widgets, Bildschirm) | `paket/nordlicht-desktop/usr/local/lib/nordlicht/ui/` – gemeinsame GTK-Bausteine in `nlui.py` |
| Einmalige Umstellungen nach Updates | `paket/nordlicht-desktop/usr/local/lib/nordlicht/umstellen.sh` (läuft nur, wenn sich die Paketversion geändert hat) |
| Bootmenü (Bild, Einträge, Timeout) | `config/nordlicht-splash.png` + `config/hooks/normal/0200-nordlicht-boot.hook.binary` |
| Boot-Parameter (Sprache, Tastatur, Benutzer) | `BOOTAPPEND` in `build.sh` |
| System-Einstellungen beim Build | `config/hooks/normal/0100-nordlicht.hook.chroot` |
| Eigene Tools | `paket/nordlicht-desktop/usr/local/bin/` bzw. `…/usr/local/sbin/` |

> Alles unter `paket/nordlicht-desktop/` wird zum Paket **nordlicht-desktop** und kommt per Update auf die Sticks (siehe [Updates](#-updates)). Der Kernel kommt über die Datei `KERNEL` (Paket `nordlicht-kernel`). Was unter `config/` liegt (Grund-Paketliste, Bootmenü des ISOs, Vorgaben für neue Benutzer), ändert sich nur mit einem neuen ISO – neue Programme oder Einstellungen lassen sich aber jederzeit über das Paket nachliefern.

## 🔒 Sicherheit

**Ohne Persistenz** ist Nordlicht ein offenes Live-System: Anmeldung ohne Passwort, `sudo`
ohne Rückfrage – praktisch zum Ausprobieren, nach dem Neustart ist alles wieder frisch. Solange der Stick
offen ist, weist das Willkommen-Fenster darauf hin und bietet „Jetzt absichern“ an.

**Mit Persistenz** wird Nordlicht dein Alltagssystem – und abgesichert:

| Schutz | Was passiert |
|---|---|
| 🔐 **Verschlüsselte Persistenz** | „Persistenz einrichten“ legt die Partition mit **LUKS2** an. Beim Start fragt Nordlicht nach der Passphrase (deutsche Mac-Tastatur, auch die interne T2-Tastatur). Ohne sie ist ein verlorener Stick nicht lesbar. **Vergessen = Daten weg.** |
| 🔑 **Passwort** | Beim ersten Start mit Persistenz fragt der Einrichtungsassistent danach (später: *Passwort & Bildschirmsperre*): danach fragen Anmeldung, `sudo`, Updates und Kontor nach dem Passwort. |
| 🔐 **Schlüsselbund** | GNOME Keyring ist Standard: Passwörter von Browsern, WLAN, Mail & Co. liegen verschlüsselt im Schlüsselbund und werden bei der Anmeldung mit deinem Passwort entsperrt. Verwalten: Apps-Kachel im Dock → *Passwörter und Schlüssel* (Seahorse). Passwort ändern mit `passwd`, dann zieht der Schlüsselbund mit. |
| 🖥️ **Bildschirmsperre** | sperrt beim Zuklappen, im Ruhezustand und nach 5–30 Minuten Inaktivität. |
| 🧱 **Firewall** | eingehend zu, ausgehend offen. LocalSend & Syncthing sind nur erreichbar, wenn die App installiert ist **und** du das Netz unter *Heimnetz* (`nordlicht-heimnetz`) als „Zuhause“ markiert hast – und auch dann nur aus dem eigenen Subnetz. Eigene Freigaben: `/etc/nordlicht/firewall.d/*.nft` |
| 📦 **Paketquellen** | Nordlicht-Updates signiert; die T2-Quelle darf nur T2-Pakete liefern (Signed-By + Pinning); Debian über HTTPS. |
| 📡 **Datenschutz** | eigene Zufalls-MAC pro WLAN; Bluetooth startet aus. |

Nachträglich: *Willkommen → 🔒 Passwort & Bildschirmsperre* bzw. `nordlicht-sicherheit`.
Status der Grundeinstellungen: `nordlicht-haerten --pruefen`.

Auf der SSD installiert ist die Nordlicht-Partition ebenfalls mit LUKS2 verschlüsselt; Passwort,
Bildschirmsperre und `sudo` mit Passwort sind dort von Anfang an eingerichtet.
Beim Start fragt Nordlicht vor dem Desktop nach dem Passwort – beim Tippen erscheinen keine Zeichen.
Auf T2-Macs lädt ein eigener initramfs-Baustein (`/usr/share/initramfs-tools/scripts/init-premount/nordlicht-t2-tastatur`)
die interne Tastatur schon vor dieser Abfrage.

> **Grenzen (ehrlich):** Auf T2-Macs muss Secure Boot aus sein (der T2-Kernel ist nicht signiert) –
> den Stick also nicht unbeaufsichtigt liegen lassen; ein Firmware-Passwort im Startsicherheitsdienstprogramm
> schützt zusätzlich. AppArmor-Profile schaltet Debian auf Live-Systemen bewusst ab. Kernel und `/boot`
> liegen unverschlüsselt (auf dem Stick auf der Boot-Partition, auf der SSD auf „Nordlicht Boot“).

## 🔄 Updates

Nordlicht OS aktualisiert sich über **eine** Stelle: Apps-Kachel im Dock → **Nordlicht aktualisieren**
(oder im Willkommen-Fenster „🔄 Nordlicht aktualisieren“). Einmal am Tag schaut das System
selbst nach und zeigt einen Hinweis „Updates verfügbar“ mit dem Knopf *Jetzt aktualisieren*.

| Was | Woher | Wie |
|---|---|---|
| Debian 13, Sicherheitsupdates | deb.debian.org, security.debian.org | apt |
| T2-Pakete (Audio, Touch Bar, Lüfter, Firmware-Tool) | t2linux-Paketquelle | apt |
| Claude Desktop / Claude Code (falls installiert) | Anthropic-Paketquellen | apt |
| **Nordlicht selbst** (Looks, Themes, Widgets, Kontor, Willkommen, Updater) | **https://andrei67x.github.io/nordlicht-os/apt** | apt, Paket `nordlicht-desktop` |
| **Kernel** (T2-Kernel + passender Broadcom-WLAN-Treiber) | **dieselbe Nordlicht-Paketquelle** | apt, Paket `nordlicht-kernel` |
| Flatpak-Apps | Flathub | flatpak |

Im Terminal geht dasselbe mit `sudo apt update && sudo apt full-upgrade` (plus `flatpak update`)
oder `nordlicht-aktualisieren --cli`.

**Gut zu wissen:**
- **Nur mit Persistenz** bleiben Updates erhalten. Ohne Persistenz gelten sie bis zum Neustart.
- **Neue Kernel – ohne neu zu flashen** *(ab 0.8.0)*. Der ISO-Teil des Sticks ist schreibgeschützt; deshalb legt
  „Persistenz einrichten“ zusätzlich eine kleine **Boot-Partition `NLBOOT`** an. Kommt ein neuer Kernel,
  kopiert Nordlicht ihn samt initramfs dorthin (`nordlicht-bootpartition`), und das Bootmenü des Sticks
  startet ihn von dort. Auf der SSD installiert läuft es ganz normal über `/boot` und GRUB.
- **Sicher zurück:** Ein neuer Kernel gilt erst als gut, wenn Nordlicht damit einmal bis zum Desktop
  gekommen ist. Bleibt er hängen, startet beim nächsten Einschalten automatisch wieder der vorherige,
  und Nordlicht meldet sich mit einem Hinweis. Der Kernel, mit dem der Stick geflasht wurde, bleibt
  immer im Untermenü *Original vom Stick*.
- **Kernel nur im Doppelpack:** Den Kernel liefert Nordlicht selbst aus (Paket `nordlicht-kernel`), zusammen
  mit dem dafür gebauten WLAN-Treiber `wl` für ältere Macs. Ein Kernel, für den der Treiber nicht baut,
  wird gar nicht erst veröffentlicht.
- **Sticks vor 0.8.0** haben keine Boot-Partition: Dort bleibt der Kernel des ISOs (festgehalten), alles andere
  kommt weiter per Update. Einmal mit 0.8.0 neu flashen, dann nie wieder.
- **Persistenz wächst:** Jede aktualisierte Datei landet als Kopie in der Persistenz. Der Updater prüft vorher
  den Platz (mind. 700 MB) und leert danach den Paket-Cache. Nach vielen Monaten ist ein frisches ISO die
  aufgeräumtere Lösung. Vorher den Persönlichen Ordner sichern, Etcher überschreibt den ganzen Stick.
- **Abschalten:** `sudo systemctl mask nordlicht-paketquelle` und `/etc/apt/sources.list.d/nordlicht.sources` löschen.
- Sticks mit Nordlicht **vor 0.6.0** kennen die Paketquelle noch nicht: einmal mit 0.6.0 neu flashen.

### So kommt ein Update zu allen Sticks

1. Etwas unter `paket/nordlicht-desktop/` ändern (z.B. einen Look) und auf GitHub nach `main` pushen.
2. Der Workflow **„Nordlicht-Paket & Updates veröffentlichen“** (`.github/workflows/paket.yml`) baut das Paket
   (`VERSION-<Laufnummer>`, z.B. `0.8.6-14`), signiert die Paketquelle und stellt sie auf GitHub Pages.
3. Die Sticks finden das Update beim nächsten Nachsehen.

**Neuer Kernel:** In der Datei `KERNEL` die Version eintragen (z.B. `6.18.68-1 1` – Kernel aus dem
t2linux-Repo, dahinter die Nordlicht-Revision) und pushen. Der Workflow baut `nordlicht-kernel` und den
WLAN-Treiber dazu (`paket/kernel-pakete.sh`); baut der Treiber nicht, schlägt der Workflow fehl und
nichts wird ausgeliefert. Das ISO nimmt beim nächsten Bau automatisch denselben Kernel.

Einmalige Einrichtung für einen eigenen Fork: Repo mit **SHA-1**-Objektformat anlegen,
unter *Settings → Secrets and variables → Actions* den privaten Signaturschlüssel als
`NORDLICHT_GPG_KEY` hinterlegen und unter *Settings → Pages* als Quelle **GitHub Actions** wählen.

**Sicherheit:** Die Paketquelle ist mit einem eigenen Schlüssel signiert
(Fingerprint `90DE 8909 423E 226B C9E8  0654 B003 C93D 6ABE 0337`). apt lehnt Pakete ohne gültige Signatur ab.
Der private Schlüssel ist nicht im Repository; der Build bekommt ihn als verschlüsseltes GitHub-Secret.

---

## Projektstruktur
```
nordlicht-os/
├── build.sh                 # Haupt-Build (live-build)
├── build-docker.sh          # Build im Container – für macOS & Linux
├── make-usb-macos.sh        # ISO auf Stick schreiben (macOS)
├── make-usb-linux.sh        # ISO + Persistenz auf Stick (Linux)
├── VERSION
├── KERNEL                   # T2-Kernel, den ISO und Updates ausliefern
├── LICENSE                  # MIT
├── config/                  # live-build-Konfiguration
│   ├── archives/            # t2linux-Paketquelle (Schlüssel)
│   ├── package-lists/       # Paketlisten
│   ├── hooks/normal/        # Setup-Skripte im Image
│   ├── includes.chroot_before_packages/   # T2-Module ins initramfs
│   └── includes.chroot_after_packages/    # Systemvorgaben (Panel, Dock, Anmeldung, udev)
├── paket/                   # Paket nordlicht-desktop + Update-Paketquelle
│   ├── nordlicht-desktop/   # Looks, Themes, Widgets, Kontor, Updater, Wallpaper …
│   ├── build-deb.sh         # baut das .deb (erzeugt dabei die Themes)
│   ├── kernel-pakete.sh     # baut nordlicht-kernel + WLAN-Treiber wl
│   ├── repo-bauen.sh        # baut die signierte apt-Paketquelle
│   ├── paketquelle.conf     # Adresse + Fingerprint der Paketquelle
│   └── nordlicht-archive-keyring.asc      # öffentlicher Signaturschlüssel
├── src/wallpapers/          # SVG-Quellen der Hintergründe
├── extras/                  # optionale Module
└── .github/workflows/       # ISO bauen (build-iso.yml), Updates veröffentlichen (paket.yml)
```

## Lizenz

Nordlicht OS ist **Open Source** unter der [MIT-Lizenz](LICENSE): Build-Skripte, Konfiguration, die Werkzeuge
im Paket `nordlicht-desktop`, Wallpaper und Doku darfst du frei nutzen, ändern und weitergeben.

Was im fertigen Image steckt, behält seine eigene Lizenz: Debian-Pakete (meist GPL), die aus *arc-theme*
erzeugten Nordlicht-Themes (GPL-3.0), Papirus-Icons (GPL-3.0), Space Grotesk und IBM Plex (OFL),
der t2linux-Kernel (GPL-2.0). Das Nordlicht-Icon-Pack ist eigenes Werk und steht wie der Rest unter MIT.
**Nicht** offen ist die Hardware-Firmware (WLAN von Broadcom/Realtek, Intel-Microcode, Sound, die
T2-WLAN-Firmware aus macOS) – ohne sie gäbe es auf Macs kein WLAN. Details: [LICENSE](LICENSE).

## Gut zu wissen
- **Ein „EFI Boot“:** live-build legt normalerweise eine GPT *und* eine Apple Partition Map an. Macs zeigen die EFI-Partition dann doppelt. Nordlicht baut das ISO ohne Apple Partition Map (`config/nordlicht-xorriso`), seit 0.3.1.
- **T2-Treiber** laden nur auf T2-Macs (udev-Regel `90-nordlicht-t2.rules`), Macs ohne T2 starten deshalb ohne Fehlermeldungen.
- **Ruhezustand** (Deckel zu) ist auf T2-Macs unter Linux noch wackelig. Fahr den Mac im Zweifel lieber herunter.
- **Touch ID** und der **Hybrid-Grafikwechsel** des 16" funktionieren nicht. Es läuft die AMD-GPU.
  Eine **eGPU** über Thunderbolt wird per `bolt` freigegeben (Einstellungen → Thunderbolt).
- **Schwarzer Bildschirm beim Booten?** Im Bootmenü „Grafik-Notfallmodus (nomodeset)“ wählen.
- **Schreibt der Stick langsam?** Ein USB-3-Stick mit guter 4K-Schreibrate macht den größten Unterschied.
- T2-Treiber, Kernel und Firmware-Tool stammen vom Community-Projekt [t2linux.org](https://wiki.t2linux.org).
