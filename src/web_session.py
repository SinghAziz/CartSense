"""Per-browser dashboard state while sharing the expensive detector."""

import os

from src.setup import build


def get_session_runtime(session_state, config, detector):
    runtime = session_state.get("_cartsense_runtime")
    if runtime is None:
        runtime = build(config, detector=detector)
        session_state["_cartsense_runtime"] = runtime
    return runtime


def remove_previous_video(result):
    if result and result[0] == "video":
        video_path = result[1].get("out_path")
        if video_path and os.path.isfile(video_path):
            os.unlink(video_path)
