#!/usr/bin/python3
"""Nordlicht Widgets – Datenabruf.

  daten.py wetter   Wetter für den eingestellten Ort (Open-Meteo, sonst met.no)
  daten.py tide     Pegel Hamburg St. Pauli (PEGELONLINE, WSV) + HW/NW-Schätzung
  daten.py wlan     Verbundenes WLAN (NetworkManager)
  daten.py ort NAME Ort suchen (Open-Meteo Geocoding), gibt NAME|LAT|LON|LAND aus

Ergebnisse landen als einfache SCHLÜSSEL=Wert-Dateien in
~/.cache/nordlicht/widgets/, die das Lua-Skript der Seitenleiste liest.
Ohne Internet bleiben die alten Werte stehen, es wird nur "fehler=" gesetzt.
"""
import json
import math
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "nordlicht" / "widgets"
CONF = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "nordlicht" / "widgets.conf"
def _version():
    """Version des installierten Pakets (wächst mit Updates), sonst die des ISOs."""
    try:
        import subprocess
        v = subprocess.run(["dpkg-query", "-W", "-f=${Version}", "nordlicht-desktop"],
                           capture_output=True, text=True, timeout=5).stdout.strip()
        if v:
            return v.split("-")[0]
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        for z in open("/etc/nordlicht-release", encoding="utf-8"):
            if z.startswith("VERSION="):
                return z.split("=", 1)[1].strip().strip('"') or "dev"
    except OSError:
        pass
    return "dev"


# met.no verlangt eine eindeutige Kennung mit Kontakt – sonst drohen Sperren
UA = f"NordlichtOS/{_version()} (nordlicht-widgets; +https://github.com/andrei67x/nordlicht-os)"
PEGEL_UUID = "d488c5cc-4de9-4631-8ce1-0db0e700b546"   # HAMBURG ST. PAULI, Elbe km 623,1
PEGEL_API = "https://www.pegelonline.wsv.de/webservices/rest-api/v2/stations/" + PEGEL_UUID
TIDE_PERIODE = timedelta(hours=12, minutes=25)        # halbtägige Mondgezeit (M2)


