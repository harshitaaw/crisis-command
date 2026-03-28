import sys
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QPropertyAnimation, QTimer
from PyQt6.QtGui import QPalette, QColor
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QGraphicsOpacityEffect,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from crisis_command.screens.main_menu_screen import MainMenuScreen
from crisis_command.screens.worldmap_screen import WorldMapScreen
from crisis_command.screens.india_map_screen import CountryMapScreen
from crisis_command.screens.dashboard_screen import StateDashboardScreen
from crisis_command.services.export_report import export_state_report


def _widget_tree_contains_web_engine(root: QWidget) -> bool:
    """True if this page hosts QWebEngineView (opacity effects break WebGL compositing)."""
    return root.findChild(QWebEngineView) is not None


try:
    import pygame
except Exception:  # pragma: no cover - optional runtime dependency
    pygame = None


class SoundManager:
    def __init__(self) -> None:
        self._enabled = False
        self._siren = None
        self._click = None
        self._typing = None

        if pygame is None:
            return
        try:
            pygame.mixer.init()
            self._enabled = True
        except Exception:
            self._enabled = False
            return

        base = Path(__file__).parent / "crisis_command" / "assets" / "sounds"
        self._siren = self._load_sound(base / "alert_siren_short.wav")
        self._click = self._load_sound(base / "ui_click.wav")
        self._typing = self._load_sound(base / "typing_tick.wav")
        self._ambient_path = str(base / "ambient_tension_loop.mp3")

    def _load_sound(self, path: Path):
        if not self._enabled or not path.exists():
            return None
        try:
            return pygame.mixer.Sound(str(path))
        except Exception:
            return None

    def start_ambient(self) -> None:
        if not self._enabled:
            return
        try:
            if Path(self._ambient_path).exists():
                pygame.mixer.music.load(self._ambient_path)
                pygame.mixer.music.set_volume(0.2)
                pygame.mixer.music.play(-1)
        except Exception:
            pass

    def play_siren(self) -> None:
        if self._siren is not None:
            self._siren.play()

    def play_click(self) -> None:
        if self._click is not None:
            self._click.play()

    def play_typing(self) -> None:
        if self._typing is not None:
            self._typing.play()


