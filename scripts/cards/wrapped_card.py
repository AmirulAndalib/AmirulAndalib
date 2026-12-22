"""Render a "year in review" card, a GitHub Wrapped built from the GraphQL API.

Counts the owner's contributions from 1 January (UTC) to now: totals, busiest day, longest
streak, contributions per month and per weekday, and the repositories that took the most
commits. During January it shows the whole previous year instead of a nearly empty card.
Writes wrapped-light.svg, wrapped-dark.svg and wrapped-narrow.svg. Reads GITHUB_TOKEN and
GITHUB_REPOSITORY_OWNER.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from common import (
    MONTHS,
    CardError,
    Palette,
    bar,
    card,
    row,
    text,
    truncate,
    write_cards,
)
from github_data import graphql

W = 1012
NARROW_W = 400
PAD = 28
H = 330
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!, $merged: String!) {
  merged: search(query: $merged, type: ISSUE, first: 0) { issueCount }
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoriesWithContributedCommits
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
      commitContributionsByRepository(maxRepositories: 25) {
        repository { nameWithOwner isPrivate }
        contributions { totalCount }
      }
    }
  }
}
"""


def period(now: datetime) -> tuple[datetime, datetime]:
    """1 January to now, or the whole previous year while it is still January."""
    if now.month > 1:
        return datetime(now.year, 1, 1, tzinfo=UTC), now
    end = datetime(now.year, 1, 1, tzinfo=UTC) - timedelta(seconds=1)
    return datetime(now.year - 1, 1, 1, tzinfo=UTC), end


def fetch(owner: str, token: str, start: datetime, end: datetime) -> dict:
    merged = (
        f"is:pr is:merged is:public author:{owner} -user:{owner} "
        f"merged:{start:%Y-%m-%d}..{end:%Y-%m-%d}"
    )
    data = graphql(
        QUERY,
        {
            "login": owner,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "merged": merged,
        },
        token,
    )
    raw = data["user"]["contributionsCollection"]
    raw["mergedUpstream"] = data["merged"]["issueCount"]
    return raw


def summarise(raw: dict, today: date) -> dict:
    days = [
        (date.fromisoformat(d["date"]), d["contributionCount"])
        for week in raw["contributionCalendar"]["weeks"]
        for d in week["contributionDays"]
    ]
    days = [(d, n) for d, n in days if d.year == today.year and d <= today]
    if not days:
        raise CardError("contribution calendar is empty")
    months = [0] * 12
    weekdays = [0] * 7
    longest = current = 0
    for d, n in days:
        months[d.month - 1] += n
        weekdays[d.weekday()] += n
        current = current + 1 if n else 0
        longest = max(longest, current)
    busiest_day, busiest_count = max(days, key=lambda item: item[1])
    repos = [
        (item["repository"]["nameWithOwner"], item["contributions"]["totalCount"])
        for item in raw["commitContributionsByRepository"]
        if not item["repository"]["isPrivate"]
    ]
    return {
        "year": today.year,
        "total": raw["contributionCalendar"]["totalContributions"],
        "commits": raw["totalCommitContributions"],
        # Every kind of contribution to private repositories, not only commits.
        "private": raw["restrictedContributionsCount"],
        "prs": raw["totalPullRequestContributions"],
        "issues": raw["totalIssueContributions"],
        "merged": raw["mergedUpstream"],
        "repos_touched": raw["totalRepositoriesWithContributedCommits"],
        "active_days": sum(1 for _, n in days if n),
        "days_so_far": len(days),
        "longest": longest,
        "busiest_day": busiest_day,
        "busiest_count": busiest_count,
        "months": months,
        "weekdays": weekdays,
        "repos": repos,
    }


def headline(s: dict) -> str:
    return (
        f"{s['active_days']} active days of {s['days_so_far']}, busiest "
        f"{s['busiest_day']:%a} {s['busiest_day'].day} {MONTHS[s['busiest_day'].month - 1]} "
        f"with {s['busiest_count']}"
    )


def tiles(s: dict) -> list[tuple[str, str]]:
    return [
        ("contributions", f"{s['total']:,}"),
        ("public commits", f"{s['commits']:,}"),
        ("private contributions", f"{s['private']:,}"),
        ("pull requests", f"{s['prs']:,}"),
        ("merged upstream", f"{s['merged']:,}"),
        ("repositories", f"{s['repos_touched']:,}"),
        ("longest streak", f"{s['longest']} days"),
    ]


