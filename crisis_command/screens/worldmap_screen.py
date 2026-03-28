from __future__ import annotations

import base64
import html as _html
import json
from pathlib import Path
from typing import Any, Callable, Optional

from PyQt6.QtCore import QObject, Qt, QUrl, pyqtSlot
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineCore import QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QVBoxLayout, QWidget


CRISIS_INTENSITY_BY_COUNTRY: dict[str, str] = {
    "India": "high",
    "Afghanistan": "high",
    "Nigeria": "high",
    "Brazil": "high",
    "Mexico": "high",
    "USA": "medium",
    "United States": "medium",
    "Russia": "medium",
    "China": "medium",
    "United Kingdom": "low",
    "France": "low",
    "Germany": "low",
    "South Africa": "low",
    "Australia": "low",
    "Canada": "low",
}


def _safe_country_name(props: Any) -> str:
    if not props:
        return ""
    for k in ("name", "NAME", "admin", "ADMIN", "Admin", "country", "Country"):
        v = props.get(k) if isinstance(props, dict) else None
        if v and isinstance(v, str):
            return v
    return ""


def _geo_assets_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "assets" / "geo"


def _world_countries_base64() -> str:
    path = _geo_assets_dir() / "world.geojson"
    if not path.is_file():
        return ""
    return base64.b64encode(path.read_bytes()).decode("ascii")


def _globe_texture_urls() -> tuple[str, str, QUrl]:
    gdir = _geo_assets_dir()
    night = gdir / "earth-night.jpg"
    bump = gdir / "earth-topology.png"
    if night.is_file() and bump.is_file():
        base = gdir.resolve()
        base_str = base.as_posix()
        if not base_str.endswith("/"):
            base_str += "/"
        return ("earth-night.jpg", "earth-topology.png", QUrl.fromLocalFile(base_str))
    u = "https://unpkg.com/three-globe@2.31.0/example/img/"
    return (u + "earth-night.jpg", u + "earth-topology.png", QUrl())


