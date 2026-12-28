#!/usr/bin/env python3
"""Build the demo's site, in English and Traditional Chinese.

    python3 site/build.py --output <new or empty directory>

writes index.html (English), zh-TW/index.html and assets/. The English is in index.html, as [[text]], and in
assets/demo.js, as _("text"); zh-TW.json has the Chinese for each, by its English. The build fails when one is missing or
is not used any more. {{name}} in index.html is a value of the page's language. The version shown is the app's, from
nestbox/config.yaml. Only the Python standard library is used.
"""

import argparse
import json
from pathlib import Path
import re
import shutil
import sys

SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parent
PAGES = {
    "": {
        "lang": "en",
        "root": "./",
        "home": "./",
        "readme": "README.md",
        "install": "install",
        "nestbox": "",
        "other": "zh-TW/",
        "other_lang": "zh-Hant",
        "other_name": "\u7e41\u9ad4\u4e2d\u6587",
    },
    "zh-TW": {
        "lang": "zh-Hant",
        "root": "../",
        "home": "./",
        "readme": "README.zh-TW.md",
        "install": "\u5b89\u88dd",
        "nestbox": "zh-TW/",
        "other": "../",
        "other_lang": "en",
        "other_name": "English",
    },
}
MARKED = re.compile(r"\[\[(.+?)\]\]")
CALL = re.compile(r'\b_\("((?:[^"\\]|\\.)*)"')


def main() -> None:
    """Write the pages, or say what is wrong with their texts."""
    arguments = argparse.ArgumentParser(description="Build the demo's site.")
    arguments.add_argument("--output", type=Path, required=True)
    output: Path = arguments.parse_args().output
    if output.exists() and any(output.iterdir()):
        sys.exit(f"{output} is not empty")

    template = (SOURCE / "index.html").read_text("utf-8")
    script = (SOURCE / "assets" / "demo.js").read_text("utf-8")
    chinese = json.loads((SOURCE / "zh-TW.json").read_text("utf-8"))
    said = set(CALL.findall(script))
    used = said | set(MARKED.findall(template))
    if missing := used - chinese.keys():
        sys.exit("zh-TW.json lacks:\n" + "\n".join(sorted(missing)))
    if unused := chinese.keys() - used:
        sys.exit("zh-TW.json has texts nothing uses:\n" + "\n".join(sorted(unused)))

    config = (ROOT / "nestbox" / "config.yaml").read_text("utf-8")
    version = re.search(r'^version: "([^"]+)"$', config, re.MULTILINE)
    if version is None:
        sys.exit("nestbox/config.yaml has no version")

    for folder, values in PAGES.items():
        translated = folder != ""
        page = MARKED.sub(
            lambda text, translated=translated: (
                chinese[text[1]] if translated else text[1]
            ),
            template,
        )
        texts = ""
        if translated:
            spoken = json.dumps({text: chinese[text] for text in sorted(said)})
            # "<" as an escape: no text can end the script.
            spoken = spoken.replace("<", "\\u003c")
            texts = f"<script>window.DEMO_TEXT = {spoken};</script>\n"
        for name, value in (values | {"version": version[1], "texts": texts}).items():
            page = page.replace("{{" + name + "}}", value)
        if left := re.findall(r"\{\{\w+\}\}|\[\[|\]\]", page):
            sys.exit(f"left in the page: {left}")
        (output / folder).mkdir(parents=True, exist_ok=True)
        (output / folder / "index.html").write_text(page, "utf-8")

    shutil.copytree(SOURCE / "assets", output / "assets")
    for logo in ("nestbox-logo-light.svg", "nestbox-logo-dark.svg"):
        shutil.copy(ROOT / "brand" / logo, output / "assets" / logo)
    print(f"built {output}: {len(PAGES)} pages, version {version[1]}")


if __name__ == "__main__":
    main()