class LoadingOverlay(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setStyleSheet("background-color: rgba(0,0,0,0.96);")
        self.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(80, 80, 80, 80)
        layout.addStretch(1)

        self.label = QLabel("ACCESSING INTELLIGENCE DATABASE...")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet("color: #ff3b1d; font-size: 22px; font-weight: 1000; letter-spacing: 1px;")
        layout.addWidget(self.label)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFixedHeight(16)
        self.progress.setStyleSheet(
            """
            QProgressBar {
              background: rgba(30,30,40,0.95);
              border: 1px solid rgba(255,90,60,0.4);
              border-radius: 8px;
              color: transparent;
            }
            QProgressBar::chunk {
              background-color: #ff3b1d;
              border-radius: 8px;
            }
            """
        )
        layout.addWidget(self.progress)
        layout.addStretch(1)


class CrisisCommandWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()

        self.setWindowTitle("Crisis Command")

        # Dark theme background requested.
        self.setStyleSheet("QMainWindow { background-color: #0a0a0f; }")

        # Central widget: stacked screens.
        self._stack = QStackedWidget()
        self.setCentralWidget(self._stack)

        self.player_name: str = ""

        # Placeholder pages (screens will be implemented later).
        self._screen_indices = {}
        self._world_map_screen: WorldMapScreen | None = None
        self._country_map_screen: CountryMapScreen | None = None
        self._state_dashboard_screen: StateDashboardScreen | None = None
        self._last_clicked_state: str | None = None
        self._sound = SoundManager()
        self._sound.start_ambient()

        # Must exist before _build_placeholder_screens(): resizeEvent can fire while adding widgets.
        self._loading_overlay = LoadingOverlay(self)
        self._loading_timer = QTimer(self)
        self._loading_timer.setInterval(45)
        self._loading_timer.timeout.connect(self._tick_loading_progress)
        self._loading_elapsed = 0
        self._loading_duration = 1500

        # Keep animation objects alive during transitions.
        self._fade_out = None
        self._fade_in = None
        self._pending_transition: tuple[str, int] | None = None

        self._build_placeholder_screens()

    def _build_placeholder_screens(self) -> None:
        screens = [
            "MainMenuScreen",
            "WorldMapScreen",
            "CountryMapScreen",
            "StateDashboardScreen",
        ]

        for screen_name in screens:
            if screen_name == "MainMenuScreen":
                page = MainMenuScreen(on_start=self._handle_mainmenu_start)
            elif screen_name == "WorldMapScreen":
                page = WorldMapScreen(
                    player_name="",
                    on_switch_to_india_map=self._handle_switch_to_india_map,
                )
                self._world_map_screen = page
            elif screen_name == "CountryMapScreen":
                page = CountryMapScreen(
                    player_name="",
                    on_state_clicked=self._handle_state_clicked,
                    on_back=self._handle_back_to_world_map,
                )
                self._country_map_screen = page
            elif screen_name == "StateDashboardScreen":
                page = StateDashboardScreen(
                    player_name="",
                    state_name="",
                    on_back=self._handle_back_to_world_map,
                    on_export_requested=self._handle_export_report,
                )
                self._state_dashboard_screen = page
            else:
                page = self._create_placeholder_page(screen_name)
            idx = self._stack.addWidget(page)
            self._screen_indices[screen_name] = idx

        self._stack.setCurrentIndex(self._screen_indices["MainMenuScreen"])

    def _handle_mainmenu_start(self, name: str) -> None:
        self.player_name = name
        if self._world_map_screen is not None:
            self._world_map_screen.setPlayerName(name)
        if self._country_map_screen is not None:
            self._country_map_screen.setPlayerName(name)
        self.transition_to("WorldMapScreen", duration_ms=360)

    def _handle_switch_to_india_map(self) -> None:
        self._sound.play_click()
        self.transition_to("CountryMapScreen", duration_ms=380, with_loading=True)

    def _handle_state_clicked(self, state_name: str) -> None:
        self._sound.play_click()
        self._last_clicked_state = state_name
        if self._state_dashboard_screen is not None:
            self._state_dashboard_screen.setPlayerName(self.player_name)
            self._state_dashboard_screen.setStateName(state_name)
        self.transition_to("StateDashboardScreen", duration_ms=420, with_loading=True)
        self._sound.play_siren()

    def _handle_back_to_world_map(self) -> None:
        self._sound.play_click()
        self.transition_to("WorldMapScreen", duration_ms=320)

    def _handle_export_report(self, payload: dict) -> None:
        default_name = (
            f"crisis_report_{payload.get('state_name', 'state').replace(' ', '_').lower()}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        )
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Crisis Report",
            str(Path.home() / default_name),
            "PDF Files (*.pdf)",
        )
        if not file_path:
            return

        try:
            output = export_state_report(
                output_path=file_path,
                state_name=str(payload.get("state_name", "Unknown State")),
                crisis_level=float(payload.get("crisis_level", 0.0)),
                headlines=list(payload.get("headlines", [])),
                ai_advice=str(payload.get("ai_advice", "")),
                ipc_sections=list(payload.get("ipc_sections", [])),
            )
            QMessageBox.information(self, "Report Exported", f"PDF report saved:\n{output}")
        except Exception as exc:
            QMessageBox.warning(self, "Export Failed", f"Could not export report.\n{exc}")

    @staticmethod
    def _create_placeholder_page(screen_name: str) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background-color: #0a0a0f;")

        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 32, 32, 32)

        label = QLabel(f"{screen_name}\nComing soon")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("color: #ffffff; font-size: 20px; font-weight: 600;")
        layout.addWidget(label)

        return page

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if hasattr(self, "_loading_overlay") and self._loading_overlay is not None:
            self._loading_overlay.setGeometry(self.rect())

    def _start_loading_then_transition(self, screen_name: str, duration_ms: int) -> None:
        self._pending_transition = (screen_name, duration_ms)
        self._loading_elapsed = 0
        self._loading_overlay.setGeometry(self.rect())
        self._loading_overlay.progress.setValue(0)
        self._loading_overlay.show()
        self._loading_overlay.raise_()
        self._loading_timer.start()

    def _tick_loading_progress(self) -> None:
        self._loading_elapsed += self._loading_timer.interval()
        pct = int((self._loading_elapsed / max(1, self._loading_duration)) * 100)
        self._loading_overlay.progress.setValue(min(100, pct))
        if self._loading_elapsed >= self._loading_duration:
            self._loading_timer.stop()
            self._loading_overlay.hide()
            if self._pending_transition is not None:
                screen, dur = self._pending_transition
                self._pending_transition = None
                self.transition_to(screen, duration_ms=dur, with_loading=False)

    def transition_to(self, screen_name: str, duration_ms: int = 320, with_loading: bool = False) -> None:
        """
        Smooth fade transition between stacked pages using QPropertyAnimation.

        This keeps the transition logic in one place so future screens can call it.
        """
        if screen_name not in self._screen_indices:
            return

        to_index = self._screen_indices[screen_name]
        from_index = self._stack.currentIndex()
        if to_index == from_index:
            return
        if with_loading:
            self._start_loading_then_transition(screen_name, duration_ms)
            return

        from_widget = self._stack.widget(from_index)
        to_widget = self._stack.widget(to_index)

        # QGraphicsOpacityEffect on a parent of QWebEngineView causes QPainter/WebGL errors
        # ("GPU state invalid", blank map). Switch instantly for those screens.
        if _widget_tree_contains_web_engine(from_widget) or _widget_tree_contains_web_engine(
            to_widget
        ):
            from_widget.setGraphicsEffect(None)
            to_widget.setGraphicsEffect(None)
            self._stack.setCurrentIndex(to_index)
            return

        # Fade out current widget.
        from_effect = QGraphicsOpacityEffect(from_widget)
        from_widget.setGraphicsEffect(from_effect)

        fade_out = QPropertyAnimation(from_effect, b"opacity", self)
        fade_out.setDuration(duration_ms)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)

        # Fade in next widget.
        to_effect = QGraphicsOpacityEffect(to_widget)
        to_widget.setGraphicsEffect(to_effect)

        fade_in = QPropertyAnimation(to_effect, b"opacity", self)
        fade_in.setDuration(duration_ms)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)

        def _cleanup() -> None:
            from_widget.setGraphicsEffect(None)
            to_widget.setGraphicsEffect(None)
            self._fade_out = None
            self._fade_in = None

        def _start_fade_in() -> None:
            self._stack.setCurrentIndex(to_index)
            fade_in.start()

        fade_out.finished.connect(_start_fade_in)
        fade_in.finished.connect(_cleanup)

        # Store references so the animations aren't garbage-collected mid-transition.
        self._fade_out = fade_out
        self._fade_in = fade_in
        fade_out.start()


def _apply_global_dark_palette(app: QApplication) -> None:
    """
    Helps ensure widget text/contrast stay readable even if a widget doesn't
    have explicit styles.
    """
    palette = QPalette()
    base = QColor(10, 10, 15)  # #0a0a0f
    palette.setColor(QPalette.ColorRole.Window, base)
    palette.setColor(QPalette.ColorRole.Base, base)
    palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white)
    palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
    app.setPalette(palette)


def main() -> int:
    app = QApplication(sys.argv)
    _apply_global_dark_palette(app)

    window = CrisisCommandWindow()
    window.setMinimumSize(1280, 720)
    window.showMaximized()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

