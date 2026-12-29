import random
import unittest

from gestures import PAGE, PAUSE, SCROLL, ZOOM, GestureEngine, classify


def hand(fingers="", gap=0.5, curled_index=False):
    """World landmarks for a hand with the given fingers (i m r p) straight."""
    points = [(0.0, 0.0, 0.0)] * 21
    for n, name in enumerate("imrp"):
        x, base = (n - 1) * 0.2, 5 + 4 * n
        points[base] = (x, 1.0, 0.0)
        points[base + 1] = (x, 1.4, 0.0)
        points[base + 3] = (x, 1.9 if name in fingers else 0.9, 0.0)
    if curled_index:
        points[8] = (-0.2, 1.4, 0.0)
    x, y, z = points[8]
    points[4] = (x - gap, y, z)
    return points


def image(y=0.5, palm=0.2):
    return [(0.5, y + palm)] + [(0.5, y)] * 20


def play(engine, frames, start=0.0):
    """Run (image, world) frames at 30 fps; return total scroll and zoom."""
    scroll = zoom = 0
    for n, (img, world) in enumerate(frames):
        action = engine.update(img, world, start + n / 30)
        scroll += action.scroll
        zoom += action.zoom
    return scroll, zoom


def ramp(a, b, n=30):
    return [a] * 10 + [a + (b - a) * i / n for i in range(n + 1)] + [b] * 20


class Classify(unittest.TestCase):
    def test_poses(self):
        self.assertEqual(classify(hand("im")), SCROLL)
        self.assertEqual(classify(hand("i")), ZOOM)
        self.assertEqual(classify(hand("", gap=0.05, curled_index=True)), ZOOM)
        self.assertEqual(classify(hand("")), PAUSE)
        self.assertEqual(classify(hand("imrp")), PAGE)
        self.assertEqual(classify(hand("imr")), PAUSE)


class Engine(unittest.TestCase):
    def scroll(self, a, b, palm=0.2, **options):
        frames = [(image(y, palm), hand("im")) for y in ramp(a, b)]
        return play(GestureEngine(**options), frames)[0]

    def zoom(self, a, b):
        return play(GestureEngine(), [(image(), hand("i", g)) for g in ramp(a, b)])[1]

    def test_hand_up_scrolls_down(self):
        self.assertAlmostEqual(self.scroll(0.6, 0.4), -6, delta=0.5)
        self.assertAlmostEqual(self.scroll(0.4, 0.6), 6, delta=0.5)
        self.assertAlmostEqual(self.scroll(0.6, 0.4, invert=True), 6, delta=0.5)

    def test_distance_from_camera_does_not_change_speed(self):
        near, far = self.scroll(0.7, 0.3, 0.4), self.scroll(0.6, 0.4, 0.2)
        self.assertAlmostEqual(near, far, delta=0.5)

    def test_spread_zooms_in_and_close_zooms_out(self):
        self.assertAlmostEqual(self.zoom(0.1, 1.0), 6, delta=1)
        self.assertAlmostEqual(self.zoom(1.0, 0.1), -6, delta=1)

    def test_tremor_is_ignored(self):
        rng = random.Random(1)
        frames = [
            (image(0.5 + rng.gauss(0, 0.001)), hand("im", 0.5)) for _ in range(300)
        ]
        self.assertLessEqual(abs(play(GestureEngine(), frames)[0]), 0.25)

    def test_repositioning_while_paused_does_not_scroll(self):
        engine = GestureEngine()
        play(engine, [(image(0.4), hand("im"))] * 10)
        play(engine, [(image(0.4), hand(""))] * 5, 1)
        self.assertEqual(play(engine, [(image(0.8), hand("im"))] * 10, 2), (0, 0))

    def test_brief_pose_and_lost_hand_do_nothing(self):
        engine = GestureEngine()
        play(engine, [(image(), hand("im"))] * 2)
        self.assertEqual(engine.mode, PAUSE)
        play(engine, [(image(), hand("im"))] * 5, 1)
        self.assertEqual(engine.mode, SCROLL)
        engine.update(None, None, 2)
        self.assertEqual(engine.mode, PAUSE)

    def test_pause_button_and_live_settings(self):
        engine = GestureEngine()
        engine.enabled = False
        frames = [(image(y), hand("im")) for y in ramp(0.6, 0.4)]
        self.assertEqual(play(engine, frames), (0, 0))
        engine.enabled = True
        engine.configure(scroll_speed=2, zoom_speed=1, invert=True)
        self.assertAlmostEqual(play(engine, frames, 5)[0], 12, delta=1)


