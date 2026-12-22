"""Refresh the auto-updated lists in README.md: recent releases and merged upstream PRs.

Each list lives between <!-- NAME:START --> and <!-- NAME:END --> markers. Reads
GITHUB_TOKEN and GITHUB_REPOSITORY_OWNER. Run from anywhere:
    python scripts/readme_lists.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

README = Path(__file__).resolve().parent.parent / "README.md"
LIMIT = 6
RELEASE_MAX_AGE = timedelta(days=365)
# The kernel repository also releases schedulers and firmware; list its kernels.
RELEASE_NAMES = {"asus-nuc16pro-cachyos-server-edge-kernel": re.compile(r"^Linux ")}
# "b00nz.mVolt version 0.51.1" and "New version: Some.Package version 1.0"
PACKAGE = re.compile(r"^(?:New (?:version|package): )?(\S+) version (\S+)$")

RELEASES = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 50, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes { name url releases(first: 15, orderBy: {field: CREATED_AT, direction: DESC}) {
        nodes { name tagName url publishedAt isPrerelease isDraft } } }
    }
  }
}
"""

MERGED = """
query($q: String!) {
  search(query: $q, type: ISSUE, first: 100) {
    nodes { ... on PullRequest { title url mergedAt additions deletions repository { nameWithOwner } } }
  }
}
"""


def graphql(query: str, variables: dict, token: str) -> dict:
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("errors"):
        raise SystemExit(f"GraphQL error: {payload['errors'][0].get('message')}")
    return payload["data"]


def clean(value: str) -> str:
    """Keep titles from breaking the Markdown list."""
    return re.sub(r"[\[\]\|<>`*]", "", value).strip()


def releases(login: str, token: str) -> list[str]:
    rows = []
    for repo in graphql(RELEASES, {"login": login}, token)["user"]["repositories"][
        "nodes"
    ]:
        wanted = RELEASE_NAMES.get(repo["name"], re.compile(""))
        for rel in repo["releases"]["nodes"]:
            if rel["isDraft"] or not wanted.search(rel["name"] or ""):
                continue
            if (
                datetime.now(UTC) - datetime.fromisoformat(rel["publishedAt"])
                < RELEASE_MAX_AGE
            ):
                rows.append((rel["publishedAt"], repo, rel))
            break
    rows.sort(key=lambda item: item[0], reverse=True)
    lines = []
    for published, repo, rel in rows[:LIMIT]:
        label = clean(rel["name"] or rel["tagName"])
        pre = " (pre-release)" if rel["isPrerelease"] else ""
        lines.append(
            f"- [{repo['name']}]({repo['url']}): [{label}]({rel['url']}){pre}, {published[:10]}"
        )
    return lines


def merged(login: str, token: str) -> list[str]:
    """Newest merged pull requests, with version bumps of one package on a single line."""
    query = f"author:{login} is:pr is:merged is:public -user:{login} sort:updated-desc"
    nodes = graphql(MERGED, {"q": query}, token)["search"]["nodes"]
    nodes = sorted((n for n in nodes if n), key=lambda n: n["mergedAt"], reverse=True)
    groups: dict[tuple[str, str], list[dict]] = {}
    for node in nodes:
        package = PACKAGE.match(node["title"])
        name = package[1] if package else node["url"]
        groups.setdefault((node["repository"]["nameWithOwner"], name), []).append(node)
    lines = []
    for (repo, _), group in list(groups.items())[:LIMIT]:
        newest = group[0]
        package = PACKAGE.match(newest["title"])
        title = f"{package[1]} {package[2]}" if package else newest["title"]
        # GitHub reports +0 -0 for some old merges.
        changed = newest["additions"] or newest["deletions"]
        size = f"`+{newest['additions']} -{newest['deletions']}`, " if changed else ""
        earlier = f" ({len(group)} versions merged)" if len(group) > 1 else ""
        lines.append(
            f"- {repo}: [{clean(title)}]({newest['url']}){earlier}, {size}{newest['mergedAt'][:10]}"
        )
    return lines


def replace(text: str, name: str, lines: list[str]) -> str:
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    if start not in text or end not in text:
        raise SystemExit(f"README.md has no {name} markers")
    head, rest = text.split(start, 1)
    _, tail = rest.split(end, 1)
    body = "\n".join(lines) if lines else "- Nothing yet."
    return f"{head}{start}\n{body}\n{end}{tail}"


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        raise SystemExit("GITHUB_TOKEN is required")
    login = os.environ.get("GITHUB_REPOSITORY_OWNER", "AmirulAndalib")
    text = README.read_text(encoding="utf-8")
    text = replace(text, "RELEASES", releases(login, token))
    text = replace(text, "MERGED", merged(login, token))
    README.write_text(text, encoding="utf-8", newline="\n")
    print("README lists refreshed")


if __name__ == "__main__":
    try:
        main()
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
