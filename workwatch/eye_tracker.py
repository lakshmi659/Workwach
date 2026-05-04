"""
=============================================================================
WorkWatch: Employee Activity Monitoring System
File        : tracking/eye_tracker.py
Description : Performs real-time iris and eye movement detection using the
              device webcam.  Utilises MediaPipe FaceMesh to locate 468 3-D
              facial landmarks from which eye landmarks are extracted.

              Eye Aspect Ratio (EAR) is computed per the method of
              Soukupová & Čech (2016) to detect blinks.  The iris centre
              is estimated from the four iris-ring landmarks provided by
              the MediaPipe FaceMesh model.

              All frame-level measurements are written to the database
              at a configurable rate.

Key Concepts
------------
Eye Aspect Ratio (EAR):
    EAR = (||p2-p6|| + ||p3-p5||) / (2 * ||p1-p4||)

    where p1..p6 are the six eye-contour landmarks ordered as:
        p1 = outer corner, p2 = upper-outer, p3 = upper-inner,
        p4 = inner corner, p5 = lower-inner, p6 = lower-outer

    When the eye is open   → EAR ≈ 0.25–0.35
    When the eye is closed → EAR < 0.22  (EAR_BLINK_THRESHOLD)
=============================================================================
"""

import time
import threading
import logging
import os
import sys
import math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import cv2
import mediapipe as mp
import numpy as np

from config import (
    CAMERA_INDEX, CAMERA_FPS,
    EAR_BLINK_THRESHOLD, EAR_CONSEC_FRAMES,
)
from database.db_manager import log_eye_event

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# MediaPipe landmark indices for left and right eyes
# ---------------------------------------------------------------------------
# Each eye uses 6 EAR landmarks (outer→inner, upper, lower contour)
LEFT_EYE_EAR_IDX  = [33, 160, 158, 133, 153, 144]
RIGHT_EYE_EAR_IDX = [362, 385, 387, 263, 373, 380]

# Iris centre approximation landmarks (MediaPipe FaceMesh includes 10
# iris landmarks per eye starting at index 468)
LEFT_IRIS_IDX  = [468, 469, 470, 471]   # left iris ring
RIGHT_IRIS_IDX = [473, 474, 475, 476]   # right iris ring


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------
def _euclidean(p1, p2) -> float:
    """Euclidean distance between two (x, y) points."""
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def _eye_aspect_ratio(landmarks, indices: list, img_w: int, img_h: int) -> float:
    """
    Compute the Eye Aspect Ratio for a set of six landmark indices.

    Parameters
    ----------
    landmarks : mediapipe NormalizedLandmarkList
    indices   : list of 6 ints  [outer, upper-outer, upper-inner,
                                  inner, lower-inner, lower-outer]
    img_w, img_h : frame dimensions for de-normalisation
    """
    def pt(idx):
        lm = landmarks[idx]
        return (lm.x * img_w, lm.y * img_h)

    p1, p2, p3, p4, p5, p6 = (pt(i) for i in indices)

    # Vertical eye distances
    v1 = _euclidean(p2, p6)
    v2 = _euclidean(p3, p5)
    # Horizontal eye distance
    h  = _euclidean(p1, p4)

    ear = (v1 + v2) / (2.0 * h) if h > 0 else 0.0
    return round(ear, 4)


def _iris_centre(landmarks, indices: list, img_w: int, img_h: int):
    """
    Compute the pixel centroid of the four iris-ring landmarks.
    Returns (x, y) in pixel coordinates.
    """
    xs = [landmarks[i].x * img_w for i in indices]
    ys = [landmarks[i].y * img_h for i in indices]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


