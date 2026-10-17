"""racing.com meetings by month (GraphQL GET), cached per month.

Used to: give each venue a stable code (venueCode survives sponsor renames),
cross-check that we parsed every meeting, and pick up status / day-night flags.
Rewritten from racing-calendar-scraper/scripts/racingcom_getmeeting.py.
"""
from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path

import requests

QUERY = (
    "query GetMeetingByMonth_CD($year: Int!, $month: Int!) {"
    "  GetMeetingByMonth(year: $year, month: $month) {"
    "    id venue venueAbbr venueCode date state meetUrl clubCategory status"
    "    isJumpOut isTrial isPicnic dayNight"
    "  }"
    "}"
)


def _months(start: date, end: date):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def fetch_month(cfg: dict, year: int, month: int) -> list[dict]:
    rc = cfg["racingcom"]
    headers = {
        "x-api-key": rc["api_key"],
        "origin": "https://www.racing.com",
        "referer": "https://www.racing.com/",
        "user-agent": "Mozilla/5.0",
        "content-type": "application/json",
    }
    params = {"query": QUERY, "operationName": "GetMeetingByMonth_CD",
              "variables": json.dumps({"year": year, "month": month})}
    r = requests.get(rc["endpoint"], headers=headers, params=params, timeout=30)
    r.raise_for_status()
    return r.json()["data"]["GetMeetingByMonth"] or []


def vic_meetings(cfg: dict, start: date, end: date, log=print) -> list[dict]:
    """VIC race meetings (no trials / jump-outs) between start and end, using a per-month cache.

    Months that ended more than 7 days ago come from the cache; anything newer is refetched
    so status changes (Nominations -> Acceptances -> Abandoned) are picked up.
    """
    rc = cfg.get("racingcom", {})
    if not rc.get("enabled", True):
        return []
    if not rc.get("api_key"):
        log("racing.com: no api_key in config.local.toml - skipping meetings cross-check")
        return []

    cache_dir = Path(cfg["paths"]["work_dir"]) / "racingcom"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    out = []
    for y, m in _months(start, end):
        cache = cache_dir / f"meetings_{y}-{m:02d}.json"
        month_end = date(y + (m == 12), m % 12 + 1, 1)
        stale = (today - month_end).days < 7
        if cache.exists() and not stale:
            rows = json.loads(cache.read_text(encoding="utf-8"))
        else:
            try:
                rows = fetch_month(cfg, y, m)
                cache.write_text(json.dumps(rows, indent=1), encoding="utf-8")
                time.sleep(rc.get("delay_seconds", 0.75))
            except Exception as e:  # never fail the run because of this source
                log(f"racing.com: {y}-{m:02d} failed ({e}); using cache if present")
                rows = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else []
        out += [r for r in rows if r.get("state") == "VIC" and not r.get("isTrial") and not r.get("isJumpOut")]
    return out