def month_bars(s: dict, x: float, base: float, step: float, p: Palette) -> str:
    parts = []
    peak = max(s["months"]) or 1
    width = step - 8
    for i, count in enumerate(s["months"]):
        left = x + i * step
        height = max(2, 80 * count / peak) if count else 0
        parts.append(
            f'<rect x="{left:g}" y="{base - 80:g}" width="{width:g}" height="80" rx="3" fill="{p.track}"/>'
        )
        if height:
            parts.append(
                f'<rect class="rise" style="animation-delay:{0.2 + i * 0.05:.2f}s" x="{left:g}" '
                f'y="{base - height:.1f}" width="{width:g}" height="{height:.1f}" rx="3" fill="{p.accent}">'
                f"<title>{MONTHS[i]}: {count:,}</title></rect>"
            )
        parts.append(
            text(
                left + width / 2,
                base + 16,
                MONTHS[i],
                size=11,
                fill=p.muted,
                anchor="middle",
            )
        )
    return "".join(parts)


def weekday_bars(s: dict, x: float, y: float, width: float, p: Palette) -> str:
    peak = max(s["weekdays"]) or 1
    return "".join(
        row(
            text(x, y + i * 16 + 8, WEEKDAYS[i], size=11, fill=p.muted)
            + bar(x + 34, y + i * 16, width - 74, count / peak, p, 0.2 + i * 0.05)
            + text(
                x + width,
                y + i * 16 + 8,
                f"{count:,}",
                size=11,
                fill=p.muted,
                anchor="end",
            ),
            i,
        )
        for i, count in enumerate(s["weekdays"])
    )


def repo_bars(s: dict, x: float, y: float, width: float, p: Palette) -> str:
    peak = max((n for _, n in s["repos"]), default=1) or 1
    parts = []
    for i, (name, count) in enumerate(s["repos"][:5]):
        top = y + i * 24
        short = name.split("/", 1)[1] if name.startswith("AmirulAndalib/") else name
        parts.append(
            row(
                text(x, top, truncate(short, 32), size=11, fill=p.fg)
                + text(
                    x + width, top, f"{count:,}", size=11, fill=p.muted, anchor="end"
                )
                + bar(x, top + 4, width, count / peak, p, 0.3 + i * 0.06),
                i,
            )
        )
    return "".join(parts)


def heading(x: float, y: float, value: str, p: Palette) -> str:
    return text(x, y, value, size=13, weight=600, fill=p.fg)


def title(s: dict) -> str:
    return (
        f"{s['year']} in review: {s['total']:,} contributions, {s['commits']:,} public commits, "
        f"{s['merged']:,} pull requests merged upstream, longest streak {s['longest']} days"
    )


def render(s: dict, p: Palette) -> str:
    body = [
        text(PAD, 44, f"{s['year']} in review", size=18, weight=600, fill=p.fg),
        text(W - PAD, 44, headline(s), size=12, fill=p.muted, anchor="end"),
        f'<line x1="{PAD}" y1="148" x2="{W - PAD}" y2="148" stroke="{p.border}"/>',
    ]
    step = (W - 2 * PAD) / 7
    for i, (label, value) in enumerate(tiles(s)):
        x = PAD + i * step
        body.append(
            row(
                text(x, 104, value, size=24, weight=600, fill=p.fg)
                + text(x, 126, label, size=12, fill=p.muted),
                i,
            )
        )
    body += [
        heading(PAD, 176, "By month", p),
        month_bars(s, PAD, 290, 34, p),
        heading(474, 176, "By weekday", p),
        weekday_bars(s, 474, 192, 208, p),
        heading(724, 176, "Most commits", p),
        repo_bars(s, 724, 198, W - PAD - 724, p),
    ]
    return card(H, title(s), "".join(body), p, width=W)


def render_narrow(s: dict, p: Palette) -> str:
    left, width = 24, NARROW_W - 48
    body = [
        text(left, 40, f"{s['year']} in review", size=18, weight=600, fill=p.fg),
        text(left, 60, headline(s), size=11, fill=p.muted),
    ]
    for i, (label, value) in enumerate(tiles(s)[:6]):
        x, y = left + (i % 2) * 180, 98 + (i // 2) * 48
        body.append(
            row(
                text(x, y, value, size=22, weight=600, fill=p.fg)
                + text(x, y + 18, label, size=12, fill=p.muted),
                i,
            )
        )
    body += [
        heading(left, 248, "By month", p),
        month_bars(s, left, 344, width / 12, p),
        heading(left, 392, "By weekday", p),
        weekday_bars(s, left, 406, width, p),
        heading(left, 546, "Most commits", p),
        repo_bars(s, left, 568, width, p),
    ]
    return card(696, title(s), "".join(body), p, width=NARROW_W)


def main() -> None:
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER", "AmirulAndalib")
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    start, end = period(datetime.now(UTC))
    raw = fetch(owner, os.environ.get("GITHUB_TOKEN", ""), start, end)
    stats = summarise(raw, end.date())
    write_cards(
        "wrapped",
        lambda p: render(stats, p),
        out,
        narrow=lambda p: render_narrow(stats, p),
    )


if __name__ == "__main__":
    try:
        main()
    except CardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
