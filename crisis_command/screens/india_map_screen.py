from __future__ import annotations

import html as _html
import json
import logging
from pathlib import Path
from typing import Callable, Optional

from PyQt6.QtCore import QObject, QUrl, pyqtSlot
from PyQt6.QtWidgets import QVBoxLayout, QWidget
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineCore import QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView

from crisis_command.screens.worldmap_screen import _DRAW_SOLDIER_JS

logger = logging.getLogger(__name__)


def _geo_assets_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "assets" / "geo"


REMOTE_INDIA_STATES_GEOJSON = (
    "https://raw.githubusercontent.com/geohacker/india/master/state/india_state.geojson"
)


# NCRB 2022 data approximation (placeholder values; missing states default below).
CRIME_SCORE_BY_STATE: dict[str, int] = {
    "Uttar Pradesh": 9,
    "Maharashtra": 8,
    "Haryana": 7,
    "Delhi": 9,
    "Rajasthan": 7,
    "Bihar": 8,
    "Madhya Pradesh": 8,
    "West Bengal": 6,
    # Additional states (approximate placeholders)
    "Gujarat": 6,
    "Karnataka": 6,
    "Tamil Nadu": 5,
    "Kerala": 5,
    "Telangana": 5,
    "Andhra Pradesh": 6,
    "Odisha": 5,
    "Assam": 5,
    "Punjab": 6,
    "Chhattisgarh": 6,
    "Jharkhand": 6,
    "Uttarakhand": 4,
    "Himachal Pradesh": 3,
    "Jammu and Kashmir": 3,
    "Jammu & Kashmir": 3,
    "Ladakh": 3,
    "Goa": 2,
    "Arunachal Pradesh": 2,
    "Sikkim": 2,
    "Tripura": 3,
    "Meghalaya": 2,
    "Manipur": 3,
    "Nagaland": 2,
    "Mizoram": 2,
    "Andaman and Nicobar Islands": 3,
    "Andaman & Nicobar Islands": 3,
    "Chandigarh": 5,
    "Puducherry": 4,
    "Lakshadweep": 2,
    "Dadra and Nagar Haveli and Daman and Diu": 3,
    "Dadra and Nagar Haveli and Daman and Diu (UT)": 3,
    # Some datasets may use alternate UT naming
    "Dadra and Nagar Haveli": 3,
    "Daman and Diu": 3,
}


class _IndiaMapBridge(QObject):
    def __init__(
        self,
        on_state_clicked: Callable[[str], None],
        on_back: Callable[[], None],
    ) -> None:
        super().__init__()
        self._on_state_clicked = on_state_clicked
        self._on_back = on_back

    @pyqtSlot(str)
    def onStateClicked(self, state_name: str) -> None:
        self._on_state_clicked(state_name)

    @pyqtSlot()
    def onBackClicked(self) -> None:
        self._on_back()


