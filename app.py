"""CartSense Streamlit dashboard. Launch with ``python -m streamlit run app.py``."""

import os, tempfile, uuid, cv2, numpy as np, pandas as pd, streamlit as st
from src.detection.yolox_onnx import make_detector
from src.setup import load_config
from src.pricing.billing import compute_bill
from src.web_auth import auth_required, password_matches
from src.web_session import get_session_runtime, remove_previous_video

st.set_page_config(page_title="CartSense | Smart cart demo", layout="wide")
st.markdown(
    """
    <style>
    @media (max-width: 768px) {
        .block-container { padding: 1.25rem 1rem 2rem; }
        [data-testid="stHorizontalBlock"] {
            flex-direction: column;
            gap: 0.75rem;
        }
        [data-testid="stHorizontalBlock"] > [data-testid="column"] {
            width: 100% !important;
            flex: 1 1 100% !important;
            min-width: 0 !important;
        }
        [data-testid="stButton"] > button {
            width: 100%;
            min-height: 2.75rem;
        }
    }
    @media (max-width: 480px) {
        h1 { font-size: 1.75rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)
if auth_required(os.environ):
    access_password = os.environ.get("CARTSENSE_ACCESS_PASSWORD")
    if not access_password:
        st.error("Set CARTSENSE_ACCESS_PASSWORD to enable the optional access gate.")
        st.stop()
    if not st.session_state.get("authenticated"):
        with st.form("access_gate"):
            entered_password = st.text_input("Access password", type="password")
            submitted = st.form_submit_button("Unlock")
        if submitted:
            if password_matches(entered_password, access_password):
                st.session_state["authenticated"] = True
                st.rerun()
            st.error("Incorrect password.")
        st.stop()

st.title("CartSense")
st.caption("Smart-cart prototype · object detection, barcode lookup, and cart review")
st.warning(
    "Demo only: the detector recognizes generic COCO objects, not grocery SKUs. "
    "Prices are sample data; no payment is processed."
)


@st.cache_resource
def get_shared_runtime():
    config = load_config()
    return config, make_detector(config["detector"])


config, detector = get_shared_runtime()
pipeline, catalog, cart_session = get_session_runtime(
    st.session_state, config, detector
)
if "last" not in st.session_state:
    st.session_state.last = None
if "camera_reset_key" not in st.session_state:
    st.session_state.camera_reset_key = 0

with st.container(border=True):
    st.subheader("Input")
    upload_column, camera_column = st.columns(2)
    uploaded_file = upload_column.file_uploader(
        "Image or video", type=["jpg", "jpeg", "png", "mp4", "mov", "avi", "mkv"]
    )
    camera_snapshot = camera_column.camera_input(
        "Take a webcam snapshot",
        key=f"camera_snapshot_{st.session_state.camera_reset_key}",
    )
    st.caption(
        "On phones, upload a photo/video or use the camera. Camera access is controlled by your browser."
    )
    run_column, reset_column = st.columns(2)
    run_inference = run_column.button("Run inference", type="primary")
    if reset_column.button("Reset demo session"):
        remove_previous_video(st.session_state.last)
        cart_session.reset()
        st.session_state.last = None
        st.session_state.camera_reset_key += 1
        st.rerun()
    st.caption(
        f"Session {cart_session.session_id} | providers {pipeline.detector.providers} | previous sessions: {len(cart_session.history)}"
    )

if run_inference and (uploaded_file or camera_snapshot):
    previous_result = st.session_state.last
    with st.spinner("Processing..."):
        if camera_snapshot and not uploaded_file:
            image = cv2.imdecode(
                np.frombuffer(camera_snapshot.getvalue(), np.uint8), cv2.IMREAD_COLOR
            )
            st.session_state.last = ("image", pipeline.process_image(image))
        elif uploaded_file.type.startswith("image"):
            image = cv2.imdecode(
                np.frombuffer(uploaded_file.getvalue(), np.uint8), cv2.IMREAD_COLOR
            )
            st.session_state.last = ("image", pipeline.process_image(image))
        else:
            temporary_video_file = tempfile.NamedTemporaryFile(
                delete=False, suffix=os.path.splitext(uploaded_file.name)[1]
            )
            temporary_video_file.write(uploaded_file.getvalue())
            temporary_video_file.close()
            annotated_video_path = os.path.join(
                "outputs", f"annotated_ui_{uuid.uuid4().hex}.mp4"
            )
            os.makedirs("outputs", exist_ok=True)
            try:
                st.session_state.last = (
                    "video",
                    pipeline.process_video(
                        temporary_video_file.name, annotated_video_path
                    ),
                )
            finally:
                os.unlink(temporary_video_file.name)
    remove_previous_video(previous_result)

main_content_column, cart_column = st.columns([3, 2])
with main_content_column:
    st.subheader("Annotated output")
    if st.session_state.last:
        kind, result = st.session_state.last
        if kind == "image":
            st.image(cv2.cvtColor(result["annotated"], cv2.COLOR_BGR2RGB))
            st.caption(
                "Single image: identification only. Cart events need temporal evidence (video)."
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        dict(
                            label=detection.label,
                            det_conf=round(detection.confidence, 3),
                            status=identification.status,
                            sku=identification.sku_id,
                            reason=identification.reason,
                        )
                        for detection, identification in zip(
                            result["detections"], result["identifications"]
                        )
                    ]
                )
            )
            for barcode, identification in result["orphan_barcodes"]:
                st.write(
                    f"Barcode `{barcode.value}` ({barcode.symbology}) -> "
                    f"{identification.status} {identification.sku_id or ''} - "
                    f"{identification.reason}"
                )
            st.write(
                "Latency ms:",
                {
                    stage: round(milliseconds, 1)
                    for stage, milliseconds in result["latency_ms"].items()
                },
            )
        else:
            st.write(f"{result['frames']} frames processed.")
            if result["frames"] == 0:
                st.error("No readable frames were found in this video.")
            elif result["out_path"] and os.path.isfile(result["out_path"]):
                with open(result["out_path"], "rb") as annotated_video:
                    video_bytes = annotated_video.read()
                st.video(video_bytes)
                st.download_button(
                    "Download annotated video",
                    data=video_bytes,
                    file_name="cartsense-annotated.mp4",
                    mime="video/mp4",
                )
            else:
                st.error("The annotated video could not be created.")
            with st.expander("Per-instance inventory diagnostics"):
                st.json(result.get("inventory", {"status": "not available"}))
            total_latency = result["latency_ms"]["total"]
            if total_latency:
                st.write(
                    f"Per-frame latency ms: median {np.median(total_latency):.1f}, p95 {np.percentile(total_latency, 95):.1f} (this machine)"
                )
    else:
        st.info("Load an image/video and press Run inference.")
    st.subheader("Manual add (e.g. from a single image)")
    sku_column, event_type_column, reason_column = st.columns(3)
    selected_sku = sku_column.selectbox(
        "SKU",
        list(catalog.products),
        format_func=lambda sku_id: f"{sku_id} {catalog.get(sku_id).name}",
    )
    event_type = event_type_column.selectbox("Type", ["ADD", "REMOVE"])
    reason = reason_column.text_input("Reason", "operator confirmed visually")
    if st.button("Create manual event"):
        cart_session.manual_event(event_type, selected_sku, reason)
        st.rerun()
with cart_column:
    st.subheader("Digital cart")
    bill = compute_bill(cart_session, catalog)
    st.dataframe(
        pd.DataFrame(bill["lines"])
        if bill["lines"]
        else pd.DataFrame(columns=["sku_id", "name", "qty", "unit_cents", "line_cents"])
    )
    st.metric(
        "Subtotal" + (" (PROVISIONAL)" if bill["status"] == "PROVISIONAL" else ""),
        f"{bill['subtotal_cents'] / 100:.2f} {bill['currency']}",
    )
    for warning in bill["warnings"]:
        st.warning(warning)
    st.subheader("Needs review")
    for event in cart_session.pending():
        with st.expander(
            f"{event.event_id} {event.event_type} track={event.track_id} sku={event.sku_id}"
        ):
            st.write(event.evidence)
            selected_sku = st.selectbox(
                "SKU",
                list(catalog.products),
                key="s" + event.event_id,
                index=(
                    list(catalog.products).index(event.sku_id)
                    if event.sku_id in catalog.products
                    else 0
                ),
            )
            selected_event_type = st.selectbox(
                "Type",
                ["ADD", "REMOVE"],
                key="t" + event.event_id,
                index=1 if event.event_type == "REMOVE" else 0,
            )
            review_reason = st.text_input("Reason (required)", key="r" + event.event_id)
            confirm_column, reject_column = st.columns(2)
            if (
                confirm_column.button("Confirm / correct", key="c" + event.event_id)
                and review_reason
            ):
                cart_session.confirm(
                    event.event_id,
                    review_reason,
                    selected_sku,
                    selected_event_type,
                )
                st.rerun()
            if (
                reject_column.button("Reject", key="x" + event.event_id)
                and review_reason
            ):
                cart_session.reject(event.event_id, review_reason)
                st.rerun()

st.subheader("Events")
st.dataframe(
    pd.DataFrame(
        [
            {
                key: value
                for key, value in event.to_dict().items()
                if key not in ("state_history", "dedupe_key")
            }
            for event in cart_session.events.values()
        ]
    )
)
with st.expander("Audit log"):
    st.dataframe(pd.DataFrame(cart_session.audit))
