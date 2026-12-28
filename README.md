# Wavely

Scroll, zoom and turn pages in Windows apps (PDF readers, browsers and more) with
hand gestures, using your webcam. Video is processed on your computer and is never
saved or sent anywhere.

## Gestures

| Gesture | Action |
|---|---|
| Index and middle fingers up, move hand up or down | Scroll, as if dragging the page |
| Other three fingers folded, spread thumb and index finger | Zoom in |
| Other three fingers folded, bring thumb and index finger together | Zoom out |
| Open hand held still, then swiped left | Next page |
| Open hand held still, then swiped right | Previous page |
| Fist, still open hand, or no hand visible | Pause |

To keep scrolling the same way, pause with an open hand, move back to where you
started, and make the gesture again.

Zoom locks to the direction you start with, so after zooming in you can bring your
fingers back together without zooming out. Spread them again to zoom in further. To
change direction, open your hand for half a second, then hold the starting position
briefly before moving: fingers together to zoom in, apart to zoom out.

After a swipe, the opposite swipe is ignored for one second so you can bring your
hand back. Swipes press the Right and Left arrow keys, so click the document once
first. If you are zoomed in, some readers move sideways instead of changing page.

## Setup

Requires Windows, a webcam and Python 3.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Use

```powershell
.\.venv\Scripts\python.exe wavely.py
```

The first run downloads the hand tracking model (8 MB). Leave the mouse pointer
over the document: scrolling and zooming go to the window under it. To stop, press
Ctrl+C in the terminal, or close the camera window.

| Option | Effect |
|---|---|
| `--scroll-speed 2` | Scroll twice as fast (default 1) |
| `--zoom-speed 0.5` | Zoom half as fast (default 1) |
| `--invert` | Reverse the scroll direction |
| `--no-preview` | Hide the camera window |
| `--dry-run` | Print actions without sending them |
| `--camera 1` | Use another camera |

Apps running as administrator ignore Wavely unless it also runs as administrator.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest
```
