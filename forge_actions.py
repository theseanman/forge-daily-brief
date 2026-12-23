#!/usr/bin/env python3
"""
FORGE OS Daily Brief Generator - GITHUB ACTIONS VERSION
No interactive prompts. Reads Welltory/Sleep from data.json.
Fetches weather and calendar automatically.
Saves index.html for GitHub Pages.
Pushes 7-day calendar to JSONBin for Evening Debrief.
"""

import os
import re
import json
import caldav
import vobject
import urllib.request
import urllib.parse
from datetime import datetime, date, timedelta, timezone


import datetime as _dt
import zoneinfo

# ── Timezone fix: all datetime.now() calls use Pacific time ──────────────────
# ── install12: travel override ───────────────────────────────────────────────
# FORGE_TZ / FORGE_LAT / FORGE_LON let the brief follow Sean while he travels.
# With all three UNSET the generated brief is identical to the Richmond build.
# TO REVERSE: delete the repository variables. No code change required.
FORGE_HOME_TZ = "America/Vancouver"
FORGE_TZ_NAME = os.environ.get("FORGE_TZ", "").strip() or FORGE_HOME_TZ
try:
    _FORGE_ZONE = zoneinfo.ZoneInfo(FORGE_TZ_NAME)
except Exception as _tz_err:
    print(f"FORGE_TZ {FORGE_TZ_NAME!r} invalid ({_tz_err}) - falling back to {FORGE_HOME_TZ}")
    FORGE_TZ_NAME = FORGE_HOME_TZ
    _FORGE_ZONE = zoneinfo.ZoneInfo(FORGE_TZ_NAME)
FORGE_TZ_SUFFIX = "" if FORGE_TZ_NAME == FORGE_HOME_TZ else f" \u00b7 {FORGE_TZ_NAME}"
PACIFIC = _FORGE_ZONE

def now_pt():
    """Return current datetime in Pacific time."""
    return _dt.datetime.now(PACIFIC)

def today_pt():
    """Return current date in Pacific time."""
    return _dt.datetime.now(PACIFIC).date()


EPOCH = _dt.date(2026, 1, 1)


def _day_count():
    """Days since a fixed epoch. Advances continuously instead of resetting each Jan 1."""
    return (_dt.date.today() - EPOCH).days


def get_daily_index(list_len):
    if not list_len:
        return 0
    return _day_count() % list_len


# ══════════════════════════════════════════════════════════════════════════════
# CONTENT POOLS — loaded from content/*.json so they can be edited without
# touching this file. A malformed file must never take the brief down: it falls
# back to a minimal built-in set and records a loud error for the banner.
# ══════════════════════════════════════════════════════════════════════════════
CONTENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "content")
POOL_ERRORS = []

_FALLBACKS = {
    "japanese": [{"word": "\u7cbe\u9032 (Shoujin)", "level": "N1",
                  "meaning": "Devoted, disciplined application.",
                  "example": "\u65e5\u3005\u7cbe\u9032\u3092\u91cd\u306d\u308b",
                  "translation": "To apply oneself diligently, day after day."}],
    "colonel": [{"line": "A plan doesn\u2019t come together because it\u2019s clever. "
                         "It comes together because somebody kept showing up.", "tag": "Execution"}],
    "models": [{"name": "Inversion", "origin": "Carl Jacobi",
                "what": "Ask what would guarantee failure, then avoid that.",
                "examples": [], "focus": "Name the three fastest ways to ruin today \u2014 and don\u2019t do those."}],
    "strategy": [{"name": "Distribution Beats Production", "category": "Leverage",
                  "what": "Getting the work to people matters more than making more of it.",
                  "examples": [], "focus": "Name one thing you made this month that nobody saw."}],
}


def load_pool(name):
    """Load content/<name>.json -> list of entries. Never raises."""
    path = os.path.join(CONTENT_DIR, name + ".json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        entries = data.get("entries")
        if not isinstance(entries, list) or not entries:
            raise ValueError("no entries array")
        return entries
    except Exception as e:
        msg = f"{name}.json failed to load: {type(e).__name__}: {e}"
        print("POOL ERROR: " + msg)
        POOL_ERRORS.append(msg)
        return _FALLBACKS.get(name, [{}])


def load_facts():
    """Load content/sports_facts.json. Never raises."""
    path = os.path.join(CONTENT_DIR, "sports_facts.json")
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as e:
        msg = f"sports_facts.json failed to load: {type(e).__name__}: {e}"
        print("POOL ERROR: " + msg)
        POOL_ERRORS.append(msg)
        return {"_meta": {"warn_days": 21, "stale_days": 45}, "teams": [], "fighters": []}


def fact_age_badge(verified_on, meta):
    """Return (days_old, css_class, label) for a verified_on date string."""
    try:
        d = _dt.datetime.strptime(verified_on, "%Y-%m-%d").date()
    except Exception:
        return (9999, "fact-stale", "unverified")
    age = (_dt.date.today() - d).days
    warn = meta.get("warn_days", 21)
    stale = meta.get("stale_days", 45)
    if age >= stale:
        return (age, "fact-stale", f"{age}d old \u2014 CHECK THIS")
    if age >= warn:
        return (age, "fact-warn", f"{age}d old")
    return (age, "fact-fresh", f"{age}d")


JLPT_WORDS = load_pool("japanese")



COLONEL_LINES = load_pool("colonel")
MENTAL_MODELS = load_pool("models")
STRATEGIES = load_pool("strategy")
SPORTS_FACTS = load_facts()


STOIC_QUOTES = [
    {"text": "You have power over your mind, not outside events. Realize this, and you will find strength.", "source": "Marcus Aurelius, Meditations"},
    {"text": "The impediment to action advances action. What stands in the way becomes the way.", "source": "Marcus Aurelius, Meditations"},
    {"text": "Waste no more time arguing what a good man should be. Be one.", "source": "Marcus Aurelius, Meditations"},
    {"text": "If it is not right, do not do it. If it is not true, do not say it.", "source": "Marcus Aurelius, Meditations"},
    {"text": "The best revenge is to be unlike him who performed the injury.", "source": "Marcus Aurelius, Meditations"},
    {"text": "He who knows when he can fight and when he cannot will be victorious.", "source": "Sun Tzu, The Art of War"},
    {"text": "Supreme excellence consists in breaking the enemy's resistance without fighting.", "source": "Sun Tzu, The Art of War"},
    {"text": "In the midst of chaos, there is also opportunity.", "source": "Sun Tzu, The Art of War"},
    {"text": "Do not seek to follow in the footsteps of the wise. Seek what they sought.", "source": "Matsuo Basho"},
    {"text": "There is nothing outside of yourself that can ever enable you to get better, stronger, richer, quicker, or smarter. Everything is within.", "source": "Miyamoto Musashi, The Book of Five Rings"},
    {"text": "Today is victory over yourself of yesterday. Tomorrow is victory over lesser men.", "source": "Miyamoto Musashi"},
    {"text": "Think lightly of yourself and deeply of the world.", "source": "Miyamoto Musashi"},
    {"text": "The man who moves a mountain begins by carrying away small stones.", "source": "Confucius"},
    {"text": "He who has a why to live can bear almost any how.", "source": "Friedrich Nietzsche"},
    {"text": "That which does not kill us makes us stronger.", "source": "Friedrich Nietzsche"},
    {"text": "Whoever fights monsters should see to it that in the process he does not become a monster.", "source": "Friedrich Nietzsche"},
    {"text": "The only way to deal with an unfree world is to become so absolutely free that your very existence is an act of rebellion.", "source": "Albert Camus"},
    {"text": "You must be the change you wish to see in the world.", "source": "Mahatma Gandhi"},
    {"text": "It does not matter how slowly you go as long as you do not stop.", "source": "Confucius"},
    {"text": "Stillness is what creates love. Movement is what creates life. To be still and still moving — that is everything.", "source": "Do Hyun Choe"},
    {"text": "Absorb what is useful, discard what is not, add what is uniquely your own.", "source": "Bruce Lee"},
    {"text": "I fear not the man who has practiced 10,000 kicks once, but I fear the man who has practiced one kick 10,000 times.", "source": "Bruce Lee"},
    {"text": "The more I know, the more I realize I know nothing.", "source": "Socrates"},
    {"text": "An unexamined life is not worth living.", "source": "Socrates"},
    {"text": "We suffer more in imagination than in reality.", "source": "Seneca"},
    {"text": "It is not that I am brave, it is just that I am right.", "source": "David Hackworth"},
    {"text": "Victorious warriors win first and then go to war. Defeated warriors go to war first and then seek to win.", "source": "Sun Tzu"},
    {"text": "The most courageous act is still to think for yourself. Aloud.", "source": "Coco Chanel"},
]


RICHMOND_COORDS = (49.1895, -123.1724)
# install12: FORGE_LAT / FORGE_LON move the weather lookup while travelling.
_forge_lat = os.environ.get("FORGE_LAT", "").strip()
_forge_lon = os.environ.get("FORGE_LON", "").strip()
if _forge_lat and _forge_lon:
    try:
        RICHMOND_COORDS = (float(_forge_lat), float(_forge_lon))
    except ValueError:
        print(f"FORGE_LAT/FORGE_LON not numeric ({_forge_lat!r}, {_forge_lon!r}) - keeping Richmond coords")
print(f"FORGE location: tz={FORGE_TZ_NAME} coords={RICHMOND_COORDS}")
ICLOUD_EMAIL = os.environ.get("ICLOUD_EMAIL", "yoseanreid@icloud.com")
ICLOUD_PASSWORD = os.environ.get("ICLOUD_PASSWORD", "")
JSONBIN_MASTER_KEY = "$2a$10$rs9Sak4dqIbcRvK1M.wAnOkEz1PsUKu.DqrastjCx2npbrJYr3r/2"
JSONBIN_CAL_BIN = "6a277510da38895dfe9d6de0"

def load_user_data():
    """Load Welltory + Sleep data from data.json."""
    try:
        with open("data.json", "r") as f:
            return json.load(f)
    except:
        return {
            "welltory": {"stress": 50, "energy": 50, "health": 50},
            "sleep": {"score": None, "duration": None, "hr_range": None},
            "body_comp": {"weight": None, "body_fat": None, "muscle_mass": None, "bmi": None, "visceral_fat": None}
        }

# -- 7-day forecast (Oct 4 2026) -------------------------------------------
# Replaces the single current-conditions line. Open-Meteo's free endpoint
# serves the daily block from the same call, same coords, no key, no cost.
# RICHMOND_COORDS still honours the FORGE_LAT / FORGE_LON travel override.
# NOTE: no backslash escapes inside f-string braces anywhere below - that
# is a syntax error before Python 3.12, and this file is parsed on a 3.9 Mac
# and run on a 3.11 runner.
WX_EMDASH = "—"
WX_DEGREE = "°"
WX_DROP = "\U0001F4A7"
WX_MIDDOT = "·"

WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle",
    56: "Freezing drizzle", 57: "Heavy freezing drizzle",
    61: "Slight rain", 63: "Rain", 65: "Heavy rain",
    66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Rain showers", 81: "Heavy rain showers", 82: "Violent rain showers",
    85: "Snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm, hail", 99: "Thunderstorm, heavy hail",
}

_COMPASS_16 = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
               "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]


def _wx_esc(s):
    """Minimal HTML escape. Written out rather than importing the stdlib
    html module, which would collide confusingly with the local variable
    named html in generate_html()."""
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _wx_desc(code):
    """WMO code to words. An unrecognised code says so rather than
    guessing 'Cloudy' - the old 9-entry table silently mislabelled snow
    and freezing rain. A wrong label is worse than an honest unknown."""
    if code is None:
        return WX_EMDASH
    try:
        code = int(code)
    except (TypeError, ValueError):
        return WX_EMDASH
    known = WMO_CODES.get(code)
    if known:
        return known
    return "Unknown (code " + str(code) + ")"


