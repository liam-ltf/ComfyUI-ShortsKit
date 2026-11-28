"""The pack entry point registers every node once, with stable keys and categories."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")

ROOT = Path(__file__).resolve().parents[1]

EXPECTED_KEYS = {
    "ShortsLoadSequence",
    "ShortsLoadWords",
    "ShortsFixWords",
    "BurnCaptions",
    "ASSStylePreset",
    "WordsJsonToASS",
    "BurnASSSubtitles",
    "ShortsAnimatedZoom",
    "ShortsAnimatedIcons",
    "ShortsAnimatedCounter",
    "ShortsKineticText",
    "ShortsCostBar",
    "ShortsStoryCard",
    "ShortsAlertCard",
    "ShortsCardFromImage",
    "ShortsRunTimer",
    "ShortsInvoiceCard",
    "ShortsBeforeAfterCard",
    "ShortsChecklistCard",
    "ShortsSeriesProgress",
    "ShortsTeamChat",
}


@pytest.fixture(scope="module")
def pack():
    """Import the repository root the way ComfyUI does: as a package from its __init__.py."""
    name = "shortskit_pack_under_test"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        for key in [k for k in sys.modules if k == name or k.startswith(name + ".")]:
            del sys.modules[key]


def test_all_nodes_registered_with_unchanged_keys(pack):
    assert set(pack.NODE_CLASS_MAPPINGS) == EXPECTED_KEYS
    assert set(pack.NODE_DISPLAY_NAME_MAPPINGS) <= EXPECTED_KEYS
    assert pack.WEB_DIRECTORY == "./web"


def test_categories(pack):
    cats = {key: cls.CATEGORY for key, cls in pack.NODE_CLASS_MAPPINGS.items()}
    assert cats["BurnCaptions"] == "ShortsKit/Captions"
    assert cats["ASSStylePreset"] == "ShortsKit/Captions"
    assert cats["WordsJsonToASS"] == "ShortsKit/Captions/legacy"
    for key in ("ShortsAnimatedZoom", "ShortsAnimatedIcons", "ShortsAnimatedCounter", "ShortsKineticText", "ShortsCostBar"):
        assert cats[key] == "ShortsKit/Motion"
    for key in ("ShortsLoadSequence", "ShortsLoadWords", "ShortsFixWords"):
        assert cats[key] == "ShortsKit/IO"
    for key in ("ShortsStoryCard", "ShortsAlertCard", "ShortsCardFromImage", "ShortsRunTimer", "ShortsInvoiceCard",
                "ShortsBeforeAfterCard", "ShortsChecklistCard", "ShortsSeriesProgress", "ShortsTeamChat"):
        assert cats[key] == "ShortsKit/Cards"


def test_bundled_fonts_exist():
    from shortskit.common.fonts import BUNDLED_FONTS, FONT_DIR

    for file_name in BUNDLED_FONTS.values():
        assert (FONT_DIR / file_name).is_file(), file_name
    for licence in ("OFL-archivoblack.txt", "OFL-montserrat.txt", "OFL-poppins.txt"):
        assert (FONT_DIR / licence).is_file(), licence


def test_example_workflows_are_valid_json_and_use_known_nodes(pack):
    for path in sorted((ROOT / "examples").glob("*_workflow.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data.get("nodes"), path.name
        for node in data["nodes"]:
            kind = node.get("type")
            if kind in EXPECTED_KEYS:
                assert kind in pack.NODE_CLASS_MAPPINGS


def test_font_route_blocks_traversal():
    from shortskit.captions.routes import font_path

    assert font_path("ArchivoBlack-Regular.ttf") is not None
    assert font_path("../__init__.py") is None
    assert font_path("Poppins-ExtraBold.ttf") is None
