--[[ Nordlicht Widgets – Seitenleiste (Conky + Cairo)

Zeichnet die Karten Uhr, Wetter, Kalender, Tide, System und Moin-Spruch
untereinander. Farben, Rundungen und Schrift kommen vom aktiven Look
(nordlicht-widgets schreibt sie nach ~/.cache/nordlicht/widgets/laufzeit.conf).
Daten holt daten.py im Hintergrund, hier wird nur gelesen und gezeichnet.
]]
require 'cairo'
pcall(require, 'cairo_xlib')

local HOME = os.getenv('HOME') or ''
local CACHE = (os.getenv('XDG_CACHE_HOME') or (HOME .. '/.cache')) .. '/nordlicht/widgets/'
local DATEN = '/usr/local/lib/nordlicht/widgets/daten.py'

-- Höhen der Karten bei Skala 1 (Breite 300)
HOEHE = { uhr = 112, wetter = 196, kalender = 226, tide = 206, system = 150, spruch = 84 }
local ABSTAND = 12

local K = {}          -- Laufzeit-Konfiguration
local D = {}          -- Daten-Cache je Art
local angefragt = {}  -- letzter Abruf-Start je Art
local S = 1           -- Skalierung

-- --------------------------------------------------------- Einlesen ---
local function lies_kv(pfad)
  local t = {}
  local f = io.open(pfad, 'r')
  if not f then return nil end
  for zeile in f:lines() do
    local k, v = zeile:match('^%s*([%w_]+)%s*=%s*(.-)%s*$')
    if k and not zeile:match('^%s*#') then t[k] = v:gsub('^"(.*)"$', '%1') end
  end
  f:close()
  return t
end

local function farbe(hex, standard)
  hex = (hex or ''):gsub('#', '')
  if #hex ~= 6 then hex = (standard or '#ffffff'):gsub('#', '') end
  return tonumber(hex:sub(1, 2), 16) / 255, tonumber(hex:sub(3, 4), 16) / 255, tonumber(hex:sub(5, 6), 16) / 255
end

