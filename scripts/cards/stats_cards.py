"""Render the GitHub numbers: stats, streak, languages, commit-language, repos-per-language,
productive-time and activity.

One fetch feeds all seven cards, so a number that appears twice is the same number. Counts
start in the year the account was created: GitHub's calendar reaches back to 2003 because
of backdated commits in old repositories. Reads GITHUB_TOKEN and GITHUB_REPOSITORY_OWNER.
"""

from __future__ import annotations

import os
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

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
from github_data import graphql, language_mix, source_repos

W, H = 420, 236
PAD = 22
WIDE, WIDE_H = 1012, 300
NARROW, NARROW_H = 400, 260
ZONE = ZoneInfo("Pacific/Auckland")

PROFILE = """
query($login: String!, $opened: String!, $issues: String!, $upstream: String!) {
  user(login: $login) { id createdAt }
  opened: search(query: $opened, type: ISSUE, first: 0) { issueCount }
  issues: search(query: $issues, type: ISSUE, first: 0) { issueCount }
  upstream: search(query: $upstream, type: ISSUE, first: 0) { issueCount }
}
"""
YEAR = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""
RECENT = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      commitContributionsByRepository(maxRepositories: 100) {
        repository { name owner { login } isPrivate primaryLanguage { name color } }
        contributions { totalCount }
      }
    }
  }
}
"""
HISTORY = """
query($owner: String!, $name: String!, $author: ID!, $since: GitTimestamp!, $after: String) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef { target { ... on Commit {
      history(first: 100, after: $after, author: {id: $author}, since: $since) {
        pageInfo { hasNextPage endCursor }
        nodes { committedDate }
      }
    } } }
  }
}
"""


@dataclass(frozen=True)
class Streak:
    length: int
    start: date | None
    end: date | None


@dataclass(frozen=True)
class Data:
    since: int
    contributions: int
    opened: int
    issues: int
    upstream: int
    repos: list[dict]
    days: list[tuple[date, int]]
    hours: list[int]
    commit_languages: list[tuple[str, str, int]]


def streaks(days: list[tuple[date, int]]) -> tuple[Streak, Streak]:
    """Current and longest run of days with a contribution. A quiet today does not end one."""
    longest = run = Streak(0, None, None)
    for index, (day, count) in enumerate(days):
        if count:
            run = Streak(run.length + 1, run.start or day, day)
        elif index < len(days) - 1:
            run = Streak(0, None, None)
        if run.length > longest.length:
            longest = run
    return run, longest


def fetch_hours(login: str, author: str, repos: list[dict], token: str) -> list[int]:
    """Commits per hour of the New Zealand day on default branches, last 12 months."""
    since = (datetime.now(UTC) - timedelta(days=365)).isoformat()
    hours = [0] * 24
    for repo in repos:
        variables = {
            "owner": repo["owner"]["login"],
            "name": repo["name"],
            "author": author,
            "since": since,
            "after": None,
        }
        while True:
            node = graphql(HISTORY, variables, token)["repository"]
            branch = (node or {}).get("defaultBranchRef")
            if not branch:
                break
            page = branch["target"]["history"]
            for commit in page["nodes"]:
                when = datetime.fromisoformat(commit["committedDate"])
                hours[when.astimezone(ZONE).hour] += 1
            if not page["pageInfo"]["hasNextPage"]:
                break
            variables["after"] = page["pageInfo"]["endCursor"]
    return hours


def fetch(login: str, token: str, now: datetime) -> Data:
    profile = graphql(
        PROFILE,
        {
            "login": login,
            "opened": f"is:pr is:public author:{login}",
            "issues": f"is:issue is:public author:{login}",
            "upstream": f"is:pr is:merged is:public author:{login} -user:{login}",
        },
        token,
    )
    since = datetime.fromisoformat(profile["user"]["createdAt"]).year
    today = now.astimezone(ZONE).date()
    total = 0
    days: list[tuple[date, int]] = []
    for year in range(since, now.year + 1):
        window = {
            "login": login,
            "from": f"{year}-01-01T00:00:00Z",
            "to": f"{year}-12-31T23:59:59Z",
        }
        calendar = graphql(YEAR, window, token)["user"]["contributionsCollection"][
            "contributionCalendar"
        ]
        total += calendar["totalContributions"]
        for week in calendar["weeks"]:
            for item in week["contributionDays"]:
                day = date.fromisoformat(item["date"])
                if day.year == year and day <= today:
                    days.append((day, item["contributionCount"]))
    window = {
        "login": login,
        "from": (now - timedelta(days=364)).isoformat(),
        "to": now.isoformat(),
    }
    collection = graphql(RECENT, window, token)["user"]["contributionsCollection"]
    recent = [
        item
        for item in collection["commitContributionsByRepository"]
        if not item["repository"]["isPrivate"]
    ]
    commits: Counter[tuple[str, str]] = Counter()
    for item in recent:
        if language := item["repository"]["primaryLanguage"]:
            commits[language["name"], language["color"]] += item["contributions"][
                "totalCount"
            ]
    return Data(
        since=since,
        contributions=total,
        opened=profile["opened"]["issueCount"],
        issues=profile["issues"]["issueCount"],
        upstream=profile["upstream"]["issueCount"],
        repos=source_repos(login, token),
        days=days,
        hours=fetch_hours(
            login, profile["user"]["id"], [item["repository"] for item in recent], token
        ),
        commit_languages=[(n, c, k) for (n, c), k in commits.most_common()],
    )


def panel(title: str, note: str, body: str, p: Palette) -> str:
    head = text(PAD, 34, title, size=15, weight=600, fill=p.fg) + text(
        W - PAD, 34, note, size=11, fill=p.muted, anchor="end"
    )
    return card(H, f"{title}, {note}", head + body, p, width=W)


def day_label(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def render_stats(d: Data, p: Palette) -> str:
    cells = [
        (d.contributions, "contributions"),
        (d.upstream, "pull requests merged upstream"),
        (d.opened, "pull requests opened"),
        (d.issues, "issues opened"),
        (len(d.repos), "public repositories"),
        (sum(r["stargazerCount"] for r in d.repos), "stars on them"),
        (sum(r["forkCount"] for r in d.repos), "forks of them"),
        (sum(1 for _, count in d.days if count), "active days"),
    ]
    body = []
    for i, (value, label) in enumerate(cells):
        x = PAD + (i % 2) * 192
        y = 70 + (i // 2) * 45
        body.append(
            row(
                text(x, y, f"{value:,}", size=20, weight=600, fill=p.fg)
                + text(x, y + 17, label, size=11, fill=p.muted),
                i,
            )
        )
    return panel("GitHub in numbers", f"since {d.since}", "".join(body), p)


def render_streak(d: Data, p: Palette) -> str:
    current, longest = streaks(d.days)
    body = []
    for i, (streak, label) in enumerate(
        ((current, "current streak"), (longest, "longest streak"))
    ):
        x = PAD + i * 192
        unit = "day" if streak.length == 1 else "days"
        span = (
            f"{day_label(streak.start)} to {day_label(streak.end)}"
            if streak.start and streak.end
            else "none right now"
        )
        body.append(
            row(
                text(
                    x,
                    76,
                    f"{streak.length} {unit}",
                    size=24,
                    weight=600,
                    fill=p.fg if i else p.accent,
                )
                + text(x, 95, label, size=11, fill=p.muted)
                + text(x, 111, span, size=10, fill=p.muted),
                i,
            )
        )
    recent = d.days[-30:]
    peak = max(count for _, count in recent) or 1
    step = (W - 2 * PAD) / len(recent)
    base = 206
    for i, (_, count) in enumerate(recent):
        height = max(3, 64 * count / peak)
        body.append(
            f'<rect class="rise" style="animation-delay:{0.2 + i * 0.02:.2f}s" x="{PAD + i * step:.1f}" '
            f'y="{base - height:.1f}" width="{step - 3:.1f}" height="{height:.1f}" rx="1.5" '
            f'fill="{p.accent if count else p.track}"/>'
        )
    body.append(text(PAD, 222, "last 30 days", size=10, fill=p.muted))
    body.append(
        text(
            W - PAD,
            222,
            f"busiest: {peak} in a day",
            size=10,
            fill=p.muted,
            anchor="end",
        )
    )
    return panel("Streaks", "days with a contribution", "".join(body), p)


def render_bars(
    title: str,
    note: str,
    items: list[tuple[str, str, float]],
    total: float,
    p: Palette,
    percent: bool,
) -> str:
    """Up to seven labelled bars, each in the language's own colour."""
    if not total:
        raise CardError(f"no data for {title}")
    body = []
    peak = items[0][2]
    for i, (name, colour, value) in enumerate(items[:7]):
        y = 64 + i * 24
        shown = f"{100 * value / total:.0f}%" if percent else f"{value:,.0f}"
        body.append(
            row(
                f'<circle cx="{PAD + 4}" cy="{y - 4}" r="4" fill="{colour or p.muted}"/>'
                + text(PAD + 16, y, truncate(name, 16), size=12, fill=p.fg)
                + bar(PAD + 126, y - 8, 202, value / peak, p, 0.2 + i * 0.06)
                + text(W - PAD, y, shown, size=11, fill=p.muted, anchor="end"),
                i,
            )
        )
    return panel(title, note, "".join(body), p)


