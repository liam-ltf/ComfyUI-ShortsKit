from shortskit.captions.nodes import (
    NODE_CLASS_MAPPINGS,
    NODE_DISPLAY_NAME_MAPPINGS,
    BurnASSSubtitles,
    BurnCaptions,
    WordsJsonToASS,
    video_path_from_input,
)


def test_video_path_from_string_and_vhs_tuple():
    assert video_path_from_input("/tmp/out.mp4") == "/tmp/out.mp4"
    assert video_path_from_input((True, ["/tmp/a.png", "/tmp/final.mp4"])) == "/tmp/final.mp4"
    assert video_path_from_input({"filename": "/tmp/x.mov"}) == "/tmp/x.mov"
    assert video_path_from_input((False, "C:/videos/clip.mp4")) == "C:/videos/clip.mp4"


def test_node_mappings_include_interactive_and_legacy():
    assert set(NODE_CLASS_MAPPINGS) == {
        "BurnCaptions",
        "ASSStylePreset",
        "WordsJsonToASS",
        "BurnASSSubtitles",
    }
    assert NODE_DISPLAY_NAME_MAPPINGS["BurnCaptions"] == "Burn Captions"
    assert NODE_DISPLAY_NAME_MAPPINGS["WordsJsonToASS"].endswith("(Legacy)")
    assert NODE_DISPLAY_NAME_MAPPINGS["BurnASSSubtitles"].endswith("(Legacy)")


def test_burn_captions_schema():
    types = BurnCaptions.INPUT_TYPES()
    assert "images" in types["required"]
    assert types["required"]["images"][0] == "IMAGE"
    assert "fps" in types["required"]
    assert "words_spec" in types["required"]
    assert "preset" in types["required"]
    assert types["required"]["preset"][1]["default"] == "Spotlight"
    optional = types["optional"]
    assert optional["audio"][0] == "AUDIO"
    assert optional["video"][0] == "VIDEO"
    assert optional["style"][0] == "ASS_STYLE"
    assert optional["words_json"][0] == "STRING"
    assert optional["words_json"][1].get("forceInput") is True
    assert "time_offset" in optional
    assert optional["ffmpeg_path"][1]["default"] == ""
    assert BurnCaptions.RETURN_TYPES == ("IMAGE", "AUDIO", "FLOAT", "VIDEO")
    assert BurnCaptions.RETURN_NAMES == ("images", "audio", "fps", "video")
    assert BurnCaptions.CATEGORY == "ShortsKit/Captions"


def test_legacy_nodes_keep_class_names_and_move_category():
    assert WordsJsonToASS.CATEGORY == "ShortsKit/Captions/legacy"
    assert BurnASSSubtitles.CATEGORY == "ShortsKit/Captions/legacy"
    types = WordsJsonToASS.INPUT_TYPES()
    assert "words_spec" in types["required"]
    assert "output_path" in types["required"]
    burn = BurnASSSubtitles.INPUT_TYPES()
    assert "ass_path" in burn["required"]
    assert burn["optional"]["ffmpeg_path"][1]["default"] == ""
