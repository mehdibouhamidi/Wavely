"""Wavely: scroll, zoom and turn pages in Windows apps with hand gestures."""

import argparse
import ctypes
import hashlib
import sys
import time
import urllib.request
from ctypes import wintypes
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision
from pynput.keyboard import Controller as Keyboard, Key
from pynput.mouse import Controller as Mouse

from gestures import INDEX_TIP, PAGE, PAUSE, SCROLL, THUMB_TIP, ZOOM, GestureEngine

MODEL_PATH = Path(__file__).parent / "models" / "hand_landmarker.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)
MODEL_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"

WINDOW = "Wavely"
COLORS = {
    PAUSE: (160, 160, 160),
    SCROLL: (80, 200, 80),
    ZOOM: (240, 160, 40),
    PAGE: (80, 180, 250),
}

user32 = ctypes.WinDLL("user32")
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetForegroundWindow.restype = wintypes.HWND
GA_ROOT = 2


def load_model():
    """Return the hand model, downloading it (8 MB) on the first run."""
    if not MODEL_PATH.exists():
        print("Downloading the hand tracking model (first run only)...")
        with urllib.request.urlopen(MODEL_URL, timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != MODEL_SHA256:
            raise RuntimeError("the downloaded model is damaged, please try again")
        MODEL_PATH.parent.mkdir(exist_ok=True)
        MODEL_PATH.write_bytes(data)
    return MODEL_PATH.read_bytes()


def create_tracker():
    return vision.HandLandmarker.create_from_options(
        vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=load_model()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=0.6,
            min_tracking_confidence=0.6,
        )
    )


def read_hand(tracker, frame, timestamp_ms):
    """Return (image points in frame heights, world points), or (None, None)."""
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    result = tracker.detect_for_video(
        mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), timestamp_ms
    )
    if not result.hand_landmarks:
        return None, None
    aspect = frame.shape[1] / frame.shape[0]
    image = [(p.x * aspect, p.y) for p in result.hand_landmarks[0]]
    world = [(p.x, p.y, p.z) for p in result.hand_world_landmarks[0]]
    return image, world


def pointer_on_active_window():
    """Keys go to the active window, so check it is the one being pointed at."""
    point = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        return False
    window = user32.GetAncestor(user32.WindowFromPoint(point), GA_ROOT)
    return window is not None and window == user32.GetForegroundWindow()


def perform(action, mouse, keyboard):
    """Send the action to the window under the mouse pointer."""
    if action.page:
        if pointer_on_active_window():
            keyboard.tap(Key.right if action.page > 0 else Key.left)
        else:
            print("Page not turned: click the document once, then swipe again.")
    if action.scroll:
        mouse.scroll(0, action.scroll)
    if action.zoom:
        with keyboard.pressed(Key.ctrl):
            mouse.scroll(0, action.zoom)


def draw(frame, image, mode):
    color = COLORS[mode]
    if image:
        height = frame.shape[0]
        points = [(int(x * height), int(y * height)) for x, y in image]
        for point in points:
            cv2.circle(frame, point, 4, color, -1)
        if mode == ZOOM:
            cv2.line(frame, points[THUMB_TIP], points[INDEX_TIP], color, 3)
    view = cv2.resize(cv2.flip(frame, 1), (320, 240))
    cv2.rectangle(view, (0, 0), (320, 30), color, -1)
    cv2.putText(
        view, mode.upper(), (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2
    )
    cv2.imshow(WINDOW, view)


def window_closed():
    """True once the user presses q or Esc in the preview, or closes it."""
    if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
        return True
    return cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1


def run(args):
    engine = GestureEngine(args.scroll_speed, args.zoom_speed, args.invert)
    mouse, keyboard = Mouse(), Keyboard()
    camera = None
    with create_tracker() as tracker:
        try:
            camera = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            if not camera.isOpened():
                raise RuntimeError(
                    f"cannot open camera {args.camera}. Close other apps using it, "
                    "check Windows camera privacy settings, or try --camera 1"
                )
            if not args.no_preview:
                cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
                cv2.setWindowProperty(WINDOW, cv2.WND_PROP_TOPMOST, 1)
            print("Wavely is running. Press Ctrl+C here to stop.")

            start, last_ms, last_mode = time.monotonic(), -1, None
            while True:
                ok, frame = camera.read()
                if not ok:
                    raise RuntimeError("the camera stopped sending images")
                now = time.monotonic() - start
                # MediaPipe needs timestamps that always increase.
                last_ms = max(last_ms + 1, int(now * 1000))
                image, world = read_hand(tracker, frame, last_ms)
                action = engine.update(image, world, now)
                if args.dry_run:
                    if action.scroll or action.zoom or action.page or action.mode != last_mode:
                        print(action)
                    last_mode = action.mode
                else:
                    perform(action, mouse, keyboard)
                if not args.no_preview:
                    draw(frame, image, action.mode)
                    if window_closed():
                        break
        finally:
            if camera is not None:
                camera.release()
            cv2.destroyAllWindows()


def positive(text):
    value = float(text)
    if not 0 < value < float("inf"):
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0, help="camera number")
    parser.add_argument("--scroll-speed", type=positive, default=1.0)
    parser.add_argument("--zoom-speed", type=positive, default=1.0)
    parser.add_argument(
        "--invert", action="store_true", help="reverse the scroll direction"
    )
    parser.add_argument(
        "--no-preview", action="store_true", help="hide the camera window"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="print actions, do not send them"
    )
    return parser.parse_args(argv)


def main():
    try:
        run(parse_args())
    except KeyboardInterrupt:
        pass
    except (RuntimeError, OSError) as error:
        sys.exit(f"Wavely: {error}")


if __name__ == "__main__":
    main()