def render_languages(d: Data, p: Palette) -> str:
    mix = language_mix(d.repos)
    return render_bars(
        "Language mix", "every repository weighted equally", mix, 1, p, percent=True
    )


def render_commit_languages(d: Data, p: Palette) -> str:
    total = sum(count for *_, count in d.commit_languages)
    # A language below half a percent would read as 0%.
    items = [item for item in d.commit_languages if item[2] / total >= 0.005]
    return render_bars(
        "Commits by language",
        "public repositories, last 12 months",
        items,
        total,
        p,
        percent=True,
    )


def render_repo_languages(d: Data, p: Palette) -> str:
    counts = Counter(
        (r["primaryLanguage"]["name"], r["primaryLanguage"]["color"])
        for r in d.repos
        if r["primaryLanguage"]
    )
    items = [(n, c, k) for (n, c), k in counts.most_common()]
    return render_bars(
        "Repositories by language",
        "main language of each",
        items,
        sum(counts.values()),
        p,
        percent=False,
    )


def render_hours(d: Data, p: Palette) -> str:
    peak = max(d.hours)
    if not peak:
        raise CardError("no commits found for the hour chart")
    step = (W - 2 * PAD) / 24
    base = 198
    body = []
    for hour, count in enumerate(d.hours):
        x = PAD + hour * step
        height = max(2, 130 * count / peak)
        body.append(
            f'<rect class="rise" style="animation-delay:{0.15 + hour * 0.025:.2f}s" x="{x:.1f}" y="{base - height:.1f}" '
            f'width="{step - 3:.1f}" height="{height:.1f}" rx="2" fill="{p.accent if count == peak else p.green}">'
            f"<title>{hour:02}:00, {count:,} commits</title></rect>"
        )
        if hour % 6 == 0 or hour == 23:
            body.append(
                text(
                    x + (step - 3) / 2,
                    base + 18,
                    f"{hour:02}",
                    size=11,
                    fill=p.muted,
                    anchor="middle",
                )
            )
    return panel(
        "Commits by hour",
        "New Zealand time, last 12 months",
        "".join(body),
        p,
    )


