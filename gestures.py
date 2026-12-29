"""Turn hand landmarks into scroll, zoom and page turns. No camera or OS code here."""

import math
from dataclasses import dataclass

# MediaPipe hand landmark numbers.
WRIST, THUMB_TIP = 0, 4
INDEX_MCP, INDEX_PIP, INDEX_TIP = 5, 6, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP = 9, 10, 12
RING_PIP, RING_TIP = 14, 16
PINKY_PIP, PINKY_TIP = 18, 20

PAUSE, SCROLL, ZOOM, PAGE = "pause", "scroll", "zoom", "page"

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
# Zoom starts once the gap changes less than this within REST_SECONDS, so that
# forming the pose does not count as zooming.
ZOOM_REST = 0.08
# Leaving the zoom pose for less than this is a tracking glitch, not a pause.
ZOOM_RELEASE_SECONDS = 0.4
# A swipe starts from a still hand and covers this many palm lengths in this time.
SWIPE_LENGTH = 0.8
SWIPE_SECONDS = 0.5
# The hand is still if it moved less than REST_MOVE palm lengths in REST_SECONDS.
REST_MOVE = 0.15
REST_SECONDS = 0.15
# After a swipe, ignore the opposite one this long so the hand can come back.
RETURN_SECONDS = 1.0


def distance(a, b):
    return math.dist(a, b)


def classify(world):
    """Name the pose shown by 21 (x, y, z) world landmarks."""

    def extended(tip, pip):
        return distance(world[tip], world[WRIST]) > EXTENDED * distance(
            world[pip], world[WRIST]
        )

    index = extended(INDEX_TIP, INDEX_PIP)
    middle = extended(MIDDLE_TIP, MIDDLE_PIP)
    ring = extended(RING_TIP, RING_PIP)
    pinky = extended(PINKY_TIP, PINKY_PIP)
    if index and middle and ring and pinky:
        return PAGE
    if ring or pinky:
        return PAUSE
    if middle:
        return SCROLL if index else PAUSE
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
    page: int = 0  # 1 for the next page, -1 for the previous one


class GestureEngine:
    """Feed it one frame at a time; it returns what to do for that frame."""

    def __init__(self, scroll_speed=1.0, zoom_speed=1.0, invert=False):
        self.enabled = True
        self.configure(scroll_speed, zoom_speed, invert)
        self.mode = PAUSE
        self.candidate, self.count = PAUSE, 0
        self.last_page, self.last_page_time = 0, 0.0
        # 1 while zooming in, -1 while zooming out, 0 until the first notch.
        self.zoom_direction, self.zoom_time = 0, 0.0
        self._reset()

    def configure(self, scroll_speed, zoom_speed, invert):
        """Change the settings, also while running."""
        self.scroll_gain = SCROLL_GAIN * scroll_speed * (-1 if invert else 1)
        self.zoom_step = ZOOM_STEP / zoom_speed

    def _reset(self):
        self.filter, self.last, self.pending = OneEuroFilter(), None, 0.0
        self.trail, self.rest = [], None
        self.zoom_ready = False

    def update(self, image, world, now):
        """image: 21 (x, y) in frame heights; world: 21 (x, y, z) in metres.

        Pass None for both when no hand is visible.
        """
        pose = classify(world) if world and self.enabled else PAUSE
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
        if self.mode == PAGE:
            return self._page(image, now)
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
        if now - self.zoom_time > ZOOM_RELEASE_SECONDS:
            self.zoom_direction = 0
        self.zoom_time = now
        moved = self._moved(gap, now)
        if not self.zoom_ready:
            self.trail.append((now, self.last))
            while len(self.trail) > 1 and now - self.trail[1][0] >= REST_SECONDS:
                self.trail.pop(0)
            gaps = [value for _, value in self.trail]
            self.zoom_ready = (
                now - self.trail[0][0] >= REST_SECONDS
                and max(gaps) - min(gaps) < ZOOM_REST
            )
            return Action(ZOOM)

        self.pending += moved / self.zoom_step
        # The first notch locks the direction until the pose is released, so
        # the fingers can come back without undoing the zoom.
        if self.pending * self.zoom_direction < -0.5:
            self.pending = -0.5 * self.zoom_direction
        steps = int(self.pending)
        if steps and not self.zoom_direction:
            self.zoom_direction = 1 if steps > 0 else -1
        self.pending -= steps
        return Action(ZOOM, zoom=steps)

    def _page(self, image, now):
        palm = max(distance(image[WRIST], image[MIDDLE_MCP]), 0.05)
        here = image[MIDDLE_MCP]
        self.trail.append((now, here))
        # Keep one point at least REST_SECONDS old to compare with.
        while len(self.trail) > 1 and now - self.trail[1][0] >= REST_SECONDS:
            self.trail.pop(0)
        then, there = self.trail[0]
        if now - then >= REST_SECONDS and distance(here, there) < REST_MOVE * palm:
            self.rest = (now, here)
        if self.rest is None or now - self.rest[0] > SWIPE_SECONDS:
            return Action(PAGE)

        dx = (here[0] - self.rest[1][0]) / palm
        dy = (here[1] - self.rest[1][1]) / palm
        if abs(dx) < SWIPE_LENGTH or abs(dy) > abs(dx) / 2:
            return Action(PAGE)
        # The camera faces the user, so their left is the image's right.
        page = 1 if dx > 0 else -1
        self.trail, self.rest = [], None
        if page == -self.last_page and now - self.last_page_time < RETURN_SECONDS:
            return Action(PAGE)
        self.last_page, self.last_page_time = page, now
        return Action(PAGE, page=page)
