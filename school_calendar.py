#!/usr/bin/env python3
"""Clean copy of the Richmond Secondary calendar feed. Added Dec 22 2026.

The school's feed lists nearly every event twice and splits multi-day closures
into one event per day. This reads the live feed and writes:
  school-calendar.ics   the calendar Sean's phone subscribes to
  school-calendar.json  day-level state, change log and feed health, which
                        forge_actions.py reads for the brief
Runs every three hours from .github/workflows/school_calendar.yml on main.
Nothing fails silently: if the feed breaks or empties, the last good calendar
stays up and the JSON carries the error for the brief to show.
Standard library only."""
import datetime as dt, hashlib, json, os, re, sys, urllib.request
from zoneinfo import ZoneInfo

URL = "https://rhs.sd38.bc.ca/calendar-feed.ics"
ICS, STATE = "school-calendar.ics", "school-calendar.json"
PT = ZoneInfo("America/Vancouver")
ZW = "\ufeff\u200b\u200c\u200d\u2060"
DAYTYPE = re.compile(r"^(CT-|COLLAB-?)?[A-H](-?PLT-?)?[A-H]*(-?PLT)?$")
BREAK = re.compile(r"\bbreak\b|school closed", re.I)
KEEP_CHANGES_DAYS = 14


def clean(s):
    for c in ZW:
        s = s.replace(c, "")
    for a, b in (("\\,", ","), ("\\;", ";"), ("\\n", " "), ("\\N", " "), ("\\\\", "\\")):
        s = s.replace(a, b)
    return " ".join(s.split())


def is_daytype(t):
    return bool(DAYTYPE.match(t.replace(" ", ""))) and len(t) >= 4


def parse(raw):
    """-> sorted unique [date, time or '', title]; one row per day."""
    raw = re.sub(r"\r?\n[ \t]", "", raw)
    rows = {}
    for block in raw.split("BEGIN:VEVENT")[1:]:
        f = {}
        for line in block.split("END:VEVENT")[0].splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                f.setdefault(k.split(";")[0].upper(), v.strip())
        title, start, end = clean(f.get("SUMMARY", "")), f.get("DTSTART", ""), f.get("DTEND", "")
        if not title or not re.match(r"^\d{8}", start) or f.get("STATUS", "").upper() == "CANCELLED":
            continue
        if len(start) == 8:
            a = dt.datetime.strptime(start, "%Y%m%d").date()
            b = dt.datetime.strptime(end[:8], "%Y%m%d").date() if re.match(r"^\d{8}", end) else a
            for n in range(max(1, min((b - a).days, 60))):
                d = (a + dt.timedelta(n)).isoformat()
                rows[(d, "", title.lower())] = [d, "", title]
        else:
            def local(v):
                t = dt.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
                return t.replace(tzinfo=dt.timezone.utc).astimezone(PT) if v.endswith("Z") else t
            a = local(start)
            b = local(end) if len(end) >= 15 else a.replace(tzinfo=a.tzinfo) + dt.timedelta(hours=1)
            tm = a.strftime("%H:%M") + "-" + b.strftime("%H:%M")
            rows[(a.date().isoformat(), tm, title.lower())] = [a.date().isoformat(), tm, title]
    return sorted(rows.values())


def spans(rows):
    """Join consecutive days of the same all-day event. Closures also bridge a
    weekend. Day types never join: each school day keeps its own label."""
    out, by = [], {}
    for d, tm, title in rows:
        if tm or is_daytype(title):
            out.append([d, d, tm, title])
        else:
            by.setdefault(title.lower(), []).append((dt.date.fromisoformat(d), title))
    for items in by.values():
        items.sort()
        a = b = items[0][0]
        title = items[0][1]
        for d, _ in items[1:]:
            gap = [b + dt.timedelta(n) for n in range(1, (d - b).days)]
            if not gap or (BREAK.search(title) and all(g.weekday() >= 5 for g in gap)):
                b = d
                continue
            out.append([a.isoformat(), b.isoformat(), "", title])
            a = b = d
        out.append([a.isoformat(), b.isoformat(), "", title])
    # "School Closed Dec. 21 - Jan. 1" says nothing that "Winter Break" on the
    # same days does not, so the closure folds into the break.
    breaks = [s for s in out if not s[2] and re.search(r"\bbreak\b", s[3], re.I)
              and not re.search(r"reopen", s[3], re.I)]
    keep = []
    for s in out:
        if re.match(r"school closed", s[3], re.I) and any(
                b[0] <= s[0] and s[1] <= b[1] for b in breaks):
            continue
        keep.append(s)
    return sorted(keep)


def esc(s):
    return s.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")


def fold(line):
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode()) > 73:
            out.append(cur)
            cur = " "
        cur += ch
    return "\r\n".join(out + [cur])