local function lade_konfig()
  K = lies_kv(CACHE .. 'laufzeit.conf') or {}
  S = tonumber(K.SKALA or '1') or 1
  K.liste = {}
  for w in (K.WIDGETS or 'uhr wetter kalender tide'):gmatch('%S+') do
    if HOEHE[w] then table.insert(K.liste, w) end
  end
  K.karte = { farbe(K.KARTE, '#122b45') }
  K.alpha = tonumber(K.DECKKRAFT or '0.8') or 0.8
  K.text = { farbe(K.TEXT, '#f5f6f7') }
  K.matt = { farbe(K.GEDAEMPFT, '#9fb3c8') }
  K.akzent = { farbe(K.AKZENT, '#4f9be0') }
  K.warn = { farbe('#e5534b') }
  K.linie = (K.LINIE and #K.LINIE == 7) and { farbe(K.LINIE) } or nil
  K.rand = tonumber(K.RAND or '0') or 0
  K.radius = tonumber(K.RADIUS or '14') or 14
  K.schrift = K.SCHRIFT or 'Inter'
end

-- ------------------------------------------------------- Zeichnen ---
local cr, ext

local function rgba(c, a) cairo_set_source_rgba(cr, c[1], c[2], c[3], a or 1) end

local function rrect(x, y, w, h, r)
  r = math.min(r, h / 2, w / 2)
  if r <= 0.5 then cairo_rectangle(cr, x, y, w, h) return end
  cairo_new_sub_path(cr)
  cairo_arc(cr, x + w - r, y + r, r, -math.pi / 2, 0)
  cairo_arc(cr, x + w - r, y + h - r, r, 0, math.pi / 2)
  cairo_arc(cr, x + r, y + h - r, r, math.pi / 2, math.pi)
  cairo_arc(cr, x + r, y + r, r, math.pi, 3 * math.pi / 2)
  cairo_close_path(cr)
end

local function schrift(groesse, fett)
  cairo_select_font_face(cr, K.schrift, CAIRO_FONT_SLANT_NORMAL,
    fett and CAIRO_FONT_WEIGHT_BOLD or CAIRO_FONT_WEIGHT_NORMAL)
  cairo_set_font_size(cr, groesse * S)
end

local function breite(txt)
  cairo_text_extents(cr, txt, ext)
  return ext.x_advance
end

-- Text in eine Breite einpassen: erst bis 72 % verkleinern, dann mit „…“ kürzen
local function einpassen(txt, groesse, fett, maxb)
  schrift(groesse, fett)
  local w = breite(txt)
  if not maxb or maxb <= 0 or w <= maxb then return txt, w end
  local faktor = math.max(0.72, maxb / w)
  cairo_set_font_size(cr, groesse * S * faktor)
  w = breite(txt)
  if w <= maxb then return txt, w end
  local zeichen = {}
  for z in txt:gmatch('[%z\1-\127\194-\244][\128-\191]*') do table.insert(zeichen, z) end
  while #zeichen > 1 do
    table.remove(zeichen)
    local probe = table.concat(zeichen):gsub('[%s·,]+$', '') .. '…'
    w = breite(probe)
    if w <= maxb then return probe, w end
  end
  return '…', breite('…')
end

-- ausrichtung: 'l', 'r', 'm'; maxb: höchstens so breit (sonst kleiner/gekürzt)
local function text(x, y, txt, groesse, fett, c, ausrichtung, a, maxb)
  txt = tostring(txt or '')
  local w
  txt, w = einpassen(txt, groesse, fett, maxb)
  if ausrichtung == 'r' then x = x - w elseif ausrichtung == 'm' then x = x - w / 2 end
  rgba(c or K.text, a)
  cairo_move_to(cr, x, y)
  cairo_show_text(cr, txt)
  return w
end

local function kopf(x, y, w, links, rechts)
  -- kleine, gesperrte Überschrift wie bei macOS-Widgets
  local rb = 0
  if rechts and rechts ~= '' then
    rb = text(x + w, y, rechts, 10.5, false, K.matt, 'r', 1, w * 0.4) + 10 * S
  end
  local t = links:upper()
  local zeichen = {}
  for z in t:gmatch('[%z\1-\127\194-\244][\128-\191]*') do table.insert(zeichen, z) end
  -- Sperrung und Größe so wählen, dass die Überschrift neben den rechten Teil passt
  local frei = w - rb
  local groesse, sperr = 10.5, 0.9
  for _ = 1, 6 do
    schrift(groesse, true)
    local gesamt = 0
    for _, z in ipairs(zeichen) do gesamt = gesamt + breite(z) + sperr * S end
    if gesamt <= frei then break end
    if sperr > 0 then sperr = 0 else groesse = groesse * 0.92 end
  end
  rgba(K.matt)
  local cx = x
  for _, z in ipairs(zeichen) do
    if cx + breite(z) > x + frei then break end
    cairo_move_to(cr, cx, y)
    cairo_show_text(cr, z)
    cx = cx + breite(z) + sperr * S
  end
end

local function karte(x, y, w, h)
  -- weicher Schatten
  for i = 3, 1, -1 do
    rrect(x - i * S * 0.6, y - i * S * 0.2 + 2 * S, w + i * S * 1.2, h + i * S * 0.8, (K.radius + i) * S)
    cairo_set_source_rgba(cr, 0, 0, 0, 0.05)
    cairo_fill(cr)
  end
  rrect(x, y, w, h, K.radius * S)
  rgba(K.karte, K.alpha)
  cairo_fill_preserve(cr)
  if K.rand > 0 then
    cairo_set_line_width(cr, 1 * S)
    cairo_set_source_rgba(cr, 1, 1, 1, K.rand)
    cairo_stroke(cr)
  else
    cairo_new_path(cr)
  end
  if K.linie then   -- Hafen: Messing-Linie oben
    rgba(K.linie)
    cairo_rectangle(cr, x, y, w, 2 * S)
    cairo_fill(cr)
  end
end

-- --------------------------------------------------- Wettersymbole ---
local function sonne_symbol(cx, cy, r, c)
  rgba(c)
  cairo_arc(cr, cx, cy, r * 0.42, 0, 2 * math.pi)
  cairo_fill(cr)
  cairo_set_line_width(cr, r * 0.11)
  cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND)
  for i = 0, 7 do
    local a = i * math.pi / 4
    cairo_move_to(cr, cx + math.cos(a) * r * 0.62, cy + math.sin(a) * r * 0.62)
    cairo_line_to(cr, cx + math.cos(a) * r * 0.88, cy + math.sin(a) * r * 0.88)
  end
  cairo_stroke(cr)
end

local function mond_symbol(cx, cy, r, c)
  rgba(c)
  cairo_arc(cr, cx, cy, r * 0.55, 0, 2 * math.pi)
  cairo_arc_negative(cr, cx + r * 0.28, cy - r * 0.18, r * 0.45, 2 * math.pi, 0)
  cairo_set_fill_rule(cr, CAIRO_FILL_RULE_EVEN_ODD)
  cairo_fill(cr)
  cairo_set_fill_rule(cr, CAIRO_FILL_RULE_WINDING)