# Same tactical soldier draw as main menu (logical 180×280, scaled to canvas).
_DRAW_SOLDIER_JS = r"""
  var LW = 180, LH = 280;
  var typingGlobe = false;
  var soldierBlinkOpen = 1;
  var soldierNextBlink = performance.now() + 2500 + Math.random() * 2500;
  var soldierHeadTilt = 0;

  function updateSoldierBlink(now) {
    soldierHeadTilt = Math.sin(now / 1000) * 0.032;
    if (now >= soldierNextBlink) {
      soldierBlinkOpen = 0.12;
      soldierNextBlink = now + 200 + Math.random() * 5000;
    } else if (soldierBlinkOpen < 1) {
      soldierBlinkOpen = Math.min(1, soldierBlinkOpen + 0.16);
    }
  }

  function drawSoldierCharacter(now, canvas, ctx) {
    var blinkOpen = soldierBlinkOpen;
    var headTilt = soldierHeadTilt;
    var cw = canvas.width, ch = canvas.height;
    ctx.clearRect(0, 0, cw, ch);
    ctx.save();
    ctx.scale(cw / LW, ch / LH);
    ctx.translate(LW / 2, LH / 2 + 8);
    ctx.rotate(headTilt);
    if (typingGlobe) ctx.transform(0.94, 0, 0, 1, 4, 0);
    ctx.translate(-LW / 2, -(LH / 2 + 8));

    var skinHi = "#D4A574", skin = "#C68642", skinLo = "#8B5A2E";
    var hair = "#2a1a0f", hairHi = "#4a3220";
    var vest = "#12182a", vestMid = "#1e2840", vestHi = "#2a3858", vestEdge = "#0a0e18";
    var pants = "#0a0c16", pantsHi = "#151a2e";
    var boot = "#0d0806", bootHi = "#2a2018";
    var glove = "#0e1018";

    function rndRect(x, y, rw, rh, r) {
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, y, rw, rh, r);
      else {
        ctx.moveTo(x + r, y);
        ctx.lineTo(x + rw - r, y);
        ctx.quadraticCurveTo(x + rw, y, x + rw, y + r);
        ctx.lineTo(x + rw, y + rh - r);
        ctx.quadraticCurveTo(x + rw, y + rh, x + rw - r, y + rh);
        ctx.lineTo(x + r, y + rh);
        ctx.quadraticCurveTo(x, y + rh, x, y + rh - r);
        ctx.lineTo(x, y + r);
        ctx.quadraticCurveTo(x, y, x + r, y);
      }
    }

    ctx.fillStyle = "rgba(0,0,0,0.35)";
    ctx.beginPath();
    ctx.ellipse(90, 268, 38, 7, 0, 0, Math.PI * 2);
    ctx.fill();

    var hg = ctx.createRadialGradient(78, 52, 4, 90, 58, 32);
    hg.addColorStop(0, skinHi);
    hg.addColorStop(0.55, skin);
    hg.addColorStop(1, skinLo);
    rndRect(68, 38, 44, 48, 10);
    ctx.fillStyle = hg;
    ctx.fill();
    ctx.strokeStyle = "rgba(0,0,0,0.25)";
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.fillStyle = hair;
    rndRect(63, 26, 54, 18, 4);
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(62, 42);
    ctx.quadraticCurveTo(70, 50, 90, 48);
    ctx.quadraticCurveTo(110, 46, 118, 38);
    ctx.lineTo(118, 30);
    ctx.lineTo(62, 28);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = hairHi;
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(66, 32);
    ctx.quadraticCurveTo(90, 36, 112, 30);
    ctx.stroke();

    ctx.strokeStyle = "rgba(40,25,15,0.85)";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(76, 52);
    ctx.quadraticCurveTo(80, 48, 86, 50);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(94, 50);
    ctx.quadraticCurveTo(100, 48, 104, 52);
    ctx.stroke();

    var eyeY = 56;
    var eyeH = 11 * blinkOpen;
    if (eyeH < 1.5) eyeH = 1.5;
    function drawEye(ex) {
      var eg = ctx.createRadialGradient(ex - 2, eyeY - 2, 0, ex, eyeY, 9);
      eg.addColorStop(0, "#ffffff");
      eg.addColorStop(0.85, "#e8e8f0");
      eg.addColorStop(1, "#c8c8d8");
      ctx.fillStyle = eg;
      ctx.beginPath();
      ctx.ellipse(ex, eyeY, 7, eyeH, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "rgba(0,0,0,0.2)";
      ctx.lineWidth = 0.8;
      ctx.stroke();
      if (blinkOpen > 0.35) {
        ctx.fillStyle = "#0a0c18";
        ctx.beginPath();
        ctx.arc(ex + 0.8, eyeY + 0.5, 3.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "rgba(255,255,255,0.95)";
        ctx.beginPath();
        ctx.arc(ex + 2.2, eyeY - 1.5, 1.1, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    drawEye(82);
    drawEye(98);

    ctx.strokeStyle = "rgba(92,58,34,0.9)";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(82, 76);
    ctx.quadraticCurveTo(90, 82, 98, 76);
    ctx.stroke();

    ctx.fillStyle = "#b01010";
    ctx.beginPath();
    ctx.arc(109, 61, 5.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#ff4444";
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = "rgba(255,80,80,0.6)";
    ctx.beginPath();
    ctx.arc(107.5, 59.5, 1.8, 0, Math.PI * 2);
    ctx.fill();

    var ng = ctx.createLinearGradient(84, 86, 96, 100);
    ng.addColorStop(0, skinHi);
    ng.addColorStop(1, skinLo);
    rndRect(84, 86, 12, 14, 3);
    ctx.fillStyle = ng;
    ctx.fill();

    var vg = ctx.createLinearGradient(58, 100, 122, 170);
    vg.addColorStop(0, vestMid);
    vg.addColorStop(0.5, vest);
    vg.addColorStop(1, vestEdge);
    rndRect(58, 100, 64, 72, 8);
    ctx.fillStyle = vg;
    ctx.fill();
    ctx.strokeStyle = "rgba(255,60,40,0.35)";
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.fillStyle = "rgba(0,0,0,0.35)";
    ctx.fillRect(60, 102, 14, 68);
    ctx.fillRect(106, 102, 14, 68);
    ctx.fillStyle = "rgba(255,255,255,0.06)";
    ctx.fillRect(90, 104, 2, 64);

    ctx.fillStyle = vestHi;
    ctx.fillRect(62, 108, 56, 9);
    ctx.strokeStyle = "rgba(0,0,0,0.4)";
    ctx.strokeRect(72, 118, 16, 22);
    ctx.fillStyle = "#0a0c12";
    ctx.fillRect(73, 119, 14, 20);
    ctx.fillStyle = "rgba(0,255,120,0.15)";
    ctx.fillRect(75, 122, 10, 3);
    ctx.fillRect(75, 128, 8, 2);

    ctx.fillStyle = "#FF2200";
    ctx.font = "bold 10px system-ui,sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("CC", 90, 141);

    var padG = ctx.createLinearGradient(50, 104, 66, 122);
    padG.addColorStop(0, "#2a3550");
    padG.addColorStop(1, "#121820");
    ctx.fillStyle = padG;
    rndRect(50, 102, 16, 20, 3);
    ctx.fill();
    rndRect(114, 102, 16, 20, 3);
    ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,0.12)";
    ctx.lineWidth = 1;
    ctx.strokeRect(51, 103, 14, 18);
    ctx.strokeRect(115, 103, 14, 18);

    ctx.strokeStyle = "#3d2818";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(58, 158);
    ctx.lineTo(122, 158);
    ctx.stroke();
    ctx.fillStyle = "#6a4a28";
    ctx.beginPath();
    ctx.rect(86, 154, 8, 6);
    ctx.fill();

    var tabletGlow = 0.5 + 0.5 * Math.sin(now / 380);
    var armG = ctx.createLinearGradient(36, 110, 48, 150);
    armG.addColorStop(0, skinHi);
    armG.addColorStop(1, skinLo);
    ctx.fillStyle = armG;
    ctx.fillRect(38, 112, 12, 36);
    ctx.fillRect(32, 106, 24, 30);
    ctx.fillStyle = glove;
    rndRect(28, 130, 20, 16, 3);
    ctx.fill();

    ctx.fillStyle = "#050508";
    ctx.fillRect(22, 94, 30, 38);
    ctx.strokeStyle = "#333";
    ctx.lineWidth = 1.2;
    ctx.strokeRect(22.5, 94.5, 29, 37);
    var sg = ctx.createLinearGradient(24, 96, 48, 132);
    sg.addColorStop(0, "rgba(50,140,255," + tabletGlow + ")");
    sg.addColorStop(0.4, "rgba(30,200,255," + (tabletGlow * 0.85) + ")");
    sg.addColorStop(1, "rgba(10,80,180," + (tabletGlow * 0.5) + ")");
    ctx.fillStyle = sg;
    ctx.fillRect(25, 97, 24, 32);
    ctx.strokeStyle = "rgba(255,255,255,0.25)";
    for (var li = 0; li < 5; li++) {
      ctx.beginPath();
      ctx.moveTo(26, 101 + li * 6);
      ctx.lineTo(48, 101 + li * 6);
      ctx.stroke();
    }
    ctx.fillStyle = "rgba(255,255,255,0.4)";
    ctx.fillRect(28, 100, 8, 2);

    var ryLift = typingGlobe ? -10 : 0;
    var rg = ctx.createLinearGradient(122, 112, 134, 160);
    rg.addColorStop(0, skinHi);
    rg.addColorStop(1, skinLo);
    ctx.fillStyle = rg;
    ctx.fillRect(124, 112, 10, 34);
    ctx.fillRect(126, 138 + ryLift, 12, 14);
    ctx.fillStyle = glove;
    rndRect(122, 148 + ryLift, 18, 14, 2);
    ctx.fill();

    var pg = ctx.createLinearGradient(70, 172, 88, 224);
    pg.addColorStop(0, pantsHi);
    pg.addColorStop(1, pants);
    rndRect(70, 172, 18, 52, 4);
    ctx.fillStyle = pg;
    ctx.fill();
    rndRect(92, 172, 18, 52, 4);
    ctx.fill();
    ctx.strokeStyle = "rgba(0,0,0,0.35)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(79, 176);
    ctx.lineTo(77, 218);
    ctx.moveTo(101, 176);
    ctx.lineTo(103, 218);
    ctx.stroke();

    var bg = ctx.createLinearGradient(68, 218, 90, 234);
    bg.addColorStop(0, bootHi);
    bg.addColorStop(1, boot);
    ctx.fillStyle = bg;
    rndRect(67, 216, 24, 16, 3);
    ctx.fill();
    rndRect(89, 216, 24, 16, 3);
    ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.08)";
    ctx.fillRect(72, 220, 14, 3);
    ctx.fillRect(94, 220, 14, 3);

    ctx.restore();
  }
"""


