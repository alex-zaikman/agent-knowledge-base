"""Render the README's Mermaid diagrams to the images PyPI shows, or check that the images are current.

PyPI draws no Mermaid, so each diagram marked `<!-- diagram: NAME | description -->` in README.md has a
picture in docs/images/. `render` draws them again; `check` fails when a diagram changed since it was drawn.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "docs" / "images"
# The hash of each diagram's source when its image was drawn.
DRAWN = IMAGES / "drawn.json"
DIAGRAM = re.compile(r"<!-- diagram: (\S+) \| .+? -->\n```mermaid\n(.*?)\n```\n", re.DOTALL)
RENDERER = "@mermaid-js/mermaid-cli@12.2.0"
# Twice the layout size, so the picture stays sharp on a dense screen.
SCALE = "2"


def sources() -> dict[str, str]:
    return dict(DIAGRAM.findall((ROOT / "README.md").read_text(encoding="utf-8")))


def hashes() -> dict[str, str]:
    return {name: hashlib.sha256(source.encode()).hexdigest() for name, source in sources().items()}


def render() -> None:
    IMAGES.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        for name, source in sources().items():
            written = Path(scratch) / f"{name}.mmd"
            written.write_text(source, encoding="utf-8")
            image = IMAGES / f"{name}.png"
            command = ["npx", "--yes", "--package", RENDERER, "mmdc", "--input", str(written), "--output", str(image)]
            subprocess.run([*command, "--scale", SCALE, "--backgroundColor", "white"], check=True)
    DRAWN.write_text(json.dumps(hashes(), indent=2) + "\n", encoding="utf-8")


def check() -> None:
    drawn = json.loads(DRAWN.read_text(encoding="utf-8")) if DRAWN.is_file() else {}
    current = hashes()
    stale = sorted(name for name in current.keys() | drawn.keys() if drawn.get(name) != current.get(name))
    stale += sorted(name for name in current if name not in stale and not (IMAGES / f"{name}.png").is_file())
    if stale:
        sys.exit(f"The diagram images are not current ({', '.join(stale)}). Run: just diagrams")


if __name__ == "__main__":
    {"render": render, "check": check}[sys.argv[1]]()
