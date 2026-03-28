from __future__ import annotations

import math
from typing import Optional

from PyQt6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QSequentialAnimationGroup,
    QTimer,
    pyqtProperty,
)
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QLabel, QWidget


class SpeechBubble(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(220, 90)
        self._text = ""

        self.label = QLabel(self)
        self.label.setWordWrap(True)
        self.label.setGeometry(12, 10, 196, 58)
        self.label.setStyleSheet("color: #1d1d25; font-size: 12px; font-weight: 700;")
        self.label.setFont(QFont("Segoe UI", 9))

    def setText(self, text: str) -> None:
        self._text = text
        self.label.setText(text)
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = self.rect().adjusted(1, 1, -1, -12)
        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)

        # Pointer triangle.
        tail_x = 44
        tail_top = rect.bottom() - 2
        path.moveTo(tail_x, tail_top)
        path.lineTo(tail_x + 10, self.height() - 2)
        path.lineTo(tail_x + 20, tail_top)
        path.closeSubpath()

        painter.fillPath(path, QColor(248, 248, 252))
        pen = QPen(QColor(215, 215, 225))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawPath(path)


class AvatarWidget(QWidget):
    """
    Reusable animated avatar widget.

    Public methods:
    - say(message, duration=4000)
    - walk_to(x, y)
    - react()
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(240, 180)

        self.state = "idle"  # idle | walking | reacting
        self._facing = 1  # 1 right, -1 left

        self._breathe = 0.0
        self._step = 0.0
        self._jump = 0.0
        self._shake = 0.0

        self._full_message = ""
        self._typed_message = ""
        self._typing_index = 0

        self.bubble = SpeechBubble(self)
        self.bubble.move(10, 0)
        self.bubble.hide()

        self._typing_timer = QTimer(self)
        self._typing_timer.setInterval(26)
        self._typing_timer.timeout.connect(self._type_next_char)

        self._hide_bubble_timer = QTimer(self)
        self._hide_bubble_timer.setSingleShot(True)
        self._hide_bubble_timer.timeout.connect(self.bubble.hide)

        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(40)
        self._idle_timer.timeout.connect(self._tick_idle)
        self._idle_timer.start()

        self._walk_timer = QTimer(self)
        self._walk_timer.setInterval(45)
        self._walk_timer.timeout.connect(self._tick_walk)

        self._walk_anim: Optional[QPropertyAnimation] = None
        self._react_group: Optional[QParallelAnimationGroup] = None

    # --- animated properties -------------------------------------------------
    @pyqtProperty(float)
    def breathe(self) -> float:
        return self._breathe

    @breathe.setter
    def breathe(self, value: float) -> None:
        self._breathe = value
        self.update()

    @pyqtProperty(float)
    def step(self) -> float:
        return self._step

    @step.setter
    def step(self, value: float) -> None:
        self._step = value
        self.update()

    @pyqtProperty(float)
    def jump(self) -> float:
        return self._jump

    @jump.setter
    def jump(self, value: float) -> None:
        self._jump = value
        self.update()

    @pyqtProperty(float)
    def shake(self) -> float:
        return self._shake

    @shake.setter
    def shake(self, value: float) -> None:
        self._shake = value
        self.update()

    # --- public API ----------------------------------------------------------
    def say(self, message: str, duration: int = 4000) -> None:
        self._full_message = message or ""
        self._typed_message = ""
        self._typing_index = 0
        self.bubble.setText("")
        self.bubble.show()

        self._hide_bubble_timer.stop()
        self._typing_timer.start()

        # Keep bubble visible for the requested duration.
        self._hide_bubble_timer.start(max(400, duration))

    def walk_to(self, x: int, y: int) -> None:
        """
        Move avatar widget in parent coordinates.
        Note: this works best when the avatar is not constrained by a layout.
        """
        if self.parentWidget() is None:
            return

        start_pos = self.pos()
        end_pos = QPoint(x, y)
        if start_pos == end_pos:
            return

        if self._walk_anim is not None:
            self._walk_anim.stop()

        self._facing = 1 if end_pos.x() >= start_pos.x() else -1
        self.state = "walking"
        self._walk_timer.start()

        dist = math.hypot(end_pos.x() - start_pos.x(), end_pos.y() - start_pos.y())
        duration = int(max(300, min(2200, dist * 4.5)))

        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(duration)
        anim.setStartValue(start_pos)
        anim.setEndValue(end_pos)
        anim.setEasingCurve(QEasingCurve.Type.InOutSine)
        anim.finished.connect(self._finish_walk)
        self._walk_anim = anim
        anim.start()

    def react(self) -> None:
        prev_state = self.state
        self.state = "reacting"
        self._walk_timer.stop()

        jump = QPropertyAnimation(self, b"jump", self)
        jump.setDuration(380)
        jump.setKeyValueAt(0.0, 0.0)
        jump.setKeyValueAt(0.35, 16.0)
        jump.setKeyValueAt(1.0, 0.0)
        jump.setEasingCurve(QEasingCurve.Type.OutQuad)

        shake = QPropertyAnimation(self, b"shake", self)
        shake.setDuration(380)
        shake.setKeyValueAt(0.0, 0.0)
        shake.setKeyValueAt(0.2, -4.0)
        shake.setKeyValueAt(0.4, 4.0)
        shake.setKeyValueAt(0.6, -3.0)
        shake.setKeyValueAt(0.8, 3.0)
        shake.setKeyValueAt(1.0, 0.0)

        group = QParallelAnimationGroup(self)
        group.addAnimation(jump)
        group.addAnimation(shake)

        def _done() -> None:
            self.state = "idle" if prev_state != "walking" else "walking"
            if self.state == "walking":
                self._walk_timer.start()
            self._react_group = None

        group.finished.connect(_done)
        self._react_group = group
        group.start()

    # --- internals -----------------------------------------------------------
    def _finish_walk(self) -> None:
        self.state = "idle"
        self._walk_timer.stop()
        self._walk_anim = None

    def _tick_idle(self) -> None:
        # Smooth breathing loop while idle.
        if self.state == "idle":
            self.breathe = (self.breathe + 0.13) % (math.pi * 2.0)
            self.step = 0.0

    def _tick_walk(self) -> None:
        if self.state == "walking":
            self.step = (self.step + 0.42) % (math.pi * 2.0)

    def _type_next_char(self) -> None:
        if self._typing_index >= len(self._full_message):
            self._typing_timer.stop()
            return

        self._typed_message += self._full_message[self._typing_index]
        self._typing_index += 1
        self.bubble.setText(self._typed_message)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Character anchor.
        base_x = 120 + int(self._shake)
        base_y = 148 - int(self._jump)

        breathe_offset = int(math.sin(self._breathe) * 2.0) if self.state == "idle" else 0
        body_y = base_y - breathe_offset

        walk_phase = math.sin(self._step) if self.state == "walking" else 0.0
        arm = int(10 * walk_phase)
        leg = int(12 * walk_phase)

        # Ground shadow.
        painter.setBrush(QColor(0, 0, 0, 70))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(base_x - 18, base_y + 6, 36, 9)

        # Body colors.
        outline = QPen(QColor(18, 18, 24))
        outline.setWidth(3)
        painter.setPen(outline)

        head_color = QColor(245, 200, 145)
        suit_color = QColor(255, 87, 34)
        accent_color = QColor(255, 60, 35)

        # Head.
        painter.setBrush(head_color)
        painter.drawEllipse(base_x - 10, body_y - 58, 20, 20)

        # Body.
        painter.setBrush(suit_color)
        painter.drawRoundedRect(base_x - 12, body_y - 38, 24, 28, 6, 6)
        painter.setBrush(accent_color)
        painter.drawRoundedRect(base_x - 3, body_y - 34, 6, 20, 3, 3)

        # Arms.
        painter.setPen(QPen(QColor(245, 200, 145), 4, cap=Qt.PenCapStyle.RoundCap))
        painter.drawLine(base_x - 9, body_y - 30, base_x - 20, body_y - 22 + arm)
        painter.drawLine(base_x + 9, body_y - 30, base_x + 20, body_y - 22 - arm)

        # Legs.
        painter.setPen(QPen(QColor(255, 110, 85), 5, cap=Qt.PenCapStyle.RoundCap))
        painter.drawLine(base_x - 5, body_y - 10, base_x - 7, body_y + 12 + leg)
        painter.drawLine(base_x + 5, body_y - 10, base_x + 7, body_y + 12 - leg)

        # Tiny eyes.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(20, 20, 28))
        painter.drawEllipse(base_x - 5, body_y - 51, 3, 3)
        painter.drawEllipse(base_x + 2, body_y - 51, 3, 3)