end

local function wolke_symbol(cx, cy, r, c, a)
  rgba(c, a)
  cairo_new_path(cr)
  cairo_arc(cr, cx - r * 0.38, cy + r * 0.12, r * 0.30, 0, 2 * math.pi)
  cairo_new_sub_path(cr)
  cairo_arc(cr, cx + r * 0.02, cy - r * 0.10, r * 0.40, 0, 2 * math.pi)
  cairo_new_sub_path(cr)
  cairo_arc(cr, cx + r * 0.40, cy + r * 0.12, r * 0.30, 0, 2 * math.pi)
  cairo_new_sub_path(cr)
  rrect(cx - r * 0.68, cy + r * 0.05, r * 1.36, r * 0.37, r * 0.18)
  cairo_fill(cr)
end

local function wetter_symbol(art, cx, cy, r, tag)
  local hell = K.text
  local gelb = { 0.98, 0.78, 0.25 }
  if art == 'klar' then
    if tag == '0' then mond_symbol(cx, cy, r, hell) else sonne_symbol(cx, cy, r, gelb) end
  elseif art == 'heiter' or art == 'wolkig' then
    if tag == '0' then mond_symbol(cx - r * 0.3, cy - r * 0.3, r * 0.8, hell)
    else sonne_symbol(cx - r * 0.3, cy - r * 0.3, r * 0.8, gelb) end
    wolke_symbol(cx + r * 0.1, cy + r * 0.15, r * (art == 'heiter' and 0.7 or 0.85), hell, 0.95)
  elseif art == 'nebel' then
    cairo_set_line_width(cr, r * 0.1)
    cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND)
    rgba(hell, 0.85)
    for i = -1, 1 do
      cairo_move_to(cr, cx - r * 0.7 + (i == 0 and r * 0.15 or 0), cy + i * r * 0.3)
      cairo_line_to(cr, cx + r * 0.7, cy + i * r * 0.3)
    end
    cairo_stroke(cr)
  else
    wolke_symbol(cx, cy - r * 0.18, r, hell, art == 'bedeckt' and 0.9 or 1)
    cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND)
    if art == 'regen' or art == 'schauer' or art == 'niesel' then
      rgba(K.akzent)
      cairo_set_line_width(cr, r * (art == 'niesel' and 0.07 or 0.1))
      for i = -1, 1 do
        local x0 = cx + i * r * 0.32
        cairo_move_to(cr, x0, cy + r * 0.45)
        cairo_line_to(cr, x0 - r * 0.1, cy + r * (art == 'niesel' and 0.62 or 0.78))
      end
      cairo_stroke(cr)
    elseif art == 'schnee' then
      rgba(hell)
      for i = -1, 1 do
        cairo_arc(cr, cx + i * r * 0.32, cy + r * 0.62, r * 0.08, 0, 2 * math.pi)
        cairo_fill(cr)
      end
    elseif art == 'gewitter' then
      rgba({ 0.98, 0.78, 0.25 })
      cairo_move_to(cr, cx + r * 0.05, cy + r * 0.3)
      cairo_line_to(cr, cx - r * 0.18, cy + r * 0.66)
      cairo_line_to(cr, cx + r * 0.02, cy + r * 0.62)
      cairo_line_to(cr, cx - r * 0.12, cy + r * 0.95)
      cairo_line_to(cr, cx + r * 0.25, cy + r * 0.5)
      cairo_line_to(cr, cx + r * 0.05, cy + r * 0.54)
      cairo_close_path(cr)
      cairo_fill(cr)
    end
  end
end

-- ------------------------------------------------------- Kalender ---
local MONATE = { 'Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August',
                 'September', 'Oktober', 'November', 'Dezember' }
local WOCHENTAGE = { 'Sonntag', 'Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag' }

local function tage_im_monat(j, m) return os.date('*t', os.time({ year = j, month = m + 1, day = 0, hour = 12 })).day end

local function iso_kw(j, m, t)
  local zeit = os.time({ year = j, month = m, day = t, hour = 12 })
  local wt = (tonumber(os.date('%w', zeit)) + 6) % 7          -- Mo = 0
  local donnerstag = zeit + (3 - wt) * 86400
  local dj = os.date('*t', donnerstag)
  local erster = os.time({ year = dj.year, month = 1, day = 1, hour = 12 })
  return math.floor((donnerstag - erster) / 86400 / 7) + 1
end

