from __future__ import annotations

import html as html_std
import json
import logging
import random
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import pyqtgraph as pg
from PyQt6.QtCore import QObject, QThread, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QHideEvent, QShowEvent
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from crisis_command.screens.avatar_center_widget import AriaAvatarCenter
from crisis_command.services import groq_service
from crisis_command.services.groq_service import get_ai_advice


logger = logging.getLogger(__name__)


def _qthread_is_running(thread: QThread | None) -> bool:
    """Safe isRunning() — Qt may delete the C++ object after deleteLater(); stale refs raise RuntimeError."""
    if thread is None:
        return False
    try:
        return thread.isRunning()
    except RuntimeError:
        return False


@dataclass(frozen=True)
class CrimeStats:
    total_crimes: int
    crime_rate_per_lakh: float
    population: int
    top_types: list[tuple[str, int]]
    bar_values: list[tuple[str, int]]


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def buildCrimeStats(state_name: str) -> CrimeStats:
    """
    Placeholder "NCRB 2022 approximation":
    produces deterministic-ish numbers per state.
    """
    # Deterministic seed from state name.
    seed = sum(ord(c) for c in state_name) % 1000
    rnd = random.Random(seed)

    total = rnd.randint(28000, 98000)
    population = rnd.randint(4_000_000, 110_000_000)
    crime_rate = (total / max(1, population)) * 100_000
    crime_rate = round(_clamp(crime_rate, 12.0, 210.0), 1)

    # Category weights.
    categories = ["Cyber Crime", "Violence", "Fraud", "Theft", "Homicide", "Harassment"]
    base = [rnd.randint(6_000, 22_000) for _ in categories]
    scale = max(1, total)
    values = [int(v / sum(base) * scale) for v in base]

    bar_values = list(zip(categories, values))
    bar_values.sort(key=lambda x: x[1], reverse=True)
    top_types = bar_values[:3]

    # Ensure the numbers feel consistent.
    total_crimes = sum(v for _, v in bar_values[:5]) + rnd.randint(1000, 8000)

    return CrimeStats(
        total_crimes=total_crimes,
        crime_rate_per_lakh=crime_rate,
        population=population,
        top_types=top_types,
        bar_values=bar_values[:6],
    )


class AdvisorWorker(QObject):
    finished = pyqtSignal(str)

    def __init__(self, state_name: str, user_message: str, recent_headlines: list[str]) -> None:
        super().__init__()
        self._state_name = state_name
        self._user_message = user_message
        self._recent_headlines = recent_headlines

    def run(self) -> None:
        try:
            text = get_ai_advice(self._state_name, self._user_message, self._recent_headlines)
            self.finished.emit(text or "")
        except Exception as e:
            logger.exception("AI advisor request failed")
            self.finished.emit(
                f"Sorry — the advisor hit an error ({type(e).__name__}). "
                "Check GROQ_API_KEY in .env and your network, then try again."
            )


