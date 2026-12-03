"""Per-session perception: tracker, item inventory and event engine.

The detector is stateless and shared; the state a cart decision depends on
(tracker ids, track history, event engine) is built per session from that
store's active catalogue. Two open sessions therefore cannot share state.

shortcut: the runner registry lives in this process, so sessions are pinned to
one web worker. Two workers would split the registry; see ADR-0005.
"""

import threading
import time

from catalogue.models import Product
from ml.barcode.decoder import make_decoder
from ml.cart.inventory import CartInventory
from ml.detection.yolox_onnx import make_detector
from ml.events.engine import EventEngine, TrackObs
from ml.identification.identifier import Identifier
from ml.pipeline import associate
from ml.pricing.catalog import Catalog
from ml.pricing.catalog import Product as CatalogProduct
from ml.setup import load_config
from ml.tracking.tracker import ByteTrackTracker

_detector = None
_detector_lock = threading.Lock()


def get_detector():
    """Load the ONNX detector once; sessions share it because it holds no state."""
    global _detector
    with _detector_lock:
        if _detector is None:
            _detector = make_detector(load_config()["detector"])
        return _detector


def catalog_for(store):
    """The store's active catalogue in the shape the ML identifier expects."""
    products = Product.objects.filter(store=store, active=True).prefetch_related(
        "barcodes", "detector_classes"
    )
    return Catalog(
        products=[
            CatalogProduct(
                sku_id=product.sku_code,
                name=product.name,
                # Paise and cents are both 1/100 of the currency unit; the ML
                # catalogue names the field "cents" because it predates INR.
                price_cents=product.price_paise,
                category=product.category,
                barcodes=[barcode.barcode for barcode in product.barcodes.all()],
                detector_classes=[
                    detector_class.label
                    for detector_class in product.detector_classes.all()
                ],
            )
            for product in products
        ],
        meta={"currency": store.currency},
    )


class FrameResult:
    def __init__(self, events, frame, bboxes):
        self.events = events
        self.frame = frame
        self.bboxes = bboxes


class SessionRunner:
    """Frame-by-frame perception for one shopping session."""

    def __init__(self, session, config, detector, decoder=None):
        self.session = session
        self.config = config
        self.detector = detector
        self.decoder = decoder or make_decoder(
            config["barcode"].get("backend", "zxing")
            if config["barcode"]["enabled"]
            else "none"
        )
        self.catalog = catalog_for(session.store)
        self.ignored_classes = set(config.get("ignore_classes", []))
        tracker_config = config.get("tracker", {})
        self.tracker = ByteTrackTracker(tracker_config.get("frame_rate", 30))
        self.inventory = CartInventory(
            tracker_config.get("confirm_hits", 3),
            tracker_config.get("removal_misses", 15),
        )
        self.identifier = Identifier(
            self.catalog,
            config["catalog"]["allow_class_only_sku"],
            config["catalog"]["conflict_on_class_mismatch"],
            learned_rules=None,
            ignored_classes=self.ignored_classes,
        )
        self.engine = EventEngine(self.identifier, session.session_id, config["events"])
        self.frame_index = 0
        self.started = time.monotonic()
        self.lock = threading.Lock()

    def process(self, frame):
        """One uploaded frame in, cart events out. Caller applies them to the cart."""
        with self.lock:
            self.frame_index += 1
            media_time = time.monotonic() - self.started
            frame_size = (frame.shape[1], frame.shape[0])
            detections = [
                detection
                for detection in self.detector.detect(frame)
                if detection.label not in self.ignored_classes
            ]
            tracked = self.tracker.update(detections)
            self.inventory.update(tracked, now=media_time)
            barcodes_by_detection, _orphans = associate(
                tracked, self.decoder.decode(frame)
            )
            observations = [
                TrackObs(d.track_id, d.bbox, d.label, d.confidence, barcodes)
                for d, barcodes in zip(tracked, barcodes_by_detection)
            ]
            events = self.engine.update(
                self.frame_index, media_time, frame_size, observations
            )
            for detection, barcodes in zip(tracked, barcodes_by_detection):
                self.inventory.set_identity(
                    detection.track_id,
                    self.identifier.identify(
                        detection.label, detection.confidence, barcodes
                    ),
                    verified_at=media_time,
                )
            bboxes = {detection.track_id: detection.bbox for detection in tracked}
            return FrameResult(events=events, frame=frame, bboxes=bboxes)


class RunnerRegistry:
    def __init__(self):
        self._runners = {}
        # One lock per session id, shared by frame writes and close. Kept after
        # eviction so a request that overlapped the close uses the same lock.
        self._locks = {}
        self._lock = threading.Lock()

    def session_lock(self, session_id):
        """The write lock for one session's cart and close."""
        with self._lock:
            return self._locks.setdefault(session_id, threading.Lock())

    def get(self, session):
        with self._lock:
            runner = self._runners.get(session.session_id)
            if runner is None:
                runner = build_runner(session)
                self._runners[session.session_id] = runner
            return runner

    def evict(self, session_id):
        with self._lock:
            self._runners.pop(session_id, None)

    def clear(self):
        with self._lock:
            self._runners.clear()
            self._locks.clear()


def build_runner(session):
    return SessionRunner(session, load_config(), get_detector())


registry = RunnerRegistry()