local function ostern(j)
  local a, b, c = j % 19, math.floor(j / 100), j % 100
  local d, e = math.floor(b / 4), b % 4
  local f = math.floor((b + 8) / 25)
  local g = math.floor((b - f + 1) / 3)
  local h = (19 * a + b - d - g + 15) % 30
  local i, k = math.floor(c / 4), c % 4
  local l = (32 + 2 * e + 2 * i - h - k) % 7
  local m = math.floor((a + 11 * h + 22 * l) / 451)
  local monat = math.floor((h + l - 7 * m + 114) / 31)
  local tag = ((h + l - 7 * m + 114) % 31) + 1
  return os.time({ year = j, month = monat, day = tag, hour = 12 })
end

local feiertag_cache = {}
local function feiertage(j)
  if feiertag_cache[j] then return feiertag_cache[j] end
  local f = {}
  local function fest(m, t, name) f[string.format('%02d-%02d', m, t)] = name end
  local function beweglich(versatz, name)
    f[os.date('%m-%d', ostern(j) + versatz * 86400)] = name
  end
  if (K.FEIERTAGE or 'HH') ~= 'aus' then
    fest(1, 1, 'Neujahr'); fest(5, 1, 'Tag der Arbeit'); fest(10, 3, 'Tag der Deutschen Einheit')
    fest(10, 31, 'Reformationstag'); fest(12, 25, '1. Weihnachtstag'); fest(12, 26, '2. Weihnachtstag')
    beweglich(-2, 'Karfreitag'); beweglich(1, 'Ostermontag'); beweglich(39, 'Christi Himmelfahrt')
    beweglich(50, 'Pfingstmontag')
  end
  feiertag_cache[j] = f
  return f
end

-- ---------------------------------------------------------- Daten ---
local function daten(art, intervall)
  local d = lies_kv(CACHE .. art .. '.txt')
  local jetzt = os.time()
  local stand = d and tonumber(d.stand) or 0
  local versuch = d and tonumber(d.versuch or '0') or 0
  if jetzt - stand > intervall and jetzt - math.max(versuch, angefragt[art] or 0) > 120 then
    angefragt[art] = jetzt
    os.execute('python3 -I ' .. DATEN .. ' ' .. art .. ' >/dev/null 2>&1 &')
  end
  D[art] = d or {}
  return D[art]
end

local function offline(x, y, w, d, was)
  if d.fehler and d.fehler ~= '' then
    text(x, y + 66 * S, 'Gerade offline', 15, true, K.text, 'l', 1, w)
    text(x, y + 88 * S, was .. ' kommen automatisch,', 12, false, K.matt, 'l', 1, w)
    text(x, y + 105 * S, 'sobald Internet da ist.', 12, false, K.matt, 'l', 1, w)
  else
    text(x, y + 66 * S, 'Lade ' .. was .. ' …', 13, false, K.matt, 'l', 1, w)
  end
end

local function zahl(s) return (tostring(s or ''):gsub('%-', '−')) end

-- ---------------------------------------------------------- Karten ---
local function karte_uhr(x, y, w, h)
  local t = os.date('*t')
  local p = 16 * S
  text(x + p, y + 54 * S, os.date('%H:%M'), 44, true, K.text, 'l', 1, w - 2 * p - 60 * S)
  local wt = WOCHENTAGE[t.wday]
  text(x + p, y + 78 * S, string.format('%s, %d. %s', wt, t.day, MONATE[t.month]), 13.5, false, K.text, 'l', 1, w - 2 * p)
  text(x + w - p, y + 26 * S, 'KW ' .. iso_kw(t.year, t.month, t.day), 11, true, K.akzent, 'r')
  local wd = D.wetter or {}
  if wd.aufgang then
    local sb = text(x + p, y + 99 * S, '↑ ' .. wd.aufgang .. '   ↓ ' .. wd.untergang, 11, false, K.matt)
    local f = feiertage(t.year)[string.format('%02d-%02d', t.month, t.day)]
    if f then text(x + w - p, y + 99 * S, f, 11, true, K.akzent, 'r', 1, w - 2 * p - sb - 10 * S) end
  end
end

local function umbrechen(txt, maxb, groesse, fett)
  schrift(groesse, fett)
  local zeilen, z = {}, ''
  for wort in txt:gmatch('%S+') do
    local probe = (z == '') and wort or (z .. ' ' .. wort)
    if breite(probe) > maxb and z ~= '' then table.insert(zeilen, z); z = wort else z = probe end
  end
  if z ~= '' then table.insert(zeilen, z) end
  return zeilen
end