class ZoomLock(unittest.TestCase):
    def setUp(self):
        self.engine, self.time = GestureEngine(), 0.0

    def gaps(self, *gaps):
        """Move the fingers through the gaps; return zoom in and zoom out sums."""
        up = down = 0
        for a, b in zip(gaps, gaps[1:]):
            for g in ramp(a, b, 15):
                zoom = self.show(hand("i", g))
                up, down = up + max(zoom, 0), down + min(zoom, 0)
        return up, down

    def show(self, world):
        self.time += 1 / 30
        return self.engine.update(image(), world, self.time).zoom

    def test_bringing_fingers_back_does_not_undo(self):
        up, down = self.gaps(0.1, 1.0, 0.1)
        self.assertAlmostEqual(up, 6, delta=1)
        self.assertEqual(down, 0)
        self.setUp()
        up, down = self.gaps(1.0, 0.1, 1.0)
        self.assertAlmostEqual(down, -6, delta=1)
        self.assertEqual(up, 0)

    def test_repeating_keeps_zooming(self):
        up, down = self.gaps(0.1, 1.0, 0.1, 1.0)
        self.assertAlmostEqual(up, 12, delta=2)
        self.assertEqual(down, 0)

    def test_open_hand_allows_the_other_direction(self):
        self.gaps(0.1, 1.0)
        for _ in range(15):
            self.show(hand("imrp"))
        self.assertLess(self.gaps(1.0, 0.1)[1], -4)

    def test_tracking_glitch_keeps_the_lock(self):
        self.gaps(0.1, 1.0)
        for _ in range(3):
            self.show(hand(""))
        self.assertEqual(self.gaps(1.0, 0.1), (0, 0))

    def test_forming_the_pose_does_not_zoom(self):
        # Fingers still closing when the pose is first seen, then spread.
        for i in range(12):
            self.assertEqual(self.show(hand("i", 1.0 - i * 0.08)), 0)
        up, down = self.gaps(0.1, 1.0)
        self.assertGreater(up, 4)
        self.assertEqual(down, 0)

    def test_tremor_is_ignored(self):
        rng = random.Random(2)
        self.gaps(0.1, 0.6)
        total = sum(
            abs(self.show(hand("i", 0.6 + rng.gauss(0, 0.02)))) for _ in range(600)
        )
        self.assertLessEqual(total, 1)


class Swipe(unittest.TestCase):
    def pages(self, *path, frames=8, hold=8):
        """Swipe an open hand through the points, resting at each one."""
        points = [path[0]] * 12
        for (ax, ay), (bx, by) in zip(path, path[1:]):
            for i in range(1, frames + 1):
                t = i / frames
                points.append((ax + (bx - ax) * t, ay + (by - ay) * t))
            points += [(bx, by)] * hold
        engine, pages = GestureEngine(), []
        for n, (x, y) in enumerate(points):
            img = [(x, y + 0.2)] + [(x, y)] * 20
            page = engine.update(img, hand("imrp"), n / 30).page
            if page:
                pages.append(page)
        return pages

    def test_left_is_next_and_right_is_previous(self):
        # The image is not mirrored: the user's left is a larger x.
        self.assertEqual(self.pages((0.5, 0.5), (0.8, 0.5)), [1])
        self.assertEqual(self.pages((0.8, 0.5), (0.5, 0.5)), [-1])

    def test_bringing_the_hand_back_does_not_undo(self):
        a, b = (0.5, 0.5), (0.8, 0.5)
        self.assertEqual(self.pages(a, b, a, b), [1, 1])

    def test_opposite_swipe_works_after_a_wait(self):
        self.assertEqual(self.pages((0.5, 0.5), (0.8, 0.5), (0.5, 0.5), hold=40), [1, -1])

    def test_slow_vertical_or_entering_hand_does_nothing(self):
        self.assertEqual(self.pages((0.5, 0.5), (0.8, 0.5), frames=60), [])
        self.assertEqual(self.pages((0.5, 0.3), (0.5, 0.7)), [])
        engine = GestureEngine()
        for n in range(12):
            x = 0.3 + n * 0.04
            img = [(x, 0.7)] + [(x, 0.5)] * 20
            self.assertEqual(engine.update(img, hand("imrp"), n / 30).page, 0)


if __name__ == "__main__":
    unittest.main()
