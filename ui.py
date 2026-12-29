"""The Wavely window: camera view, current gesture and live settings."""

import signal
import threading
import time

from PySide6.QtCore import QObject, QPointF, QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QPushButton, QSlider, QVBoxLayout, QWidget,
)

from gestures import PAGE, PAUSE, SCROLL, ZOOM

ACCENTS = {PAUSE: "#8B93A3", SCROLL: "#4ADE80", ZOOM: "#60A5FA", PAGE: "#FBBF24"}
BONES = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9),
    (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
]
GESTURES = [
    ("Scroll", "Two fingers up, move up or down"),
    ("Zoom in", "Pinch, hold, then spread"),
    ("Zoom out", "Fingers apart, hold, then close"),
    ("Next page", "Open hand, hold, swipe left"),
    ("Previous page", "Open hand, hold, swipe right"),
    ("Pause", "Fist, still open hand, or no hand"),
]
STYLE = """
* { font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 13px; color: #F2F4F8; }
#root { background: #111318; }
#title { font-size: 20px; font-weight: 600; }
#muted { color: #9AA3B2; }
#card { background: #1B1E26; border-radius: 14px; }
#status { font-size: 16px; font-weight: 600; }
QPushButton { background: #262A35; border: 2px solid transparent; border-radius: 10px;
              padding: 7px 14px; font-weight: 600; }
QPushButton:hover { background: #313644; }
QPushButton:focus { border-color: #60A5FA; }
#section { background: transparent; text-align: left; padding: 6px 4px; }
#section:hover { color: #FFFFFF; background: #1B1E26; }
QSlider::groove:horizontal { height: 4px; background: #343A48; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #60A5FA; border-radius: 2px; }
QSlider::handle:horizontal { width: 16px; margin: -6px 0; border-radius: 8px;
                             background: #F2F4F8; }
QSlider::handle:horizontal:focus { background: #60A5FA; }
"""


class CameraView(QWidget):
    """Mirrored camera image with rounded corners and the hand drawn on top."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(308, 231)
        self.image, self.points, self.mode = None, None, PAUSE
        self.message = "Getting ready…"

    def show_frame(self, frame, points, mode):
        height, width = frame.shape[:2]
        # copy(): the QImage must own its pixels once the frame is gone.
        self.image = QImage(
            frame.data, width, height, frame.strides[0], QImage.Format.Format_BGR888
        ).copy()
        self.points, self.mode = points, mode
        self.update()

    def show_message(self, message):
        self.image, self.points, self.message = None, None, message
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 14, 14)
        painter.setClipPath(clip)
        painter.fillRect(self.rect(), QColor("#1B1E26"))
        if self.image is None:
            painter.setPen(QColor("#9AA3B2"))
            painter.drawText(
                self.rect().adjusted(20, 20, -20, -20),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                self.message,
            )
            return
        # Fill the view, keeping the camera's proportions.
        scale = max(
            self.width() / self.image.width(), self.height() / self.image.height()
        )
        width, height = self.image.width() * scale, self.image.height() * scale
        painter.translate(self.width() / 2, self.height() / 2)
        painter.scale(-1, 1)  # mirror, so it moves like a reflection
        painter.translate(-width / 2, -height / 2)
        painter.drawImage(QRectF(0, 0, width, height), self.image)
        if not self.points:
            return
        points = [QPointF(x * height, y * height) for x, y in self.points]
        painter.setPen(QPen(QColor(255, 255, 255, 170), 2))
        for a, b in BONES:
            painter.drawLine(points[a], points[b])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(ACCENTS[self.mode]))
        for point in points:
            painter.drawEllipse(point, 3.5, 3.5)


class Switch(QCheckBox):
    """A check box drawn as an on/off switch."""

    def sizeHint(self):
        return QSize(42, 24)

    def hitButton(self, position):
        return self.rect().contains(position)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        focus = QPen(QColor("#F2F4F8"), 1.5) if self.hasFocus() else Qt.PenStyle.NoPen
        painter.setPen(focus)
        painter.setBrush(QColor("#3B82F6" if self.isChecked() else "#343A48"))
        painter.drawRoundedRect(QRectF(1, 1, 40, 22), 11, 11)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#F2F4F8"))
        painter.drawEllipse(QPointF(30 if self.isChecked() else 12, 12), 8, 8)


class Slider(QSlider):
    """Ignores the wheel, so Wavely's own scrolling cannot change a setting."""

    def wheelEvent(self, event):
        event.ignore()


