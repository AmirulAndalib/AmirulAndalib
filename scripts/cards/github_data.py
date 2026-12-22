"""GitHub GraphQL access shared by the card generators.

Every query asks for public data only. The workflow token could not read private repositories
anyway, but a card rendered on a developer machine with a personal token must not leak them.
"""

from __future__ import annotations

import re

from common import CardError, post_json

REPOS = """
query($login: String!, $after: String) {
  user(login: $login) {
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name stargazerCount forkCount primaryLanguage { name color }
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
          totalSize edges { size node { name color } }
        }
      }
    }
  }
}
"""

RELEASES = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    releases(first: 40, orderBy: {field: CREATED_AT, direction: DESC}) {
      nodes { name tagName url publishedAt isPrerelease isDraft }
    }
  }
}
"""


def graphql(query: str, variables: dict, token: str) -> dict:
    if not token:
        raise CardError("GITHUB_TOKEN is required for the GraphQL API")
    response = post_json(
        "https://api.github.com/graphql",
        {"query": query, "variables": variables},
        {"Authorization": f"Bearer {token}"},
    )
    if response.get("errors"):
        raise CardError(f"GraphQL error: {response['errors'][0].get('message')}")
    return response["data"]


def source_repos(login: str, token: str) -> list[dict]:
    """All public repositories the user owns that are not forks."""
    repos: list[dict] = []
    after = None
    while True:
        page = graphql(REPOS, {"login": login, "after": after}, token)["user"][
            "repositories"
        ]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return repos
        after = page["pageInfo"]["endCursor"]


def language_mix(repos: list[dict]) -> list[tuple[str, str, float]]:
    """Average share of each language over the repositories that contain code.

    Adding up bytes would only measure the largest vendor source dump, so every repository
    counts once.
    """
    shares: dict[tuple[str, str], float] = {}
    coded = [repo for repo in repos if repo["languages"]["totalSize"]]
    for repo in coded:
        for edge in repo["languages"]["edges"]:
            key = (edge["node"]["name"], edge["node"]["color"])
            share = edge["size"] / repo["languages"]["totalSize"]
            shares[key] = shares.get(key, 0) + share / len(coded)
    ranked = sorted(shares.items(), key=lambda item: -item[1])
    return [(name, colour, share) for (name, colour), share in ranked]


def newest_release(owner: str, repo: str, pattern: str, token: str) -> re.Match | None:
    """Match of pattern in the newest release name that has one.

    The kernel repository also releases schedulers and firmware, so its latest release is
    often not a kernel.
    """
    data = graphql(RELEASES, {"owner": owner, "name": repo}, token)["repository"]
    for release in (data or {}).get("releases", {}).get("nodes", []):
        if release["isDraft"]:
            continue
        if match := re.search(pattern, release["name"] or ""):
            return match
    return None
