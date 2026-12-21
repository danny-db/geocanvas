"""The user guide in docs/ keeps up with the app: a page for every transformer, every setting the settings panel
shows named on that page, its screenshot present, every page in the site's navigation, and the functions page
generated from the current registry.

Run: .venv/bin/python -m pytest tests/backend
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app" / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from geocanvas.catalog import get_catalog  # noqa: E402

DOCS = ROOT / "docs"
MANIFEST = get_catalog().manifest()


def _nav_files() -> set[str]:
    """The pages named in mkdocs.yml's nav, read as text so the tests need no YAML library."""
    nav = (ROOT / "mkdocs.yml").read_text().split("\nnav:\n", 1)[1]
    return set(re.findall(r"^\s*- [^:\n]+: (\S+\.md)\s*$", nav, re.MULTILINE))


@pytest.mark.parametrize("t", MANIFEST.transformers, ids=lambda t: t.kind)
def test_every_transformer_has_a_page_with_its_settings_and_screenshot(t):
    page = DOCS / "transformers" / f"{t.kind}.md"
    assert page.exists(), f"no guide page for {t.kind}: add docs/transformers/{t.kind}.md"
    text = page.read_text()
    assert text.startswith(f"# {t.label}\n"), f"{page.name} should be titled {t.label!r}, as in the palette"
    for p in t.params:
        assert f"**{p.label}**" in text, f"{page.name} doesn't explain the setting {p.label!r}"
    assert f"../images/transformers/{t.kind}.webp" in text
    assert (DOCS / "images" / "transformers" / f"{t.kind}.webp").exists(), f"run scripts/docs_screenshots.mjs --only {t.kind}"


def test_every_page_is_in_the_navigation_and_every_image_exists():
    nav = _nav_files()
    pages = {str(p.relative_to(DOCS)) for p in DOCS.rglob("*.md")}
    assert pages - nav == set(), "pages missing from mkdocs.yml nav"
    assert nav - pages == set(), "mkdocs.yml nav names pages that don't exist"
    for page in DOCS.rglob("*.md"):
        for target in re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", page.read_text()):
            assert (page.parent / target).exists(), f"{page.relative_to(DOCS)} shows a missing image {target}"


def test_the_functions_page_is_current():
    import docs_functions
    assert (DOCS / "11-functions.md").read_text() == docs_functions.render(), "run scripts/docs_functions.py"