class Worker(QObject):
    """Runs the tracking loop in its own thread and reports to the window."""

    frame = Signal(object, object, object, int)
    notice = Signal(str)
    failed = Signal(str)

    def __init__(self, track):
        super().__init__()
        self.track, self.stop = track, threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        try:
            for frame, image, action, direction, notice in self.track(self.stop):
                self.frame.emit(frame, image, action, direction)
                if notice:
                    self.notice.emit(notice)
        except Exception as error:  # shown in the window, which stays open
            self.failed.emit(str(error) or type(error).__name__)


class Window(QWidget):
    def __init__(self, engine, worker, settings, options):
        super().__init__(objectName="root")
        self.engine, self.worker, self.settings = engine, worker, settings
        self.held_until = 0.0
        self.sections = []
        self.setWindowTitle("Wavely")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        # Opening must not take the keyboard away from the document.
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)

        header = QHBoxLayout()
        header.addWidget(QLabel("Wavely", objectName="title"))
        header.addStretch()
        self.pause = QPushButton("Pause")
        self.pause.clicked.connect(self.toggle_pause)
        header.addWidget(self.pause)
        layout.addLayout(header)

        self.camera = CameraView()
        layout.addWidget(self.camera)
        layout.addWidget(self.build_status())
        layout.addLayout(self.section("Settings", self.build_settings(options)))
        layout.addLayout(self.section("Gestures", self.build_guide()))
        self.set_status(PAUSE, "Starting", "Opening the camera")

        worker.frame.connect(self.on_frame)
        worker.notice.connect(self.on_notice)
        worker.failed.connect(self.on_failed)

    def build_status(self):
        card = QFrame(objectName="card")
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 12, 14, 12)
        row.setSpacing(12)
        self.badge = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.badge.setFixedSize(38, 38)
        self.status = QLabel(objectName="status")
        self.detail = QLabel(objectName="muted")
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(self.status)
        text.addWidget(self.detail)
        row.addWidget(self.badge)
        row.addLayout(text, 1)
        return card

    def section(self, title, body):
        """A heading that shows its card and closes the others, to stay short."""
        button = QPushButton(f"›  {title}", objectName="section")

        def toggle():
            opening = body.isHidden()
            for other_button, other_body, other_title in self.sections:
                is_open = opening and other_body is body
                other_body.setVisible(is_open)
                other_button.setText(f"{'⌄' if is_open else '›'}  {other_title}")

        self.sections.append((button, body, title))
        button.clicked.connect(toggle)
        body.hide()
        box = QVBoxLayout()
        box.setSpacing(6)
        box.addWidget(button)
        box.addWidget(body)
        return box

    def build_settings(self, options):
        card = QFrame(objectName="card")
        grid = QGridLayout(card)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setVerticalSpacing(12)
        grid.setColumnStretch(1, 1)
        self.scroll_speed = self.speed(grid, 0, "Scroll speed", options.scroll_speed)
        self.zoom_speed = self.speed(grid, 1, "Zoom speed", options.zoom_speed)
        self.invert = self.switch(grid, 2, "Reverse scrolling", options.invert)
        self.invert.toggled.connect(self.apply)
        show = self.switch(grid, 3, "Show camera", True)
        show.toggled.connect(self.camera.setVisible)
        return card

    def speed(self, grid, row, name, value):
        slider = Slider(Qt.Orientation.Horizontal)
        slider.setAccessibleName(name)
        slider.setRange(1, 40)  # tenths
        slider.setValue(round(value * 10))
        label = QLabel(f"{slider.value() / 10:.1f}×", objectName="muted")
        label.setFixedWidth(34)
        slider.valueChanged.connect(lambda v: label.setText(f"{v / 10:.1f}×"))
        slider.valueChanged.connect(self.apply)
        grid.addWidget(QLabel(name), row, 0)
        grid.addWidget(slider, row, 1)
        grid.addWidget(label, row, 2)
        return slider

    def switch(self, grid, row, name, checked):
        switch = Switch()
        switch.setAccessibleName(name)
        switch.setChecked(checked)
        grid.addWidget(QLabel(name), row, 0)
        grid.addWidget(switch, row, 1, 1, 2, Qt.AlignmentFlag.AlignRight)
        return switch

    def build_guide(self):
        card = QFrame(objectName="card")
        grid = QGridLayout(card)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setColumnStretch(1, 1)
        for row, (name, how) in enumerate(GESTURES):
            grid.addWidget(QLabel(name), row, 0)
            grid.addWidget(QLabel(how, objectName="muted"), row, 1)
        return card

    def apply(self):
        """Use the settings now and remember them for the next start."""
        values = {
            "scroll_speed": self.scroll_speed.value() / 10,
            "zoom_speed": self.zoom_speed.value() / 10,
            "invert": self.invert.isChecked(),
        }
        self.engine.configure(**values)
        for name, value in values.items():
            self.settings.setValue(name, value)

    def toggle_pause(self):
        self.engine.enabled = not self.engine.enabled
        self.pause.setText("Pause" if self.engine.enabled else "Resume")
        self.held_until = 0.0

    def set_status(self, mode, title, detail, icon="Ⅱ"):
        self.badge.setText(icon)
        self.badge.setStyleSheet(
            f"background: {ACCENTS[mode]}; color: #111318; border-radius: 19px;"
            "font-size: 18px; font-weight: 700;"
        )
        self.status.setText(title)
        self.detail.setText(detail)

    def on_frame(self, frame, image, action, direction):
        self.camera.show_frame(frame, image, action.mode)
        if action.page:
            forward = action.page > 0
            self.hold(
                PAGE, "Next page" if forward else "Previous page",
                "Bring your hand back", "→" if forward else "←",
            )
        if time.monotonic() < self.held_until:
            return
        if not self.engine.enabled:
            self.set_status(PAUSE, "Paused", "Press Resume to use gestures")
        elif action.mode == SCROLL:
            self.set_status(SCROLL, "Scroll", "Move your hand up or down", "↕")
        elif action.mode == ZOOM:
            title = {1: "Zoom in", -1: "Zoom out"}.get(direction, "Zoom")
            detail = "Open your hand to change" if direction else "Spread or close"
            icon = {1: "+", -1: "−"}.get(direction, "±")
            self.set_status(ZOOM, title, detail, icon)
        elif action.mode == PAGE:
            self.set_status(PAGE, "Open hand", "Swipe left or right for pages", "↔")
        elif image:
            self.set_status(PAUSE, "Ready", "Make a gesture")
        else:
            self.set_status(PAUSE, "No hand visible", "Show one hand to the camera")

    def hold(self, *status):
        """Show a status long enough to be read."""
        self.set_status(*status)
        self.held_until = time.monotonic() + 1.0

    def on_notice(self, text):
        self.hold(PAGE, "Page not turned", text, "!")
        self.held_until += 1.5

    def on_failed(self, text):
        self.camera.show_message(text[:1].upper() + text[1:])
        self.camera.show()
        self.pause.hide()
        self.set_status(PAUSE, "Stopped", "Fix the problem, then restart Wavely", "!")

    def closeEvent(self, event):
        self.worker.stop.set()
        self.worker.thread.join(3)
        super().closeEvent(event)


def load_options(options, settings):
    """Fill in what the command line left out from the last session."""
    for name in ("scroll_speed", "zoom_speed"):
        if getattr(options, name) is None:
            try:
                value = float(settings.value(name, 1.0))
            except (TypeError, ValueError):
                value = 1.0
            setattr(options, name, min(max(value, 0.1), 4.0))
    if options.invert is None:
        options.invert = settings.value("invert", False, type=bool)


def run(engine, track, options):
    """Open the window and return when it is closed."""
    app = QApplication([])
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    settings = QSettings("Wavely", "Wavely")
    load_options(options, settings)
    engine.configure(options.scroll_speed, options.zoom_speed, options.invert)

    worker = Worker(track)
    window = Window(engine, worker, settings, options)
    window.show()
    area = window.screen().availableGeometry()
    window.move(area.right() - window.frameGeometry().width() - 16, area.top() + 16)

    # Let Ctrl+C in the terminal close the window. The timer gives Python a
    # chance to notice it while Qt is waiting.
    signal.signal(signal.SIGINT, lambda *_: window.close())
    timer = QTimer()
    timer.timeout.connect(lambda: None)
    timer.start(200)
    worker.thread.start()
    app.exec()
