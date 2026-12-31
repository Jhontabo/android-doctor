"""The website builds in every language, with no missing or leftover texts."""

import importlib.util
import json
import re
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"


def test_site_builds(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("site_build", SITE / "build.py")
    site = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(site)
    monkeypatch.setattr(site, "OUT", tmp_path / "out")
    site.build()

    texts = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (SITE / "texts").glob("*.json")}
    used = set(re.findall(r"\{\{(\w+)\}\}", (SITE / "template.html").read_text(encoding="utf-8"))) | {"language"}
    assert set(texts["en"]) <= used, "texts the page no longer uses"
    assert set(texts["es"]) == set(texts["en"])
    for code, language in texts.items():
        assert set(language) <= set(texts["en"]), code
        folder = site.OUT if code == "en" else site.OUT / code
        page = (folder / "index.html").read_text(encoding="utf-8")
        assert "{{" not in page and "__VERSION__" not in page
        for link in re.findall(r'(?:href|src)="([^"#:]+)"', page):
            assert (folder / link).exists(), f"{code}: {link}"
