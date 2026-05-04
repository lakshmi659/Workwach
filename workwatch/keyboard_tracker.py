"""
=============================================================================
WorkWatch: Employee Activity Monitoring System
File        : tracking/keyboard_tracker.py
Description : Monitors keyboard activity using pynput.  Tracks keypress
              frequency, categorises keys, and computes a rolling
              keystrokes-per-minute (KPM) metric.
              Individual key characters are intentionally NOT recorded to
              preserve employee privacy; only the key category is stored.
=============================================================================
"""

import time
import threading
import collections
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pynput import keyboard as pynput_keyboard
from config import KPM_WINDOW_SECONDS
from database.db_manager import log_keyboard_event

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Key categorisation
# ---------------------------------------------------------------------------
def _categorise_key(key) -> str:
    """
    Map a pynput Key or KeyCode to a coarse category string.

    Categories
    ----------
    alphanumeric  – letters and digits
    special       – punctuation, space, backspace, enter, tab, delete
    modifier      – shift, ctrl, alt, cmd, etc.
    function      – F1–F12, insert, home, end, page up/down, arrows
    """
    try:
        # pynput.keyboard.Key is an enum; plain characters are KeyCode objects
        key_name = key.name.lower()

        modifier_keys = {
            "shift", "shift_l", "shift_r",
            "ctrl",  "ctrl_l",  "ctrl_r",
            "alt",   "alt_l",   "alt_r",  "alt_gr",
            "cmd",   "cmd_l",   "cmd_r",
            "caps_lock", "num_lock",
        }
        function_keys = {
            "f1","f2","f3","f4","f5","f6",
            "f7","f8","f9","f10","f11","f12",
            "insert","home","end","page_up","page_down",
            "up","down","left","right", "print_screen",
        }

        if key_name in modifier_keys:
            return "modifier"
        if key_name in function_keys:
            return "function"
        return "special"

    except AttributeError:
        # key is a KeyCode (printable character)
        try:
            ch = key.char
            if ch and (ch.isalpha() or ch.isdigit()):
                return "alphanumeric"
        except Exception:
            pass
        return "special"


# ---------------------------------------------------------------------------
# KeyboardTracker
# ---------------------------------------------------------------------------
class KeyboardTracker:
    """
    Captures keyboard events and derives activity metrics.

    Privacy notice
    --------------
    This tracker records **only the key category** (alphanumeric, special,
    modifier, function) and a boolean press/release flag.  The actual
    character value is never stored, logged, or transmitted, in accordance
    with employee privacy regulations.

    Metrics provided
    ----------------
    * ``kpm``         – rolling keystrokes per minute over the last
                        KPM_WINDOW_SECONDS seconds
    * ``total_presses`` – cumulative keypress count for the session
    * ``category_counts`` – per-category breakdown

    Parameters
    ----------
    user_id : int
    session_id : int
    """

    def __init__(self, user_id: int, session_id: int):
        self._user_id    = user_id
        self._session_id = session_id

        # Cumulative press count
        self._total_presses = 0

        # Per-category counts
        self._category_counts = collections.defaultdict(int)

        # Sliding-window timestamps for KPM calculation
        self._press_timestamps: collections.deque = collections.deque()

        # Time of last keypress (for idle detection)
        self._last_key_time = time.time()

        # Threading controls
        self._running  = False
        self._lock     = threading.Lock()
        self._listener = None

    # ── Public API ───────────────────────────────────────────────────────
    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._listener = pynput_keyboard.Listener(
            on_press   = self._on_press,
            on_release = self._on_release,
        )
        self._listener.daemon = True
        self._listener.start()
        logger.info("KeyboardTracker started for user_id=%d", self._user_id)

    def stop(self) -> None:
        self._running = False
        if self._listener:
            self._listener.stop()
        logger.info(
            "KeyboardTracker stopped.  Total presses=%d, KPM=%.1f",
            self._total_presses, self.kpm)

    @property
    def kpm(self) -> float:
        """
        Rolling keystrokes per minute calculated over the most recent
        KPM_WINDOW_SECONDS seconds.
        """
        now = time.time()
        cutoff = now - KPM_WINDOW_SECONDS
        with self._lock:
            # Drop stale entries
            while self._press_timestamps and self._press_timestamps[0] < cutoff:
                self._press_timestamps.popleft()
            count = len(self._press_timestamps)

        # KPM = keystrokes_in_window / (window_size_in_minutes)
        window_minutes = KPM_WINDOW_SECONDS / 60.0
        return round(count / window_minutes, 1)

    @property
    def idle_seconds(self) -> float:
        return time.time() - self._last_key_time

    @property
    def summary(self) -> dict:
        return {
            "total_presses"   : self._total_presses,
            "kpm"             : self.kpm,
            "category_counts" : dict(self._category_counts),
            "idle_seconds"    : round(self.idle_seconds, 1),
        }

    # ── Callbacks ────────────────────────────────────────────────────────
    def _on_press(self, key) -> None:
        category = _categorise_key(key)
        now = time.time()

        with self._lock:
            self._total_presses += 1
            self._category_counts[category] += 1
            self._press_timestamps.append(now)
            self._last_key_time = now

        log_keyboard_event(
            self._user_id, self._session_id,
            key_category=category, is_press=True)

    def _on_release(self, key) -> None:
        # We log releases for completeness but do not count them in KPM
        category = _categorise_key(key)
        log_keyboard_event(
            self._user_id, self._session_id,
            key_category=category, is_press=False)