def build_ics(sp, stamp):
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Forge//Richmond Secondary clean//EN",
         "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:Richmond Secondary (clean)",
         "X-WR-TIMEZONE:America/Vancouver", "REFRESH-INTERVAL;VALUE=DURATION:PT3H",
         "X-PUBLISHED-TTL:PT3H"]
    for a, b, tm, title in sp:
        uid = hashlib.sha1(f"{a}|{tm}|{title.lower()}".encode()).hexdigest()[:24]
        L += ["BEGIN:VEVENT", f"UID:{uid}@rss-clean", f"DTSTAMP:{stamp}"]
        if tm:
            s, e = tm.split("-")
            # floating local time: right on any device, whatever its zone data
            L += [f"DTSTART:{a.replace('-', '')}T{s.replace(':', '')}00",
                  f"DTEND:{a.replace('-', '')}T{e.replace(':', '')}00"]
        else:
            end = dt.date.fromisoformat(b) + dt.timedelta(1)
            L += [f"DTSTART;VALUE=DATE:{a.replace('-', '')}", f"DTEND;VALUE=DATE:{end:%Y%m%d}",
                  "TRANSP:TRANSPARENT"]
        L += [fold("SUMMARY:" + esc(title)), "END:VEVENT"]
    return "\r\n".join(L + ["END:VCALENDAR"]) + "\r\n"


def nice(d):
    x = dt.date.fromisoformat(d)
    return x.strftime("%a %b ") + str(x.day)


def diff(old, new, today):
    """Plain-English changes between two pulls, limited to dates both cover, so
    the feed's rolling end date is not reported as news."""
    if not old or not new:
        return []
    last = min(old[-1][0], new[-1][0])
    # span level, so one moved closure is one line rather than ten
    pick = lambda rows: {(s[0], s[1], s[2], s[3].lower()): s for s in
                         spans([r for r in rows if today <= r[0] <= last])}
    o, n = pick(old), pick(new)
    gone = [o[k] for k in sorted(o.keys() - n.keys())]
    came = [n[k] for k in sorted(n.keys() - o.keys())]
    when = lambda s: (nice(s[0]) + (" to " + nice(s[1]) if s[1] != s[0] else "")
                      + (" " + s[2] if s[2] else ""))
    out = []
    for g in list(gone):
        if is_daytype(g[3]):
            m = next((c for c in came if c[0] == g[0] and is_daytype(c[3])), None)
            if m:
                out.append(f"{nice(g[0])} is now {m[3]} (was {g[3]})")
        else:
            m = next((c for c in came if c[3].lower() == g[3].lower()), None)
            if m:
                out.append(f"{g[3]}: now {when(m)} (was {when(g)})")
        if m:
            gone.remove(g)
            came.remove(m)
    out += [f"Added: {c[3]}, {when(c)}" for c in came]
    out += [f"Removed: {g[3]}, {when(g)}" for g in gone]
    return out


def update(raw, state, now):
    """Pure step: returns (new_state, ics or None). Raises ValueError if the
    pull does not look like a healthy calendar."""
    today = now.date().isoformat()
    fresh = parse(raw)
    old = state.get("days", [])
    future = [r for r in fresh if r[0] >= today]
    old_future = [r for r in old if r[0] >= today]
    if not future:
        raise ValueError("feed answered but has no upcoming events")
    if len(old_future) >= 20 and len(future) < len(old_future) * 0.5:
        raise ValueError(f"feed dropped from {len(old_future)} to {len(future)} upcoming events")
    # the feed forgets past days; keep them so a break does not shrink mid-way
    floor = (now.date() - dt.timedelta(400)).isoformat()
    days = [r for r in old if floor <= r[0] < fresh[0][0]] + fresh
    changes = [c for c in state.get("changes", [])
               if c["on"] >= (now.date() - dt.timedelta(KEEP_CHANGES_DAYS)).isoformat()]
    changes += [{"on": today, "text": t} for t in diff(old, fresh, today)]
    new = {"last_ok": today, "error": "", "error_since": "", "changes": changes, "days": days}
    new["stamp"] = state.get("stamp", "")
    if days != old or not new["stamp"]:
        new["stamp"] = now.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return new, build_ics(spans(days), new["stamp"])


def main():
    now = dt.datetime.now(PT)
    try:
        state = json.load(open(STATE, encoding="utf-8"))
    except FileNotFoundError:
        state = {}
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode("utf-8", errors="replace")
        if "END:VCALENDAR" not in raw:
            raise ValueError("feed is not a complete calendar file")
        state, ics = update(raw, state, now)
        with open(ICS, "w", encoding="utf-8", newline="") as f:
            f.write(ics)
        print(f"ok: {raw.count('BEGIN:VEVENT')} in the feed -> {ics.count('BEGIN:VEVENT')} clean")
    except Exception as e:
        state["error"] = f"{type(e).__name__}: {e}"
        state["error_since"] = state.get("error_since") or now.date().isoformat()
        print("FEED PROBLEM, keeping the last good copy:", state["error"])
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
