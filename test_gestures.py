import random
import unittest

from gestures import PAUSE, SCROLL, ZOOM, GestureEngine, classify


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
        self.assertEqual(classify(hand("imrp")), PAUSE)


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


if __name__ == "__main__":
    unittest.main()