local function karte_wetter(x, y, w, h)
  local d = daten('wetter', 900)
  local p = 16 * S
  kopf(x + p, y + 24 * S, w - 2 * p, 'Wetter · ' .. (d.ort or K.ORT_NAME or 'Hamburg'),
    (d.fehler and d.fehler ~= '') and 'offline' or '')
  if not d.temp then
    offline(x + p, y, w - 2 * p, d, 'Wetterdaten')
    return
  end
  wetter_symbol(d.art, x + p + 28 * S, y + 64 * S, 28 * S, d.tag)
  local tb = text(x + p + 68 * S, y + 78 * S, zahl(d.temp) .. '°', 38, true, K.text)
  local tx = x + w - p
  local rb = w - 2 * p - 68 * S - tb - 12 * S
  -- lange Beschreibung lieber umbrechen als winzig machen
  local beschr = d.text or ''
  schrift(13, true)
  local z1, z2
  if breite(beschr) > rb * 1.12 then
    local zl = umbrechen(beschr, rb, 12, true)
    if #zl >= 2 then z1, z2 = zl[1], table.concat(zl, ' ', 2) end
  end
  if z1 then
    text(tx, y + 46 * S, z1, 12, true, K.text, 'r', 1, rb)
    text(tx, y + 61 * S, z2, 12, true, K.text, 'r', 1, rb)
    text(tx, y + 77 * S, 'gefühlt ' .. zahl(d.gefuehlt) .. '°', 11, false, K.matt, 'r', 1, rb)
    text(tx, y + 92 * S, (d.wind or '–') .. ' km/h ' .. (d.windrichtung or ''), 11, false, K.matt, 'r', 1, rb)
  else
    text(tx, y + 52 * S, beschr, 13, true, K.text, 'r', 1, rb)
    text(tx, y + 70 * S, 'gefühlt ' .. zahl(d.gefuehlt) .. '°', 11.5, false, K.matt, 'r', 1, rb)
    text(tx, y + 86 * S, (d.wind or '–') .. ' km/h ' .. (d.windrichtung or ''), 11.5, false, K.matt, 'r', 1, rb)
  end
  -- Trennlinie und 4 Tage
  rgba(K.matt, 0.25)
  cairo_rectangle(cr, x + p, y + 104 * S, w - 2 * p, 1 * S)
  cairo_fill(cr)
  local sw = (w - 2 * p) / 4
  for i = 0, 3 do
    local cx = x + p + sw * i + sw / 2
    text(cx, y + 124 * S, d['t' .. i .. '_name'] or '', 11, i == 0, i == 0 and K.text or K.matt, 'm', 1, sw - 4 * S)
    wetter_symbol(d['t' .. i .. '_art'], cx, y + 142 * S, 11 * S, '1')
    text(cx, y + 172 * S, zahl(d['t' .. i .. '_max']) .. '°', 11.5, true, K.text, 'm')
    text(cx, y + 186 * S, zahl(d['t' .. i .. '_min']) .. '°', 10.5, false, K.matt, 'm')
  end
end