# ------------------------------------------------------------- Hilfen ---
def holen(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def lies_conf():
    conf = {}
    try:
        for zeile in CONF.read_text(encoding="utf-8").splitlines():
            if "=" in zeile and not zeile.lstrip().startswith("#"):
                k, v = zeile.split("=", 1)
                conf[k.strip()] = v.strip().strip('"')
    except OSError:
        pass
    return conf


def schreibe(name, werte):
    CACHE.mkdir(parents=True, exist_ok=True)
    werte = dict(werte)
    werte.setdefault("stand", int(time.time()))
    text = "".join(f"{k}={str(v).replace(chr(10), ' ')}\n" for k, v in werte.items())
    tmp = CACHE / (name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(CACHE / (name + ".txt"))


def fehler(name, meldung):
    """Alte Daten behalten, nur Fehler + Zeitpunkt vermerken."""
    alt = {}
    p = CACHE / (name + ".txt")
    try:
        for zeile in p.read_text(encoding="utf-8").splitlines():
            if "=" in zeile:
                k, v = zeile.split("=", 1)
                alt[k] = v
    except OSError:
        pass
    alt["fehler"] = meldung
    alt["versuch"] = int(time.time())
    alt.setdefault("stand", 0)
    schreibe(name, alt)


def ortszeit(ts):
    return datetime.fromtimestamp(ts).astimezone()


# --------------------------------------------- Sonnenauf-/-untergang ---
def sonne(tag, lat, lon):
    """NOAA-Näherung, Ergebnis als lokale datetime (auf ~1-2 min genau)."""
    n = tag.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dekl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    phi = math.radians(lat)
    cos_ha = (math.cos(math.radians(90.833)) / (math.cos(phi) * math.cos(dekl))
              - math.tan(phi) * math.tan(dekl))
    if not -1 <= cos_ha <= 1:
        return None, None
    ha = math.degrees(math.acos(cos_ha))
    mitte = datetime(tag.year, tag.month, tag.day, tzinfo=timezone.utc)
    auf = mitte + timedelta(minutes=720 - 4 * (lon + ha) - eqt)
    unter = mitte + timedelta(minutes=720 - 4 * (lon - ha) - eqt)
    return auf.astimezone(), unter.astimezone()


# --------------------------------------------------------------- Wetter ---
# WMO-Code -> (Art fürs Symbol, deutscher Text)
WMO = {
    0: ("klar", "Klar"), 1: ("heiter", "Überwiegend klar"), 2: ("wolkig", "Teils bewölkt"),
    3: ("bedeckt", "Bedeckt"), 45: ("nebel", "Nebel"), 48: ("nebel", "Raureif-Nebel"),
    51: ("niesel", "Leichter Niesel"), 53: ("niesel", "Nieselregen"), 55: ("niesel", "Starker Niesel"),
    56: ("niesel", "Gefrierender Niesel"), 57: ("niesel", "Gefrierender Niesel"),
    61: ("regen", "Leichter Regen"), 63: ("regen", "Regen"), 65: ("regen", "Starker Regen"),
    66: ("regen", "Gefrierender Regen"), 67: ("regen", "Gefrierender Regen"),
    71: ("schnee", "Leichter Schneefall"), 73: ("schnee", "Schneefall"), 75: ("schnee", "Starker Schneefall"),
    77: ("schnee", "Schneegriesel"), 80: ("schauer", "Regenschauer"), 81: ("schauer", "Regenschauer"),
    82: ("schauer", "Heftige Schauer"), 85: ("schnee", "Schneeschauer"), 86: ("schnee", "Schneeschauer"),
    95: ("gewitter", "Gewitter"), 96: ("gewitter", "Gewitter mit Hagel"), 99: ("gewitter", "Gewitter mit Hagel"),
}
# met.no symbol_code (ohne _day/_night) -> WMO-Code
METNO = {
    "clearsky": 0, "fair": 1, "partlycloudy": 2, "cloudy": 3, "fog": 45,
    "lightrain": 61, "rain": 63, "heavyrain": 65, "lightrainshowers": 80, "rainshowers": 81,
    "heavyrainshowers": 82, "lightsleet": 66, "sleet": 66, "heavysleet": 67,
    "lightsleetshowers": 85, "sleetshowers": 85, "heavysleetshowers": 86,
    "lightsnow": 71, "snow": 73, "heavysnow": 75, "lightsnowshowers": 85, "snowshowers": 85,
    "heavysnowshowers": 86,
}
WIND_RICHTUNG = ["N", "NO", "O", "SO", "S", "SW", "W", "NW"]
TAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def wmo_aus_metno(sym):
    basis = sym.split("_")[0]
    if "thunder" in basis:
        return 95
    return METNO.get(basis, 3)


def wetter_open_meteo(lat, lon):
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 4,
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,"
                   "wind_direction_10m,relative_humidity_2m,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
    })
    d = holen("https://api.open-meteo.com/v1/forecast?" + q)
    if d.get("error"):
        raise RuntimeError(d.get("reason", "Open-Meteo-Fehler"))
    c, t = d["current"], d["daily"]
    tage = []
    for i, tag in enumerate(t["time"]):
        tage.append((date.fromisoformat(tag), t["weather_code"][i], t["temperature_2m_max"][i],
                     t["temperature_2m_min"][i], (t.get("precipitation_probability_max") or [None] * 9)[i]))
    return {
        "temp": c["temperature_2m"], "gefuehlt": c["apparent_temperature"], "code": c["weather_code"],
        "wind": c["wind_speed_10m"], "windrichtung": c["wind_direction_10m"],
        "feuchte": c["relative_humidity_2m"], "tag": c.get("is_day", 1),
    }, tage, "Open-Meteo.com"


def wetter_metno(lat, lon):
    d = holen(f"https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={lat:.4f}&lon={lon:.4f}")
    ts = d["properties"]["timeseries"]
    jetzt = ts[0]
    det = jetzt["data"]["instant"]["details"]
    sym = (jetzt["data"].get("next_1_hours") or jetzt["data"].get("next_6_hours"))["summary"]["symbol_code"]
    temp = det["air_temperature"]
    wind = det.get("wind_speed", 0) * 3.6
    # gefühlte Temperatur (Windchill/sonst Lufttemperatur)
    gef = temp
    if temp <= 10 and wind > 4.8:
        gef = 13.12 + 0.6215 * temp - 11.37 * wind ** 0.16 + 0.3965 * temp * wind ** 0.16
    tage = {}
    for e in ts:
        t = datetime.fromisoformat(e["time"].replace("Z", "+00:00")).astimezone()
        v = e["data"]["instant"]["details"]["air_temperature"]
        lo, hi, code = tage.get(t.date(), (v, v, None))
        n6 = e["data"].get("next_6_hours")
        if n6 and 10 <= t.hour <= 14 and code is None:
            code = wmo_aus_metno(n6["summary"]["symbol_code"])
        tage[t.date()] = (min(lo, v), max(hi, v), code)
    liste = []
    for tag in sorted(tage)[:4]:
        lo, hi, code = tage[tag]
        liste.append((tag, code if code is not None else 3, hi, lo, None))
    return {
        "temp": temp, "gefuehlt": round(gef, 1), "code": wmo_aus_metno(sym), "wind": round(wind),
        "windrichtung": det.get("wind_from_direction", 0), "feuchte": det.get("relative_humidity", 0),
        "tag": 0 if sym.endswith("_night") else 1,
    }, liste, "MET Norway"


