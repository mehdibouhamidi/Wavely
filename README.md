# Wavely

Scroll, zoom and turn pages in PDFs, web pages and other Windows apps with hand
gestures, using just your webcam. Video is processed on your computer and is never
saved or sent anywhere.

## Install

You need Windows, a webcam, [Git](https://git-scm.com/) and
[Python 3](https://www.python.org/downloads/). In PowerShell:

```powershell
git clone https://github.com/mehdibouhamidi/Wavely.git
cd Wavely
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## How to use

1. Open your PDF or web page.
2. Start Wavely from the `Wavely` folder. The first run downloads the hand tracking
   model (8 MB).

   ```powershell
   .\.venv\Scripts\python.exe wavely.py
   ```

3. Click the document once and leave the mouse pointer over it. Gestures act on the
   window under the pointer.
4. Show one hand to the camera and use the gestures below. The Wavely window
   shows your hand and the current gesture. **Pause** turns gestures off for a while.
5. To stop, close the Wavely window or press Ctrl+C in PowerShell.

### Gestures

| To do this | Make this gesture |
|---|---|
| Scroll | Raise your index and middle fingers, then move your hand up or down |
| Zoom in | Fold the other three fingers, pinch thumb and index finger, then spread them |
| Zoom out | Fold the other three fingers, hold thumb and index finger apart, then close them |
| Next page | Open your hand, hold it still briefly, then swipe left |
| Previous page | Open your hand, hold it still briefly, then swipe right |
| Pause | Make a fist, hold your open hand still, or lower your hand |

### Tips

- **Scrolling** works like dragging the page: move your hand up to read further down.
  To keep going, open your hand, move it back, and make the gesture again.
- **Zooming** needs a brief hold in the starting position. It then locks to that
  direction, so you can bring your fingers back without undoing the zoom, and repeat
  the movement to zoom further. To change direction, open your hand for half a second.
- **Turning pages** ignores the opposite swipe for one second, so you can bring your
  hand back.

## Settings

Open **Settings** in the Wavely window to change the scroll and zoom speed, reverse
the scroll direction or hide the camera image. The speeds and direction are remembered.
**Gestures** shows a reminder of every gesture.

You can also set options when starting Wavely. Add these after `wavely.py`, for example `wavely.py --scroll-speed 2`.

| Option | Effect |
|---|---|
| `--scroll-speed 2` | Scroll twice as fast (0.1 to 4) |
| `--zoom-speed 0.5` | Zoom half as fast (0.1 to 4) |
| `--invert` | Reverse the scroll direction |
| `--no-preview` | Run without a window |
| `--dry-run` | Print actions without sending them |
| `--camera 1` | Use another camera |

## Troubleshooting

- **The camera does not open:** close other apps that use it, check the Windows camera
  privacy settings, or try `--camera 1`.
- **The page does not turn:** click the document once, then swipe again. Swipes press
  the Left and Right arrow keys, so when you are zoomed in, some readers move sideways
  instead.
- **Nothing happens in one app:** if that app runs as administrator, Wavely must too.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest
```