# ---------------------------------------------------------------------------
# EyeTracker
# ---------------------------------------------------------------------------
class EyeTracker:
    """
    Webcam-based eye and iris movement tracker.

    The tracker runs a background thread that:
    1. Captures frames from the webcam at ``CAMERA_FPS``.
    2. Passes each frame through MediaPipe FaceMesh (with irises enabled).
    3. Computes per-frame EAR and iris position.
    4. Detects blinks using a consecutive-frame counter.
    5. Persists measurements to the database.

    Parameters
    ----------
    user_id    : int
    session_id : int
    show_feed  : bool  – open a cv2 preview window (useful for testing)
    """

    def __init__(self, user_id: int, session_id: int, show_feed: bool = False):
        self._user_id    = user_id
        self._session_id = session_id
        self._show_feed  = show_feed

        # MediaPipe FaceMesh with iris landmarks
        self._mp_face_mesh = mp.solutions.face_mesh
        self._face_mesh    = self._mp_face_mesh.FaceMesh(
            max_num_faces       = 1,
            refine_landmarks    = True,   # enables iris landmarks 468–477
            min_detection_confidence = 0.5,
            min_tracking_confidence  = 0.5,
        )

        # Blink detection state
        self._blink_counter = 0          # consecutive below-threshold frames
        self._total_blinks  = 0
        self._last_blink_ts = time.time()

        # Latest measurements (read by DizzinessDetector)
        self._latest_left_ear  = 0.0
        self._latest_right_ear = 0.0
        self._latest_iris_pos  = (0.5, 0.5)  # normalised 0..1

        # Thread control
        self._running = False
        self._lock    = threading.Lock()
        self._thread  = None

    # ── Public API ───────────────────────────────────────────────────────
    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread  = threading.Thread(
            target=self._capture_loop, daemon=True, name="EyeTracker")
        self._thread.start()
        logger.info("EyeTracker started for user_id=%d", self._user_id)

    def stop(self) -> None:
        self._running = False
        logger.info("EyeTracker stopped.  Total blinks=%d", self._total_blinks)

    @property
    def latest_ear(self) -> float:
        """Average EAR of both eyes from the most recent frame."""
        with self._lock:
            return (self._latest_left_ear + self._latest_right_ear) / 2.0

    @property
    def latest_iris_pos(self) -> tuple:
        """Latest normalised (x, y) gaze estimate."""
        with self._lock:
            return self._latest_iris_pos

    @property
    def total_blinks(self) -> int:
        return self._total_blinks

    @property
    def seconds_since_blink(self) -> float:
        return time.time() - self._last_blink_ts

    @property
    def summary(self) -> dict:
        return {
            "total_blinks"       : self._total_blinks,
            "seconds_since_blink": round(self.seconds_since_blink, 1),
            "avg_ear"            : round(self.latest_ear, 4),
            "iris_pos"           : self.latest_iris_pos,
        }

    # ── Main capture loop ────────────────────────────────────────────────
    def _capture_loop(self) -> None:
        cap = cv2.VideoCapture(CAMERA_INDEX)
        if not cap.isOpened():
            logger.error("Cannot open camera index %d", CAMERA_INDEX)
            self._running = False
            return

        frame_interval = 1.0 / CAMERA_FPS

        while self._running:
            t0 = time.time()
            ret, frame = cap.read()
            if not ret:
                logger.warning("Camera read failed; retrying…")
                time.sleep(0.5)
                continue

            h, w = frame.shape[:2]
            # MediaPipe expects RGB
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self._face_mesh.process(rgb)

            left_ear  = 0.0
            right_ear = 0.0
            iris_x, iris_y = 0.5, 0.5
            blink_detected = False

            if results.multi_face_landmarks:
                lms = results.multi_face_landmarks[0].landmark

                # ── EAR ──────────────────────────────────────────────────
                left_ear  = _eye_aspect_ratio(lms, LEFT_EYE_EAR_IDX,  w, h)
                right_ear = _eye_aspect_ratio(lms, RIGHT_EYE_EAR_IDX, w, h)
                avg_ear   = (left_ear + right_ear) / 2.0

                # ── Blink detection ───────────────────────────────────────
                if avg_ear < EAR_BLINK_THRESHOLD:
                    self._blink_counter += 1
                else:
                    if self._blink_counter >= EAR_CONSEC_FRAMES:
                        blink_detected = True
                        self._total_blinks += 1
                        self._last_blink_ts = time.time()
                        logger.debug("Blink #%d detected", self._total_blinks)
                    self._blink_counter = 0

                # ── Iris position ─────────────────────────────────────────
                try:
                    lc  = _iris_centre(lms, LEFT_IRIS_IDX,  w, h)
                    rc  = _iris_centre(lms, RIGHT_IRIS_IDX, w, h)
                    # Average both iris centres and normalise to [0, 1]
                    iris_x = ((lc[0] + rc[0]) / 2.0) / w
                    iris_y = ((lc[1] + rc[1]) / 2.0) / h
                except Exception:
                    pass   # silently skip if iris landmarks unavailable

                # ── Optional debug overlay ────────────────────────────────
                if self._show_feed:
                    self._draw_overlay(frame, lms, left_ear, right_ear,
                                       avg_ear, w, h)

            with self._lock:
                self._latest_left_ear  = left_ear
                self._latest_right_ear = right_ear
                self._latest_iris_pos  = (round(iris_x, 4), round(iris_y, 4))

            # Write to DB (every frame at CAMERA_FPS rate)
            log_eye_event(
                self._user_id, self._session_id,
                left_ear, right_ear, blink_detected,
                iris_x, iris_y)

            if self._show_feed:
                cv2.imshow("WorkWatch – Eye Tracker", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

            # Throttle to target FPS
            elapsed = time.time() - t0
            sleep_t = frame_interval - elapsed
            if sleep_t > 0:
                time.sleep(sleep_t)

        cap.release()
        if self._show_feed:
            cv2.destroyAllWindows()

    # ── Debug overlay ─────────────────────────────────────────────────────
    def _draw_overlay(self, frame, landmarks, l_ear, r_ear, avg, w, h):
        """Draw EAR values and landmark dots on the preview frame."""
        # Eye contour points
        for idx in LEFT_EYE_EAR_IDX + RIGHT_EYE_EAR_IDX:
            lm = landmarks[idx]
            cv2.circle(frame,
                       (int(lm.x * w), int(lm.y * h)),
                       2, (0, 255, 0), -1)
        # Iris centres
        for idx in LEFT_IRIS_IDX + RIGHT_IRIS_IDX:
            lm = landmarks[idx]
            cv2.circle(frame,
                       (int(lm.x * w), int(lm.y * h)),
                       2, (255, 165, 0), -1)

        cv2.putText(frame,
                    f"EAR L:{l_ear:.3f}  R:{r_ear:.3f}  Avg:{avg:.3f}",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (0, 255, 255), 2)
        cv2.putText(frame,
                    f"Blinks: {self._total_blinks}",
                    (10, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (0, 200, 255), 2)