class _WorldMapBridge(QObject):
    def __init__(self, switch_handler: Callable[[], None]) -> None:
        super().__init__()
        self._switch_handler = switch_handler

    @pyqtSlot()
    def switchToIndiaMap(self) -> None:
        self._switch_handler()


class WorldMapScreen(QWidget):
    """Interactive globe with tactical UI overlays (embedded HTML)."""

    def __init__(
        self,
        player_name: str = "",
        on_switch_to_india_map: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._player_name = player_name
        self._on_switch_to_india_map = on_switch_to_india_map

        self.setStyleSheet("background-color: #000000;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._web_view = QWebEngineView(self)
        layout.addWidget(self._web_view)

        s = self._web_view.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)

        self._channel: QWebChannel | None = None
        self._bridge_obj: _WorldMapBridge | None = None

        self._setup_channel_and_load()

    def setPlayerName(self, player_name: str) -> None:
        self._player_name = player_name
        self._setup_channel_and_load()

    def switchToIndiaMap(self) -> None:
        if self._on_switch_to_india_map is not None:
            self._on_switch_to_india_map()

    def _setup_channel_and_load(self) -> None:
        self._channel = QWebChannel()
        self._bridge_obj = _WorldMapBridge(self.switchToIndiaMap)
        self._channel.registerObject("bridge", self._bridge_obj)
        self._web_view.page().setWebChannel(self._channel)

        player_esc = _html.escape(self._player_name or "Commander", quote=False)
        intensity_js = json.dumps(CRISIS_INTENSITY_BY_COUNTRY)
        countries_b64 = _world_countries_base64()
        globe_img, bump_img, html_base = _globe_texture_urls()

        html = _WORLDMAP_HTML_HEAD + _DRAW_SOLDIER_JS + _WORLDMAP_HTML_REST
        html = (
            html.replace("__PLAYER_NAME__", player_esc)
            .replace("__INTENSITY_JSON__", intensity_js)
            .replace("__COUNTRIES_B64__", json.dumps(countries_b64))
            .replace("__GLOBE_IMG__", json.dumps(globe_img))
            .replace("__BUMP_IMG__", json.dumps(bump_img))
        )

        self._web_view.setHtml(html, html_base)


_WORLDMAP_HTML_HEAD = r"""<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<script>
(function () {
  function syncTransport() {
    try {
      if (typeof qt !== "undefined" && qt && qt.webChannelTransport) {
        window.qwebChannelTransport = qt.webChannelTransport;
      }
    } catch (e) {}
  }
  syncTransport();
  document.addEventListener("DOMContentLoaded", syncTransport);
  window.addEventListener("load", syncTransport);
  var n = 0;
  var t = setInterval(function () {
    syncTransport();
    if (window.qwebChannelTransport || ++n > 400) clearInterval(t);
  }, 25);
})();
</script>
<style>
  html, body { margin: 0; width: 100%; height: 100%; overflow: hidden; background: #000000;
    font-family: system-ui, Segoe UI, Roboto, Arial, sans-serif; }
  body {
    display: flex; flex-direction: column;
    box-shadow: inset 0 0 150px rgba(180, 0, 0, 0.4);
  }
  #scanlines {
    position: fixed; inset: 0; z-index: 6; pointer-events: none;
    background: repeating-linear-gradient(
      to bottom, rgba(255, 34, 0, 0.03) 0px, rgba(255, 34, 0, 0.03) 1px,
      transparent 1px, transparent 3px);
  }
  #introOverlay {
    position: fixed; inset: 0; z-index: 200; background: #000; display: flex;
    align-items: center; justify-content: center; flex-direction: column;
    transition: opacity 0.7s ease;
  }
  #introOverlay.hidden { opacity: 0; pointer-events: none; }
  #introText {
    color: #FF2200; font-family: ui-monospace, Consolas, monospace; font-size: 18px;
    font-weight: 700; letter-spacing: 0.12em; text-align: center; max-width: 90vw;
    min-height: 1.5em;
  }
  #topBar {
    flex: 0 0 44px; height: 44px; background: #0a0000; border-bottom: 1px solid #330000;
    display: flex; align-items: center; justify-content: space-between; padding: 0 14px;
    z-index: 40; position: relative;
  }
  #topBar .left { display: flex; align-items: center; gap: 12px; }
  #topBar .cc { color: #FF2200; font-weight: 900; font-size: 14px; letter-spacing: 0.1em; }
  #topBar .pname { color: rgba(220,220,230,0.85); font-size: 13px; font-weight: 700; }
  #topBar .right { display: flex; align-items: center; gap: 16px; font-size: 12px; }
  #topBar .gci {
    color: #FF2200; font-weight: 900; text-shadow: 0 0 10px rgba(255,34,0,0.7);
  }
  #liveDot {
    width: 8px; height: 8px; border-radius: 50%; background: #FF2200;
    animation: livePulse 1.2s ease-in-out infinite;
    box-shadow: 0 0 8px #FF2200;
  }
  @keyframes livePulse { 0%,100%{opacity:1;transform:scale(1);} 50%{opacity:0.5;transform:scale(0.85);} }
  #liveLbl { color: #FF2200; font-weight: 800; font-size: 11px; letter-spacing: 0.15em; }
  #clockStr { color: #aaa; font-family: ui-monospace, monospace; font-size: 12px; min-width: 64px; text-align: right; }
  #mainArea {
    flex: 1 1 auto; min-height: 0; position: relative; background: #000;
  }
  #vignetteLayer {
    position: absolute; inset: 0; z-index: 5; pointer-events: none;
    box-shadow: inset 0 0 120px rgba(100, 0, 0, 0.5);
    opacity: 0; transition: opacity 0.8s ease;
  }
  #vignetteLayer.on { opacity: 1; }
  #globeStage {
    position: absolute; inset: 0; transform: scale(0.3); transform-origin: center center;
    transition: transform 800ms cubic-bezier(0.22, 1, 0.36, 1);
  }
  #globeStage.zoomed { transform: scale(1); }
  #globeStage.indiaZoom { transform: scale(1.28) !important; transition: transform 1.4s ease-in-out; }
  #globeViz { position: absolute; inset: 0; }
  #ringsCanvas {
    position: absolute; inset: 0; z-index: 8; pointer-events: none;
  }
  #cornerHud {
    position: absolute; top: 10px; left: 10px; z-index: 35; display: flex;
    gap: 10px; align-items: flex-start; pointer-events: none;
  }
  #soldierWrap {
    animation: breatheSoldier 3s ease-in-out infinite;
    transform-origin: 50% 85%;
  }
  @keyframes breatheSoldier {
    0%, 100% { transform: scaleY(1) scaleX(1); }
    50% { transform: scaleY(1.02) scaleX(1); }
  }
  #soldierCanvas {
    display: block; width: 140px; height: 200px;
    filter: drop-shadow(0 4px 12px rgba(0,0,0,0.6));
  }
  #soldierBubble {
    max-width: min(340px, 42vw); padding: 10px 14px; border-radius: 14px;
    background: rgba(10, 0, 0, 0.9); border: 1px solid #FF2200;
    color: #eaeaf2; font-weight: 700; font-size: 12px; line-height: 1.35;
    margin-top: 8px; position: relative;
    box-shadow: 0 0 20px rgba(255,34,0,0.2);
  }
  #soldierBubble::after {
    content: ""; position: absolute; left: 28px; bottom: -9px;
    border-left: 8px solid transparent; border-right: 8px solid transparent;
    border-top: 9px solid rgba(10, 0, 0, 0.9);
  }
  #bottomBar {
    flex: 0 0 36px; height: 36px; background: #0a0000; border-top: 1px solid #330000;
    display: flex; align-items: center; justify-content: space-between; padding: 0 12px;
    font-size: 11px; color: #888; z-index: 40;
  }
  #bottomBar .leg { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  #bottomBar .leg span { display: flex; align-items: center; gap: 4px; }
  #bottomBar .vsep { width: 1px; height: 16px; background: #333; margin: 0 4px; }
  #hoverCard {
    position: fixed; display: none; z-index: 90;
    background: rgba(10, 0, 0, 0.92); border: 1px solid #FF2200; border-radius: 8px;
    padding: 10px 14px; min-width: 200px; max-width: 280px; pointer-events: none;
    box-shadow: 0 8px 28px rgba(0,0,0,0.65);
  }
  #hoverCard .hn { color: #fff; font-weight: 800; font-size: 16px; margin-bottom: 8px; }
  #hoverCard .hl { color: #FF2200; font-size: 11px; font-weight: 800; letter-spacing: 0.06em; margin-bottom: 4px; }
  #hoverCard .hb { font-family: ui-monospace, monospace; font-size: 11px; color: #FF4444; margin-bottom: 6px; }
  #hoverCard .hs { color: #ccc; font-size: 12px; font-weight: 600; }
  #hoverCard .hf { color: rgba(255,60,40,0.75); font-size: 11px; margin-top: 8px; font-weight: 700; }
  #crisisModal {
    position: fixed; inset: 0; z-index: 150; display: none; align-items: center; justify-content: center;
    background: rgba(0,0,0,0.75);
  }
  #crisisModal.on { display: flex; }
  #crisisModalInner {
    background: rgba(12, 0, 0, 0.96); border: 1px solid #FF2200; border-radius: 12px;
    padding: 22px 26px; max-width: 400px; text-align: center;
    box-shadow: 0 0 40px rgba(255,34,0,0.25);
  }
  #crisisModalInner h2 { color: #FF2200; margin: 0 0 12px; font-size: 20px; }
  #crisisModalInner p { color: #ddd; font-size: 14px; line-height: 1.45; margin: 0 0 10px; }
  #crisisModalClose {
    margin-top: 16px; padding: 10px 28px; background: #FF2200; color: #fff; border: none;
    border-radius: 8px; font-weight: 800; cursor: pointer; letter-spacing: 0.08em;
  }
  #crisisModalClose:hover { background: #FF4400; }
  #ariaPanel {
    position: absolute; bottom: 48px; right: 12px; z-index: 38;
    width: 280px; min-height: 100px; padding: 10px 12px;
    background: rgba(8, 0, 0, 0.92); border: 1px solid rgba(255,34,0,0.5); border-radius: 10px;
    display: flex; gap: 10px; align-items: flex-start;
    box-shadow: 0 4px 24px rgba(0,0,0,0.5);
  }
  #ariaFace { width: 60px; height: 60px; flex-shrink: 0; border-radius: 8px; background: #0a0a0f; }
  #ariaText { color: #d0d0dc; font-size: 11px; font-weight: 600; line-height: 1.4; flex: 1; }
</style>
</head>
<body>
<div id="scanlines"></div>
<div id="introOverlay"><div id="introText"></div></div>

<div id="topBar">
  <div class="left">
    <span class="cc">CC</span>
    <span class="pname">Commander <span id="playerDispName">__PLAYER_NAME__</span></span>
  </div>
  <div class="right">
    <span class="gci">GLOBAL CRISIS INDEX: 7.4</span>
    <span style="display:flex;align-items:center;gap:6px;"><span id="liveDot"></span><span id="liveLbl">LIVE</span></span>
    <span id="clockStr">--:--:--</span>
  </div>
</div>

<div id="mainArea">
  <div id="vignetteLayer"></div>
  <div id="globeStage">
    <div id="globeViz"></div>
    <canvas id="ringsCanvas"></canvas>
  </div>
  <div id="cornerHud">
    <div id="soldierWrap">
      <canvas id="soldierCanvas" width="280" height="400"></canvas>
      <div id="soldierBubble">Click any country to investigate, __PLAYER_NAME__!</div>
    </div>
  </div>
  <div id="ariaPanel">
    <canvas id="ariaFace" width="120" height="120"></canvas>
    <div id="ariaText"></div>
  </div>
</div>

<div id="bottomBar">
  <div class="leg">
    <span><span style="color:#ff2222">&#9679;</span> CRITICAL</span><span class="vsep"></span>
    <span><span style="color:#ff8822">&#9679;</span> HIGH</span><span class="vsep"></span>
    <span><span style="color:#ddcc33">&#9679;</span> ELEVATED</span><span class="vsep"></span>
    <span><span style="color:#33aa55">&#9679;</span> STABLE</span>
  </div>
  <div style="color:#aaa;font-weight:700;">Click a country to open Crisis Dashboard</div>
  <div style="color:#666;">Currently monitoring 195 countries</div>
</div>

<div id="hoverCard">
  <div class="hn" id="hcName"></div>
  <div class="hl">CRISIS LEVEL</div>
  <div class="hb" id="hcBar"></div>
  <div class="hs" id="hcStat"></div>
  <div class="hf">Click to investigate &#8594;</div>
</div>

<div id="crisisModal">
  <div id="crisisModalInner">
    <h2 id="cmTitle">Country</h2>
    <p>Full investigation module coming soon.</p>
    <p>Currently only India data is loaded.</p>
    <button type="button" id="crisisModalClose">CLOSE</button>
  </div>
</div>

<div id="indiaFade" style="display:none;position:fixed;inset:0;z-index:160;background:#000;opacity:0;transition:opacity 0.5s ease;pointer-events:none;"></div>

<script src="https://cdn.jsdelivr.net/npm/globe.gl@2.31.0/dist/globe.gl.min.js"></script>
<script src="qrc:///qtwebchannel/qwebchannel.js"></script>
<script>
"""


_WORLDMAP_HTML_REST = r"""
(function () {
  let bridge = null;
  function webChannelTransport() {
    try {
      if (typeof qt !== "undefined" && qt && qt.webChannelTransport) return qt.webChannelTransport;
      if (typeof window.qwebChannelTransport !== "undefined" && window.qwebChannelTransport)
        return window.qwebChannelTransport;
    } catch (e) {}
    return null;
  }
  function connectWebChannel() {
    if (typeof QWebChannel === "undefined") {
      setTimeout(connectWebChannel, 30);
      return;
    }
    const transport = webChannelTransport();
    if (!transport) {
      setTimeout(connectWebChannel, 30);
      return;
    }
    new QWebChannel(transport, function (channel) {
      bridge = channel.objects.bridge;
    });
  }
  connectWebChannel();

  const crisisIntensity = __INTENSITY_JSON__;
  const EMBEDDED_COUNTRIES_B64 = __COUNTRIES_B64__;

  function decodeEmbeddedCountryFeatures() {
    if (!EMBEDDED_COUNTRIES_B64) return null;
    try {
      const bin = atob(EMBEDDED_COUNTRIES_B64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      const txt = new TextDecoder("utf-8").decode(bytes);
      const data = JSON.parse(txt);
      const feats = data.features || data;
      return Array.isArray(feats) && feats.length ? feats : null;
    } catch (e) {
      return null;
    }
  }

  function loadCountryFeatures() {
    const embedded = decodeEmbeddedCountryFeatures();
    if (embedded) return Promise.resolve(embedded);
    const u = "https://unpkg.com/three-globe@2.31.0/example/assets/ne_10m_admin_0_countries.geojson";
    return fetch(u).then(r => r.json()).then(d => d.features || d);
  }

  function normalizeName(name) {
    if (!name) return "";
    return String(name).trim();
  }

  function intensityFor(countryName) {
    const n = normalizeName(countryName);
    if (crisisIntensity[n]) return crisisIntensity[n];
    const nLower = n.toLowerCase();
    for (const key in crisisIntensity) {
      const k = String(key).toLowerCase();
      if (!k) continue;
      if (nLower === k || nLower.includes(k)) return crisisIntensity[key];
    }
    return "low";
  }

  function colorFor(intensity) {
    if (intensity === "high") return { cap: "#ff2d2d", side: "#a40000", glow: "#ff5a3c" };
    if (intensity === "medium") return { cap: "#ff8a2d", side: "#b14b00", glow: "#ffb06a" };
    return { cap: "#ffd84d", side: "#b08a00", glow: "#ffe07a" };
  }

  function getCountryName(d) {
    const p = d && d.properties ? d.properties : {};
    return p.ADMIN || p.name || p.NAME || p.admin || "";
  }

  function strHash(s) {
    let h = 0;
    for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
    return Math.abs(h);
  }

  function crisisScore10(name) {
    const inten = intensityFor(name);
    const h = strHash(name || "x");
    if (inten === "high") return 7 + (h % 4);
    if (inten === "medium") return 4 + (h % 3);
    return 2 + (h % 3);
  }

  function crisisLabel(inten) {
    if (inten === "high") return "HIGH";
    if (inten === "medium") return "ELEVATED";
    return "STABLE";
  }

  function barLine(score) {
    const filled = Math.round((score / 10) * 10);
    let s = "";
    for (let i = 0; i < 10; i++) s += i < filled ? "\u2588" : "\u2591";
    return s + " " + score + "/10";
  }

  // --- Intro typing + globe zoom ---
  const introMsg = "ACCESSING GLOBAL DATABASE...";
  const introEl = document.getElementById("introText");
  let introI = 0;
  function typeIntroTick() {
    if (introI <= introMsg.length) {
      introEl.textContent = introMsg.slice(0, introI);
      introI++;
      setTimeout(typeIntroTick, introI < 4 ? 50 : 38);
    }
  }
  typeIntroTick();

  setTimeout(function () {
    document.getElementById("globeStage").classList.add("zoomed");
    document.getElementById("vignetteLayer").classList.add("on");
  }, 1200);
  setTimeout(function () {
    document.getElementById("introOverlay").classList.add("hidden");
    window.__ringsActive = true;
    window.__ringBootTime = performance.now();
  }, 2000);

  // --- Clock ---
  function tickClock() {
    document.getElementById("clockStr").textContent = new Date().toLocaleTimeString();
  }
  setInterval(tickClock, 1000);
  tickClock();

  // --- ARIA mini panel ---
  const ariaPick = [
    "Global crisis index elevated. Where do we investigate first?",
    "Multiple hotspots detected. India showing highest alert levels.",
    "47 new incidents logged in the last hour. Stay sharp, Commander.",
  ][Math.floor(Math.random() * 3)];
  let ariaPos = 0;
  function typeAriaTick() {
    if (ariaPos <= ariaPick.length) {
      document.getElementById("ariaText").textContent = ariaPick.slice(0, ariaPos);
      ariaPos++;
      setTimeout(typeAriaTick, 22);
    }
  }
  setTimeout(typeAriaTick, 2100);

  function drawAriaHeadMini(now) {
    const c = document.getElementById("ariaFace");
    const ctx = c.getContext("2d");
    const w = c.width;
    const h = c.height;
    ctx.clearRect(0, 0, w, h);
    const cx = w * 0.5;
    const cy = h * 0.48;
    const blink = soldierBlinkOpen;
    const skinHi = "#D4A574",
      skin = "#C68642",
      skinLo = "#8B5A2E";
    const g = ctx.createRadialGradient(cx - 8, cy - 10, 2, cx, cy, 38);
    g.addColorStop(0, skinHi);
    g.addColorStop(0.55, skin);
    g.addColorStop(1, skinLo);
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(cx, cy, 36, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#2a1a0f";
    ctx.beginPath();
    ctx.arc(cx, cy - 8, 34, Math.PI * 1.05, Math.PI * 1.95);
    ctx.lineTo(cx + 30, cy - 28);
    ctx.lineTo(cx - 30, cy - 28);
    ctx.closePath();
    ctx.fill();
    const eyeY = cy - 4;
    const eyeH = Math.max(1.2, 7 * blink);
    ctx.fillStyle = "#fff";
    ctx.beginPath();
    ctx.ellipse(cx - 12, eyeY, 8, eyeH, 0, 0, Math.PI * 2);
    ctx.ellipse(cx + 12, eyeY, 8, eyeH, 0, 0, Math.PI * 2);
    ctx.fill();
    if (blink > 0.35) {
      ctx.fillStyle = "#0a0c18";
      ctx.beginPath();
      ctx.arc(cx - 10, eyeY + 1, 3.2, 0, Math.PI * 2);
      ctx.arc(cx + 14, eyeY + 1, 3.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "rgba(255,255,255,0.9)";
      ctx.beginPath();
      ctx.arc(cx - 7, eyeY - 3, 1.2, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = "#b01010";
    ctx.beginPath();
    ctx.arc(cx + 28, cy - 6, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#ff4444";
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.strokeStyle = "rgba(90,55,40,0.9)";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.arc(cx, cy + 14, 10, 0.1 * Math.PI, 0.9 * Math.PI);
    ctx.stroke();
  }

  const soldierCv = document.getElementById("soldierCanvas");
  const soldierCtx = soldierCv.getContext("2d");

  function masterFrame(now) {
    updateSoldierBlink(now);
    drawSoldierCharacter(now, soldierCv, soldierCtx);
    drawAriaHeadMini(now);
    if (typeof window.__drawCrisisRings === "function") window.__drawCrisisRings(now);
    requestAnimationFrame(masterFrame);
  }
  requestAnimationFrame(masterFrame);

  // --- Hover card ---
  const hoverCard = document.getElementById("hoverCard");
  const hcName = document.getElementById("hcName");
  const hcBar = document.getElementById("hcBar");
  const hcStat = document.getElementById("hcStat");
  let lastMx = 0,
    lastMy = 0;
  window.addEventListener("mousemove", function (e) {
    lastMx = e.clientX;
    lastMy = e.clientY;
    if (hoverCard.style.display === "block") {
      hoverCard.style.left = lastMx + 15 + "px";
      hoverCard.style.top = lastMy + 15 + "px";
    }
  });

  function showHoverCard(name) {
    const inten = intensityFor(name);
    const score = crisisScore10(name);
    hcName.textContent = name;
    hcBar.textContent = barLine(score);
    const alerts = 20 + (strHash(name) % 80);
    hcStat.textContent =
      "Crime Index: " + crisisLabel(inten) + " \u2014 Active Alerts: " + alerts;
    hoverCard.style.display = "block";
    hoverCard.style.left = lastMx + 15 + "px";
    hoverCard.style.top = lastMy + 15 + "px";
  }
  function hideHoverCard() {
    hoverCard.style.display = "none";
  }

  // --- Modal non-India ---
  const crisisModal = document.getElementById("crisisModal");
  const cmTitle = document.getElementById("cmTitle");
  document.getElementById("crisisModalClose").onclick = function () {
    crisisModal.classList.remove("on");
  };

  const container = document.getElementById("globeViz");
  const ringsCanvas = document.getElementById("ringsCanvas");
  const mainArea = document.getElementById("mainArea");

  function resizeRings() {
    ringsCanvas.width = mainArea.clientWidth;
    ringsCanvas.height = mainArea.clientHeight;
  }
  window.addEventListener("resize", resizeRings);
  resizeRings();

  const HOTSPOTS = [
    { lat: 22.5, lng: 77.5, t: 0 },
    { lat: -12, lng: -55, t: 0.35 },
    { lat: 9.5, lng: 8.2, t: 0.5 },
    { lat: 22, lng: -102, t: 0.65 },
    { lat: 34, lng: 67.5, t: 0.8 },
  ];

  if (typeof Globe === "undefined") {
    introEl.textContent = "Map engine failed to load (CDN blocked).";
  } else {
    const globe = Globe()(container)
      .backgroundColor("#000000")
      .width(container.clientWidth || window.innerWidth)
      .height(container.clientHeight || window.innerHeight)
      .globeImageUrl(__GLOBE_IMG__)
      .bumpImageUrl(__BUMP_IMG__)
      .showAtmosphere(true)
      .atmosphereColor("#ff2200")
      .atmosphereAltitude(0.18);

    window.globeInstance = globe;
    globe.controls().autoRotate = false;
    globe.controls().enableZoom = true;
    globe.controls().enableRotate = true;
    globe.controls().enablePan = false;

    let globeMesh = null;
    function refreshGlobeMesh() {
      const sc = globe.scene();
      if (!sc || !window.THREE) return;
      let best = null,
        bestR = 0;
      sc.traverse(function (obj) {
        if (obj.type === "Mesh" && obj.geometry && obj.geometry.type === "SphereGeometry") {
          const rr = obj.geometry.parameters && obj.geometry.parameters.radius ? obj.geometry.parameters.radius : 0;
          if (rr > bestR) {
            bestR = rr;
            best = obj;
          }
        }
      });
      if (best && bestR > 10) globeMesh = best;
    }
    setTimeout(refreshGlobeMesh, 400);
    setInterval(refreshGlobeMesh, 2000);

    function projectLatLng(lat, lng) {
      const THREE = window.THREE;
      const camera = globe.camera();
      const renderer = globe.renderer();
      if (!THREE || !camera || !renderer || !globeMesh) return null;
      const R = 100 * 1.06;
      const phi = (90 - lat) * (Math.PI / 180);
      const theta = (lng + 180) * (Math.PI / 180);
      const v = new THREE.Vector3(
        -R * Math.sin(phi) * Math.cos(theta),
        R * Math.cos(phi),
        R * Math.sin(phi) * Math.sin(theta)
      );
      v.applyMatrix4(globeMesh.matrixWorld);
      v.project(camera);
      const dom = renderer.domElement;
      const w = dom.clientWidth || ringsCanvas.width;
      const h = dom.clientHeight || ringsCanvas.height;
      const gx = (v.x * 0.5 + 0.5) * w;
      const gy = (-v.y * 0.5 + 0.5) * h;
      return { x: gx, y: gy, ok: v.z > -1 && v.z < 1 };
    }

    const rctx = ringsCanvas.getContext("2d");
    window.__drawCrisisRings = function (now) {
      if (!window.__ringsActive) return;
      const w = ringsCanvas.width,
        h = ringsCanvas.height;
      rctx.clearRect(0, 0, w, h);
      const t = now / 1000;
      const boot = window.__ringBootTime || now;
      HOTSPOTS.forEach(function (spot, idx) {
        if (now - boot < idx * 320) return;
        const p = projectLatLng(spot.lat, spot.lng);
        if (!p || !p.ok) return;
        const cycle = 2;
        const u = ((t + spot.t * cycle) % cycle) / cycle;
        const rad = 8 + u * 22;
        const alpha = Math.max(0, 1 - u) * 0.9;
        rctx.strokeStyle = "rgba(255,34,0," + alpha + ")";
        rctx.lineWidth = 2;
        rctx.beginPath();
        rctx.arc(p.x, p.y, rad, 0, Math.PI * 2);
        rctx.stroke();
        rctx.fillStyle = "#FF2200";
        rctx.beginPath();
        rctx.arc(p.x, p.y, 3, 0, Math.PI * 2);
        rctx.fill();
      });
    };

    let indiaTransition = false;
    function isIndia(name) {
      const n = normalizeName(name).toLowerCase();
      return n === "india" || n.includes("india");
    }

    function runIndiaSequence() {
      if (indiaTransition) return;
      indiaTransition = true;
      document.getElementById("globeStage").classList.add("indiaZoom");
      globe.controls().autoRotate = true;
      globe.pointOfView({ lat: 22.5, lng: 77.5, altitude: 0.32 }, 1400);
      setTimeout(function () {
        const f = document.getElementById("indiaFade");
        f.style.display = "block";
        requestAnimationFrame(function () {
          f.style.opacity = "1";
        });
      }, 1100);
      setTimeout(function () {
        if (bridge && bridge.switchToIndiaMap) bridge.switchToIndiaMap();
      }, 1950);
    }

    loadCountryFeatures()
      .then((features) => {
        if (!features || !features.length) throw new Error("no features");
        globe
          .polygonsData(features)
          .polygonCapCurvatureResolution(64)
          .polygonStrokeColor(() => "rgba(40,0,0,0.5)")
          .polygonAltitude((d) => {
            const name = getCountryName(d);
            const inten = intensityFor(name);
            if (inten === "high") return 0.28;
            if (inten === "medium") return 0.18;
            return 0.1;
          })
          .polygonCapColor((d) => colorFor(intensityFor(getCountryName(d))).cap)
          .polygonSideColor((d) => colorFor(intensityFor(getCountryName(d))).side)
          .polygonsTransitionDuration(0);

        globe
          .onPolygonHover((polygon) => {
            if (!polygon) {
              hideHoverCard();
              return;
            }
            const name = getCountryName(polygon);
            if (!name) {
              hideHoverCard();
              return;
            }
            showHoverCard(name);
          })
          .onPolygonClick((polygon) => {
            if (!polygon) return;
            const name = getCountryName(polygon);
            if (!name) return;
            if (isIndia(name)) runIndiaSequence();
            else {
              cmTitle.textContent = name;
              crisisModal.classList.add("on");
            }
          });
      })
      .catch(() => {
        introEl.textContent = "Failed to load country shapes. Check assets/geo.";
      });

    const onResize = () => {
      const w = mainArea.clientWidth;
      const h = mainArea.clientHeight;
      globe.width(w);
      globe.height(h);
      resizeRings();
    };
    window.addEventListener("resize", onResize);
    onResize();
  }
})();
</script>
</body>
</html>
"""