class StateDashboardScreen(QWidget):
    def __init__(
        self,
        player_name: str = "",
        state_name: str = "",
        on_back: Optional[Callable[[], None]] = None,
        on_export_requested: Optional[Callable[[dict], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._player_name = player_name
        self._state_name = state_name
        self._on_back = on_back
        self._on_export_requested = on_export_requested
        self._advisor_thread: QThread | None = None
        self._advisor_worker: AdvisorWorker | None = None
        self._advisor_typing_timer: QTimer | None = None
        self._advisor_typing_step = 0
        self._recent_headlines: list[str] = []
        self._latest_ai_advice: str = ""
        self._last_crisis_level: float = 0.0

        self._aria_intro_show_timer = QTimer(self)
        self._aria_intro_show_timer.setSingleShot(True)
        self._aria_intro_show_timer.setInterval(450)
        self._aria_intro_show_timer.timeout.connect(self._play_aria_intro_if_dashboard_visible)

        self.setStyleSheet("background-color: #000000;")

        # Full-page scroll: short windows can reach legal panel + ARIA without clipping.
        page = QWidget()
        page.setObjectName("dashboardPage")
        root = QVBoxLayout(page)
        root.setContentsMargins(22, 18, 22, 20)
        root.setSpacing(16)

        scroll = QScrollArea(self)
        scroll.setObjectName("dashboardScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setStyleSheet(
            """
            QScrollArea#dashboardScroll {
              background: #000000;
              border: none;
            }
            QScrollArea#dashboardScroll > QWidget > QWidget#dashboardPage {
              background: #000000;
            }
            QScrollArea#dashboardScroll QScrollBar:vertical {
              background: #08080c;
              width: 10px;
              margin: 0;
              border-radius: 5px;
            }
            QScrollArea#dashboardScroll QScrollBar::handle:vertical {
              background: rgba(255, 59, 29, 0.42);
              border-radius: 5px;
              min-height: 36px;
            }
            QScrollArea#dashboardScroll QScrollBar::handle:vertical:hover {
              background: rgba(255, 80, 50, 0.55);
            }
            QScrollArea#dashboardScroll QScrollBar::add-line:vertical,
            QScrollArea#dashboardScroll QScrollBar::sub-line:vertical {
              height: 0;
            }
            """
        )
        scroll.setWidget(page)

        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        shell.addWidget(scroll)

        # Header row: optional back button.
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)

        header.addStretch(1)
        if self._on_back is not None:
            back_btn = QPushButton("BACK")
            back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            back_btn.setFixedWidth(140)
            back_btn.setStyleSheet(
                """
                QPushButton {
                  color: #e8eaef;
                  background-color: rgba(8, 0, 0, 0.88);
                  border: 1px solid #FF2200;
                  border-radius: 10px;
                  font-weight: 900;
                  letter-spacing: 0.14em;
                  font-size: 12px;
                  padding: 10px 14px;
                }
                QPushButton:hover {
                  border: 1px solid #ff5533;
                  background-color: rgba(18, 4, 4, 0.95);
                }
                """
            )
            back_btn.clicked.connect(self._on_back)
            header.addWidget(back_btn, alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        root.addLayout(header)

        # Severity card + export action.
        top_row = QHBoxLayout()
        top_row.setSpacing(12)
        self.crisis_level_label = QLabel("CRISIS LEVEL: -- / 10")
        self.crisis_level_label.setStyleSheet(
            "color: #ff8a2d; font-size: 20px; font-weight: 800; "
            "font-family: ui-monospace, 'Cascadia Mono', Consolas, monospace; "
            "letter-spacing: 0.06em; "
            "background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(12,4,4,0.95), stop:1 rgba(6,6,10,0.98)); "
            "border: 1px solid rgba(255,34,0,0.45); "
            "border-radius: 10px; padding: 12px 16px;"
        )
        top_row.addWidget(self.crisis_level_label, 1)

        self.export_btn = QPushButton("EXPORT REPORT")
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.setFixedWidth(190)
        self.export_btn.setStyleSheet(
            """
            QPushButton {
              color: #0a0303;
              background-color: #FF2200;
              border: 1px solid rgba(255, 120, 80, 0.9);
              border-radius: 10px;
              font-weight: 900;
              letter-spacing: 0.1em;
              font-size: 11px;
              padding: 12px 14px;
            }
            QPushButton:hover {
              background-color: #ff3a18;
              border: 1px solid rgba(255, 180, 140, 1);
            }
            QPushButton:pressed { background-color: #cc1a00; }
            """
        )
        self.export_btn.clicked.connect(self._emit_export_payload)
        top_row.addWidget(self.export_btn, 0, Qt.AlignmentFlag.AlignRight)
        root.addLayout(top_row)

        cols = QHBoxLayout()
        cols.setSpacing(20)

        # LEFT: state intel + chart
        left = QVBoxLayout()
        left.setSpacing(12)

        intel_hdr = QLabel("STATE INTEL")
        intel_hdr.setStyleSheet(
            "color: rgba(0, 200, 200, 0.55); font-weight: 800; font-size: 10px; "
            "letter-spacing: 0.22em; font-family: ui-monospace, Consolas, monospace;"
        )

        self.state_heading = QLabel("")
        self.state_heading.setStyleSheet(
            "color: #FF2200; font-weight: 800; font-size: 22px; "
            "letter-spacing: 0.12em; text-transform: uppercase;"
        )

        self.left_kpis = QLabel("")
        self.left_kpis.setStyleSheet(
            "color: rgba(200, 208, 220, 0.92); font-weight: 700; font-size: 12px; "
            "line-height: 1.45; font-family: system-ui, Segoe UI, sans-serif;"
        )
        self.left_kpis.setWordWrap(True)

        self.chart = pg.PlotWidget()
        self.chart.setBackground(pg.mkColor("#08080e"))
        self.chart.setFixedHeight(248)
        self.chart.showGrid(x=True, y=True, alpha=0.18)
        _axis_pen = pg.mkPen(color=(90, 100, 130))
        _text_pen = pg.mkPen(color=(190, 198, 212))
        for _name in ("bottom", "left"):
            _ax = self.chart.getAxis(_name)
            _ax.setPen(_axis_pen)
            _ax.setTextPen(_text_pen)
        self.chart.getPlotItem().setContentsMargins(8, 10, 12, 18)
        self.chart.getPlotItem().layout.setSpacing(0)

        self.population_lbl = QLabel("")
        self.population_lbl.setStyleSheet(
            "color: rgba(140, 150, 168, 0.9); font-weight: 700; font-size: 11px; "
            "font-family: ui-monospace, Consolas, monospace;"
        )
        self.population_lbl.setWordWrap(True)

        left.addWidget(intel_hdr)
        left.addWidget(self.state_heading)
        left.addWidget(self.left_kpis)

        chart_shell = QFrame()
        chart_shell.setStyleSheet(
            """
            QFrame {
              background: rgba(6, 8, 14, 0.92);
              border: 1px solid rgba(255, 34, 0, 0.22);
              border-radius: 14px;
            }
            """
        )
        chart_l = QVBoxLayout(chart_shell)
        chart_l.setContentsMargins(8, 8, 8, 8)
        chart_l.addWidget(self.chart)
        left.addWidget(chart_shell)

        left.addWidget(self.population_lbl)

        left_card = QFrame()
        left_card.setStyleSheet(
            """
            QFrame {
              background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                stop:0 rgba(10,8,12,0.97), stop:1 rgba(4,4,8,0.99));
              border: 1px solid rgba(255, 59, 29, 0.28);
              border-radius: 16px;
            }
            """
        )
        left_card_l = QVBoxLayout(left_card)
        left_card_l.setContentsMargins(16, 16, 16, 16)
        left_card_l.addLayout(left)

        left_wrap = QWidget()
        _lw = QVBoxLayout(left_wrap)
        _lw.setContentsMargins(0, 0, 0, 0)
        _lw.addWidget(left_card)
        left_wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        # CENTER: ARIA voice avatar (replaces Live Intelligence Feed)
        center = QVBoxLayout()
        center.setSpacing(0)
        self.aria_center = AriaAvatarCenter(state_name=self._state_name or "Unknown", parent=page)
        self.aria_center.setMinimumWidth(340)
        self.aria_center.aria_spoke.connect(self._on_aria_voice_reply)
        center.addWidget(self.aria_center, 0)

        center_wrap = QWidget()
        center_wrap.setLayout(center)
        center_wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        # RIGHT: advisor + legal (wider stretch to fill wide displays)
        right = QVBoxLayout()
        right.setSpacing(12)

        adv_hdr = QLabel("STRATEGIC ADVISOR")
        adv_hdr.setStyleSheet(
            "color: rgba(0, 200, 200, 0.5); font-weight: 800; font-size: 10px; "
            "letter-spacing: 0.2em; font-family: ui-monospace, Consolas, monospace;"
        )
        right_heading = QLabel("AI Advisor")
        right_heading.setStyleSheet(
            "color: #e8ecf4; font-weight: 800; font-size: 16px; "
            "letter-spacing: 0.14em; text-transform: uppercase;"
        )

        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.chat_display.setStyleSheet(
            """
            QTextEdit {
              background: rgba(5, 6, 12, 0.94);
              border: 1px solid rgba(0, 200, 200, 0.2);
              border-radius: 12px;
              color: #dce0ea;
              font-weight: 650;
              font-size: 12px;
              padding: 12px 14px;
              font-family: system-ui, Segoe UI, sans-serif;
              line-height: 1.4;
            }
            """
        )
        self.chat_typing = QLabel("")
        self.chat_typing.setStyleSheet(
            "color: rgba(0, 200, 200, 0.75); font-weight: 800; font-size: 11px; "
            "font-family: ui-monospace, Consolas, monospace;"
        )
        self.chat_typing.hide()

        self.chat_input = QLineEdit()
        self.chat_display.setMinimumHeight(240)
        self.chat_input.setPlaceholderText("Ask the AI advisor about risks, routes, and actions...")
        self.chat_input.setStyleSheet(
            """
            QLineEdit {
              background: rgba(6, 8, 14, 0.9);
              border: 1px solid rgba(255, 59, 29, 0.25);
              border-radius: 10px;
              color: #f0f2f8;
              font-weight: 650;
              font-size: 12px;
              padding: 11px 14px;
            }
            QLineEdit:focus {
              border: 1px solid rgba(0, 200, 200, 0.45);
              outline: none;
            }
            """
        )

        self.send_btn = QPushButton("SEND")
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setFixedWidth(108)
        self.send_btn.setStyleSheet(
            """
            QPushButton {
              color: #0a0303;
              background-color: #FF2200;
              border: 1px solid rgba(255, 140, 100, 0.85);
              border-radius: 10px;
              font-weight: 900;
              letter-spacing: 0.12em;
              font-size: 11px;
              padding: 11px 12px;
            }
            QPushButton:hover { background-color: #ff3a18; }
            QPushButton:pressed { background-color: #cc1a00; }
            """
        )

        chat_row = QHBoxLayout()
        chat_row.setSpacing(12)
        chat_row.addWidget(self.chat_input, 1)
        chat_row.addWidget(self.send_btn)

        self.legal_heading = QLabel("Legal Reference")
        self.legal_heading.setStyleSheet(
            "color: #e8ecf4; font-weight: 800; font-size: 13px; "
            "letter-spacing: 0.12em; text-transform: uppercase;"
        )

        self.legal_panel = QListWidget()
        self.legal_panel.setStyleSheet(
            """
            QListWidget {
              background: rgba(5, 6, 12, 0.92);
              border: 1px solid rgba(255, 34, 0, 0.22);
              border-radius: 12px;
              color: #d8dce6;
              padding: 4px;
            }
            QListWidget::item {
              border: none;
              color: #d8dce6;
              font-weight: 650;
              font-size: 11px;
              padding: 8px 10px;
              border-radius: 8px;
            }
            QListWidget::item:selected {
              background: rgba(255, 34, 0, 0.15);
            }
            QListWidget::item:hover {
              background: rgba(0, 200, 200, 0.08);
            }
            """
        )
        self.legal_panel.setFixedHeight(160)
        self.legal_panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        # Fill placeholder legal cards.
        self._populate_legal_reference()

        right.addWidget(adv_hdr)
        right.addWidget(right_heading)
        right.addWidget(self.chat_display, 1)
        right.addWidget(self.chat_typing)
        right.addLayout(chat_row)
        right.addWidget(self.legal_heading)
        right.addWidget(self.legal_panel, 0)

        right_card = QFrame()
        right_card.setStyleSheet(
            """
            QFrame {
              background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                stop:0 rgba(10,8,12,0.97), stop:1 rgba(4,4,8,0.99));
              border: 1px solid rgba(0, 200, 200, 0.2);
              border-radius: 16px;
            }
            """
        )
        right_card_l = QVBoxLayout(right_card)
        right_card_l.setContentsMargins(16, 16, 16, 16)
        right_card_l.addLayout(right)

        right_wrap = QWidget()
        _rw = QVBoxLayout(right_wrap)
        _rw.setContentsMargins(0, 0, 0, 0)
        _rw.addWidget(right_card)
        right_wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        # Wider side columns on large windows: 38% / 26% / 36%
        cols.addWidget(left_wrap, 38)
        cols.addWidget(center_wrap, 26)
        cols.addWidget(right_wrap, 36)
        root.addLayout(cols, 0)

        self.send_btn.clicked.connect(self._send_chat)
        self.chat_input.returnPressed.connect(self._send_chat)

        # Seed UI with initial state.
        if self._state_name:
            self.setStateName(self._state_name)

    def _populate_legal_reference(self) -> None:
        self.legal_panel.clear()
        placeholder_sections = [
            "IPC Section (placeholder): Investigations & reporting procedure",
            "IPC Section (placeholder): Evidence handling & escalation criteria",
            "IPC Section (placeholder): Coordination, notifications, and timelines",
        ]
        for s in placeholder_sections:
            self.legal_panel.addItem(s)

    def setPlayerName(self, player_name: str) -> None:
        self._player_name = player_name
        self._refresh_state_content(reaction_only=True)

    def setStateName(self, state_name: str) -> None:
        self._state_name = state_name
        self._refresh_state_content()

    def _refresh_state_content(self, reaction_only: bool = False) -> None:
        stats = buildCrimeStats(self._state_name)

        if not reaction_only:
            self.state_heading.setText(self._state_name)

            top3_text = "\n".join([f"{typ}: {count:,}" for typ, count in stats.top_types])
            self.left_kpis.setText(
                "Total Crimes: "
                f"{stats.total_crimes:,}\n"
                f"Crime Rate: {stats.crime_rate_per_lakh:.1f} / lakh\n"
                f"Top Crime Types:\n{top3_text}"
            )
            self.population_lbl.setText(
                f"Population: {stats.population:,} (placeholder) "
                f"| Data: NCRB 2022 approximation"
            )

            self._build_bar_chart(stats.bar_values)
            self._update_crisis_level(stats=stats)
            self.aria_center.set_aria_voice_context(
                crime_stats_text=groq_service.format_aria_crime_stats_narrative(self._state_name or "Unknown"),
                crisis_level=self._last_crisis_level,
                recent_headlines=[],
            )

        self.aria_center.set_state(self._state_name)

    def showEvent(self, event: QShowEvent) -> None:  # type: ignore[override]
        super().showEvent(event)
        self.aria_center.set_state(self._state_name)
        self._aria_intro_show_timer.stop()
        self._aria_intro_show_timer.start()

    def hideEvent(self, event: QHideEvent) -> None:  # type: ignore[override]
        self._aria_intro_show_timer.stop()
        self.aria_center.reset_intro_for_next_dashboard_visit()
        super().hideEvent(event)

    def _play_aria_intro_if_dashboard_visible(self) -> None:
        if self.isVisible():
            self.aria_center.try_play_dashboard_intro_on_show()

    def _on_aria_voice_reply(self, text: str) -> None:
        """Voice replies from center ARIA feed the crisis meter."""
        self._update_crisis_level(assessment_text=text)

    def _build_bar_chart(self, bar_values: list[tuple[str, int]]) -> None:
        self.chart.clear()

        labels = [k for k, _ in bar_values]
        values = [v for _, v in bar_values]

        n = len(values)
        for i, v in enumerate(values):
            t = (i / max(n - 1, 1)) * 0.9
            r, g, b = 255, int(48 + t * 55), int(28 + t * 35)
            bar = pg.BarGraphItem(
                x=[i],
                height=[v],
                width=0.56,
                brush=pg.mkBrush(r, g, b, 235),
                pen=pg.mkPen(int(r * 0.55), int(g * 0.45), int(b * 0.4), width=1.4),
            )
            self.chart.addItem(bar)
        self.chart.getAxis("bottom").setTicks([[(i, lbl) for i, lbl in enumerate(labels)]])

        max_v = max(values) if values else 1
        self.chart.setYRange(0, max_v * 1.12)

    def _append_chat(self, text: str, is_user: bool = False) -> None:
        prefix = "You: " if is_user else "Advisor: "
        self.chat_display.append(f"<span style='color:#ffffff; font-weight:900;'>{prefix}{text}</span>")

    def _advisor_reply_is_briefing_format(self, text: str) -> bool:
        for line in text.splitlines():
            s = line.strip()
            if s:
                return s.startswith("ASSESSMENT:")
        return False

    def _append_conversational_ai_response(self, text: str) -> None:
        t = text.strip()
        if not t:
            self._append_chat("No response from advisor.", is_user=False)
            return
        safe = html_std.escape(t).replace("\n", "<br>")
        self.chat_display.append(
            "<span style='color:#ffffff; font-weight:1000;'>Advisor:</span> "
            f"<span style='color:#d9d9e7; font-weight:800; line-height:1.45;'>{safe}</span>"
        )
        self.chat_display.append("")

    def _append_structured_ai_response(self, text: str) -> None:
        color_map = {
            "ASSESSMENT:": "#ffffff",
            "IPC SECTION:": "#ffbf66",
            "IMMEDIATE STEPS:": "#7CFC8A",
            "WHO TO CONTACT:": "#66b3ff",
            "CITIZEN POWER:": "#ff6666",
        }
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if not lines:
            self._append_chat("No response from advisor.", is_user=False)
            return

        self.chat_display.append("<span style='color:#ffffff; font-weight:1000;'>Advisor:</span>")
        for line in lines:
            matched = False
            for key, color in color_map.items():
                if line.startswith(key):
                    self.chat_display.append(
                        f"<span style='color:{color}; font-weight:900;'>{line}</span>"
                    )
                    matched = True
                    break
            if not matched:
                self.chat_display.append(
                    f"<span style='color:#eaeaf2; font-weight:900;'>{line}</span>"
                )
        self.chat_display.append("")

    def _append_ai_advisor_reply(self, text: str) -> None:
        if self._advisor_reply_is_briefing_format(text):
            self._append_structured_ai_response(text)
        else:
            self._append_conversational_ai_response(text)

    def _start_advisor_typing(self) -> None:
        self.chat_typing.show()
        self._advisor_typing_step = 0
        self.chat_typing.setText("AI Advisor typing")
        if self._advisor_typing_timer is None:
            self._advisor_typing_timer = QTimer(self)
            self._advisor_typing_timer.setInterval(300)
            self._advisor_typing_timer.timeout.connect(self._tick_advisor_typing)
        self._advisor_typing_timer.start()

    def _tick_advisor_typing(self) -> None:
        self._advisor_typing_step = (self._advisor_typing_step + 1) % 4
        dots = "." * self._advisor_typing_step
        self.chat_typing.setText(f"AI Advisor typing{dots}")

    def _stop_advisor_typing(self) -> None:
        if self._advisor_typing_timer is not None:
            self._advisor_typing_timer.stop()
        self.chat_typing.hide()

    def _on_advisor_thread_finished(self) -> None:
        self._advisor_thread = None
        self._advisor_worker = None

    def _fetch_advisor_response(self, user_msg: str) -> None:
        if _qthread_is_running(self._advisor_thread):
            assert self._advisor_thread is not None
            self._advisor_thread.quit()
            self._advisor_thread.wait(500)

        self._start_advisor_typing()
        self._advisor_thread = QThread(self)
        self._advisor_worker = AdvisorWorker(
            state_name=self._state_name or "Unknown State",
            user_message=user_msg,
            recent_headlines=self._recent_headlines[:5],
        )
        self._advisor_worker.moveToThread(self._advisor_thread)

        self._advisor_thread.started.connect(self._advisor_worker.run)
        self._advisor_worker.finished.connect(self._on_advisor_ready)
        self._advisor_worker.finished.connect(self._advisor_thread.quit)
        self._advisor_thread.finished.connect(self._on_advisor_thread_finished)
        self._advisor_thread.finished.connect(self._advisor_worker.deleteLater)
        self._advisor_thread.finished.connect(self._advisor_thread.deleteLater)
        self._advisor_thread.start()

    def _on_advisor_ready(self, response_text: str) -> None:
        self._stop_advisor_typing()
        self._latest_ai_advice = response_text
        self._append_ai_advisor_reply(response_text)
        self._update_crisis_level(assessment_text=response_text)

    def _update_crisis_level(
        self,
        stats: Optional[CrimeStats] = None,
        news_count: Optional[int] = None,
        assessment_text: Optional[str] = None,
    ) -> None:
        if stats is None:
            stats = buildCrimeStats(self._state_name or "Unknown")
        if news_count is None:
            news_count = len(self._recent_headlines)
        if assessment_text is None:
            assessment_text = self._latest_ai_advice

        crime_component = min(10.0, max(0.0, stats.crime_rate_per_lakh / 20.0))
        news_component = min(3.0, news_count * 0.35)
        text = (assessment_text or "").lower()
        urgency_bonus = 0.0
        for kw, bump in (
            ("critical", 1.4),
            ("severe", 1.1),
            ("urgent", 0.9),
            ("escalat", 0.8),
            ("high", 0.6),
        ):
            if kw in text:
                urgency_bonus += bump
        score = min(10.0, round((crime_component * 0.62) + news_component + urgency_bonus, 1))
        self._last_crisis_level = score

        color = "#2ecc71"
        if score > 7.0:
            color = "#ff3b1d"
        elif score >= 5.0:
            color = "#ff8a2d"
        self.crisis_level_label.setText(f"CRISIS LEVEL: {score:.1f} / 10")
        self.crisis_level_label.setStyleSheet(
            f"color: {color}; font-size: 20px; font-weight: 800; "
            "font-family: ui-monospace, 'Cascadia Mono', Consolas, monospace; "
            "letter-spacing: 0.06em; "
            "background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(12,4,4,0.95), stop:1 rgba(6,6,10,0.98)); "
            "border: 1px solid rgba(255,34,0,0.45); "
            "border-radius: 10px; padding: 12px 16px;"
        )

    def get_report_payload(self) -> dict:
        voice_lines = self.aria_center.export_headlines()
        return {
            "state_name": self._state_name or "Unknown State",
            "crisis_level": self._last_crisis_level,
            "headlines": voice_lines[:8] if voice_lines else self._recent_headlines[:8],
            "ai_advice": self._latest_ai_advice or "No AI advice generated yet.",
            "ipc_sections": [self.legal_panel.item(i).text() for i in range(self.legal_panel.count())],
        }

    def _emit_export_payload(self) -> None:
        if self._on_export_requested is not None:
            self._on_export_requested(self.get_report_payload())

    def _send_chat(self) -> None:
        user_msg = self.chat_input.text().strip()
        if not user_msg:
            return
        self.chat_input.clear()
        self._append_chat(user_msg, is_user=True)
        self._fetch_advisor_response(user_msg)


# ============================================================================
# V2 Dashboard (overrides legacy class above)
# ============================================================================
from PyQt6.QtCore import QEasingCurve, QPropertyAnimation
from PyQt6.QtWidgets import QScrollBar

from crisis_command.screens.left_panel_widget import LeftPanelWidget


class _AdvisorWorkerV2(QObject):
    finished = pyqtSignal(str)

    def __init__(self, state_name: str, user_message: str, recent_headlines: list[str]) -> None:
        super().__init__()
        self._state_name = state_name
        self._user_message = user_message
        self._recent_headlines = recent_headlines

    def run(self) -> None:
        try:
            self.finished.emit(get_ai_advice(self._state_name, self._user_message, self._recent_headlines) or "")
        except Exception as e:
            logger.exception("advisor v2 failed")
            self.finished.emit(
                f"ASSESSMENT: Advisor error ({type(e).__name__}).\n"
                "LAW: Verify network and GROQ_API_KEY.\n"
                "ACTION: Retry in a moment.\n"
                "HELPLINE: 112 emergency.\n"
                "BOTTOM LINE: Local safety actions still apply."
            )


class StateDashboardScreen(QWidget):
    """V2 tactical dashboard with canvas intel chart, bubble chat, legal intel cards."""

    def __init__(
        self,
        player_name: str = "",
        state_name: str = "",
        on_back: Optional[Callable[[], None]] = None,
        on_export_requested: Optional[Callable[[dict], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._player_name = player_name
        self._state_name = state_name or "Unknown"
        self._on_back = on_back
        self._on_export_requested = on_export_requested
        self._recent_headlines: list[str] = []
        self._latest_ai_advice: str = ""
        self._last_crisis_level = 0.0
        self._advisor_thread: QThread | None = None
        self._advisor_worker: _AdvisorWorkerV2 | None = None
        self._advisor_typing_timer: QTimer | None = None
        self._advisor_typing_step = 0
        self._intro_seeded = False
        self._legal_cards: list[dict[str, str]] = []
        self._chat_scroll_anim: QPropertyAnimation | None = None
        self._session_file = Path(__file__).resolve().parents[2] / "conversations.json"
        self._sessions: list[dict] = []
        self._current_session: dict | None = None
        self._sidebar_open = True
        self._sidebar_anim: QPropertyAnimation | None = None

        self.setStyleSheet("background:#000;")
        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)

        page = QWidget()
        page.setObjectName("dashboardPage")
        root = QVBoxLayout(page)
        root.setContentsMargins(18, 14, 18, 16)
        root.setSpacing(12)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            "QScrollArea{background:#000;border:none;}QWidget#dashboardPage{background:#000;}"
        )
        scroll.setWidget(page)
        shell.addWidget(scroll)

        top = QHBoxLayout()
        top.addStretch(1)
        if self._on_back is not None:
            b = QPushButton("BACK")
            b.setFixedWidth(126)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton{background:#0a0000;color:#eaf0f8;border:1px solid #FF2200;border-radius:10px;"
                "font-size:12px;font-weight:900;letter-spacing:0.12em;padding:10px 14px;}"
                "QPushButton:hover{border-color:#ff5533;background:#160404;}"
            )
            b.clicked.connect(self._on_back)
            top.addWidget(b)
        root.addLayout(top)

        meter = QHBoxLayout()
        meter.setSpacing(10)
        self.crisis_level_label = QLabel("CRISIS LEVEL: -- / 10")
        self.crisis_level_label.setStyleSheet(
            "color:#ff8a2d;background:#0a0a14;border:1px solid rgba(255,34,0,0.45);border-radius:10px;"
            "padding:11px 14px;font-size:19px;font-weight:800;font-family:ui-monospace,Consolas;"
        )
        meter.addWidget(self.crisis_level_label, 1)
        self.export_btn = QPushButton("EXPORT REPORT")
        self.export_btn.setFixedWidth(180)
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.setStyleSheet(
            "QPushButton{background:#FF2200;color:#150505;border:1px solid rgba(255,140,100,0.9);"
            "border-radius:10px;font-size:11px;font-weight:900;letter-spacing:0.1em;padding:11px 12px;}"
            "QPushButton:hover{background:#ff3a18;}"
        )
        self.export_btn.clicked.connect(self._emit_export_payload)
        meter.addWidget(self.export_btn, 0, Qt.AlignmentFlag.AlignRight)
        root.addLayout(meter)

        cols = QHBoxLayout()
        cols.setSpacing(14)

        # Conversation history sidebar (ChatGPT-like recents)
        self.sidebar_wrap = QFrame()
        self.sidebar_wrap.setStyleSheet(
            "QFrame{background:#0a0a14;border:1px solid rgba(0,255,204,0.28);border-radius:12px;}"
        )
        self.sidebar_wrap.setMinimumWidth(220)
        self.sidebar_wrap.setMaximumWidth(220)
        side_l = QVBoxLayout(self.sidebar_wrap)
        side_l.setContentsMargins(8, 8, 8, 8)
        side_l.setSpacing(8)

        side_head = QHBoxLayout()
        self.sidebar_toggle_btn = QPushButton("◀")
        self.sidebar_toggle_btn.setFixedSize(18, 48)
        self.sidebar_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sidebar_toggle_btn.setStyleSheet(
            "QPushButton{background:#0d0d1a;color:#9ee7dc;border:1px solid rgba(0,255,204,0.25);border-radius:8px;font-weight:900;}"
            "QPushButton:hover{color:#00ffcc;}"
        )
        self.sidebar_toggle_btn.clicked.connect(self._toggle_sidebar)
        side_head.addWidget(self.sidebar_toggle_btn)
        aria_chip = QLabel("ARIA")
        aria_chip.setStyleSheet(
            "QLabel{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #093042, stop:1 #061620);"
            "color:#00ffcc;border:1px solid rgba(0,229,255,0.45);border-radius:10px;padding:3px 8px;"
            "font-size:10px;font-weight:900;letter-spacing:0.08em;}"
        )
        side_head.addWidget(aria_chip)
        side_t = QLabel("INTEL HISTORY")
        side_t.setStyleSheet("color:#00ffcc;font-size:12px;font-weight:900;letter-spacing:0.14em;")
        side_head.addWidget(side_t, 1)
        side_l.addLayout(side_head)

        self.history_scroll = QScrollArea()
        self.history_scroll.setWidgetResizable(True)
        self.history_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.history_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.history_scroll.setStyleSheet("QScrollArea{background:#080812;border:1px solid rgba(255,34,0,0.18);border-radius:8px;}")
        self.history_content = QWidget()
        self.history_layout = QVBoxLayout(self.history_content)
        self.history_layout.setContentsMargins(4, 4, 4, 4)
        self.history_layout.setSpacing(6)
        self.history_layout.addStretch(1)
        self.history_scroll.setWidget(self.history_content)
        side_l.addWidget(self.history_scroll, 1)

        self.new_session_btn = QPushButton("NEW SESSION")
        self.new_session_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_session_btn.setStyleSheet(
            "QPushButton{background:#0d0d1a;color:#ffb8b0;border:1px solid #FF2200;border-radius:8px;"
            "font-size:11px;font-weight:900;letter-spacing:0.12em;padding:8px;}"
            "QPushButton:hover{background:#170b0b;color:#ffd8d2;}"
        )
        self.new_session_btn.clicked.connect(self._new_session)
        side_l.addWidget(self.new_session_btn)

        self.left_panel = LeftPanelWidget(page)
        self.left_panel.setMinimumWidth(340)

        self.aria_center = AriaAvatarCenter(state_name=self._state_name, parent=page)
        self.aria_center.setMinimumWidth(320)
        self.aria_center.aria_spoke.connect(self._on_aria_voice_reply)

        right_card = QFrame()
        right_card.setStyleSheet(
            "QFrame{background:#0a0a14;border:1px solid rgba(0,255,204,0.2);border-radius:14px;}"
        )
        right_layout = QVBoxLayout(right_card)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(8)

        title = QLabel("AI Advisor")
        title.setStyleSheet("color:#eaf0f8;font-size:15px;font-weight:800;letter-spacing:0.1em;")
        right_layout.addWidget(title)

        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.chat_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chat_scroll.setStyleSheet("QScrollArea{background:#070a10;border:1px solid rgba(0,255,204,0.15);border-radius:10px;}")
        self.chat_content = QWidget()
        self.chat_layout = QVBoxLayout(self.chat_content)
        self.chat_layout.setContentsMargins(8, 8, 8, 8)
        self.chat_layout.setSpacing(8)
        self.chat_layout.addStretch(1)
        self.chat_scroll.setWidget(self.chat_content)
        self.chat_scroll.setMinimumHeight(260)
        right_layout.addWidget(self.chat_scroll, 1)

        self.chat_typing = QLabel("")
        self.chat_typing.setStyleSheet("color:rgba(0,255,204,0.8);font-size:11px;font-weight:800;")
        self.chat_typing.hide()
        right_layout.addWidget(self.chat_typing)

        row = QHBoxLayout()
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Ask ARIA advisor...")
        self.chat_input.setStyleSheet(
            "QLineEdit{background:#0d0d1a;border:1px solid rgba(255,34,0,0.25);border-radius:10px;color:#fff;"
            "padding:10px 12px;font-size:12px;}QLineEdit:focus{border:1px solid rgba(0,255,204,0.55);}"
        )
        self.send_btn = QPushButton("SEND")
        self.send_btn.setFixedWidth(100)
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setStyleSheet(
            "QPushButton{background:#00ffcc;color:#051310;border:none;border-radius:10px;padding:10px 12px;"
            "font-size:11px;font-weight:900;letter-spacing:0.1em;}QPushButton:hover{background:#4cffdf;}"
        )
        row.addWidget(self.chat_input, 1)
        row.addWidget(self.send_btn)
        right_layout.addLayout(row)

        self.legal_heading = QLabel("⚖ LEGAL INTEL")
        self.legal_heading.setStyleSheet("color:#00ffcc;font-size:13px;font-weight:900;letter-spacing:0.12em;")
        right_layout.addWidget(self.legal_heading)

        self.legal_scroll = QScrollArea()
        self.legal_scroll.setWidgetResizable(True)
        self.legal_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.legal_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.legal_scroll.setStyleSheet("QScrollArea{background:#070a10;border:1px solid rgba(26,26,46,0.9);border-radius:10px;}")
        self.legal_content = QWidget()
        self.legal_layout = QVBoxLayout(self.legal_content)
        self.legal_layout.setContentsMargins(6, 6, 6, 6)
        self.legal_layout.setSpacing(6)
        self.legal_layout.addStretch(1)
        self.legal_scroll.setWidget(self.legal_content)
        self.legal_scroll.setFixedHeight(190)
        right_layout.addWidget(self.legal_scroll)

        cols.addWidget(self.sidebar_wrap, 16)
        cols.addWidget(self.left_panel, 34)
        cols.addWidget(self.aria_center, 28)
        cols.addWidget(right_card, 30)
        root.addLayout(cols)

        self.send_btn.clicked.connect(self._send_chat)
        self.chat_input.returnPressed.connect(self._send_chat)
        self.aria_center.user_spoke.connect(self._on_aria_user_spoke)
        self._populate_legal_cards(groq_service.default_legal_cards())
        self._load_sessions()
        self._new_session(save_existing=False)
        self._apply_sidebar_state(animated=False)
        self._refresh_state_content()

    def setPlayerName(self, player_name: str) -> None:
        self._player_name = player_name

    def setStateName(self, state_name: str) -> None:
        self._state_name = state_name or "Unknown"
        logger.debug("Dashboard loading for: %s", self._state_name)
        self._intro_seeded = False
        self.load_state(self._state_name)
        self._refresh_state_content()

    def load_state(self, state_name: str) -> None:
        self._state_name = (state_name or "Unknown").strip() or "Unknown"
        self.aria_center.set_state(self._state_name)
        self.left_panel.set_data(
            state_name=self._state_name,
            crisis_score=self._last_crisis_level or 0.0,
            crime_rate=0.0,
            total_cases=0,
            bars=[],
        )

    def showEvent(self, event: QShowEvent) -> None:  # type: ignore[override]
        super().showEvent(event)
        if not self._intro_seeded:
            self._intro_seeded = True
            intro = (
                f"SITUATION: Situation report ready for {self._state_name}. "
                f"Current crisis level is {self._last_crisis_level or 5.0:.1f} / 10.\n"
                "LAW: Ask for IPC/BNS mapping anytime.\n"
                "ACTION: Use mic to talk, or type in advisor.\n"
                "HELPLINE: 112 emergency · 1091 women · 1930 cybercrime.\n"
                "BOTTOM LINE: ARIA is online and ready."
            )
            self._append_message(intro, who="aria")

    def hideEvent(self, event: QHideEvent) -> None:  # type: ignore[override]
        super().hideEvent(event)

    def _refresh_state_content(self) -> None:
        stats = buildCrimeStats(self._state_name)
        self._update_crisis_level(stats=stats)
        self.left_panel.set_data(
            state_name=self._state_name,
            crisis_score=self._last_crisis_level,
            crime_rate=stats.crime_rate_per_lakh,
            total_cases=stats.total_crimes,
            bars=stats.bar_values,
        )
        self.aria_center.set_aria_voice_context(
            crime_stats_text=groq_service.format_aria_crime_stats_narrative(self._state_name),
            crisis_level=self._last_crisis_level,
            recent_headlines=[],
        )
        self.aria_center.set_state(self._state_name)

    def _append_message(self, text: str, *, who: str, persist: bool = True) -> None:
        outer = QHBoxLayout()
        bubble = QFrame()
        bubble.setMaximumWidth(560)
        label = QLabel("YOU" if who == "user" else "ARIA")
        body = QLabel()
        body.setWordWrap(True)
        label.setStyleSheet(
            "color:#FF2200;font-size:10px;font-weight:900;letter-spacing:0.1em;"
            if who == "user"
            else "color:#00ffcc;font-size:10px;font-weight:900;letter-spacing:0.1em;"
        )

        if who == "user":
            bubble.setStyleSheet("QFrame{background:#1a0a0a;border-left:3px solid #FF2200;border-radius:10px;}")
            body.setStyleSheet("color:#ffffff;font-size:13px;font-weight:600;padding:2px 0 2px 0;")
            outer.addStretch(1)
            outer.addWidget(bubble, 0, Qt.AlignmentFlag.AlignRight)
        else:
            bubble.setStyleSheet("QFrame{background:#0a1a1a;border-left:3px solid #00ffcc;border-radius:10px;}")
            body.setStyleSheet("color:#e0e0e0;font-size:13px;font-weight:600;padding:2px 0 2px 0;")
            outer.addWidget(bubble, 0, Qt.AlignmentFlag.AlignLeft)
            outer.addStretch(1)

        txt = html_std.escape(text.strip() or "No response")
        if who == "aria":
            lines: list[str] = []
            for raw in txt.splitlines():
                s = raw.strip()
                if s.startswith("SITUATION:"):
                    lines.append(f"<span style='color:#ffffff;font-weight:800'>{s}</span>")
                elif s.startswith("LAW:") or s.startswith("IPC") or s.startswith("BNS"):
                    lines.append(f"<span style='color:#FFB347;font-weight:800'>{s}</span>")
                elif s.startswith("ACTION:") or s.startswith("- ") or s[:2].isdigit():
                    lines.append(f"<span style='color:#90EE90;font-weight:800'>{s}</span>")
                elif s.startswith("HELPLINE:") or "1091" in s or "112" in s:
                    lines.append(f"<span style='color:#87CEEB;font-weight:800'>{s}</span>")
                elif s.startswith("BOTTOM LINE:"):
                    lines.append(f"<span style='color:#FF6B6B;font-weight:800'>{s}</span>")
                else:
                    lines.append(s)
            body.setText("<br>".join(lines))
        else:
            body.setText(txt.replace("\n", "<br>"))

        b = QVBoxLayout(bubble)
        b.setContentsMargins(10, 8, 10, 8)
        b.setSpacing(4)
        b.addWidget(label)
        b.addWidget(body)
        self.chat_layout.insertLayout(self.chat_layout.count() - 1, outer)
        self._smooth_scroll_chat_bottom()
        if persist:
            self._append_session_message(role=who, content=text)

    def _smooth_scroll_chat_bottom(self) -> None:
        bar: QScrollBar = self.chat_scroll.verticalScrollBar()
        if self._chat_scroll_anim is not None:
            self._chat_scroll_anim.stop()
        self._chat_scroll_anim = QPropertyAnimation(bar, b"value", self)
        self._chat_scroll_anim.setDuration(220)
        self._chat_scroll_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._chat_scroll_anim.setStartValue(bar.value())
        self._chat_scroll_anim.setEndValue(bar.maximum())
        self._chat_scroll_anim.start()

    def _populate_legal_cards(self, cards: list[dict[str, str]]) -> None:
        self._legal_cards = cards
        while self.legal_layout.count() > 1:
            item = self.legal_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        for c in cards:
            card = QFrame()
            card.setStyleSheet(
                "QFrame{background:#0a0a14;border:0.5px solid #1a1a2e;border-left:3px solid #00ffcc;border-radius:8px;}"
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(8, 8, 10, 8)
            cl.setSpacing(2)
            row1 = QLabel(
                f"<span style='color:#FFB347;font-weight:900'>{html_std.escape(c['code'])}</span> "
                f"<span style='color:#fff;font-weight:700'>{html_std.escape(c['title'])}</span>"
            )
            row2 = QLabel(f"<span style='color:#ff6b6b;font-size:11px'>{html_std.escape(c['punishment'])}</span>")
            row3 = QPushButton("→ How to report")
            row3.setCursor(Qt.CursorShape.PointingHandCursor)
            row3.setStyleSheet(
                "QPushButton{background:transparent;border:none;color:#00ffcc;text-align:left;font-size:11px;padding:0;}"
                "QPushButton:hover{color:#7dffe7;}"
            )
            code_ref = c["code"]
            row3.clicked.connect(lambda _=False, section=code_ref: self._request_legal_help(section))
            row1.setTextFormat(Qt.TextFormat.RichText)
            row2.setTextFormat(Qt.TextFormat.RichText)
            cl.addWidget(row1)
            cl.addWidget(row2)
            cl.addWidget(row3)
            self.legal_layout.insertWidget(self.legal_layout.count() - 1, card)

    def _request_legal_help(self, section: str) -> None:
        prompt = f"How do I report a case under {section} in {self._state_name}?"
        self._append_message(prompt, who="user")
        self._fetch_advisor_response(prompt)

    def _update_legal_from_response(self, text: str) -> None:
        detected = groq_service.extract_legal_cards(text)
        self._populate_legal_cards(detected if detected else groq_service.default_legal_cards())

    def _start_typing(self) -> None:
        self.chat_typing.show()
        self._advisor_typing_step = 0
        self.chat_typing.setText("ARIA analyzing")
        if self._advisor_typing_timer is None:
            self._advisor_typing_timer = QTimer(self)
            self._advisor_typing_timer.setInterval(260)
            self._advisor_typing_timer.timeout.connect(self._tick_typing)
        self._advisor_typing_timer.start()

    def _tick_typing(self) -> None:
        self._advisor_typing_step = (self._advisor_typing_step + 1) % 4
        self.chat_typing.setText("ARIA analyzing" + ("." * self._advisor_typing_step))

    def _stop_typing(self) -> None:
        if self._advisor_typing_timer is not None:
            self._advisor_typing_timer.stop()
        self.chat_typing.hide()

    def _send_chat(self) -> None:
        msg = self.chat_input.text().strip()
        if not msg:
            return
        self.chat_input.clear()
        self._append_message(msg, who="user")
        self._fetch_advisor_response(msg)

    def _fetch_advisor_response(self, user_msg: str) -> None:
        if _qthread_is_running(self._advisor_thread):
            assert self._advisor_thread is not None
            self._advisor_thread.quit()
            self._advisor_thread.wait(400)
        self._start_typing()
        self._advisor_thread = QThread(self)
        self._advisor_worker = _AdvisorWorkerV2(self._state_name, user_msg, self._recent_headlines[:5])
        self._advisor_worker.moveToThread(self._advisor_thread)
        self._advisor_thread.started.connect(self._advisor_worker.run)
        self._advisor_worker.finished.connect(self._on_advisor_ready)
        self._advisor_worker.finished.connect(self._advisor_thread.quit)
        self._advisor_thread.finished.connect(self._advisor_worker.deleteLater)
        self._advisor_thread.finished.connect(self._advisor_thread.deleteLater)
        self._advisor_thread.finished.connect(self._on_advisor_thread_finished)
        self._advisor_thread.start()

    def _on_advisor_thread_finished(self) -> None:
        self._advisor_thread = None
        self._advisor_worker = None

    def _on_advisor_ready(self, response_text: str) -> None:
        self._stop_typing()
        self._latest_ai_advice = response_text
        self._append_message(response_text, who="aria")
        self._update_legal_from_response(response_text)
        self._update_crisis_level(assessment_text=response_text)

    def _on_aria_voice_reply(self, text: str) -> None:
        self._append_message(text, who="aria")
        self._update_legal_from_response(text)
        self._update_crisis_level(assessment_text=text)

    def _on_aria_user_spoke(self, text: str) -> None:
        self._append_message(text, who="user")

    def _update_crisis_level(
        self,
        stats: Optional[CrimeStats] = None,
        news_count: Optional[int] = None,
        assessment_text: Optional[str] = None,
    ) -> None:
        if stats is None:
            stats = buildCrimeStats(self._state_name or "Unknown")
        if news_count is None:
            news_count = len(self._recent_headlines)
        text = (assessment_text or self._latest_ai_advice or "").lower()
        crime_component = min(10.0, max(0.0, stats.crime_rate_per_lakh / 20.0))
        news_component = min(3.0, news_count * 0.35)
        urgency_bonus = 0.0
        for kw, bump in (("critical", 1.4), ("severe", 1.1), ("urgent", 0.9), ("escalat", 0.8), ("high", 0.6)):
            if kw in text:
                urgency_bonus += bump
        score = min(10.0, round((crime_component * 0.62) + news_component + urgency_bonus, 1))
        self._last_crisis_level = score
        color = "#2ecc71" if score < 5 else ("#ff8a2d" if score < 7 else "#ff2200")
        self.crisis_level_label.setText(f"CRISIS LEVEL: {score:.1f} / 10")
        self.crisis_level_label.setStyleSheet(
            f"color:{color};background:#0a0a14;border:1px solid rgba(255,34,0,0.45);border-radius:10px;"
            "padding:11px 14px;font-size:19px;font-weight:800;font-family:ui-monospace,Consolas;"
        )

    def get_report_payload(self) -> dict:
        voice_lines = self.aria_center.export_headlines()
        return {
            "state_name": self._state_name or "Unknown State",
            "crisis_level": self._last_crisis_level,
            "headlines": voice_lines[:8] if voice_lines else self._recent_headlines[:8],
            "ai_advice": self._latest_ai_advice or "No AI advice generated yet.",
            "ipc_sections": [f"{c['code']} | {c['title']}" for c in self._legal_cards],
        }

    def _emit_export_payload(self) -> None:
        if self._on_export_requested is not None:
            self._on_export_requested(self.get_report_payload())

    # ---- Conversation sessions sidebar ----
    def _session_timestamp(self) -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M")

    def _session_clock(self) -> str:
        return datetime.now().strftime("%H:%M")

    def _load_sessions(self) -> None:
        if self._session_file.is_file():
            try:
                raw = json.loads(self._session_file.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    self._sessions = [s for s in raw if isinstance(s, dict)]
            except Exception:
                self._sessions = []
        self._sessions = self._sessions[:10]
        self._render_sessions()

    def _save_sessions(self) -> None:
        try:
            self._session_file.write_text(json.dumps(self._sessions[:10], ensure_ascii=True, indent=2), encoding="utf-8")
        except Exception:
            logger.exception("failed saving conversations.json")

    def _new_session(self, *, save_existing: bool = True) -> None:
        if save_existing and self._current_session and self._current_session.get("messages"):
            self._upsert_current_session()
        self._current_session = {
            "id": str(uuid.uuid4()),
            "state": self._state_name,
            "timestamp": self._session_timestamp(),
            "preview": "",
            "messages": [],
        }
        self._clear_chat_panel()
        self._render_sessions()
        self._save_sessions()

    def _clear_chat_panel(self) -> None:
        while self.chat_layout.count() > 1:
            item = self.chat_layout.takeAt(0)
            lay = item.layout()
            if lay is not None:
                while lay.count():
                    sub = lay.takeAt(0)
                    w = sub.widget()
                    if w is not None:
                        w.deleteLater()

    def _append_session_message(self, *, role: str, content: str) -> None:
        if self._current_session is None:
            self._new_session(save_existing=False)
        assert self._current_session is not None
        c = (content or "").strip()
        if not c:
            return
        self._current_session["state"] = self._state_name
        msgs = self._current_session.setdefault("messages", [])
        msgs.append({"role": role, "content": c, "time": self._session_clock()})
        if not self._current_session.get("preview") and role == "user":
            self._current_session["preview"] = c[:30]
        self._upsert_current_session()

    def _upsert_current_session(self) -> None:
        if self._current_session is None:
            return
        sid = self._current_session.get("id")
        self._sessions = [s for s in self._sessions if s.get("id") != sid]
        self._sessions.insert(0, self._current_session)
        self._sessions = self._sessions[:10]
        self._render_sessions()
        self._save_sessions()

    def _render_sessions(self) -> None:
        while self.history_layout.count() > 1:
            item = self.history_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        for sess in self._sessions[:10]:
            btn = QPushButton(
                f"{(sess.get('state') or 'STATE').upper()}\n"
                f"{(sess.get('preview') or 'New session')[:30]}\n"
                f"{sess.get('timestamp') or ''}"
            )
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton{background:#0d0d1a;border:1px solid rgba(255,34,0,0.2);border-left:2px solid #FF2200;"
                "border-radius:8px;color:#fff;text-align:left;padding:8px 10px;font-size:12px;}"
                "QPushButton:hover{background:#1a1a2e;}"
            )
            sid = str(sess.get("id") or "")
            btn.clicked.connect(lambda _=False, session_id=sid: self._load_session_into_chat(session_id))
            self.history_layout.insertWidget(self.history_layout.count() - 1, btn)

    def _load_session_into_chat(self, session_id: str) -> None:
        sel = next((s for s in self._sessions if str(s.get("id")) == session_id), None)
        if not sel:
            return
        self._current_session = sel
        self._state_name = str(sel.get("state") or self._state_name)
        self._clear_chat_panel()
        for m in sel.get("messages", []):
            role = str(m.get("role") or "aria")
            who = "user" if role == "user" else "aria"
            self._append_message(str(m.get("content") or ""), who=who, persist=False)
        self._smooth_scroll_chat_bottom()

    def _toggle_sidebar(self) -> None:
        self._sidebar_open = not self._sidebar_open
        self._apply_sidebar_state(animated=True)

    def _apply_sidebar_state(self, *, animated: bool) -> None:
        self.sidebar_toggle_btn.setText("◀" if self._sidebar_open else "▶")
        # Keep a visible rail even when collapsed so the panel is never "missing".
        target = 220 if self._sidebar_open else 56
        self.history_scroll.setVisible(self._sidebar_open)
        self.new_session_btn.setVisible(self._sidebar_open)
        if self._sidebar_anim is not None:
            self._sidebar_anim.stop()
        if animated:
            self._sidebar_anim = QPropertyAnimation(self.sidebar_wrap, b"maximumWidth", self)
            self._sidebar_anim.setDuration(220)
            self._sidebar_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._sidebar_anim.setStartValue(self.sidebar_wrap.maximumWidth())
            self._sidebar_anim.setEndValue(target)
            self._sidebar_anim.start()
        else:
            self.sidebar_wrap.setMaximumWidth(target)
        self.sidebar_wrap.setMinimumWidth(target)

