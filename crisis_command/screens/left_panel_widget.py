from __future__ import annotations

import html
import json
from typing import Optional

from PyQt6.QtCore import QUrl
from PyQt6.QtWebEngineCore import QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QVBoxLayout, QWidget


class LeftPanelWidget(QWidget):
    """Threat gauge + crime distribution radar chart (HTML5 canvas)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._state_name = "Unknown"
        self._crisis_score = 0.0
        self._crime_rate = 0.0
        self._total_cases = 0
        self._bars: list[tuple[str, int]] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._web = QWebEngineView(self)
        self._web.setMinimumHeight(520)
        ws = self._web.settings()
        ws.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        ws.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        layout.addWidget(self._web)
        self._render()

    def set_data(
        self,
        *,
        state_name: str,
        crisis_score: float,
        crime_rate: float,
        total_cases: int,
        bars: list[tuple[str, int]],
    ) -> None:
        self._state_name = (state_name or "Unknown").strip() or "Unknown"
        self._crisis_score = float(crisis_score)
        self._crime_rate = float(crime_rate)
        self._total_cases = int(total_cases)
        self._bars = list(bars[:6])
        self._render()

    def _render(self) -> None:
        bars_json = json.dumps(self._bars)
        state_safe = html.escape(self._state_name, quote=False)
        html_doc = f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <style>
    html, body {{ margin: 0; width: 100%; height: 100%; background: #0a0a0f; color: #fff;
      font-family: system-ui, Segoe UI, Arial, sans-serif; }}
    #root {{ height: 100%; display: flex; flex-direction: column; gap: 8px; padding: 10px; box-sizing: border-box; }}
    #stateLbl {{ color: #ff2200; font-size: 11px; letter-spacing: 0.18em; font-weight: 800; text-transform: uppercase; }}
    #gaugeCv {{ width: 100%; height: 230px; background: #0a0a14; border: 1px solid rgba(255,34,0,0.35); border-radius: 12px; }}
    #chartWrap {{ background: #0a0a0f; border: 1px solid rgba(255,34,0,0.25); border-radius: 12px; padding: 10px; }}
    #chartTitle {{ color: #ff2200; font-size: 11px; letter-spacing: 0.16em; font-weight: 800; margin-bottom: 10px; }}
    #rows {{ display: flex; flex-direction: column; gap: 8px; }}
    .row {{ display: grid; grid-template-columns: minmax(86px, 36%) 1fr auto; gap: 8px; align-items: center; }}
    .label {{ color: #f0f0f5; font-size: 12px; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .track {{ height: 10px; border-radius: 8px; overflow: hidden; background: rgba(255,255,255,0.08); position: relative; }}
    .bar {{ width: 0%; height: 100%; background: rgba(0,255,204,0.60); box-shadow: 0 0 0 rgba(255,34,0,0.0); transition: width 600ms cubic-bezier(.2,.8,.2,1), box-shadow 180ms ease; }}
    .row:hover .bar {{ box-shadow: 0 0 10px rgba(255,34,0,0.45); }}
    .val {{ color: #ff2200; font-size: 12px; font-weight: 800; font-family: ui-monospace, Consolas, monospace; }}
    #kpis {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 10px; }}
    .kpi {{ background: #0a0a14; border: 1px solid rgba(255,34,0,0.35); border-radius: 10px; padding: 8px; }}
    .kpiLbl {{ color: #fff; font-size: 10px; font-weight: 700; letter-spacing: 0.12em; }}
    .kpiVal {{ color: #ff2200; font-size: 15px; font-weight: 900; margin-top: 2px; }}
  </style>
</head>
<body>
  <div id="root">
    <div id="stateLbl">{state_safe}</div>
    <canvas id="gaugeCv" width="780" height="230"></canvas>
    <div id="chartWrap">
      <div id="chartTitle">CRIME DISTRIBUTION</div>
      <div id="rows"></div>
      <div id="kpis">
        <div class="kpi"><div class="kpiLbl">CRIME RATE</div><div class="kpiVal">{self._crime_rate:.1f} / lakh</div></div>
        <div class="kpi"><div class="kpiLbl">TOTAL CASES</div><div class="kpiVal">{self._total_cases:,}</div></div>
      </div>
    </div>
  </div>
  <script>
    const score = {self._crisis_score:.4f};
    const bars = {bars_json};
    const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

    function gaugeColor(v) {{
      if (v < 4) return "#2ecc71";
      if (v < 6) return "#f2d34c";
      if (v < 8) return "#f08a24";
      return "#ff2200";
    }}

    function renderBars() {{
      const rows = document.getElementById("rows");
      rows.innerHTML = "";
      const maxVal = Math.max(...bars.map(b => Number(b[1]) || 0), 1);
      for (const [label, value] of bars) {{
        const row = document.createElement("div");
        row.className = "row";
        row.innerHTML = `
          <div class="label"></div>
          <div class="track"><div class="bar"></div></div>
          <div class="val"></div>
        `;
        row.querySelector(".label").textContent = label;
        row.querySelector(".val").textContent = Number(value).toLocaleString();
        rows.appendChild(row);
        const bar = row.querySelector(".bar");
        const pct = clamp((Number(value) / maxVal) * 100, 0, 100);
        requestAnimationFrame(() => {{ bar.style.width = pct.toFixed(2) + "%"; }});
      }}
    }}

    function drawGauge() {{
      const cv = document.getElementById("gaugeCv");
      const ctx = cv.getContext("2d");
      const w = cv.width, h = cv.height;
      const cx = w / 2, cy = h / 2 + 10;
      const radius = 74;
      const start = Math.PI * 1.25;
      const sweep = Math.PI * 1.5;
      const target = clamp(score / 10, 0, 1);
      const color = gaugeColor(score);
      const t0 = performance.now();
      function ring() {{
        ctx.save();
        ctx.strokeStyle = "rgba(255,34,0,0.35)";
        ctx.lineWidth = 1;
        ctx.setLineDash([5, 5]);
        ctx.beginPath();
        ctx.arc(cx, cy, radius + 22, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.restore();
      }}
      function frame(now) {{
        const u = clamp((now - t0) / 1000, 0, 1);
        const k = 1 - Math.pow(1 - u, 3);
        const frac = target * k;
        const end = start + sweep * frac;
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = "#0a0a14";
        ctx.fillRect(0, 0, w, h);
        ring();

        ctx.strokeStyle = "#1a0000";
        ctx.lineWidth = 16;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.arc(cx, cy, radius, start, start + sweep);
        ctx.stroke();

        ctx.strokeStyle = color;
        ctx.shadowColor = color;
        ctx.shadowBlur = 14;
        ctx.beginPath();
        ctx.arc(cx, cy, radius, start, end);
        ctx.stroke();
        ctx.shadowBlur = 0;

        ctx.fillStyle = color;
        ctx.textAlign = "center";
        ctx.font = "900 44px system-ui, sans-serif";
        ctx.fillText((score * k).toFixed(1), cx, cy + 10);
        ctx.fillStyle = "rgba(255,255,255,0.85)";
        ctx.font = "700 11px ui-monospace, monospace";
        ctx.fillText("THREAT LEVEL", cx, cy + 34);
        if (u < 1) requestAnimationFrame(frame);
      }}
      requestAnimationFrame(frame);
    }}

    renderBars();
    drawGauge();
  </script>
</body>
</html>"""
        self._web.setHtml(html_doc, QUrl())
