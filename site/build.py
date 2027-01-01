#!/usr/bin/env python3
"""Build the demo's site, in English and Traditional Chinese.

    python3 site/build.py --output <new or empty directory>

writes index.html (English), zh-TW/index.html and assets/. The English is in index.html, as [[text]], and in
assets/demo.js, as _("text"); zh-TW.json has the Chinese for each, by its English. The build fails when one is missing or
is not used any more. {{name}} in index.html is a value of the page's language. The version shown is the app's, from
nestbox/config.yaml, and the table of its options is made from there and from the options' texts: in English
nestbox/translations/en.yaml, as in Home Assistant, in Chinese site/options.zh-TW.yaml (Home Assistant shows the app in
English only). Only the Python standard library is used.
"""

import argparse
from html import escape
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
        "options": "nestbox/translations/en.yaml",
        "root": "./",
        "home": "./",
        "readme": "README.md",
        "integration": "the-integration-for-automations",
        "nestbox": "",
        "other": "zh-TW/",
        "other_lang": "zh-Hant",
        "other_name": "\u4e2d\u6587",
    },
    "zh-TW": {
        "lang": "zh-Hant",
        "options": "site/options.zh-TW.yaml",
        "root": "../",
        "home": "./",
        "readme": "README.zh-TW.md",
        "integration": "\u6574\u5408\u8b93\u81ea\u52d5\u5316\u66f4\u5bb9\u6613\u4f7f\u7528",
        "nestbox": "zh-TW/",
        "other": "../",
        "other_lang": "en",
        "other_name": "English",
    },
}
MARKED = re.compile(r"\[\[(.+?)\]\]")
CALL = re.compile(r'\b_\("((?:[^"\\]|\\.)*)"')


def defaults(config: str) -> dict[str, str]:
    """Return the app's options with their defaults, as config.yaml gives them."""
    block = config[config.index("\noptions:\n") : config.index("\nschema:\n")]
    found = {}
    for name, value in re.findall(
        r"^  (\w+):((?: .*)?(?:\n    - .*)*)$", block, re.MULTILINE
    ):
        items = [item.strip().strip('"') for item in re.split(r"\n    - ", value)]
        found[name] = ", ".join(item for item in items if item not in ("", "[]"))
    return found


def option_rows(config: str, texts: str) -> str:
    """Return a row for each option, from the texts Home Assistant shows."""
    described = {
        name: (title, " ".join(text.split()))
        for name, title, text in re.findall(
            r"^  (\w+):\n    name: (.+)\n    description: >-\n((?:      .+\n)+)",
            texts,
            re.MULTILINE,
        )
    }
    options = defaults(config)
    if options.keys() != described.keys():
        sys.exit(f"options and their texts differ: {options.keys() ^ described.keys()}")
    return "\n".join(
        f"<tr><td>{escape(described[name][0])}<br><code>{name}</code></td>"
        f"<td>{escape(described[name][1])}</td>"
        f"<td>{f'<code>{escape(value)}</code>' if value else '\u2013'}</td></tr>"
        for name, value in options.items()
    )


def copy_assets(output: Path) -> None:
    """Copy the page's own files, the panel's font and the logos."""
    shutil.copytree(SOURCE / "assets", output / "assets")
    # The symbols of Claude Code that phones lack, in the panel's own font.
    symbols = ROOT / "nestbox" / "rootfs" / "opt" / "nestbox" / "web"
    for font in ("nestbox-symbols.woff2", "nestbox-symbols.OFL.txt"):
        shutil.copy(symbols / font, output / "assets" / "fonts" / font)
    for logo in ("nestbox-logo-light.svg", "nestbox-logo-dark.svg"):
        shutil.copy(ROOT / "brand" / logo, output / "assets" / logo)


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
        described = ROOT / values["options"]
        made = {
            "version": version[1],
            "texts": texts,
            "options": option_rows(config, described.read_text("utf-8")),
        }
        for name, value in (values | made).items():
            page = page.replace("{{" + name + "}}", value)
        if left := re.findall(r"\{\{\w+\}\}|\[\[|\]\]", page):
            sys.exit(f"left in the page: {left}")
        (output / folder).mkdir(parents=True, exist_ok=True)
        (output / folder / "index.html").write_text(page, "utf-8")

    copy_assets(output)
    print(f"built {output}: {len(PAGES)} pages, version {version[1]}")


if __name__ == "__main__":
    main()