def render_activity(d: Data, p: Palette, width: int, height: int, window: int) -> str:
    """Contributions per day as a line over a filled area, one gridline per nice step."""
    days = d.days[-window:]
    left, right, top, base = 46, width - 24, 64, height - 36
    peak = max(count for _, count in days) or 1
    step = next(s for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500) if peak / s <= 5)
    ceiling = step * -(-peak // step)
    scale = (base - top) / ceiling
    gap = (right - left) / (len(days) - 1)
    points = [(left + i * gap, base - n * scale) for i, (_, n) in enumerate(days)]
    line = "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    body = [
        text(24, 36, "Contributions per day", size=15, weight=600, fill=p.fg),
        text(
            right,
            36,
            f"last {window} days, {sum(n for _, n in days):,} in total",
            size=12,
            fill=p.muted,
            anchor="end",
        ),
    ]
    for value in range(0, ceiling + 1, step):
        y = base - value * scale
        body.append(
            f'<path d="M{left} {y:.1f}H{right}" stroke="{p.border}" stroke-opacity="{1 if not value else 0.5}"/>'
        )
        body.append(
            text(left - 8, y + 4, str(value), size=11, fill=p.muted, anchor="end")
        )
    every = 7 if width > 600 else 14
    for i, (day, _) in enumerate(days):
        # Count back from today so the last label is always the current day.
        if (len(days) - 1 - i) % every:
            continue
        x = left + i * gap
        body.append(
            text(
                x,
                base + 20,
                f"{day.day} {MONTHS[day.month - 1]}",
                size=11,
                fill=p.muted,
                anchor="end" if i == len(days) - 1 else "middle",
            )
        )
    body.append(
        f'<path class="fade" d="M{left} {base}L{line}L{right} {base}z" fill="{p.accent}" fill-opacity=".16"/>'
    )
    body.append(
        f'<path class="draw" pathLength="1" d="M{line}" fill="none" stroke="{p.accent}" '
        f'stroke-width="2" stroke-linejoin="round"/>'
    )
    x, y = points[-1]
    body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{p.accent}"/>')
    label = f"Contributions per day, last {window} days"
    return card(height, label, "".join(body), p, width=width)


def main() -> None:
    login = os.environ.get("GITHUB_REPOSITORY_OWNER", "AmirulAndalib")
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    d = fetch(login, os.environ.get("GITHUB_TOKEN", ""), datetime.now(UTC))
    for stem, render in {
        "stats": render_stats,
        "streak": render_streak,
        "languages": render_languages,
        "commit-language": render_commit_languages,
        "repos-per-language": render_repo_languages,
        "productive-time": render_hours,
    }.items():
        write_cards(stem, lambda p, render=render: render(d, p), out)
    write_cards(
        "activity",
        lambda p: render_activity(d, p, WIDE, WIDE_H, 90),
        out,
        narrow=lambda p: render_activity(d, p, NARROW, NARROW_H, 42),
    )


if __name__ == "__main__":
    try:
        main()
    except CardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
