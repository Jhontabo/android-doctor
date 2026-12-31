"""Builds the website into _site. Only needs Python: python site/build.py

Each file in site/texts is one language. Texts missing from a language are
shown in English, so a translation can be sent in parts.
"""

import json
import re
import shutil
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "_site"
URL = "https://jhontabo.github.io/android-doctor/"
REPO = "https://github.com/Jhontabo/android-doctor"


def version() -> str:
    text = (ROOT / "src/android_doctor/__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "(.+?)"', text)[1]


def render(template: str, values: dict[str, str]) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda match: values[match[1]], template)


def build() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    template = (HERE / "template.html").read_text(encoding="utf-8")
    languages = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE / "texts").glob("*.json"))}
    folder = {code: "" if code == "en" else f"{code}/" for code in languages}
    for code, texts in languages.items():
        root = "" if code == "en" else "../"
        shots = code if (ROOT / "docs/screenshots" / code).is_dir() else "en"
        current = ' aria-current="page"'
        links = "".join(
            f'<a href="{root}{folder[other]}index.html" lang="{other}"{current if other == code else ""}>'
            f'<span class="long">{escape(languages[other]["language"])}</span>'
            f'<span class="short" aria-hidden="true">{other.upper()}</span></a>'
            for other in languages
        )
        alternates = "".join(
            f'<link rel="alternate" hreflang="{other}" href="{URL}{folder[other]}">' for other in languages
        )
        complete = {**languages["en"], **texts}
        values = {key: escape(text.replace("__VERSION__", version())) for key, text in complete.items()}
        values |= {
            "code": code, "root": root, "shots": f"{root}screenshots/{shots}", "links": links,
            "alternates": alternates, "canonical": URL + folder[code], "image": f"{URL}screenshots/{shots}/dark.png",
            "repo": REPO, "version": version(),
            "download": f"{REPO}/releases/download/v{version()}/AndroidDoctor.exe",
            "readme": f"{REPO}/blob/main/README.es.md" if code == "es" else f"{REPO}#readme",
            "translating": f"{REPO}/blob/main/docs/{'es/traducir' if code == 'es' else 'translating'}.md",
            "agents_guide": f"{REPO}/blob/main/docs/{'es/agentes' if code == 'es' else 'agents'}.md",
        }
        target = OUT / folder[code]
        target.mkdir(exist_ok=True)
        (target / "index.html").write_text(render(template, values), encoding="utf-8", newline="\n")
    for name in ("style.css", "bench.js", "icon.svg"):
        shutil.copy(HERE / name, OUT / name)
    shutil.copytree(ROOT / "docs/screenshots", OUT / "screenshots")


if __name__ == "__main__":
    build()
    print(f"Built in {OUT}")