def wetter():
    conf = lies_conf()
    lat = float(conf.get("ORT_LAT", "53.5511"))
    lon = float(conf.get("ORT_LON", "9.9937"))
    ort = conf.get("ORT_NAME", "Hamburg")
    try:
        try:
            jetzt, tage, quelle = wetter_open_meteo(lat, lon)
        except Exception:
            jetzt, tage, quelle = wetter_metno(lat, lon)
    except Exception as e:
        fehler("wetter", f"Keine Verbindung ({type(e).__name__})")
        return 1
    art, text = WMO.get(jetzt["code"], ("bedeckt", "Bewölkt"))
    auf, unter = sonne(date.today(), lat, lon)
    w = {
        "ort": ort, "quelle": quelle, "fehler": "",
        "temp": round(jetzt["temp"]), "gefuehlt": round(jetzt["gefuehlt"]),
        "art": art, "text": text, "tag": jetzt["tag"],
        "wind": round(jetzt["wind"]), "windrichtung": WIND_RICHTUNG[int((jetzt["windrichtung"] + 22.5) % 360 // 45)],
        "feuchte": round(jetzt["feuchte"]),
        "aufgang": auf.strftime("%H:%M") if auf else "–", "untergang": unter.strftime("%H:%M") if unter else "–",
    }
    for i, (tag, code, hi, lo, regen) in enumerate(tage[:4]):
        w[f"t{i}_name"] = "Heute" if i == 0 else TAGE[tag.weekday()]
        w[f"t{i}_art"] = WMO.get(code, ("bedeckt", ""))[0]
        w[f"t{i}_max"] = round(hi)
        w[f"t{i}_min"] = round(lo)
        w[f"t{i}_regen"] = "" if regen is None else int(regen)
    schreibe("wetter", w)
    return 0


def ort_suchen(name):
    q = urllib.parse.urlencode({"name": name, "count": 5, "language": "de", "format": "json"})
    try:
        d = holen("https://geocoding-api.open-meteo.com/v1/search?" + q)
    except Exception as e:
        print(f"FEHLER|{type(e).__name__}", file=sys.stderr)
        return 1
    for r in d.get("results", []):
        region = r.get("admin1") or ""
        print(f"{r['name']}|{r['latitude']:.4f}|{r['longitude']:.4f}|{region}, {r.get('country', '')}")
    return 0


# ----------------------------------------------------------------- Tide ---
def glaetten(werte, fenster=15):
    out, summe, q = [], 0.0, []
    for v in werte:
        q.append(v)
        summe += v
        if len(q) > fenster:
            summe -= q.pop(0)
        out.append(summe / len(q))
    # Verzögerung ausgleichen (gleitendes Mittel hinkt fenster/2 hinterher)
    versatz = fenster // 2
    return out[versatz:] + [out[-1]] * versatz


def extrema(zeiten, werte, abstand=timedelta(hours=3, minutes=30)):
    """Lokale Hoch-/Tiefpunkte, die im Umkreis von 'abstand' extrem sind."""
    hw, nw = [], []
    n = len(werte)
    j0 = 0
    for i in range(n):
        while zeiten[i] - zeiten[j0] > abstand:
            j0 += 1
        j1 = i
        while j1 + 1 < n and zeiten[j1 + 1] - zeiten[i] <= abstand:
            j1 += 1
        if zeiten[i] - zeiten[0] < abstand or zeiten[-1] - zeiten[i] < abstand:
            continue    # am Rand nicht sicher
        fenster = werte[j0:j1 + 1]
        if werte[i] == max(fenster) and (not hw or zeiten[i] - hw[-1][0] > abstand):
            hw.append((zeiten[i], werte[i]))
        if werte[i] == min(fenster) and (not nw or zeiten[i] - nw[-1][0] > abstand):
            nw.append((zeiten[i], werte[i]))
    return hw, nw


def wert_um(zeiten, werte, t):
    """Wert zur Zeit t (nächster Messpunkt, linear interpoliert)."""
    if t <= zeiten[0]:
        return werte[0]
    if t >= zeiten[-1]:
        return werte[-1]
    lo, hi = 0, len(zeiten) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if zeiten[m] <= t:
            lo = m
        else:
            hi = m
    span = (zeiten[hi] - zeiten[lo]).total_seconds() or 1
    a = (t - zeiten[lo]).total_seconds() / span
    return werte[lo] + (werte[hi] - werte[lo]) * a


def naechstes(liste, jetzt):
    if not liste:
        return None
    if len(liste) >= 2:
        abst = [(b[0] - a[0]) for a, b in zip(liste, liste[1:])]
        periode = sum(abst, timedelta()) / len(abst)
        if not timedelta(hours=11) < periode < timedelta(hours=14):
            periode = TIDE_PERIODE
    else:
        periode = TIDE_PERIODE
    t = liste[-1][0] + periode
    while t < jetzt:
        t += periode
    return t


def tide():
    try:
        mess = holen(PEGEL_API + "/W/measurements.json?start=P2D", timeout=20)
        info = holen(PEGEL_API + ".json?includeTimeseries=true&includeCharacteristicValues=true")
    except Exception as e:
        fehler("tide", f"Keine Verbindung ({type(e).__name__})")
        return 1
    if len(mess) < 600:
        fehler("tide", "Zu wenige Messwerte")
        return 1
    zeiten = [datetime.fromisoformat(m["timestamp"]) for m in mess]
    roh = [float(m["value"]) for m in mess]
    werte = glaetten(roh)
    kenn = {c["shortname"]: c["value"] for t in info.get("timeseries", [])
            for c in t.get("characteristicValues", [])}
    mthw, mtnw = kenn.get("MThw", 711), kenn.get("MTnw", 347)
    jetzt = zeiten[-1]
    aktuell = roh[-1]
    vor15 = wert_um(zeiten, werte, jetzt - timedelta(minutes=15))
    trend = werte[-1] - vor15
    hw, nw = extrema(zeiten, werte)
    n_hw, n_nw = naechstes(hw, jetzt), naechstes(nw, jetzt)

    # Kurve: letzte 12 h gemessen, nächste 12 h aus der Tide davor (12 h 25 min zurück)
    schritt = timedelta(minutes=15)
    vergangen = [wert_um(zeiten, werte, jetzt - timedelta(hours=12) + i * schritt) for i in range(49)]
    prognose = [wert_um(zeiten, werte, jetzt + i * schritt - TIDE_PERIODE) for i in range(49)]
    # Prognose an den aktuellen Stand anschließen (Versatz läuft über 3 h aus)
    versatz = werte[-1] - prognose[0]
    prognose = [v + versatz * max(0.0, 1 - i / 12) for i, v in enumerate(prognose)]

    stufe = ""
    if aktuell >= mthw + 350:
        stufe = "Sehr schwere Sturmflut"
    elif aktuell >= mthw + 250:
        stufe = "Schwere Sturmflut"
    elif aktuell >= mthw + 150:
        stufe = "Sturmflut"

    fmt = lambda t: t.astimezone().strftime("%H:%M") if t else "–"
    schreibe("tide", {
        "fehler": "", "quelle": "WSV PEGELONLINE",
        "messzeit": fmt(jetzt), "wert": int(round(aktuell)),
        "trend": "steigt" if trend > 4 else ("faellt" if trend < -4 else "kentert"),
        "mthw": int(mthw), "mtnw": int(mtnw), "sturmflut": stufe,
        "letztes_hw": fmt(hw[-1][0]) if hw else "–", "letztes_hw_wert": int(hw[-1][1]) if hw else "",
        "letztes_nw": fmt(nw[-1][0]) if nw else "–", "letztes_nw_wert": int(nw[-1][1]) if nw else "",
        "naechstes_hw": fmt(n_hw), "naechstes_nw": fmt(n_nw),
        "naechstes_hw_epoch": int(n_hw.timestamp()) if n_hw else 0,
        "naechstes_nw_epoch": int(n_nw.timestamp()) if n_nw else 0,
        "kurve_vergangen": ",".join(str(int(v)) for v in vergangen),
        "kurve_prognose": ",".join(str(int(v)) for v in prognose),
    })
    return 0


# ----------------------------------------------------------------- WLAN ---
def wlan():
    try:
        out = subprocess.run(["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi"],
                             capture_output=True, text=True, timeout=8).stdout
    except (OSError, subprocess.TimeoutExpired):
        schreibe("wlan", {"ssid": "", "signal": 0})
        return 1
    for zeile in out.splitlines():
        teile = zeile.replace("\\:", "\0").split(":")
        if len(teile) >= 3 and teile[0] in ("yes", "ja"):
            schreibe("wlan", {"ssid": teile[1].replace("\0", ":"), "signal": teile[2] or 0})
            return 0
    schreibe("wlan", {"ssid": "", "signal": 0})
    return 0


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    art = argv[0]
    if art == "ort":
        return ort_suchen(" ".join(argv[1:]))
    funktion = {"wetter": wetter, "tide": tide, "wlan": wlan}.get(art)
    if not funktion:
        print(__doc__)
        return 2
    # Nicht doppelt laufen lassen
    CACHE.mkdir(parents=True, exist_ok=True)
    sperre = CACHE / f".{art}.lock"
    try:
        if time.time() - sperre.stat().st_mtime < 90:
            return 0
    except OSError:
        pass
    sperre.touch()
    try:
        return funktion()
    finally:
        sperre.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