local function karte_kalender(x, y, w, h)
  local t = os.date('*t')
  local p = 14 * S
  kopf(x + p + 2 * S, y + 24 * S, w - 2 * p - 2 * S, MONATE[t.month] .. ' ' .. t.year)
  local kw_b = 26 * S
  local zw = (w - 2 * p - kw_b) / 7
  local zh = 25 * S
  local oben = y + 46 * S
  local namen = { 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So' }
  text(x + p + kw_b / 2, oben, 'KW', 9.5, true, K.matt, 'm', 0.7)
  for i = 1, 7 do
    text(x + p + kw_b + zw * (i - 0.5), oben, namen[i], 10, true, i >= 6 and K.akzent or K.matt, 'm')
  end
  local erster = os.time({ year = t.year, month = t.month, day = 1, hour = 12 })
  local spalte = (tonumber(os.date('%w', erster)) + 6) % 7
  local zeile = 0
  local ft = feiertage(t.year)
  local naechster
  for tag = 1, tage_im_monat(t.year, t.month) do
    local cx = x + p + kw_b + zw * (spalte + 0.5)
    local cy = oben + zh * (zeile + 1)
    if spalte == 0 or tag == 1 then
      text(x + p + kw_b / 2, cy, iso_kw(t.year, t.month, tag), 9.5, false, K.matt, 'm', 0.7)
    end
    local name = ft[string.format('%02d-%02d', t.month, tag)]
    if tag == t.day then
      rrect(cx - 12 * S, cy - 16.5 * S, 24 * S, 22 * S, math.min(K.radius, 11) * S)
      rgba(K.akzent)
      cairo_fill(cr)
      text(cx, cy, tag, 12, true, K.karte, 'm')
    else
      local c = (spalte >= 5 or name) and K.akzent or K.text
      text(cx, cy, tag, 12, name ~= nil, c, 'm', tag < t.day and 0.55 or 1)
    end
    if name then
      if tag >= t.day and not naechster then naechster = { tag, name } end
      rgba(K.akzent)
      cairo_arc(cr, cx, cy + 5 * S, 1.6 * S, 0, 2 * math.pi)
      cairo_fill(cr)
    end
    spalte = spalte + 1
    if spalte == 7 then spalte = 0; zeile = zeile + 1 end
  end
  if naechster then
    text(x + p + 2 * S, y + h - 12 * S, string.format('%s · %d. %s', naechster[2], naechster[1], MONATE[t.month]),
      10.5, false, K.matt, 'l', 1, w - 2 * p - 4 * S)
  end
end

local function kurve(werte_txt)
  local t = {}
  for v in (werte_txt or ''):gmatch('[-%d]+') do table.insert(t, tonumber(v)) end
  return t
end

local function karte_tide(x, y, w, h)
  local d = daten('tide', 300)
  local p = 16 * S
  kopf(x + p, y + 24 * S, w - 2 * p, 'Tide · St. Pauli', d.messzeit and ('Pegel ' .. d.messzeit) or '')
  if not d.wert then
    offline(x + p, y, w - 2 * p, d, 'Pegeldaten')
    return
  end
  local wert = tonumber(d.wert) or 0
  local innen = w - 2 * p
  -- Zeile 1: Pegel groß + Pfeil links, Zustand rechts (bekommt nur den Rest)
  local wbr = text(x + p, y + 62 * S, string.format('%.2f', wert / 100):gsub('%.', ',') .. ' m', 30, true, K.text,
    'l', 1, innen * 0.55)
  local pfeil, wort = '→', 'Stauwasser'
  if d.trend == 'steigt' then pfeil, wort = '↗', 'Flut · auflaufend'
  elseif d.trend == 'faellt' then pfeil, wort = '↘', 'Ebbe · ablaufend' end
  local pb = text(x + p + wbr + 6 * S, y + 62 * S, pfeil, 22, true, K.akzent)
  text(x + w - p, y + 56 * S, wort, 12, true, K.akzent, 'r', 1, innen - wbr - pb - 18 * S)
  -- Zeile 2: nächstes Ereignis zuerst, eigene Zeile über die volle Breite
  local jetzt = os.time()
  local hw_e, nw_e = tonumber(d.naechstes_hw_epoch) or 0, tonumber(d.naechstes_nw_epoch) or 0
  local function bis(e)
    local m = math.floor((e - jetzt) / 60)
    if m < -20 then return '' end
    if m <= 20 then return ' (jetzt)' end
    return string.format(' (in %d:%02d h)', m // 60, m % 60)
  end
  local zeile
  if hw_e > 0 and (nw_e == 0 or hw_e < nw_e) then
    zeile = 'HW ca. ' .. d.naechstes_hw .. bis(hw_e) .. ' · danach NW ' .. (d.naechstes_nw or '–')
  else
    zeile = 'NW ca. ' .. (d.naechstes_nw or '–') .. bis(nw_e) .. ' · danach HW ' .. (d.naechstes_hw or '–')
  end
  if d.sturmflut and d.sturmflut ~= '' then
    rrect(x + p, y + 70 * S, innen, 19 * S, math.min(K.radius, 6) * S)
    rgba(K.warn)
    cairo_fill(cr)
    text(x + w / 2, y + 83.5 * S, 'Achtung: ' .. d.sturmflut .. ' (Messwert)', 11, true, { 1, 1, 1 }, 'm', 1,
      innen - 12 * S)
  else
    text(x + p, y + 84 * S, zeile, 11, false, K.matt, 'l', 1, innen)
  end
  -- Kurve: 12 h gemessen | 12 h geschätzt
  local gx, gy, gw, gh = x + p, y + 98 * S, w - 2 * p, 66 * S
  local alt, neu = kurve(d.kurve_vergangen), kurve(d.kurve_prognose)
  if #alt > 2 and #neu > 2 then
    local lo, hi = math.min(tonumber(d.mtnw) or 350, wert) - 40, math.max(tonumber(d.mthw) or 710, wert) + 40
    for _, v in ipairs(alt) do lo, hi = math.min(lo, v - 20), math.max(hi, v + 20) end
    for _, v in ipairs(neu) do lo, hi = math.min(lo, v - 20), math.max(hi, v + 20) end
    local function py(v) return gy + gh - (v - lo) / (hi - lo) * gh end
    local mitte = gx + gw / 2
    -- Mittelwerte als feine Linien
    rgba(K.matt, 0.35)
    for _, mw in ipairs({ tonumber(d.mthw) or 711, tonumber(d.mtnw) or 347 }) do
      for sx = gx, gx + gw, 6 * S do
        cairo_rectangle(cr, sx, py(mw), 3 * S, 1 * S)
      end
    end
    cairo_fill(cr)
    -- gemessen, mit Verlauf darunter
    local n = #alt
    cairo_move_to(cr, gx, py(alt[1]))
    for i = 2, n do cairo_line_to(cr, gx + (i - 1) / (n - 1) * gw / 2, py(alt[i])) end
    cairo_line_to(cr, mitte, gy + gh)
    cairo_line_to(cr, gx, gy + gh)
    cairo_close_path(cr)
    local pat = cairo_pattern_create_linear(0, gy, 0, gy + gh)
    cairo_pattern_add_color_stop_rgba(pat, 0, K.akzent[1], K.akzent[2], K.akzent[3], 0.35)
    cairo_pattern_add_color_stop_rgba(pat, 1, K.akzent[1], K.akzent[2], K.akzent[3], 0.02)
    cairo_set_source(cr, pat)
    cairo_fill(cr)
    cairo_pattern_destroy(pat)
    cairo_move_to(cr, gx, py(alt[1]))
    for i = 2, n do cairo_line_to(cr, gx + (i - 1) / (n - 1) * gw / 2, py(alt[i])) end
    rgba(K.akzent)
    cairo_set_line_width(cr, 2 * S)
    cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND)
    cairo_stroke(cr)
    -- geschätzt: gepunktet
    local m = #neu
    rgba(K.text, 0.55)
    for i = 1, m, 2 do
      cairo_arc(cr, mitte + (i - 1) / (m - 1) * gw / 2, py(neu[i]), 1.2 * S, 0, 2 * math.pi)
      cairo_fill(cr)
    end
    -- jetzt
    rgba(K.text, 0.3)
    cairo_rectangle(cr, mitte - 0.5 * S, gy, 1 * S, gh)
    cairo_fill(cr)
    rgba(K.akzent)
    cairo_arc(cr, mitte, py(alt[n]), 4 * S, 0, 2 * math.pi)
    cairo_fill(cr)
    rgba(K.karte)
    cairo_arc(cr, mitte, py(alt[n]), 1.8 * S, 0, 2 * math.pi)
    cairo_fill(cr)
    text(gx, gy + gh + 14 * S, '−12 h', 9.5, false, K.matt)
    text(mitte, gy + gh + 14 * S, 'jetzt', 9.5, true, K.matt, 'm')
    text(gx + gw, gy + gh + 14 * S, '+12 h ca.', 9.5, false, K.matt, 'r')
  end
  text(x + p, y + h - 10 * S, 'WSV/PEGELONLINE · Schätzung, keine Navigationshilfe', 8.5, false, K.matt, 'l', 0.75, w - 2 * p)
end

local akku_pfad
local function lies_datei(p)
  local f = io.open(p, 'r')
  if not f then return nil end
  local s = f:read('*l')
  f:close()
  return s
end

local function balken(x, y, w, label, prozent, wert_txt)
  prozent = math.max(0, math.min(100, tonumber(prozent) or 0))
  text(x, y, label, 11.5, false, K.matt)
  text(x + w, y, wert_txt or (math.floor(prozent + 0.5) .. ' %'), 11.5, true, K.text, 'r', 1, 48 * S)
  local bx, bw = x + 78 * S, w - 78 * S - 50 * S
  rrect(bx, y - 7 * S, bw, 6 * S, math.min(K.radius, 3) * S)
  rgba(K.matt, 0.25)
  cairo_fill(cr)
  if prozent > 0 then
    rrect(bx, y - 7 * S, math.max(bw * prozent / 100, 3 * S), 6 * S, math.min(K.radius, 3) * S)
    rgba(prozent > 90 and K.warn or K.akzent)
    cairo_fill(cr)
  end
end

local function karte_system(x, y, w, h)
  local p = 16 * S
  kopf(x + p, y + 24 * S, w - 2 * p, 'System', conky_parse('${uptime_short}') ~= '' and ('läuft ' .. conky_parse('${uptime_short}')) or '')
  local zy = y + 50 * S
  balken(x + p, zy, w - 2 * p, 'Prozessor', conky_parse('${cpu cpu0}'))
  balken(x + p, zy + 22 * S, w - 2 * p, 'Speicher', conky_parse('${memperc}'))
  if akku_pfad == nil then
    akku_pfad = false
    local pipe = io.popen('ls -d /sys/class/power_supply/BAT* 2>/dev/null | head -n1')
    if pipe then
      local p2 = pipe:read('*l')
      pipe:close()
      if p2 and p2 ~= '' then akku_pfad = p2 end
    end
  end
  local naechste = zy + 44 * S
  if akku_pfad then
    local kap = lies_datei(akku_pfad .. '/capacity')
    local st = lies_datei(akku_pfad .. '/status') or ''
    local zus = (st == 'Charging') and ' · lädt' or ''
    balken(x + p, naechste, w - 2 * p, 'Akku', kap, (kap or '–') .. ' %' .. zus)
    naechste = naechste + 22 * S
  end
  balken(x + p, naechste, w - 2 * p, 'Speicherpl.', conky_parse('${fs_used_perc /}'))
  local wl = daten('wlan', 45)
  local ssid = (wl.ssid and wl.ssid ~= '') and wl.ssid or 'kein WLAN'
  text(x + p, y + h - 14 * S, 'WLAN', 11.5, false, K.matt)
  text(x + p + 78 * S, y + h - 14 * S, ssid, 11.5, true, K.text, 'l', 1, w - 2 * p - 78 * S - 34 * S)
  local sig = tonumber(wl.signal) or 0
  for i = 1, 4 do
    local bh = (3 + i * 3) * S
    cairo_rectangle(cr, x + w - p - (5 - i) * 6 * S, y + h - 14 * S - bh, 4 * S, bh)
    rgba(sig >= i * 22 and K.akzent or K.matt, sig >= i * 22 and 1 or 0.3)
    cairo_fill(cr)
  end
end

local SPRUECHE = {
  'Moin! – reicht auch mittags und abends.', 'Wat mutt, dat mutt.', 'Butter bei die Fische!',
  'Nu mal nich so hektisch.', 'Da nich für.', 'Allns kloor?', 'Is\' keen Beinbruch.', 'Kiek mol an.',
  'Schietwetter gibt\'s nicht – nur falsche Kleidung.', 'Ruhig Blut, das wird schon.',
  'Nich lang schnacken, Kopp in\' Nacken.', 'Hummel, Hummel – Mors, Mors!', 'Lütt aber oho.',
}

local function karte_spruch(x, y, w, h)
  local p = 16 * S
  kopf(x + p, y + 24 * S, w - 2 * p, 'Moin · Spruch des Tages')
  local s = SPRUECHE[(tonumber(os.date('%j')) % #SPRUECHE) + 1]
  for i, z in ipairs(umbrechen(s, w - 2 * p, 14, true)) do
    if i > 2 then break end
    text(x + p, y + 26 * S + i * 21 * S, z, 14, true, K.text, 'l', 1, w - 2 * p)
  end
end

local ZEICHNER = { uhr = karte_uhr, wetter = karte_wetter, kalender = karte_kalender,
                   tide = karte_tide, system = karte_system, spruch = karte_spruch }

-- ---------------------------------------------------------- Einstieg ---
function conky_nordlicht()
  if conky_window == nil then return end
  if not K.liste then lade_konfig() end
  local cs = cairo_xlib_surface_create(conky_window.display, conky_window.drawable,
    conky_window.visual, conky_window.width, conky_window.height)
  cr = cairo_create(cs)
  ext = cairo_text_extents_t:create()
  if tolua and tolua.takeownership then tolua.takeownership(ext) end
  cairo_set_antialias(cr, CAIRO_ANTIALIAS_BEST)
  -- Wetterdaten werden auch von der Uhr (Sonnenzeiten) genutzt
  daten('wetter', 900)
  local rand = 6 * S
  local w = conky_window.width - 2 * rand
  local y = rand
  for _, art in ipairs(K.liste) do
    local h = HOEHE[art] * S
    karte(rand, y, w, h)
    local ok, err = pcall(ZEICHNER[art], rand, y, w, h)
    if not ok then text(rand + 16 * S, y + 40 * S, 'Fehler: ' .. tostring(err):sub(1, 40), 10, false, K.warn) end
    y = y + h + ABSTAND * S
  end
  cairo_destroy(cr)
  cairo_surface_destroy(cs)
  cr = nil
end
