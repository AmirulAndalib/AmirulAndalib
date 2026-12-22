"""Choose the cards to publish: fresh ones where they are valid, the live copy where not.

    python scripts/collect_cards.py DIST PREVIOUS OUT

DIST holds this run's cards, PREVIOUS a checkout of the output branch. One broken card used
to block every other card, which once froze the whole profile for 38 days. Now a card that
fails validation keeps its last good version. The names of those cards go to the `stale`
step output so the workflow can still end red after it has published the rest.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from validate_cards import OPTIONAL_STEMS, card_names, problems_in


def collect(dist: Path, previous: Path, out: Path) -> tuple[int, list[str]]:
    """Copy every expected card into out. Returns the fresh count and the stale names."""
    out.mkdir(parents=True, exist_ok=True)
    fresh = 0
    stale = []
    for stem, name in card_names():
        candidate = dist / name
        if stem in OPTIONAL_STEMS and not candidate.exists():
            continue
        issues = problems_in(candidate)
        if not issues:
            shutil.copyfile(candidate, out / name)
            fresh += 1
            continue
        stale.append(name)
        if problems_in(previous / name):
            print(f"::error::{name}: {'; '.join(issues)}, and no good copy is live")
            continue
        shutil.copyfile(previous / name, out / name)
        print(f"::warning::{name}: {'; '.join(issues)}. Kept the live copy.")
    return fresh, stale


def main() -> int:
    if len(sys.argv) != 4:
        print("usage: collect_cards.py DIST PREVIOUS OUT", file=sys.stderr)
        return 2
    fresh, stale = collect(*(Path(arg) for arg in sys.argv[1:]))
    print(f"{fresh} fresh cards, {len(stale)} stale")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"stale={' '.join(stale)}\n")
    if not fresh:
        print("error: no card rendered, nothing to publish", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
