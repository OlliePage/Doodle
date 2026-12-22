"""Finding and measuring faces with the detector built into macOS.

Doodle used to ask a text model where the face was and trusted the answer. On
21 December 2026 one of Aria's three stored close-ups turned out to show her
dress, cut off above the mouth. Apple's Vision framework measures the face
itself, its eyes and which way it is turned, on this Mac, in about a tenth of a
second, without the photograph leaving it. Elsewhere `find_faces` returns None,
and the text model is still asked.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from io import BytesIO

from PIL import Image

from .photos import upright_rgb

try:
    import objc
    import Vision
    from Foundation import NSData
except ImportError:  # pragma: no cover - any machine that is not a Mac.
    Vision = None

Point = tuple[float, float]

# Plenty to measure a face by, and far quicker to hand over than 48 megapixels.
_MEASURE_EDGE_PX = 2048


@dataclass(frozen=True)
class Face:
    """One face. Positions are fractions of the upright picture, measured from
    its top-left corner; the box runs from the eyebrows to the chin."""

    left: float
    top: float
    right: float
    bottom: float
    # Degrees. Yaw is positive when the face is turned towards the right-hand
    # side of the picture, pitch when it is tipped down.
    yaw: float = 0.0
    pitch: float = 0.0
    # Apple's own 0 to 1 judgement of how good a picture of a face this is.
    quality: float = 1.0
    # The eye nearer the left of the picture first.
    eyes: tuple[Point, Point] | None = None

    @property
    def box(self) -> tuple[float, float, float, float]:
        return (self.left, self.top, self.right, self.bottom)


def can_find_faces() -> bool:
    return Vision is not None


def _degrees(radians: object) -> float:
    return 0.0 if radians is None else math.degrees(float(radians))


def _centre(region, box) -> Point | None:
    if region is None or not region.pointCount():
        return None
    points = region.normalizedPoints()
    count = region.pointCount()
    x = sum(points[i].x for i in range(count)) / count
    y = sum(points[i].y for i in range(count)) / count
    return (
        box.origin.x + x * box.size.width,
        1 - (box.origin.y + y * box.size.height),
    )


def find_faces(photo: bytes | Image.Image) -> list[Face] | None:
    """Every face in a photograph, largest first, or None when this computer
    has no detector to ask. Raises ValueError for an unreadable photograph."""

    if Vision is None:
        return None
    image = upright_rgb(photo).copy()
    image.thumbnail((_MEASURE_EDGE_PX, _MEASURE_EDGE_PX))
    encoded = BytesIO()
    image.save(encoded, "JPEG", quality=95)
    payload = encoded.getvalue()

    with objc.autorelease_pool():
        handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(
            NSData.dataWithBytes_length_(payload, len(payload)), None
        )
        boxes = Vision.VNDetectFaceRectanglesRequest.alloc().init()
        done, _error = handler.performRequests_error_([boxes], None)
        if not done:
            return []
        found = list(boxes.results() or [])
        # Given the faces already found, so each answer is about the same face.
        features = Vision.VNDetectFaceLandmarksRequest.alloc().init()
        features.setInputFaceObservations_(found)
        quality = Vision.VNDetectFaceCaptureQualityRequest.alloc().init()
        quality.setInputFaceObservations_(found)
        if found:
            handler.performRequests_error_([features, quality], None)
        marks = {str(f.uuid()): f.landmarks() for f in features.results() or []}
        scores = {
            str(f.uuid()): f.faceCaptureQuality() for f in quality.results() or []
        }

        faces = []
        for seen in found:
            box = seen.boundingBox()
            known = marks.get(str(seen.uuid()))
            eyes = None
            if known is not None:
                pair = [
                    _centre(known.leftEye(), box),
                    _centre(known.rightEye(), box),
                ]
                if all(pair):
                    eyes = tuple(sorted(pair))
            score = scores.get(str(seen.uuid()))
            faces.append(
                Face(
                    left=box.origin.x,
                    top=1 - box.origin.y - box.size.height,
                    right=box.origin.x + box.size.width,
                    bottom=1 - box.origin.y,
                    yaw=_degrees(seen.yaw()),
                    pitch=_degrees(seen.pitch()),
                    quality=1.0 if score is None else float(score),
                    eyes=eyes,
                )
            )
    return sorted(
        faces, key=lambda f: (f.right - f.left) * (f.bottom - f.top), reverse=True
    )