def _wx_compass(deg):
    """Bearing in degrees to a 16-point compass label."""
    try:
        deg = float(deg) % 360
    except (TypeError, ValueError):
        return None
    return _COMPASS_16[int((deg + 11.25) // 22.5) % 16]


def _wx_num(v):
    """Open-Meteo sends null for a field it has no value for. Keep None
    distinct from zero - 0% rain and 'no data' must not render alike."""
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def get_weather():
    """Fetch a 7-day forecast for Richmond, BC.

    Returns {"days": [...], "error": str|None}. Each day carries label,
    date, desc, hi, lo, rain, wind, wdir - any of which may be None, and
    the renderer prints an em-dash for those rather than inventing a
    number. On failure "days" is empty and "error" is set, which the card
    shows loudly; nothing here fails silently."""
    out = {"days": [], "error": None}
    try:
        url = (
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=" + str(RICHMOND_COORDS[0]) +
            "&longitude=" + str(RICHMOND_COORDS[1]) +
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max,wind_speed_10m_max,"
            "wind_direction_10m_dominant"
            "&forecast_days=7&temperature_unit=celsius&wind_speed_unit=kmh"
            "&timezone=" + urllib.parse.quote(str(FORGE_TZ_NAME), safe="")
        )
        with urllib.request.urlopen(url, timeout=15) as response:
            data = json.loads(response.read().decode())
        daily = data.get("daily") or {}
        times = daily.get("time") or []
        if not times:
            out["error"] = "Open-Meteo returned no daily block"
            return out
        for idx, day in enumerate(times[:7]):
            def _at(key, _i=idx):
                arr = daily.get(key) or []
                return arr[_i] if _i < len(arr) else None
            try:
                dt = datetime.strptime(str(day), "%Y-%m-%d")
                label = "Today" if idx == 0 else dt.strftime("%a")
            except ValueError:
                label = str(day)
            out["days"].append({
                "label": label,
                "date": str(day),
                "desc": _wx_desc(_at("weather_code")),
                "hi": _wx_num(_at("temperature_2m_max")),
                "lo": _wx_num(_at("temperature_2m_min")),
                "rain": _wx_num(_at("precipitation_probability_max")),
                "wind": _wx_num(_at("wind_speed_10m_max")),
                "wdir": _wx_compass(_at("wind_direction_10m_dominant")),
            })
    except Exception as e:
        import traceback; traceback.print_exc()
        print("Weather fetch failed: " + str(e))
        out["days"] = []
        out["error"] = type(e).__name__ + ": " + str(e)
    return out


def render_weather_card(wx):
    """Build the forecast card's inner HTML - seven rows, today first.

    Inline styles only, deliberately: the stylesheet lives inside an
    f-string where every brace is doubled, and this helper sits outside
    it, so nothing here needs brace-escaping. Colours come from the
    brief's own light-theme variables; the error chip copies the
    sleep-alert pattern (red carried by the chip, never by the letters)
    because pale warning colours are invisible on the orange-amber
    background.

    LAYOUT, decided by rendering it rather than guessing: each day is a
    two-line block, not one flex line. At 390px a single line forces the
    condition to ellipsis - 'Heavy snow' and 'Heavy rain' both truncate
    to 'Hea...', which is a quiet falsehood on a Friday in February. So
    line 1 carries day / high / low / rain%, which align into columns
    down the card, and line 2 gives the condition and wind the full
    width, where even 'Violent rain showers' fits uncut."""
    if not isinstance(wx, dict):
        wx = {"days": [], "error": "forecast data missing"}
    days = wx.get("days") or []
    err = wx.get("error")

    def _temp(v):
        if v is None:
            return WX_EMDASH
        return format(round(v), "g") + WX_DEGREE

    rows = []
    total = len(days)
    for n, d in enumerate(days):
        border = "" if n == total - 1 else "border-bottom:1px solid rgba(13,13,13,0.18);"
        rain = d.get("rain")
        rain_txt = WX_EMDASH if rain is None else format(round(rain), "g") + "%"
        wind = d.get("wind")
        if wind is None:
            wind_txt = WX_EMDASH
        else:
            wind_txt = format(round(wind), "g") + " km/h"
            if d.get("wdir"):
                wind_txt = wind_txt + " " + str(d["wdir"])
        day_weight = "800" if n == 0 else "700"
        label = _wx_esc(d.get("label") or "")
        desc = _wx_esc(d.get("desc") or WX_EMDASH)
        rows.append(
            '<div style="padding:9px 2px 10px;' + border + '">'
            '<div style="display:flex;align-items:baseline;gap:8px;">'
            '<span style="flex:0 0 48px;font-size:15px;font-weight:' + day_weight +
            ';color:var(--text-bright);">' + label + '</span>'
            '<span style="font-size:18px;font-weight:800;color:var(--text-bright);">' +
            _temp(d.get("hi")) + '</span>'
            '<span style="font-size:14px;color:var(--muted);">/ ' +
            _temp(d.get("lo")) + '</span>'
            '<span style="flex:1 1 auto;"></span>'
            '<span style="font-size:15px;font-weight:700;color:#1a5fa8;">' +
            WX_DROP + ' ' + rain_txt + '</span>'
            '</div>'
            '<div style="margin-left:56px;margin-top:2px;font-size:13px;'
            'color:var(--text-light);">' + desc +
            ' <span style="color:var(--muted);">' + WX_MIDDOT + ' ' + wind_txt +
            '</span></div>'
            '</div>'
        )

    chip = ""
    if err:
        chip = (
            '<div style="background:rgba(200,60,60,0.15);'
            'border:2px solid rgba(200,60,60,0.35);border-radius:8px;'
            'padding:10px 12px;margin-bottom:10px;color:var(--text-bright);'
            'font-size:14px;font-weight:700;">FORECAST UNAVAILABLE &mdash; ' +
            _wx_esc(err) + '</div>'
        )

    if not rows:
        if chip:
            return chip
        return ('<div class="mini-card"><div class="mini-detail">'
                'FORECAST UNAVAILABLE &mdash; no days returned</div></div>')
    return (chip + '<div class="mini-card" style="padding:4px 12px;">' +
            "".join(rows) + '</div>')


ZERO_WIDTH_CHARS = "\ufeff\u200b\u200c\u200d\u2060"


def clean_title(s):
    """Remove byte-order marks and zero-width characters from a calendar
    title, then trim surrounding whitespace. School feed events are pasted
    from Word/PDF and carry these invisibly; they break title matching in
    dedupe_events() and can render as stray glyphs."""
    if not s:
        return s
    s = str(s)
    for ch in ZERO_WIDTH_CHARS:
        s = s.replace(ch, "")
    return s.strip()

# Feeds that must always carry at least one FUTURE event. A feed in this list
# that fetches fine and parses fine but holds nothing ahead of today is either
# abandoned upstream or pointing at a rotated link, and says so on the brief.
# Deliberately NOT every feed: a quiet week is normal for some, and a warning
# that cries wolf gets ignored, which is how the Ringette feed died unnoticed.
ICS_ALWAYS_FUTURE = ("Ringette", "Richmond Secondary", "UFC Events", "ONE Championship")

# Feeds where EMPTY is a legitimate state, so the no-events-at-all warning does
# not apply to them. These are appointment calendars: a physio or doctor feed
# with nothing booked returns a valid but empty calendar, which is
# indistinguishable from a rotated link that also returns empty -- so there is
# nothing to detect here, and warning anyway only trains the banner to be
# ignored, which is the exact failure that let the Ringette feed die unnoticed.
# Added Oct 2 2026: the first run of the new check fired three of these as false
# positives and Sean confirmed he has no upcoming medical appointment. A feed on
# this list that genuinely breaks still reports via the fetch-exception path.
ICS_MAY_BE_EMPTY = ("Physio Steveston", "Doctor", "Doctor 2", "Richmond Blundell Physio")


def ics_unfold(raw):
    """RFC5545 line unfolding. A long SUMMARY is split across lines with a
    leading space or tab on the continuation; without this, titles truncate
    mid-word. fetch_ics_structured always did this and fetch_ics_events never
    did, so the same event read correctly in the planner and truncated on the
    brief (RAMP's 'Power Skating 75min. Share ice\\n  with U12B.')."""
    if not raw:
        return raw
    return raw.replace("\r\n", "\n").replace("\n ", "").replace("\n\t", "")


def ics_text_unescape(s):
    """RFC5545 TEXT unescaping: \\n and \\N are newlines, and \\, \\; \\\\ are
    literal characters. Walked one character at a time on purpose — chained
    .replace() calls would re-process their own output and eat a literal
    backslash-n that the feed meant to keep."""
    if not s:
        return s
    s = str(s)
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            nxt = s[i + 1]
            if nxt in ("n", "N"):
                out.append("\n")
                i += 2
                continue
            if nxt in (",", ";", "\\"):
                out.append(nxt)
                i += 2
                continue
        out.append(c)
        i += 1
    return "".join(out)


def format_ics_summary(feed_name, summary, location=""):
    """Turn a feed's raw SUMMARY into one readable calendar line.

    Generic behaviour: unescape, then join the segments with a middot, so a
    multi-line SUMMARY from any feed reads as one line instead of spilling
    literal backslash-n onto the brief.

    Ringette (RAMP) gets a tidier shape because its SUMMARY is a fixed stack:
        Layna Reid / Riptide U12A / Practice / Updated: Share ice with U12B
    becomes
        Layna - U12A Practice . Updated: Share ice with U12B
    Surname and club name are dropped (he knows whose kids they are); the
    note is KEPT because it carries the real detail — shared ice, power
    skating, a changed time. Fewer than three segments falls through to the
    generic join rather than guessing at a shape that is not there."""
    if not summary:
        return summary
    s = ics_text_unescape(summary)
    segs = [clean_title(x) for x in s.split("\n")]
    segs = [x for x in segs if x]
    if not segs:
        return clean_title(summary)
    if feed_name == "Ringette" and len(segs) >= 3:
        _w = segs[0].split()
        who = _w[0] if _w else segs[0]
        _d = segs[1].split()
        div = _d[-1] if _d else segs[1]
        title = u"%s \u2014 %s %s" % (who, div, segs[2])
        # Venue BEFORE the note: which rink and which city is the part that
        # decides what time he leaves the house. Ringette only -- no other
        # feed's titles change.
        _v = venue_label(location)
        if _v:
            title = u"%s \u00b7 %s" % (title, _v)
        note = u" \u00b7 ".join(segs[3:]).strip()
        if note:
            if note.lower().startswith("updated:"):
                note = "Updated: " + note[8:].strip()
            return u"%s \u00b7 %s" % (title, note)
        return title
    return u" \u00b7 ".join(segs)


# Arena -> city, for labelling the Ringette schedule. RAMP's LOCATION field
# carries the venue and sheet name only: no address, no GEO property, nothing
# that names the municipality. So the city has to be looked up here.
#
# VERIFIED Oct 2 2026 against municipal sites (richmond.ca, burnaby.ca,
# vancouver.ca, surrey.ca, delta.ca, tol.ca, abbotsford.ca, coquitlam.ca,
# portcoquitlam.ca, portmoody.ca, nvrc.ca, westvancouver.ca, pittmeadows.ca,
# mapleridge.ca, chilliwack.com), plus nwmha.ca, canlansports.com and
# arena-guide.com. DATED because arenas rename, close and open: Bill Copeland is
# expected to be replaced by the new Burnaby Lake Recreation Complex, and Sardis
# Sports Complex, Scotia Barn and Chilliwack Coliseum are all former names of
# themselves.
#
# Matching is CONTAINS, case-insensitive, LONGEST NEEDLE WINS. Longest-wins is
# load-bearing, not tidiness -- "Moody Park Arena" is in NEW WESTMINSTER, not
# Port Moody, and "Port Coquitlam" must beat "Coquitlam".
#
# DELIBERATELY ABSENT, because a wrong city is worse than an unknown one:
#   "Planet Ice"  - three buildings, in Coquitlam, Delta and Maple Ridge
#   "Canlan"      - North Vancouver, Langley, and Burnaby's Scotia Barn
#   "Winter Club" - Burnaby and North Vancouver
#   "Twin Rinks"  - a former name of rinks in Chilliwack, Langley, Pitt Meadows
#   "Centennial Arena" - White Rock's, but several BC towns have one
# Each of those falls through to the unknown marker instead of being guessed.
VENUE_CITY = (
    # Richmond
    ("richmond ice centre", "Richmond"), ("minoru arena", "Richmond"),
    ("richmond olympic oval", "Richmond"), ("richmond", "Richmond"),
    # Burnaby
    ("bill copeland", "Burnaby"), ("kensington", "Burnaby"),
    ("rosemary brown", "Burnaby"), ("scotia barn", "Burnaby"),
    ("burnaby lake", "Burnaby"), ("burnaby", "Burnaby"),
    # New Westminster -- note Moody Park is HERE, not Port Moody
    ("queen's park arena", "New Westminster"), ("queens park arena", "New Westminster"),
    ("moody park", "New Westminster"), ("new westminster", "New Westminster"),
    # Vancouver
    ("britannia", "Vancouver"), ("hillcrest", "Vancouver"),
    ("kerrisdale", "Vancouver"), ("cyclone taylor", "Vancouver"),
    ("killarney", "Vancouver"), ("kitsilano", "Vancouver"),
    ("trout lake", "Vancouver"), ("sunset", "Vancouver"),
    ("west end", "Vancouver"), ("doug mitchell", "Vancouver"),
    ("thunderbird", "Vancouver"),
    # North and West Vancouver -- both must beat a bare "vancouver" needle,
    # which is why no bare "vancouver" entry exists at all
    ("harry jerome", "North Vancouver"), ("karen magnussen", "North Vancouver"),
    ("north shore", "North Vancouver"), ("north vancouver", "North Vancouver"),
    ("west vancouver", "West Vancouver"),
    # Tri-Cities
    ("poirier", "Coquitlam"), ("planet ice coquitlam", "Coquitlam"),
    ("port coquitlam", "Port Coquitlam"), ("jon baillie", "Port Coquitlam"),
    ("port moody", "Port Moody"), ("coquitlam", "Coquitlam"),
    # Surrey and White Rock
    ("cloverdale", "Surrey"), ("newton arena", "Surrey"),
    ("north surrey", "Surrey"), ("south surrey", "Surrey"),
    ("surrey", "Surrey"), ("white rock", "White Rock"),
    # Delta
    ("ladner", "Delta"), ("sungod", "Delta"), ("tilbury", "Delta"),
    ("north delta", "Delta"), ("south delta", "Delta"),
    ("planet ice delta", "Delta"), ("delta", "Delta"),
    # Langley
    ("george preston", "Langley"), ("aldergrove", "Langley"),
    ("langley", "Langley"),
    # Fraser Valley
    ("matsqui", "Abbotsford"), ("msa arena", "Abbotsford"),
    ("abbotsford", "Abbotsford"), ("sardis", "Chilliwack"),
    ("chilliwack", "Chilliwack"),
    # Ridge Meadows
    ("cam neely", "Maple Ridge"), ("planet ice maple ridge", "Maple Ridge"),
    ("maple ridge", "Maple Ridge"), ("pitt meadows", "Pitt Meadows"),
)


def venue_city(location):
    """City for a venue, by longest containing needle. '' when not in the table."""
    if not location:
        return ""
    low = location.lower()
    best = ""
    best_len = 0
    for needle, city in VENUE_CITY:
        if needle in low and len(needle) > best_len:
            best, best_len = city, len(needle)
    return best


def venue_label(location):
    """The venue as it should read on the brief.

    The city is appended only when the venue's own name does not already say it,
    so 'Richmond Ice Centre Coliseum' is not labelled '(Richmond)'. A venue with
    no table entry is MARKED rather than passed off as fine -- Sean's call, and
    the right one: an unlabelled away game is the silent failure this system
    exists to avoid, and the marker is what prompts adding the arena."""
    loc = clean_title(ics_text_unescape(location))
    if not loc:
        return ""
    city = venue_city(loc)
    if not city:
        return u"%s (city unknown)" % loc
    if city.lower() in loc.lower():
        return loc
    return u"%s (%s)" % (loc, city)


def fetch_events_for_range(calendars, start, end):
    """Fetch and format events for a given date range."""
    all_events = []
    for calendar in calendars:
        _calname = getattr(calendar, "name", None) or "unknown"
        _bad_events = 0
        try:
            events = calendar.date_search(start=start, end=end, expand=True)
            for event in events:
                try:
                    vevent = event.vobject_instance.vevent
                    summary = clean_title(vevent.summary.value) if hasattr(vevent, 'summary') else "Event"
                    dtstart = vevent.dtstart.value
                    if hasattr(dtstart, 'hour'):
                        all_events.append((str(dtstart), f"{dtstart.strftime('%a %b %-d')} · {dtstart.strftime('%-I:%M %p')} — {summary}"))
                    else:
                        all_events.append((str(dtstart), f"{dtstart.strftime('%a %b %-d')} — {summary} (all day)"))
                except Exception:
                    _bad_events += 1
                    continue
        except Exception as e:
            CALENDAR_ERRORS.append(f"iCloud calendar '{_calname}': {type(e).__name__} {e}")
            continue
        if _bad_events:
            CALENDAR_ERRORS.append(f"iCloud calendar '{_calname}': {_bad_events} event(s) unparseable")
    all_events.sort(key=lambda x: x[0])
    return [e[1] for e in all_events]

def _event_minutes(vevent):
    """Length of a timed event in minutes for the Today page, or 0 when the
    event has no usable end. Never raises: a missing end must not cost Sean
    the event itself. Added Dec 15 2026."""
    try:
        if hasattr(vevent, "dtend"):
            span = vevent.dtend.value - vevent.dtstart.value
        elif hasattr(vevent, "duration"):
            span = vevent.duration.value
        else:
            return 0
        mins = int(span.total_seconds() // 60)
        return mins if 0 < mins <= 1440 else 0
    except Exception:
        return 0


def _ics_minutes(start_raw, end_raw):
    """Same, for raw ICS stamps. Both ends must be written the same way (both
    UTC or both local); anything else returns 0 rather than a guess."""
    try:
        if not end_raw or "T" not in start_raw or "T" not in end_raw:
            return 0
        if start_raw.endswith("Z") != end_raw.endswith("Z"):
            return 0
        a = datetime.strptime(start_raw[:15], "%Y%m%dT%H%M%S")
        b = datetime.strptime(end_raw[:15], "%Y%m%dT%H%M%S")
        mins = int((b - a).total_seconds() // 60)
        return mins if 0 < mins <= 1440 else 0
    except Exception:
        return 0


def fetch_events_structured(calendars, start, end):
    """Fetch events as structured list for JSONBin storage."""
    all_events = []
    for calendar in calendars:
        _calname = getattr(calendar, "name", None) or "unknown"
        _bad_events = 0
        try:
            events = calendar.date_search(start=start, end=end, expand=True)
            for event in events:
                try:
                    # A repeating event comes back as ONE item holding every date in
                    # the range. Taking only .vevent kept the first date and dropped
                    # the rest, so tomorrow was missing them (fixed Dec 15 2026).
                    _vevents = list(event.vobject_instance.vevent_list)
                except Exception:
                    _bad_events += 1
                    continue
                for vevent in _vevents:
                  try:
                    summary = clean_title(vevent.summary.value) if hasattr(vevent, 'summary') else "Event"
                    dtstart = vevent.dtstart.value
                    _day = dtstart.date() if hasattr(dtstart, 'hour') else dtstart
                    if len(_vevents) > 1 and not (start.date() <= _day <= end.date()):
                        continue
                    if hasattr(dtstart, 'hour'):
                        all_events.append({
                            "sort_key": str(dtstart),
                            "date": dtstart.strftime('%a %b %d'),
                            "time": dtstart.strftime('%I:%M %p'),
                            "title": summary,
                            "mins": _event_minutes(vevent)
                        })
                    else:
                        all_events.append({
                            "sort_key": str(dtstart),
                            "date": dtstart.strftime('%a %b %d'),
                            "time": "All day",
                            "title": summary
                        })
                  except Exception:
                    _bad_events += 1
                    continue
        except Exception as e:
            CALENDAR_ERRORS.append(f"iCloud calendar '{_calname}': {type(e).__name__} {e}")
            continue
        if _bad_events:
            CALENDAR_ERRORS.append(f"iCloud calendar '{_calname}': {_bad_events} event(s) unparseable")
    all_events.sort(key=lambda x: x["sort_key"])
    # Remove sort_key from final output
    out = []
    for e in all_events:
        row = {"date": e["date"], "time": e["time"], "title": e["title"]}
        if e.get("mins"):
            row["mins"] = e["mins"]
        out.append(row)
    return out


CALENDAR_ERRORS = []

# Every sports feed failure lands here and is rendered as a loud banner on the
# Sports Intel card. Nothing in this module may fail silently: a feed that dies
# must say so on the brief, never fall through to a hardcoded sentence.
SPORTS_ERRORS = []

# Team fixture feeds read ONLY by Sports Intel — deliberately NOT in
# SUBSCRIBED_ICS_URLS, so club fixtures do not flood the Calendar card.
# Every URL below was fetched and confirmed to return real iCalendar data on
# 2026-10-01. ICS carries fixtures only, never scores.
#   filter: substring that must appear in a VEVENT SUMMARY (for league-wide feeds)
#   show:   how many upcoming fixtures to list (default 2)
SPORTS_ICS_FEEDS = [
    {"key": "rangers", "icon": "\U0001F3F4", "label": "Rangers",
     "url": "https://www.footballwebpages.co.uk/rangers/calendar.ics"},
    {"key": "scotrugby", "icon": "\U0001F3C9", "label": "Scotland rugby",
     "url": "https://data.rugbyfixture.io/ical/v1/teams/scotland.ics"},
    # ! SINGLE-MAINTAINER personal GitHub Pages repo, not an institutional feed.
    #   Verified accurate against the official NFL schedule on 2026-10-01, but it
    #   could be abandoned without notice. The no-future-fixtures check in the
    #   loop below is what turns that into a loud banner instead of silence.
    {"key": "raiders", "icon": "\U0001F3C8", "label": "Raiders",
     "url": "https://cadem4.github.io/nfl-calendar/las-vegas-raiders.ics"},
    # ! PWHL league-wide mirror, filtered to Vancouver. season-11 = the 2026-27
    #   regular season. As of 2026-10-01 the PWHL had published only opening
    #   weekend, so a single December fixture here is upstream, not a bug.
    #   The season id is HARDCODED and will need bumping for 2027-28.
    {"key": "goldeneyes", "icon": "\U0001F3D2", "label": "Goldeneyes",
     "url": "https://raw.githubusercontent.com/ellieayla/pwhl-ical/refs/heads/main/season-11.ical",
     "filter": "Vancouver Goldeneyes"},
]

SUBSCRIBED_ICS_URLS = [
    ("Physio Steveston", "https://physiosteveston.janeapp.com/ical/kl9n5cYxfi2zzYub3Mw7/appointments.ics"),
    ("Doctor", "https://p147-caldav.icloud.com/published/2/MjA4NzgzMDU5MjA4NzgzMKp8OzvkKcO0VBjXnAPWsZ3_SOkZblhgb63Ap9fXTp8mTVpP7f2Zhhi6oPiqkT8_u9GgW7cNm2tkWygB88NaKao"),
    ("UFC Events", "https://raw.githubusercontent.com/clarencechaan/ufc-cal/ics/UFC.ics"),
    ("Austria Vancouver", "https://austriavancouverclub.ca/?post_type=tribe_events&ical=1&eventDisplay=list"),
    # Team ids rotate each season. Oct 2 2026: 3178874,3178962 (2025-26) were
    # replaced by 5063785,5136202 — the combined family link from the RAMP Team
    # App, covering both girls. The old link kept returning 200 with zero events,
    # which is why this went silent for two months; see ICS_ALWAYS_FUTURE below.
    # Nov 8 2026: RAMP retired the GetCalendar link (a "RAMP calendar link changed"
    # all-day notice Nov 1-7, then HTTP 404 from Nov 2). Replaced with the new
    # family feed from the rebuilt RAMP Team App, given as webcal:// and stored as
    # https:// because urllib only reads http/https.
    ("Ringette", "https://api3.rampinteractive.com/teamapp/Calendar/Feed/c0bddca4-0036-4511-8166-9d16142f6aae.ics"),
    ("Doctor 2", "https://p147-caldav.icloud.com/published/2/MjA4NzgzMDU5MjA4NzgzMKp8OzvkKcO0VBjXnAPWsZ3QfUpZTMmqDhS1RS2Q4Unql2HwH_zVrF_S7pswdX5EkPscxgI5CxoYg1ulgXc7ME0"),
    ("Richmond Blundell Physio", "https://richmondblundellphysio.janeapp.com/ical/yphai5OwEVtmTOppT6Fx/appointments.ics"),
    ("ONE Championship", "https://calendar.onefc.com/ONE-Championship-events.ics"),
    ("Richmond Secondary", "https://rhs.sd38.bc.ca/calendar-feed.ics"),
]

def fetch_ics_events(start_dt, end_dt):
    import urllib.request
    import re as _re
    import zoneinfo as _zi
    from datetime import datetime, timezone as _tz
    PT = _zi.ZoneInfo("America/Vancouver")
    all_events = []

    for feed_name, url in SUBSCRIBED_ICS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = r.read().decode("utf-8", errors="ignore")

            raw = ics_unfold(raw)
            blocks = raw.split("BEGIN:VEVENT")
            for block in blocks[1:]:
                try:
                    summary = feed_name
                    _summary_raw = ""
                    _location = ""
                    for line in block.splitlines():
                        if line.startswith("SUMMARY") and not _summary_raw:
                            _summary_raw = line.split(":", 1)[-1]
                        elif line.startswith("LOCATION") and not _location:
                            _location = line.split(":", 1)[-1]
                    if _summary_raw:
                        summary = format_ics_summary(feed_name, _summary_raw, _location)

                    dtstart_raw = ""
                    for line in block.splitlines():
                        if line.startswith("DTSTART"):
                            dtstart_raw = line.split(":", 1)[-1].strip()
                            break

                    if not dtstart_raw:
                        continue

                    if _re.match(r"^\d{8}$", dtstart_raw):
                        dt = datetime.strptime(dtstart_raw, "%Y%m%d").date()
                        dt_sort = datetime.combine(dt, datetime.min.time()).replace(tzinfo=PT)
                        label = f"{dt.strftime('%a %b %-d')} — {summary} (all day) [{feed_name}]"
                    elif dtstart_raw.endswith("Z"):
                        dt_sort = datetime.strptime(dtstart_raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=_tz.utc).astimezone(PT)
                        label = f"{dt_sort.strftime('%a %b %-d')} · {dt_sort.strftime('%-I:%M %p')} — {summary} [{feed_name}]"
                    elif "T" in dtstart_raw and len(dtstart_raw) >= 15:
                        dt_sort = datetime.strptime(dtstart_raw[:15], "%Y%m%dT%H%M%S").replace(tzinfo=PT)
                        label = f"{dt_sort.strftime('%a %b %-d')} · {dt_sort.strftime('%-I:%M %p')} — {summary} [{feed_name}]"
                    else:
                        continue

                    if start_dt <= dt_sort < end_dt:
                        all_events.append((dt_sort.isoformat(), label))

                except Exception:
                    continue

        except Exception as e:
            print(f"ICS fetch failed ({feed_name}): {e}")
            continue

    all_events.sort(key=lambda x: x[0])
    return [e[1] for e in all_events]

def fetch_ics_structured(start_dt, end_dt):
    """Same feeds as fetch_ics_events, but returns {date,time,title} dicts so
    subscribed calendars reach data.json and the day planner, not just the
    text lists on the brief."""
    import urllib.request
    import re as _re
    import zoneinfo as _zi
    from datetime import datetime, timezone as _tz
    PT = _zi.ZoneInfo("America/Vancouver")
    _now_pt = datetime.now(PT)
    out = []

    # A typo in either feed list would silently switch a warning off and never
    # be noticed. Nothing in this system is allowed to fail quietly, so an
    # entry naming a feed that does not exist reports itself.
    _known = set(_n for _n, _u in SUBSCRIBED_ICS_URLS)
    for _lst, _lbl in ((ICS_ALWAYS_FUTURE, "ICS_ALWAYS_FUTURE"),
                       (ICS_MAY_BE_EMPTY, "ICS_MAY_BE_EMPTY")):
        for _n in _lst:
            if _n not in _known:
                CALENDAR_ERRORS.append(
                    f"{_lbl} names '{_n}', which is not a feed in "
                    "SUBSCRIBED_ICS_URLS \u2014 that entry does nothing")

    for feed_name, url in SUBSCRIBED_ICS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = r.read().decode("utf-8", errors="ignore")
        except Exception as e:
            CALENDAR_ERRORS.append(f"{feed_name}: {type(e).__name__} {e}")
            print(f"ICS fetch failed ({feed_name}): {e}")
            continue

        # unfold RFC5545 line continuations before parsing
        raw = ics_unfold(raw)
        _blocks = raw.split("BEGIN:VEVENT")[1:]
        _vevents = len(_blocks)
        _future = 0
        found = 0
        for block in _blocks:
            try:
                summary = feed_name
                dtstart_raw = ""
                dtend_raw = ""
                _summary_raw = ""
                _location = ""
                for line in block.splitlines():
                    if line.startswith("SUMMARY") and not _summary_raw:
                        _summary_raw = line.split(":", 1)[-1]
                    elif line.startswith("LOCATION") and not _location:
                        _location = line.split(":", 1)[-1]
                    elif line.startswith("DTSTART") and not dtstart_raw:
                        dtstart_raw = line.split(":", 1)[-1].strip()
                    elif line.startswith("DTEND") and not dtend_raw:
                        dtend_raw = line.split(":", 1)[-1].strip()
                if _summary_raw:
                    summary = format_ics_summary(feed_name, _summary_raw, _location)
                if not dtstart_raw:
                    continue

                if _re.match(r"^\d{8}$", dtstart_raw):
                    d = datetime.strptime(dtstart_raw, "%Y%m%d").date()
                    dt_sort = datetime.combine(d, datetime.min.time()).replace(tzinfo=PT)
                    time_label = "All day"
                elif dtstart_raw.endswith("Z"):
                    dt_sort = datetime.strptime(dtstart_raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=_tz.utc).astimezone(PT)
                    time_label = dt_sort.strftime("%I:%M %p")
                elif "T" in dtstart_raw and len(dtstart_raw) >= 15:
                    dt_sort = datetime.strptime(dtstart_raw[:15], "%Y%m%dT%H%M%S").replace(tzinfo=PT)
                    time_label = dt_sort.strftime("%I:%M %p")
                else:
                    continue

                if dt_sort >= _now_pt:
                    _future += 1

                if start_dt <= dt_sort < end_dt:
                    _row = {
                        "date": dt_sort.strftime("%a %b %d"),
                        "time": time_label,
                        "title": summary,
                        "_sort": dt_sort.isoformat(),
                        "_school": feed_name == SCHOOL_FEED,
                    }
                    _mins = _ics_minutes(dtstart_raw, dtend_raw)
                    if _mins:
                        _row["mins"] = _mins
                    out.append(_row)
                    found += 1
            except Exception:
                continue
        if _vevents == 0 and feed_name not in ICS_MAY_BE_EMPTY:
            CALENDAR_ERRORS.append(
                f"{feed_name}: feed answered but carries NO events at all \u2014 "
                "the subscription link has most likely rotated")
        elif feed_name in ICS_ALWAYS_FUTURE and _future == 0:
            CALENDAR_ERRORS.append(
                f"{feed_name}: feed carries {_vevents} event(s) but NONE in the future \u2014 "
                "check the source is still being maintained")
        print(f"  ICS {feed_name}: {found} events in range, "
              f"{_vevents} total, {_future} future")

    return out


def summary_set(current, feed_name):
    return current != feed_name


def dedupe_events(events):
    """Same event arriving from both iCloud and a subscribed feed should appear
    once. Match on date + time + a normalised title."""
    seen = set()
    out = []
    for e in events:
        title = (e.get("title") or "").strip().lower()
        title = " ".join(title.split())
        key = (e.get("date"), e.get("time"), title)
        if key in seen:
            continue
        # also treat one title being a prefix of another as the same event
        dup = False
        for d0, t0, ti0 in seen:
            if d0 == e.get("date") and t0 == e.get("time") and title and ti0:
                if title.startswith(ti0) or ti0.startswith(title):
                    dup = True
                    break
        if dup:
            continue
        seen.add(key)
        out.append(e)
    return out



# ---------------------------------------------------------------------------
# SCHOOL SCHEDULE + CLASH MARKS (Dec 10 2026)
# The Richmond Secondary feed publishes conferences and early dismissals as
# ALL-DAY events with the real times only in the title ("Parent Teacher
# Conferences (2-4pm)", "Early Dismissal at 1:15pm"). Before this block the
# brief listed them under "all day" and never compared them with Sean's own
# routine blocks, so a 4:00 sauna sat on top of conferences unchallenged.
# Sean's rules (Dec 10 2026):
#   1. read the times out of those titles and show the events as timed
#   2. an event of his that starts inside a school window keeps its place but
#      carries a visible clash mark; nothing is hidden
#   3. early dismissal for the kids means conferences for him: on a day with
#      an early dismissal AND conferences, he is busy from dismissal to the
#      end of the last conference. Early dismissal alone gets a time, no window
# The feed also sends every event twice; exact duplicates are dropped here.
# ---------------------------------------------------------------------------
SCHOOL_FEED = "Richmond Secondary"
CLASH_MARK = "⚠ clashes with"
_SCH_RANGE_RE = re.compile(
    r"\(\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*[-–—to]+\s*"
    r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)\s*\)", re.I)
_SCH_DISMISS_RE = re.compile(
    r"early dismissal\s*(?:at|@)?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)", re.I)
_LBL_TIMED_RE = re.compile(r"^(\w{3} \w{3} \d{1,2}) · (\d{1,2}):(\d{2}) (AM|PM) — (.*)$")
_LBL_ALLDAY_RE = re.compile(r"^(\w{3} \w{3} \d{1,2}) — (.*) \(all day\)( \[[^\]]+\])?$")


def _sch_min(h, m, ap):
    h = int(h) % 12
    if ap.lower() == "pm":
        h += 12
    return h * 60 + int(m or 0)


def _sch_parse_range(title):
    """'(2-4pm)' -> (840, 960). A missing start meridiem borrows the end's,
    unless that would put the start after the end ('(11-1pm)' is 11 AM)."""
    m = _SCH_RANGE_RE.search(title or "")
    if not m:
        return None
    eap = m.group(6)
    end = _sch_min(m.group(4), m.group(5), eap)
    sap = m.group(3) or eap
    start = _sch_min(m.group(1), m.group(2), sap)
    if not m.group(3) and start >= end:
        start = _sch_min(m.group(1), m.group(2), "am" if eap.lower() == "pm" else "pm")
    if start >= end:
        return None
    return (start, end)


def _sch_parse_dismiss(title):
    m = _SCH_DISMISS_RE.search(title or "")
    return _sch_min(m.group(1), m.group(2), m.group(3)) if m else None


def _sch_fmt(mins, lead_zero=False):
    h, m = divmod(mins, 60)
    ap = "PM" if h >= 12 else "AM"
    h12 = h % 12 or 12
    return ("%02d:%02d %s" if lead_zero else "%d:%02d %s") % (h12, m, ap)


def _sch_short(mins):
    h, m = divmod(mins, 60)
    h12 = h % 12 or 12
    return ("%d" % h12) if m == 0 else ("%d:%02d" % (h12, m))


def _sch_name(title):
    return " ".join(_SCH_RANGE_RE.sub("", title or "").split()) or "school event"


def _sch_windows(school_items):
    """school_items: [(date_key, title)] where date_key is any string that
    identifies a day. Returns {date_key: [(start, end, label)]}."""
    per_day = {}
    for dk, title in school_items:
        d = per_day.setdefault(dk, {"conf": [], "dismiss": None})
        r = _sch_parse_range(title)
        if r:
            d["conf"].append((r[0], r[1], _sch_name(title)))
        dm = _sch_parse_dismiss(title)
        if dm is not None:
            d["dismiss"] = dm if d["dismiss"] is None else min(d["dismiss"], dm)
    out = {}
    for dk, d in per_day.items():
        wins = []
        for s, e, nm in d["conf"]:
            wins.append((s, e, "%s (%s–%s)" % (nm, _sch_short(s), _sch_fmt(e))))
        confs = [c for c in d["conf"] if "conference" in c[2].lower()]
        if d["dismiss"] is not None and confs:
            end = max(c[1] for c in confs)
            if end > d["dismiss"]:
                wins.append((d["dismiss"], end, "conferences — early dismissal %s to %s"
                             % (_sch_fmt(d["dismiss"]), _sch_fmt(end))))
        if wins:
            out[dk] = wins
    return out


def _sch_clash(wins, mins, title):
    """Label of the window an event starting at `mins` falls inside, or None.
    The conference entries themselves are never flagged against themselves."""
    if not wins or mins is None or "conference" in (title or "").lower():
        return None
    hits = [w for w in wins if w[0] <= mins < w[1]]
    if not hits:
        return None
    # prefer the widest window (the early-dismissal span) so one mark covers it
    return max(hits, key=lambda w: w[1] - w[0])[2]


def _sch_label_date(dstr, today):
    """'Thu Dec 10' -> date, choosing the year that lands near today."""
    from datetime import datetime as _dt
    for y in (today.year, today.year + 1, today.year - 1):
        try:
            d = _dt.strptime("%s %d" % (dstr, y), "%a %b %d %Y").date()
        except ValueError:
            continue
        if abs((d - today).days) <= 60:
            return d
    return None


def apply_school_schedule_labels(labels, today):
    """Text lists on the brief: dedupe, time the school's all-day events, add
    a clash line under any event that starts inside a school window, and
    re-sort by day then time (all-day first)."""
    seen, rows = set(), []
    for lab in labels:
        if lab in seen:
            continue
        seen.add(lab)
        m = _LBL_ALLDAY_RE.match(lab)
        if m and (m.group(3) or "").strip() == "[%s]" % SCHOOL_FEED:
            dstr, title = m.group(1), m.group(2)
            r = _sch_parse_range(title)
            dm = _sch_parse_dismiss(title)
            start = r[0] if r else dm
            if start is not None:
                rows.append({"d": dstr, "min": start, "title": title, "school": True,
                             "text": "%s · %s — %s [%s]" % (dstr, _sch_fmt(start), title, SCHOOL_FEED)})
                continue
            rows.append({"d": dstr, "min": None, "title": title, "school": True, "text": lab})
            continue
        if m:
            rows.append({"d": m.group(1), "min": None, "title": m.group(2), "school": False, "text": lab})
            continue
        t = _LBL_TIMED_RE.match(lab)
        if t:
            mins = _sch_min(t.group(2), t.group(3), t.group(4))
            rows.append({"d": t.group(1), "min": mins, "title": t.group(5),
                         "school": t.group(5).endswith("[%s]" % SCHOOL_FEED), "text": lab})
            continue
        rows.append({"d": None, "min": None, "title": lab, "school": False, "text": lab})

    wins = _sch_windows([(r["d"], r["title"]) for r in rows if r["school"] and r["d"]])
    out_rows = []
    for r in rows:
        txt = r["text"]
        if not r["school"]:
            hit = _sch_clash(wins.get(r["d"]), r["min"], r["title"])
            if hit:
                txt += "\n    %s %s" % (CLASH_MARK, hit)
        dd = _sch_label_date(r["d"], today) if r["d"] else None
        out_rows.append(((dd.toordinal() if dd else 10 ** 7),
                         (-1 if r["min"] is None else r["min"]), txt))
    out_rows.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in out_rows]


def apply_school_schedule_structured(events):
    """data.json / planner: same rules. School events that carry a time get a
    real time (so they land in the planner's hour grid); anything of Sean's
    that starts inside a school window gets the clash mark in its title."""
    seen, out = set(), []
    for e in events:
        key = (e.get("date"), e.get("time"), e.get("title"))
        if key in seen:
            continue
        seen.add(key)
        out.append(dict(e))
    school = []
    for e in out:
        if e.get("_school"):
            school.append((e.get("date"), e.get("title") or ""))
    wins = _sch_windows(school)
    for e in out:
        title = e.get("title") or ""
        if e.get("_school"):
            if (e.get("time") or "").lower() == "all day":
                r = _sch_parse_range(title)
                dm = _sch_parse_dismiss(title)
                start = r[0] if r else dm
                if start is not None:
                    e["time"] = _sch_fmt(start, lead_zero=True)
                    if r:
                        e["mins"] = r[1] - r[0]
            continue
        tm = re.match(r"^(\d{1,2}):(\d{2})\s*(AM|PM)$", (e.get("time") or "").strip(), re.I)
        mins = _sch_min(tm.group(1), tm.group(2), tm.group(3)) if tm else None
        hit = _sch_clash(wins.get(e.get("date")), mins, title)
        if hit:
            e["title"] = "%s  %s %s" % (title, CLASH_MARK, hit)
    for e in out:
        e.pop("_school", None)
    return out


def highlight_clash(text):
    """Brief only: show clash lines in the dark red already used for loud
    rows on this light theme (#8f2020, see the Mismatch card)."""
    if not text or CLASH_MARK not in text:
        return text
    return "\n".join(
        ('<b style="font-weight:800; color:#8f2020;">%s</b>' % ln) if ln.lstrip().startswith(CLASH_MARK) else ln
        for ln in text.split("\n"))


def get_calendar_events():
    """Fetch today, week, and 7-day structured events from iCloud via CalDAV."""
    if not ICLOUD_PASSWORD:
        CALENDAR_ERRORS.append("iCloud CalDAV: ICLOUD_PASSWORD secret is not set")
        return {"today": "\u26A0 Calendar unavailable \u2014 ICLOUD_PASSWORD is not set", "week": "", "month": "", "week_structured": []}
    
    try:
        client = caldav.DAVClient(
            url="https://caldav.icloud.com",
            username=ICLOUD_EMAIL,
            password=ICLOUD_PASSWORD
        )
        
        principal = client.principal()
        calendars = principal.calendars()
        
        today = today_pt()  # FIX: use Pacific time, not UTC
        tz = timezone.utc

        # Use Pacific timezone for today boundaries so evening PT events aren't cut off
        pt = zoneinfo.ZoneInfo(FORGE_TZ_NAME)  # install12
        today_start = datetime.combine(today, datetime.min.time()).replace(tzinfo=pt)
        today_end = datetime.combine(today + timedelta(days=1), datetime.min.time()).replace(tzinfo=pt)
        week_end = datetime.combine(today + timedelta(days=7), datetime.min.time()).replace(tzinfo=tz)
        month_end = datetime.combine(today + timedelta(days=30), datetime.min.time()).replace(tzinfo=tz)

        today_events = fetch_events_for_range(calendars, today_start, today_end)
        week_events = fetch_events_for_range(calendars, today_start, week_end)
        month_events = fetch_events_for_range(calendars, today_start, month_end)
        week_structured = fetch_events_structured(calendars, today_start, week_end)

        # Fetch subscribed ICS calendars and merge
        ics_today = fetch_ics_events(today_start, today_end)
        ics_week = fetch_ics_events(today_start, week_end)
        ics_month = fetch_ics_events(today_start, month_end)
        today_events = today_events + ics_today
        week_events = week_events + ics_week
        month_events = month_events + ics_month

        # THE FIX: subscribed feeds must reach data.json and the day planner too,
        # not just the text lists above.
        ics_structured = fetch_ics_structured(today_start, week_end)
        before = len(week_structured)
        week_structured = week_structured + ics_structured
        week_structured = dedupe_events(week_structured)
        week_structured.sort(key=lambda e: (e.get("_sort") or ""))
        for e in week_structured:
            e.pop("_sort", None)
        print(f"\u2713 Structured calendar: {before} iCloud + {len(ics_structured)} subscribed "
              f"\u2192 {len(week_structured)} after dedupe")

        print(f"✓ Today: {len(today_events)} | Week: {len(week_events)} | Month: {len(month_events)} events (ICS: {len(ics_today)} today)")

        # School schedule + clash marks (Dec 10 2026) -- see SCHOOL_FEED block
        week_structured = apply_school_schedule_structured(week_structured)
        today_events = apply_school_schedule_labels(today_events, today)
        week_events = apply_school_schedule_labels(week_events, today)
        month_events = apply_school_schedule_labels(month_events, today)

        return {
            "today": "\n\n".join(today_events) if today_events else "No events today.",
            "week": "\n\n".join(week_events) if week_events else "No events this week.",
            "month": "\n\n".join(month_events) if month_events else "No events this month.",
            "week_structured": week_structured
        }

    except Exception as e:
        import traceback; traceback.print_exc()
        msg = f"{type(e).__name__}: {e}"
        print(f"Calendar fetch failed: {msg}")
        CALENDAR_ERRORS.append(f"iCloud CalDAV: {msg}")
        return {"today": f"\u26A0 Calendar unavailable \u2014 {msg}", "week": "", "month": "", "week_structured": []}

def push_calendar_to_jsonbin(week_structured):
    """Embed calendar data into data.json for Evening Debrief."""
    try:
        try:
            with open("data.json", "r") as f:
                data = json.load(f)
        except:
            data = {}
        data["calendar"] = week_structured
        with open("data.json", "w", encoding="utf-8") as f:
            json.dump(data, f)
        print(f"✓ Calendar embedded in data.json ({len(week_structured)} events)")
    except Exception as e:
        print(f"⚠️ Calendar embed failed: {e}")

def get_colonel_line(day_of_week=None):
    return COLONEL_LINES[get_daily_index(len(COLONEL_LINES))]


def get_mental_model():
    return MENTAL_MODELS[get_daily_index(len(MENTAL_MODELS))]


def get_strategy():
    # offset so the model and the strategy are not always the same pair
    idx = (_day_count() + 7) % len(STRATEGIES) if STRATEGIES else 0
    return STRATEGIES[idx]



WISDOM_POOLS = {
    "self_defense": [
        "Stance is survival. Feet shoulder-width, weight distributed, knees soft. Stability beats speed.",
        "Distance is your friend. Create space before creating options. Never let aggression close the gap for free.",
        "Don't block — redirect. Use their force, not yours. The smaller person wins on efficiency.",
        "Eyes on the chest, not the hands. The torso telegraphs before the limbs move.",
        "Strike through the target, not at it. Commitment is the difference between a bruise and a stop.",
        "Verbal de-escalation is a weapon. Most fights are won before the first physical contact.",
        "Your strongest weapon is your awareness. Danger avoided beats danger handled.",
        "Train the thing you're worst at. Competence in weakness becomes your surprise.",
        "After contact: disengage, create distance, assess. Don't stay in the pocket.",
        "Breathing controls panic. Exhale on exertion. Three slow breaths resets the adrenal response.",
        "Wrist grabs are releases, not fights. Rotate toward their thumb — it's always the weakest link.",
        "Low kicks are underrated. Knees and shins don't train the way hands do. Target them.",
        "Your loudest tool is your voice. It startles, commands space, and invites witnesses.",
        "Control the head, control the body. Every restraint and escape starts there.",
        "Train slow to perform fast. Muscle memory built at speed is sloppy muscle memory.",
        "Never turn your back. Exit backward or sideways. Disengagement is not defeat.",
        "The goal isn't to win — it's to get home. Everything is in service of that.",
        "Choke defences first. It's the most likely attack and the most panicked response.",
        "Soft targets: eyes, throat, knees, instep. You don't need power — you need precision.",
        "Rest stance looks relaxed. Hands slightly raised, weight on back foot. Ready without telegraphing.",
    ],
    "parenting": [
        "Listen more than talk. Your daughters don't need perfect — they need present.",
        "They remember how you handled your mistakes more than the mistakes themselves.",
        "Say their name before you say the thing. It opens the channel.",
        "Your reaction to their failure sets their relationship with failure for life.",
        "Get on their level physically when talking. Eye contact changes everything.",
        "Don't rescue them from discomfort — sit with them in it. That's the skill.",
        "Narrate your thinking out loud. They learn how to think by watching you do it.",
        "Repair fast. A 10-minute rupture with a 2-minute repair is a net positive.",
        "Ask what happened before you ask why. Why triggers defensiveness. What opens it.",
        "Celebrate the effort, not the result. Outcome praise builds fragility.",
        "Your calm is their nervous system regulator. Co-regulation before self-regulation.",
        "Show them you change your mind when given good evidence. That's the most powerful lesson.",
        "Notice the small things. The small things are the big things at their scale.",
        "Don't over-explain. Say the thing once, clearly. Repetition teaches them to tune you out.",
        "Create rituals. Predictability is safety. Safety is where growth happens.",
        "Let them be bored. Boredom is the birthplace of creativity and self-reliance.",
        "Apologize to them like you'd apologize to an adult. They feel the difference.",
        "What you model about stress is what they'll carry into their own pressure moments.",
        "Let them overhear you say something good about them to someone else.",
        "The relationship is the discipline. Strong bond, minimal friction. Invest accordingly.",
    ],
    "fatherhood": [
        "Model recovery. Show them that rest and saying 'not today' is strength.",
        "They don't need a hero — they need a man who keeps showing up.",
        "Your presence at the ordinary moments is the extraordinary gift.",
        "Teach them to lose without collapse. Play games you occasionally let them win — and some you don't.",
        "Work ethic is caught, not taught. Let them see you grind and rest in healthy proportion.",
        "Name your emotions out loud. 'I'm frustrated right now' is parenting gold.",
        "A father who reads makes readers. It's not what you say about books — it's what you do with them.",
        "Their relationship with men starts with you. Build it consciously.",
        "Ask them questions you don't know the answer to. Show them curiosity isn't weakness.",
        "The car is a sacred space. Side-by-side conversation opens things that face-to-face won't.",
        "Know their world well enough to ask a real question. Not 'how was school' — something specific.",
        "Laughter is load-bearing. A family that laughs together has a reserve for the hard times.",
        "Let them see you fail and try again. Perseverance modelled is perseverance transmitted.",
        "Don't outsource your hard conversations to their mother. Own your half of the relationship.",
        "Show up to the things that matter to them, not just the things that matter to you.",
        "Physical affection has no expiry date. Keep it going through adolescence.",
        "What you spend Saturday morning doing is the answer to 'what does Dad value'.",
        "Teach them money is a tool, not a score. How you talk about it shapes their whole relationship.",
        "Your daughters are watching how you treat women. The lesson is always live.",
        "Be the person they run toward with good news. That means being safe with the bad news.",
    ],
    "mindset": [
        "When the narrative starts: 'Story activated.' Drop it. Three words. Reset.",
        "Discomfort is data. Ask what it's signalling before reacting to it.",
        "The gap between stimulus and response is where your character lives. Widen it.",
        "You don't rise to the level of your goals — you fall to the level of your systems.",
        "Confidence is a post-action state, not a pre-condition. Do first. Feel it after.",
        "Comparison is a rigged game. You're seeing their highlight reel against your blooper reel.",
        "Identity drives behaviour. Ask: 'What would the Quiet Strategist do here?'",
        "Most anxiety is future-projection. Bring it back to: what is actually true right now?",
        "The hard conversation you're avoiding is the ceiling on your progress.",
        "Inaction has a cost. Weigh the risk of doing against the certainty of staying stuck.",
        "Your beliefs about your limits are more limiting than your actual limits.",
        "Boredom is the body asking for a harder problem. Listen to it.",
        "Emotion as information, not instruction. Feel it. Don't obey it.",
        "What you rehearse in your mind, you perform under pressure. Choose your rehearsals.",
        "Done is the engine of done better. Perfectionism is procrastination with a story.",
        "The Operator executes. The Architect designs. Don't confuse which role the moment needs.",
        "Resistance is the compass. The thing you're avoiding is usually the thing.",
        "Slow is smooth. Smooth is fast. Urgency produces sloppiness. Pace produces leverage.",
        "You can't think your way out of something you behaved your way into. Act first.",
        "No story. Just this. Sensory data. Present moment. The rest is fiction.",
    ],
    "longevity": [
        "3–4L water + electrolytes. Your immune system's operating capital. Log in Cal AI.",
        "Sleep is the master variable. Everything else is noise when sleep is broken.",
        "Zone 2 cardio: nasal breathing, conversational pace, 45–60 min. Non-negotiable base.",
        "Protein first at every meal. 0.7–1g per pound of bodyweight. Everything else fills in around it.",
        "Sunlight within 30 min of waking. Sets your cortisol curve and sleep pressure for the day.",
        "HRV is your readiness report. When it drops, recovery — not grinding — is the right call.",
        "Mobility is the tax on strength. Five minutes daily beats 60 minutes weekly.",
        "The posterior tibial needs eccentric loading, not rest. Single-leg calf raises on a step.",
        "Grip strength at 40+ is a longevity biomarker. Dead hangs, farmer carries, every week.",
        "Time-restricted eating: 8–10 hour window. Your metabolic machinery needs the off-cycle.",
        "Fibre is the unloved hero. 30–40g daily feeds the microbiome that regulates everything.",
        "Cold exposure: face only in cold water for 30 seconds resets the vagal tone fast.",
        "VO2 max is your life expectancy predictor. Improve it one hard cardio session per week.",
        "Social connection is a health metric. Isolation has the same mortality risk as smoking.",
        "Inflammatory foods age you visibly. Seed oils, ultra-processed, high sugar — identify and reduce.",
        "Posture is a longevity habit. Forward head = compressed nerves, accelerated disc wear.",
        "Alcohol math: even moderate use disrupts deep sleep architecture. Track the trade-off.",
        "Leg strength in your 50s and 60s is built in your 40s. Keep the legs strong now.",
        "Stress without recovery is the mechanism of accelerated aging. Recovery is not optional.",
        "Annual bloodwork: fasting glucose, HbA1c, testosterone, Vitamin D, CRP. Know your numbers.",
    ],
    "life_hack": [
        "Batch texts/emails. Check noon and 5 PM only. Attention is finite.",
        "Decision fatigue is real. Automate the low-stakes choices so you're sharp for the high ones.",
        "Two-minute rule: if it takes less than two minutes, do it now. The list is killing you.",
        "Write the next action, not the project. 'Finish report' stalls. 'Open file, write intro' moves.",
        "The phone in another room doubles deep work quality. Proximity is temptation.",
        "Weekly review on Sunday evening. 20 minutes to plan clears the week's mental overhead.",
        "Never leave a room empty-handed. Always be optimising the environment.",
        "Friction removal is leverage. Make the good behaviour the path of least resistance.",
        "Preparation is a multiplier. 10 minutes of prep the night before saves 40 minutes of morning chaos.",
        "Name the mood before acting on it. 'I'm in a reactive state' changes what you do next.",
        "High-value work in the first 90 minutes. That's your peak cortisol window. Don't waste it on email.",
        "One hard thing before the thing you actually want to do. Momentum is sequential.",
        "Capture everything externally. Your brain is for processing, not storage.",
        "The calendar is a commitment device. If it's not scheduled, it's a wish.",
        "Reduce optionality on the things that don't matter. Save choices for the things that do.",
        "Say no to the good so you can say yes to the great. The word 'no' is a time machine.",
        "Default to async. Meetings are a last resort, not a first response.",
        "End each work block with a note of where you stopped and the next step. Re-entry costs you 15 min without it.",
        "Temptation bundling: pair the thing you avoid with the thing you enjoy. Podcast only during walks.",
        "Review your five paramount goals before bed. Primes the subconscious for the next day.",
    ],
}

def get_wisdom(day_of_year):
    """Return one tip per category, rotating by day of year."""
    result = {}
    for key, pool in WISDOM_POOLS.items():
        result[key] = pool[day_of_year % len(pool)]
    return result


# ============================================================
# THREE-MODE PHILOSOPHY TRIAD
# Warrior = 3 fixed anchors (first person), one highlighted per day (rotating)
# Identityless = rotating pool of 20 (bare/egoless — intentionally NO first person)
# Strictness = rotating pool of 20 (first person)
# ============================================================

WARRIOR_ANCHORS = [
    "I hold fast. The discomfort doesn't decide — I do. I anchor to who I am, not to how I feel.",
    "Hard is the point. Where will I show my strength today?",
    "I stand tall. Shoulders back. Breath slow. The posture is my decision.",
]

IDENTITYLESS_POOL = [
    "No story. Just this. Drop the narrator — sensory data only, what is actually in front of you.",
    "Camera off. Catch the self-observation, name it, return to raw perception.",
    "Sit in 'I don't know' for sixty seconds without resolving it. Groundlessness is not danger.",
    "Act with no frame. No 'as a man who…', no 'someone like me.' Just the next clean action.",
    "Two minutes of unwitnessed existence: zero self-reference, only sensation and motion.",
    "There is no audience. The watching self is a fiction — let the act happen without a witness.",
    "Drop the verdict. Things are not good or bad right now. They simply are.",
    "Notice the urge to narrate the moment. Don't. Let it pass unspoken.",
    "Whose problem is this? Nobody's. It is just a condition to be handled. Handle it.",
    "Release the outcome. The doing is complete in itself. The result is not yours to hold.",
    "No identity to defend here. Nothing to protect means nothing to fear.",
    "Become the task, not the one doing the task. Disappear into the action.",
    "Strip the adjective. Not 'a hard run' — a run. Not 'an annoying email' — an email.",
    "Let the thought arrive and leave without claiming it. You are not your thinking.",
    "No past self to honor, no future self to impress. Only this breath, this motion.",
    "When praised or criticized, neither lands — there is no fixed self for it to stick to.",
    "Quiet the inner commentary. The silence underneath it was always there.",
    "Stop managing the impression. There is no one to manage it for.",
    "Pure perception: the cold, the weight, the breath. The labels are optional. Drop them.",
    "Nothing to become. Nothing to prove. Just the next thing, done plainly.",
]

STRICTNESS_POOL = [
    "I execute the block regardless of state. Mood does not get a veto.",
    "I decide cleanly and act within five seconds of clarity. Deliberation past that is avoidance.",
    "Minimum viable day still counts: one Forge task, one training block, one presence ritual.",
    "I never miss two days running. The 3-day rule is the floor, not the goal.",
    "I move slowly, speak precisely, enforce the boundary instantly. No leakage.",
    "I do the thing I scheduled, at the time I scheduled it. The calendar is a contract.",
    "I remove one friction point before I start. Make the right action the easy one.",
    "I finish what I open. No half-closed loops carried into tomorrow.",
    "I start before I feel ready. Readiness is a story; the start is the only proof.",
    "One hard thing first, every day, before the thing I want. Momentum is sequential.",
    "I keep my word to myself the way I'd keep it to someone I respect.",
    "I do not negotiate with the snooze, the scroll, or the 'just five minutes.' The answer is no.",
    "I protect the first ninety minutes. Peak window, hardest task, no email.",
    "I show up at the same time regardless of how I slept or what happened yesterday.",
    "I log the nutrition, the training, the metric — even when it's inconvenient. Especially then.",
    "I enforce the boundary in the moment, not after rehearsing it ten times in my head.",
    "I do the rep that nobody will see. Discipline is what holds when no one is watching.",
    "I close the day with the next step written down. Re-entry tomorrow costs nothing then.",
    "I cut the optional to protect the essential. Saying no is how I say yes to what matters.",
    "I operate on the plan, not the impulse. The plan was made by the clearer version of me.",
]


def get_triad(day_of_year):
    """Daily three-mode triad. Warrior: all 3 anchors, one highlighted (rotating).
    Identityless + Strictness: one rotating line each."""
    highlight_idx = day_of_year % len(WARRIOR_ANCHORS)
    warrior = [{"text": l, "highlight": (i == highlight_idx)}
               for i, l in enumerate(WARRIOR_ANCHORS)]
    return {
        "warrior": warrior,
        "identityless": IDENTITYLESS_POOL[day_of_year % len(IDENTITYLESS_POOL)],
        "strictness": STRICTNESS_POOL[day_of_year % len(STRICTNESS_POOL)],
    }


def render_triad(day_of_year):
    """Build the SUNFURY-styled triad card HTML for the given day."""
    triad = get_triad(day_of_year)
    warrior_lines = ""
    for w in triad["warrior"]:
        cls = "triad-anchor triad-anchor-hi" if w["highlight"] else "triad-anchor"
        warrior_lines += f'<div class="{cls}">{w["text"]}</div>'
    return f'''  <div class="card">
    <div class="card-header"><span class="card-icon">&#x2694;&#xFE0F;&#x1F334;</span><span>Three Modes — Daily Triad</span></div>
    <div class="triad-mode">
      <div class="triad-label">&#x2694;&#xFE0F; Warrior — Hold the Line</div>
      {warrior_lines}
    </div>
    <div class="triad-mode">
      <div class="triad-label">&#x1F3AD; Identityless — Drop the Self</div>
      <div class="triad-text">{triad["identityless"]}</div>
    </div>
    <div class="triad-mode">
      <div class="triad-label">&#x2696;&#xFE0F; Strictness — Execute</div>
      <div class="triad-text">{triad["strictness"]}</div>
    </div>
  </div>'''


# --- practice_merge_aug14: parked cards -------------------------------------
# Remove a name from this set to bring that card back on the next workflow run.
# The HTML for each still exists, in generate_html(). Nothing was deleted.
#
# slim_oct14: the cards below were MOVED off the brief onto three protocol pages,
# word for word, and parked here. The builders, pools and JS all remain in this
# file; the pages are built from them (build/slim/build_pages.py), so un-parking
# a name brings the card straight back on the next workflow run.
#   orientation, domains, intheroom, breathe, hall  -> fixed-core.html
#   triad, wisdom, model, strategy, colonel         -> daily-rotation.html
#   practice (the Paramount Protocol card), practice_status, stress -> paramount.html
PARKED_CARDS = {"identityless", "future_self", "sbos",
                "orientation", "domains", "intheroom", "breathe", "hall",
                "triad", "wisdom", "model", "strategy", "colonel",
                "practice", "practice_status", "stress"}


def render_protocol_links():
    """slim_oct14: the one-line row that replaces the moved cards on the brief."""
    return (
        '  <div class="card" id="proto-links" style="padding:12px 14px;">\n'
        '    <div style="display:flex; gap:8px; flex-wrap:wrap;">\n'
        '      <a href="./fixed-core.html" style="flex:1; min-width:100px; text-align:center; padding:10px 8px; border-radius:10px; background:rgba(74,157,232,0.28); border:1px solid rgba(74,157,232,0.55); color:#eaf4ff; font-weight:800; letter-spacing:0.05em; text-decoration:none; font-size:12.5px;">\U0001F9ED The Fixed Core</a>\n'
        '      <a href="./daily-rotation.html" style="flex:1; min-width:100px; text-align:center; padding:10px 8px; border-radius:10px; background:rgba(74,157,232,0.28); border:1px solid rgba(74,157,232,0.55); color:#eaf4ff; font-weight:800; letter-spacing:0.05em; text-decoration:none; font-size:12.5px;">\U0001F504 Daily Rotation</a>\n'
        '      <a href="./paramount.html" style="flex:1; min-width:100px; text-align:center; padding:10px 8px; border-radius:10px; background:rgba(74,157,232,0.28); border:1px solid rgba(74,157,232,0.55); color:#eaf4ff; font-weight:800; letter-spacing:0.05em; text-decoration:none; font-size:12.5px;">\U0001F3AF Paramount</a>\n'
        '      <a href="./protocols.html" style="flex:1; min-width:100px; text-align:center; padding:10px 8px; border-radius:10px; background:transparent; border:1px solid rgba(74,157,232,0.45); color:var(--text-bright); font-weight:800; letter-spacing:0.05em; text-decoration:none; font-size:12.5px;">All protocols &rarr;</a>\n'
        '    </div>\n'
        '  </div>'
    )


def render_practice_card():
    """The merged practice card: Five Paramount Goals + Summer Protocol,
    de-duplicated, in three themed sections plus Cal AI standing alone.

    Camera Off, The Second Question and Warmth Rep are deliberately ABSENT.
    They are already carried by the daily cue rotation in the decision-rule
    card, and printing them here would duplicate the same instruction on one
    screen. Posture Reset is folded into PAUSE as the content of the pause.
    """
    sections = [
        {
            "slot": "terrain",
            "label": "TERRAIN",
            "sub": "Choose the ground. Refuse what you cannot hold.",
            "accent": "#4a9de8",
            "grad": "linear-gradient(135deg, rgba(26,95,168,0.30), rgba(18,58,108,0.14))",
            "items": [
                ("\u2694\uFE0F BOUNDARY REP",
                 "State one preference or decline one small thing. No qualifier, no apology. Let the silence sit.",
                 "Cue: once daily"),
                ("\U0001F5E1\uFE0F WARRIOR PROMISE",
                 "Name the one hard thing you are avoiding. Do it first, before the easy stuff.",
                 "Cue: morning"),
                ("\U0001F3D4\uFE0F OPPORTUNITY SCANNING",
                 "Every setback or new environment: \u201cWhat opportunity does this situation present me with?\u201d",
                 "Cue: the first setback of the day"),
            ],
        },
        {
            "slot": "tempo",
            "label": "TEMPO",
            "sub": "Nothing hurried. Nothing anxious.",
            "accent": "#e0a854",
            "grad": "linear-gradient(135deg, rgba(200,140,60,0.30), rgba(150,95,35,0.14))",
            "items": [
                ("\u23F8\uFE0F PAUSE BEFORE MOVING, DECIDING OR ACTING",
                 "When I catch myself drawing breath to speak \u2014 let it out without words, shoulders down, then speak.<br>"
                 "<span style=\"font-weight:400; font-size:13px;\">Four places it applies: <strong>speaking</strong> \u00b7 <strong>reaching</strong> \u00b7 <strong>deciding</strong> \u00b7 <strong>getting up and moving</strong>. "
                 "Each is counted separately at the debrief, so you can see where it lands and where it does not.</span>",
                 "Three today. Not all day. Raise it when three is boring."),
                ("\U0001F422 SLOW MOVEMENTS & SPEECH",
                 "Deliberate, slower pace in all physical and verbal communication. Move 20% slower than your impulse \u2014 reach, turn, walk slower.",
                 "Cue: all day"),
                ("\U0001F91D I\u2019M FINE EITHER WAY",
                 "Before the first tense interaction, say it silently and mean it. You would like it to go well; you do not need it to.",
                 "Cue: before tension"),
            ],
        },
        {
            "slot": "presence",
            "label": "PRESENCE",
            "sub": "No performance in this one.",
            "accent": "#8a9ad0",
            "grad": "linear-gradient(135deg, rgba(90,105,160,0.30), rgba(52,62,105,0.14))",
            "items": [
                ("\U0001F9D8 NOT RELEVANT",
                 "When the optimizing narrative starts \u2014 how to improve this, what it should become \u2014 name it and take away its authority: "
                 "<em>not relevant to being present with my family.</em> It can stay. It does not get a vote.<br>"
                 "<span style=\"font-weight:400; font-size:13px;\">Scope: optimization thoughts, plus two that hide in free time \u2014 the LOOP (circling why am I like this) and the REPLAY (rehearsing a conversation already over). Not a general silencer: some internal signal is load-bearing, and emotion is not a thought to be dismissed. Two seconds, then back to one sense channel.</span>",
                 "Cue: the moment it starts"),
            ],
        },
    ]

    blocks = ""
    for s in sections:
        rows = ""
        for name, body, trigger in s["items"]:
            rows += (
                '<div class="pr-item" style="border-left:4px solid %s;">\n'
                '      <div class="pr-name">%s</div>\n'
                '      <div class="pr-body">%s</div>\n'
                '      <div class="pr-trigger">%s</div>\n'
                '    </div>\n    ' % (s["accent"], name, body, trigger)
            )
        blocks += (
            '<div class="pr-section" style="background:%s; border:2px solid %s;">\n'
            '    <div id="pimg-%s" class="pimg-band" onclick="pimgPick(\'%s\')">'
            '<span class="pimg-hint">tap to add your %s image</span></div>\n'
            '    <div class="pr-head" style="color:%s;">%s</div>\n'
            '    <div class="pr-sub">%s</div>\n'
            '    %s</div>\n  '
            % (s["grad"], s["accent"], s["slot"], s["slot"], s["label"],
               s["accent"], s["label"], s["sub"], rows)
        )

    cal_ai = (
        '<div class="pr-item" style="border-left:4px solid var(--text-bright); margin-top:4px;">\n'
        '      <div class="pr-name">\U0001F4F1 CAL AI BEFORE MEALS</div>\n'
        '      <div class="pr-body">Log nutrition in Cal AI before eating. Every meal. Non-negotiable.</div>\n'
        '      <div class="pr-trigger">Cue: every meal</div>\n'
        '    </div>\n  '
    )

    return (
        '  <div class="card" style="background: linear-gradient(135deg, rgba(255,215,0,0.16), rgba(255,140,0,0.08)); border: 3px double var(--text-bright);">\n'
        '    <div class="card-header"><span class="card-icon">\U0001F3AF</span><span>Paramount Protocol</span></div>\n'
        '    <div class="pr-intro">Train where it is easy. Groove the reflex. It shows up when it matters.</div>\n  '
        + blocks
        + cal_ai
        + '<div id="pimg-note" class="pr-note"></div>\n'
        '    <div class="pr-note">Counts are recorded in the evening debrief, not here. Images stay on this device and are never uploaded.</div>\n'
        '    <input type="file" id="pimg-file" accept="image/*" style="display:none;" onchange="pimgLoad(event)">\n'
        '  </div>'
    )



def render_prediction_card():
    """Prediction of the day — a client-side card. The prompt pool and rotation live in
    tlb-prompts.js (shared with think-like-boyd.html and the evening debrief) and the
    prediction store is the Think Like Boyd localStorage key on this device, so the card
    is accurate on whichever device the predictions are logged on. Static markup; no
    server-side data. Plain string on purpose: no f-string, so the JS braces stay literal."""
    return (
        '  <div class="card" id="pred-card">\n'
        '    <div class="card-header"><span class="card-icon">&#x1F52E;&#x1F334;</span><span>Prediction of the Day</span></div>\n'
        '    <div class="mini-card">\n'
        '      <div class="mini-title" id="pred-group" style="color:var(--text-light); opacity:0.8;">Loading&hellip;</div>\n'
        '      <div class="mini-detail" id="pred-q" style="font-size:15px; line-height:1.45; margin:6px 0 8px;"></div>\n'
        '      <div class="mini-detail" id="pred-status" style="font-size:12px; opacity:0.8;"></div>\n'
        '      <a href="./think-like-boyd.html" id="pred-link" style="display:block; text-align:center; margin-top:10px; padding:10px; border-radius:10px; background:rgba(74,157,232,0.28); border:1px solid rgba(74,157,232,0.55); color:#eaf4ff; font-weight:800; letter-spacing:0.06em; text-decoration:none; font-size:13px;">Write it before it happens &rarr;</a>\n'
        '    </div>\n'
        '  </div>\n'
        '  <script src="./tlb-prompts.js"></script>\n'
        '  <script>\n'
        '  (function(){\n'
        '    function ymd(d){ return d.getFullYear()+"-"+("0"+(d.getMonth()+1)).slice(-2)+"-"+("0"+d.getDate()).slice(-2); }\n'
        '    function go(){\n'
        '      var P=window.TLB_PROMPTS; var g=document.getElementById("pred-group"), q=document.getElementById("pred-q"), st=document.getElementById("pred-status");\n'
        '      if(!P){ g.textContent="Prompt pool unavailable"; return; }\n'
        '      var o={}; try{ o=JSON.parse(localStorage.getItem(P.KEY)||"{}")||{}; }catch(e){ o={}; }\n'
        '      if(typeof o!=="object"||Array.isArray(o)) o={}; if(!Array.isArray(o.preds)) o.preds=[];\n'
        '      var t=ymd(new Date()); var r=P.pick(t,o);\n'
        '      if(!r.pinned){ P.pin(o,t,r.idx); try{ localStorage.setItem(P.KEY, JSON.stringify(o)); }catch(e){} }\n'
        '      var TL={say:"what they\u2019ll say",happen:"what will happen",howlong:"how long",who:"who or which"};\n'
        '      g.textContent=P.GLABEL[r.p.g]+" \u00b7 "+TL[r.p.t];\n'
        '      q.textContent=r.p.q;\n'
        '      var n=P.loggedOn(o,t), due=P.dueBy(o,t).length, weak=P.weakestType(o);\n'
        '      st.textContent=(n?"\u2713 "+n+" logged today":"Nothing logged yet today")+(due?" \u00b7 "+due+" due to score tonight":"")+(weak?" \u00b7 leaning on "+TL[weak]+", your weakest":"");\n'
        '      var a=document.getElementById("pred-link"); if(due && n){ a.textContent="Score the ones due \u2192"; }\n'
        '    }\n'
        '    go();  /* the card markup is above this script; no need to wait for DOMContentLoaded */\n'
        '  })();\n'
        '  </script>\n'
    )


def render_today_link():
    """Link to today.html, the hour-by-hour page. Plain string, relative link
    (an absolute one opens a different storage jar on iOS). Added Dec 15 2026."""
    return ('  <a href="./today.html" id="today-link" style="display:flex; align-items:center; justify-content:space-between; gap:12px; margin:0 0 14px; padding:15px 18px; border-radius:14px; '
            'background:linear-gradient(135deg,#1450c8,#2f86e0); color:#fff; text-decoration:none; font-size:17px; font-weight:800;">'
            '<span>Today, hour by hour<span style="display:block; font-size:13px; font-weight:500; margin-top:2px;">Classes, appointments and your lists</span></span>'
            '<span style="font-size:22px;">&rarr;</span></a>')


def render_school_changes(today):
    """School calendar changes from the last three days, plus a loud warning if
    the clean copy (school_calendar.py) has stopped updating. Returns '' when
    there is nothing to say. Added Dec 22 2026."""
    import datetime as _sdt
    import html as _shtml
    try:
        with open("school-calendar.json", encoding="utf-8") as f:
            st = json.load(f)
    except Exception as e:
        CALENDAR_ERRORS.append(f"Clean school calendar: {type(e).__name__} {e}")
        return ''
    if st.get("error"):
        CALENDAR_ERRORS.append(
            f"Clean school calendar: school feed failing since {st.get('error_since')} "
            f"({_shtml.escape(st['error'])}) \u2014 your phone is showing the last good copy")
    else:
        try:
            age = (today - _sdt.date.fromisoformat(st.get("last_ok", ""))).days
        except ValueError:
            age = 99
        if age >= 2:
            CALENDAR_ERRORS.append(
                f"Clean school calendar: not refreshed since {st.get('last_ok') or 'ever'}")
    since = (today - _sdt.timedelta(days=2)).isoformat()
    rows = ''.join('<div style="padding:5px 0; font-size:14px; line-height:1.45; color:var(--text-bright);">'
                   + _shtml.escape(c["text"]) + '</div>'
                   for c in st.get("changes", []) if c.get("on", "") >= since)
    if not rows:
        return ''
    return ('  <div class="card" id="school-changes-card" style="background:rgba(20,80,200,0.18); '
            'border:1px solid rgba(26,95,168,0.7);">\n'
            '    <div class="card-header"><span class="card-icon">&#x1F3EB;</span>'
            '<span>School calendar changed</span></div>\n    ' + rows + '\n  </div>')


def render_winter_break(today):
    """Winter Break Protocol card: today's course item, sparring times and the
    twelve reps, in the style of the old Summer Protocol card. Shows only from
    Dec 23 2026 to Jan 3 2027 (decided when the brief is generated); returns ''
    on any other date, so it disappears without an edit. Plain strings, no
    f-string, so nothing here needs brace doubling. Added Dec 15 2026."""
    import datetime as _wdt
    start, end = _wdt.date(2026, 12, 23), _wdt.date(2027, 1, 3)
    if not (start <= today <= end):
        return ''
    habits = [('Sit', "Ten minutes with this week's Off Autopilot track, plus the three-minute breathing space at your set time.", 'Each morning', False),
         ('Not relevant',
          'Name it, say &ldquo;not relevant,&rdquo; and put your attention on one sense. For optimizing thoughts only, never painful ones.',
          'Self-improvement chatter starts',
          False),
         ('Pause', 'One long exhale, shoulders down, then act.', 'Before reacting, reaching or standing', False),
         ('Slow', 'About 20% slower than the impulse: reach, turn, walk, talk.', 'Any movement or speech', False),
         ('Predictions', 'Five a day with a percentage, scored when they come due. Make one about something you are dreading.', 'The morning push', False),
         ('If-then',
          'Turn it into a plan: &ldquo;If he says no, then I ask what would make it a yes.&rdquo; The worry is the cue.',
          'The morning predictions, and any &ldquo;what if&hellip;&rdquo; worry',
          False),
         ('Loop caught',
          'Exhale. Say what you are feeling. Ask: what is the one next step, and is it needed today? If there is no step now, write one line for tomorrow '
          'and put your attention outside your head.',
          'Bad news lands, most of all when you are already stressed',
          True),
         ('Three answers',
          'In your head: one true, one funny, one mean. Wait a beat, then say one at grocery-list pace. The mean one stays in your pocket.',
          'Someone throws a line at you',
          True),
         ('Second question',
          'Ask about a noun in their answer. Then do it again. No story of your own until asked.',
          'Someone is telling you something',
          True),
         ('Approach',
          'Eye contact, eyebrow flash, small head tilt, warm smile. Notice one thing about them worth appreciating and let that make the smile.',
          'The first second of meeting anyone',
          True),
         ('Room read',
          'Stop for a breath. What is normal here? What is different? Guess the mood before you open the door, then check.',
          'Any doorway',
          True),
         ('Next use', 'Ask when and where you will need it next, and put it there. Notice later whether you were right.', 'Any object in your hand', True)]
    sched = {'2026-12-23': [('course', 'Hosting test: open the pilot link on a phone that is not signed in to Claude.'),
                    ('course', 'Read and correct Lesson 1, The First Count.'),
                    ('record', 'Film the 60-second test clip by a window and send it to Clyde.')],
     '2026-12-24': [('course', 'Read and correct Lesson 2, The Scouts Were Wrong.')],
     '2026-12-25': [('off', 'Christmas Day. No course item and no sparring.')],
     '2026-12-26': [('off', 'Boxing Day. No course item and no sparring.')],
     '2026-12-27': [('course', 'Read and correct Lesson 3, The Gap.'),
                    ('record', 'In daylight: film the welcome and record Lesson 1.'),
                    ('review', 'Sunday review with your Tap Tally sync: any new habit near zero gets dropped or parked.')],
     '2026-12-28': [('course', 'Read and correct Lesson 4, 3:59.4.'),
                    ('course', 'Read and correct Lesson 5, The Flop.'),
                    ('note', 'Tap Tally cue phase begins today.')],
     '2026-12-29': [('course', 'Read and correct Lesson 6, Stack the Deck.'), ('record', 'In daylight: record Lesson 2.')],
     '2026-12-30': [('course', 'Read and correct Lesson 7, A Minute a Day.'),
                    ('course', 'Read and correct Lesson 8, Prototype 2,000.')],
     '2026-12-31': [('course', 'Read and correct Lesson 9, What the Numbers Say.'), ('record', 'In daylight: record Lesson 3.')],
     '2027-01-01': [('course', 'Read and correct Lesson 11, The New CEO Test.'),
                    ('course', 'Read and correct Lesson 12, Schwerpunkt.')],
     '2027-01-02': [('course', 'Send the pilot invitations.')],
     '2027-01-03': [('course', 'Go through the course start to finish as a tester would.'),
                    ('review', 'Write where each habit fires in Room 148, then the Sunday review.')]}
    kinds = {'course': ('COURSE', '#7fbfff'), 'record': ('RECORD', '#ff9a9a'), 'review': ('REVIEW', '#d4bcff'),
             'off': ('OFF', '#f5d76e'), 'note': ('NOTE', '#f5d76e')}
    items = sched.get(today.isoformat(), [])
    day_off = bool(items) and items[0][0] == 'off'
    day_n = (today - start).days + 1
    rows = ''
    for kind, text in items:
        label, col = kinds.get(kind, ('', '#7fbfff'))
        rows += ('<div style="display:flex; gap:9px; align-items:flex-start; padding:8px 0; border-top:1px solid rgba(255,255,255,0.14); font-size:14.5px; line-height:1.45; color:var(--text-bright);">'
                 '<span style="flex:none; font-size:10px; font-weight:800; letter-spacing:0.12em; padding:2px 7px; border-radius:999px; border:1px solid ' + col + '; color:' + col + '; margin-top:2px;">' + label + '</span>'
                 '<span>' + text + '</span></div>')
    if day_off:
        spar = '<div style="font-size:12.5px; color:var(--muted); margin-top:8px;">No sparring today.</div>'
    else:
        spar = ('<div style="font-size:12.5px; color:var(--text-light); margin-top:8px;"><b style="color:var(--text-bright);">Sparring</b> '
                '9:45 a.m. &middot; 4:30 p.m. &middot; 9:45 p.m. &mdash; three quick rounds each, pushed to your phone.</div>')
    reps = ''
    for name, do, cue, is_new in habits:
        col = '#b48cff' if is_new else '#4a9de8'
        tag = (' <span style="font-size:9.5px; font-weight:800; letter-spacing:0.12em; padding:1px 6px; border-radius:999px; background:rgba(180,140,255,0.22); border:1px solid rgba(180,140,255,0.55); color:#e0d0ff; vertical-align:middle;">NEW</span>') if is_new else ''
        reps += ('<div class="proto-drill" style="border-left-color:' + col + ';">'
                 '<div class="proto-name">' + name + tag + '</div>'
                 '<div class="proto-inst">' + do + '</div>'
                 '<div class="proto-trigger">Cue: ' + cue + '</div></div>\n    ')
    return ('  <div class="card" id="winter-break-card" style="background:linear-gradient(135deg, rgba(20,80,200,0.34), rgba(91,63,208,0.22)); border:1px solid rgba(122,175,255,0.55);">\n'
            '    <div class="card-header"><span class="card-icon">&#x2744;&#xFE0F;</span><span>Winter Break Protocol &mdash; Today&rsquo;s Reps</span></div>\n'
            '    <div style="font-size:10.5px; letter-spacing:0.2em; text-transform:uppercase; font-weight:800; color:#7fbfff;">Day ' + str(day_n) + ' of 12</div>\n'
            '    <div style="margin:6px 0 4px;">' + rows + '</div>\n'
            '    ' + spar + '\n'
            '    <div class="proto-intro" style="margin-top:14px;">Twelve habits, each its own goal. Stack them when you can. Count on the triple tap.</div>\n'
            '    ' + reps + '\n'
            '    <a href="./winter-break.html" style="display:block; text-align:center; margin-top:6px; padding:11px; border-radius:10px; background:rgba(74,157,232,0.30); border:1px solid rgba(74,157,232,0.6); color:#eaf4ff; font-weight:800; letter-spacing:0.06em; text-decoration:none; font-size:13px;">Open the protocol: ticks, stacks, course schedule &rarr;</a>\n'
            '  </div>')


def render_summer_protocol():
    """Build the Summer Protocol reference card — 7 drills, always visible.
    Pause/Trigger Breath, Opportunity Question and Slow Down were merged into
    the Five Paramount Goals card (July 24, 2026) where they carry tap counters."""
    drills = [
        ("\U0001F50D Camera Off",
         "In every conversation, find one genuine thing about the other person you didn\u2019t know. That\u2019s your only job.",
         "Cue: every conversation"),
        ("\U0001F9CD Posture Reset",
         "Every time you stand up: shoulders down, chest open, head level. Just the reset.",
         "Cue: every time you stand"),
        ("\U0001F91D I\u2019m Fine Either Way",
         "Before the first tense interaction, say it silently and mean it. You\u2019d like it to go well; you don\u2019t need it to.",
         "Cue: before tension \u00b7 binary: yes/no"),
        ("\U0001F4AC The Second Question",
         "When someone answers you, don\u2019t pivot to yourself. Ask one follow-up that goes deeper into what they said.",
         "Cue: every conversation"),
        ("\U0001F6D1 Boundary Rep",
         "State one preference or decline one small thing. No qualifier, no apology. Let the silence sit.",
         "Cue: once daily \u00b7 binary: yes/no"),
        ("\u2694\uFE0F Warrior Promise",
         "Name the one hard thing you\u2019re avoiding. Do it first, before the easy stuff.",
         "Cue: morning \u00b7 binary: yes/no"),
        ("\u2764\uFE0F Warmth Rep",
         "Give one specific, sincere appreciation to someone. Not \u2018you\u2019re great\u2019 \u2014 something true and particular.",
         "Cue: once daily"),
    ]
    rows = ""
    for name, instruction, trigger in drills:
        rows += f'''<div class="proto-drill">
      <div class="proto-name">{name}</div>
      <div class="proto-inst">{instruction}</div>
      <div class="proto-trigger">{trigger}</div>
    </div>\n    '''
    return f'''  <div class="card">
    <div class="card-header"><span class="card-icon">&#x1F525;&#x1F334;</span><span>Summer Protocol \u2014 Today\u2019s Reps</span></div>
    <div class="proto-intro">Train where it\u2019s easy. Groove the reflex. It shows up when it matters.<br><span style="font-size:11px; opacity:0.75;">Pause, Slow Down and the Opportunity Question now live in the Five Paramount Goals card above, with counters.</span></div>
    {rows}</div>'''


def get_sports_updates():
    """Comprehensive sports intel: API for MLB/NHL/NFL, hardcoded for CFL/Soccer/Rugby/NLL."""
    import urllib.request, json, re
    from datetime import date, datetime, timedelta, timezone as _timezone
    import zoneinfo
    PT = zoneinfo.ZoneInfo("America/Vancouver")

    def espn_get(url, label=None, errors=None):
        """Fetch JSON. On ANY failure record it so the brief shows it. Returns
        None on failure — callers must treat None as 'no data', never as
        'offseason'. Pass `errors` to collect into a local list instead of
        SPORTS_ERRORS, so a multi-probe feed reports one line, not one per try."""
        tag = label or url
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = r.read().decode()
            return json.loads(raw)
        except Exception as e:
            msg = f"{tag}: {type(e).__name__} {e}"
            (errors if errors is not None else SPORTS_ERRORS).append(msg)
            print(f"ESPN fetch failed ({url}): {e}")
            return None

    def extract_score(raw):
        if raw is None: return "?"
        if isinstance(raw, dict): return str(raw.get("displayValue", raw.get("value", "?")))
        return str(raw)

    def to_pt(dt_str):
        dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        return dt.astimezone(PT)

    def parse_game(date_str, time_str):
        """Parse a game date/time string into a date object. date_str: 'YYYY-MM-DD', time_str: 'H:MM PM PT'"""
        try:
            return datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %I:%M %p PT").replace(tzinfo=PT)
        except:
            try:
                return datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=PT)
            except:
                return None

    today = datetime.now(PT).date()
    lines = []

    def _ics_events(url, label):
        """Return [(datetime_pt, title)] from one ICS feed. Never raises."""
        out = []
        try:
            _rq = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(_rq, timeout=10) as _r:
                raw = _r.read().decode("utf-8", errors="ignore")
        except Exception as e:
            SPORTS_ERRORS.append(f"{label}: {type(e).__name__} {e}")
            return out
        raw = raw.replace("\r\n", "\n").replace("\n ", "").replace("\n\t", "")
        for blk in raw.split("BEGIN:VEVENT")[1:]:
            title, ds, ds_line = "", "", ""
            for ln in blk.splitlines():
                if ln.startswith("SUMMARY"):
                    title = ln.split(":", 1)[-1].strip()
                elif ln.startswith("DTSTART") and not ds:
                    ds_line = ln
                    ds = ln.split(":", 1)[-1].strip()
            if not (title and ds):
                continue
            try:
                if re.match(r"^\d{8}$", ds):
                    _d = datetime.strptime(ds, "%Y%m%d").date()
                    dt = datetime.combine(_d, datetime.min.time()).replace(tzinfo=PT)
                elif ds.endswith("Z"):
                    dt = datetime.strptime(ds, "%Y%m%dT%H%M%SZ").replace(
                        tzinfo=_timezone.utc).astimezone(PT)
                elif "T" in ds and len(ds) >= 15:
                    # A floating DTSTART carries its zone in the TZID parameter,
                    # NOT in the value. Rangers publishes Europe/London times this
                    # way — assuming Pacific put a 3pm Glasgow kickoff on the brief
                    # as 3pm PT, eight hours out. Honour TZID; fall back to PT.
                    _evtz = PT
                    _m = re.search(r"TZID=([^;:]+)", ds_line)
                    if _m:
                        try:
                            _evtz = zoneinfo.ZoneInfo(_m.group(1).strip())
                        except Exception:
                            _evtz = PT
                    dt = datetime.strptime(ds[:15], "%Y%m%dT%H%M%S").replace(
                        tzinfo=_evtz).astimezone(PT)
                else:
                    continue
            except Exception:
                continue
            out.append((dt, title))
        return out







    # ══════════════════════════════════════════════════════════════════════════
    # BUILD OUTPUT
    # ══════════════════════════════════════════════════════════════════════════

    # ── CFL: today's games, BC Lions, and the playoff bracket ─────────────────
    # Rebuilt Oct 2 2026. Replaces TWO frozen arrays (BC_LIONS and CFL_SCHEDULE)
    # that were hand-typed from CFL.ca, both of which ran out this month and
    # neither of which could ever show a playoff game.
    #
    # Source: the CFL's own schedule endpoint. No key, just a browser UA.
    # VERIFIED LIVE from Sean's Mac 2026-10-02: 95 fixtures for seasonId=75.
    # Fields (there is NO game_status field — completion is tested by the
    # presence of a score): ID, season_id, week, home_team_id, away_team_id,
    # game_type_id, start_at (UTC), start_at_local, home_team_score,
    # away_team_score, venue_id.
    #
    # ★ PLAYOFFS ARE CARRIED AS PLACEHOLDER ROWS from the start of the season,
    #   with null team ids that populate as clubs qualify. Confirmed present:
    #   Eastern + Western Semi-Finals Oct 31, both Finals Nov 7, Grey Cup Nov 15.
    #   So BC's playoff games appear here automatically the moment the league
    #   fills them in — which is the whole reason for this rewrite.
    #
    # ⚠ seasonId is NOT derivable from the year (75=2026, 34=2025, 33=2024), so
    #   it is hardcoded and WILL need a new value for 2027. The year check below
    #   turns that into a loud banner line rather than a silent empty card.
    CFL_SEASON_ID = 75          # 2026. Re-discover by hand for 2027.
    CFL_BC_TEAM_ID = 1
    # Team ids carry no names in the payload and cfl.ca/api/v1/content/data/teams
    # 404s, so this map is hardcoded. NOT guessed: ids 1/6/13/19/20 were pinned
    # from BC's own October fixtures, and 8/11/17 from matching the Oct 2-3 rows
    # against the published Week 18 schedule (Hamilton at Ottawa, Calgary at
    # Saskatchewan, Winnipeg at Montreal), with kickoff times corroborating.
    # 7 is Edmonton by elimination — sound because the league has exactly nine
    # teams and the other eight are directly confirmed. Verified 2026-10-02.
    CFL_TEAMS = {
        1: "BC Lions", 6: "Calgary Stampeders", 7: "Edmonton Elks",
        8: "Hamilton Tiger-Cats", 11: "Montreal Alouettes",
        13: "Ottawa Redblacks", 17: "Saskatchewan Roughriders",
        19: "Toronto Argonauts", 20: "Winnipeg Blue Bombers",
    }
    CFL_ROUNDS = {2: "Eastern Semi-Final", 3: "Western Semi-Final",
                  4: "Eastern Final", 5: "Western Final", 6: "Grey Cup"}
    try:
        _cfl = espn_get(
            "https://cfl.ca/api/v1/content/data/schedule"
            f"?seasonId={CFL_SEASON_ID}",
            label="CFL schedule (cfl.ca)",
        )
        _fx = [g for g in ((_cfl or {}).get("fixtures") or []) if g.get("start_at")]
        if _fx:
            _years = {to_pt(g["start_at"]).year for g in _fx}
            if today.year not in _years:
                SPORTS_ERRORS.append(
                    f"CFL: seasonId={CFL_SEASON_ID} returned only {sorted(_years)} — "
                    "the hardcoded season id is stale and needs a new value")

            def _tname(tid):
                return CFL_TEAMS.get(tid) or (f"team {tid}" if tid else "TBD")

            def _played(g):
                return g.get("home_team_score") is not None and \
                       g.get("away_team_score") is not None

            _fx.sort(key=lambda g: to_pt(g["start_at"]))

            # Today's CFL slate, derived rather than hand-typed
            _ct = [g for g in _fx if to_pt(g["start_at"]).date() == today
                   and g.get("home_team_id") and g.get("away_team_id")]
            if _ct:
                lines.append("🏈 CFL TODAY:")
                for g in _ct:
                    lines.append(f"  {_tname(g.get('away_team_id'))} @ "
                                 f"{_tname(g.get('home_team_id'))} — "
                                 f"{to_pt(g['start_at']).strftime('%-I:%M %p PT')}")

            # BC Lions — regular season AND playoffs, since a playoff row starts
            # naming BC as soon as they qualify
            _bc = [g for g in _fx if CFL_BC_TEAM_ID in
                   (g.get("home_team_id"), g.get("away_team_id"))]
            _bc_done = [g for g in _bc if _played(g)]
            _bc_ahead = [g for g in _bc if not _played(g)
                         and to_pt(g["start_at"]).date() >= today]

            if _bc_done:
                g = _bc_done[-1]
                _home = g.get("home_team_id") == CFL_BC_TEAM_ID
                _bs = g.get("home_team_score") if _home else g.get("away_team_score")
                _os = g.get("away_team_score") if _home else g.get("home_team_score")
                _opp = _tname(g.get("away_team_id") if _home else g.get("home_team_id"))
                _rd = CFL_ROUNDS.get(g.get("game_type_id"))
                lines.append(
                    f"🦁 BC Lions {'✅ W' if _bs > _os else '❌ L'} {_bs}–{_os} "
                    f"{'vs' if _home else '@'} {_opp} "
                    f"({to_pt(g['start_at']).strftime('%b %d')})"
                    + (f" — {_rd}" if _rd else ""))

            if _bc_ahead:
                g = _bc_ahead[0]
                _home = g.get("home_team_id") == CFL_BC_TEAM_ID
                _opp = _tname(g.get("away_team_id") if _home else g.get("home_team_id"))
                _rd = CFL_ROUNDS.get(g.get("game_type_id"))
                _dt = to_pt(g["start_at"])
                _tag = f" — {_rd}" if _rd else ""
                if _dt.date() == today:
                    lines.append(f"🦁 BC LIONS TODAY: {'vs' if _home else '@'} {_opp} "
                                 f"— {_dt.strftime('%-I:%M %p PT')}{_tag}")
                else:
                    lines.append(f"🦁 BC Lions next: {'vs' if _home else '@'} {_opp} "
                                 f"— {_dt.strftime('%a %b %d %-I:%M %p PT')}{_tag}")
            elif _bc_done:
                lines.append("🦁 BC Lions — no further games scheduled")

            # Playoff bracket: show the upcoming rounds even while the teams are
            # still TBD, so the dates are known before BC's place in them is.
            _po = [g for g in _fx if (g.get("game_type_id") or 0) >= 2
                   and to_pt(g["start_at"]).date() >= today and not _played(g)]
            if _po and not _bc_ahead:
                for g in _po[:2]:
                    _rd = CFL_ROUNDS.get(g.get("game_type_id"), "Playoff")
                    _teams = (f"{_tname(g.get('away_team_id'))} @ "
                              f"{_tname(g.get('home_team_id'))}"
                              if g.get("home_team_id") and g.get("away_team_id")
                              else "teams TBD")
                    lines.append(f"🏈 CFL {_rd}: {_teams} — "
                                 f"{to_pt(g['start_at']).strftime('%a %b %d %-I:%M %p PT')}")
        elif _cfl is not None:
            lines.append("🦁 BC Lions — CFL feed returned no fixtures")
            SPORTS_ERRORS.append("CFL: schedule endpoint answered but carried no fixtures")
        else:
            lines.append("🦁 BC Lions — CFL FEED DOWN (see feed errors above)")
    except Exception as e:
        SPORTS_ERRORS.append(f"CFL block: {type(e).__name__} {e}")
        lines.append("🦁 BC Lions — CFL feed error (see feed errors above)")

    # ── Blue Jays ─────────────────────────────────────────────────────────────
    # Rebuilt Sep 30 2026. Was ESPN, which returns HTTP 403 to datacenter IPs and
    # so never answered the Actions runner. Source is now MLB's own statsapi:
    # no key, and gameTypes covers regular season AND the postseason rounds
    # (R regular, F wild card, D division, L league championship, W World Series)
    # so October does not silently look like an empty schedule.
    try:
        _mlb_from = (today - timedelta(days=5)).isoformat()
        _mlb_to   = (today + timedelta(days=10)).isoformat()
        _mlb = espn_get(
            "https://statsapi.mlb.com/api/v1/schedule?sportId=1&teamId=141"
            f"&startDate={_mlb_from}&endDate={_mlb_to}&gameTypes=R,F,D,L,W",
            label="MLB Blue Jays schedule (statsapi.mlb.com)",
        )
        _mlb_games = []
        for _day in ((_mlb or {}).get("dates") or []):
            for _g in (_day.get("games") or []):
                if _g.get("gameDate"):
                    _mlb_games.append(_g)
        if _mlb_games:
            _mlb_games.sort(key=lambda g: to_pt(g["gameDate"]))

            def _tor(g):
                """Return (jays_side, opponent_side)."""
                a = (g.get("teams") or {}).get("away") or {}
                h = (g.get("teams") or {}).get("home") or {}
                return (a, h) if (a.get("team") or {}).get("id") == 141 else (h, a)

            _state = lambda g: str(((g.get("status") or {}).get("abstractGameState") or "")).lower()
            _final = [g for g in _mlb_games if _state(g) == "final"]
            _live  = [g for g in _mlb_games if _state(g) == "live"]
            _ahead = [g for g in _mlb_games if _state(g) == "preview"
                      and to_pt(g["gameDate"]).date() >= today]

            if _final:
                _g = _final[-1]
                _j, _o = _tor(_g)
                _js, _osc = _j.get("score"), _o.get("score")
                _res = "✅ W" if (isinstance(_js, int) and isinstance(_osc, int) and _js > _osc) else "❌ L"
                _ha = "vs" if (((_g.get("teams") or {}).get("home") or {}).get("team") or {}).get("id") == 141 else "@"
                lines.append(f"⚾ Blue Jays {_res} {_js}–{_osc} {_ha} "
                             f"{((_o.get('team') or {}).get('name','?'))} "
                             f"({to_pt(_g['gameDate']).strftime('%b %d')})")

            if _live:
                _g = _live[0]
                _j, _o = _tor(_g)
                _ha = "vs" if (((_g.get("teams") or {}).get("home") or {}).get("team") or {}).get("id") == 141 else "@"
                lines.append(f"⚾ BLUE JAYS LIVE NOW: {_ha} {((_o.get('team') or {}).get('name','?'))} "
                             f"— {_j.get('score','?')}–{_o.get('score','?')}")

            if _ahead:
                _g = _ahead[0]
                _j, _o = _tor(_g)
                _ha = "vs" if (((_g.get("teams") or {}).get("home") or {}).get("team") or {}).get("id") == 141 else "@"
                _dt = to_pt(_g["gameDate"])
                if _dt.date() == today:
                    lines.append(f"⚾ BLUE JAYS TODAY: {_ha} {((_o.get('team') or {}).get('name','?'))} "
                                 f"— {_dt.strftime('%-I:%M %p PT')}")
                else:
                    lines.append(f"⚾ Blue Jays next: {_ha} {((_o.get('team') or {}).get('name','?'))} "
                                 f"— {_dt.strftime('%a %b %d %-I:%M %p PT')}")
            elif not _live:
                lines.append("⚾ Blue Jays — no game scheduled in the next 10 days")
        elif _mlb is not None:
            lines.append("⚾ Blue Jays — no games in the queried window")
        else:
            lines.append("⚾ Blue Jays — MLB FEED DOWN (see feed errors above)")
    except Exception as e:
        SPORTS_ERRORS.append(f"MLB Blue Jays block: {type(e).__name__} {e}")
        print(f"Jays error: {e}")

    # ── Vancouver Canadians (MiLB) ────────────────────────────────────────────
    try:
        data = None
        try:
            req = urllib.request.Request(
                # Window DERIVED from today (was frozen at Jun-Aug 2026, which
                # made this call structurally incapable of ever returning a game
                # again). Season year comes from the current date too.
                "https://bdfed.stitch.mlbinfra.com/bdfed/transform-milb-schedule"
                f"?stitch_env=prod&season={today.year}&teamId=578&sportId=12"
                f"&gameType=R&startDate={(today - timedelta(days=3)).isoformat()}"
                f"&endDate={(today + timedelta(days=45)).isoformat()}"
                "&hydrate=team,linescore",
                headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=10) as r:
                data = json.loads(r.read().decode())
        except Exception as _ce:
            SPORTS_ERRORS.append(f"Vancouver Canadians (MiLB) fetch: {type(_ce).__name__} {_ce}")
            data = None
        _cs_lines_before = len(lines)
        if data:
            dates = data.get("dates", [])
            for game_date_obj in dates:
                game_date_str = game_date_obj.get("date", "")
                try:
                    gd = datetime.strptime(game_date_str, "%Y-%m-%d").date()
                except:
                    continue
                if gd == today:
                    for g in game_date_obj.get("games", []):
                        away = g.get("teams", {}).get("away", {}).get("team", {}).get("name", "?")
                        home = g.get("teams", {}).get("home", {}).get("team", {}).get("name", "?")
                        game_time = g.get("gameDate", "")
                        if game_time:
                            try:
                                gt = datetime.fromisoformat(game_time.replace("Z", "+00:00")).astimezone(PT)
                                lines.append(f"⚾ C's TODAY: {away} @ {home} — {gt.strftime('%-I:%M %p PT')}")
                            except:
                                lines.append(f"⚾ C's TODAY: {away} @ {home}")
                    break
                elif gd > today:
                    for g in game_date_obj.get("games", []):
                        away = g.get("teams", {}).get("away", {}).get("team", {}).get("name", "?")
                        home = g.get("teams", {}).get("home", {}).get("team", {}).get("name", "?")
                        game_time = g.get("gameDate", "")
                        if game_time:
                            try:
                                gt = datetime.fromisoformat(game_time.replace("Z", "+00:00")).astimezone(PT)
                                lines.append(f"⚾ C's next: {away} @ {home} — {gt.strftime('%a %b %d %-I:%M %p PT')}")
                            except:
                                lines.append(f"⚾ C's next: {away} @ {home} — {game_date_str}")
                    break
        if len(lines) == _cs_lines_before:
            lines.append("⚾ Vancouver Canadians — no games in the next 45 days "
                         "(season runs Jun–Sep)")
    except Exception as e:
        SPORTS_ERRORS.append(f"Vancouver Canadians (MiLB): {type(e).__name__} {e}")
        print(f"Canadians error: {e}")
        lines.append("⚾ Vancouver Canadians — schedule unavailable")

    # ── Vancouver Warriors (NLL) ──────────────────────────────────────────────
    # Hardcoded from the team's own 2026-27 schedule poster, supplied by Sean
    # Oct 1 2026. NO FEED EXISTS: the NLL left HockeyTech 8 days into 2024-25 and
    # that feed is frozen in Dec 2024; nll.com is client-rendered; the ticket
    # site's schedule asset sits behind a robots.txt disallow. Unprobed lead:
    # nllmetaserver.aordev.com
    # OPPONENTS DELIBERATELY ABSENT: the poster shows crests as images, and the
    # one text source found contradicted it on the Dec 5 fixture, so naming
    # opponents would have been a guess. Dates/times verified a different way —
    # all 18 weekdays printed on the poster match the real 2026/27 calendar.
    # All times PT. THIS LIST RUNS OUT after 2027-04-25 and says so when it does.
    VANCOUVER_WARRIORS = [
        ("2026-12-05", "6:00 PM"), ("2026-12-18", "7:00 PM"),
        ("2027-01-02", "5:00 PM"), ("2027-01-03", "3:00 PM"),
        ("2027-01-08", "7:00 PM"), ("2027-01-15", "7:00 PM"),
        ("2027-01-22", "4:30 PM"), ("2027-02-06", "7:00 PM"),
        ("2027-02-12", "7:00 PM"), ("2027-02-20", "9:00 PM"),
        ("2027-03-05", "7:00 PM"), ("2027-03-19", "7:00 PM"),
        ("2027-03-26", "6:00 PM"), ("2027-04-02", "7:00 PM"),
        ("2027-04-03", "6:00 PM"), ("2027-04-09", "4:30 PM"),
        ("2027-04-17", "7:00 PM"), ("2027-04-25", "3:00 PM"),
    ]
    _wr = [(datetime.strptime(d, "%Y-%m-%d").date(), t) for d, t in VANCOUVER_WARRIORS]
    _wr_today = [(d, t) for d, t in _wr if d == today]
    _wr_next = [(d, t) for d, t in _wr if d > today]
    for _d, _t in _wr_today:
        lines.append(f"\U0001F94D WARRIORS TODAY: {_t} PT (opponent not in the poster data)")
    for _i, (_d, _t) in enumerate(_wr_next[:2]):
        lines.append(f"\U0001F94D Warriors {'next' if _i == 0 else 'then'}: "
                     f"{_d.strftime('%a %b %d')} {_t} PT")
    if not _wr_today and not _wr_next:
        lines.append("\U0001F94D Warriors — 2026-27 schedule exhausted, needs next season's dates")
        SPORTS_ERRORS.append(
            "Vancouver Warriors: the hardcoded 2026-27 schedule has run out — "
            "no games remain in the list, so it needs replacing with next season's")

    # ── Team fixture feeds (ICS) ──────────────────────────────────────────────
    # Added Oct 1 2026, replacing hand-maintained sports_facts.json entries that
    # had rotted to 70+ days old. IMPORTANT: ICS carries FIXTURES ONLY, no scores,
    # so these lines show upcoming games and never results — unlike the Canucks
    # and Jays, which have real APIs. A feed that dies, or that quietly stops
    # carrying future fixtures, says so in the banner rather than going silent.
    for _f in SPORTS_ICS_FEEDS:
        _label = _f["label"]
        _evs = sorted(_ics_events(_f["url"], f"{_label} schedule (ICS)"), key=lambda x: x[0])
        _needle = _f.get("filter")
        if _needle:
            _evs = [e for e in _evs if _needle.lower() in e[1].lower()]
        _ft = [e for e in _evs if e[0].date() == today]
        _fa = [e for e in _evs if e[0].date() > today]
        for _dt, _t in _ft:
            lines.append(f"{_f['icon']} {_label.upper()} TODAY: {_t} "
                         f"— {_dt.strftime('%-I:%M %p PT')}")
        for _i, (_dt, _t) in enumerate(_fa[: _f.get("show", 2)]):
            lines.append(f"{_f['icon']} {_label} {'next' if _i == 0 else 'then'}: {_t} "
                         f"— {_dt.strftime('%a %b %d %-I:%M %p PT')}")
        if not _ft and not _fa:
            if any(_label in _e for _e in SPORTS_ERRORS):
                lines.append(f"{_f['icon']} {_label} — FEED DOWN (see feed errors above)")
            else:
                lines.append(f"{_f['icon']} {_label} — no upcoming fixtures in the feed")
                SPORTS_ERRORS.append(
                    f"{_label}: feed fetched but carries no future fixtures — "
                    "check the source is still being maintained")

    # ── Canucks ───────────────────────────────────────────────────────────────
    # Rebuilt Sep 30 2026 (v2). v1 used ESPN, which returns HTTP 403 to
    # datacenter IPs — the GitHub Actions runner can never reach it, which is why
    # every ESPN line silently vanished from the brief in early August. Source is
    # now the NHL's own public API: no key, and ONE call returns preseason and
    # regular season together with scores and game state.
    #   - completed  : gameState OFF / FINAL
    #   - in progress: gameState LIVE / CRIT
    #   - upcoming   : gameState FUT / PRE
    #   - gameType 1 = preseason, 2 = regular season, 3 = playoffs
    # A dead feed says so out loud; it never claims an offseason.
    try:
        def _nm(v, default="?"):
            """NHL fields arrive either as a plain string or {'default': 'Oilers'}."""
            if isinstance(v, dict):
                return v.get("default") or v.get("en") or default
            return v if v else default

        _nhl_errs = []
        _d = espn_get(
            "https://api-web.nhle.com/v1/club-schedule-season/VAN/now",
            label="NHL Canucks schedule (api-web.nhle.com)",
            errors=_nhl_errs,
        )
        _games = [g for g in ((_d or {}).get("games") or []) if g.get("startTimeUTC")]

        def _side(g):
            """Return (canucks_side, opponent_side)."""
            a, h = g.get("awayTeam") or {}, g.get("homeTeam") or {}
            return (a, h) if a.get("abbrev") == "VAN" else (h, a)

        if _games:
            _games.sort(key=lambda g: to_pt(g["startTimeUTC"]))
            _done = [g for g in _games if str(g.get("gameState", "")).upper() in ("OFF", "FINAL")]
            _live = [g for g in _games if str(g.get("gameState", "")).upper() in ("LIVE", "CRIT")]
            _next = [g for g in _games if str(g.get("gameState", "")).upper() in ("FUT", "PRE")
                     and to_pt(g["startTimeUTC"]).date() >= today]

            if _done:
                _g = _done[-1]
                _van, _opp = _side(_g)
                _vs, _os = _van.get("score"), _opp.get("score")
                _res = "✅ W" if (isinstance(_vs, int) and isinstance(_os, int) and _vs > _os) else "❌ L"
                _ha = "vs" if (_g.get("homeTeam") or {}).get("abbrev") == "VAN" else "@"
                _tag = {1: " (preseason)", 3: " (playoffs)"}.get(_g.get("gameType"), "")
                lines.append(
                    f"🏒 Canucks {_res} {_vs}–{_os} {_ha} {_opp.get('abbrev','?')} "
                    f"({to_pt(_g['startTimeUTC']).strftime('%b %d')}){_tag}"
                )

            if _live:
                _g = _live[0]
                _van, _opp = _side(_g)
                _ha = "vs" if (_g.get("homeTeam") or {}).get("abbrev") == "VAN" else "@"
                lines.append(f"🏒 CANUCKS LIVE NOW: {_ha} {_nm(_opp.get('commonName'))} "
                             f"— {_van.get('score','?')}–{_opp.get('score','?')}")

            if _next:
                _g = _next[0]
                _van, _opp = _side(_g)
                _ha = "vs" if (_g.get("homeTeam") or {}).get("abbrev") == "VAN" else "@"
                _dt = to_pt(_g["startTimeUTC"])
                _tag = {1: " (preseason)", 3: " (playoffs)"}.get(_g.get("gameType"), "")
                if _dt.date() == today:
                    lines.append(f"🏒 CANUCKS TODAY: {_ha} {_nm(_opp.get('commonName'))} "
                                 f"— {_dt.strftime('%-I:%M %p PT')}{_tag}")
                else:
                    lines.append(f"🏒 Canucks next: {_ha} {_nm(_opp.get('commonName'))} "
                                 f"— {_dt.strftime('%a %b %d %-I:%M %p PT')}{_tag}")
            elif not _done and not _live:
                lines.append("🏒 Canucks — no games found in the NHL feed")
        elif _d is not None:
            lines.append("🏒 Canucks — NHL feed returned no games (see feed errors above)")
            SPORTS_ERRORS.append("NHL Canucks: api-web.nhle.com answered but returned zero games")
        else:
            lines.append("🏒 Canucks — NHL FEED DOWN (see feed errors above)")
            SPORTS_ERRORS.append(
                "NHL Canucks: " + (_nhl_errs[0].split(": ", 1)[-1] if _nhl_errs else "no response")
            )
    except Exception as e:
        SPORTS_ERRORS.append(f"NHL Canucks block: {type(e).__name__} {e}")
        lines.append("🏒 Canucks — NHL feed error (see feed errors above)")

    # ── Manually-maintained facts, with visible staleness ─────────────────────
    _meta = SPORTS_FACTS.get("_meta", {})
    for t in SPORTS_FACTS.get("teams", []):
        if t.get("key") == "canucks":
            continue  # Canucks handled by the live block above
        age, cls, label = fact_age_badge(t.get("verified_on", ""), _meta)
        lines.append(f'{t.get("icon","")} {t.get("label","")} — {t.get("status","")} '
                     f'<span class="fact-age {cls}">{label}</span>')
        # Escalation added Oct 1 2026: a badge is easy to stop seeing. Anything
        # past stale_days also shouts in the banner, so a rotten hand-kept fact
        # is as visible as a dead feed.
        if age >= _meta.get("stale_days", 45):
            SPORTS_ERRORS.append(
                f'STALE FACT, {age}d old: {t.get("label","")} — hand-maintained, '
                'no feed behind it, needs checking')

    # ── UFC Fighter Tracking ──────────────────────────────────────────────────
    lines.append("\n🥊 UFC Fighter Watch:")
    for f in SPORTS_FACTS.get("fighters", []):
        age, cls, label = fact_age_badge(f.get("verified_on", ""), _meta)
        lines.append(f'  {f.get("name","")}: {f.get("last","")} | Next: {f.get("next","")} '
                     f'<span class="fact-age {cls}">{label}</span>')
        if age >= _meta.get("stale_days", 45):
            SPORTS_ERRORS.append(
                f'STALE FACT, {age}d old: {f.get("name","")} — hand-maintained, '
                'no fighter feed exists, needs checking')

    # ── Fight cards: UFC + BKFC ───────────────────────────────────────────────
    # Rebuilt Sep 30 2026. The ESPN MMA scoreboard is gone: it 403s the Actions
    # runner like every other ESPN endpoint, and it only ever printed an event
    # NAME anyway. UFC now comes from the ICS feed the brief already subscribes
    # to and already fetches successfully. BKFC has no feed at all, so it is
    # parsed from Wikipedia wikitext — a SCRAPE, and flagged as one: if the table
    # shape changes this reports loudly instead of silently dropping BKFC.
    def _wiki_clean(txt):
        txt = re.sub(r"\{\{\s*flagicon[^}]*\}\}", "", txt)
        txt = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", txt)
        txt = re.sub(r"\[\[([^\]]*)\]\]", r"\1", txt)
        txt = re.sub(r"\{\{[^}]*\}\}", "", txt)
        txt = txt.replace(chr(39) * 3, "").replace(chr(39) * 2, "")
        return txt.strip(" |#")

    def _wiki_date(cell):
        """Parse {{dts|2026|January|17}}, {{dts|2026|10|03}} or plain 'October 3, 2026'."""
        m = re.search(r"\{\{\s*dts\s*\|([^}]*)\}\}", cell, re.I)
        if m:
            parts = [x.strip() for x in m.group(1).split("|") if x.strip() and "=" not in x]
            if len(parts) >= 3:
                try:
                    _y = int(parts[0])
                    _dd = int(parts[2])
                    _mo = int(parts[1]) if parts[1].isdigit() else \
                        datetime.strptime(parts[1][:3], "%b").month
                    return date(_y, _mo, _dd)
                except Exception:
                    return None
        plain = _wiki_clean(cell)
        for fmt in ("%B %d, %Y", "%d %B %Y", "%b %d, %Y"):
            try:
                return datetime.strptime(plain, fmt).date()
            except Exception:
                continue
        return None

    def _bkfc_events(year):
        """Parse the 'List of events' table from Wikipedia wikitext. None = failed."""
        out = []
        label = f"BKFC schedule (Wikipedia {year})"
        url = ("https://en.wikipedia.org/w/index.php?title="
               f"{year}_in_Bare_Knuckle_Fighting_Championship&action=raw")
        try:
            _rq = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(_rq, timeout=10) as _r:
                wt = _r.read().decode("utf-8", errors="ignore")
        except Exception as e:
            SPORTS_ERRORS.append(f"{label}: {type(e).__name__} {e}")
            return None
        anchor = re.search(r"==\s*List of events\s*==", wt, re.I)
        if not anchor:
            SPORTS_ERRORS.append(f"{label}: no 'List of events' section — page structure changed")
            return None
        body = wt[anchor.end():]
        tbl = re.search(r"\{\|.*?\n\|\}", body, re.S)
        if not tbl:
            SPORTS_ERRORS.append(f"{label}: no wikitable after 'List of events'")
            return None
        for row in tbl.group(0).split("\n|-")[1:]:
            cells = [c for c in re.split(r"\n\|(?!\})", row) if c.strip()]
            if len(cells) < 3:
                continue
            when = _wiki_date(cells[2])
            name = _wiki_clean(cells[1])
            if when and name:
                out.append((when, name))
        if not out:
            SPORTS_ERRORS.append(f"{label}: table found but no rows parsed — format changed")
            return None
        return out

    # UFC — from the ICS feed the brief already subscribes to
    _ufc_url = next((u for n, u in SUBSCRIBED_ICS_URLS if n == "UFC Events"), None)
    if not _ufc_url:
        SPORTS_ERRORS.append("UFC: the 'UFC Events' ICS feed is no longer in SUBSCRIBED_ICS_URLS")
    else:
        _ufc = sorted(_ics_events(_ufc_url, "UFC schedule (ICS)"), key=lambda x: x[0])
        _u_today = [e for e in _ufc if e[0].date() == today]
        _u_next = [e for e in _ufc if e[0].date() > today]
        for _dt, _t in _u_today:
            lines.append(f"🥊 UFC TODAY: {_t} — {_dt.strftime('%-I:%M %p PT')}")
        for _i, (_dt, _t) in enumerate(_u_next[:2]):
            lines.append(f"🥊 UFC {'next' if _i == 0 else 'then'}: {_t} "
                         f"— {_dt.strftime('%a %b %d %-I:%M %p PT')}")
        if not _u_today and not _u_next and not any("UFC schedule" in e for e in SPORTS_ERRORS):
            lines.append("🥊 UFC — no upcoming events in the feed")

    # BKFC — scraped from Wikipedia; rolls to next year's page late in the year
    _bk = _bkfc_events(today.year)
    if _bk is not None:
        _b_ahead = [e for e in _bk if e[0] >= today]
        if not _b_ahead:
            _nxt = _bkfc_events(today.year + 1)
            if _nxt:
                _b_ahead = [e for e in _nxt if e[0] >= today]
        _b_ahead.sort(key=lambda x: x[0])
        for _d, _t in [e for e in _b_ahead if e[0] == today]:
            lines.append(f"👊 BKFC TODAY: {_t}")
        _future = [e for e in _b_ahead if e[0] > today]
        for _i, (_d, _t) in enumerate(_future[:2]):
            lines.append(f"👊 BKFC {'next' if _i == 0 else 'then'}: {_t} "
                         f"— {_d.strftime('%a %b %d')}")
        if not _b_ahead:
            lines.append("👊 BKFC — no upcoming events listed")
    else:
        lines.append("👊 BKFC — schedule source unavailable (see feed errors above)")

    if not lines:
        return "No sports data available."
    return "\n".join(lines)



CLOUDFLARE_WORKER_URL = "https://forge-input.yoseanreid.workers.dev"

def fetch_reminders():
    """Fetch Active This Week reminders via Cloudflare Worker proxy."""
    try:
        req = urllib.request.Request(
            f"{CLOUDFLARE_WORKER_URL}/reminders",
            headers={"User-Agent": "FORGE-Actions"}
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode())
        # Data is a dict with a "week" key containing newline-separated reminders
        week_text = data.get("week", "")
        if not week_text:
            return []
        items = [line.strip() for line in week_text.strip().split("\n") if line.strip()]
        # Return first 5 most recent (last in list = most recently added)
        return items[-5:] if len(items) > 5 else items
    except Exception as e:
        print(f"Reminders fetch failed: {e}")
        return []


BETTING_INTEL_URL = "https://theseanman.github.io/forge-daily-brief/betting_intel.json"

def fetch_betting_intel():
    """Fetch today's EV signals from betting_intel.json on gh-pages."""
    try:
        req = urllib.request.Request(
            BETTING_INTEL_URL,
            headers={"User-Agent": "FORGE-Actions"}
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode())

        signals = data.get("ev_signals", [])
        generated = data.get("generated_at", "")

        # Filter: EV between 4% and 30% (above 30% is likely bad data)
        filtered = [
            s for s in signals
            if s.get("ev") and 4 <= s["ev"] <= 30
        ]

        # Sort by EV descending, take top 5
        filtered.sort(key=lambda x: x.get("ev", 0), reverse=True)
        return filtered[:5], generated

    except Exception as e:
        print(f"Betting intel fetch failed: {e}")
        return [], ""

HANNIBAL_IMG = "https://upload.wikimedia.org/wikipedia/en/thumb/d/da/Hannibal_Smith.jpg/220px-Hannibal_Smith.jpg"

def sleep_staleness(sleep):
    """stalesleep (Nov 19 2026): (stale, age_days, last_date_str).

    The Health Auto Export pipeline publishes ONE night into data.json and keeps
    it there until a newer night arrives. If nights stop reaching Apple Health,
    the old night sits in data.json indefinitely and every downstream reader
    presents it as "last night" - which hid a ten-week outage in Sep-Nov 2026.
    Stale = the newest recorded night is more than SLEEP_STALE_DAYS old, or
    there is no dated night AND no manually typed score.
    """
    SLEEP_STALE_DAYS = 2
    sleep = sleep or {}
    d = sleep.get("stage_source_date")
    if d:
        try:
            last = _dt.date.fromisoformat(str(d)[:10])
        except ValueError:
            return (True, None, str(d))
        age = (today_pt() - last).days
        return (age > SLEEP_STALE_DAYS, age, last.isoformat())
    if not sleep_is_missing(sleep.get("score")):
        return (False, None, None)
    return (True, None, None)


def sleep_for_display(sleep):
    """stalesleep: a stale night is shown as NOT RECORDED everywhere (card, SITREP,
    low-score banner) instead of being passed off as last night. stage_source_date
    is kept so the stale banner can name it."""
    stale, _age, _last = sleep_staleness(sleep)
    if not stale:
        return sleep
    keep = {"stage_source_date": (sleep or {}).get("stage_source_date")}
    return {"score": None, "duration": None, "hr_range": None, **keep}


def sleep_is_missing(v):
    """install10 (Jul 30 2026): True when a sleep score is absent, blank, zero,
    or an impossible sentinel (<=0 or >100).

    A watch that is broken, unpaired or simply not worn must read as MISSING,
    never as a real 0. Recording it as data does two kinds of damage: it
    fabricates a low-sleep alarm in the SITREP on a night that was never
    measured, and it poisons any later correlation between sleep and output.
    Sentinels above 100 are absorbed here too, so a placeholder typed into the
    log to get past the old required-field check is treated as missing.
    """
    if v is None or isinstance(v, bool):
        return True
    if isinstance(v, str):
        v = v.strip()
        if v == "":
            return True
        try:
            v = float(v)
        except ValueError:
            return True
    if isinstance(v, (int, float)):
        return v <= 0 or v > 100
    return True


def fetch_cad_jpy():
    """Return (rate_float, source_label) or (None, "unavailable").
    Rate is JPY per 1 CAD. Two independent sources, quiet fallback.
    """
    _urls = [
        ("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/cad.json",
         lambda d: d.get("cad", {}).get("jpy")),
        ("https://open.er-api.com/v6/latest/CAD",
         lambda d: d.get("rates", {}).get("JPY")),
    ]
    for url, extract in _urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "forge-brief/1.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8"))
            rate = extract(data)
            if isinstance(rate, (int, float)) and rate > 0:
                return (float(rate), url.split("/")[2])
        except Exception as e:
            print(f"  CAD/JPY fetch failed for {url.split('/')[2]}: {type(e).__name__} {e}")
            continue
    return (None, "unavailable")

