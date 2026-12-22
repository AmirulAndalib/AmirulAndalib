"""Render the coding-time card from the WakaTime API.

Reads a personal OAuth token from WAKATIME_TOKEN, or falls back to the public stats of
WAKATIME_USER, and writes wakatime-light.svg, wakatime-dark.svg and wakatime-narrow.svg.
Editors are listed as WakaTime reports them, so time sent by the Claude Code plugin shows
up next to the regular editors.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from common import (
    PAD,
    CardError,
    Palette,
    bar,
    card,
    divider,
    fmt_duration,
    get_json,
    row,
    text,
    truncate,
    write_cards,
)

API = "https://wakatime.com/api/v1/users/current"
# Free WakaTime accounts may not expose 30 days of history; fall back instead of failing.
RANGES = (("last_30_days", "Last 30 days"), ("last_7_days", "Last 7 days"))
ROW = 24
LANGUAGE_ROWS = 7
SIDE_ROWS = 3
WIDE, NARROW = 1012, 400
LABEL = "WakaTime coding time"


def fetch(token: str, username: str) -> tuple[dict, str]:
    # WakaTime no longer accepts plugin API keys for reads. Use a personal OAuth token
    # (https://wakatime.com/oauth) when given; otherwise read the user's public stats.
    if token:
        base, headers = API, {"Authorization": f"Bearer {token}"}
    elif username:
        base, headers = f"https://wakatime.com/api/v1/users/{username}", {}
    else:
        raise CardError("set WAKATIME_TOKEN (OAuth) or WAKATIME_USER (public stats)")
    # Public stats only answer for the range the user chose to publish.
    ranges = RANGES if token else (("all_time", "All time"), *RANGES)
    for slug, label in ranges:
        try:
            stats = _stats_when_ready(f"{base}/stats/{slug}", headers)
        except CardError as exc:
            if any(f"HTTP {code}" in str(exc) for code in (400, 402, 403)):
                print(f"note: {slug} refused ({exc}), trying another range")
                continue
            raise
        return stats, label
    raise CardError(
        "WakaTime refused every range; use an OAuth token or make stats public"
    )


def _stats_when_ready(url: str, headers: dict[str, str]) -> dict:
    # WakaTime computes stats in the background and answers with is_up_to_date=false meanwhile.
    for _ in range(6):
        data = get_json(url, headers)["data"]
        if data.get("is_up_to_date", True):
            return data
        time.sleep(10)
    raise CardError("WakaTime stats were still being computed after 60 seconds")


def _section(
    title: str,
    rows: list[dict],
    total: float,
    x: float,
    top: float,
    width: float,
    palette: Palette,
) -> str:
    parts = [text(x, top, title, size=12, weight=600, fill=palette.muted)]
    for index, item in enumerate(rows):
        y = top + 24 + index * ROW
        parts.append(
            row(
                text(x, y, truncate(item["name"], 18), fill=palette.fg)
                + bar(
                    x + 112,
                    y - 9,
                    width - 112 - 78,
                    item["total_seconds"] / total,
                    palette,
                    0.15 + index * 0.08,
                )
                + text(
                    x + width,
                    y,
                    fmt_duration(item["total_seconds"]),
                    size=12,
                    fill=palette.muted,
                    anchor="end",
                ),
                index,
            )
        )
    return "".join(parts)


def _known(rows: list[dict], limit: int) -> list[dict]:
    """Named rows only: "Other" and "Unknown Editor" say nothing."""
    return [
        item
        for item in rows
        if item.get("total_seconds")
        and item["name"] != "Other"
        and not item["name"].startswith("Unknown")
    ][:limit]


def summarise(stats: dict, range_label: str) -> dict:
    # total_seconds leaves out time in files WakaTime files under "Other", although the
    # editor totals include it. The other field is the time actually spent.
    total = stats.get("total_seconds_including_other_language") or stats.get(
        "total_seconds", 0
    )
    daily = stats.get("daily_average_including_other_language") or stats.get(
        "daily_average", 0
    )
    span = stats.get("human_readable_range") or range_label.lower()
    return {
        "span": span,
        "total": total or 0,
        "columns": (
            (fmt_duration(total or 0), "tracked in total"),
            (fmt_duration(daily or 0), "per active day"),
            (f"{stats.get('days_minus_holidays') or 0:,}", "active days"),
        ),
        "languages": _known(stats.get("languages", []), LANGUAGE_ROWS),
        "editors": _known(stats.get("editors", []), SIDE_ROWS),
        "systems": _known(stats.get("operating_systems", []), SIDE_ROWS),
    }


def _head(s: dict, width: int, step: float, palette: Palette) -> list[str]:
    body = [
        text(PAD, 34, "Coding time", size=15, weight=600, fill=palette.fg),
        text(width - PAD, 34, s["span"], size=12, fill=palette.muted, anchor="end"),
        divider(106, palette, width),
    ]
    for index, (value, label) in enumerate(s["columns"]):
        x = PAD + index * step
        body.append(text(x, 70, value, size=18, weight=600, fill=palette.fg))
        body.append(text(x, 88, label, size=12, fill=palette.muted))
    return body


def render(s: dict, palette: Palette) -> str:
    body = _head(s, WIDE, 200, palette)
    column = (WIDE - 2 * PAD - 60) / 2
    right = PAD + column + 60
    total = s["total"]
    body.append(_section("Languages", s["languages"], total, PAD, 134, column, palette))
    body.append(_section("Editors", s["editors"], total, right, 134, column, palette))
    systems_top = 134 + (len(s["editors"]) + 1) * ROW + 12
    body.append(
        _section("Systems", s["systems"], total, right, systems_top, column, palette)
    )
    rows = max(len(s["languages"]), len(s["editors"]) + len(s["systems"]) + 2)
    return card(150 + rows * ROW, LABEL, "".join(body), palette, width=WIDE)


def render_narrow(s: dict, palette: Palette) -> str:
    body = _head(s, NARROW, 128, palette)
    top = 134
    for name in ("languages", "editors", "systems"):
        body.append(
            _section(
                name.capitalize(),
                s[name],
                s["total"],
                PAD,
                top,
                NARROW - 2 * PAD,
                palette,
            )
        )
        top += (len(s[name]) + 1) * ROW + 12
    return card(top - 18, LABEL, "".join(body), palette, width=NARROW)


def main() -> int:
    token = os.environ.get("WAKATIME_TOKEN", "").strip()
    username = os.environ.get("WAKATIME_USER", "").strip()
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    try:
        stats, label = fetch(token, username)
    except CardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    s = summarise(stats, label)
    if not s["total"] or not s["languages"]:
        print("error: WakaTime reported no coding time", file=sys.stderr)
        return 1
    write_cards(
        "wakatime",
        lambda palette: render(s, palette),
        out_dir,
        narrow=lambda palette: render_narrow(s, palette),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
