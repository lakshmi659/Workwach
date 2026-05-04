"""
=============================================================================
WorkWatch: Employee Activity Monitoring System
File        : tracking/mouse_tracker.py
Description : Tracks mouse movements, clicks, and scroll events using the
              pynput library.  Activity data is periodically persisted to
              the SQLite database.  An idle-detection mechanism identifies
              periods of inactivity based on pixel displacement thresholds.
=============================================================================
"""

import math
import time
import threading
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pynput import mouse as pynput_mouse
from config import MOUSE_SAMPLE_INTERVAL, MOUSE_IDLE_THRESHOLD, INACTIVITY_TIMEOUT
from database.db_manager import log_mouse_event

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# MouseTracker
# ---------------------------------------------------------------------------
class MouseTracker:
    """
    Captures mouse activity in a dedicated background thread.

    Tracking strategy
    -----------------
    * A ``pynput.mouse.Listener`` runs on a daemon thread and fires
      callbacks for move, click, and scroll events.
    * A secondary *sampler* thread wakes every ``MOUSE_SAMPLE_INTERVAL``
      seconds, computes the Euclidean distance from the last recorded
      position, and writes one row to the database if any movement
      occurred.
    * Click and scroll events are written to the database immediately
      (they are rare and therefore not batched).
    * The ``idle_seconds`` property is exposed so the dashboard can
      display an inactivity warning.

    Parameters
    ----------
    user_id : int
        The authenticated user's primary key.
    session_id : int
        The current login session's primary key.
    """

    def __init__(self, user_id: int, session_id: int):
        self._user_id    = user_id
        self._session_id = session_id

        # Current and last-sampled mouse coordinates
        self._current_pos  = (0, 0)
        self._last_pos     = (0, 0)

        # Cumulative counters for this session
        self._total_distance_px = 0.0
        self._click_count       = 0
        self._scroll_count      = 0

        # Time of the last detected movement
        self._last_move_time = time.time()

        # Threading controls
        self._running = False
        self._lock    = threading.Lock()

        # pynput listener (created lazily in start())
        self._listener = None
        self._sampler_thread = None

    # ── Public API ───────────────────────────────────────────────────────
    def start(self) -> None:
        """Start the listener and the sampler thread."""
        if self._running:
            return
        self._running = True

        # Mouse-event listener
        self._listener = pynput_mouse.Listener(
            on_move    = self._on_move,
            on_click   = self._on_click,
            on_scroll  = self._on_scroll,
        )
        self._listener.daemon = True
        self._listener.start()

        # Periodic database-write thread
        self._sampler_thread = threading.Thread(
            target=self._sampler_loop, daemon=True, name="MouseSampler")
        self._sampler_thread.start()

        logger.info("MouseTracker started for user_id=%d", self._user_id)

    def stop(self) -> None:
        """Gracefully stop tracking."""
        self._running = False
        if self._listener:
            self._listener.stop()
        logger.info(
            "MouseTracker stopped.  Total distance=%.1f px, clicks=%d, scrolls=%d",
            self._total_distance_px, self._click_count, self._scroll_count)

    @property
    def idle_seconds(self) -> float:
        """Seconds since the last detected mouse movement."""
        return time.time() - self._last_move_time

    @property
    def is_idle(self) -> bool:
        """True when the user has not moved the mouse for INACTIVITY_TIMEOUT."""
        return self.idle_seconds >= INACTIVITY_TIMEOUT

    @property
    def summary(self) -> dict:
        """Return a snapshot of tracking statistics."""
        return {
            "total_distance_px": round(self._total_distance_px, 1),
            "click_count"       : self._click_count,
            "scroll_count"      : self._scroll_count,
            "idle_seconds"      : round(self.idle_seconds, 1),
        }

    # ── Callback handlers (called on pynput thread) ──────────────────────
    def _on_move(self, x: int, y: int) -> None:
        with self._lock:
            self._current_pos  = (x, y)
            self._last_move_time = time.time()

    def _on_click(self, x: int, y: int, button, pressed: bool) -> None:
        if pressed:
            with self._lock:
                self._click_count += 1
                event_type = (
                    "click_left"  if button == pynput_mouse.Button.left  else
                    "click_right" if button == pynput_mouse.Button.right else
                    "click_middle"
                )
            log_mouse_event(self._user_id, self._session_id,
                            x, y, event_type, delta=0.0)

    def _on_scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        with self._lock:
            self._scroll_count += 1
        log_mouse_event(self._user_id, self._session_id,
                        x, y, "scroll", delta=0.0)

    # ── Sampler loop (background thread) ────────────────────────────────
    def _sampler_loop(self) -> None:
        """
        Wakes every MOUSE_SAMPLE_INTERVAL seconds, computes displacement,
        and writes a 'move' record to the database when movement is detected.
        """
        while self._running:
            time.sleep(MOUSE_SAMPLE_INTERVAL)

            with self._lock:
                cur  = self._current_pos
                last = self._last_pos

            delta = math.hypot(cur[0] - last[0], cur[1] - last[1])

            if delta >= MOUSE_IDLE_THRESHOLD:
                self._total_distance_px += delta
                log_mouse_event(
                    self._user_id, self._session_id,
                    cur[0], cur[1], "move", delta=round(delta, 2))
                logger.debug("Mouse moved %.1f px → (%d, %d)", delta, *cur)

            with self._lock:
                self._last_pos = cur
