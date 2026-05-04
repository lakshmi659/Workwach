"""
=============================================================================
WorkWatch: Employee Activity Monitoring System
File        : tracking/dizziness_detector.py
Description : Analyses the real-time output of the EyeTracker to infer
              employee fatigue and dizziness using three complementary
              indicators:

              1. PERCLOS (PERcentage CLOSure) – the fraction of time that
                 the eyes are significantly closed over a rolling 60-second
                 window.  A PERCLOS value > 0.80 is the clinically accepted
                 threshold for drowsiness (Wierwille & Ellsworth, 1994).

              2. Head Tilt – the roll angle of the face estimated from the
                 nose-tip and chin landmarks.  A persistent tilt > 20°
                 indicates head drooping associated with micro-sleep episodes.

              3. Prolonged Staring – if the employee has not blinked for
                 more than STARE_DURATION_THRESHOLD seconds the eyes may
                 be glazed over, which is another indicator of fatigue.

              Alerts are logged to the database and surfaced to the
              dashboard in real time.
=============================================================================
"""

import time
import math
import threading
import logging
import collections
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import cv2
import mediapipe as mp
import numpy as np

from config import (
    CAMERA_INDEX, CAMERA_FPS,
    PERCLOS_THRESHOLD, PERCLOS_WINDOW_SECONDS,
    HEAD_TILT_ANGLE_THRESHOLD, STARE_DURATION_THRESHOLD,
    EAR_BLINK_THRESHOLD,
)
from database.db_manager import log_dizziness_alert
from tracking.eye_tracker import EyeTracker

logger = logging.getLogger(__name__)

# MediaPipe landmark indices for head-pose estimation
# We use nose tip (1) and chin (152) to compute face-roll angle
NOSE_TIP_IDX = 1
CHIN_IDX     = 152


