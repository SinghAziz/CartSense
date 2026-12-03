"""One retained crop per exception.

Frames otherwise die in RAM. This is a deliberate, bounded exception to that rule
(patent F vs PRD 9): a 200x200 JPEG of the detected box, kept only while a person
may need to answer the question, and deleted 24 hours after resolution.
"""

import uuid
from pathlib import Path

import cv2
from django.conf import settings


def crop_jpeg(frame, bbox, size=200):
    """Cut the detected box out of the frame and encode a small JPEG."""
    if frame is None or bbox is None:
        return None
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = (int(round(value)) for value in bbox)
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(width, x2), min(height, y2)
    if x2 <= x1 or y2 <= y1:
        return None
    patch = cv2.resize(frame[y1:y2, x1:x2], (size, size))
    ok, encoded = cv2.imencode(".jpg", patch, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return encoded.tobytes() if ok else None


def save_crop(review, data):
    if not data:
        return
    root = Path(settings.CROPS_ROOT)
    root.mkdir(parents=True, exist_ok=True)
    name = f"exception-{review.pk}-{uuid.uuid4().hex[:8]}.jpg"
    (root / name).write_bytes(data)
    review.crop = name
    review.save(update_fields=["crop"])


def crop_file(review):
    return Path(settings.CROPS_ROOT) / review.crop if review.crop else None


def delete_crop(review):
    path = crop_file(review)
    if path and path.is_file():
        path.unlink()
    review.crop = ""
    review.save(update_fields=["crop"])
