"""Turn hand landmarks into scroll and zoom amounts. No camera or OS code here."""

import math
from dataclasses import dataclass

# MediaPipe hand landmark numbers.
WRIST, THUMB_TIP = 0, 4
INDEX_MCP, INDEX_PIP, INDEX_TIP = 5, 6, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP = 9, 10, 12
RING_PIP, RING_TIP = 14, 16
PINKY_PIP, PINKY_TIP = 18, 20

PAUSE, SCROLL, ZOOM = "pause", "scroll", "zoom"

# Straight fingers measure about 1.35 and folded ones about 0.7.
EXTENDED = 1.15
# In a fist the index fingertip sits near the palm; in a pinch it reaches past it.
INDEX_REACH = 1.15
# A pose must hold for this many frames before it does anything.
FRAMES_TO_ENTER = 3
# Smallest scroll sent, in mouse wheel notches. Also hides hand tremor.
SCROLL_STEP = 0.25
# Notches per palm length of hand movement.
SCROLL_GAIN = 6.0
# Change in thumb-index gap, in palm lengths, that makes one zoom notch.
ZOOM_STEP = 0.15


def distance(a, b):
    return math.dist(a, b)


def classify(world):
    """Name the pose shown by 21 (x, y, z) world landmarks."""

    def extended(tip, pip):
        return distance(world[tip], world[WRIST]) > EXTENDED * distance(
            world[pip], world[WRIST]
        )

    if extended(RING_TIP, RING_PIP) or extended(PINKY_TIP, PINKY_PIP):
        return PAUSE
    if extended(MIDDLE_TIP, MIDDLE_PIP):
        return SCROLL if extended(INDEX_TIP, INDEX_PIP) else PAUSE
    reach = distance(world[INDEX_TIP], world[WRIST])
    if reach > INDEX_REACH * distance(world[INDEX_MCP], world[WRIST]):
        return ZOOM
    return PAUSE


class OneEuroFilter:
    """Smooths a slow signal heavily and a fast one lightly, to limit lag."""

    def __init__(self, min_cutoff=1.5, beta=3.0, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.value = None
        self.slope = 0.0
        self.time = 0.0

    def __call__(self, value, now):
        if self.value is None:
            self.value, self.time = value, now
            return value
        dt = max(now - self.time, 1e-3)
        self.time = now
        slope = (value - self.value) / dt
        self.slope += self._alpha(self.d_cutoff, dt) * (slope - self.slope)
        cutoff = self.min_cutoff + self.beta * abs(self.slope)
        self.value += self._alpha(cutoff, dt) * (value - self.value)
        return self.value

    @staticmethod
    def _alpha(cutoff, dt):
        return 1.0 / (1.0 + 1.0 / (2 * math.pi * cutoff * dt))


@dataclass
class Action:
    mode: str = PAUSE
    scroll: float = 0.0  # wheel notches, positive scrolls up
    zoom: int = 0  # wheel notches, positive zooms in


class GestureEngine:
    """Feed it one frame at a time; it returns what to do for that frame."""

    def __init__(self, scroll_speed=1.0, zoom_speed=1.0, invert=False):
        self.scroll_gain = SCROLL_GAIN * scroll_speed * (-1 if invert else 1)
        self.zoom_step = ZOOM_STEP / zoom_speed
        self.mode = PAUSE
        self.candidate, self.count = PAUSE, 0
        self._reset()

    def _reset(self):
        self.filter, self.last, self.pending = OneEuroFilter(), None, 0.0

    def update(self, image, world, now):
        """image: 21 (x, y) in frame heights; world: 21 (x, y, z) in metres.

        Pass None for both when no hand is visible.
        """
        pose = classify(world) if world else PAUSE
        self.count = self.count + 1 if pose == self.candidate else 1
        self.candidate = pose
        if pose != self.mode:
            # Stop at once, but start only when the new pose is steady.
            self.mode = pose if self.count >= FRAMES_TO_ENTER else PAUSE
            self._reset()
        if self.mode == SCROLL:
            return self._scroll(image, now)
        if self.mode == ZOOM:
            return self._zoom(world, now)
        return Action()

    def _moved(self, value, now):
        value = self.filter(value, now)
        moved = 0.0 if self.last is None else value - self.last
        self.last = value
        return moved

    def _scroll(self, image, now):
        # Knuckles, not fingertips: they stay put when the fingers fold.
        y = (image[INDEX_MCP][1] + image[MIDDLE_MCP][1]) / 2
        # Dividing by hand size makes speed the same near and far.
        palm = max(distance(image[WRIST], image[MIDDLE_MCP]), 0.05)
        # Image y grows downwards. Hand up drags the page up: scroll down.
        self.pending += self._moved(y, now) / palm * self.scroll_gain
        steps = int(self.pending / SCROLL_STEP)
        self.pending -= steps * SCROLL_STEP
        return Action(SCROLL, scroll=steps * SCROLL_STEP)

    def _zoom(self, world, now):
        palm = max(distance(world[WRIST], world[MIDDLE_MCP]), 1e-6)
        gap = distance(world[THUMB_TIP], world[INDEX_TIP]) / palm
        self.pending += self._moved(gap, now) / self.zoom_step
        steps = int(self.pending)
        self.pending -= steps
        return Action(ZOOM, zoom=steps)