def generate_sitrep(welltory, sleep, calendar_events, weather, reminders=None):
    """Rule-based FORGE SITREP. Reads data, outputs a terse commander briefing."""
    stress = welltory.get("stress", 50)
    energy = welltory.get("energy", 50)
    health = welltory.get("health", 50)
    # sleepfix: prefer HAE computed_score when present; fall back to manual score.
    _cs_sitrep = sleep.get("computed_score")
    if isinstance(_cs_sitrep, (int, float)) and not sleep_is_missing(_cs_sitrep):
        sleep_score = _cs_sitrep
    else:
        sleep_score = sleep.get("score", 80)
    sleep_dur = sleep.get("duration", "7h 0m")
    # install10: normalise before ANY comparison. sleep_score becomes None when
    # missing, so every downstream branch must guard on sleep_missing first.
    sleep_missing = sleep_is_missing(sleep_score)
    if sleep_missing:
        sleep_score = None
    if sleep_dur is None or str(sleep_dur).strip() == "":
        sleep_dur = "not recorded"
    today_events = calendar_events.get("today", "")
    now = now_pt()
    hour = now.hour
    day_name = now.strftime("%A")

    lines = []

    # ── READINESS ASSESSMENT ──────────────────────────────────────────────────
    if energy <= 35 or stress >= 75:
        readiness = "RED"
        readiness_line = (
            f"Body is in the red. Energy at {energy}%, stress at {stress}%. "
            "This is a conservation day — one priority only. Do not negotiate with the fatigue, work around it."
        )
    elif energy <= 50 or stress >= 60:
        readiness = "AMBER"
        readiness_line = (
            f"Running at reduced capacity. Energy {energy}%, stress {stress}%. "
            "Protect the morning window. Defer anything that can wait."
        )
    elif (not sleep_missing) and sleep_score < 70:
        readiness = "AMBER"
        readiness_line = (
            f"Sleep score low at {sleep_score}% ({sleep_dur}). "
            "HRV numbers are holding but don't push hard today. One focused block, then ease off."
        )
    else:
        readiness = "GREEN"
        sleep_frag = "sleep not recorded" if sleep_missing else f"sleep {sleep_score}%"
        readiness_line = (
            f"Systems nominal. Energy {energy}%, stress {stress}%, {sleep_frag}. "
            "Execute as planned. You have the bandwidth today — use it."
        )

    lines.append(readiness_line)

    # ── CALENDAR INTEL ────────────────────────────────────────────────────────
    event_list = [e.strip() for e in today_events.strip().split("\n") if e.strip() and e.strip() != "No events today."]
    if event_list:
        if len(event_list) == 1:
            lines.append(f"One commitment on the board today: {event_list[0]}. Everything else is yours.")
        elif len(event_list) == 2:
            lines.append(f"Two commitments today: {event_list[0]} and {event_list[1]}. Work the gaps between them.")
        else:
            lines.append(
                f"You have {len(event_list)} commitments today. First up: {event_list[0]}. "
                f"Last: {event_list[-1]}. Identify your one deep work block and protect it."
            )
    else:
        lines.append("Calendar is clear today. Rare. Use it deliberately — blank days disappear fast.")

    # ── STRATEGIC DIRECTION ───────────────────────────────────────────────────
    if readiness == "RED":
        lines.append(
            "Strategy: survive and recover. Single task. No big decisions. "
            "The Operator protects the Architect today."
        )
    elif readiness == "AMBER":
        lines.append(
            "Strategy: one meaningful output before noon. After that, maintenance mode. "
            "Ask 'what is the single move that matters most today' — then only do that."
        )
    else:
        if day_name in ("Monday", "Tuesday", "Wednesday"):
            lines.append(
                "Strategy: deep work first. "
                "High cortisol window is now. Shut the noise, open the hardest thing, execute."
            )
        elif day_name == "Thursday":
            lines.append(
                "Strategy: close open loops. "
                "Thursday is a finisher day — identify what needs to be done before Friday and do it."
            )
        elif day_name == "Friday":
            lines.append(
                "Strategy: complete and document. "
                "Finish what you started this week. Set Monday up before you close out."
            )
        else:
            lines.append(
                "Strategy: recharge with intention. "
                "Rest is not absence of work — it is preparation for it. Do one meaningful personal thing today."
            )

    # ── ACTIVE REMINDERS ─────────────────────────────────────────────────────
    if reminders:
        reminder_count = len(reminders)
        top = reminders[-1]  # most recently added
        lines.append(f"Active reminders: {reminder_count} items. Top of stack: {top[:80]}{'...' if len(top) > 80 else ''}")

    # ── MINDSET CUE ──────────────────────────────────────────────────────────
    if stress >= 60:
        lines.append("No narrative. Just this. What is the next physical action? Do that.")
    elif energy <= 45:
        lines.append("Pace, not intensity. Slow is smooth. Smooth is output.")
    else:
        lines.append("The Quiet Strategist operates from here. One step ahead. Always.")

    return " ".join(lines)