# ---------------------------------------------------------------------------
# DizzinessDetector
# ---------------------------------------------------------------------------
class DizzinessDetector:
    """
    Computes fatigue / dizziness indicators from EyeTracker data.

    Architecture
    ------------
    DizzinessDetector wraps an EyeTracker instance and additionally runs
    its own MediaPipe FaceMesh processing in a dedicated thread to access
    head-pose landmarks.  The two threads share the same VideoCapture
    device; however, since OpenCV is not thread-safe for capture, the
    DizzinessDetector captures its own frames independently.

    Alternatively, when ``eye_tracker`` is supplied, its EAR readings are
    consumed directly and this class handles only head-pose and PERCLOS
    bookkeeping.

    Parameters
    ----------
    user_id     : int
    session_id  : int
    eye_tracker : EyeTracker  – already-running tracker to pull EAR from
    alert_callback : callable(alert_type, severity, msg) – optional UI hook
    """

    def __init__(self, user_id: int, session_id: int,
                 eye_tracker: EyeTracker,
                 alert_callback=None):
        self._user_id        = user_id
        self._session_id     = session_id
        self._eye_tracker    = eye_tracker
        self._alert_callback = alert_callback

        # PERCLOS rolling window: store (timestamp, is_closed) pairs
        self._perclos_window: collections.deque = collections.deque()
        self._perclos_value  = 0.0

        # Head tilt state
        self._current_tilt   = 0.0          # degrees
        self._tilt_start_ts  = None         # when the tilt began
        self._tilt_alerted   = False

        # Alert cooldown – avoid spamming the same alert repeatedly
        self._alert_cooldowns: dict = {}     # alert_type → last_alert_time
        self._COOLDOWN_SECONDS = 30.0

        # MediaPipe for head-pose (separate instance)
        self._mp_face_mesh   = mp.solutions.face_mesh
        self._face_mesh_hp   = self._mp_face_mesh.FaceMesh(
            max_num_faces=1, refine_landmarks=False,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5)

        self._running = False
        self._thread  = None

    # ── Public API ───────────────────────────────────────────────────────
    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread  = threading.Thread(
            target=self._analysis_loop, daemon=True, name="DizzinessDetector")
        self._thread.start()
        logger.info("DizzinessDetector started for user_id=%d", self._user_id)

    def stop(self) -> None:
        self._running = False
        logger.info("DizzinessDetector stopped.")

    @property
    def perclos(self) -> float:
        """Current PERCLOS value in range [0.0, 1.0]."""
        return round(self._perclos_value, 3)

    @property
    def head_tilt_degrees(self) -> float:
        return round(self._current_tilt, 1)

    # ── Main analysis loop ───────────────────────────────────────────────
    def _analysis_loop(self) -> None:
        cap = cv2.VideoCapture(CAMERA_INDEX)
        if not cap.isOpened():
            logger.error("DizzinessDetector cannot open camera.")
            return

        interval = 1.0 / CAMERA_FPS

        while self._running:
            t0 = time.time()
            ret, frame = cap.read()
            if not ret:
                time.sleep(0.5)
                continue

            h, w = frame.shape[:2]
            rgb  = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self._face_mesh_hp.process(rgb)

            # ── 1. PERCLOS update ─────────────────────────────────────
            ear = self._eye_tracker.latest_ear
            now = time.time()

            is_closed = int(ear < EAR_BLINK_THRESHOLD)
            self._perclos_window.append((now, is_closed))

            # Prune entries older than the rolling window
            cutoff = now - PERCLOS_WINDOW_SECONDS
            while self._perclos_window and self._perclos_window[0][0] < cutoff:
                self._perclos_window.popleft()

            if self._perclos_window:
                closed_frames = sum(v for _, v in self._perclos_window)
                self._perclos_value = closed_frames / len(self._perclos_window)

            self._check_perclos()

            # ── 2. Head-tilt analysis ─────────────────────────────────
            if results.multi_face_landmarks:
                lms = results.multi_face_landmarks[0].landmark
                tilt = self._compute_head_roll(lms, w, h)
                self._current_tilt = tilt
                self._check_head_tilt(tilt)

            # ── 3. Prolonged staring ──────────────────────────────────
            self._check_stare()

            elapsed = time.time() - t0
            sleep_t = interval - elapsed
            if sleep_t > 0:
                time.sleep(sleep_t)

        cap.release()

    # ── Indicator checks ─────────────────────────────────────────────────
    def _check_perclos(self) -> None:
        """Fire a PERCLOS alert when drowsiness threshold is exceeded."""
        if self._perclos_value >= PERCLOS_THRESHOLD:
            severity = "HIGH" if self._perclos_value >= 0.90 else "MEDIUM"
            details  = (f"PERCLOS={self._perclos_value:.2%} over last "
                        f"{PERCLOS_WINDOW_SECONDS}s")
            self._fire_alert("PERCLOS", severity, details)

    def _check_head_tilt(self, tilt: float) -> None:
        """Fire a HEAD_TILT alert when roll exceeds the configured threshold."""
        if abs(tilt) >= HEAD_TILT_ANGLE_THRESHOLD:
            severity = "HIGH" if abs(tilt) >= HEAD_TILT_ANGLE_THRESHOLD * 1.5 else "MEDIUM"
            details  = f"Head roll = {tilt:.1f}°"
            self._fire_alert("HEAD_TILT", severity, details)

    def _check_stare(self) -> None:
        """Fire a STARE alert when no blink detected for too long."""
        since = self._eye_tracker.seconds_since_blink
        if since >= STARE_DURATION_THRESHOLD:
            details  = f"No blink for {since:.1f}s"
            severity = "LOW" if since < STARE_DURATION_THRESHOLD * 2 else "MEDIUM"
            self._fire_alert("STARE", severity, details)

    # ── Geometry – head roll angle ────────────────────────────────────────
    @staticmethod
    def _compute_head_roll(landmarks, img_w: int, img_h: int) -> float:
        """
        Estimate face roll (tilt) angle in degrees using the nose-tip and
        chin landmarks.

        A zero angle means the face is perfectly upright.  Positive values
        indicate a rightward tilt; negative values a leftward tilt.
        """
        def lm_pt(idx):
            lm = landmarks[idx]
            return np.array([lm.x * img_w, lm.y * img_h])

        nose = lm_pt(NOSE_TIP_IDX)
        chin = lm_pt(CHIN_IDX)

        # Vector from chin to nose
        dy = nose[1] - chin[1]
        dx = nose[0] - chin[0]

        # Angle relative to the vertical axis (degrees)
        angle = math.degrees(math.atan2(dx, -dy))
        return angle

    # ── Alert dispatcher ─────────────────────────────────────────────────
    def _fire_alert(self, alert_type: str, severity: str, details: str) -> None:
        """
        Log an alert to the database and invoke the UI callback.
        Respects per-type cooldown to avoid flooding.
        """
        now = time.time()
        last = self._alert_cooldowns.get(alert_type, 0)
        if now - last < self._COOLDOWN_SECONDS:
            return   # still in cooldown

        self._alert_cooldowns[alert_type] = now
        log_dizziness_alert(
            self._user_id, self._session_id,
            alert_type, severity, details)
        logger.warning("Dizziness alert [%s/%s]: %s", alert_type, severity, details)

        if self._alert_callback:
            try:
                self._alert_callback(alert_type, severity, details)
            except Exception as exc:
                logger.error("Alert callback raised: %s", exc)
