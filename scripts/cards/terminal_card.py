"""Render a fastfetch-style terminal card of the home lab from live GitHub data.

The kernel and router lines come from the releases of the repositories that build them, so
the card follows what the lab runs. The rest of the lab lines are facts from the kernel
repository's README and the portfolio site. Writes terminal-light.svg, terminal-dark.svg and
terminal-narrow.svg. Reads GITHUB_TOKEN and GITHUB_REPOSITORY_OWNER.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from xml.sax.saxutils import escape

from common import CardError, Palette, write_cards
from github_data import graphql, newest_release, source_repos
from homelab import LAB_CSS, MONO, RACK_H, RACK_W, rack

W = 1012
NARROW_W = 400
ROW = 18
KERNEL_REPO = "asus-nuc16pro-cachyos-server-edge-kernel"
ROUTER_REPO = "gl-inet-mt6000-auto-snapshot"

QUERY = """
query($login: String!, $merged: String!) {
  user(login: $login) { createdAt followers { totalCount } }
  merged: search(query: $merged, type: ISSUE, first: 0) { issueCount }
}
"""

# Label, full value, and a shorter value for the phone card where the full one is too long.
Row = tuple[str, str, str]


def account_age(created: str, now: datetime) -> str:
    start = datetime.fromisoformat(created)
    months = (now.year - start.year) * 12 + now.month - start.month
    if now.day < start.day:
        months -= 1
    return f"{months // 12} years, {months % 12} months"


def fetch_rows(login: str, token: str, now: datetime) -> list[Row]:
    merged = f"is:pr is:merged is:public author:{login} -user:{login}"
    data = graphql(QUERY, {"login": login, "merged": merged}, token)
    repos = source_repos(login, token)
    kernel = newest_release(login, KERNEL_REPO, r"^Linux ([\d.]+)", token)
    router = newest_release(login, ROUTER_REPO, r"Snapshot ([\d.]+)", token)
    if not kernel or not router:
        raise CardError("no kernel or router release found")
    stars = sum(repo["stargazerCount"] for repo in repos)
    forks = sum(repo["forkCount"] for repo in repos)
    age = account_age(data["user"]["createdAt"], now)
    upstream = f"{data['merged']['issueCount']} pull requests merged"
    return [
        ("OS", "Ubuntu 26.04 LTS x86_64", ""),
        ("Host", "ASUS NUC 16 Pro, Intel Core Ultra 7 356H", "ASUS NUC 16 Pro"),
        (
            "Kernel",
            f"Linux {kernel[1]} CachyOS ServerMax, built by my own pipeline",
            f"Linux {kernel[1]} CachyOS ServerMax",
        ),
        ("Scheduler", "scx_bpfland (sched_ext)", ""),
        (
            "Router",
            f"GL.iNet Flint 2 on SNAPSHOT {router[1]}, updates itself",
            f"Flint 2, SNAPSHOT {router[1]}",
        ),
        ("Containers", "90+ across 60 Docker Compose stacks", "90+ in 60 stacks"),
        ("Edge", "Pangolin, Gerbil, Traefik, CrowdSec", "Pangolin, Traefik, CrowdSec"),
        ("DNS", "AdGuard Home in front of Unbound", "AdGuard Home, Unbound"),
        ("Watch", "Monit, Uptime Kuma, Healthchecks", "Monit, Uptime Kuma"),
        ("Uptime", f"{age} on GitHub", ""),
        (
            "GitHub",
            f"{len(repos)} public repositories, {stars:,} stars, {forks:,} forks",
            f"{len(repos)} repos, {stars:,} stars",
        ),
        ("Upstream", upstream, ""),
        ("Locale", "Tauranga, New Zealand", ""),
    ]


def _window(login: str, width: int, height: int, p: Palette) -> list[str]:
    parts = [
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="6" fill="{p.bg}" stroke="{p.border}"/>',
        f'<path d="M1 31V7a6 6 0 0 1 6-6h{width - 14}a6 6 0 0 1 6 6v24z" fill="{p.track}"/>',
    ]
    for i, colour in enumerate(("#ff5f57", "#febc2e", "#28c840")):
        parts.append(f'<circle cx="{20 + i * 18}" cy="16" r="5.5" fill="{colour}"/>')
    parts.append(
        f'<text x="{width / 2:g}" y="20" font-size="12" fill="{p.muted}" text-anchor="middle">'
        f"{escape(login.lower())}@homelab: ~</text>"
        f'<text x="24" y="58" font-size="13"><tspan fill="{p.green}">{escape(login.lower())}@homelab</tspan>'
        f'<tspan fill="{p.muted}">:</tspan><tspan fill="{p.accent}">~</tspan>'
        f'<tspan fill="{p.muted}">$ </tspan><tspan class="type" fill="{p.fg}">fastfetch</tspan></text>'
    )
    return parts


def _lines(rows: list[tuple[str, str]], x: float, y: float, p: Palette) -> str:
    parts = []
    for i, (key, value) in enumerate(rows):
        parts.append(
            f'<g class="line" style="animation-delay:{0.35 + i * 0.09:.2f}s">'
            f'<text x="{x:g}" y="{y + i * ROW:g}" font-size="13">'
            f'<tspan fill="{p.accent}" font-weight="700">{escape(key)}</tspan>'
            f'<tspan fill="{p.muted}">: </tspan><tspan fill="{p.fg}">{escape(value)}</tspan></text></g>'
        )
    return "".join(parts)


def _svg(width: int, height: int, label: str, parts: list[str]) -> str:
    css = (
        "<style>.line,.type{animation:fade .35s ease-out backwards}.type{animation-delay:.1s}"
        "@keyframes fade{from{opacity:0}}"
        "@media (prefers-reduced-motion:reduce){.line,.type{animation:none}}</style>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="{escape(label)}"><title>{escape(label)}</title>{css}{LAB_CSS}'
        f'<g font-family="{MONO}">{"".join(parts)}</g></svg>\n'
    )


def _label(login: str, rows: list[Row]) -> str:
    return f"fastfetch for {login}: " + "; ".join(f"{k} {v}" for k, v, _ in rows)


def render(login: str, rows: list[Row], p: Palette) -> str:
    height = 92 + max(RACK_H, len(rows) * ROW)
    parts = _window(login, W, height, p)
    parts.append(rack(32, 74, p))
    parts.append(_lines([(k, v) for k, v, _ in rows], 270, 91, p))
    return _svg(W, height, _label(login, rows), parts)


def render_narrow(login: str, rows: list[Row], p: Palette) -> str:
    text_top = 74 + RACK_H + 26
    height = text_top + len(rows) * ROW + 4
    parts = _window(login, NARROW_W, height, p)
    parts.append(rack((NARROW_W - RACK_W) / 2, 74, p))
    parts.append(_lines([(k, short or v) for k, v, short in rows], 24, text_top, p))
    return _svg(NARROW_W, height, _label(login, rows), parts)


def main() -> None:
    login = os.environ.get("GITHUB_REPOSITORY_OWNER", "AmirulAndalib")
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    rows = fetch_rows(login, os.environ.get("GITHUB_TOKEN", ""), datetime.now(UTC))
    write_cards(
        "terminal",
        lambda p: render(login, rows, p),
        out,
        narrow=lambda p: render_narrow(login, rows, p),
    )


if __name__ == "__main__":
    try:
        main()
    except CardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
