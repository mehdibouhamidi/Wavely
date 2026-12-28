# Wavely

Scroll and zoom any Windows app with hand gestures, using your webcam.

**Status:** early development. The app itself is not written yet.

## Planned gestures

| Gesture | Action |
|---|---|
| Index and middle fingers up, move hand up or down | Scroll |
| Pinch thumb and index finger, then spread or close | Zoom |
| Fist, or no hand visible | Pause |

## Setup

Requires Windows, a webcam and Python 3.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install mediapipe opencv-python pynput
```
