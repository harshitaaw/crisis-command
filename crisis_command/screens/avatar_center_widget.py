"""
ARIA — Voice Intelligence center panel (canvas avatar + mic + Groq + TTS).

Self-contained QWidget: embed in dashboard center column only.
Requires: SpeechRecognition, PyAudio, pyttsx3, groq, PyQt6-WebEngine

Voice: Google STT needs network. Optional env ``ARIA_MIC_DEVICE_INDEX`` (int) if
the wrong input device is selected on Windows.
"""

from __future__ import annotations

import json
import logging
import threading
from collections import deque
from typing import Optional

from PyQt6.QtCore import QObject, QThread, QTimer, Qt, QUrl, pyqtSignal, QRectF, QPointF
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    QShortcut,
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from crisis_command.services.groq_service import aria_dashboard_intro, aria_voice_turn
from crisis_command.voice_engine import VoiceManager

logger = logging.getLogger(__name__)


class TacticalMicButton(QPushButton):
    """Vector-drawn comms control — avoids emoji / flat clipart."""

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        r = QRectF(2, 2, w - 4, h - 4)

        if self.isEnabled():
            if self.isDown():
                g = QRadialGradient(r.center(), r.width() * 0.55)
                g.setColorAt(0, QColor(180, 35, 28))
                g.setColorAt(1, QColor(60, 8, 8))
            else:
                g = QRadialGradient(r.center() + QPointF(-r.width() * 0.12, -r.height() * 0.12), r.width() * 0.65)
                g.setColorAt(0, QColor(255, 92, 68))
                g.setColorAt(0.45, QColor(210, 38, 28))
                g.setColorAt(1, QColor(95, 12, 10))
        else:
            g = QRadialGradient(r.center(), r.width() * 0.5)
            g.setColorAt(0, QColor(80, 80, 88))
            g.setColorAt(1, QColor(40, 40, 48))

        p.setPen(QPen(QColor(255, 140, 110, 180 if self.isEnabled() else 80), 2))
        p.setBrush(QBrush(g))
        p.drawEllipse(r)

        cx, cy = w / 2, h / 2
        p.setPen(QPen(QColor(255, 255, 255, 230 if self.isEnabled() else 120), 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)

        # Capsule grille (mic body)
        body = QPainterPath()
        body.addRoundedRect(QRectF(cx - 14, cy - 20, 28, 34), 10, 10)
        p.drawPath(body)
        p.setPen(QPen(QColor(20, 20, 26, 200), 1.2))
        for i in range(4):
            y = cy - 14 + i * 7
            p.drawLine(QPointF(cx - 10, y), QPointF(cx + 10, y))

        # Stem + base
        p.setPen(QPen(QColor(255, 255, 255, 230 if self.isEnabled() else 120), 2.2))
        p.drawLine(QPointF(cx, cy + 14), QPointF(cx, cy + 24))
        p.drawLine(QPointF(cx - 12, cy + 24), QPointF(cx + 12, cy + 24))

        # Arc hint (broadcast)
        p.setPen(QPen(QColor(255, 200, 180, 90 if self.isEnabled() else 40), 1.5))
        p.drawArc(QRectF(cx - 26, cy - 30, 52, 40), 35 * 16, 110 * 16)


# ---------------------------------------------------------------------------
# Embedded HTML5 Canvas (robot analyst face + grid + listening bars)
# ---------------------------------------------------------------------------
ARIA_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"/>
<style>
  html,body{margin:0;background:#030306;overflow:auto;
    font-family:system-ui,-apple-system,Segoe UI,sans-serif;}
  #wrap{display:flex;flex-direction:column;align-items:center;justify-content:flex-start;
    padding:10px 6px 12px;box-sizing:border-box;}
  canvas{
    border-radius:18px;display:block;
    background:radial-gradient(ellipse 80% 70% at 50% 45%, #0c1018 0%, #030306 72%);
    box-shadow:
      0 0 0 1px rgba(255,59,29,0.25),
      0 0 40px rgba(0,200,255,0.08),
      0 0 80px rgba(255,59,29,0.12),
      inset 0 0 100px rgba(0,0,0,0.5);
  }
  .plate{margin-top:8px;text-align:center;}
  .name{
    color:#c8d0e0;font-weight:800;font-size:13px;letter-spacing:0.14em;text-transform:uppercase;
    text-shadow:0 0 24px rgba(0,200,255,0.15);
  }
  .subtag{margin-top:3px;font-size:10px;font-weight:700;letter-spacing:0.2em;color:rgba(0,220,200,0.45);}
  .online{margin-top:5px;font-size:10px;font-weight:800;color:#1ed4a8;
    letter-spacing:0.12em;
    text-shadow:0 0 12px rgba(30,212,168,0.55);animation:pulse 2s ease-in-out infinite;}
  @keyframes pulse{0%,100%{opacity:0.88}50%{opacity:1}}
</style></head>
<body>
<div id="wrap">
  <canvas id="c" width="360" height="360"></canvas>
  <div class="plate">
    <div class="name">ARIA — Crisis Intelligence AI</div>
    <div class="subtag">Neural core · Class-V analyst</div>
    <div class="online">● ONLINE</div>
  </div>
</div>
<script>
(function(){
  var canvas = document.getElementById('c');
  var ctx = canvas.getContext('2d');
  var W = canvas.width, H = canvas.height;
  var state = 'idle';
  var t0 = performance.now();
  var blinkPhase = 0, blinkStart = 0;

  window.setState = function(s) {
    state = (s || 'idle').toLowerCase();
  };

  function rndBlink() { return 4200 + Math.random() * 2800; }
  var blinkNext = t0 + rndBlink();

  function drawBackdrop() {
    var g = ctx.createRadialGradient(W/2, H/2, 20, W/2, H/2, Math.max(W,H)*0.65);
    g.addColorStop(0, 'rgba(12,22,38,0.95)');
    g.addColorStop(0.45, 'rgba(6,8,14,0.98)');
    g.addColorStop(1, 'rgba(2,3,6,1)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    ctx.save();
    ctx.strokeStyle = 'rgba(0,200,255,0.04)';
    ctx.lineWidth = 1;
    for (var x = 0; x < W; x += 24) {
      ctx.beginPath(); ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, H); ctx.stroke();
    }
    for (var y = 0; y < H; y += 24) {
      ctx.beginPath(); ctx.moveTo(0, y + 0.5); ctx.lineTo(W, y + 0.5); ctx.stroke();
    }
    ctx.strokeStyle = 'rgba(255,59,29,0.06)';
    ctx.lineWidth = 1;
    for (var hx = 0; hx < W; hx += 48) {
      for (var hy = 0; hy < H; hy += 42) {
        ctx.beginPath();
        ctx.moveTo(hx + 24, hy); ctx.lineTo(hx + 48, hy + 21); ctx.lineTo(hx + 24, hy + 42);
        ctx.lineTo(hx, hy + 21); ctx.closePath();
        ctx.stroke();
      }
    }
    ctx.restore();
  }

  function drawHudCorners(cx, cy, r) {
    var L = 28, o = r + 8;
    ctx.save();
    ctx.strokeStyle = 'rgba(0,220,200,0.35)';
    ctx.lineWidth = 1.5;
    ctx.lineCap = 'square';
    function bracket(x0, y0, dx, dy) {
      ctx.beginPath();
      ctx.moveTo(x0, y0 + dy * L);
      ctx.lineTo(x0, y0);
      ctx.lineTo(x0 + dx * L, y0);
      ctx.stroke();
    }
    bracket(cx - o, cy - o, 1, 1);
    bracket(cx + o, cy - o, -1, 1);
    bracket(cx - o, cy + o, 1, -1);
    bracket(cx + o, cy + o, -1, -1);
    ctx.restore();
  }

  function drawTelemetryArcs(cx, cy, t) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(t * 0.08);
    ctx.strokeStyle = 'rgba(255,59,29,0.22)';
    ctx.lineWidth = 1;
    for (var a = 0; a < 3; a++) {
      var rad = 118 + a * 18;
      ctx.setLineDash([4, 14, 2, 10]);
      ctx.beginPath();
      ctx.arc(0, 0, rad, -0.55 * Math.PI + a * 0.2, 0.55 * Math.PI + a * 0.15);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.rotate(-t * 0.08);
    ctx.strokeStyle = 'rgba(0,200,255,0.12)';
    ctx.beginPath();
    ctx.arc(0, 0, 132, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  }

  /** Sleek synthetic chassis — graphite shell, not a cartoon oval. */
  function drawChassis(cx, cy, breath, t) {
    var by = breath * 0.35;
    ctx.save();
    ctx.translate(cx, cy + by);

    var sh = ctx.createRadialGradient(-40, -70, 5, 0, 0, 115);
    sh.addColorStop(0, 'rgba(55,62,78,0.9)');
    sh.addColorStop(0.35, 'rgba(22,26,36,0.98)');
    sh.addColorStop(1, 'rgba(8,10,16,1)');
    ctx.fillStyle = sh;
    ctx.beginPath();
    ctx.moveTo(0, -95);
    ctx.bezierCurveTo(72, -88, 98, -35, 102, 25);
    ctx.bezierCurveTo(106, 75, 72, 108, 0, 112);
    ctx.bezierCurveTo(-72, 108, -106, 75, -102, 25);
    ctx.bezierCurveTo(-98, -35, -72, -88, 0, -95);
    ctx.closePath();
    ctx.fill();

    ctx.strokeStyle = 'rgba(255,59,29,0.45)';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    ctx.strokeStyle = 'rgba(0,220,200,0.2)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(-55, 18); ctx.lineTo(-88, 42);
    ctx.moveTo(55, 18); ctx.lineTo(88, 42);
    ctx.stroke();

    // Cheek vent grilles
    ctx.fillStyle = 'rgba(0,0,0,0.35)';
    for (var i = 0; i < 4; i++) {
      ctx.fillRect(-92, 8 + i * 7, 14, 2);
      ctx.fillRect(78, 8 + i * 7, 14, 2);
    }

    // Subtle moving specular (machined metal)
    var specX = Math.sin(t * 0.7) * 30;
    var sg = ctx.createLinearGradient(specX - 60, -80, specX + 80, 60);
    sg.addColorStop(0, 'rgba(255,255,255,0)');
    sg.addColorStop(0.48, 'rgba(255,255,255,0.04)');
    sg.addColorStop(0.52, 'rgba(255,255,255,0.07)');
    sg.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = sg;
    ctx.beginPath();
    ctx.moveTo(0, -95);
    ctx.bezierCurveTo(72, -88, 98, -35, 102, 25);
    ctx.bezierCurveTo(106, 75, 72, 108, 0, 112);
    ctx.bezierCurveTo(-72, 108, -106, 75, -102, 25);
    ctx.bezierCurveTo(-98, -35, -72, -88, 0, -95);
    ctx.closePath();
    ctx.fill();

    ctx.restore();
  }

  /** Glass visor with dual optical sensors — precision tech, not googly eyes. */
  function drawVisor(cx, cy, breath, now, sensorOpen, t) {
    var by = breath * 0.35;
    var vx = cx, vy = cy - 8 + by;
    var vw = 148, vh = 52;

    ctx.save();
    ctx.translate(vx, vy);

    // Visor outer bezel
    ctx.shadowColor = 'rgba(0,200,255,0.25)';
    ctx.shadowBlur = 18;
    var vg = ctx.createLinearGradient(-vw/2, -vh/2, vw/2, vh/2);
    vg.addColorStop(0, 'rgba(8,14,28,0.95)');
    vg.addColorStop(0.3, 'rgba(12,40,52,0.75)');
    vg.addColorStop(0.5, 'rgba(6,22,38,0.85)');
    vg.addColorStop(0.7, 'rgba(10,35,48,0.7)');
    vg.addColorStop(1, 'rgba(6,12,24,0.92)');
    ctx.fillStyle = vg;
    if (ctx.roundRect) {
      ctx.beginPath();
      ctx.roundRect(-vw/2, -vh/2, vw, vh, 14);
      ctx.fill();
    } else {
      ctx.beginPath();
      ctx.moveTo(-vw/2 + 14, -vh/2);
      ctx.lineTo(vw/2 - 14, -vh/2);
      ctx.quadraticCurveTo(vw/2, -vh/2, vw/2, -vh/2 + 14);
      ctx.lineTo(vw/2, vh/2 - 14);
      ctx.quadraticCurveTo(vw/2, vh/2, vw/2 - 14, vh/2);
      ctx.lineTo(-vw/2 + 14, vh/2);
      ctx.quadraticCurveTo(-vw/2, vh/2, -vw/2, vh/2 - 14);
      ctx.lineTo(-vw/2, -vh/2 + 14);
      ctx.quadraticCurveTo(-vw/2, -vh/2, -vw/2 + 14, -vh/2);
      ctx.closePath();
      ctx.fill();
    }
    ctx.shadowBlur = 0;

    ctx.strokeStyle = 'rgba(0,220,200,0.4)';
    ctx.lineWidth = 1.2;
    if (ctx.roundRect) {
      ctx.beginPath();
      ctx.roundRect(-vw/2, -vh/2, vw, vh, 14);
      ctx.stroke();
    } else {
      ctx.strokeRect(-vw/2, -vh/2, vw, vh);
    }

    // Inner scan reflection
    var scanY = ((now / 35) % (vh + 40)) - vh/2 - 20;
    var rg = ctx.createLinearGradient(-vw/2, scanY, vw/2, scanY + 24);
    rg.addColorStop(0, 'rgba(0,255,220,0)');
    rg.addColorStop(0.5, 'rgba(0,255,220,0.07)');
    rg.addColorStop(1, 'rgba(0,255,220,0)');
    ctx.fillStyle = rg;
    if (ctx.roundRect) {
      ctx.beginPath();
      ctx.roundRect(-vw/2 + 3, -vh/2 + 3, vw - 6, vh - 6, 11);
      ctx.fill();
    } else {
      ctx.fillRect(-vw/2 + 3, -vh/2 + 3, vw - 6, vh - 6);
    }

    // Thinking: data streaks
    if (state === 'thinking') {
      ctx.strokeStyle = 'rgba(0,255,200,0.15)';
      ctx.lineWidth = 1;
      for (var s = 0; s < 5; s++) {
        var ox = -60 + s * 28 + Math.sin(t * 3 + s) * 4;
        ctx.beginPath();
        ctx.moveTo(ox, -12);
        ctx.lineTo(ox + 10, 12);
        ctx.stroke();
      }
    }

    function drawSensor(side) {
      var ex = side * 38;
      var ey = 0;
      ctx.save();
      ctx.translate(ex, ey);
      ctx.scale(1, Math.max(0.12, sensorOpen));

      var lens = ctx.createRadialGradient(-2, -2, 0, 0, 0, 16);
      lens.addColorStop(0, 'rgba(200,255,255,0.95)');
      lens.addColorStop(0.35, 'rgba(0,220,200,0.85)');
      lens.addColorStop(0.65, 'rgba(0,120,140,0.5)');
      lens.addColorStop(1, 'rgba(0,40,50,0.15)');
      ctx.fillStyle = lens;
      ctx.beginPath();
      ctx.ellipse(0, 0, 14, 11, 0, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = 'rgba(255,255,255,0.35)';
      ctx.lineWidth = 0.8;
      ctx.stroke();

      // Core pinpoint
      ctx.fillStyle = 'rgba(255,255,255,0.9)';
      ctx.beginPath();
      ctx.arc(2, -1, 2.2, 0, Math.PI * 2);
      ctx.fill();

      ctx.restore();
    }

    drawSensor(-1);
    drawSensor(1);

    // Center status line
    var linePulse = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * (state === 'listening' ? 10 : 3)));
    ctx.strokeStyle = state === 'listening'
      ? 'rgba(255,59,29,' + (0.35 + linePulse * 0.4) + ')'
      : 'rgba(0,220,200,' + (0.2 + linePulse * 0.25) + ')';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(-22, 14);
    ctx.lineTo(22, 14);
    ctx.stroke();

    ctx.restore();
  }

  /** Voice output as LED strip / waveform — not a cartoon mouth. */
  function drawVoiceOutput(cx, cy, breath, t) {
    var byOff = breath * 0.35;
    var bx = cx, by2 = cy + 78 + byOff;
    var n = 11, gap = 6, totalW = n * gap + (n - 1) * 2;
    var startX = bx - totalW / 2;

    ctx.save();
    ctx.fillStyle = 'rgba(0,0,0,0.45)';
    if (ctx.roundRect) {
      ctx.beginPath();
      ctx.roundRect(startX - 8, by2 - 14, totalW + 16, 28, 6);
      ctx.fill();
    } else {
      ctx.fillRect(startX - 8, by2 - 14, totalW + 16, 28);
    }
    ctx.strokeStyle = 'rgba(255,59,29,0.35)';
    ctx.lineWidth = 1;
    ctx.strokeRect(startX - 8.5, by2 - 14.5, totalW + 17, 29);

    for (var i = 0; i < n; i++) {
      var x = startX + i * (gap + 2);
      var h = 4;
      if (state === 'talking') {
        h = 4 + Math.abs(Math.sin(t * 11 + i * 0.7)) * 16;
      } else if (state === 'listening') {
        h = 5 + Math.abs(Math.sin(t * 9 + i * 0.5)) * 10;
      } else if (state === 'thinking') {
        h = 5 + Math.abs(Math.sin(t * 5 + i * 0.8)) * 6;
      } else {
        h = 4 + (i === 5 ? Math.sin(t * 2) * 1.5 : 0);
      }
      var alpha = 0.25 + (h / 20) * 0.65;
      var cg = ctx.createLinearGradient(x, by2 - h/2, x, by2 + h/2);
      cg.addColorStop(0, 'rgba(0,255,220,' + alpha + ')');
      cg.addColorStop(1, 'rgba(255,59,29,' + (alpha * 0.6) + ')');
      ctx.fillStyle = cg;
      ctx.fillRect(x, by2 - h/2, gap, h);
    }
    ctx.restore();
  }

  function drawListeningMeters(cx, cy, breath, t) {
    if (state !== 'listening') return;
    var by = breath * 0.35;
    var my = cy + 12 + by;
    function stack(side) {
      var baseX = side < 0 ? 22 : W - 22;
      for (var i = 0; i < 6; i++) {
        var h = 8 + Math.abs(Math.sin(t * 8 + i * 1.2 + side)) * 32;
        var y = my - h/2;
        ctx.fillStyle = 'rgba(255,59,29,' + (0.25 + i * 0.1) + ')';
        ctx.fillRect(baseX + side * (8 + i * 5), y, 3, h);
      }
    }
    stack(-1);
    stack(1);
  }

  function drawFace(now) {
    var t = (now - t0) / 1000;
    var breath = Math.sin(t * 1.1) * 1.2;
    var cx = W / 2, cy = H / 2 + 2;

    var sensorOpen = 1;
    if (state === 'idle' || state === 'talking' || state === 'thinking') {
      if (blinkPhase === 0 && now > blinkNext) { blinkPhase = 1; blinkStart = now; }
      if (blinkPhase === 1) {
        var u = (now - blinkStart) / 100;
        sensorOpen = u < 0.45 ? 1 - u * 2 : -0.1 + (u - 0.45) * 2;
        if (u >= 1) { blinkPhase = 0; blinkNext = now + rndBlink(); sensorOpen = 1; }
      }
    }
    if (state === 'listening') sensorOpen = 1.05;

    ctx.save();
    drawBackdrop();
    drawTelemetryArcs(cx, cy, t);
    drawHudCorners(cx, cy, 108);

    if (state === 'listening') {
      var pulse = 0.5 + 0.5 * Math.sin(t * 5.5);
      ctx.strokeStyle = 'rgba(255,59,29,' + (0.12 + pulse * 0.28) + ')';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(cx, cy + breath * 0.2, 125 + pulse * 10, 0, Math.PI * 2);
      ctx.stroke();
    }

    drawChassis(cx, cy, breath, t);
    drawVisor(cx, cy, breath, now, sensorOpen, t);
    drawVoiceOutput(cx, cy, breath, t);
    drawListeningMeters(cx, cy, breath, t);

    ctx.restore();
  }

  function loop(now) {
    ctx.clearRect(0, 0, W, H);
    drawFace(now);
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
})();
</script>
</body></html>"""


def send_to_aria(
    state_name: str,
    user_message: str,
    conversation_history: list[dict[str, str]],
    *,
    crime_stats_text: str | None = None,
    recent_headlines: list[str] | None = None,
) -> tuple[str, str]:
    """
    Groq ARIA voice turn: structured display text + cleaned text for pyttsx3.
    Updates conversation_history in place (last 6 messages used on next call).
    """
    return aria_voice_turn(
        state_name=state_name,
        user_message=user_message,
        conversation_history=conversation_history,
        crime_stats_text=crime_stats_text,
        recent_headlines=recent_headlines,
    )


# ---------------------------------------------------------------------------
# Workers (QThread — no direct UI touches inside run())
# ---------------------------------------------------------------------------
class ListenWorker(QObject):
    finished = pyqtSignal(str)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self._cancel = threading.Event()

    def request_cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        import speech_recognition as sr

        self._cancel.clear()
        if self._cancel.is_set():
            self.cancelled.emit()
            return
        r = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                r.adjust_for_ambient_noise(source, duration=0.45)
                audio = None
                while not self._cancel.is_set():
                    try:
                        audio = r.listen(source, timeout=1, phrase_time_limit=14)
                        break
                    except sr.WaitTimeoutError:
                        continue
        except Exception as e:
            logger.exception("Microphone open failed")
            self.failed.emit(str(e))
            return

        if self._cancel.is_set():
            self.cancelled.emit()
            return
        if audio is None:
            self.cancelled.emit()
            return
        try:
            text = r.recognize_google(audio)
            self.finished.emit(text.strip())
        except sr.UnknownValueError:
            self.finished.emit("")
        except sr.RequestError as e:
            self.failed.emit(f"Speech service: {e}")


class GroqAriaWorker(QObject):
    """Emits (display_text, speech_text)."""

    finished = pyqtSignal(str, str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        state_name: str,
        user_text: str,
        conversation_history: list[dict[str, str]],
        *,
        crime_stats_text: str | None = None,
        recent_headlines: list[str] | None = None,
    ) -> None:
        super().__init__()
        self._state = state_name
        self._user = user_text
        self._history = conversation_history
        self._crime_stats = crime_stats_text
        self._headlines = recent_headlines

    def run(self) -> None:
        try:
            display, speech = send_to_aria(
                self._state,
                self._user,
                self._history,
                crime_stats_text=self._crime_stats,
                recent_headlines=self._headlines,
            )
            self.finished.emit(display, speech)
        except Exception as e:
            logger.exception("Groq voice reply failed")
            self.failed.emit(str(e).split("\n")[0][:200])


class GroqAriaIntroWorker(QObject):
    """Dashboard-open situation report (display + speech)."""

    finished = pyqtSignal(str, str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        state_name: str,
        crisis_level: float,
        *,
        crime_stats_text: str | None = None,
        recent_headlines: list[str] | None = None,
    ) -> None:
        super().__init__()
        self._state = state_name
        self._crisis = crisis_level
        self._crime_stats = crime_stats_text
        self._headlines = recent_headlines

    def run(self) -> None:
        try:
            display, speech = aria_dashboard_intro(
                state_name=self._state,
                crisis_level=self._crisis,
                crime_stats_text=self._crime_stats,
                recent_headlines=self._headlines,
            )
            self.finished.emit(display, speech)
        except Exception as e:
            logger.exception("ARIA intro failed")
            self.failed.emit(str(e).split("\n")[0][:200])


class TtsWorker(QObject):
    finished = pyqtSignal()
    failed = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, text: str) -> None:
        super().__init__()
        self._text = text
        self._cancel = threading.Event()
        self._engine = None

    def request_cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            import pyttsx3

            engine = pyttsx3.init()
            self._engine = engine

            def _on_started_word(_name: str, _location: int, _length: int) -> None:
                if self._cancel.is_set():
                    try:
                        engine.stop()
                    except Exception:
                        pass

            try:
                engine.setProperty("rate", 175)
            except Exception:
                pass
            try:
                engine.connect("started-word", _on_started_word)
            except Exception:
                pass
            if self._cancel.is_set():
                self.cancelled.emit()
                return
            engine.say(self._text)
            engine.runAndWait()
            if self._cancel.is_set():
                self.cancelled.emit()
            else:
                self.finished.emit()
        except Exception as e:
            logger.exception("TTS failed")
            self.failed.emit(str(e))
        finally:
            self._engine = None


class AriaAvatarCenter(QWidget):
    """
    Center column: canvas avatar (QWebEngineView), mic, subtitles, last exchanges.
    """

    aria_spoke = pyqtSignal(str)

    def __init__(self, state_name: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._state_name = (state_name or "Unknown").strip()
        self._history: deque[str] = deque(maxlen=8)
        self._aria_conv_history: list[dict[str, str]] = []
        self._aria_crime_stats_text: str | None = None
        self._aria_context_headlines: list[str] = []
        self._aria_crisis_level: float = 5.0
        self._aria_intro_done: bool = False
        self._busy = False
        self._listen_thread: QThread | None = None
        self._listen_worker: ListenWorker | None = None
        self._groq_thread: QThread | None = None
        self._groq_worker: GroqAriaWorker | None = None
        self._intro_thread: QThread | None = None
        self._intro_worker: GroqAriaIntroWorker | None = None
        self._tts_thread: QThread | None = None
        self._tts_worker: TtsWorker | None = None
        self._pending_tts_text: str | None = None

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        title = QLabel("ARIA — Voice Intelligence")
        title.setStyleSheet(
            """
            QLabel {
              color: #c8d4e8;
              font-weight: 800;
              font-size: 15px;
              letter-spacing: 0.18em;
              text-transform: uppercase;
              padding: 4px 0 2px 0;
            }
            """
        )
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(title)

        frame = QFrame()
        frame.setStyleSheet(
            """
            QFrame {
              background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 rgba(14,16,24,0.97), stop:1 rgba(4,5,10,0.98));
              border: 1px solid rgba(0, 200, 200, 0.22);
              border-radius: 20px;
            }
            """
        )
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(10, 10, 10, 10)

        self._web = QWebEngineView(frame)
        # Taller than canvas+name plate so HTML is never clipped (visor + voice strip visible).
        self._web.setFixedHeight(472)
        self._web.setStyleSheet("background: transparent; border: none;")
        self._web.setHtml(ARIA_HTML, QUrl("http://aria.crisis.local/"))
        fl.addWidget(self._web, 0)

        root.addWidget(frame, 0)

        mic_row = QHBoxLayout()
        mic_row.addStretch(1)
        self._mic_btn = TacticalMicButton()
        self._mic_btn.setObjectName("ariaMicBtn")
        self._mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mic_btn.setFixedSize(80, 80)
        self._mic_btn.setStyleSheet(
            """
            QPushButton#ariaMicBtn {
              background: transparent;
              border: none;
              border-radius: 40px;
            }
            QPushButton#ariaMicBtn:hover { }
            QPushButton#ariaMicBtn:disabled { opacity: 0.45; }
            """
        )
        self._mic_btn.setToolTip("Talk to ARIA (or press Space when this panel is focused)")
        self._mic_btn.clicked.connect(self._on_mic_clicked)
        mic_row.addWidget(self._mic_btn)
        mic_row.addStretch(1)
        root.addLayout(mic_row)

        hint = QLabel("Space: transmit · Esc: abort capture")
        hint.setStyleSheet(
            "color: rgba(0,200,200,0.55); font-weight: 800; font-size: 10px; "
            "letter-spacing: 0.12em; font-family: ui-monospace, Consolas, monospace;"
        )
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(hint)

        # Replies + log stack here; the dashboard outer QScrollArea scrolls the whole page.
        log_frame = QFrame()
        log_frame.setStyleSheet(
            """
            QFrame {
              background: rgba(6,8,14,0.72);
              border: 1px solid rgba(0, 200, 200, 0.18);
              border-radius: 14px;
            }
            """
        )
        sl = QVBoxLayout(log_frame)
        sl.setContentsMargins(10, 10, 10, 10)
        sl.setSpacing(10)

        sub_lbl = QLabel("Latest reply")
        sub_lbl.setStyleSheet("color: rgba(255,255,255,0.5); font-weight: 800; font-size: 11px;")
        sl.addWidget(sub_lbl)

        self._subtitle = QLabel("")
        self._subtitle.setWordWrap(True)
        self._subtitle.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self._subtitle.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._subtitle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._subtitle.setStyleSheet(
            "color: #d9d9e7; font-weight: 800; font-size: 13px; padding: 2px 4px 8px 4px;"
        )
        sl.addWidget(self._subtitle)

        hist_lbl = QLabel("Recent voice log")
        hist_lbl.setStyleSheet("color: rgba(255,255,255,0.55); font-weight: 800; font-size: 11px;")
        sl.addWidget(hist_lbl)

        self._history_view = QTextEdit()
        self._history_view.setReadOnly(True)
        self._history_view.setMinimumHeight(120)
        self._history_view.setMaximumHeight(260)
        self._history_view.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        self._history_view.setStyleSheet(
            """
            QTextEdit {
              background: rgba(10,10,15,0.45);
              border: 1px solid rgba(255, 90, 60, 0.22);
              border-radius: 12px;
              color: rgba(230,230,240,0.92);
              font-weight: 700;
              font-size: 11px;
              padding: 8px;
            }
            """
        )
        sl.addWidget(self._history_view)

        root.addWidget(log_frame, 0)

        sc_space = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        sc_space.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc_space.activated.connect(self._shortcut_talk)

        sc_esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        sc_esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc_esc.activated.connect(self._shortcut_cancel)

        self._refresh_history_view()

    def try_play_dashboard_intro_on_show(self) -> None:
        """Called when the dashboard screen becomes visible — not at app startup."""
        self._try_play_dashboard_intro()

    def reset_intro_for_next_dashboard_visit(self) -> None:
        """When user leaves the dashboard, allow the spoken intro again next time."""
        self._aria_intro_done = False

    def set_aria_voice_context(
        self,
        *,
        crime_stats_text: str | None = None,
        recent_headlines: list[str] | None = None,
        crisis_level: float | None = None,
    ) -> None:
        """Optional: dashboard passes live stats / crisis meter / headlines for smarter ARIA."""
        if crime_stats_text is not None:
            self._aria_crime_stats_text = crime_stats_text
        if recent_headlines is not None:
            self._aria_context_headlines = list(recent_headlines)
        if crisis_level is not None:
            self._aria_crisis_level = float(crisis_level)

    def set_state(self, state_name: str) -> None:
        """Single source of truth for state/UT name in all Groq intro + voice calls."""
        self._state_name = (state_name or "").strip() or "Unknown"

    def set_state_name(self, name: str) -> None:
        self.set_state(name)

    def export_headlines(self) -> list[str]:
        """For PDF/report: recent voice lines as pseudo-headlines."""
        return list(self._history)

    def _js(self, code: str) -> None:
        self._web.page().runJavaScript(code)

    def _set_avatar_state(self, s: str) -> None:
        safe = json.dumps(s)
        self._js(f"if(typeof setState==='function') setState({safe});")

    def _refresh_history_view(self) -> None:
        self._history_view.setPlainText("\n".join(self._history))
        sb = self._history_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _append_history(self, line: str) -> None:
        self._history.append(line)
        self._refresh_history_view()

    def _set_subtitle(self, text: str) -> None:
        self._subtitle.setText(text)
        QTimer.singleShot(0, self._ensure_visible_in_dashboard_scroll)

    def _ensure_visible_in_dashboard_scroll(self) -> None:
        """Scroll the main dashboard QScrollArea so ARIA (avatar + reply) stays in view."""
        w: Optional[QWidget] = self.parentWidget()
        while w is not None:
            if isinstance(w, QScrollArea):
                w.ensureWidgetVisible(self, 0, 48)
                return
            w = w.parentWidget()

    def _on_mic_clicked(self) -> None:
        if self._is_listening_active():
            self._shortcut_cancel()
            return
        if self._is_tts_active():
            self._stop_tts_and_listen()
            return
        if self._busy:
            return
        self._start_listening()

    def _shortcut_talk(self) -> None:
        self._on_mic_clicked()

    def _shortcut_cancel(self) -> None:
        if self._listen_worker is not None:
            self._listen_worker.request_cancel()

    def _is_listening_active(self) -> bool:
        if self._listen_thread is None:
            return False
        try:
            return self._listen_thread.isRunning()
        except RuntimeError:
            return False

    def _is_tts_active(self) -> bool:
        if self._tts_thread is None:
            return False
        try:
            return self._tts_thread.isRunning()
        except RuntimeError:
            return False

    def _stop_tts_and_listen(self) -> None:
        self._pending_tts_text = None
        if self._tts_worker is not None:
            self._tts_worker.request_cancel()
        self._busy = False
        self._set_avatar_state("idle")
        self._set_subtitle("Speech stopped. Listening… speak now.")
        self._start_listening()

    def _start_listening(self) -> None:
        if self._busy:
            return
        self._busy = True
        self._set_avatar_state("listening")
        self._set_subtitle("Listening… speak now.")

        self._cleanup_listen_thread()
        self._listen_thread = QThread(self)
        self._listen_worker = ListenWorker()
        self._listen_worker.moveToThread(self._listen_thread)
        self._listen_thread.started.connect(self._listen_worker.run)
        self._listen_worker.finished.connect(self._on_listen_done)
        self._listen_worker.failed.connect(self._on_listen_fail)
        self._listen_worker.cancelled.connect(self._on_listen_cancel)
        for sig in (self._listen_worker.finished, self._listen_worker.failed, self._listen_worker.cancelled):
            sig.connect(self._listen_thread.quit)
        self._listen_thread.finished.connect(self._on_listen_thread_finished)
        self._listen_thread.finished.connect(self._listen_worker.deleteLater)
        self._listen_thread.finished.connect(self._listen_thread.deleteLater)
        self._listen_thread.start()

    def _on_listen_thread_finished(self) -> None:
        # Avoid clearing state for an older thread that finished after we
        # already started a newer listening attempt.
        th = self.sender()
        if th is not None and th is not self._listen_thread:
            return
        self._listen_thread = None
        self._listen_worker = None

    def _cleanup_listen_thread(self) -> None:
        if self._listen_thread is not None:
            try:
                if self._listen_thread.isRunning():
                    self._listen_thread.quit()
                    self._listen_thread.wait(800)
            except RuntimeError:
                pass
            self._listen_thread = None
            self._listen_worker = None

    def _on_listen_done(self, text: str) -> None:
        if not text:
            self._set_subtitle("Didn't catch that — try again.")
            self._set_avatar_state("idle")
            self._finish_voice_cycle()
            return
        self._set_subtitle(f"You: {text}")
        self._append_history(f"You: {text}")
        self._set_avatar_state("thinking")
        self._run_groq_then_tts(text)

    def _on_listen_fail(self, msg: str) -> None:
        self._set_subtitle(f"Mic error: {msg} (check microphone permission/default input)")
        self._set_avatar_state("idle")
        self._finish_voice_cycle()

    def _on_listen_cancel(self) -> None:
        self._set_subtitle("Listening cancelled.")
        self._set_avatar_state("idle")
        self._finish_voice_cycle()

    def _finish_voice_cycle(self) -> None:
        self._busy = False

    def _try_play_dashboard_intro(self) -> None:
        if self._aria_intro_done or self._busy:
            return
        self._aria_intro_done = True
        self._busy = True
        self._set_avatar_state("talking")
        self._set_subtitle("Generating situation report…")

        self._cleanup_intro_thread()
        self._intro_thread = QThread(self)
        self._intro_worker = GroqAriaIntroWorker(
            self._state_name,
            self._aria_crisis_level,
            crime_stats_text=self._aria_crime_stats_text,
            recent_headlines=self._aria_context_headlines or None,
        )
        self._intro_worker.moveToThread(self._intro_thread)
        self._intro_thread.started.connect(self._intro_worker.run)
        self._intro_worker.finished.connect(self._on_intro_ready)
        self._intro_worker.failed.connect(self._on_intro_fail)
        self._intro_worker.finished.connect(self._intro_thread.quit)
        self._intro_worker.failed.connect(self._intro_thread.quit)
        self._intro_thread.finished.connect(self._on_intro_thread_finished)
        self._intro_thread.finished.connect(self._intro_worker.deleteLater)
        self._intro_thread.finished.connect(self._intro_thread.deleteLater)
        self._intro_thread.start()

    def _on_intro_thread_finished(self) -> None:
        self._intro_thread = None
        self._intro_worker = None

    def _cleanup_intro_thread(self) -> None:
        if self._intro_thread is not None:
            try:
                if self._intro_thread.isRunning():
                    self._intro_thread.quit()
                    self._intro_thread.wait(800)
            except RuntimeError:
                pass
            self._intro_thread = None
            self._intro_worker = None

    def _on_intro_ready(self, display: str, speech: str) -> None:
        if not display:
            display = "Situation report ready."
        speech_out = (speech or "").strip() or display
        self._set_subtitle(f"ARIA: {display}")
        self._append_history(f"ARIA: {display}")
        self.aria_spoke.emit(display)
        self._set_avatar_state("talking")
        self._run_tts(speech_out)

    def _on_intro_fail(self, msg: str) -> None:
        self._set_subtitle(f"ARIA (intro): {msg}")
        self._set_avatar_state("idle")
        self._finish_voice_cycle()

    def _run_groq_then_tts(self, user_text: str) -> None:
        self._cleanup_groq_thread()
        self._groq_thread = QThread(self)
        self._groq_worker = GroqAriaWorker(
            self._state_name,
            user_text,
            self._aria_conv_history,
            crime_stats_text=self._aria_crime_stats_text,
            recent_headlines=self._aria_context_headlines or None,
        )
        self._groq_worker.moveToThread(self._groq_thread)
        self._groq_thread.started.connect(self._groq_worker.run)
        self._groq_worker.finished.connect(self._on_groq_done)
        self._groq_worker.failed.connect(self._on_groq_fail)
        self._groq_worker.finished.connect(self._groq_thread.quit)
        self._groq_worker.failed.connect(self._groq_thread.quit)
        self._groq_thread.finished.connect(self._on_groq_thread_finished)
        self._groq_thread.finished.connect(self._groq_worker.deleteLater)
        self._groq_thread.finished.connect(self._groq_thread.deleteLater)
        self._groq_thread.start()

    def _on_groq_thread_finished(self) -> None:
        th = self.sender()
        if th is not None and th is not self._groq_thread:
            return
        self._groq_thread = None
        self._groq_worker = None

    def _cleanup_groq_thread(self) -> None:
        if self._groq_thread is not None:
            try:
                if self._groq_thread.isRunning():
                    self._groq_thread.quit()
                    self._groq_thread.wait(800)
            except RuntimeError:
                pass
            self._groq_thread = None
            self._groq_worker = None

    def _on_groq_done(self, display: str, speech: str) -> None:
        if not display:
            display = "No response from the model."
        speech_out = (speech or "").strip() or display
        self._set_subtitle(f"ARIA: {display}")
        self._append_history(f"ARIA: {display}")
        self.aria_spoke.emit(display)
        self._set_avatar_state("talking")
        self._run_tts(speech_out)

    def _on_groq_fail(self, msg: str) -> None:
        self._set_subtitle(f"ARIA (error): {msg}")
        self._set_avatar_state("idle")
        self._finish_voice_cycle()

    def _run_tts(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            self._set_avatar_state("idle")
            self._finish_voice_cycle()
            return
        if self._is_tts_active():
            self._pending_tts_text = text
            if self._tts_worker is not None:
                self._tts_worker.request_cancel()
            return
        self._cleanup_tts_thread()
        self._pending_tts_text = None
        self._busy = True
        self._tts_thread = QThread(self)
        self._tts_worker = TtsWorker(text)
        self._tts_worker.moveToThread(self._tts_thread)
        self._tts_thread.started.connect(self._tts_worker.run)
        self._tts_worker.finished.connect(self._on_tts_done)
        self._tts_worker.failed.connect(self._on_tts_fail)
        self._tts_worker.cancelled.connect(self._on_tts_cancel)
        self._tts_worker.finished.connect(self._tts_thread.quit)
        self._tts_worker.failed.connect(self._tts_thread.quit)
        self._tts_worker.cancelled.connect(self._tts_thread.quit)
        self._tts_thread.finished.connect(self._on_tts_thread_finished)
        self._tts_thread.finished.connect(self._tts_worker.deleteLater)
        self._tts_thread.finished.connect(self._tts_thread.deleteLater)
        self._tts_thread.start()

    def _on_tts_thread_finished(self) -> None:
        # Ignore stale threads: interrupting TTS starts a new worker; the old thread
        # may finish later and must not wipe the active TTS references.
        thr = self.sender()
        if thr is self._tts_thread:
            self._tts_thread = None
            self._tts_worker = None

    def _cleanup_tts_thread(self) -> None:
        if self._tts_thread is not None:
            try:
                if self._tts_thread.isRunning():
                    if self._tts_worker is not None:
                        self._tts_worker.request_cancel()
                    # Do not force-drop references while engine is still unwinding.
                    self._tts_thread.quit()
                    self._tts_thread.wait(5000)
            except RuntimeError:
                pass
            try:
                if self._tts_thread is not None and self._tts_thread.isRunning():
                    return
            except RuntimeError:
                pass
            self._tts_thread = None
            self._tts_worker = None

    def _on_tts_done(self) -> None:
        self._set_avatar_state("idle")
        self._finish_voice_cycle()
        pending = (self._pending_tts_text or "").strip()
        self._pending_tts_text = None
        if pending and not self._is_listening_active():
            self._run_tts(pending)

    def _on_tts_fail(self, _msg: str) -> None:
        self._set_avatar_state("idle")
        self._finish_voice_cycle()
        pending = (self._pending_tts_text or "").strip()
        self._pending_tts_text = None
        if pending and not self._is_listening_active():
            self._run_tts(pending)

    def _on_tts_cancel(self) -> None:
        self._set_avatar_state("idle")
        self._finish_voice_cycle()
        pending = (self._pending_tts_text or "").strip()
        self._pending_tts_text = None
        if pending and not self._is_listening_active():
            self._run_tts(pending)


# ============================================================================
# V2 ARIA (overrides legacy class above)
# ============================================================================
from enum import StrEnum


class VoiceState(StrEnum):
    IDLE = "idle"
    ARIA_SPEAKING = "aria_speaking"
    LISTENING = "listening"
    PROCESSING = "processing"


class VoiceStateMachine:
    def __init__(self) -> None:
        self._state = VoiceState.IDLE

    @property
    def state(self) -> VoiceState:
        return self._state

    def set(self, state: VoiceState) -> None:
        self._state = state


ARIA_HUMAN_HTML = """<!doctype html>
<html><head><meta charset='utf-8'/>
<style>
html,body{margin:0;background:#0a0a1a;color:#fff;font-family:Segoe UI,system-ui,sans-serif;}
#wrap{display:flex;flex-direction:column;align-items:center;padding:10px 6px 12px;}
canvas{display:block;border-radius:14px;background:#080812;border:1px solid rgba(0,229,255,.40);}
.name{margin-top:8px;color:#00E5FF;font-weight:900;font-size:20px;letter-spacing:4px;line-height:1}
.role{font-size:11px;color:#8888aa;line-height:1.2;margin-top:2px}
.badge{display:inline-block;margin-top:4px;padding:2px 10px;border-radius:10px;background:#FF2200;color:#fff;font-size:10px;font-weight:900}
.online{margin-top:5px;font-size:11px;color:#00E5FF;font-weight:800}
.online .dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#00E5FF;margin-right:6px;vertical-align:middle;animation:pulse 1.6s ease-in-out infinite;}
@keyframes pulse{0%,100%{opacity:.55;transform:scale(.9)}50%{opacity:1;transform:scale(1.1)}}
</style></head>
<body>
<div id="wrap">
<canvas id="cv" width="320" height="380"></canvas>
<div class="name">ARIA</div>
<div class="role">Crisis Intelligence Analyst</div>
<div class="badge">CLASS-V</div>
<div class="online"><span class="dot"></span>ONLINE</div>
<div id="mic-label" style="font-size:10px;color:#9fd2d9;text-align:center;margin-top:6px;font-weight:800;letter-spacing:.12em;">SPACE: transmit</div>
</div>
<script>
(function(){
 const cv=document.getElementById('cv'),ctx=cv.getContext('2d');
 let state='idle',exp='neutral',talking=false,mouthOpenCtl=0;
 let blink=1, blinkStart=0, blinkDur=100, blinkClosing=false, blinkNext=performance.now()+3000+Math.random()*2000;
 window.currentState='Unknown';
 window.setState=function(s){state=(s||'idle').toLowerCase();};
 window.setExpression=function(s){exp=(s||'neutral').toLowerCase();};
 window.setTalking=function(v){talking=!!v;};
 window.setMouthOpen=function(v){mouthOpenCtl=Math.max(0,Math.min(1,Number(v)||0));};
 function nextBlink(now){ blinkNext = now + 2500 + Math.random()*2500; }

 function draw(now){
  const w=cv.width,h=cv.height,t=now/1000;
  ctx.clearRect(0,0,w,h);
  ctx.fillStyle='#080812'; ctx.fillRect(0,0,w,h);

  // subtle scanlines
  ctx.strokeStyle='rgba(255,255,255,0.02)'; ctx.lineWidth=1;
  for(let y=0;y<h;y+=2){ctx.beginPath();ctx.moveTo(0,y+.5);ctx.lineTo(w,y+.5);ctx.stroke();}
  // background tech grid
  ctx.strokeStyle='rgba(0,229,255,0.05)';
  for(let x=0;x<w;x+=22){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke();}
  for(let y=0;y<h;y+=22){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();}

  const cx=160, cy=195;

  // halo glow behind head (multi-circle)
  ctx.fillStyle='rgba(0,229,255,0.04)'; ctx.beginPath(); ctx.arc(cx,cy,100,0,Math.PI*2); ctx.fill();
  ctx.fillStyle='rgba(0,229,255,0.03)'; ctx.beginPath(); ctx.arc(cx,cy,75,0,Math.PI*2); ctx.fill();
  ctx.fillStyle='rgba(0,229,255,0.02)'; ctx.beginPath(); ctx.arc(cx,cy,50,0,Math.PI*2); ctx.fill();

  // corner brackets
  ctx.strokeStyle='rgba(0,229,255,0.55)'; ctx.lineWidth=1.2;
  function br(x,y,dx,dy){ctx.beginPath();ctx.moveTo(x+dx*18,y);ctx.lineTo(x,y);ctx.lineTo(x,y+dy*18);ctx.stroke();}
  br(22,22,1,1); br(w-22,22,-1,1); br(22,h-22,1,-1); br(w-22,h-22,-1,-1);

  // --- ARIA tactical chassis (lower body) ---
  const chassis=ctx.createLinearGradient(40,h,280,h);
  chassis.addColorStop(0,'#0a1628'); chassis.addColorStop(.5,'#121e38'); chassis.addColorStop(1,'#0a1628');
  ctx.fillStyle=chassis;
  ctx.beginPath();
  ctx.moveTo(36,h);
  ctx.quadraticCurveTo(92,298,cx,308);
  ctx.quadraticCurveTo(228,298,284,h);
  ctx.closePath(); ctx.fill();
  ctx.strokeStyle='rgba(0,229,255,0.35)'; ctx.lineWidth=1;
  ctx.beginPath(); ctx.moveTo(100,318); ctx.lineTo(220,318); ctx.stroke();
  ctx.fillStyle='#00E5FF'; ctx.beginPath(); ctx.arc(104,322,3.5,0,Math.PI*2); ctx.fill();
  ctx.strokeStyle='rgba(0,229,255,0.5)'; ctx.beginPath();
  ctx.moveTo(120,328); ctx.lineTo(200,328); ctx.stroke();

  // neck: segmented collar
  for(let ny=0;ny<3;ny++){
    const yy=268+ny*8;
    ctx.strokeStyle='rgba(0,229,255,'+(0.25+ny*0.12)+')'; ctx.lineWidth=1.2;
    ctx.beginPath(); ctx.ellipse(cx,yy,22-ny*2,5,0,0,Math.PI*2); ctx.stroke();
  }
  ctx.fillStyle='#1a2438';
  ctx.fillRect(cx-18,252,36,22);
  ctx.strokeStyle='rgba(0,229,255,0.4)'; ctx.strokeRect(cx-18,252,36,22);

  // expression params (drive optics + mouth LED)
  let eyeScale=1, browY=0, browInner=0, smileLift=0, lookX=0, tintA=0;
  if(exp==='alert'){eyeScale=1.12; browY=-5; tintA=0.08;}
  if(exp==='concerned'){browInner=4; smileLift=-2; tintA=0.12;}
  if(exp==='happy'){smileLift=2; tintA=0.05;}
  if(exp==='thinking'){lookX=-3;}

  // blink → optical shutter dim
  if(now>=blinkNext){blinkClosing=true;blinkStart=now;nextBlink(now);}
  if(blinkClosing){
    const u=(now-blinkStart)/(blinkDur*2);
    if(u<1){ blink = u<0.5 ? 1-u*2 : (u-0.5)*2; } else { blink=1; blinkClosing=false; }
  } else { blink=Math.min(1,blink+0.2); }
  const open=Math.max(0.25, blink);
  // Never let pulse hit 0 — that made optics radius 0 (invisible "missing eyes").
  const sensorPulse = state==='listening' ? 0.82+0.18*(0.5+0.5*Math.sin(t*5.5)) : 1;

  // head housing: sleek alloy shell
  const headGrad=ctx.createRadialGradient(cx-30,150,20,cx,185,120);
  headGrad.addColorStop(0,'#3d4a62'); headGrad.addColorStop(.45,'#252d3d'); headGrad.addColorStop(1,'#121820');
  ctx.fillStyle=headGrad;
  ctx.beginPath();
  ctx.moveTo(cx,108);
  ctx.bezierCurveTo(cx+58,108,cx+78,145,cx+78,188);
  ctx.bezierCurveTo(cx+78,238,cx+52,272,cx,278);
  ctx.bezierCurveTo(cx-52,272,cx-78,238,cx-78,188);
  ctx.bezierCurveTo(cx-78,145,cx-58,108,cx,108);
  ctx.closePath(); ctx.fill();
  ctx.strokeStyle='rgba(0,229,255,0.45)'; ctx.lineWidth=1.4;
  ctx.stroke();

  // panel seams
  ctx.strokeStyle='rgba(0,229,255,0.22)'; ctx.lineWidth=1;
  ctx.beginPath(); ctx.moveTo(cx-50,138); ctx.lineTo(cx+52,142); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx-62,210); ctx.lineTo(cx+64,208); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx,118); ctx.lineTo(cx,268); ctx.stroke();

  // ridge / antenna mast
  ctx.fillStyle='#1c2535';
  ctx.fillRect(cx-8,88,16,28);
  ctx.strokeStyle='rgba(0,229,255,0.5)'; ctx.strokeRect(cx-8,88,16,28);
  ctx.fillStyle='#00E5FF';
  ctx.beginPath(); ctx.arc(cx,84,4,0,Math.PI*2); ctx.fill();

  // side sensor pods (replace ears)
  function sidePod(px,dir){
    ctx.fillStyle='#1e2838';
    ctx.beginPath();
    ctx.ellipse(px,212,14,22,0,0,Math.PI*2);
    ctx.fill();
    ctx.strokeStyle='rgba(0,229,255,0.4)'; ctx.stroke();
    ctx.fillStyle='rgba(0,229,255,0.35)';
    ctx.beginPath(); ctx.arc(px+dir*4,208,5,0,Math.PI*2); ctx.fill();
  }
  sidePod(cx-72,-1);
  sidePod(cx+72,1);

  // Visor: light tint only so optics stay readable (was near-opaque and hid eyes).
  ctx.fillStyle='rgba(8,14,24,0.45)';
  ctx.beginPath();
  ctx.moveTo(cx-62,168+browY);
  ctx.quadraticCurveTo(cx,158+browY,cx+62,168+browY);
  ctx.lineTo(cx+58,218+browY);
  ctx.quadraticCurveTo(cx,228+browY,cx-58,218+browY);
  ctx.closePath(); ctx.fill();
  ctx.strokeStyle='rgba(0,229,255,0.75)'; ctx.lineWidth=1.6; ctx.stroke();

  // scan line on visor
  const scanY=168+browY+(now*0.04)%50;
  const sg=ctx.createLinearGradient(cx-58,scanY,cx+58,scanY+8);
  sg.addColorStop(0,'transparent'); sg.addColorStop(.5,'rgba(0,229,255,0.22)'); sg.addColorStop(1,'transparent');
  ctx.fillStyle=sg; ctx.fillRect(cx-58,scanY,116,3);

  if(tintA>0){
    ctx.fillStyle='rgba(255,120,40,'+tintA+')';
    ctx.fillRect(cx-58,168+browY,116,50);
  }

  // status LEDs above optics (brow analog)
  function ledBar(x0,y0,w,h,on){
    ctx.fillStyle=on?'rgba(0,229,255,0.95)':'rgba(0,229,255,0.25)';
    ctx.fillRect(x0,y0,w,h);
    ctx.strokeStyle='rgba(0,229,255,0.6)'; ctx.strokeRect(x0,y0,w,h);
  }
  ledBar(108,156+browY+browInner,14,4,exp!=='concerned');
  ledBar(198,156+browY+browInner,14,4,exp!=='concerned');

  function optic(ex,ey){
    ctx.save();
    ctx.globalAlpha=0.35+0.65*open;
    ctx.translate(ex,ey+browY*0.35);
    ctx.scale(1, eyeScale);
    const lx=lookX, ly=0;
    const rO=17*sensorPulse;
    // Outer glow (solid stacks — reliable in Qt WebEngine)
    ctx.fillStyle='rgba(0,229,255,0.35)';
    ctx.beginPath(); ctx.arc(lx,ly,rO+6,0,Math.PI*2); ctx.fill();
    ctx.fillStyle='rgba(0,245,255,0.55)';
    ctx.beginPath(); ctx.arc(lx,ly,rO+2,0,Math.PI*2); ctx.fill();
    ctx.fillStyle='#00E5FF';
    ctx.beginPath(); ctx.arc(lx,ly,rO,0,Math.PI*2); ctx.fill();
    ctx.strokeStyle='rgba(230,255,255,0.95)'; ctx.lineWidth=2.2;
    ctx.beginPath(); ctx.arc(lx,ly,rO,0,Math.PI*2); ctx.stroke();
    ctx.strokeStyle='rgba(0,80,120,0.9)'; ctx.lineWidth=1;
    ctx.beginPath(); ctx.arc(lx,ly,rO-5,0,Math.PI*2); ctx.stroke();
    // Inner lens (dark ring + bright core reads as "eye")
    ctx.fillStyle='#031018';
    ctx.beginPath(); ctx.arc(lx,ly+0.5,rO-4,0,Math.PI*2); ctx.fill();
    ctx.fillStyle='rgba(0,220,255,0.92)';
    ctx.beginPath(); ctx.arc(lx,ly+0.5,(rO-4)*0.55,0,Math.PI*2); ctx.fill();
    ctx.fillStyle='#001820';
    ctx.beginPath(); ctx.arc(lx,ly+1,Math.max(3.5,4.5*open),0,Math.PI*2); ctx.fill();
    ctx.fillStyle='#ffffff';
    ctx.beginPath(); ctx.arc(lx+5,ly-4,3.2,0,Math.PI*2); ctx.fill();
    ctx.fillStyle='rgba(255,255,255,0.55)';
    ctx.beginPath(); ctx.arc(lx-4,ly+5,1.6,0,Math.PI*2); ctx.fill();
    ctx.restore();
  }
  optic(128,188);
  optic(192,188);

  // nose bridge: sensor strip (no organic nose)
  ctx.strokeStyle='rgba(0,229,255,0.35)'; ctx.lineWidth=1;
  ctx.beginPath(); ctx.moveTo(cx,198); ctx.lineTo(cx,228); ctx.stroke();
  for(let i=0;i<4;i++){
    ctx.fillStyle='rgba(0,229,255,'+(0.2+i*0.15)+')';
    ctx.fillRect(cx-1,204+i*7,2,3);
  }

  // voice emitter: LED grille + aperture
  const autoTalk=talking?(0.25+Math.abs(Math.sin(t*6.7))*0.75):0;
  const mo=Math.max(mouthOpenCtl,autoTalk);
  const my=244+smileLift*0.4;
  ctx.fillStyle='#0c1018';
  ctx.beginPath();
  ctx.roundRect?ctx.roundRect(cx-28,my-6,56,18,6):ctx.rect(cx-28,my-6,56,18);
  ctx.fill();
  ctx.strokeStyle='rgba(0,229,255,0.45)'; ctx.lineWidth=1.2; ctx.stroke();
  for(let gx=-24;gx<=24;gx+=8){
    ctx.strokeStyle='rgba(0,229,255,0.25)'; ctx.beginPath();
    ctx.moveTo(cx+gx,my-2); ctx.lineTo(cx+gx,my+8); ctx.stroke();
  }
  const aperture=4+mo*14;
  ctx.fillStyle='rgba(0,255,220,'+(0.15+mo*0.55)+')';
  ctx.beginPath(); ctx.ellipse(cx,my+2,18,aperture*0.45,0,0,Math.PI*2); ctx.fill();
  ctx.strokeStyle='rgba(0,229,255,0.8)'; ctx.lineWidth=1.5;
  ctx.beginPath(); ctx.ellipse(cx,my+2,18,Math.max(2,aperture*0.45),0,0,Math.PI*2); ctx.stroke();

  // shoulder data ports (replace earrings)
  function port(x,y){
    ctx.fillStyle='#151d2e'; ctx.beginPath(); ctx.arc(x,y,7,0,Math.PI*2); ctx.fill();
    ctx.strokeStyle='#00E5FF'; ctx.stroke();
    ctx.fillStyle='rgba(0,229,255,0.6)'; ctx.beginPath(); ctx.arc(x,y,3,0,Math.PI*2); ctx.fill();
  }
  port(96,220); port(224,220);

  // HUD readout: state tag
  ctx.save();
  ctx.font='600 9px ui-monospace,Consolas,monospace';
  ctx.fillStyle='rgba(0,229,255,0.55)';
  ctx.fillText('UNIT: ARIA-7 // '+((window.currentState||'Unknown').toString().slice(0,14)),24,36);
  ctx.restore();

  requestAnimationFrame(draw);
 }
 requestAnimationFrame(draw);
})();
</script>
</body></html>"""


class _GroqWorkerV2(QObject):
    finished = pyqtSignal(str, str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        state_name: str,
        user_text: str,
        conversation_history: list[dict[str, str]],
        *,
        crime_stats_text: str | None = None,
        recent_headlines: list[str] | None = None,
    ) -> None:
        super().__init__()
        self._state = state_name
        self._user = user_text
        self._history = conversation_history
        self._crime = crime_stats_text
        self._heads = recent_headlines

    def run(self) -> None:
        try:
            display, speech = send_to_aria(
                self._state,
                self._user,
                self._history,
                crime_stats_text=self._crime,
                recent_headlines=self._heads,
            )
            self.finished.emit(display, speech)
        except Exception as e:
            self.failed.emit(str(e).split("\n")[0][:180])


class AriaAvatarCenter(QWidget):
    """V2 ARIA panel with human avatar + strict voice state machine."""

    aria_spoke = pyqtSignal(str)
    user_spoke = pyqtSignal(str)

    def __init__(self, state_name: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._state_name = (state_name or "Unknown").strip() or "Unknown"
        self._history: deque[str] = deque(maxlen=8)
        self._aria_conv_history: list[dict[str, str]] = []
        self._aria_crime_stats_text: str | None = None
        self._aria_context_headlines: list[str] = []
        self._aria_crisis_level: float = 5.0

        self._fsm = VoiceStateMachine()
        self._groq_thread: QThread | None = None
        self._groq_worker: _GroqWorkerV2 | None = None

        self.voice = VoiceManager(self)
        self.voice.on_heard.connect(self._on_voice_heard)
        self.voice.on_failed.connect(self._on_voice_failed)
        self.voice.on_status_change.connect(self._on_voice_status)
        self.voice.on_speaking_start.connect(self._on_voice_speaking_start)
        self.voice.on_speaking_end.connect(self._on_voice_speaking_end)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        title = QLabel("ARIA — Voice Intelligence")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color:#dce6f2;font-weight:800;font-size:14px;letter-spacing:.14em;")
        root.addWidget(title)

        frame = QFrame()
        frame.setStyleSheet("QFrame{background:#0a0a14;border:1px solid rgba(0,255,204,.28);border-radius:16px;}")
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(8, 8, 8, 8)

        self._web = QWebEngineView(frame)
        self._web.setFixedHeight(470)
        self._web.setStyleSheet("background:transparent;border:none;")
        self._web.setHtml(ARIA_HUMAN_HTML, QUrl("http://aria.crisis.local/"))
        fl.addWidget(self._web)
        root.addWidget(frame)

        mic_row = QHBoxLayout()
        mic_row.addStretch(1)
        self._mic_btn = QPushButton("🎙")
        self._mic_btn.setFixedSize(82, 82)
        self._mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mic_btn.clicked.connect(self._on_mic_clicked)
        mic_row.addWidget(self._mic_btn)
        mic_row.addStretch(1)
        root.addLayout(mic_row)

        self._mic_state_lbl = QLabel("SPACE: transmit")
        self._mic_state_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._mic_state_lbl)

        self._subtitle = QLabel("")
        self._subtitle.setWordWrap(True)
        self._subtitle.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self._subtitle.setStyleSheet("color:#d9d9e7;font-size:12px;font-weight:700;")
        root.addWidget(self._subtitle)

        self._history_view = QTextEdit()
        self._history_view.setReadOnly(True)
        self._history_view.setMinimumHeight(112)
        self._history_view.setStyleSheet(
            "QTextEdit{background:#0d0d1a;border:1px solid rgba(255,34,0,.2);border-radius:10px;"
            "color:#e8ecf2;font-size:11px;font-weight:700;padding:8px;}"
        )
        root.addWidget(self._history_view)
        self._sync_mic_visual()

        sc_space = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        sc_space.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc_space.activated.connect(self._on_mic_clicked)
        sc_esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        sc_esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc_esc.activated.connect(self._interrupt_to_listen)

    def _js(self, code: str) -> None:
        self._web.page().runJavaScript(code)

    def _set_avatar_mode(self) -> None:
        s = self._fsm.state
        if s == VoiceState.LISTENING:
            self._js("setExpression('alert');setState('listening');")
        elif s == VoiceState.PROCESSING:
            self._js("setExpression('thinking');setState('thinking');")
        elif s == VoiceState.ARIA_SPEAKING:
            self._js("setExpression('neutral');setState('talking');setTalking(true);")
        else:
            self._js("setTalking(false);setExpression('neutral');setState('idle');")

    def _sync_mic_visual(self) -> None:
        s = self._fsm.state
        if s == VoiceState.IDLE:
            self._mic_btn.setText("🎙")
            self._mic_btn.setStyleSheet(
                "QPushButton{background:#cc1c14;color:#fff;border:2px solid rgba(255,180,160,.9);border-radius:41px;font-size:30px;}"
            )
            self._mic_state_lbl.setText("SPACE: transmit")
            self._mic_state_lbl.setStyleSheet("color:#9fd2d9;font-size:10px;font-weight:800;letter-spacing:.14em;")
        elif s == VoiceState.LISTENING:
            self._mic_btn.setText("〰")
            self._mic_btn.setStyleSheet(
                "QPushButton{background:#1eaa4f;color:#fff;border:2px solid rgba(190,255,210,.9);border-radius:41px;font-size:28px;}"
            )
            self._mic_state_lbl.setText("LISTENING...")
            self._mic_state_lbl.setStyleSheet("color:#75f1a8;font-size:10px;font-weight:900;letter-spacing:.14em;")
        elif s == VoiceState.PROCESSING:
            self._mic_btn.setText("◌")
            self._mic_btn.setStyleSheet(
                "QPushButton{background:#d6921f;color:#fff;border:2px solid rgba(255,230,160,.9);border-radius:41px;font-size:28px;}"
            )
            self._mic_state_lbl.setText("PROCESSING...")
            self._mic_state_lbl.setStyleSheet("color:#ffd48b;font-size:10px;font-weight:900;letter-spacing:.14em;")
        else:
            self._mic_btn.setText("🔊")
            self._mic_btn.setStyleSheet(
                "QPushButton{background:#2b6be6;color:#fff;border:2px solid rgba(180,210,255,.9);border-radius:41px;font-size:28px;}"
            )
            self._mic_state_lbl.setText("CLICK TO INTERRUPT")
            self._mic_state_lbl.setStyleSheet("color:#9cc2ff;font-size:10px;font-weight:900;letter-spacing:.14em;")

    def _set_state(self, state: VoiceState) -> None:
        self._fsm.set(state)
        self._set_avatar_mode()
        self._sync_mic_visual()

    def _append_history(self, line: str) -> None:
        self._history.append(line)
        self._history_view.setPlainText("\n".join(self._history))
        sb = self._history_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _set_subtitle(self, text: str) -> None:
        self._subtitle.setText(text)

    def set_aria_voice_context(
        self,
        *,
        crime_stats_text: str | None = None,
        recent_headlines: list[str] | None = None,
        crisis_level: float | None = None,
    ) -> None:
        if crime_stats_text is not None:
            self._aria_crime_stats_text = crime_stats_text
        if recent_headlines is not None:
            self._aria_context_headlines = list(recent_headlines)
        if crisis_level is not None:
            self._aria_crisis_level = float(crisis_level)

    def set_state(self, state_name: str) -> None:
        self._state_name = (state_name or "").strip() or "Unknown"
        logger.debug("ARIA state set to: %s", self._state_name)
        self._js(f"window.currentState = {json.dumps(self._state_name)};")

    def set_state_name(self, name: str) -> None:
        self.set_state(name)

    def export_headlines(self) -> list[str]:
        return list(self._history)

    def try_play_dashboard_intro_on_show(self) -> None:
        # No auto speech by design (fix for interrupt/listen bug).
        pass

    def reset_intro_for_next_dashboard_visit(self) -> None:
        pass

    def _interrupt_to_listen(self) -> None:
        if self._fsm.state == VoiceState.ARIA_SPEAKING:
            self.voice.stop_speaking()
            self.voice.start_listening()
        elif self._fsm.state == VoiceState.LISTENING:
            self.voice.cancel_listening()

    def _on_mic_clicked(self) -> None:
        print("[UI] Mic button clicked")
        s = self._fsm.state
        if s == VoiceState.ARIA_SPEAKING:
            self._interrupt_to_listen()
            return
        if s == VoiceState.PROCESSING:
            return
        if s == VoiceState.LISTENING:
            self.voice.cancel_listening()
            self.voice.reset_idle()
            self._set_state(VoiceState.IDLE)
            self._set_subtitle("Listening cancelled.")
            return
        self.voice.start_listening()

    def _on_voice_heard(self, text: str) -> None:
        print(f"[UI] Processing: {text}")
        self.user_spoke.emit(text)
        self._append_history(f"You: {text}")
        self._set_subtitle(f"You: {text}")
        self._set_state(VoiceState.PROCESSING)
        self._run_groq(text)

    def _on_voice_failed(self, msg: str) -> None:
        self._set_subtitle(f"Sorry Commander, {msg}")
        self._set_state(VoiceState.IDLE)

    def _on_voice_status(self, status: str) -> None:
        u = status.upper()
        if status not in ("READY", "CLICK TO INTERRUPT", "PROCESSING"):
            self._set_subtitle(status)
        if "CLICK" in u or status == "CLICK TO INTERRUPT":
            self._set_state(VoiceState.ARIA_SPEAKING)
        elif u == "LISTENING" or "LISTEN" in u or "CALIBRATING" in u:
            self._set_state(VoiceState.LISTENING)
        elif "PROCESS" in u:
            self._set_state(VoiceState.PROCESSING)
        elif u == "READY":
            self._set_state(VoiceState.IDLE)
        labels = {
            "LISTENING": "● LISTENING...",
            "PROCESSING": "◌ PROCESSING...",
            "READY": "SPACE: transmit",
            "CLICK TO INTERRUPT": "◼ CLICK TO INTERRUPT",
        }
        mic_lbl = labels.get(status, status)
        safe = json.dumps(mic_lbl)
        self._js(f"var el=document.getElementById('mic-label'); if(el) el.textContent = {safe};")

    def _on_voice_speaking_start(self) -> None:
        self._js("setTalking(true);")
        self._set_state(VoiceState.ARIA_SPEAKING)

    def _on_voice_speaking_end(self) -> None:
        self._js("setTalking(false);")

    def _run_groq(self, user_text: str) -> None:
        self._cleanup_groq()
        self._groq_thread = QThread(self)
        self._groq_worker = _GroqWorkerV2(
            self._state_name,
            user_text,
            self._aria_conv_history,
            crime_stats_text=self._aria_crime_stats_text,
            recent_headlines=self._aria_context_headlines or None,
        )
        self._groq_worker.moveToThread(self._groq_thread)
        self._groq_thread.started.connect(self._groq_worker.run)
        self._groq_worker.finished.connect(self._on_groq_done)
        self._groq_worker.failed.connect(self._on_groq_fail)
        self._groq_worker.finished.connect(self._groq_thread.quit)
        self._groq_worker.failed.connect(self._groq_thread.quit)
        self._groq_thread.finished.connect(self._groq_worker.deleteLater)
        self._groq_thread.finished.connect(self._groq_thread.deleteLater)
        self._groq_thread.finished.connect(self._on_groq_thread_finished)
        self._groq_thread.start()

    def _cleanup_groq(self) -> None:
        if self._groq_thread is not None:
            try:
                if self._groq_thread.isRunning():
                    self._groq_thread.quit()
                    self._groq_thread.wait(600)
            except RuntimeError:
                pass
            self._groq_thread = None
            self._groq_worker = None

    def _on_groq_thread_finished(self) -> None:
        th = self.sender()
        if th is not None and th is not self._groq_thread:
            return
        self._groq_thread = None
        self._groq_worker = None

    def _on_groq_done(self, display: str, speech: str) -> None:
        disp = display or "No response from ARIA."
        say = (speech or "").strip() or disp
        self._append_history(f"ARIA: {disp}")
        self._set_subtitle(f"ARIA: {disp}")
        self.aria_spoke.emit(disp)
        self.voice.speak(say)

    def _on_groq_fail(self, msg: str) -> None:
        self._set_subtitle(f"ARIA error: {msg}")
        self.voice.reset_idle()
        self._set_state(VoiceState.IDLE)
