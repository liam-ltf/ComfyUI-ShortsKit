from nodes import video_path_from_input


def test_video_path_from_string_and_vhs_tuple():
    assert video_path_from_input("/tmp/out.mp4") == "/tmp/out.mp4"
    assert video_path_from_input((True, ["/tmp/a.png", "/tmp/final.mp4"])) == "/tmp/final.mp4"
    assert video_path_from_input({"filename": "/tmp/x.mov"}) == "/tmp/x.mov"
    assert video_path_from_input((False, "C:/videos/clip.mp4")) == "C:/videos/clip.mp4"