# ── ringette_oct14: the girls' names in bold blue on the three calendar cards ──
# The RAMP lines sit in the same <pre> as school and POF events and were easy to
# miss. Any line carrying the [Ringette] tag gets the name after the time rendered
# bold and blue; the rest of the line is untouched. The calendar text is inserted
# into the template unescaped already, so the tag renders.
RINGETTE_NAME_STYLE = 'font-weight:800; color:#1a5fa8;'
_RINGETTE_LINE = re.compile(r'^(.*? \u2014 )(\S+)( \u2014 .*\[Ringette\]\s*)$')

def highlight_ringette(text):
    if not text:
        return text
    out = []
    for line in text.split("\n"):
        m = _RINGETTE_LINE.match(line)
        if m:
            line = '%s<b style="%s">%s</b>%s' % (m.group(1), RINGETTE_NAME_STYLE, m.group(2), m.group(3))
        out.append(line)
    return "\n".join(out)


def generate_html(welltory, sleep, weather, calendar_events, week_structured=None, body_comp=None):
    # stalesleep: decide staleness on the RAW record, then blank it for display.
    _stale, _stale_age, _stale_last = sleep_staleness(sleep)
    sleep = sleep_for_display(sleep)
    now = now_pt()
    day_name = now.strftime("%A")
    date_str = now.strftime("%B %d, %Y")
    time_str = now.strftime("%I:%M %p")
    day_of_week = now.weekday()
    day_of_year = now.timetuple().tm_yday
    wisdom = get_wisdom(day_of_year)
    triad_block = '' if 'triad' in PARKED_CARDS else render_triad(day_of_year)
    protocol_block = render_summer_protocol()
    winter_card = render_winter_break(now.date())
    school_changes_card = render_school_changes(now.date())
    today_link = render_today_link()
    practice_card = '' if 'practice' in PARKED_CARDS else render_practice_card()
    prediction_card = render_prediction_card()
    protocol_links = render_protocol_links()
    identityless_card = '' if 'identityless' in PARKED_CARDS else '  <div class="card" style="background: linear-gradient(135deg, rgba(100,150,200,0.2), rgba(70,120,170,0.1)); border: 3px solid var(--text-bright);">\n    <div class="card-header"><span class="card-icon">🎭🌴</span><span>Identityless Protocol</span></div>\n    <div class="mini-card expandable" onclick="toggleSection(this)">\n      <div class="mini-title">🌀 Tap to expand</div>\n      <div class="expandable-content">\n        <strong>GROUNDLESSNESS TOLERANCE:</strong><br>\n        • No-Frame Actions: Act without identity narratives. Just do it.<br>\n        • "I Don\'t Know" as Full Stop: Sit in uncertainty 30–60 seconds.<br>\n        • "No Story. Just This": Cut narrative, focus on sensory data.<br><br>\n        <strong>INTERNAL AUDIENCE REMOVAL:</strong><br>\n        • Catching "Camera On": Detect self-observation, label it, don\'t judge.<br>\n        • Shift to Raw Perception: Anchor in ONE sensory channel.<br>\n        • Unwitnessed Existence: 2–5 min activities with zero self-reference.\n      </div>\n    </div>\n  </div>\n'
    future_self_card = '' if 'future_self' in PARKED_CARDS else '  <div class="card" style="background: linear-gradient(135deg, rgba(150,100,200,0.2), rgba(120,70,170,0.1)); border: 3px solid var(--text-bright);">\n    <div class="card-header"><span class="card-icon">⏰🌴</span><span>Future Self Protocol</span></div>\n    <div class="mini-card expandable" onclick="toggleSection(this)">\n      <div class="mini-title">📋 Tap to expand</div>\n      <div class="expandable-content">\n        <strong>MORNING:</strong> Posture Reset → Fractal Scan → Identity Merge → EV Selection → Atmospheric Bruiser Lock-In<br><br>\n        <strong>MIDDAY:</strong> Re-anchor → SBOS scan → Remove friction → Enforce boundary → Execute micro-win<br><br>\n        <strong>EVENING:</strong> What aligned? What violated? What friction needs removal? What system needs upgrading?\n      </div>\n    </div>\n  </div>\n'
    sbos_card = '' if 'sbos' in PARKED_CARDS else '  <div class="card">\n    <div class="card-header"><span class="card-icon">&#x1F3B0;&#x1F334;</span><span>SBOS Betting Intel</span></div>\n    @@SBOS@@\n    <div class="mini-card">\n      <div class="mini-title">&#x1F4E1; CFL Telegram</div>\n      <div class="mini-detail" style="font-size:13px; line-height:1.8;">\n        @SeanTradingAlertsBot &nbsp;&#183;&nbsp; Commands: <strong>STATUS</strong> &nbsp;&#183;&nbsp; <strong>Y</strong> &nbsp;&#183;&nbsp; <strong>HALF</strong> &nbsp;&#183;&nbsp; <strong>WATCH</strong> &nbsp;&#183;&nbsp; <strong>N</strong> &nbsp;&#183;&nbsp; <strong>RESULT</strong>\n      </div>\n    </div>\n    <div class="mini-card">\n      <div class="mini-title">&#x1F4CB; S1/S5 Scoring</div>\n      <div class="mini-detail" style="font-size:13px; line-height:1.8;">\n        <strong>S1:</strong> 1=neutral 2=home edge 3=strong narrative &nbsp;&#183;&nbsp; <strong>S5:</strong> 1=neutral 2=pressure 3=high-stakes<br>\n        <strong>Tier A (17-21):</strong> Full &nbsp;&#183;&nbsp; <strong>Tier B (13-16):</strong> Half &nbsp;&#183;&nbsp; <strong>Tier C:</strong> Pass\n      </div>\n    </div>\n  </div>\n'.replace('@@SBOS@@', sbos_signals_html)
    sports_text = get_sports_updates()
    # Dec 15 2026: reminders are private now, so the public brief no longer reads or prints them
    sitrep_text = generate_sitrep(welltory, sleep, calendar_events, weather)
    weather_html = render_weather_card(weather)

    # install10: the Sleep card states MISSING in words rather than printing a
    # number that was never measured. Silent fake data is worse than a gap.
    # sleepfix: prefer HAE computed_score for the card + banner; fall back to manual.
    _cs_card = sleep.get("computed_score")
    if isinstance(_cs_card, (int, float)) and not sleep_is_missing(_cs_card):
        _ss = _cs_card
    else:
        _ss = sleep.get("score")
    _sd, _sh = sleep.get("duration"), sleep.get("hr_range")
    _ss_missing = sleep_is_missing(_ss)
    sleep_score_disp = "NOT RECORDED" if _ss_missing else f"{_ss}%"
    # install32: sleep alert above the SITREP when score < threshold.
    SLEEP_THRESHOLD = 90
    if (not _ss_missing) and isinstance(_ss, (int, float)) and _ss < SLEEP_THRESHOLD:
        _sleep_alert = f'<div style="padding:10px 14px; margin-bottom:10px; border-radius:8px; background:rgba(200,60,60,0.15); border:1px solid rgba(200,60,60,0.35); font-size:14px; font-weight:600; color:var(--text-bright);">Sleep score {_ss}% last night</div>'
    else:
        _sleep_alert = ''
    # stalesleep: loud banner when sleep has stopped arriving. Same red-chip pattern
    # as the low-score alert (light theme: red in the chip, near-black text).
    if _stale:
        if _stale_last and _stale_age is not None:
            _stale_msg = (f"SLEEP DATA STALE \u2014 last night recorded {_stale_last} "
                          f"({_stale_age} days ago). Check Zepp \u2192 Apple Health sync.")
        elif _stale_last:
            _stale_msg = f"SLEEP DATA STALE \u2014 unreadable night date {_stale_last!r}. Check the sleep export."
        else:
            _stale_msg = "SLEEP DATA MISSING \u2014 no recorded night in data.json. Check Zepp \u2192 Apple Health sync."
        _sleep_alert = (f'<div id="stale-sleep" style="padding:12px 14px; margin-bottom:10px; border-radius:8px; '
                        f'background:rgba(200,60,60,0.22); border:1px solid rgba(200,60,60,0.5); border-left:5px solid #b03030; '
                        f'font-size:15px; font-weight:700; color:var(--text-bright);">{_stale_msg}</div>')

    _dm = sleep.get("duration_min")
    if _sd is not None and str(_sd).strip() not in ("", "-"):
        sleep_dur_disp = str(_sd)
    elif isinstance(_dm, (int, float)) and _dm > 0:
        _dh, _dmm = divmod(int(round(float(_dm))), 60)
        sleep_dur_disp = f"{_dh}h {_dmm}m" if _dh else f"{_dmm}m"
    else:
        sleep_dur_disp = "—"
    sleep_hr_disp = "—" if (_sh is None or str(_sh).strip() in ("", "-")) else str(_sh)

    # Sleep stages arrive as integer MINUTES from the Health-pull Shortcut.
    # Absent on any night the stages were not recorded -> render an em dash,
    # never an error, so a stageless or partial data.json can never crash the run.
    def _fmt_sleep_min(v):
        if v is None or str(v).strip() in ("", "-"):
            return "—"
        try:
            m = int(round(float(v)))
        except (TypeError, ValueError):
            return "—"
        if m <= 0:
            return "—"
        h, mm = divmod(m, 60)
        return f"{h}h {mm}m" if h else f"{mm}m"
    sleep_rem_disp = _fmt_sleep_min(sleep.get("rem"))
    sleep_core_disp = _fmt_sleep_min(sleep.get("core"))
    sleep_deep_disp = _fmt_sleep_min(sleep.get("deep"))
    sleep_missing_note = ""
    if _ss_missing:
        sleep_missing_note = (
            '<div style="margin-top:10px;padding:8px 10px;border-left:3px solid #e0a030;'
            'background:rgba(224,160,48,0.12);font-size:0.9em;line-height:1.4">'
            'No sleep reading for last night — <strong>not measured</strong>, not a zero. '
            'Left out of the record so it cannot be mistaken for a bad night.</div>'
        )

    stress_status = "Elevated" if welltory["stress"] >= 60 else "Moderate" if welltory["stress"] >= 40 else "Low"
    energy_status = "High" if welltory["energy"] >= 60 else "Moderate" if welltory["energy"] >= 40 else "Limited"
    health_status = "Optimal" if welltory["health"] >= 60 else "Vulnerable" if welltory["health"] >= 30 else "At Risk"

    if welltory["stress"] >= 70 or welltory["energy"] <= 40:
        mode = "RECOVERY DAY PROTOCOL ACTIVE"
        mode_advice = f"Health at risk. Stress {welltory['stress']}% (elevated). Energy {welltory['energy']}% (limited). No strain. No decisions. Rest only."
    elif welltory["stress"] >= 50:
        mode = "CHILL FLOW ACTIVE"
        mode_advice = "Moderate pace. Defer big decisions. Protect energy."
    else:
        mode = "NORMAL PROTOCOL ACTIVE"
        mode_advice = "Execute as planned. Stay sharp."

    colonel = get_colonel_line()
    model = get_mental_model()
    strat = get_strategy()

    def _examples_html(entry):
        ex = entry.get("examples") or []
        if not ex:
            return ""
        rows = "".join(f'<div class="depth-ex">{e}</div>' for e in ex)
        return f'<div class="depth-ex-wrap"><div class="depth-ex-head">In practice</div>{rows}</div>'

    model_examples_html = _examples_html(model)
    strat_examples_html = _examples_html(strat)
    if POOL_ERRORS:
        _rows = "".join(f"<div>&#9888; {e}</div>" for e in POOL_ERRORS)
        pool_error_html = f'<div class="pool-error">CONTENT POOLS FAILED TO LOAD &mdash; showing fallbacks{_rows}</div>'
    else:
        pool_error_html = ""
    if CALENDAR_ERRORS:
        _crows = "".join(f"<div>&#9888; {e}</div>" for e in dict.fromkeys(CALENDAR_ERRORS))
        pool_error_html += f'<div class="pool-error">CALENDAR FEED PROBLEM &mdash; some events may be missing{_crows}</div>' 

    cal_json = json.dumps(week_structured or [])
    cal_today = highlight_clash(highlight_ringette(calendar_events.get("today", "No events today.")))
    if body_comp is None:
        body_comp = {}
    bc_weight      = body_comp.get("weight")
    bc_fat         = body_comp.get("body_fat")
    bc_muscle      = body_comp.get("muscle_mass")
    bc_bmi         = body_comp.get("bmi")
    bc_visceral    = body_comp.get("visceral_fat")
    bc_has_data    = any(v is not None for v in [bc_weight, bc_fat, bc_muscle, bc_bmi, bc_visceral])
    wisdom_self_defense = wisdom["self_defense"]
    wisdom_parenting = wisdom["parenting"]
    wisdom_fatherhood = wisdom["fatherhood"]
    wisdom_mindset = wisdom["mindset"]
    wisdom_longevity = wisdom["longevity"]
    wisdom_life_hack = wisdom["life_hack"]
    sports_section = sports_text
    # Loud banner for any sports feed that failed. Same pattern and styling as
    # POOL_ERRORS / CALENDAR_ERRORS — a dead feed must be visible on the brief,
    # not buried in the Actions log.
    if SPORTS_ERRORS:
        _srows = "".join(f"<div>&#9888; {e}</div>" for e in dict.fromkeys(SPORTS_ERRORS))
        sports_error_html = (
            '<div class="pool-error">SPORTS FEED PROBLEM &mdash; lines below may be '
            f'missing or out of date{_srows}</div>'
        )
    else:
        sports_error_html = ""
    sitrep_text = sitrep_text  # passed to HTML template
    # Fetch betting intel
    betting_signals, betting_generated = fetch_betting_intel()
    # Filter to next 48h only
    betting_signals_today = [s for s in betting_signals if s.get("hours_until", 999) <= 48]
    if betting_signals_today:
        sbos_rows = ''
        for sig in betting_signals_today:
            sport = sig.get('sport', '')
            matchup = sig.get('matchup', '')
            signal = sig.get('signal', '')
            ev = sig.get('ev', 0)
            hours = sig.get('hours_until', 0)
            hours_str = f"{hours:.0f}h away" if hours > 1 else "Starting soon"
            sbos_rows += f'<div class="mini-card"><div class="mini-title">[{sport}] {matchup}</div><div class="mini-detail" style="font-size:13px;">&#x26A1; {signal} &nbsp;&#183;&nbsp; {hours_str}</div></div>'
        sbos_signals_html = f'<div class="mini-card" style="background:rgba(255,200,0,0.2);"><div class="mini-title">&#x26A1; Top EV Signals (Next 48h)</div></div>{sbos_rows}'
    else:
        sbos_signals_html = '<div class="mini-card"><div class="mini-detail">No EV signals in next 48h. Check Telegram for CFL alerts.</div></div>'

    # ── CAD/JPY daily rate ──────────────────────────────────────────────
    _cadjpy_rate, _cadjpy_src = fetch_cad_jpy()
    CADJPY_TRIGGER = 112.0
    if _cadjpy_rate is None:
        cad_jpy_html = '<span style="opacity:0.6;">unavailable</span>'
    elif _cadjpy_rate >= CADJPY_TRIGGER:
        cad_jpy_html = (
            f'<strong style="color:#4a9de8; font-size:16px;">'
            f'¥{_cadjpy_rate:.2f} · 🎯 TRIGGER (≥¥{CADJPY_TRIGGER:.0f})'
            f'</strong>'
        )
    else:
        cad_jpy_html = f'¥{_cadjpy_rate:.2f} <span style="opacity:0.55;">(trigger ≥¥{CADJPY_TRIGGER:.0f})</span>'

    # ── Today's Anchors card (auto-hides after 2026-09-04) ──────────────
    ANCHORS_END = date(2026, 9, 4)
    if now_pt().date() <= ANCHORS_END:
        anchors_card = (
            '<div class="card" style="background:linear-gradient(135deg, rgba(74,157,232,0.22), rgba(74,157,232,0.08)); '
            'border:2px solid #4a9de8; padding:14px 16px;">'
            '<div style="font-size:11px; letter-spacing:0.18em; text-transform:uppercase; '
            'font-weight:800; color:#4a9de8; margin-bottom:10px;">Today\u2019s Anchors</div>'
            '<div style="font-size:15px; line-height:1.6; color:var(--text-bright); margin-bottom:6px;">'
            '<b>Breath before standing</b> \u2014 hands on knees, one breath, then rise.'
            '</div>'
            '<div style="font-size:15px; line-height:1.6; color:var(--text-bright);">'
            '<b>Breath before phone pickup</b> \u2014 pause, breathe, then touch.'
            '</div>'
            '</div>'
        )
    else:
        anchors_card = ''

    orientation_card = (
        '<div class="card" style="background:linear-gradient(135deg, rgba(74,157,232,0.22), rgba(74,157,232,0.08)); border:2px solid #4a9de8;">'
        '<div class="card-header"><span class="card-icon">\U0001F9ED\U0001F334</span><span>Orientation \u2014 The Fixed Core</span></div>'
        '<div id="pimg-orientation" class="pimg-band" onclick="pimgPick(\'orientation\')"><span class="pimg-hint">tap to add your orientation image</span></div>'
        '<div style="background:rgba(74,157,232,0.16); border-left:4px solid #4a9de8; padding:12px 14px; margin:12px 0; font-size:16px; line-height:1.5; font-weight:700; color:var(--text-bright);">When looking bad collides with a hard line, the hard line wins. Every time. No deliberation.</div>'
        '<div style="font-size:11px; letter-spacing:0.18em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin:16px 0 6px;">Values</div>'
        '<div style="font-size:15px; line-height:1.6; color:var(--text-bright); margin-bottom:5px;"><b>1.</b> My family thrives, and I do whatever is in my power to make that happen.</div>'
        '<div style="font-size:15px; line-height:1.6; color:var(--text-bright); margin-bottom:5px;"><b>2.</b> I do not lose or fail due to circumstances within my control.</div>'
        '<div style="font-size:15px; line-height:1.6; color:var(--text-bright); margin-bottom:5px;"><b>3.</b> The world is often harsh, and I will meet harshness with mental and physical toughness.</div>'
        '<div style="font-size:15px; line-height:1.6; color:var(--text-bright); margin-bottom:5px;"><b>4.</b> When others outperform me, I close the gap through cunning, preparation, and strategy. I never give up and I never accept defeat.</div>'
        '<div style="font-size:11px; letter-spacing:0.18em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin:16px 0 6px;">Mission</div>'
        '<div style="font-size:15px; line-height:1.6; color:var(--text-bright);">Primary \u2014 family thriving. Secondary \u2014 life lived on my own terms. When they collide, primary wins.</div>'
        '<div style="font-size:11px; letter-spacing:0.18em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin:16px 0 6px;">Hard Lines</div>'
        '<div style="font-size:15px; line-height:1.6; color:var(--text-bright); margin-bottom:5px;"><b>1.</b> I do not quit in competition with another person.</div>'
        '<div style="font-size:15px; line-height:1.6; color:var(--text-bright); margin-bottom:5px;"><b>2.</b> I do not abandon my family in any way.</div>'
        "<div style=\"font-size:15px; line-height:1.6; color:var(--text-bright); margin-bottom:5px;\"><b>3.</b> I do not put my own needs above my family's.</div>"
        '<div class="mini-card expandable" onclick="toggleSection(this)" style="margin:4px 0 6px; padding:8px 10px;"><div class="mini-title" style="font-size:13px; color:#4a9de8; margin-bottom:0;">\u21b3 tap: the maintenance exception</div><div class="expandable-content">Operational maintenance \u2014 sleep, training, health, thinking time, presence \u2014 is not "needs above family\'s." It is what makes serving them possible at all. Optional indulgence \u2014 hobbies or comfort competing with family time \u2014 is "needs above." A depleted father cannot deliver on Value 1.</div></div>'
        '<div style="font-size:15px; line-height:1.6; color:var(--text-bright); margin-bottom:5px;"><b>4.</b> I do not submit or perform half-assed work.</div>'
        '<div style="font-size:11px; letter-spacing:0.18em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin:16px 0 6px;">Force</div>'
        "<div style=\"font-size:15px; line-height:1.6; color:var(--text-bright);\">Use force only to protect family \u2014 never to punish or prove. Peers' opinions are data, not authority.</div>"
        '<a href="./recall.html" style="display:block; text-align:center; margin-top:14px; padding:11px; border-radius:10px; background:linear-gradient(135deg, rgba(74,157,232,0.35), rgba(74,157,232,0.18)); border:1px solid rgba(74,157,232,0.55); color:#eaf4ff; font-weight:800; letter-spacing:0.08em; text-transform:uppercase; text-decoration:none; font-size:13px;">Recall the Core \u2192</a>'
        '<a href="./jot.html" style="display:block; text-align:center; margin-top:8px; padding:9px; border-radius:8px; background:transparent; border:1px solid rgba(74,157,232,0.35); color:var(--text-light); font-weight:700; letter-spacing:0.08em; text-transform:uppercase; text-decoration:none; font-size:11.5px;">Jot a collision \u2192</a>'
        '<a href="./analysis.html" style="display:block; text-align:center; margin-top:8px; padding:9px; border-radius:8px; background:transparent; border:1px solid rgba(74,157,232,0.35); color:var(--text-light); font-weight:700; letter-spacing:0.08em; text-transform:uppercase; text-decoration:none; font-size:11.5px;">View trends \u2192</a>'
        '<div style="font-size:11px; letter-spacing:0.18em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin:16px 0 6px;">Pre-Loaded Responses</div>'
        '<div style="font-size:15px; line-height:1.55; color:var(--text-bright); margin-bottom:7px;"><b>When a task hits its done-when</b> \u2014 it\'s finished. Close it and move to the next. No polishing past the line.</div>'
        '<div style="font-size:15px; line-height:1.55; color:var(--text-bright); margin-bottom:7px;"><b>When I reach for a small task while the important one is open</b> \u2014 name it "not relevant" and go back to the important one.</div>'
        '<div style="font-size:15px; line-height:1.55; color:var(--text-bright); margin-bottom:7px;"><b>When a new income idea excites me</b> \u2014 write it down; it waits 24 hours. A Sunday commitment isn\'t renegotiated by daytime doubt.</div>'
        '<div style="font-size:15px; line-height:1.55; color:var(--text-bright); margin-bottom:7px;"><b>When something I tried fails in front of people</b> \u2014 it\'s data, not quitting. The hard line is about not starting, not about failing.</div>'
        '<div class="mini-card expandable" onclick="toggleSection(this)" style="margin-top:14px;"><div class="mini-title" style="color:#4a9de8;">\u26a0 Failure modes \u2014 tap</div><div class="expandable-content"><b>Dogma drift</b> \u2014 the core goes closed to review; the annual review has to be real, not ceremonial.<br><b>Periphery invasion</b> \u2014 a bad day triggers a core review; Sunday sorts it, three Sundays queues it for the annual.<br><b>Rehearsal decay</b> \u2014 the daily recall gets skipped into nothing; attach it to an existing habit.<br><b>False pre-decision</b> \u2014 a value claimed but never tested under pressure; test it at small scale first.<br><b>Value-collision paralysis</b> \u2014 two values point opposite and you freeze; pre-decide the collision at Sunday review.<br><b>Fake toughness</b> \u2014 Value 3 worn as a costume in every room; toughness is a capacity held ready, not a personality.</div></div>'
        '</div>'
    )

    stoic = STOIC_QUOTES[get_daily_index(len(STOIC_QUOTES))]
    stoic_quote = stoic["text"]; stoic_source = stoic["source"]
    jlpt = JLPT_WORDS[get_daily_index(len(JLPT_WORDS))]
    jlpt_word = jlpt["word"]; jlpt_level = jlpt["level"]; jlpt_meaning = jlpt["meaning"]
    jlpt_example = jlpt["example"]; jlpt_translation = jlpt["translation"]
    cal_week = highlight_clash(highlight_ringette(calendar_events.get("week", "No events this week.")))
    cal_month = highlight_clash(highlight_ringette(calendar_events.get("month", "No events this month.")))

    # Build body comp content
    if bc_has_data:
        bc_rows = ""
        if bc_weight   is not None: bc_rows += f'<div class="stat-block"><div class="stat-val">{bc_weight}</div><div class="stat-label">Weight (lbs)</div></div>'
        if bc_fat      is not None: bc_rows += f'<div class="stat-block"><div class="stat-val">{bc_fat}%</div><div class="stat-label">Body Fat</div></div>'
        if bc_muscle   is not None: bc_rows += f'<div class="stat-block"><div class="stat-val">{bc_muscle}</div><div class="stat-label">Muscle (lbs)</div></div>'
        if bc_bmi      is not None: bc_rows += f'<div class="stat-block"><div class="stat-val">{bc_bmi}</div><div class="stat-label">BMI</div></div>'
        if bc_visceral is not None: bc_rows += f'<div class="stat-block"><div class="stat-val">{bc_visceral}</div><div class="stat-label">Visceral Fat</div></div>'
        body_comp_content = f'<div class="stat-row" style="grid-template-columns: repeat(auto-fit, minmax(80px, 1fr));">{bc_rows}</div>'
    else:
        body_comp_content = '<div class="mini-card"><div class="mini-detail">No body comp data yet. <a href="input.html">Enter via input form →</a></div></div>'


    from datetime import date as _date
    METAL_SHOWS = [
        ("2026-06-25", "Anvil + Midnite Hellion", "El Corazon, Seattle"),
        ("2026-06-27", "Anvil + Midnite Hellion", "Astoria, Vancouver"),
        ("2026-07-08", "Jinjer + Entheos + Crystal Lake", "Commodore Ballroom, Vancouver"),
    ]
    _today_d = _date.today()
    _upcoming = [(d,t,v) for d,t,v in METAL_SHOWS if _date.fromisoformat(d) >= _today_d]
    def _fsd(iso):
        return _date.fromisoformat(iso).strftime("%B %-d").upper()
    if _upcoming:
        _cards = []
        for d,t,v in _upcoming:
            _cards.append(f'<div class="mini-card"><div class="mini-title">🎸 {_fsd(d)} · {t}</div><div class="mini-detail">{v}</div></div>')
        concert_cards_html = '  <div class="card"><div class="card-header"><span class="card-icon">🎸🌴</span><span>Upcoming Metal Shows</span></div>\n    ' + "\n    ".join(_cards) + '\n  </div>'
    else:
        concert_cards_html = '  <div class="card"><div class="card-header"><span class="card-icon">🎸🌴</span><span>Upcoming Metal Shows</span></div><div class="mini-card"><div class="mini-detail">No upcoming shows.</div></div></div>'

    stress_card = (
        '<div class="card" style="background:linear-gradient(135deg, rgba(74,157,232,0.14), rgba(74,157,232,0.05)); border:2px solid #4a9de8;">'
        '<div class="card-header"><span class="card-icon">\U0001F3AF\U0001F334</span><span>Stress Inoculation \u2014 Today\u2019s Pick</span></div>'
        '<div style="font-size:13px; color:var(--text-light); line-height:1.5; margin:0 0 10px;">Pick one to aim at today. You\u2019ll see the list again tonight. Nothing passes or fails.</div>'
        '<div id="stress-brief-host"></div>'
        '</div>'
    )
    domains_card = (
        '<div class="card" style="background:linear-gradient(135deg, rgba(74,157,232,0.14), rgba(74,157,232,0.05)); border:2px solid #4a9de8;">'
        '<div class="card-header"><span class="card-icon">\U0001F9ED\U0001F334</span><span>Pre-Decided Responses</span></div>'
        '<div style="margin-bottom:11px;"><div style="font-size:12px; letter-spacing:.14em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin-bottom:2px;">Family</div><div style="font-size:14px; line-height:1.55; color:var(--text-bright);">Does this serve my #1 priority of ensuring that my family is thriving? If in doubt, the family-serving choice wins.</div></div>'
        '<div style="margin-bottom:11px;"><div style="font-size:12px; letter-spacing:.14em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin-bottom:2px;">Income</div><div style="font-size:14px; line-height:1.55; color:var(--text-bright);">Does this build toward the exit? New ideas wait 24 hours, then go to Sunday \u2014 not daytime doubt. Trying and failing isn\u2019t quitting \u2014 quitting is not starting. A public mistake is information, not a verdict.</div></div>'
        '<div style="margin-bottom:11px;"><div style="font-size:12px; letter-spacing:.14em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin-bottom:2px;">Teaching</div><div style="font-size:14px; line-height:1.55; color:var(--text-bright);">Do the work well and go home to my family and my build. Colleagues\u2019 and admin\u2019s opinions are data, not authority; pushback doesn\u2019t trigger a value review.</div></div>'
        '<div style="margin-bottom:11px;"><div style="font-size:12px; letter-spacing:.14em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin-bottom:2px;">Health</div><div style="font-size:14px; line-height:1.55; color:var(--text-bright);">Zone 2, lifting, Krav, sleep are non-negotiable maintenance. A real family need wins the day; chronic displacement of training is a Sunday fix, not a daily surrender.</div></div>'
        '<div style="margin-bottom:11px;"><div style="font-size:12px; letter-spacing:.14em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin-bottom:2px;">Financial</div><div style="font-size:14px; line-height:1.55; color:var(--text-bright);">Does this move toward the exit? Lifestyle inflation is the enemy. 24-hour rule on any appealing purchase.</div></div>'
        '<div style="margin-bottom:11px;"><div style="font-size:12px; letter-spacing:.14em; text-transform:uppercase; font-weight:800; color:#4a9de8; margin-bottom:2px;">Physical threat</div><div style="font-size:14px; line-height:1.55; color:var(--text-bright);">Family out first; engage only if extraction requires it. Force to protect \u2014 never to punish or prove.</div></div>'
        '</div>'
    )
    intheroom_card = (
        '<div class="card" style="background:linear-gradient(135deg, rgba(74,157,232,0.14), rgba(74,157,232,0.05)); border:2px solid #4a9de8;">'
        '<div class="card-header"><span class="card-icon">\u26A1</span><span>In the Moment</span></div>'
        '<div style="font-size:13px; line-height:1.55; color:var(--text-light); margin:0 0 12px;">One tap when it hits. No decisions inside.</div>'
        '<div style="display:flex; gap:10px; flex-wrap:wrap;">'
        '<a href="./sigh.html" style="flex:1; min-width:140px; text-align:center; padding:13px 10px; border-radius:10px; background:linear-gradient(135deg,#bfe7ff,#7fd4e6); color:#0b2547; font-weight:800; letter-spacing:0.06em; text-decoration:none; font-size:13.5px;">\U0001F30A Reset breath</a>'
        '<a href="./tiers.html" style="flex:1; min-width:140px; text-align:center; padding:13px 10px; border-radius:10px; background:rgba(74,157,232,0.28); border:1px solid rgba(74,157,232,0.55); color:#eaf4ff; font-weight:800; letter-spacing:0.06em; text-decoration:none; font-size:13.5px;">\u23F1 Decide tier</a>'
        '</div>'
        '<div style="font-size:11.5px; color:var(--text-light); margin-top:10px; line-height:1.5; opacity:0.85;"><b>Sigh</b> \u2014 acute spike (~26s). <b>Tier</b> \u2014 3s / 7 breaths / Sunday.</div>'
        '</div>'
    )
    breathe_card = (
        '<div class="card" style="background:linear-gradient(135deg, rgba(62,195,212,0.20), rgba(21,101,216,0.10)); border:2px solid #3ec3d4;">'
        '<div class="card-header"><span class="card-icon">\U0001F30A\U0001F334</span><span>Breathing \u2014 How &amp; When</span></div>'
        '<div style="font-size:14px; line-height:1.65; color:var(--text-bright);">'
        '<b>Morning</b> \u2014 Welltory reading first, then cyclic sighing, 5 min, before leaving for school.<br>'
        '<b>Daily</b> \u2014 Coherent, 10 min. Raises the HRV baseline. Zone 2 cool-down or evening.<br>'
        '<b>The spike</b> \u2014 Reset 4\u20112\u20116. Exhale first, empty the lungs.<br>'
        '<b>Sudden spike</b> \u2014 Physiological sigh, \u00d71\u20133.<br>'
        '<b>Evening</b> \u2014 End of Day extended exhale.<br>'
        '<b>After training</b> \u2014 coherent through the cool-down \u00b7 sighs after intervals.<br>'
        '<b>Training</b> \u2014 Box for steadiness \u00b7 CO\u2082 ladder, gently.'
        '</div>'
        '<a href="./breathe.html" style="display:block; text-align:center; margin-top:12px; padding:11px; border-radius:10px; background:linear-gradient(135deg,#bfe7ff,#7fd4e6); color:#0b2547; font-weight:800; letter-spacing:0.06em; text-decoration:none;">Open the breathing room \u2192</a>'
        '</div>'
    )

    hall_card = (
        '<div class="card" style="background:linear-gradient(135deg, rgba(43,92,255,0.20), rgba(21,71,214,0.10)); border:2px solid #2b5cff;">'
        '<div class="card-header"><span class="card-icon">\U0001F3F0</span><span>Valhalla \u2014 The Hall of the Earned</span></div>'
        '<div style="font-size:14px; line-height:1.65; color:var(--text-bright);">'
        'The reverentially-respected earn a seat at the table \u2014 each one carrying wisdom that moves the needle. '
        'First seat: <b>Mike Muir</b>, his own words and the ones he carries from his father.'
        '</div>'
        '<a href="./valhalla-hall.html" style="display:block; text-align:center; margin-top:12px; padding:11px; border-radius:10px; background:linear-gradient(135deg,#4f7bff,#2b5cff); color:#ffffff; font-weight:800; letter-spacing:0.06em; text-decoration:none;">Enter the hall \u2192</a>'
        '</div>'
    )

    # \u2500\u2500 slim_oct14: park the moved cards. Each builder above still runs and its text
    # is untouched; only the placement on the brief is switched off. The five cards
    # that used to sit inline in the template below are lifted into variables here
    # so they can be parked the same way. Nothing is deleted.
    if 'orientation' in PARKED_CARDS: orientation_card = ''
    if 'stress' in PARKED_CARDS: stress_card = ''
    if 'domains' in PARKED_CARDS: domains_card = ''
    if 'intheroom' in PARKED_CARDS: intheroom_card = ''
    if 'breathe' in PARKED_CARDS: breathe_card = ''
    if 'hall' in PARKED_CARDS: hall_card = ''
    colonel_box = '' if 'colonel' in PARKED_CARDS else f'''  <div class="character-quote-box">
    <img class="character-image" src="hannibal.jpg" alt="The Colonel" onerror="this.style.display='none'">
    <div>
      <div class="character-quote">{colonel['line']}</div>
      <div class="character-name">\u2014 The Colonel&rsquo;s Take &middot; {colonel.get('tag','')}</div>
    </div>
  </div>'''
    practice_status_card = '' if 'practice_status' in PARKED_CARDS else '''  <div class="card">
    <div class="card-header"><span class="card-icon">&#x25CB;&#x1F334;</span><span>Practice</span></div>
    <div id="practice-brief-host"></div>
  </div>'''
    wisdom_card = '' if 'wisdom' in PARKED_CARDS else f'''  <div class="card">
    <div class="card-header"><span class="card-icon">\ud83d\udca1\ud83c\udf34</span><span>Quick Actionable Wisdom</span></div>
    <div class="advice-grid">
      <div class="advice-item"><div class="advice-label">\ud83e\udd4b Self-Defense</div><div class="advice-text">{wisdom_self_defense}</div></div>
      <div class="advice-item"><div class="advice-label">\ud83d\udc68\u200d\ud83d\udc67\u200d\ud83d\udc66 Parenting</div><div class="advice-text">{wisdom_parenting}</div></div>
      <div class="advice-item"><div class="advice-label">\ud83d\udc68 Fatherhood</div><div class="advice-text">{wisdom_fatherhood}</div></div>
      <div class="advice-item"><div class="advice-label">\ud83e\udde0 Mindset</div><div class="advice-text">{wisdom_mindset}</div></div>
      <div class="advice-item"><div class="advice-label">\u23f3 Longevity</div><div class="advice-text">{wisdom_longevity}</div></div>
      <div class="advice-item"><div class="advice-label">\u26a1 Life Hack</div><div class="advice-text">{wisdom_life_hack}</div></div>
    </div>
  </div>'''
    model_card = '' if 'model' in PARKED_CARDS else f'''  <div class="card" data-card="model">
    <div class="card-header"><span class="card-icon">&#x1F9E0;&#x1F334;</span><span>Mental Model &mdash; {model['name']}</span></div>
    <div class="focus-prompt">{model['focus']}</div>
    <div class="depth-toggle" onclick="toggleDepth(this)">
      <span class="depth-label">What it is &amp; how it applies</span><span class="depth-chevron">&#x25BE;</span>
    </div>
    <div class="depth-body">
      <div class="depth-origin">{model.get('origin','')}</div>
      <div class="depth-what">{model['what']}</div>
      {model_examples_html}
      <div style="margin-top:8px; font-size:12px;"><a href="models.html">Browse the full library &#8594;</a></div>
    </div>
  </div>'''
    strategy_card = '' if 'strategy' in PARKED_CARDS else f'''  <div class="card" data-card="strategy">
    <div class="card-header"><span class="card-icon">&#x265F;&#xFE0F;&#x1F334;</span><span>Strategy &mdash; {strat['name']}</span></div>
    <div class="strat-cat">{strat.get('category','')}</div>
    <div class="focus-prompt">{strat['focus']}</div>
    <div class="depth-toggle" onclick="toggleDepth(this)">
      <span class="depth-label">What it is &amp; how it applies</span><span class="depth-chevron">&#x25BE;</span>
    </div>
    <div class="depth-body">
      <div class="depth-what">{strat['what']}</div>
      {strat_examples_html}
      <div style="margin-top:8px; font-size:12px;"><a href="models.html">Browse the full library &#8594;</a></div>
    </div>
  </div>'''
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="default">
  <meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
  <meta http-equiv="Pragma" content="no-cache">
  <meta http-equiv="Expires" content="0">
  <script src="./forge-key.js"></script>
  <title>FORGE OS · Morning Brief</title>
  <style>
    :root {{
      --text-light: #1a1a1a;
      --text-bright: #0d0d0d;
      --muted: #4a4a4a;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html {{ -webkit-text-size-adjust: 100%; }}
    body {{ 
      background: linear-gradient(135deg, #d84315 0%, #ff9800 50%, #ffc107 100%);
      color: var(--text-light);
      font-family: -apple-system, 'Segoe UI', Tahoma, sans-serif;
      min-height: 100vh;
      padding: 20px;
    }}
    .shell {{ max-width: 95vw; margin: 0 auto; }}
    @media screen and (orientation: landscape) {{
      .shell {{ max-width: 98vw; }}
      .advice-grid {{ grid-template-columns: 1fr 1fr 1fr; }}
      body {{ padding: 12px; }}
    }}
    .topbar {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem; padding-bottom: 1.5rem; border-bottom: 4px solid var(--text-bright); }}
    .forge-label {{ font-size: 26px; letter-spacing: 0.3em; color: var(--text-bright); font-weight: 700; text-transform: uppercase; }}
    .forge-sub {{ font-size: 18px; color: var(--muted); margin-top: 6px; }}
    .date-block {{ text-align: right; }}
    .date-main {{ font-size: 28px; color: var(--text-bright); font-weight: 700; }}
    .date-time {{ font-size: 16px; color: var(--muted); margin-top: 4px; }}
    .card {{ background: rgba(255,255,255,0.15); border: 3px solid var(--text-bright); border-radius: 12px; padding: 18px; margin-bottom: 14px; box-shadow: 0 4px 6px rgba(0,0,0,0.2); }}
    /* ── Forge redesign: focus prompt, depth panel, staleness, collapse ── */
    .focus-prompt {{ font-size: 21px; line-height: 1.5; font-weight: 700; color: var(--text-bright);
                     background: rgba(255,255,255,0.16); border-left: 5px solid var(--text-bright);
                     border-radius: 10px; padding: 16px 18px; margin-bottom: 12px; }}
    .strat-cat {{ display: inline-block; font-size: 10px; letter-spacing: 0.18em; text-transform: uppercase;
                  background: rgba(255,255,255,0.25); border-radius: 5px; padding: 3px 9px;
                  margin-bottom: 10px; font-weight: 700; }}
    .depth-toggle {{ display: flex; justify-content: space-between; align-items: center; cursor: pointer;
                     touch-action: manipulation; font-size: 12px; letter-spacing: 0.1em; font-weight: 700;
                     text-transform: uppercase; color: var(--text-light); padding: 10px 2px;
                     border-top: 1px solid rgba(255,255,255,0.25); }}
    .depth-chevron {{ transition: transform 0.2s; font-size: 15px; }}
    .depth-toggle.open .depth-chevron {{ transform: rotate(180deg); }}
    .depth-body {{ display: none; padding-top: 4px; }}
    .depth-body.open {{ display: block; }}
    .depth-origin {{ font-size: 11px; letter-spacing: 0.08em; color: var(--muted); margin-bottom: 8px; }}
    .depth-what {{ font-size: 14px; line-height: 1.65; margin-bottom: 12px; }}
    .depth-ex-wrap {{ margin-top: 6px; }}
    .depth-ex-head {{ font-size: 10px; letter-spacing: 0.16em; text-transform: uppercase;
                      color: var(--muted); margin-bottom: 6px; font-weight: 700; }}
    .depth-ex {{ font-size: 13px; line-height: 1.6; padding: 8px 0 8px 12px;
                 border-left: 2px solid rgba(255,255,255,0.3); margin-bottom: 6px; }}
    .fact-age {{ font-size: 10px; letter-spacing: 0.08em; padding: 2px 7px; border-radius: 4px;
                 margin-left: 6px; font-weight: 700; }}
    .fact-fresh {{ background: rgba(255,255,255,0.18); color: var(--muted); }}
    .fact-warn {{ background: rgba(230,160,20,0.35); color: #4a2c00; }}
    .fact-stale {{ background: rgba(200,30,30,0.55); color: #fff; }}
    .pool-error {{ background: #8a1010; color: #fff; border-radius: 10px; padding: 12px 14px;
                   margin-bottom: 14px; font-size: 13px; font-weight: 700; line-height: 1.5; }}
    .card.collapsed .card-body {{ display: none; }}
    .card-collapse {{ float: right; cursor: pointer; touch-action: manipulation;
                      font-size: 15px; opacity: 0.7; padding: 0 4px; }}
    .yday-line {{ background: rgba(0,0,0,0.35); color: var(--text-bright); border-radius: 10px;
                  padding: 10px 14px; margin-bottom: 12px; font-size: 14px; font-weight: 700; }}
    .rocks-line {{ background: rgba(255,255,255,0.16); border: 2px solid var(--text-bright);
                   border-radius: 10px; padding: 12px 14px; margin-bottom: 14px; font-size: 13px; }}
    .rocks-head {{ font-size: 10px; letter-spacing: 0.18em; text-transform: uppercase;
                   margin-bottom: 6px; font-weight: 700; }}
    .rock-item {{ padding: 4px 0; line-height: 1.5; }}
    .t5-count {{ font-size: 11px; letter-spacing: 0.16em; text-transform: uppercase;
                 font-weight: 800; color: var(--text-bright); margin-bottom: 10px; opacity: 0.85; }}
    .t5-row {{ display: flex; gap: 10px; align-items: flex-start; padding: 9px 0;
               border-bottom: 1px solid rgba(255,255,255,0.14); }}
    .t5-row:last-child {{ border-bottom: none; }}
    .t5-tick {{ font-size: 16px; line-height: 1.35; min-width: 18px; color: var(--text-bright); }}
    .t5-task {{ font-size: 15px; font-weight: 700; line-height: 1.45; }}
    .t5-done .t5-task {{ opacity: 0.5; text-decoration: line-through; }}
    .t5-star {{ color: #FFC94A; }}
    .t5-meta {{ font-size: 11px; opacity: 0.75; margin-top: 3px; letter-spacing: 0.04em; }}
    .t5-dw {{ font-size: 12px; opacity: 0.85; margin-top: 3px; font-style: italic; }}
    .t5-empty {{ font-size: 14px; line-height: 1.6; opacity: 0.9; }}
    .new-flag {{ display: inline-block; background: rgba(74,232,160,0.85); color: #062012;
                 font-size: 9px; font-weight: 800; letter-spacing: 0.1em; padding: 2px 6px;
                 border-radius: 4px; margin-right: 6px; vertical-align: middle; }}
    .card-header {{ font-size: 16px; letter-spacing: 0.2em; color: var(--text-bright); text-transform: uppercase; margin-bottom: 14px; font-weight: 700; display: flex; align-items: center; gap: 10px; }}
    .card-icon {{ font-size: 32px; }}
    .stat-row {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; margin-bottom: 14px; }}
    .stat-block {{ background: rgba(255,255,255,0.2); border: 2px solid var(--text-bright); border-radius: 8px; padding: 14px 10px; text-align: center; }}
    .stat-val {{ font-size: 32px; font-weight: 700; line-height: 1; color: var(--text-bright); }}
    .stat-label {{ font-size: 13px; letter-spacing: 0.12em; color: var(--muted); text-transform: uppercase; margin-top: 6px; }}
    .stat-sub {{ font-size: 13px; margin-top: 4px; font-weight: 600; }}
    .motd-box {{ background: rgba(255,255,255,0.15); border: 3px solid var(--text-bright); border-radius: 12px; padding: 16px; margin-bottom: 14px; }}
    .motd-text {{ font-size: 22px; color: var(--text-bright); line-height: 1.8; font-style: italic; font-weight: 500; }}
    .motd-source {{ font-size: 16px; color: var(--text-light); margin-top: 8px; font-weight: 600; }}
    .character-quote-box {{ background: rgba(255,255,255,0.15); border: 3px solid var(--text-bright); border-radius: 12px; padding: 16px; margin-bottom: 14px; display: grid; grid-template-columns: 100px 1fr; gap: 16px; align-items: center; }}
    .character-image {{ width: 100px; height: 100px; border-radius: 8px; border: 2px solid var(--text-bright); object-fit: cover; }}
    .character-quote {{ font-size: 17px; color: var(--text-bright); font-style: italic; font-weight: 500; margin-bottom: 8px; }}
    .character-name {{ font-size: 13px; color: var(--text-light); font-weight: 600; }}
    .alert-banner {{ background: rgba(255,50,50,0.3); border: 3px solid var(--text-bright); border-radius: 8px; padding: 14px; font-size: 15px; color: var(--text-bright); margin-bottom: 14px; line-height: 1.7; font-weight: 600; }}
    .input-banner {{ background: rgba(255,255,255,0.2); border: 3px solid var(--text-bright); border-radius: 8px; padding: 14px; font-size: 15px; color: var(--text-bright); margin-bottom: 14px; line-height: 1.7; font-weight: 600; text-align: center; }}
    .input-banner a {{ color: var(--text-bright); font-size: 17px; }}
    .mini-card {{ background: rgba(255,255,255,0.12); border: 2px solid var(--text-bright); border-radius: 8px; padding: 12px; margin-bottom: 10px; }}
    .mini-title {{ font-size: 15px; color: var(--text-bright); font-weight: 700; margin-bottom: 6px; }}
    .mini-detail {{ font-size: 13px; color: var(--text-light); line-height: 1.6; }}
    .pr-intro {{ font-size:13px; color:var(--text-light); opacity:0.85; margin-bottom:12px; line-height:1.6; }}
    .pr-section {{ border-radius:10px; padding:0 0 12px 0; margin-bottom:14px; overflow:hidden; }}
    .pimg-band {{ height:200px; background-size:cover; background-position:center 28%; background-color:rgba(0,0,0,0.22); display:flex; align-items:center; justify-content:center; cursor:pointer; }}
    .pimg-band.has-img .pimg-hint {{ display:none; }}
    .pimg-hint {{ font-size:11px; letter-spacing:0.08em; text-transform:uppercase; color:var(--text-light); opacity:0.6; }}
    .pr-head {{ font-size:15px; font-weight:800; letter-spacing:0.14em; padding:12px 14px 0 14px; }}
    .pr-sub {{ font-size:12px; color:var(--text-light); opacity:0.75; padding:2px 14px 10px 14px; font-style:italic; }}
    .pr-item {{ background:rgba(255,255,255,0.14); border-radius:6px; padding:11px 13px; margin:0 12px 9px 12px; }}
    .pr-name {{ font-size:14px; font-weight:700; color:var(--text-bright); margin-bottom:6px; }}
    .pr-body {{ font-size:13.5px; color:var(--text-light); line-height:1.65; font-weight:600; }}
    .pr-trigger {{ font-size:11.5px; color:var(--text-light); opacity:0.72; margin-top:6px; }}
    .pr-note {{ font-size:11px; color:var(--muted); margin-top:8px; line-height:1.5; }}
    .advice-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
    .advice-item {{ background: rgba(255,255,255,0.1); border: 2px solid var(--text-bright); border-radius: 8px; padding: 12px; }}
    .advice-label {{ font-size: 12px; font-weight: 700; color: var(--text-bright); text-transform: uppercase; margin-bottom: 6px; }}
    .advice-text {{ font-size: 13px; color: var(--text-light); line-height: 1.5; }}
    .triad-mode {{ margin-bottom: 14px; }}
    .triad-label {{ font-size: 12px; font-weight: 700; color: var(--text-bright); text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 8px; }}
    .triad-anchor {{ background: rgba(255,255,255,0.1); border-left: 3px solid var(--text-bright); border-radius: 6px; padding: 10px 12px; margin-bottom: 6px; font-size: 13px; color: var(--text-light); line-height: 1.5; }}
    .triad-anchor-hi {{ background: rgba(255,255,255,0.28); border-left: 5px solid var(--text-bright); font-weight: 700; box-shadow: 0 0 0 1px var(--text-bright); }}
    .triad-text {{ background: rgba(255,255,255,0.1); border: 2px solid var(--text-bright); border-radius: 8px; padding: 12px; font-size: 13px; color: var(--text-light); line-height: 1.5; }}
    .proto-intro {{ font-size: 13px; color: var(--muted); font-style: italic; margin-bottom: 14px; padding: 0 2px; }}
    .proto-drill {{ background: rgba(255,255,255,0.1); border-left: 4px solid #ff6d00; border-radius: 6px; padding: 10px 12px; margin-bottom: 8px; }}
    .proto-name {{ font-size: 14px; font-weight: 700; color: var(--text-bright); margin-bottom: 4px; }}
    .proto-inst {{ font-size: 13px; color: var(--text-light); line-height: 1.5; margin-bottom: 4px; }}
    .proto-trigger {{ font-size: 11px; color: var(--muted); font-weight: 600; }}
    .footer {{ text-align: center; margin-top: 20px; font-size: 11px; color: var(--muted); letter-spacing: 0.15em; padding-bottom: 30px; }}
    a {{ color: var(--text-bright); text-decoration: none; font-weight: 700; border-bottom: 2px solid var(--text-bright); }}
    .expandable {{ cursor: pointer; }}
    .expandable-content {{ display: none; font-size: 14px; color: var(--text-light); line-height: 1.7; margin-top: 10px; padding: 10px; background: rgba(255,255,255,0.05); border-radius: 4px; }}
  </style>
</head>
<body>
<div class="shell">

  <div class="topbar">
    <div>
      <div class="forge-label">🌴 FORGE OS 🌴</div>
      <div class="forge-sub">Morning Brief</div>
    </div>
    <div class="date-block">
      <div class="date-main">{day_name}</div>
      <div style="font-size:11px; color:var(--muted);">{date_str}</div>
      <div class="date-time" id="live-clock">{time_str}</div>
    </div>
  </div>

{today_link}

{school_changes_card}

{winter_card}

  <div class="input-banner">
    📊 Update today's HRV + Sleep data → <a href="input.html">Open Input Form →</a>
  </div>

  <div class="motd-box">
    <div class="motd-text">"{stoic_quote}"</div>
    <div class="motd-source">— {stoic_source}</div>
  </div>

{colonel_box}

  {pool_error_html}
  <div id="yday-host"></div>
  <div id="rocks-host"></div>
  <div class="alert-banner">🚨 {mode} {mode_advice}</div>

  {_sleep_alert}

  {anchors_card}

  {orientation_card}

{protocol_links}

  <div class="card">
    <div class="card-header"><span class="card-icon">&#x1F3AF;&#x1F334;</span><span>Today&rsquo;s Five</span></div>
    <div id="today-five-host"></div>
    <div class="mini-card"><div class="mini-detail"><a href="planner.html">Open the day planner &#8594;</a><br><span style="font-size:12px;">Set or edit the five here. The hour-by-hour view is on the <a href="./today.html">Today page</a>.</span></div></div>
  </div>

{practice_status_card}

  {stress_card}

  {domains_card}

  {intheroom_card}

  {breathe_card}

  {hall_card}

  <div class="card">
    <div class="card-header"><span class="card-icon">❤️🌴</span><span>Welltory HRV</span></div>
    <div class="stat-row">
      <div class="stat-block"><div class="stat-val">{welltory['stress']}%</div><div class="stat-label">Stress</div><div class="stat-sub">{stress_status}</div></div>
      <div class="stat-block"><div class="stat-val">{welltory['energy']}%</div><div class="stat-label">Energy</div><div class="stat-sub">{energy_status}</div></div>
      <div class="stat-block"><div class="stat-val">{welltory['health']}%</div><div class="stat-label">Health</div><div class="stat-sub">{health_status}</div></div>
    </div>
  </div>

  <div class="card">
    <div class="card-header"><span class="card-icon">😴🌴</span><span>Sleep Report</span></div>
    <div class="stat-row">
      <div class="stat-block"><div class="stat-val">{sleep_score_disp}</div><div class="stat-label">Score</div></div>
      <div class="stat-block"><div class="stat-val">{sleep_dur_disp}</div><div class="stat-label">Duration</div></div>
      <div class="stat-block"><div class="stat-val">{sleep_hr_disp}</div><div class="stat-label">HR Range</div></div>
    </div>
    <div class="stat-row">
      <div class="stat-block"><div class="stat-val">{sleep_rem_disp}</div><div class="stat-label">REM</div></div>
      <div class="stat-block"><div class="stat-val">{sleep_core_disp}</div><div class="stat-label">Core</div></div>
      <div class="stat-block"><div class="stat-val">{sleep_deep_disp}</div><div class="stat-label">Deep</div></div>
    </div>
    {sleep_missing_note}
  </div>

  <div class="card" style="padding:12px 16px;">
    <div style="font-size:14px; color:var(--text-light);">CAD/JPY: {cad_jpy_html}</div>
  </div>

{practice_card}

{prediction_card}

{triad_block}

{identityless_card}

{future_self_card}

  <div class="card">
    <div class="card-header"><span class="card-icon">⚖️🌴</span><span>Body Composition</span></div>
    {body_comp_content}
  </div>

  <div class="card">
    <div class="card-header"><span class="card-icon">🌤️🌴</span><span>Richmond Weather</span></div>
    {weather_html}
  </div>

  <div class="card" data-newscan>
    <div class="card-header"><span class="card-icon">📅🌴</span><span>Today — {date_str}</span></div>
    <div class="mini-card"><div class="mini-detail"><pre style="font-size:13px; color:var(--text-light); white-space:pre-wrap; word-wrap:break-word; font-family:-apple-system,sans-serif;">{cal_today}</pre></div></div>
  </div>

  <div class="card" data-newscan>
    <div class="card-header"><span class="card-icon">📆🌴</span><span>This Week (Next 7 Days)</span></div>
    <div class="mini-card"><div class="mini-detail"><pre style="font-size:13px; color:var(--text-light); white-space:pre-wrap; word-wrap:break-word; font-family:-apple-system,sans-serif;">{cal_week}</pre></div></div>
  </div>

  <div class="card">
    <div class="card-header"><span class="card-icon">🗓️🌴</span><span>This Month (Next 30 Days)</span></div>
    <div class="mini-card expandable" onclick="toggleSection(this)">
      <div class="mini-title">Tap to expand</div>
      <div class="expandable-content"><pre style="font-size:13px; color:var(--text-light); white-space:pre-wrap; word-wrap:break-word; font-family:-apple-system,sans-serif;">{cal_month}</pre></div>
    </div>
  </div>

{wisdom_card}

  <div class="card">
    <div class="card-header"><span class="card-icon">🏆🌴</span><span>Sports Intel</span></div>
    {sports_error_html}
    <div class="mini-card"><div class="mini-detail" style="white-space:pre-wrap; font-size:14px; line-height:1.8;">{sports_section}</div></div>
  </div>

{sbos_card}

  <div class="card">
    <div class="card-header"><span class="card-icon">🇯🇵🌴</span><span>Japanese Word of the Day</span></div>
    <div class="mini-card">
      <div class="mini-title">今日の言葉: {jlpt_word} — JLPT {jlpt_level}</div>
      <div class="mini-detail">
        {jlpt_meaning}<br>
        {jlpt_example} = "{jlpt_translation}"
      </div>
    </div>
  </div>

{model_card}

{strategy_card}

{concert_cards_html}


  <div class="footer">🌴 FORGE OS · {date_str.upper()} · {time_str}{FORGE_TZ_SUFFIX} · theseanman.github.io/forge-daily-brief<span id="sync-state"></span></div>

</div>

<script>
var PIMG_SLOTS = ['terrain','tempo','presence','orientation'];
var PIMG_PUSH = ['terrain','tempo','presence','orientation'];
function pimgKey(k) {{ return 'forge-img-' + k; }}
function pimgPaint() {{
  for (var i = 0; i < PIMG_SLOTS.length; i++) {{
    var k = PIMG_SLOTS[i];
    var el = document.getElementById('pimg-' + k);
    if (!el) continue;
    var v = null;
    try {{ v = localStorage.getItem(pimgKey(k)); }} catch(e) {{}}
    if (v) {{
      el.style.backgroundImage = 'url(' + v + ')';
      el.className = 'pimg-band has-img';
    }} else {{
      el.style.backgroundImage = '';
      el.className = 'pimg-band';
    }}
  }}
}}
function pimgPick(k) {{
  var inp = document.getElementById('pimg-file');
  if (!inp) return;
  inp.setAttribute('data-slot', k);
  inp.value = '';
  inp.click();
}}
function pimgStore(slot, dataUrl) {{
  try {{
    localStorage.setItem(pimgKey(slot), dataUrl);
  }} catch(e) {{
    var n = document.getElementById('pimg-note');
    if (n) n.textContent = 'Image too large for storage. Try a smaller photo.';
    return;
  }}
  var n2 = document.getElementById('pimg-note');
  if (n2) n2.textContent = '';
  pimgPaint();
  if (PIMG_PUSH.indexOf(slot) >= 0) pimgPush(slot, dataUrl);
}}
function pimgPush(slot, dataUrl) {{
  try {{
    fetch(SYNC_URL + '/' + encodeURIComponent(pimgKey(slot)), {{
      method: 'PUT', headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify(dataUrl)
    }}).then(function(r) {{
      var n = document.getElementById('pimg-note');
      if (!r.ok && n) n.textContent = 'Saved on this device - cloud backup failed (' + r.status + ').';
    }}).catch(function() {{
      var n = document.getElementById('pimg-note');
      if (n) n.textContent = 'Saved on this device - cloud backup offline.';
    }});
  }} catch(e) {{}}
}}
function pimgPull() {{
  for (var i = 0; i < PIMG_PUSH.length; i++) {{
    (function(k) {{
      var haveLocal = false;
      try {{ haveLocal = !!localStorage.getItem(pimgKey(k)); }} catch(e) {{}}
      if (haveLocal) return;
      fetch(SYNC_URL + '/' + encodeURIComponent(pimgKey(k)))
        .then(function(r) {{ if (!r.ok) throw new Error(r.status); return r.json(); }})
        .then(function(v) {{
          if (typeof v === 'string' && v.indexOf('data:image') === 0) {{
            var still = false;
            try {{ still = !!localStorage.getItem(pimgKey(k)); }} catch(e) {{}}
            if (still) return;
            try {{ localStorage.setItem(pimgKey(k), v); pimgPaint(); }} catch(e) {{}}
          }}
        }})
        .catch(function() {{}});
    }})(PIMG_PUSH[i]);
  }}
}}
function pimgLoad(ev) {{
  var inp = ev.target;
  var slot = inp.getAttribute('data-slot');
  var f = inp.files && inp.files[0];
  if (!f || !slot) return;
  var fr = new FileReader();
  fr.onload = function() {{
    var img = new Image();
    img.onload = function() {{
      try {{
        var MAXW = 640;
        var w = img.width, h = img.height;
        if (w > MAXW) {{ h = Math.round(h * (MAXW / w)); w = MAXW; }}
        var c = document.createElement('canvas');
        c.width = w; c.height = h;
        c.getContext('2d').drawImage(img, 0, 0, w, h);
        pimgStore(slot, c.toDataURL('image/jpeg', 0.72));
      }} catch(e) {{
        var n = document.getElementById('pimg-note');
        if (n) n.textContent = 'Could not process that image.';
      }}
    }};
    img.onerror = function() {{
      var n = document.getElementById('pimg-note');
      if (n) n.textContent = 'Could not read that image.';
    }};
    img.src = fr.result;
  }};
  fr.onerror = function() {{
    var n = document.getElementById('pimg-note');
    if (n) n.textContent = 'Could not read that file.';
  }};
  fr.readAsDataURL(f);
}}
function toggleSection(el) {{
  var c = el.querySelector('.expandable-content');
  if (c) c.style.display = c.style.display === 'block' ? 'none' : 'block';
}}
function tick() {{
  var el = document.getElementById('live-clock');
  if (el) {{
    var now = new Date();
    el.textContent = now.toLocaleTimeString('en-US', {{hour:'2-digit',minute:'2-digit'}});
  }}
}}
window.FORGE_CALENDAR = {cal_json};
window.FORGE_GEN_DATE = "{now.strftime('%Y-%m-%d')}";
window.onload = function() {{
  pimgPaint(); pimgPull(); setInterval(tick, 1000);
  // Staleness check. FORGE_GEN_DATE is stamped in PACIFIC time, but the device may be in
  // any timezone, so a gap of up to a day is normal and is NOT stale. Only a gap of a full
  // day or more means the daily workflow actually failed to run.
  // The reload is attempted at most ONCE per tab, so this can never loop.
  try {{
    var gen = new Date(window.FORGE_GEN_DATE + 'T12:00:00');
    var days = Math.floor((new Date() - gen) / 86400000);
    if (days >= 1) {{
      if (!sessionStorage.getItem('forge-stale-reload')) {{
        sessionStorage.setItem('forge-stale-reload', '1');
        location.replace(location.href.split('?')[0] + '?v=' + Date.now());
        return;
      }}
      var b = document.createElement('div');
      b.style.cssText = 'background:#8b1a1a;color:#fff;padding:10px 14px;font-size:13px;' +
                        'font-weight:800;text-align:center;letter-spacing:0.04em;';
      b.textContent = 'STALE BRIEF \u2014 generated ' + window.FORGE_GEN_DATE +
                      '. The daily workflow has not run since. Data below is out of date.';
      document.body.insertBefore(b, document.body.firstChild);
    }}
  }} catch (e) {{}}
}};
/* ── Depth panels: expand the explanation behind the focus prompt ───────── */
function toggleDepth(el) {{
  el.classList.toggle('open');
  var body = el.nextElementSibling;
  if (body) body.classList.toggle('open');
}}

/* ── Collapsible cards that remember what you left closed ───────────────── */
var FORGE_COLLAPSE_KEY = 'forge-collapsed-cards';
function readCollapsed() {{
  try {{ var v = localStorage.getItem(FORGE_COLLAPSE_KEY); return v ? JSON.parse(v) : []; }}
  catch (e) {{ return []; }}
}}
function writeCollapsed(a) {{
  try {{ localStorage.setItem(FORGE_COLLAPSE_KEY, JSON.stringify(a)); }} catch (e) {{}}
}}
function initCollapse() {{
  var closed = readCollapsed();
  var cards = document.querySelectorAll('.card');
  for (var i = 0; i < cards.length; i++) {{
    (function (card, i) {{
      var header = card.querySelector('.card-header');
      if (!header) return;
      var id = card.getAttribute('data-card') ||
               (header.textContent || '').trim().slice(0, 40) || ('card' + i);
      card.setAttribute('data-cid', id);

      /* wrap everything after the header so it can be hidden */
      if (!card.querySelector('.card-body')) {{
        var body = document.createElement('div');
        body.className = 'card-body';
        while (header.nextSibling) body.appendChild(header.nextSibling);
        card.appendChild(body);
      }}

      var btn = document.createElement('span');
      btn.className = 'card-collapse';
      btn.innerHTML = '&#x25BE;';
      header.appendChild(btn);

      if (closed.indexOf(id) !== -1) {{
        card.classList.add('collapsed');
        btn.innerHTML = '&#x25B8;';
      }}
      header.style.cursor = 'pointer';
      header.onclick = function (ev) {{
        if (ev.target.tagName === 'A' || ev.target.tagName === 'BUTTON') return;
        card.classList.toggle('collapsed');
        var isClosed = card.classList.contains('collapsed');
        btn.innerHTML = isClosed ? '&#x25B8;' : '&#x25BE;';
        var list = readCollapsed();
        var at = list.indexOf(id);
        if (isClosed && at === -1) list.push(id);
        if (!isClosed && at !== -1) list.splice(at, 1);
        writeCollapsed(list);
      }};
    }})(cards[i], i);
  }}
}}

/* ── Yesterday's completion + this week's big rocks, read from planner storage ── */
function ymdOffset(days) {{
  var d = new Date();
  d.setDate(d.getDate() + days);
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') +
         '-' + String(d.getDate()).padStart(2, '0');
}}
function readJSONKey(k, fb) {{
  try {{ var v = localStorage.getItem(k); return v ? JSON.parse(v) : fb; }}
  catch (e) {{ return fb; }}
}}
var SYNC_URL = 'https://forge-sync.yoseanreid.workers.dev';
/* install19: guarded pull. An entry that is EMPTY in the cloud never overwrites a
   populated local one - stale-but-present beats silently wiped. */
function briefState(s) {{
  var el = document.getElementById('sync-state');
  if (!el) return;
  if (s === 'pulling')      {{ el.textContent = ' \u00b7 syncing\u2026'; el.style.color = 'inherit'; }}
  else if (s === 'synced')  {{ el.textContent = ' \u00b7 synced'; el.style.color = 'inherit'; }}
  else if (s === 'partial') {{ el.textContent = ' \u00b7 partial sync'; el.style.color = '#ffc107'; }}
  else if (s === 'offline') {{ el.textContent = ' \u00b7 offline, showing saved copy'; el.style.color = '#ff6b6b'; }}
  else {{ el.textContent = ''; }}
}}

function briefBlank(v) {{
  if (v === null || v === undefined) return true;
  if (typeof v === 'number') return !(v > 0);
  if (typeof v === 'string') return v.trim() === '';
  if (Array.isArray(v)) {{
    for (var i = 0; i < v.length; i++) if (!briefBlank(v[i])) return false;
    return true;
  }}
  if (typeof v === 'object') {{
    for (var k in v) {{
      if (!v.hasOwnProperty(k)) continue;
      if (k === 'done' || k === 'run') continue;      /* flags alone are not content */
      if (!briefBlank(v[k])) return false;
    }}
    return true;
  }}
  return false;
}}

function repaintBrief() {{
  try {{ paintTodayFive(); }} catch (e) {{}}
  try {{ paintYesterday(); }} catch (e) {{}}
  try {{ paintRocks(); }} catch (e) {{}}
  try {{ paintPractice(); }} catch (e) {{}}
}}

function syncPullBrief() {{
  var keys = ['forge-top5', 'forge-week-rocks'];
  var done = 0, errs = 0, total = keys.length, touched = false;
  briefState('pulling');
  keys.forEach(function(key) {{
    fetch(SYNC_URL + '/' + encodeURIComponent(key))
      .then(function(r) {{ if (!r.ok) throw new Error(r.status); return r.json(); }})
      .then(function(cloud) {{
        if (cloud && typeof cloud === 'object' && !Array.isArray(cloud) && !cloud.error) {{
          var all = readJSONKey(key, {{}});
          if (!all || typeof all !== 'object' || Array.isArray(all)) all = {{}};
          var changed = false;
          for (var dk in cloud) {{
            if (!cloud.hasOwnProperty(dk)) continue;
            var lv = all[dk], cv = cloud[dk];
            if (briefBlank(cv) && !briefBlank(lv)) continue;          /* the guard */
            if (JSON.stringify(lv) === JSON.stringify(cv)) continue;
            all[dk] = cv; changed = true;
          }}
          if (changed) {{
            try {{ localStorage.setItem(key, JSON.stringify(all)); }} catch(e) {{}}
            touched = true;
          }}
        }}
        done++; settle();
      }})
      .catch(function() {{ errs++; settle(); }});
  }});
  function settle() {{
    if (done + errs < total) return;
    briefState(errs === total ? 'offline' : (errs ? 'partial' : 'synced'));
    if (touched) repaintBrief();
  }}
}}
function t5Esc(s) {{
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}}
function nrStanding() {{
  /* Standing sixth objective. Not stored, not tickable, and excluded from the
     done count on purpose - "not relevant" is a cue that fires many times a
     day, not a task that completes. */
  return '<div style="margin-top:12px; padding:11px 13px; border-radius:11px;' +
         ' background:rgba(138,154,208,0.16); border-left:4px solid #8a9ad0;">' +
         '<div style="font-size:11px; letter-spacing:0.18em; text-transform:uppercase;' +
         ' color:#8a9ad0; font-weight:800; margin-bottom:4px;">Standing &middot; every day</div>' +
         '<div style="font-size:15px; font-weight:800; line-height:1.4;">&#129496; NOT RELEVANT</div>' +
         '<div style="font-size:12.5px; line-height:1.5; margin-top:4px; opacity:0.85;">' +
         'Name it, take away its authority, one sense channel. Optimizing, the loop, the replay.' +
         '</div>' +
         '<div style="font-size:10.5px; line-height:1.5; margin-top:6px; opacity:0.6;">' +
         'No tick. It is a cue, not a task &mdash; it does not count toward enough.' +
         '</div></div>';
}}
function paintTodayFive() {{
  var host = document.getElementById('today-five-host');
  if (!host) return;
  var all = readJSONKey('forge-top5', {{}});
  var arr = all[ymdOffset(0)];
  var real = (arr || []).filter(function (i) {{ return i && i.t; }});
  if (!real.length) {{
    var carriedFrom = null;
    for (var off = -1; off >= -60; off--) {{
      var cand = all[ymdOffset(off)];
      var cr = (cand || []).filter(function (i) {{ return i && i.t; }});
      if (cr.length) {{ real = cr; carriedFrom = ymdOffset(off); break; }}
    }}
    if (!carriedFrom) {{
      host.innerHTML = '<div class="t5-empty">No five set for today yet. Set them in the evening debrief or the planner &mdash; they appear here as soon as they exist.</div>' + nrStanding();
      return;
    }}
  }}
  var done = real.filter(function (i) {{ return i.done; }}).length;
  var rows = real.map(function (i) {{
    var meta = [];
    if (i.h) meta.push(t5Esc(i.h));
    if (i.m) meta.push(t5Esc(i.m) + ' min');
    if (i.c) meta.push('carried &times;' + t5Esc(i.c));
    return '<div class="t5-row' + (i.done ? ' t5-done' : '') + '">' +
           '<span class="t5-tick">' + (i.done ? '&#10003;' : '&#9633;') + '</span>' +
           '<div style="flex:1; min-width:0;">' +
           '<div class="t5-task">' + (i.k ? '<span class="t5-star">&#9733;</span> ' : '') + t5Esc(i.t) + '</div>' +
           (meta.length ? '<div class="t5-meta">' + meta.join(' &middot; ') + '</div>' : '') +
           (i.dw ? '<div class="t5-dw">Done when: ' + t5Esc(i.dw) + '</div>' : '') +
           '</div></div>';
  }}).join('');
  var t5hdr = '';
  if (carriedFrom) {{
    var _p = carriedFrom.split('-');
    var _d = new Date(+_p[0], +_p[1] - 1, +_p[2]);
    var _dn = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
    var _mn = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    var _nice = _dn[_d.getDay()] + ' ' + _mn[_d.getMonth()] + ' ' + _d.getDate();
    t5hdr = '<div style="font-size:13px; font-weight:700; color:#7fd4e6; margin-bottom:8px; line-height:1.5;">Carried from ' + _nice + ' &mdash; no five set for today yet.</div>';
  }}
  host.innerHTML = t5hdr + '<div class="t5-count">' + done + ' of ' + real.length + ' closed</div>' + rows + nrStanding();
}}
function paintYesterday() {{
  var host = document.getElementById('yday-host');
  if (!host) return;
  var all = readJSONKey('forge-top5', {{}});
  var arr = all[ymdOffset(-1)];
  if (!arr) {{ host.innerHTML = ''; return; }}
  var real = arr.filter(function (i) {{ return i && i.t; }});
  if (!real.length) {{ host.innerHTML = ''; return; }}
  var done = real.filter(function (i) {{ return i.done; }}).length;
  var msg = done === real.length ? 'Clean sweep.'
          : done === 0 ? 'Nothing closed. Fresh start.'
          : 'Roll the rest forward.';
  host.innerHTML = '<div class="yday-line">Yesterday: ' + done + ' of ' + real.length +
                   ' &nbsp;&middot;&nbsp; <span style="font-weight:400;">' + msg + '</span></div>';
}}
function paintRocks() {{
  var host = document.getElementById('rocks-host');
  if (!host) return;
  var r = readJSONKey('forge-week-rocks', null);
  if (!r || !r.items || !r.items.length) {{ host.innerHTML = ''; return; }}
  var rows = r.items.map(function (t, i) {{
    return '<div class="rock-item">' + (i + 1) + '. ' + t + '</div>';
  }}).join('');
  host.innerHTML = '<div class="rocks-line"><div class="rocks-head">&#x1FAA8; This week&rsquo;s big rocks</div>' +
                   rows + '</div>';
}}

/* ── "New since yesterday" markers on calendar and reminder lines ────────── */
var FORGE_SEEN_KEY = 'forge-seen-lines';
function markNew() {{
  var seen = readJSONKey(FORGE_SEEN_KEY, {{}});
  var prev = seen.lines || [];
  var current = [];
  var targets = document.querySelectorAll('[data-newscan] .mini-title, [data-newscan] .mini-detail');
  for (var i = 0; i < targets.length; i++) {{
    var txt = (targets[i].textContent || '').trim();
    if (!txt) continue;
    current.push(txt);
    if (prev.length && prev.indexOf(txt) === -1) {{
      var flag = document.createElement('span');
      flag.className = 'new-flag';
      flag.textContent = 'NEW';
      targets[i].insertBefore(flag, targets[i].firstChild);
    }}
  }}
  try {{
    localStorage.setItem(FORGE_SEEN_KEY, JSON.stringify({{ lines: current, on: ymdOffset(0) }}));
  }} catch (e) {{}}
}}

/* ---------- install15: practice status on the brief ---------- */
var MUSHIN_TARGET_BRIEF = 600;      /* 10 min/day  */
var PROJ_TARGET_BRIEF   = 10800;    /* 180 min/week */

function pfWeekKeyFrom(d) {{
  var x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  var dow = x.getDay();                                    /* 0 Sun .. 6 Sat */
  x.setDate(x.getDate() - (dow === 0 ? 6 : dow - 1));      /* back to Monday */
  return x.getFullYear() + '-' + String(x.getMonth() + 1).padStart(2, '0') +
         '-' + String(x.getDate()).padStart(2, '0');
}}
function pfWeekKey() {{ return pfWeekKeyFrom(new Date()); }}

function pfAll(key) {{
  var o = readJSONKey(key, {{}});
  return (o && typeof o === 'object' && !Array.isArray(o)) ? o : {{}};
}}
function pfEntry(key, k) {{
  var e = pfAll(key)[k];
  if (!e || typeof e !== 'object') return {{ sec: 0, done: false }};
  return {{
    sec: (typeof e.sec === 'number' && e.sec > 0) ? e.sec : 0,
    done: e.done === true
  }};
}}
function pfClock(sec, wide) {{
  if (!(sec > 0)) sec = 0;
  var m = Math.floor(sec / 60), s = sec % 60;
  if (!wide) return m + ':' + (s < 10 ? '0' : '') + s;
  var h = Math.floor(m / 60); m = m % 60;
  return h + 'h ' + (m < 10 ? '0' : '') + m + 'm';
}}
var CUES = [
  'The first half-second after they start talking &mdash; your reaction either shows or gets swallowed. Swallowed reads as withholding.',
  'Nod when they land a point, not on a steady beat. Steady nodding reads as waiting for your turn.',
  'Does your face react while they are talking, or only while you are?',
  'Stop for half a beat before your most important word. The silence does more than volume.',
  'In relation to magnetism, warmth lands before competence. Do not lead with what you know.',
  'One follow-up question deeper than the answer required.',
  'Pay attention to the person, not to how you are performing.',
  'Name the emotion before your content &mdash; &ldquo;that must have been hard,&rdquo; &ldquo;you sound proud.&rdquo; They feel heard, not answered.',
  'Learn one name and one detail about someone new. Use both next time &mdash; it is rare enough to be memorable.'
];
function pfCue() {{
  var d = new Date();
  var doy = Math.floor((d - new Date(d.getFullYear(), 0, 1)) / 86400000);
  return CUES[((doy % CUES.length) + CUES.length) % CUES.length];
}}
function pfReps() {{
  var all = pfAll('forge-reps');
  var e = all[ymdOffset(0)];
  if (!e || typeof e !== 'object' || Array.isArray(e)) return 0;
  return (typeof e.n === 'number' && e.n > 0) ? Math.floor(e.n) : 0;
}}
function pfStreak() {{
  var all = pfAll('forge-project'), n = 0, guard = 0;
  var probe = new Date();
  if (pfEntry('forge-project', pfWeekKeyFrom(probe)).sec >= PROJ_TARGET_BRIEF) n++;
  probe.setDate(probe.getDate() - 7);
  while (guard++ < 200) {{
    var e = all[pfWeekKeyFrom(probe)];
    var s = (e && typeof e.sec === 'number') ? e.sec : 0;
    if (s < PROJ_TARGET_BRIEF) break;
    n++;
    probe.setDate(probe.getDate() - 7);
  }}
  return n;
}}

/* ---------- mismatch: the act-side variables, read out loud ----------
   Reads only keys the brief already pulls (forge-mushin, forge-project,
   forge-reps). No new key, no extra fetch. Flat when current, loud when not. */
var MM_MUSHIN_DAYS = 3;      /* days without a mushin day before it goes loud */
var MM_PROJ_WEEKS  = 2;      /* weeks with zero project minutes before loud    */
var MM_REPS_DAYS   = 7;      /* days without a recorded rep before loud        */
var MM_DAY_CAP     = 120;
var MM_WEEK_CAP    = 60;

function mmDaysSinceMushin() {{
  var all = pfAll('forge-mushin');
  for (var d = 0; d <= MM_DAY_CAP; d++) {{
    var e = all[ymdOffset(-d)];
    if (e && typeof e === 'object' && !Array.isArray(e) &&
        (e.done === true ||
         (typeof e.sec === 'number' && e.sec >= MUSHIN_TARGET_BRIEF))) return d;
  }}
  return -1;
}}

function mmDaysSinceRep() {{
  var all = pfAll('forge-reps');
  for (var d = 0; d <= MM_DAY_CAP; d++) {{
    var e = all[ymdOffset(-d)];
    if (e && typeof e === 'object' && !Array.isArray(e) &&
        typeof e.n === 'number' && e.n > 0) return d;
  }}
  return -1;
}}

/* forge-project is week-keyed, so this counts WEEKS, not days. It asks whether
   any minutes were logged at all - not whether the 3h floor was cleared. */
function mmWeeksSinceProject() {{
  var all = pfAll('forge-project');
  var probe = new Date();
  for (var w = 0; w <= MM_WEEK_CAP; w++) {{
    var e = all[pfWeekKeyFrom(probe)];
    if (e && typeof e === 'object' && !Array.isArray(e) &&
        typeof e.sec === 'number' && e.sec > 0) return w;
    probe.setDate(probe.getDate() - 7);
  }}
  return -1;
}}

function mmPlural(n, one, many) {{ return n === 1 ? one : many; }}

function mmRow(label, txt, loud) {{
  /* Light theme: body is an orange/amber gradient and text is near-black.
     Loud is carried by a dark-red chip, never by pale text. */
  var wrap = loud
    ? 'display:flex; gap:10px; align-items:baseline; padding:7px 9px; margin:3px 0; font-size:12px; line-height:1.5;' +
      ' background:rgba(200,60,60,0.16); border-left:3px solid #b03030; border-radius:5px;'
    : 'display:flex; gap:10px; align-items:baseline; padding:4px 9px; margin:3px 0; font-size:12px; line-height:1.5;';
  return '<div style="' + wrap + '">' +
      '<span style="min-width:92px; letter-spacing:0.04em; color:var(--muted);">' + label + '</span>' +
      '<span style="flex:1; min-width:0; color:var(--text-bright); font-weight:' +
        (loud ? '800' : '600') + ';">' + txt + '</span>' +
    '</div>';
}}

function mmBlock() {{
  var md = mmDaysSinceMushin();
  var pw = mmWeeksSinceProject();
  var rd = mmDaysSinceRep();

  var mLoud = (md < 0 || md >= MM_MUSHIN_DAYS);
  var pLoud = (pw < 0 || pw >= MM_PROJ_WEEKS);
  var rLoud = (rd < 0 || rd >= MM_REPS_DAYS);
  var anyLoud = mLoud || pLoud || rLoud;

  var mTxt, pTxt, rTxt;
  if (md < 0)       mTxt = 'no mushin day in the last ' + MM_DAY_CAP + ' days';
  else if (md === 0) mTxt = 'logged today';
  else               mTxt = md + ' ' + mmPlural(md, 'day', 'days') + ' since a mushin day';

  if (pw < 0)        pTxt = 'no minutes logged in the last ' + MM_WEEK_CAP + ' weeks';
  else if (pw === 0) pTxt = 'minutes logged this week';
  else               pTxt = pw + ' ' + mmPlural(pw, 'week', 'weeks') + ' with no minutes logged';

  if (rd < 0)        rTxt = 'no rep recorded in the last ' + MM_DAY_CAP + ' days';
  else if (rd === 0) rTxt = 'recorded today';
  else               rTxt = rd + ' ' + mmPlural(rd, 'day', 'days') + ' since a rep was recorded';

  var accent = anyLoud ? '#8f2020' : 'var(--muted)';
  var border = anyLoud ? 'rgba(200,60,60,0.45)' : 'rgba(0,0,0,0.18)';
  var bg     = anyLoud ? 'rgba(200,60,60,0.07)' : 'transparent';

  return '<div style="border:1px solid ' + border + '; border-radius:10px; padding:11px 12px; margin-bottom:13px; background:' + bg + ';">' +
      '<div style="font-size:13px; letter-spacing:0.16em; color:' + accent + '; font-weight:700; margin-bottom:4px;">MISMATCH</div>' +
      '<div style="font-size:12px; font-style:italic; line-height:1.45; color:var(--text-light); margin-bottom:9px;">Good news is dangerous. Bad news is the only thing that saves you.</div>' +
      mmRow('Mushin', mTxt, mLoud) +
      mmRow('Project time', pTxt, pLoud) +
      mmRow('Reps', rTxt, rLoud) +
      '<div style="font-size:10px; color:var(--muted); margin-top:9px; line-height:1.55;">This card only sees what is instrumented. Nothing here reports on your daughters, the classroom, or how you are landing with people &mdash; a clean reading is not an all-clear.</div>' +
    '</div>';
}}

function paintPractice() {{
  var host = document.getElementById('practice-brief-host');
  if (!host) return;
  var m = pfEntry('forge-mushin', ymdOffset(0));
  var p = pfEntry('forge-project', pfWeekKey());
  var mDone = m.done || m.sec >= MUSHIN_TARGET_BRIEF;
  var pDone = p.sec >= PROJ_TARGET_BRIEF;
  var streak = pfStreak();

  var sub;
  if (pDone) {{
    sub = streak + ' week' + (streak === 1 ? '' : 's') + ' clearing the floor';
  }} else {{
    var left = Math.ceil((PROJ_TARGET_BRIEF - p.sec) / 60);
    sub = left + ' min to the floor';
  }}

  host.innerHTML =
    mmBlock() +
    '<div class="t5-row' + (mDone ? ' t5-done' : '') + '">' +
      '<span class="t5-tick">' + (mDone ? '&#10003;' : '&#9633;') + '</span>' +
      '<div style="flex:1; min-width:0;">' +
        '<div class="t5-task">Mushin</div>' +
        '<div class="t5-meta">' + pfClock(m.sec, false) + ' of 10:00 today</div>' +
      '</div>' +
    '</div>' +
    '<div class="t5-row' + (pDone ? ' t5-done' : '') + '">' +
      '<span class="t5-tick">' + (pDone ? '&#10003;' : '&#9633;') + '</span>' +
      '<div style="flex:1; min-width:0;">' +
        '<div class="t5-task">Project time</div>' +
        '<div class="t5-meta">' + pfClock(p.sec, true) + ' of 3h 00m this week &middot; ' + sub + '</div>' +
      '</div>' +
    '</div>' +
    '<div class="t5-row">' +
      '<span class="t5-tick">&#9653;</span>' +
      '<div style="flex:1; min-width:0;">' +
        '<div class="t5-task">Reps</div>' +
        '<div class="t5-meta">' + pfReps() + ' today &middot; conversations you started</div>' +
      '</div>' +
    '</div>' +
    /* install27: today's cue + the decision tiers. install31: LIVE OR OVER. */
    '<div style="border-top:2px solid #1a5fa8; margin-top:10px; padding-top:10px;">' +
      '<div style="font-size:13px; letter-spacing:0.16em; color:#1a5fa8; font-weight:700; margin-bottom:3px;">TODAY&rsquo;S CUE</div>' +
      '<div style="font-size:13px; font-weight:600; line-height:1.45; margin-bottom:12px;">' + pfCue() + '</div>' +
      '<div style="font-size:13px; letter-spacing:0.16em; color:#1a5fa8; font-weight:700; margin-bottom:3px;">DEPTH</div>' +
      '<div style="font-size:12px; line-height:1.5; margin-bottom:12px;">Go one layer deeper with someone today &mdash; then match with your own at the same layer. That is how an acquaintance becomes a friend.</div>' +
      '<div style="font-size:13px; letter-spacing:0.16em; color:#1a5fa8; font-weight:700; margin-bottom:4px;">DECIDING</div>' +
      '<div style="font-size:12px; line-height:1.55;">' +
        '<strong style="color:#1a5fa8;">3 seconds</strong> &mdash; minor, everyday, nothing survives the night. Which room, what to say, put the phone down. Auditing it <em>is</em> the problem.<br>' +
        '<strong style="color:#1a5fa8;">7 breaths</strong> &mdash; consequential, already in front of you, cannot be deferred. A deadline, an offer, a trip. Stewing adds nothing: decide and move.<br>' +
        '<strong style="color:#1a5fa8;">Sunday</strong> &mdash; anything that opens a new loop or commits future time, however urgent it feels. Especially the ones you generated yourself.' +
      '</div>' +
      '<div style="font-size:10px; opacity:0.65; margin-top:7px; line-height:1.5;">Seven breaths is from the Hagakure, c.1710 &mdash; a maxim from one retainer&rsquo;s reflections, not documented samurai practice. Roughly 30&ndash;45 seconds.</div>' +
      '<div style="font-size:13px; letter-spacing:0.16em; color:#1a5fa8; font-weight:700; margin-top:13px; margin-bottom:4px;">LIVE OR OVER</div>' +
      '<div style="font-size:12px; line-height:1.55;">' +
        '<strong style="color:#1a5fa8;">Live</strong> &mdash; someone is in front of me, right now. A person talking. My daughters in the room. Attention goes outward: their face, their words. Not onto how I am doing.<br>' +
        '<strong style="color:#1a5fa8;">Over</strong> &mdash; it is finished. Driving home. Sunday. Kids asleep. Where could I have improved? The time to evaluate my performance is after the fact, not during, according to the experts.<br>' +
        '<strong style="color:#1a5fa8;">Never review while it is live.</strong> The more the moment matters, the more true this is &mdash; that is when monitoring does the most damage, not an exception to the rule.' +
      '</div>' +
      '<a href="./protocols.html" style="display:block; text-align:center; margin-top:13px; padding:11px; border-radius:10px; background:rgba(74,157,232,0.28); border:1px solid rgba(74,157,232,0.55); color:#eaf4ff; font-weight:800; letter-spacing:0.06em; text-decoration:none; font-size:13px;">Protocols &rarr;</a>' +
    '</div>';
}}

/* Same max-wins rule the planner uses: seconds never go backwards on a pull. */
function pullPractice() {{
  ['forge-mushin', 'forge-project'].forEach(function (key) {{
    fetch(SYNC_URL + '/' + encodeURIComponent(key))
      .then(function (r) {{ if (!r.ok) throw new Error(r.status); return r.json(); }})
      .then(function (cloud) {{
        if (!cloud || typeof cloud !== 'object' || Array.isArray(cloud)) return;
        var all = pfAll(key);
        var changed = false;
        for (var dk in cloud) {{
          if (!cloud.hasOwnProperty(dk)) continue;
          var lc = all[dk], cc = cloud[dk];
          if (!cc || typeof cc !== 'object') continue;
          var ls = (lc && typeof lc.sec === 'number') ? lc.sec : -1;
          var cs = (typeof cc.sec === 'number') ? cc.sec : -1;
          if (cs > ls) {{
            all[dk] = {{ sec: cc.sec, done: cc.done === true }};
            changed = true;
          }} else if (cc.done === true && lc && lc.done !== true) {{
            lc.done = true; changed = true;
          }}
        }}
        if (changed) {{
          try {{ localStorage.setItem(key, JSON.stringify(all)); }} catch (e) {{}}
          try {{ paintPractice(); }} catch (e) {{}}
        }}
      }})
      .catch(function () {{}});
  }});
}}

/* Counts never go backwards on a pull. `att` is the debrief's field - the
   brief must carry it through untouched rather than dropping it. */
function pullReps() {{
  fetch(SYNC_URL + '/' + encodeURIComponent('forge-reps'))
    .then(function (r) {{ if (!r.ok) throw new Error(r.status); return r.json(); }})
    .then(function (cloud) {{
      if (!cloud || typeof cloud !== 'object' || Array.isArray(cloud)) return;
      var all = pfAll('forge-reps');
      var changed = false;
      for (var dk in cloud) {{
        if (!cloud.hasOwnProperty(dk)) continue;
        var lc = all[dk], cc = cloud[dk];
        if (!cc || typeof cc !== 'object' || Array.isArray(cc)) continue;
        var ln = (lc && typeof lc.n === 'number') ? lc.n : -1;
        var cn = (typeof cc.n === 'number') ? cc.n : -1;
        var lAtt = (lc && typeof lc.att === 'string') ? lc.att : '';
        var cAtt = (typeof cc.att === 'string') ? cc.att : '';
        var wantN = cn > ln ? cn : (ln > 0 ? ln : 0);
        var wantAtt = lAtt || cAtt;
        if (wantN !== (ln > 0 ? ln : 0) || wantAtt !== lAtt) {{
          all[dk] = {{ n: wantN, att: wantAtt }};
          changed = true;
        }}
      }}
      if (changed) {{
        try {{ localStorage.setItem('forge-reps', JSON.stringify(all)); }} catch (e) {{}}
        try {{ paintPractice(); }} catch (e) {{}}
      }}
    }})
    .catch(function () {{}});
}}


function stressTodayB(){{
  var e = pfAll('forge-stressinoc')[ymdOffset(0)];
  return (e && typeof e === 'object' && !Array.isArray(e)) ? e : {{pick:'',done:[]}};
}}
var STRESS_REPS_B = [['r1','Publish something small that could flop'],['r2','State a position in a meeting with no hedge'],['r3','Send the direct version of a message you\\'d soften'],['r4','Ask for something with no justification tail'],['r5','Give one piece of feedback you\\'d usually swallow'],['r6','Let a thing be visibly imperfect — ship at the done-when'],['r7','Say no to an optional ask, cleanly, no reason'],['r8','Hold a silence you\\'d normally rush to fill'],['r9','Speak first in a new setting where you\\'d observe'],['r10','Have the direct conversation you keep postponing']];
function paintStress(){{
  var host = document.getElementById('stress-brief-host'); if (!host) return;
  var st = stressTodayB(); var pick = (typeof st.pick === 'string') ? st.pick : '';
  var html = '';
  for (var i=0;i<STRESS_REPS_B.length;i++){{
    var id = STRESS_REPS_B[i][0], txt = STRESS_REPS_B[i][1]; var on = (pick === id);
    html += '<button onclick="stressPick(\\'' + id + '\\')" style="display:block; width:100%; text-align:left; margin-bottom:6px; padding:9px 11px; border-radius:8px; line-height:1.35; cursor:pointer; '
      + (on ? 'background:#1a5fa8; color:#fff; border:2px solid #1a5fa8; font-weight:700;' : 'background:rgba(74,157,232,0.10); color:var(--text-bright); border:2px solid rgba(74,157,232,0.35);')
      + '">' + (on ? '\\u2605 ' : '') + txt + '</button>';
  }}
  host.innerHTML = html;
}}
function stressPick(id){{
  var all = pfAll('forge-stressinoc'); if (!all || typeof all !== 'object' || Array.isArray(all)) all = {{}};
  var t = ymdOffset(0); var e = all[t];
  var done = (e && Array.isArray(e.done)) ? e.done : [];
  all[t] = {{ pick: id, done: done }};
  try {{ localStorage.setItem('forge-stressinoc', JSON.stringify(all)); }} catch (e2) {{}}
  paintStress(); stressPush(all);
}}
function stressPush(all){{
  try {{ fetch(SYNC_URL + '/' + encodeURIComponent('forge-stressinoc'), {{ method:'PUT', headers:{{'Content-Type':'application/json'}}, body: JSON.stringify(all) }}).catch(function(){{}}); }} catch (e) {{}}
}}
function pullStress(){{
  fetch(SYNC_URL + '/' + encodeURIComponent('forge-stressinoc'))
    .then(function(r){{ if(!r.ok) throw new Error(r.status); return r.json(); }})
    .then(function(cloud){{
      if(!cloud || typeof cloud !== 'object' || Array.isArray(cloud) || cloud.error) return;
      var all = pfAll('forge-stressinoc'); var changed=false;
      for (var dk in cloud){{
        if(!cloud.hasOwnProperty(dk)) continue;
        var lc=all[dk], cc=cloud[dk];
        if(!cc || typeof cc !== 'object' || Array.isArray(cc)) continue;
        var lPick=(lc&&typeof lc.pick==='string')?lc.pick:'';
        var cPick=(typeof cc.pick==='string')?cc.pick:'';
        var lDone=(lc&&Array.isArray(lc.done))?lc.done:[];
        var cDone=Array.isArray(cc.done)?cc.done:[];
        var wantPick=lPick||cPick; var seen={{}}, wantDone=[];
        lDone.concat(cDone).forEach(function(x){{ if(typeof x==='string'&&!seen[x]){{seen[x]=1;wantDone.push(x);}} }});
        if(wantPick===lPick && wantDone.length===lDone.length) continue;
        all[dk]={{pick:wantPick,done:wantDone}}; changed=true;
      }}
      if(changed){{ try{{ localStorage.setItem('forge-stressinoc', JSON.stringify(all)); }}catch(e){{}} try{{ paintStress(); }}catch(e){{}} }}
    }}).catch(function(){{}});
}}

window.addEventListener('load', function () {{
  try {{ paintTodayFive(); }} catch (e) {{}}
  try {{ paintPractice(); }} catch (e) {{}}
  try {{ syncPullBrief(); }} catch (e) {{}}
  try {{ pullPractice(); }} catch (e) {{}}
  try {{ pullReps(); }} catch (e) {{}}
  try {{ paintStress(); }} catch (e) {{}}
  try {{ pullStress(); }} catch (e) {{}}
  try {{ paintYesterday(); }} catch (e) {{}}
  try {{ paintRocks(); }} catch (e) {{}}
  try {{ markNew(); }} catch (e) {{}}
  try {{ initCollapse(); }} catch (e) {{}}
}});
</script>
</body>
</html>"""
    return html

def main():
    print("🌴 FORGE OS GitHub Actions Brief Generator")
    
    user_data = load_user_data()
    welltory = user_data.get("welltory", {"stress": 50, "energy": 50, "health": 50})
    sleep = user_data.get("sleep", {"score": None, "duration": None, "hr_range": None})
    body_comp = user_data.get("body_comp", {"weight": None, "body_fat": None, "muscle_mass": None, "bmi": None, "visceral_fat": None})
    
    print(f"✓ Loaded user data: Stress {welltory['stress']}%, Energy {welltory['energy']}%, Health {welltory['health']}%")
    
    weather = get_weather()
    calendar = get_calendar_events()
    
    # Push 7-day calendar to JSONBin for Evening Debrief
    if calendar.get("week_structured"):
        push_calendar_to_jsonbin(calendar["week_structured"])
    
    html = generate_html(welltory, sleep, weather, calendar, calendar.get("week_structured", []), body_comp)
    
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html)
    
    print("✅ index.html generated successfully")

if __name__ == "__main__":
    main()
