from src.input.synthetic import StubDetector
from src.setup import load_config
from src.web_session import get_session_runtime, remove_previous_video


def test_web_sessions_keep_cart_state_private_and_runtime_stable_per_session():
    config = load_config()
    detector = StubDetector([])
    first_state = {}
    second_state = {}

    first_runtime = get_session_runtime(first_state, config, detector)
    second_runtime = get_session_runtime(second_state, config, detector)

    first_pipeline, _, first_cart = first_runtime
    second_pipeline, _, second_cart = second_runtime
    first_cart.manual_event("ADD", "SKU-1001", "first browser")

    assert first_pipeline.detector is second_pipeline.detector is detector
    assert first_pipeline is get_session_runtime(first_state, config, detector)[0]
    assert first_cart.items == {"SKU-1001": 1}
    assert second_cart.items == {}


def test_video_output_cleanup_removes_only_the_previous_video(tmp_path):
    old_video = tmp_path / "old.mp4"
    old_video.write_bytes(b"video")
    image_result = ("image", {})

    remove_previous_video(image_result)
    assert old_video.exists()

    remove_previous_video(("video", {"out_path": str(old_video)}))
    assert not old_video.exists()