class CountryMapScreen(QWidget):
    """
    India drill-down map (Leaflet + embedded HTML).
    """

    def __init__(
        self,
        player_name: str = "",
        on_state_clicked: Optional[Callable[[str], None]] = None,
        on_back: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)

        self._player_name = player_name
        self._on_state_clicked = on_state_clicked
        self._on_back = on_back
        self.selected_state = ""

        self.setStyleSheet("background-color: #0a0a0f;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._web_view = QWebEngineView(self)
        layout.addWidget(self._web_view)

        ws = self._web_view.settings()
        ws.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        ws.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        ws.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)

        self._channel: QWebChannel | None = None
        self._bridge: _IndiaMapBridge | None = None

        self._load_html()

    def setPlayerName(self, player_name: str) -> None:
        self._player_name = player_name
        # Reload so the initial bubble reflects the current commander name.
        self._load_html()

    def _setup_web_channel(self) -> None:
        on_state_clicked = self._handle_state_clicked
        on_back = self._on_back or (lambda: None)

        channel = QWebChannel()
        bridge = _IndiaMapBridge(on_state_clicked=on_state_clicked, on_back=on_back)
        channel.registerObject("bridge", bridge)
        self._web_view.page().setWebChannel(channel)

        # Keep references alive for the lifetime of the screen.
        self._channel = channel
        self._bridge = bridge

    def _handle_state_clicked(self, state_name: str) -> None:
        self.selected_state = (state_name or "").strip()
        if not self.selected_state:
            return
        logger.debug("State selected: %s", self.selected_state)
        cb = self._on_state_clicked or (lambda _state: None)
        cb(self.selected_state)

    def _load_html(self) -> None:
        self._setup_web_channel()

        scores_json = json.dumps(CRIME_SCORE_BY_STATE)
        player_name_txt = _html.escape(self._player_name or "Commander", quote=False)

        geo_dir = _geo_assets_dir()
        local_india = geo_dir / "india_states.geojson"
        if local_india.is_file():
            base = geo_dir.resolve()
            base_str = base.as_posix()
            if not base_str.endswith("/"):
                base_str += "/"
            html_base = QUrl.fromLocalFile(base_str)
            india_geo_url = json.dumps("india_states.geojson")
        else:
            html_base = QUrl()
            india_geo_url = json.dumps(REMOTE_INDIA_STATES_GEOJSON)

        html = f"""
<!doctype html>
<html>
  <head>
    <meta charset="utf-8"/>
    <meta name="viewport" content="width=device-width, initial-scale=1"/>
    <script>
      (function () {{
        function syncTransport() {{
          try {{
            if (typeof qt !== "undefined" && qt && qt.webChannelTransport) {{
              window.qwebChannelTransport = qt.webChannelTransport;
            }}
          }} catch (e) {{}}
        }}
        syncTransport();
        document.addEventListener("DOMContentLoaded", syncTransport);
        window.addEventListener("load", syncTransport);
        var n = 0;
        var t = setInterval(function () {{
          syncTransport();
          if (window.qwebChannelTransport || ++n > 400) clearInterval(t);
        }}, 25);
      }})();
    </script>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
    <style>
      html, body {{
        width: 100%;
        height: 100%;
        margin: 0;
        background: #000000;
        overflow: hidden;
        font-family: system-ui, Segoe UI, Roboto, Arial, sans-serif;
      }}
      body {{
        display: flex;
        flex-direction: column;
        box-shadow: inset 0 0 150px rgba(180, 0, 0, 0.4);
      }}
      #scanlines {{
        position: fixed;
        inset: 0;
        z-index: 6;
        pointer-events: none;
        background: repeating-linear-gradient(
          to bottom, rgba(255, 34, 0, 0.03) 0px, rgba(255, 34, 0, 0.03) 1px,
          transparent 1px, transparent 3px);
      }}
      #topBar {{
        flex: 0 0 44px;
        height: 44px;
        background: #0a0000;
        border-bottom: 1px solid #330000;
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 0 14px;
        z-index: 40;
        position: relative;
      }}
      #topBar .left {{ display: flex; align-items: center; gap: 12px; }}
      #topBar .cc {{ color: #FF2200; font-weight: 900; font-size: 14px; letter-spacing: 0.1em; }}
      #topBar .pname {{ color: rgba(220,220,230,0.85); font-size: 13px; font-weight: 700; }}
      #topBar .tag {{
        color: #FF2200;
        font-weight: 800;
        font-size: 11px;
        letter-spacing: 0.12em;
        text-shadow: 0 0 10px rgba(255,34,0,0.5);
      }}
      #mainArea {{
        flex: 1 1 auto;
        min-height: 0;
        position: relative;
        background: #000;
      }}
      #vignetteLayer {{
        position: absolute;
        inset: 0;
        z-index: 5;
        pointer-events: none;
        box-shadow: inset 0 0 120px rgba(100, 0, 0, 0.55);
      }}
      #map {{
        position: absolute;
        inset: 0;
        z-index: 1;
      }}
      .leaflet-container {{
        background: #050508;
        font-family: system-ui, Segoe UI, Roboto, Arial, sans-serif;
      }}
      .stateTooltip {{
        background: rgba(8, 0, 0, 0.94) !important;
        border: 1px solid #FF2200 !important;
        color: #eaeaf2 !important;
        font-weight: 800 !important;
        border-radius: 12px;
        padding: 8px 10px !important;
        box-shadow: 0 4px 20px rgba(0,0,0,0.5);
      }}
      #topRightHud {{
        position: absolute;
        top: 10px;
        right: 12px;
        z-index: 500;
        pointer-events: auto;
      }}
      #backBtn {{
        cursor: pointer;
        background: rgba(10, 0, 0, 0.9);
        color: #eaeaf2;
        font-weight: 900;
        letter-spacing: 0.08em;
        border-radius: 10px;
        padding: 10px 16px;
        border: 1px solid #FF2200;
        box-shadow: 0 0 16px rgba(255, 34, 0, 0.2);
      }}
      #backBtn:hover {{
        border-color: #FF4400;
        background: rgba(26, 0, 0, 0.95);
      }}
      #cornerHud {{
        position: absolute;
        bottom: 12px;
        left: 12px;
        z-index: 600;
        pointer-events: none;
        display: flex;
        flex-direction: column;
        align-items: flex-start;
        max-width: min(360px, 48vw);
      }}
      #soldierWrap {{
        animation: breatheSoldier 3s ease-in-out infinite;
        transform-origin: 50% 85%;
      }}
      @keyframes breatheSoldier {{
        0%, 100% {{ transform: scaleY(1) scaleX(1); }}
        50% {{ transform: scaleY(1.02) scaleX(1); }}
      }}
      #soldierCanvas {{
        display: block;
        width: 140px;
        height: 200px;
        filter: drop-shadow(0 4px 12px rgba(0,0,0,0.6));
      }}
      #soldierBubble {{
        margin-top: 8px;
        padding: 10px 14px;
        border-radius: 14px;
        background: rgba(10, 0, 0, 0.92);
        border: 1px solid #FF2200;
        color: #eaeaf2;
        font-weight: 700;
        font-size: 12px;
        line-height: 1.35;
        position: relative;
        box-shadow: 0 0 20px rgba(255,34,0,0.2);
      }}
      #soldierBubble::after {{
        content: "";
        position: absolute;
        left: 28px;
        bottom: -9px;
        border-left: 8px solid transparent;
        border-right: 8px solid transparent;
        border-top: 9px solid rgba(10, 0, 0, 0.92);
      }}
    </style>
  </head>
  <body>
    <div id="scanlines"></div>
    <div id="topBar">
      <div class="left">
        <span class="cc">CC</span>
        <span class="pname">Commander <span id="playerDispName">{player_name_txt}</span></span>
      </div>
      <span class="tag">INDIA OPS</span>
    </div>

    <div id="mainArea">
      <div id="vignetteLayer"></div>
      <div id="map"></div>
      <div id="topRightHud">
        <button id="backBtn" type="button">BACK</button>
      </div>
      <div id="cornerHud" aria-hidden="true">
        <div id="soldierWrap">
          <canvas id="soldierCanvas" width="280" height="400"></canvas>
          <div id="soldierBubble">Click a state to investigate, {player_name_txt}!</div>
        </div>
      </div>
    </div>

    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <script src="qrc:///qtwebchannel/qwebchannel.js"></script>
    <script>
{_DRAW_SOLDIER_JS}
    </script>

    <script>
      let bridge = null;
      function webChannelTransport() {{
        try {{
          if (typeof qt !== "undefined" && qt && qt.webChannelTransport) return qt.webChannelTransport;
          if (typeof window.qwebChannelTransport !== "undefined" && window.qwebChannelTransport)
            return window.qwebChannelTransport;
        }} catch (e) {{}}
        return null;
      }}
      function connectWebChannel() {{
        if (typeof QWebChannel === "undefined") {{
          setTimeout(connectWebChannel, 30);
          return;
        }}
        const transport = webChannelTransport();
        if (!transport) {{
          setTimeout(connectWebChannel, 30);
          return;
        }}
        new QWebChannel(transport, function (channel) {{
          bridge = channel.objects.bridge;
        }});
      }}
      connectWebChannel();

      const CRIME_SCORES = {scores_json};
      const defaultScore = 4;
      const INDIA_GEO_URL = {india_geo_url};

      function normalize(s) {{
        return String(s || "").trim();
      }}

      function scoreForState(stateName) {{
        const n = normalize(stateName);
        if (!n) return defaultScore;
        const nLower = n.toLowerCase();
        for (const key in CRIME_SCORES) {{
          const k = String(key).toLowerCase();
          if (!k) continue;
          if (nLower === k || nLower.includes(k) || k.includes(nLower)) {{
            const val = CRIME_SCORES[key];
            return typeof val === "number" ? val : defaultScore;
          }}
        }}
        return defaultScore;
      }}

      function colorForScore(score) {{
        if (score >= 9) return "#6f0000";
        if (score >= 7) return "#f08a24";
        if (score >= 5) return "#f2d34c";
        return "#2ecc71";
      }}

      function getAvatarReaction(stateName) {{
        return "Report logged for " + stateName + ". Stay sharp, Commander.";
      }}

      function setSpeech(text) {{
        document.getElementById("soldierBubble").textContent = text;
      }}

      const map = L.map("map", {{
        zoomControl: true,
        worldCopyJump: true
      }});

      const cartoDark = L.tileLayer(
        "https://{{s}}.basemaps.cartocdn.com/dark_all/{{z}}/{{x}}/{{y}}.png",
        {{ maxZoom: 19, attribution: "" }}
      );
      const osmFallback = L.tileLayer("https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png", {{
        maxZoom: 19,
        attribution: ""
      }});
      let activeBase = cartoDark;
      let tileErrCount = 0;
      cartoDark.on("tileerror", function () {{
        tileErrCount++;
        if (tileErrCount >= 4 && map.hasLayer(cartoDark)) {{
          map.removeLayer(cartoDark);
          osmFallback.addTo(map);
          activeBase = osmFallback;
        }}
      }});
      cartoDark.addTo(map);

      let stateLayer = null;
      const targetCenter = [22.9734, 78.6569];
      map.setView(targetCenter, 4);

      setTimeout(function () {{
        if (map.flyTo) {{
          map.flyTo(targetCenter, 5.3, {{ duration: 2.0, easeLinearity: 0.25 }});
        }} else {{
          map.setZoom(5.3);
        }}
      }}, 150);

      function stateNameFromFeature(feature) {{
        const p = feature && feature.properties ? feature.properties : {{}};
        return (
          p.NAME_1 ||
          p.NAME1 ||
          p.ST_NM ||
          p.st_nm ||
          p.name ||
          p.NAME ||
          p.state ||
          p.State ||
          ""
        );
      }}

      function styleState(feature) {{
        const name = stateNameFromFeature(feature);
        const score = scoreForState(name);
        const fill = colorForScore(score);
        return {{
          color: "rgba(255, 34, 0, 0.55)",
          weight: 1.1,
          fillColor: fill,
          fillOpacity: 0.72
        }};
      }}

      function onEachStateFeature(feature, layer) {{
        const name = stateNameFromFeature(feature);
        const score = scoreForState(name);
        const tooltipHtml =
          "<div style='font-weight:900;'>" + name + "</div>" +
          "<div style='margin-top:4px;color:#eaeaf2;font-weight:800;'>Crime Score: " + score + "</div>";
        layer.bindTooltip(tooltipHtml, {{
          className: "stateTooltip",
          sticky: true,
          direction: "top"
        }});
        layer.on("mouseover", function () {{
          layer.setStyle({{ weight: 2.2, fillOpacity: 0.88 }});
        }});
        layer.on("mouseout", function () {{
          layer.setStyle(styleState(feature));
        }});
        layer.on("click", function () {{
          const clean = String(name || "").trim();
          if (!clean) {{
            setSpeech("Please click directly on a state boundary.");
            return;
          }}
          setSpeech(getAvatarReaction(clean));
          if (bridge && bridge.onStateClicked) bridge.onStateClicked(clean);
        }});
      }}

      fetch(INDIA_GEO_URL)
        .then(function (r) {{
          if (!r.ok) throw new Error("geojson http " + r.status);
          return r.json();
        }})
        .then(function (data) {{
          const features = data.features || data;
          stateLayer = L.geoJSON(features, {{
            style: styleState,
            onEachFeature: onEachStateFeature
          }}).addTo(map);
          const bounds = stateLayer.getBounds();
          if (map.flyToBounds) {{
            map.flyToBounds(bounds, {{ duration: 2.0, maxZoom: 6 }});
          }} else {{
            map.fitBounds(bounds);
          }}
        }})
        .catch(function () {{
          setSpeech(
            "State map failed to load. Ensure crisis_command/assets/geo/india_states.geojson exists, or check network."
          );
        }});

      document.getElementById("backBtn").addEventListener("click", function () {{
        if (bridge && bridge.onBackClicked) bridge.onBackClicked();
      }});

      const soldierCv = document.getElementById("soldierCanvas");
      const soldierCtx = soldierCv.getContext("2d");
      function soldierFrame(now) {{
        updateSoldierBlink(now);
        drawSoldierCharacter(now, soldierCv, soldierCtx);
        requestAnimationFrame(soldierFrame);
      }}
      requestAnimationFrame(soldierFrame);
    </script>
  </body>
</html>
"""

        self._web_view.setHtml(html, html_base)

