"""Build a double-clickable copy of the Lin Yu rehearsal with no network requests."""
import argparse
from base64 import b64encode
import json
from pathlib import Path
import re

STATIC = Path(__file__).resolve().parents[1] / "battle_ui/static"
STAGE = STATIC / "rehearsal"


def single_page():
    # Module URLs inside data: scripts cannot be relative. Rewrite static local
    # imports to names in an import map, keeping Three's original licence header.
    files = [STATIC / "vendor/three.core.js", *sorted(STAGE.glob("*.js"))]
    modules = {}
    for file in files:
        def name(match):
            dependency = (file.parent / match[1]).resolve()
            if dependency not in files:
                raise ValueError(f"Unknown stage import {dependency}")
            return f"from '{dependency.name}'"

        source = re.sub(r"""from ['"](\.{1,2}/[^'"]+\.js)['"]""", name,
                        file.read_text(encoding="utf-8"))
        modules[file.name] = "data:text/javascript;base64," + b64encode(source.encode()).decode()
    html = (STAGE / "index.html").read_text(encoding="utf-8")
    sprite = (STATIC.parents[1] / "_packs/sprites/emyake_lin_yu.svg").read_bytes()
    html = html.replace("<body>", '<body data-sprite="data:image/svg+xml;base64,' +
                        b64encode(sprite).decode("ascii") + '">')
    css = (STAGE / "studio.css").read_text(encoding="utf-8")
    html = html.replace('<link rel="stylesheet" href="./studio.css">', f"<style>{css}</style>")
    return html.replace('<script type="module" src="./studio.js"></script>',
                        '<script type="importmap">' + json.dumps({"imports": modules}) +
                        """</script><script type="module">import 'studio.js'</script>""")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(single_page(), encoding="utf-8")
