"""Make the 3D contribution calendar match the profile.

    python scripts/tidy_3d.py file.svg [file.svg ...]

The generator counts stars and forks over a different set of repositories than the other
cards, so its totals (34 stars) contradict them. This removes both counters and gives the
dark version GitHub's own dark background.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# From the star icon up to the date range in the top corner.
COUNTERS = re.compile(
    r'<g transform="translate\(608, 802\), scale\(2\)">.*?(?=<text style="font-size: 16px;")',
    re.DOTALL,
)


def tidy(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    text, removed = COUNTERS.subn("", text)
    if removed != 1:
        raise SystemExit(f"{path}: expected one star and fork block, found {removed}")
    text = text.replace(".fill-bg { fill: #00000f; }", ".fill-bg { fill: #0d1117; }")
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"{path.name}: removed the star and fork counters")


if __name__ == "__main__":
    for name in sys.argv[1:]:
        tidy(Path(name))
